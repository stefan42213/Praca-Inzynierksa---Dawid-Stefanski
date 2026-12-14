"""Raportuje poprawioną serię z jawnym pochodzeniem każdego przebiegu.

Archiwum v2 sprawdzaj przez --tylko-weryfikacja. Nowe oceny zapisuj w osobnym
--katalog-wynikow; --baza-zachowanych-wynikow pozwala zachować nieobjęte
błędem przebiegi z nagrodą prostą bez podmiany ich protokołów.
Raport nie uczy modeli i nie zmienia parametrów na podstawie roku 2026.
"""

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .artefakty import (KONTRAKT_OCENY, hash_pliku, nagroda_z_metadanych,
                        pochodzenie, wczytaj_model, zapisz_json)
from .badania import liczby_json, plan
from .config import RESULTS, DATA_PROCESSED, KAPITAL_POCZATKOWY, DATE_END
from .data import czy_w_sesji
from .metryki import (krzywa_dzienna, policz_metryki, porownanie_sparowane,
                      zwroty_dzienne, zdeflowany_sharpe)
from .symulacja import uruchom_symulacje
from .system import wariant_v0, wariant_v1, wariant_v2, wariant_v3
from .testy_srodowiska import kup_i_trzymaj, sprawdz_niezmienniki, sygnaly_losowe, sygnaly_zawsze_dlugie
from .trening import wczytaj, oceń

BADANIA = RESULTS / "badania"
RAPORT = RESULTS / "raport"
PRZEBIEGI = {}
MIARY = ["zwrot całkowity [%]", "Sharpe", "Sortino", "maks. obsunięcie [%]",
         "Calmar", "liczba transakcji", "oczekiwana wartość [R]", "czas w rynku [%]"]


def sprawdz_artefakty_badan(katalog):
    """Kontrola tylko do odczytu; nie podmienia protokołu ani manifestów."""
    katalog = Path(katalog)
    protokol = json.loads((katalog / "protokol.json").read_text())
    identyfikatory = [s["id"] for s in protokol["plan"]]
    if not identyfikatory or len(set(identyfikatory)) != len(identyfikatory):
        raise RuntimeError("Pusty plan lub powtórzone identyfikatory")
    for spec in protokol["plan"]:
        koniec = katalog / spec["id"] / "zakonczone.json"
        if not koniec.exists():
            raise RuntimeError("Nie ukończono: " + spec["id"])
        dane = json.loads(koniec.read_text())
        if dane.get("sygnatura") != protokol["sygnatura"] or dane.get("spec") != spec:
            raise RuntimeError("Niezgodny protokół/specyfikacja: " + spec["id"])
        pliki = dane.get("pliki_sha256", {})
        if not pliki:
            raise RuntimeError("Brak wykazu artefaktów: " + spec["id"])
        for p, h in pliki.items():
            plik = koniec.parent / p
            if not plik.is_file() or hash_pliku(plik) != h:
                raise RuntimeError("Zmodyfikowany lub brakujący artefakt: " + str(plik))
    for nazwa, h in protokol["dane"].items():
        plik = DATA_PROCESSED / nazwa
        if not plik.is_file() or hash_pliku(plik) != h:
            raise RuntimeError("Dane niezgodne z protokołem: " + nazwa)
    return protokol


def sprawdz_manifest_raportu(katalog):
    manifest = Path(katalog) / "manifest.json"
    if not manifest.exists():
        return None
    pliki = json.loads(manifest.read_text())["pliki_sha256"]
    for p, h in pliki.items():
        plik = manifest.parent / p
        if not plik.is_file() or hash_pliku(plik) != h:
            raise RuntimeError("Naruszona integralność raportu: " + str(plik))
    return len(pliki)


