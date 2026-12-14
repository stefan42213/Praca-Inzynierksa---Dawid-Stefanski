"""Trening agenta zgodnie z zaleceniami literatury - wersja końcowa.

Zbiera w jedno wszystkie poprawki, jakie wyszły z audytu (`11_audyt_kompletnosci.md`):

1. DZIESIĘĆ ZIAREN LOSOWYCH zamiast pięciu. Théate i Ernst uśredniają po
   pięćdziesięciu przebiegach i nazywają wariancję kluczowym ograniczeniem
   swojego algorytmu; notatki z literatury zalecają "minimum pięć, lepiej
   dziesięć". Raportujemy medianę i rozrzut, nigdy najlepszy przebieg.

2. WYBÓR MODELU NA ZBIORZE WALIDACYJNYM zamiast brania ostatniego kroku.
   Badanie kontrolne pokazało, że wydłużanie treningu nie poprawia wyniku
   systematycznie - agent błądzi po politykach o zbliżonej jakości, więc model
   z ostatniego kroku jest losowaniem. Oceniamy co 50 tysięcy kroków i zachowujemy
   najlepszy.

3. OBIE FUNKCJE NAGRODY. Plan zadań wymienia porównanie wprost, a notatki
   nazywają je "gotowym, wartościowym podrozdziałem".

UWAGA METODYCZNA, do napisania w pracy wprost: zbiór walidacyjny jest tu użyty
do wyboru modelu. Jest to jego właściwe przeznaczenie, ale po tym zabiegu wynik
na zbiorze walidacyjnym przestaje być oceną bezstronną. Bezstronne pozostają
wyłącznie walidacja krocząca i zbiór testowy.

Uruchomienie:
    .venv/bin/python -m src.gold.trening_finalny
    .venv/bin/python -m src.gold.trening_finalny --kroki 500000 --ziarna 3
"""

import sys

import numpy as np
import pandas as pd

from .config import RESULTS, SPLIT_TRAIN_END, SPLIT_VALID_END, WARIANTY_TRENINGU
from .metryki import policz_metryki
from .srodowisko import NAGRODA_PROSTA, NAGRODA_SHARPE
from .trening import (normalizacja_ze_zbioru_uczacego, oceń, wczytaj,
                      wytrenuj_z_wyborem_modelu)

KROKOW = 1_000_000
LICZBA_ZIAREN = 10
CO_ILE_OCENA = 50_000


def czytaj(nazwa, domyslnie):
    if nazwa not in sys.argv:
        return domyslnie
    return int(sys.argv[sys.argv.index(nazwa) + 1])


def main():
    krokow = czytaj("--kroki", KROKOW)
    ziarna = list(range(czytaj("--ziarna", LICZBA_ZIAREN)))

    poczatek = WARIANTY_TRENINGU["15lat"]

    print("Trening końcowy: %d kroków, %d ziaren, ocena co %d kroków"
          % (krokow, len(ziarna), CO_ILE_OCENA), flush=True)
    print("Przebiegów łącznie: %d\n" % (len(ziarna) * 2), flush=True)

    swiece_uczace, m5_uczace = wczytaj(poczatek.date(), SPLIT_TRAIN_END.date())
    swiece_wal, m5_wal = wczytaj(SPLIT_TRAIN_END.date(), SPLIT_VALID_END.date())
    normalizacja = normalizacja_ze_zbioru_uczacego(swiece_uczace, m5_uczace)

    wiersze = []

    for nagroda in (NAGRODA_PROSTA, NAGRODA_SHARPE):
        print("=== funkcja nagrody: %s ===" % nagroda, flush=True)

        for ziarno in ziarna:
            model, czas, najlepsza_nagroda = wytrenuj_z_wyborem_modelu(
                swiece_uczace, m5_uczace, swiece_wal, m5_wal, normalizacja,
                ziarno, krokow, nagroda=nagroda, co_ile=CO_ILE_OCENA,
            )

            transakcje, krzywa = oceń(model, swiece_wal, m5_wal, normalizacja,
                                     nagroda=nagroda)
            metryki = policz_metryki(krzywa, transakcje, pd.Timedelta("1h"))

            wiersze.append({
                "nagroda": nagroda,
                "ziarno": ziarno,
                "transakcji": len(transakcje),
                "zwrot [%]": metryki["zwrot całkowity [%]"],
                "oczekiwana [R]": metryki.get("oczekiwana wartość [R]", np.nan),
                "Sharpe": metryki["Sharpe"],
                "obsunięcie [%]": metryki["maks. obsunięcie [%]"],
                "czas [s]": round(czas),
            })

            print("  ziarno %2d: %4d transakcji, zwrot %+7.2f%%, Sharpe %+.3f, "
                  "obsunięcie %+6.2f%%  (%.0f s)"
                  % (ziarno, len(transakcje), metryki["zwrot całkowity [%]"],
                     metryki["Sharpe"], metryki["maks. obsunięcie [%]"], czas),
                  flush=True)

        print(flush=True)

    tabela = pd.DataFrame(wiersze)

    print("=" * 88)
    print(tabela.to_string(index=False))

    print("\nMediana i rozrzut po ziarnach:")
    podsumowanie = tabela.groupby("nagroda").agg({
        "zwrot [%]": ["median", "min", "max"],
        "Sharpe": "median",
        "obsunięcie [%]": ["median", "min"],
        "transakcji": "median",
    }).round(3)
    print(podsumowanie.to_string())

    print("\nCzego oczekujemy: nagroda ze wskaźnikiem Sharpe'a ma dać PŁYTSZE")
    print("obsunięcie i wyższy Sharpe, niekoniecznie wyższy zwrot - bo dokładnie")
    print("tego od niej wymagamy. Jeśli daje jedno i drugie, tym lepiej.")

    RESULTS.mkdir(parents=True, exist_ok=True)
    tabela.to_csv(RESULTS / "trening_finalny.csv", index=False)
    print("\nZapisane: results/trening_finalny.csv")
    print("Najlepsze modele: results/modele/ziarnoN_<nagroda>/best_model.zip")


if __name__ == "__main__":
    main()
