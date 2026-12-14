"""Badanie systemu wskaźnikowego na zbiorze uczącym.

Porównuje istniejące warstwy filtrów i zapisuje ich słabe punkty. Jest to
retrospektywna analiza, nie dowód kolejności pierwotnego odkrywania filtrów.

    punkt wyjścia   M15, stop 2 ATR  - wszystkie warianty tracą
    iteracja 1      szerszy stop     - koszt spreadu spada odwrotnie proporcjonalnie
    iteracja 2      interwał H1      - system wychodzi na plus
    iteracja 3      punkty swapowe   - i cały zysk znika

Analiza rozwoju korzysta ze zbioru uczącego; osobno raportowana jest walidacja.
Rok 2026 był wcześniej oglądany: jego ocena jest rekonstrukcją, nie nowym holdoutem.

Uruchomienie:
    .venv/bin/python -m src.gold.badanie_systemu
"""

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd

from .metryki import zwrot_calkowity, porownanie_sparowane

from .config import (DATA_PROCESSED, RESULTS, SPLIT_TRAIN_END, SPLIT_VALID_END,
                     TRAIN_START)
from .data import czy_w_sesji
from .indicators import dodaj_wskazniki
from .metryki import (czy_przewaga_istotna, krzywa_dzienna, policz_metryki,
                      porownaj)
from .symulacja import uruchom_symulacje
from .system import WARIANTY, dodaj_trend_z_h1
from .testy_srodowiska import kup_i_trzymaj
from .zbiory import wczytaj_rynek

PLIKI = {"M15": "xauusd_m15.parquet", "H1": "xauusd_h1.parquet"}
DLUGOSC = {"M15": pd.Timedelta("15min"), "H1": pd.Timedelta("1h")}


def wczytaj(interwal, od, do):
    """Świece wybranego interwału z kompletem wskaźników, plus dane M5."""
    return wczytaj_rynek(od, do, interwal)


def zbadaj(swiece, m5, interwal, mnoznik, swap=0.0, z_benchmarkiem=True):
    """Przepuszcza wszystkie warianty systemu przez ten sam silnik."""
    w_sesji = czy_w_sesji(swiece.index)
    poczatek, koniec = swiece.index[0], swiece.index[-1]

    metryki, rejestry, krzywe = {}, {}, {}

    for nazwa, zbuduj_sygnaly in WARIANTY.items():
        transakcje, kapital = uruchom_symulacje(
            swiece, zbuduj_sygnaly(swiece), m5, w_sesji,
            mnoznik_stopu=mnoznik, swap=swap,
        )
        krzywa = krzywa_dzienna(kapital, poczatek, koniec)

        metryki[nazwa] = policz_metryki(krzywa, transakcje, DLUGOSC[interwal], nazwa=nazwa)
        rejestry[nazwa] = transakcje
        krzywe[nazwa] = krzywa

    if z_benchmarkiem:
        bh = krzywa_dzienna(kup_i_trzymaj(swiece), swiece.index[0], swiece.index[-1])
        metryki["kup i trzymaj"] = policz_metryki(bh, nazwa="kup i trzymaj")
        krzywe["kup i trzymaj"] = bh

    return metryki, rejestry, krzywe


def skrot(metryki):
    """Kilka najważniejszych liczb, żeby dało się porównać konfiguracje jednym rzutem oka."""
    wiersze = ["liczba transakcji", "transakcji zyskownych [%]",
               "oczekiwana wartość [R]", "zwrot całkowity [%]",
               "maks. obsunięcie [%]", "Sharpe"]

    tabela = porownaj(**metryki)
    return tabela.loc[[w for w in wiersze if w in tabela.index]]


def wrazliwosc_na_swap(swiece, m5, interwal, mnoznik, wariant="V3"):
    """Przy jakiej stawce punktów swapowych system przestaje zarabiać.

    Odpowiedź w tej formie jest mocniejsza niż dobranie jednej, arbitralnej
    wartości - pokazuje margines bezpieczeństwa zamiast go zakładać.
    """
    w_sesji = czy_w_sesji(swiece.index)
    poczatek, koniec = swiece.index[0], swiece.index[-1]
    sygnaly = WARIANTY[wariant](swiece)

    wiersze = []
    for stawka in [0.0, 0.00005, 0.0001, 0.00015, 0.0002, 0.0003]:
        transakcje, kapital = uruchom_symulacje(
            swiece, sygnaly, m5, w_sesji, mnoznik_stopu=mnoznik, swap=stawka,
        )
        krzywa = krzywa_dzienna(kapital, poczatek, koniec)

        wiersze.append({
            "stawka za dobę [%]": round(stawka * 100, 4),
            "zwrot całkowity [%]": round(zwrot_calkowity(krzywa) * 100, 2),
            "oczekiwana wartość [R]": round(float(transakcje["zysk_w_R"].mean()), 4),
            "koszt swapów [USD]": round(float(transakcje["koszt_swapu"].sum()), 0),
        })

    return pd.DataFrame(wiersze).set_index("stawka za dobę [%]")


def najgorsze_transakcje(transakcje, ile=15):
    """Kilkanaście najgorszych transakcji ze stanem wskaźników przy wejściu."""
    kolumny = ["wejscie", "kierunek", "zysk_w_R"]
    kolumny += [k for k in transakcje.columns if k.startswith("we_")]
    return transakcje.nsmallest(ile, "zysk").loc[:, kolumny]