def utworz_kolekcje(katalog, zachowane=None):
    """Łączy źródła odczytem, bez kopiowania lub podmiany dawnych hashy.

    Starszy protokół może dostarczyć tylko przebiegi z nagrodą prostą.
    Modele sharpe oraz ich selekcja muszą pochodzić z poprawionego protokołu.
    """
    katalog = Path(katalog)
    protokol = sprawdz_artefakty_badan(katalog)
    if protokol.get("kontrakt_oceny") != KONTRAKT_OCENY:
        raise RuntimeError("Archiwalny kontrakt oceny: użyj --tylko-weryfikacja; "
                           "nowy raport wymaga poprawionej serii w osobnym katalogu")
    katalogi, zrodla = {}, {}
    seria = [(katalog, protokol, "nowy przebieg")]
    if zachowane is not None:
        zachowane = Path(zachowane)
        if katalog.resolve() == zachowane.resolve():
            raise RuntimeError("Nowa seria i zachowane wyniki muszą mieć osobne katalogi")
        stare = sprawdz_artefakty_badan(zachowane)
        for pole in ("dane", "system", "koszty_bazowe", "wrazliwosc_walidacja_2025"):
            if stare.get(pole) != protokol.get(pole):
                raise RuntimeError("Niezgodne źródła kolekcji: " + pole)
        seria.insert(0, (zachowane, stare, "zachowany przebieg prosta"))
    for baza, p, status in seria:
        for spec in p["plan"]:
            if status.startswith("zachowany") and spec["nagroda"] != "prosta":
                continue
            ident = spec["id"]
            folder = baza / ident
            katalogi[ident] = folder
            zrodla[ident] = {"katalog": str(folder.resolve()), "spec": spec,
                            "protokol": p["sygnatura"], "status": status,
                            "zakonczone_sha256": hash_pliku(folder / "zakonczone.json")}
    wymagane = {s["id"]: s for s in plan("pelny")}
    if {k: v["spec"] for k, v in zrodla.items()} != wymagane:
        raise RuntimeError("Raport wymaga pełnego planu 67 jednostek; "
                           "dla samej poprawionej gałęzi wskaż --baza-zachowanych-wynikow")
    return protokol, katalogi, {"kontrakt_oceny": KONTRAKT_OCENY, "przebiegi": zrodla,
                               "pochodzenie_raportu": pochodzenie()}


def katalog_przebiegu(ident):
    if not PRZEBIEGI:
        raise RuntimeError("Najpierw zweryfikuj i skonfiguruj kolekcję przebiegów")
    return PRZEBIEGI[ident]


def sprawdz_tozsamosc_kolekcji(katalog, obecna):
    """Gotowe oceny można zebrać tylko dla dokładnie tych samych źródeł."""
    plik = Path(katalog) / "kolekcja_zrodlowa.json"
    if not plik.exists():
        raise RuntimeError("Brak pochodzenia gotowych ocen; wykonaj pełne raportowanie w nowym katalogu")
    poprzednia = json.loads(plik.read_text())
    for pole in ("kontrakt_oceny", "przebiegi"):
        if poprzednia.get(pole) != obecna.get(pole):
            raise RuntimeError("Gotowe oceny pochodzą z innej kolekcji; nie wolno zmienić ich pochodzenia")
    # Zachowaj rzeczywiste pochodzenie ocen, zamiast przypisać je nowemu kodowi.
    return poprzednia


def odczytaj_krzywa(plik):
    wynik = pd.read_csv(plik, index_col=0, parse_dates=True).iloc[:, 0]
    wynik.attrs["kapital_poczatkowy"] = KAPITAL_POCZATKOWY
    return wynik


def zapisz_wynik(transakcje, krzywa, katalog):
    katalog.mkdir(parents=True, exist_ok=True)
    if transakcje is not None:
        bledy = sprawdz_niezmienniki(transakcje, krzywa.iloc[-1])
        if bledy:
            raise AssertionError(bledy)
        transakcje.to_csv(katalog / "transakcje.csv", index=False)
    krzywa.to_csv(katalog / "equity.csv", index_label="data")
    miary = policz_metryki(krzywa, transakcje, pd.Timedelta("1h")).to_dict()
    zapisz_json(katalog / "metryki.json", liczby_json(miary))
    return miary


def reguly(swiece, m5, funkcja=wariant_v3, **koszty):
    transakcje, equity = uruchom_symulacje(
        swiece, funkcja(swiece), m5, czy_w_sesji(swiece.index), mnoznik_stopu=4, **koszty)
    return transakcje, krzywa_dzienna(equity, swiece.index[0], swiece.index[-1])


def tabela(frame, nazwa):
    frame.to_csv(RAPORT / f"{nazwa}.csv", index=False)
    frame.to_latex(RAPORT / f"{nazwa}.tex", index=False, float_format="%.3f", escape=True)


