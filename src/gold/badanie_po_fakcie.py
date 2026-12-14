"""Analiza po fakcie (15.11.2026): linia sygnału MACD i zgodność trzech interwałów.

Po zakończeniu zamrożonej oceny (results/koncepcje_20261114) Dawid przekazał
notatki ze spotkania z promotorem:
    "Zmienić macd na line signal"
    "Łapać trend z H1, H4 i H24 - jak się nachodzą ze sobą, otwierać pozycje"

Obie zmiany dokładamy JAKO ANALIZĘ PO FAKCIE. Wszystkie okresy, łącznie
z nowymi danymi 09-11.2026, były już oglądane, więc wyniki tego modułu nie są
testem poza próbą i tak muszą być opisane w pracy. Zamrożonego kodu nie
zmieniamy - ten moduł tylko korzysta z niego.

Warianty:
    A-H1 zero   kierunek SMA(20)/SMA(200) z D1, wejście, gdy LINIA SYGNAŁU MACD
                na H1 przechodzi przez zero w kierunku trendu dziennego
    K3-H1       zgodność stanów D1 = H4 = H1 (bez M15), wejście po przecięciu
                MACD z linią sygnału na H1 zgodnym z trendem H1
    N+A zero    hybryda: agent jak N, ale wolno mu wejść tylko na sygnale A-H1 zero;
                do obserwacji dochodzi jedna cecha - ten sygnał

Uruchomienie:
    .venv/bin/python -m src.gold.badanie_po_fakcie --etap trening --procesy 10
    .venv/bin/python -m src.gold.badanie_po_fakcie --etap ocena --procesy 6
"""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import datetime as dt
import json
from pathlib import Path
import time

import numpy as np
import pandas as pd
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback

from . import trening  # noqa: F401  (torch.set_num_threads(1))
from .artefakty import hash_pliku, pochodzenie, wczytaj_model, zapisz_json, zapisz_model
from .badanie_koncepcji import (CO_ILE, DLUGOSC_EPIZODU, KATALOG_DOMYSLNY, KOD_OBLICZEN,
                                KROKI, LOSOWAN_KONTROLI, OKRESY, SCENARIUSZE, ZIARNA,
                                interwal_algorytmu, mediany, ocen_algorytm, zapisz_wynik)
from .config import ROOT
from .data import czy_w_sesji
from .koncepcje import STOP_H1, wczytaj_okres as wczytaj_okres_koncepcji
from .metryki import (krzywa_dzienna, policz_metryki, porownanie_sparowane,
                      wskaznik_sharpea, zwrot_calkowity, zwroty_dzienne)
from .srodowisko import DLUGOSC_OKNA, policz_normalizacje
from .srodowisko_koncepcji import SrodowiskoKoncepcji
from .symulacja import uruchom_symulacje
from .testy_srodowiska import kup_i_trzymaj

KATALOG = ROOT / "results" / "koncepcje_po_fakcie_20261115"
ZAMROZONE = KATALOG_DOMYSLNY
SYGNAL_ZERO = "sygnal_A_H1_zero"
SYGNAL_K3 = "sygnal_K3_H1"


def wczytaj_okres(od, do):
    """Świece H1 z kompletem cech plus sygnał K3 (liczony z kolumn już przyczynowych)."""
    swiece, m5 = wczytaj_okres_koncepcji(od, do)
    wyzwalacz = swiece["przeciecie_h1"]
    zgodne = ((swiece["trend_h1"] == wyzwalacz) & (swiece["stan_d1"] == wyzwalacz)
              & (swiece["stan_h4"] == wyzwalacz))
    swiece[SYGNAL_K3] = wyzwalacz.where(zgodne & (wyzwalacz != 0), 0.0)
    return swiece, m5


def ocen_k3(od, do, **koszty):
    swiece, m5 = wczytaj_okres(od, do)
    transakcje, kapital = uruchom_symulacje(swiece, swiece[SYGNAL_K3], m5,
                                            czy_w_sesji(swiece.index),
                                            mnoznik_stopu=STOP_H1, **koszty)
    return transakcje, krzywa_dzienna(kapital, swiece.index[0], swiece.index[-1])