def porownaj_wygrane_z_przegranymi(transakcje):
    """Średni stan wskaźników przy wejściu: transakcje zyskowne kontra stratne.

    Kolumna, która wyraźnie się różni, jest kandydatem na filtr. Gdy wszystkie
    wyglądają tak samo, znaczy to, że te wskaźniki nie odróżniają dobrych wejść
    od złych - i to też jest wynik warty zapisania w pracy.
    """
    kolumny = [k for k in transakcje.columns if k.startswith("we_")]
    if not kolumny or len(transakcje) == 0:
        return pd.DataFrame()

    zyskowne = transakcje[transakcje["zysk"] > 0][kolumny].mean(numeric_only=True)
    stratne = transakcje[transakcje["zysk"] < 0][kolumny].mean(numeric_only=True)

    return pd.DataFrame({
        "zyskowne": zyskowne,
        "stratne": stratne,
        "różnica": zyskowne - stratne,
    }).round(4)


def narysuj_krzywe(krzywe, tytul, nazwa_pliku):
    fig, ax = plt.subplots(figsize=(12, 6))

    for nazwa, krzywa in krzywe.items():
        gruba = 2.0 if nazwa == "kup i trzymaj" else 1.2
        ax.plot(krzywa.index, krzywa, label=nazwa, linewidth=gruba)

    ax.set_yscale("log")
    ax.set_title(tytul)
    ax.set_xlabel("data")
    ax.set_ylabel("kapitał [USD], skala logarytmiczna")
    ax.grid(alpha=0.3, which="both")
    ax.legend()

    fig.tight_layout()
    sciezka = RESULTS / "figures" / nazwa_pliku
    sciezka.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(sciezka, dpi=150)
    plt.close(fig)
    return sciezka


def main():
    RESULTS.mkdir(parents=True, exist_ok=True)
    od, do = TRAIN_START.date(), SPLIT_TRAIN_END.date()
    print("Zbiór uczący: %s - %s\n" % (od, do))

    # --- punkt wyjścia: M15, stop 2 ATR ---
    print("[1] Punkt wyjścia: M15, stop 2 ATR")
    m15, m5 = wczytaj("M15", od, do)
    metryki_m15, rejestry_m15, krzywe_m15 = zbadaj(m15, m5, "M15", mnoznik=2.0)
    print(skrot(metryki_m15).to_string())
    porownaj(**metryki_m15).to_csv(RESULTS / "system_m15_stop2.csv")

    # Rejestry z punktu wyjścia też zapisujemy - to na nich policzone jest
    # rozłożenie straty na przewagę brutto i koszty (iteracja 1 w dokumentacji).
    for nazwa, rejestr in rejestry_m15.items():
        if len(rejestr):
            rejestr.to_csv(RESULTS / ("transakcje_%s_m15_uczacy.csv" % nazwa),
                           index=False)

    # --- po dwóch iteracjach: H1, stop 4 ATR ---
    print("\n[2] Po iteracjach: H1, stop 4 ATR")
    h1, _ = wczytaj("H1", od, do)
    metryki_h1, rejestry_h1, krzywe_h1 = zbadaj(h1, m5, "H1", mnoznik=4.0)
    print(skrot(metryki_h1).to_string())
    porownaj(**metryki_h1).to_csv(RESULTS / "system_h1_stop4.csv")

    sciezka = narysuj_krzywe(
        krzywe_h1,
        "Warianty systemu na zbiorze uczącym (H1, stop 4 ATR)",
        "krzywe_kapitalu_uczacy.png",
    )

    # --- iteracja 3: punkty swapowe ---
    print("\n[3] Wrażliwość na punkty swapowe (wariant V3)")
    wrazliwosc = wrazliwosc_na_swap(h1, m5, "H1", mnoznik=4.0)
    print(wrazliwosc.to_string())
    wrazliwosc.to_csv(RESULTS / "wrazliwosc_na_swap.csv")

    # --- materiał do dalszych iteracji ---
    print("\n[4] Średni stan wskaźników: zyskowne kontra stratne (V3 na H1)")
    print(porownaj_wygrane_z_przegranymi(rejestry_h1["V3"]).to_string())

    for nazwa, rejestr in rejestry_h1.items():
        if len(rejestr):
            rejestr.to_csv(RESULTS / ("transakcje_%s_h1_uczacy.csv" % nazwa), index=False)

    # --- czy ta przewaga w ogóle jest istotna ---
    print("\n[5] Istotność statystyczna przewagi (H1, stop 4 ATR)")
    istotnosc = porownaj(**{
        nazwa: czy_przewaga_istotna(rejestry_h1[nazwa])
        for nazwa in WARIANTY if len(rejestry_h1[nazwa]) > 1
    })
    print(istotnosc.to_string())
    istotnosc.to_csv(RESULTS / "istotnosc_przewagi.csv")

    # --- wybór wariantu na zbiorze walidacyjnym ---
    print("\n[6] Zbiór walidacyjny (2025) - kontrola, nie strojenie")
    h1_wal, m5_wal = wczytaj("H1", SPLIT_TRAIN_END.date(), SPLIT_VALID_END.date())
    metryki_wal, _, _ = zbadaj(h1_wal, m5_wal, "H1", mnoznik=4.0)
    print(skrot(metryki_wal).to_string())
    porownaj(**metryki_wal).to_csv(RESULTS / "system_h1_walidacyjny.csv")

    print("\nZapisane do results/: system_m15_stop2.csv, system_h1_stop4.csv,")
    print("wrazliwosc_na_swap.csv, istotnosc_przewagi.csv,")
    print("system_h1_walidacyjny.csv, transakcje_V*_uczacy.csv")
    print("Wykres: %s" % sciezka)


if __name__ == "__main__":
    main()