def zestawienia():
    """Jednostką obserwacji jest przebieg. Mediana każdej miary osobno."""
    wiersze = []
    for folder in sorted(PRZEBIEGI.values()):
        plik = folder / "zakonczone.json"
        spec = json.loads(plik.read_text())["spec"]
        for wynik in sorted(plik.parent.rglob("*_metryki.json")):
            miary = json.loads(wynik.read_text())
            ocena = wynik.stem.removesuffix("_metryki")
            podtyp = str(wynik.parent.relative_to(plik.parent))
            wiersze.append({"id": spec["id"], "rodzaj": spec["rodzaj"],
                            "wariant": spec.get("wariant"), "nagroda": spec["nagroda"],
                            "budzet": spec.get("kroki", 0), "ziarno": spec["ziarno"],
                            "rok": spec.get("rok", 0), "podtyp": podtyp, "ocena": ocena, **miary})
    frame = pd.DataFrame(wiersze)
    tabela(frame, "wszystkie_przebiegi")
    grupy = ["rodzaj", "wariant", "nagroda", "budzet", "rok", "podtyp", "ocena"]
    podsumowanie = []
    for klucz, dane in frame.groupby(grupy, dropna=False):
        for miara in MIARY:
            wartosci = dane[miara].dropna()
            if wartosci.empty:
                continue
            podsumowanie.append({**dict(zip(grupy, klucz)), "miara": miara,
                                 "n": len(wartosci), "minimum": wartosci.min(),
                                 "Q1": wartosci.quantile(.25), "mediana": wartosci.median(),
                                 "Q3": wartosci.quantile(.75), "maksimum": wartosci.max()})
    tabela(pd.DataFrame(podsumowanie), "mediany_i_rozrzut")
    return frame


def ocena_koncowa():
    wiersze, pary, krzywe = [], [], {}
    for okres, od, do in [("2025", "2025-01-01", "2026-01-01"),
                          ("2026", "2026-01-01", DATE_END)]:
        swiece, m5 = wczytaj(od, do)
        bh = krzywa_dzienna(kup_i_trzymaj(swiece), swiece.index[0], swiece.index[-1])
        miary = zapisz_wynik(None, bh, RAPORT / okres / "kup_i_trzymaj")
        wiersze.append({"okres": okres, "model": "kup_i_trzymaj", "ziarno": -1, **miary})
        krzywe[(okres, "kup_i_trzymaj")] = bh
        for nr, funkcja in enumerate([wariant_v0, wariant_v1, wariant_v2, wariant_v3]):
            t, k = reguly(swiece, m5, funkcja)
            miary = zapisz_wynik(t, k, RAPORT / okres / f"V{nr}")
            wiersze.append({"okres": okres, "model": f"V{nr}", "ziarno": -1, **miary})
            krzywe[(okres, f"V{nr}")] = k
            t.nsmallest(15, "zysk_w_R").to_csv(RAPORT / okres / f"V{nr}" / "najgorsze.csv", index=False)
        v3 = krzywe[(okres, "V3")]
        for nazwa in ("prosta", "sharpe"):
            for ziarno in range(10):
                folder = katalog_przebiegu(f"finalny_{nazwa}_{ziarno}")
                model, norm, meta = wczytaj_model(folder / "best_model.zip")
                t, k = oceń(model, swiece, m5, norm,
                            nagroda=nagroda_z_metadanych(meta, nazwa))
                miary = zapisz_wynik(t, k, RAPORT / okres / f"ppo_{nazwa}_{ziarno}")
                wiersze.append({"okres": okres, "model": f"ppo_{nazwa}", "ziarno": ziarno, **miary})
                krzywe[(okres, f"ppo_{nazwa}_{ziarno}")] = k
                for odniesienie, ref in [("V3", v3), ("kup_i_trzymaj", bh)]:
                    for blok in [5, 10, 20]:
                        pary.append({"okres": okres, "model": f"ppo_{nazwa}", "ziarno": ziarno,
                                     "odniesienie": odniesienie, "blok_dni": blok,
                                     **porownanie_sparowane(k, ref, dlugosc_bloku=blok)})
        # Kontrole nie mają wymaganego znaku zysku. Testujemy rachunek.
        for ziarno in range(30):
            t, k = reguly(swiece, m5, lambda s: sygnaly_losowe(s, ziarno))
            miary = zapisz_wynik(t, k, RAPORT / okres / f"losowy_{ziarno}")
            wiersze.append({"okres": okres, "model": "losowy", "ziarno": ziarno, **miary})
        t, k = reguly(swiece, m5, sygnaly_zawsze_dlugie)
        miary = zapisz_wynik(t, k, RAPORT / okres / "zawsze_dlugi")
        wiersze.append({"okres": okres, "model": "zawsze_dlugi", "ziarno": -1, **miary})
        print(f"Ocena {okres}: gotowa", flush=True)
    frame = pd.DataFrame(wiersze)
    tabela(frame, "porownanie_wszystkie_ziarna")
    tabela(pd.DataFrame(pary), "sparowane_przedzialy_95")
    mediany = frame.groupby(["okres", "model"])[MIARY].median().reset_index()
    tabela(mediany, "porownanie_mediany")
    for okres in ("2025", "2026"):
        fig, axes = plt.subplots(2, 1, figsize=(8.5, 6.5), sharex=True)
        for nazwa, kolor in [("prosta", "#2878b5"), ("sharpe", "#d1495b")]:
            ks = pd.concat([krzywe[(okres, f"ppo_{nazwa}_{i}")] for i in range(10)], axis=1)
            axes[0].fill_between(ks.index, ks.min(axis=1), ks.max(axis=1), color=kolor, alpha=.12)
            axes[0].plot(ks.index, ks.median(axis=1), color=kolor, label=f"PPO {nazwa}: mediana punktowa i min–max")
            dd = (ks / ks.cummax().clip(lower=KAPITAL_POCZATKOWY) - 1) * 100
            axes[1].fill_between(dd.index, dd.min(axis=1), dd.max(axis=1), color=kolor, alpha=.12)
            axes[1].plot(dd.index, dd.median(axis=1), color=kolor, label=f"PPO {nazwa}")
        for nazwa, kolor in [("V3", "#2a9d8f"), ("kup_i_trzymaj", "#b8860b")]:
            k = krzywe[(okres, nazwa)]
            axes[0].plot(k.index, k, label=nazwa, color=kolor)
            dd = (k / k.cummax().clip(lower=10000) - 1) * 100
            axes[1].plot(dd.index, dd, label=nazwa, color=kolor)
        axes[0].set_ylabel("Equity [USD]")
        axes[0].set_title(f"{okres}: {'walidacja' if okres == '2025' else 'rekonstrukcja historyczna po audycie'}")
        axes[0].legend(fontsize=10)
        axes[1].set_ylabel("Obsunięcie dzienne [%]")
        axes[1].legend(fontsize=10, ncol=2)
        for ax in axes:
            ax.grid(alpha=.2)
        fig.tight_layout()
        fig.savefig(RAPORT / f"porownanie_{okres}.png", dpi=170)
        plt.close(fig)
    return mediany