def ocen_alg(nazwa, od, do, **koszty):
    if nazwa == "K3-H1":
        return ocen_k3(od, do, **koszty)
    transakcje, krzywa, _, _ = ocen_algorytm(nazwa, od, do, **koszty)
    return transakcje, krzywa


ALGORYTMY = {"A-H1 zero": "A-H1 zero sygnału", "K3-H1": "K3-H1", "A-H1": "A-H1"}


# --- hybryda na sygnale linii zerowej ----------------------------------------

class SrodowiskoZero(SrodowiskoKoncepcji):
    """N+A z maską na sygnale A-H1 zero i jedną dodatkową cechą (tym sygnałem).

    Cechy agenta N zostają bez zmian, a dochodzi do nich flaga sygnału, żeby
    agent wiedział, kiedy jego decyzja ma skutek - tak samo jak w N+A, gdzie
    flagą jest sygnał A-H1.
    """

    def __init__(self, swiece, m5, *args, maska=None, **kwargs):
        super().__init__(swiece, m5, *args, maska=None, **kwargs)
        if maska == "sygnal_zero":
            self.maska = maska
            self._dozwolone = swiece[SYGNAL_ZERO].fillna(0.0).to_numpy(dtype=float)
        elif maska is not None:
            raise ValueError("Nieznana maska: %r" % (maska,))

    def _przygotuj_cechy(self):
        cechy = super()._przygotuj_cechy()
        cechy["sygnal_A_zero"] = self.swiece[SYGNAL_ZERO].fillna(0.0)
        return cechy


def normalizacja(swiece, m5):
    wzorzec = SrodowiskoZero(swiece, m5, mnoznik_stopu=STOP_H1)
    return policz_normalizacje(wzorzec.cechy, np.diff(np.log(swiece["close"].to_numpy())))


def ocen_agenta(model, swiece, m5, norm, maska="sygnal_zero", **koszty):
    srodowisko = SrodowiskoZero(swiece, m5, normalizacja=norm, mnoznik_stopu=STOP_H1,
                                nagroda="prosta", maska=maska, **koszty)
    obserwacja, _ = srodowisko.reset()
    koniec = False
    while not koniec:
        akcja, _ = model.predict(obserwacja, deterministic=True)
        obserwacja, _, koniec, _, _ = srodowisko.step(int(akcja))
    krzywa = krzywa_dzienna(srodowisko.krzywa_kapitalu(), swiece.index[0], swiece.index[-1])
    return srodowisko.rejestr_transakcji(), krzywa


class Wybor(BaseCallback):
    """Ta sama procedura co w zamrożonym badaniu: co 50 tys. kroków, Sharpe 2025."""

    def __init__(self, swiece, m5, norm, katalog, co_ile):
        super().__init__()
        self.swiece, self.m5, self.norm = swiece, m5, norm
        self.katalog, self.co_ile = Path(katalog), co_ile
        self.najlepszy, self.najlepszy_krok, self.oceny = -np.inf, None, []

    def ocen_teraz(self):
        transakcje, krzywa = ocen_agenta(self.model, self.swiece, self.m5, self.norm)
        sharpe = wskaznik_sharpea(zwroty_dzienne(krzywa))
        wynik = sharpe if np.isfinite(sharpe) else -np.inf
        self.oceny.append({"krok": self.num_timesteps, "Sharpe": sharpe,
                           "zwrot [%]": zwrot_calkowity(krzywa) * 100,
                           "transakcji": len(transakcje)})
        if self.najlepszy_krok is None or wynik > self.najlepszy:
            self.najlepszy, self.najlepszy_krok = wynik, self.num_timesteps
            self.model.save(self.katalog / "best_model.zip")

    def _on_step(self):
        if self.num_timesteps % self.co_ile == 0:
            self.ocen_teraz()
        return True

    def _on_training_end(self):
        if not self.oceny or self.oceny[-1]["krok"] != self.num_timesteps:
            self.ocen_teraz()
        pd.DataFrame(self.oceny).to_csv(self.katalog / "oceny.csv", index=False)


