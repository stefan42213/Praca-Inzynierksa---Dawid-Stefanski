"""Porównanie dwóch funkcji nagrody - zwykłej i różnicowego wskaźnika Sharpe'a.

Plan zadań wymienia to porównanie wprost:

    "Zaprojektować funkcję nagrody: zmiana kapitału pomniejszona o koszty.
     Warto porównać z wariantem karzącym za zmienność (różnicowy wskaźnik
     Sharpe'a) - w literaturze jest to jeden z głównych wątków projektowych."

Notatki z literatury nazywają je "gotowym, wartościowym podrozdziałem".

Rzecz w tym, że zwykła nagroda premiuje każdy zysk tak samo, więc agent nie ma
powodu unikać zmienności. Dwie strategie o identycznym zysku, ale zupełnie różnym
przebiegu, zbierają tę samą sumę nagród. Różnicowy wskaźnik Sharpe'a premiuje
zysk, który POPRAWIA stosunek zwrotu do ryzyka - agent maksymalizując sumę nagród
maksymalizuje wprost wskaźnik Sharpe'a.

Wszystko poza funkcją nagrody jest identyczne: te same dane, te same ziarna,
ta sama liczba kroków, ten sam silnik symulacji.

Ocena na zbiorze WALIDACYJNYM (2025). Zbiór testowy został już wykorzystany.

Uruchomienie:
    .venv/bin/python -m src.gold.porownanie_nagrod
    .venv/bin/python -m src.gold.porownanie_nagrod --kroki 1000000
"""

import sys
import time

import numpy as np
import pandas as pd

from .config import RESULTS, SPLIT_TRAIN_END, SPLIT_VALID_END, WARIANTY_TRENINGU
from .metryki import policz_metryki
from .srodowisko import NAGRODA_PROSTA, NAGRODA_SHARPE
from .trening import normalizacja_ze_zbioru_uczacego, oceń, wczytaj, wytrenuj

ZIARNA = [0, 1, 2, 3, 4]
KROKOW_DOMYSLNIE = 1_000_000


def czytaj_kroki():
    if "--kroki" not in sys.argv:
        return KROKOW_DOMYSLNIE
    return int(sys.argv[sys.argv.index("--kroki") + 1])


def main():
    krokow = czytaj_kroki()
    poczatek = WARIANTY_TRENINGU["15lat"]

    print("Porównanie funkcji nagrody: %d kroków, ziarna %s" % (krokow, ZIARNA),
          flush=True)

    swiece_uczace, m5_uczace = wczytaj(poczatek.date(), SPLIT_TRAIN_END.date())
    swiece_wal, m5_wal = wczytaj(SPLIT_TRAIN_END.date(), SPLIT_VALID_END.date())
    normalizacja = normalizacja_ze_zbioru_uczacego(swiece_uczace, m5_uczace)

    wiersze = []

    for nazwa_nagrody in (NAGRODA_PROSTA, NAGRODA_SHARPE):
        print("\n=== nagroda: %s ===" % nazwa_nagrody, flush=True)

        for ziarno in ZIARNA:
            start = time.time()
            model, _ = wytrenuj(swiece_uczace, m5_uczace, normalizacja, ziarno,
                                krokow, nagroda=nazwa_nagrody)

            transakcje, krzywa = oceń(model, swiece_wal, m5_wal, normalizacja,
                                     nagroda=nazwa_nagrody)
            metryki = policz_metryki(krzywa, transakcje, pd.Timedelta("1h"))

            wiersze.append({
                "nagroda": nazwa_nagrody,
                "ziarno": ziarno,
                "transakcji": len(transakcje),
                "zwrot [%]": metryki["zwrot całkowity [%]"],
                "oczekiwana [R]": metryki.get("oczekiwana wartość [R]", np.nan),
                "Sharpe": metryki["Sharpe"],
                "obsunięcie [%]": metryki["maks. obsunięcie [%]"],
            })

            print("  ziarno %d: %4d transakcji, zwrot %+7.2f%%, Sharpe %+.3f, "
                  "obsunięcie %+.2f%%  (%.0f s)"
                  % (ziarno, len(transakcje), metryki["zwrot całkowity [%]"],
                     metryki["Sharpe"], metryki["maks. obsunięcie [%]"],
                     time.time() - start), flush=True)

    tabela = pd.DataFrame(wiersze)

    print("\n" + "=" * 80)
    print(tabela.to_string(index=False))

    print("\nMediana i rozrzut po ziarnach:")
    podsumowanie = tabela.groupby("nagroda").agg({
        "zwrot [%]": ["median", "min", "max"],
        "Sharpe": "median",
        "obsunięcie [%]": ["median", "min"],
        "transakcji": "median",
    }).round(3)
    print(podsumowanie.to_string())

    print("\nCzego się spodziewamy: nagroda ze wskaźnikiem Sharpe'a powinna dać")
    print("PŁYTSZE OBSUNIĘCIE i wyższy Sharpe, niekoniecznie wyższy zwrot -")
    print("bo tego właśnie od niej wymagamy.")

    RESULTS.mkdir(parents=True, exist_ok=True)
    tabela.to_csv(RESULTS / "porownanie_nagrod.csv", index=False)
    print("\nZapisane: results/porownanie_nagrod.csv")


if __name__ == "__main__":
    main()