def koszty():
    swiece, m5 = wczytaj("2025-01-01", "2026-01-01")
    protokol = json.loads((BADANIA / "protokol.json").read_text())
    zakres = protokol["wrazliwosc_walidacja_2025"]
    mapa = {"spread_mnoznik": "mnoznik_spreadu", "prowizja_jednostronna": "prowizja",
            "poslizg_usd_jednostronny": "poslizg", "swap_dzienny": "swap"}
    wiersze = []
    modele = [("V3", -1, None, None, None)]
    for nazwa in ("prosta", "sharpe"):
        for ziarno in range(10):
            model, norm, meta = wczytaj_model(katalog_przebiegu(f"finalny_{nazwa}_{ziarno}") / "best_model.zip")
            modele.append((f"ppo_{nazwa}", ziarno, model, norm,
                           nagroda_z_metadanych(meta, nazwa)))
    for nazwa, ziarno, model, norm, nagroda in modele:
        for etykieta, argument in mapa.items():
            for wartosc in zakres[etykieta]:
                parametry = {argument: wartosc}
                t, k = reguly(swiece, m5, **parametry) if model is None else oceń(
                    model, swiece, m5, norm, nagroda=nagroda, **parametry)
                miary = zapisz_wynik(t, k, RAPORT / "koszty" / f"{nazwa}_{ziarno}" / f"{argument}_{wartosc}")
                wiersze.append({"model": nazwa, "ziarno": ziarno, "koszt": etykieta,
                                 "wartosc": wartosc, **miary})
        print(f"Koszty: {nazwa}/{ziarno}", flush=True)
    frame = pd.DataFrame(wiersze)
    tabela(frame, "wrazliwosc_kosztow_wszystkie")
    tabela(frame.groupby(["model", "koszt", "wartosc"])[MIARY].median().reset_index(), "wrazliwosc_kosztow_mediany")