def trenuj(spec):
    katalog = KATALOG / "badania" / spec["id"]
    if (katalog / "zakonczone.json").exists():
        return {"id": spec["id"], "status": "wznowione"}
    katalog.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    uczace, m5 = wczytaj_okres(*OKRESY["rozwoj"])
    walid, m5_walid = wczytaj_okres(*OKRESY["walidacja"])
    norm = normalizacja(uczace, m5)
    srodowisko = SrodowiskoZero(uczace, m5, normalizacja=norm, mnoznik_stopu=STOP_H1,
                                dlugosc_epizodu=min(DLUGOSC_EPIZODU, len(uczace) - DLUGOSC_OKNA),
                                ziarno=spec["ziarno"], nagroda="prosta", maska="sygnal_zero")
    kontrola = Wybor(walid, m5_walid, norm, katalog, spec["co_ile"])
    model = PPO("MlpPolicy", srodowisko, seed=spec["ziarno"], verbose=0, device="cpu")
    model.learn(total_timesteps=spec["kroki"], callback=kontrola)
    najlepszy = PPO.load(katalog / "best_model.zip", device="cpu")
    zapisz_model(najlepszy, katalog / "best_model.zip", norm, **spec,
                 wybrany_krok=kontrola.najlepszy_krok, kryterium="Sharpe dzienny equity, 2025")
    czas = time.monotonic() - start
    zapisz_json(katalog / "zakonczone.json", {"spec": spec, "czas_s": czas,
                                              "pliki_sha256": {p.name: hash_pliku(p) for p in katalog.iterdir()
                                                               if p.is_file()}})
    return {"id": spec["id"], "status": "gotowe", "czas_s": round(czas)}


def plan():
    return [dict(id="NplusA_zero_%d" % z, rodzina="N+A zero", maska="sygnal_zero", ziarno=z,
                 nagroda="prosta", kroki=KROKI, co_ile=CO_ILE) for z in ZIARNA]


def etap_trening(procesy):
    KATALOG.mkdir(parents=True, exist_ok=True)
    zapisz_json(KATALOG / "plan.json", {"plan": plan(), "srodowisko": pochodzenie(),
                                         "status": "analiza po fakcie po obejrzeniu wszystkich okresów"})
    with ProcessPoolExecutor(max_workers=procesy) as pula:
        for licznik, f in enumerate(as_completed([pula.submit(trenuj, s) for s in plan()]), 1):
            print("[%d/%d] %s" % (licznik, len(ZIARNA), f.result()), flush=True)


# --- ocena -------------------------------------------------------------------

def krzywa_zamrozona(okres, nazwa_pliku, wzor):
    """Krzywa z zamrożonego raportu, dopasowana do indeksu krzywej `wzor`.

    Daty z CSV mogą mieć inną jednostkę czasu niż świeżo policzone, więc
    porównujemy je po dniach i przejmujemy indeks wzoru.
    """
    plik = ZAMROZONE / "raport" / okres / "bazowy" / ("%s_equity.csv" % nazwa_pliku)
    k = pd.read_csv(plik, index_col=0, parse_dates=True)["equity"]
    if not (pd.DatetimeIndex(k.index).normalize().strftime("%Y-%m-%d")
            == pd.DatetimeIndex(wzor.index).normalize().strftime("%Y-%m-%d")).all():
        raise ValueError("Zamrożona krzywa ma inne daty niż nowa")
    k.index = wzor.index
    k.attrs.update(wzor.attrs)
    return k