def kroczace_i_dsr():
    wiersze = []
    for ziarno in range(3):
        fragmenty = []
        for rok in range(2019, 2027):
            k = odczytaj_krzywa(katalog_przebiegu(f"kroczace_{rok}_{ziarno}") / "test_okna_equity.csv")
            fragmenty.append(zwroty_dzienne(k))
        zwroty = pd.concat(fragmenty)
        if not zwroty.index.is_unique:
            raise AssertionError("Nakładające się okna")
        # Granice lat zaczynają się od osobnego rachunku; łączymy STOPY ZWROTU.
        k = (1 + zwroty).cumprod() * KAPITAL_POCZATKOWY
        k.attrs["kapital_poczatkowy"] = KAPITAL_POCZATKOWY
        k.to_csv(RAPORT / f"kroczace_ziarno_{ziarno}.csv", index_label="data")
        wiersze.append({"ziarno": ziarno, **policz_metryki(k).to_dict()})
    tabela(pd.DataFrame(wiersze), "kroczace_lacznie")
    proby = []
    for folder in sorted(PRZEBIEGI.values()):
        plik = folder / "oceny.csv"
        if plik.exists():
            proby.extend(pd.read_csv(plik)["Sharpe"].dropna().tolist())
    sr = np.asarray(proby) / np.sqrt(365.25)
    dsr = []
    for nazwa in ("prosta", "sharpe"):
        for ziarno in range(10):
            k = odczytaj_krzywa(RAPORT / "2025" / f"ppo_{nazwa}_{ziarno}" / "equity.csv")
            for n in (1, 10, 100, len(sr), 1000):
                dsr.append({"nagroda": nazwa, "ziarno": ziarno, "N_zalozone": n,
                            "liczba_zarejestrowanych_ocen": len(sr),
                            "DSR_przyblizenie": zdeflowany_sharpe(zwroty_dzienne(k), sr, n)})
    tabela(pd.DataFrame(dsr), "dsr_wrazliwosc")


def wykresy_eksperymentow(frame):
    """Punkty to ziarna, a nie niezależne historie rynku ani przedział ufności."""
    fig, axes = plt.subplots(1, 3, figsize=(8.5, 4.8))
    miara = "zwrot całkowity [%]"
    hist = frame[(frame.rodzaj == "historia") & (frame.ocena == "walidacja")]
    for x, wariant in enumerate(("5lat", "15lat")):
        v = hist[hist.wariant == wariant][miara].to_numpy()
        axes[0].scatter(x + np.linspace(-.12, .12, len(v)), v, color="#2878b5")
        axes[0].plot([x - .2, x + .2], [np.median(v)] * 2, color="black")
    axes[0].set_xticks([0, 1], ["od 07.2021", "od 07.2011"])
    axes[0].set_title("Początek historii\n300 tys. kroków")
    dlugosc = frame[frame.rodzaj == "dlugosc"].copy()
    dlugosc["prog"] = dlugosc.podtyp.str.replace("krok_", "").astype(int)
    for ziarno, dane in dlugosc.groupby("ziarno"):
        dane = dane.sort_values("prog")
        axes[1].plot(dane.prog / 1e6, dane[miara], marker="o", label=f"ziarno {ziarno}")
    axes[1].set_xlabel("Planowany budżet [mln kroków]")
    axes[1].set_title("Kontynuacja tego\nsamego uczenia")
    axes[1].legend(fontsize=10)
    final = frame[(frame.rodzaj == "finalny") & (frame.nagroda == "prosta") &
                  (frame.podtyp == ".") & (frame.ziarno < 5)]
    wielo = frame[(frame.rodzaj == "wielo") & (frame.podtyp == ".")]
    grupy = [final, wielo[wielo.budzet == 1_000_000], wielo[wielo.budzet == 3_000_000]]
    for x, dane in enumerate(grupy):
        v = dane[miara].to_numpy()
        axes[2].scatter(x + np.linspace(-.12, .12, len(v)), v, color="#2a9d8f")
        axes[2].plot([x - .2, x + .2], [np.median(v)] * 2, color="black")
    axes[2].set_xticks(range(3), ["złoto\n1 mln", "3 instr.\n1 mln", "3 instr.\n3 mln"])
    axes[2].set_title("Selekcja na złocie\nziarna 0–4")
    for ax in axes:
        ax.set_ylabel("Zwrot na walidacji 2025 [%]")
        ax.grid(axis="y", alpha=.2)
    fig.tight_layout()
    fig.savefig(RAPORT / "eksperymenty_uczenia.png", dpi=170)
    plt.close(fig)

    koszty_df = pd.read_csv(RAPORT / "wrazliwosc_kosztow_mediany.csv")
    fig, axes = plt.subplots(2, 2, figsize=(8.5, 6.2))
    nazwy = {"spread_mnoznik": "Mnożnik spreadu", "prowizja_jednostronna": "Prowizja na stronę [%]",
             "poslizg_usd_jednostronny": "Poślizg [USD]", "swap_dzienny": "Finansowanie dzienne [%]"}
    for ax, (koszt, podpis) in zip(axes.flat, nazwy.items()):
        for model, dane in koszty_df[koszty_df.koszt == koszt].groupby("model"):
            dane = dane.sort_values("wartosc")
            x = dane.wartosc * (100 if koszt in ("prowizja_jednostronna", "swap_dzienny") else 1)
            ax.plot(x, dane[miara], marker="o", label=model)
        ax.axhline(0, color="black", linewidth=.7)
        ax.set_xlabel(podpis)
        ax.set_ylabel("Mediana zwrotu 2025 [%]")
        ax.grid(alpha=.2)
    axes[0, 0].legend(fontsize=10)
    fig.suptitle("Wrażliwość zamrożonych polityk; jeden koszt zmieniany naraz")
    fig.tight_layout()
    fig.savefig(RAPORT / "koszty_walidacja.png", dpi=170)
    plt.close(fig)


def main():
    global BADANIA, RAPORT, PRZEBIEGI
    parser = argparse.ArgumentParser(description=__doc__)
    tryb = parser.add_mutually_exclusive_group()
    tryb.add_argument("--tylko-zebranie", action="store_true",
                        help="Użyj już obliczonych ocen końcowych i scenariuszy kosztów")
    tryb.add_argument("--tylko-weryfikacja", action="store_true",
                      help="Sprawdź protokół, dane i sumy plików bez żadnego zapisu")
    parser.add_argument("--katalog-wynikow", type=Path, default=RESULTS)
    parser.add_argument("--baza-zachowanych-wynikow", type=Path,
                        help="Starsza seria; tylko nieobjęte błędem przebiegi prosta, odczyt bez zmian")
    args = parser.parse_args()
    BADANIA, RAPORT = args.katalog_wynikow / "badania", args.katalog_wynikow / "raport"
    liczba_plikow = sprawdz_manifest_raportu(RAPORT)
    if args.tylko_weryfikacja:
        protokol = sprawdz_artefakty_badan(BADANIA)
        print(f"Zweryfikowano {len(protokol['plan'])} jednostek; "
              f"pliki manifestu raportu: {liczba_plikow}; niczego nie zapisano", flush=True)
        return
    zachowane = (None if args.baza_zachowanych_wynikow is None
                 else args.baza_zachowanych_wynikow / "badania")
    protokol, PRZEBIEGI, kolekcja = utworz_kolekcje(BADANIA, zachowane)
    if args.tylko_zebranie:
        if liczba_plikow is None:
            raise RuntimeError("Zebranie wymaga istniejącego, zweryfikowanego manifestu raportu")
        kolekcja = sprawdz_tozsamosc_kolekcji(RAPORT, kolekcja)
        mediany = pd.read_csv(RAPORT / "porownanie_mediany.csv")
        koszty_df = pd.read_csv(RAPORT / "wrazliwosc_kosztow_wszystkie.csv")
        if len(koszty_df) != 21 * (4 + 5 + 3 + 6):
            raise RuntimeError("Niekompletna analiza kosztów")
    RAPORT.mkdir(parents=True, exist_ok=True)
    zapisz_json(RAPORT / "kolekcja_zrodlowa.json", kolekcja)
    frame = zestawienia()
    if not args.tylko_zebranie:
        mediany = ocena_koncowa()
        koszty()
    kroczace_i_dsr()
    wykresy_eksperymentow(frame)
    zapisz_json(RAPORT / "manifest.json", {"protokol": protokol["sygnatura"],
                "pliki_sha256": {str(p.relative_to(RAPORT)): hash_pliku(p)
                                 for p in sorted(RAPORT.rglob("*")) if p.is_file() and p.name != "manifest.json"}})
    print(mediany.to_string(index=False), flush=True)
    print("Gotowe: " + str(RAPORT), flush=True)


if __name__ == "__main__":
    main()