def kontrola_losowa(swiece, m5, czestosc, losowan, ziarno):
    losowe = np.random.default_rng(ziarno)
    sygnaly, sesja = swiece[SYGNAL_ZERO].fillna(0.0), czy_w_sesji(swiece.index)
    zwroty, liczby = [], []
    for _ in range(losowan):
        maska = losowe.random(len(sygnaly)) < czestosc
        t, kapital = uruchom_symulacje(swiece, sygnaly.where(maska, 0.0), m5, sesja,
                                       mnoznik_stopu=STOP_H1)
        zwroty.append(zwrot_calkowity(krzywa_dzienna(kapital, swiece.index[0], swiece.index[-1])))
        liczby.append(len(t))
    return np.array(zwroty), np.array(liczby)


def zadanie_kontroli(argument):
    okres, ziarno, liczba_agenta, zwrot = argument
    swiece, m5 = wczytaj_okres(*OKRESY[okres])
    dol, gora = 0.0, 1.0
    for krok in range(8):
        srodek = (dol + gora) / 2
        _, liczby = kontrola_losowa(swiece, m5, srodek, 40, ziarno * 100 + krok)
        dol, gora = (srodek, gora) if liczby.mean() < liczba_agenta else (dol, srodek)
    czestosc = (dol + gora) / 2
    losowe, liczby = kontrola_losowa(swiece, m5, czestosc, LOSOWAN_KONTROLI, ziarno)
    return {"okres": okres, "ziarno": ziarno, "transakcji agenta": liczba_agenta,
            "częstość akceptacji": czestosc, "transakcji losowych (średnio)": float(liczby.mean()),
            "zwrot agenta [%]": zwrot * 100, "mediana losowych [%]": float(np.median(losowe) * 100),
            "kwantyl agenta wśród losowych": float((losowe < zwrot).mean())}


def zadanie_okresu(argument):
    okres, scenariusz = argument
    od, do = OKRESY[okres]
    koszty = SCENARIUSZE[scenariusz]
    wyjscie = KATALOG / "raport" / okres / scenariusz
    wiersze, krzywe = [], {}
    for ramie, nazwa in ALGORYTMY.items():
        t, k = ocen_alg(nazwa, od, do, **koszty)
        wiersze.append({"ramię": ramie, "ziarno": None,
                        **policz_metryki(k, t, pd.Timedelta("1h")).to_dict()})
        krzywe[(ramie, None)] = k
        zapisz_wynik(wyjscie, ramie, t, k)
    if okres != "rozwoj":
        swiece, m5 = wczytaj_okres(od, do)
        for spec in plan():
            model, norm, _ = wczytaj_model(KATALOG / "badania" / spec["id"] / "best_model.zip")
            t, k = ocen_agenta(model, swiece, m5, norm, **koszty)
            wiersze.append({"ramię": "N+A zero", "ziarno": spec["ziarno"],
                            **policz_metryki(k, t, pd.Timedelta("1h")).to_dict()})
            krzywe[("N+A zero", spec["ziarno"])] = k
            zapisz_wynik(wyjscie, "N+A zero_%d" % spec["ziarno"], t, k)
        bh = krzywa_dzienna(kup_i_trzymaj(swiece), swiece.index[0], swiece.index[-1])
        wiersze.append({"ramię": "kup i trzymaj", "ziarno": None, **policz_metryki(bh).to_dict()})
        krzywe[("kup i trzymaj", None)] = bh
    tabela = pd.DataFrame(wiersze)
    tabela.insert(0, "okres", okres)
    tabela.insert(1, "scenariusz", scenariusz)
    porownania = []
    if scenariusz == "bazowy" and okres != "rozwoj":
        for z in ZIARNA:
            ka = krzywe[("N+A zero", z)]
            for nazwa, kb in [("A-H1 zero", krzywe[("A-H1 zero", None)]),
                              ("A-H1", krzywe[("A-H1", None)]),
                              ("N+A", krzywa_zamrozona(okres, "NplusA_%d" % z, ka)),
                              ("kup i trzymaj", krzywe[("kup i trzymaj", None)])]:
                porownania.append({"okres": okres, "porównanie": "N+A zero - " + nazwa, "ziarno": z,
                                   **porownanie_sparowane(ka, kb, dlugosc_bloku=10)})
        for a, b in [("A-H1 zero", "A-H1"), ("K3-H1", "A-H1"), ("A-H1 zero", "kup i trzymaj")]:
            porownania.append({"okres": okres, "porównanie": "%s - %s" % (a, b), "ziarno": None,
                               **porownanie_sparowane(krzywe[(a, None)], krzywe[(b, None)], dlugosc_bloku=10)})
    return tabela, pd.DataFrame(porownania)


def etap_ocena(procesy):
    modele = {s["id"]: hash_pliku(KATALOG / "badania" / s["id"] / "best_model.zip") for s in plan()}
    kod = {p.name: hash_pliku(p) for p in [Path(__file__)] + [ROOT / "src" / "gold" / n for n in KOD_OBLICZEN]}
    zapisz_json(KATALOG / "protokol.json", {
        "utworzono": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": "analiza po fakcie: wszystkie okresy, łącznie z 09-11.2026, były już oglądane",
        "modele_sha256": modele, "kod_sha256": kod, "srodowisko": pochodzenie()})
    raport = KATALOG / "raport"
    raport.mkdir(parents=True, exist_ok=True)
    zadania = [(o, s) for o in ("rozwoj", "walidacja", "rekonstrukcja", "nowe") for s in SCENARIUSZE]
    tabele, porownania = [], []
    with ProcessPoolExecutor(max_workers=procesy) as pula:
        for tabela, porownanie in pula.map(zadanie_okresu, zadania):
            print("gotowe:", tabela.okres.iloc[0], tabela.scenariusz.iloc[0], flush=True)
            tabele.append(tabela)
            porownania.append(porownanie)
        do_kontroli = [(t.okres.iloc[0], int(w["ziarno"]), int(w["liczba transakcji"]), w["zwrot całkowity [%]"] / 100)
                       for t in tabele if t.scenariusz.iloc[0] == "bazowy" and t.okres.iloc[0] != "rozwoj"
                       for _, w in t[t["ramię"] == "N+A zero"].iterrows()]
        kontrole = list(pula.map(zadanie_kontroli, do_kontroli))
    wszystko = pd.concat(tabele, ignore_index=True)
    wszystko.to_csv(raport / "wszystkie_przebiegi.csv", index=False)
    mediany(wszystko).to_csv(raport / "mediany.csv", index=False)
    pd.concat(porownania, ignore_index=True).to_csv(raport / "porownania_sparowane.csv", index=False)
    pd.DataFrame(kontrole).to_csv(raport / "kontrola_losowa.csv", index=False)
    roczne = []
    lata = [(str(r), f"{r}-01-01", f"{r + 1}-01-01") for r in range(2019, 2026)]
    lata += [("2026 (01-08)", *OKRESY["rekonstrukcja"]), ("2026 (09-11)", *OKRESY["nowe"])]
    for etykieta, od, do in lata:
        for ramie, nazwa in ALGORYTMY.items():
            t, k = ocen_alg(nazwa, od, do)
            roczne.append({"okres": etykieta, "algorytm": ramie,
                           **policz_metryki(k, t, pd.Timedelta("1h")).to_dict()})
    pd.DataFrame(roczne).to_csv(raport / "algorytmy_rok_po_roku.csv", index=False)
    zapisz_json(raport / "manifest.json", {"pliki_sha256": {
        str(p.relative_to(raport)): hash_pliku(p) for p in sorted(raport.rglob("*"))
        if p.is_file() and p.name != "manifest.json"}})
    print(mediany(wszystko)[["okres", "scenariusz", "ramię", "zwrot całkowity [%]",
                             "maks. obsunięcie [%]", "liczba transakcji"]].to_string(), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--etap", required=True, choices=["trening", "ocena"])
    parser.add_argument("--procesy", type=int, default=6)
    args = parser.parse_args()
    if args.etap == "trening":
        etap_trening(args.procesy)
    else:
        etap_ocena(args.procesy)


if __name__ == "__main__":
    main()
