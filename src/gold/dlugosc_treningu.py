"""Czy 300 tysięcy kroków treningu wystarczy - badanie kontrolne.

Podejrzenie jest zasadne: pełny trening agenta trwał 68 sekund, a w literaturze
o uczeniu ze wzmocnieniem typowe budżety to miliony kroków. Jeżeli agent nie
zdążył się nauczyć, wszystkie wyniki go zaniżają.

Metoda: trenujemy JEDEN model coraz dłużej i mierzymy wynik na kolejnych progach.
Trening jest kontynuowany, a nie powtarzany od zera (`reset_num_timesteps=False`),
więc próg 3 mln to ten sam przebieg, który wcześniej minął 300 tys. Dzięki temu
widać krzywą uczenia, a nie trzy niezależne losowania.

Ocena na zbiorze WALIDACYJNYM (2025). Zbiór testowy został już wykorzystany
i nie wolno go użyć do rozstrzygania takich pytań.

Uruchomienie:
    .venv/bin/python -m src.gold.dlugosc_treningu
"""

import time

import numpy as np
import pandas as pd

from stable_baselines3 import PPO

from .config import RESULTS, SPLIT_TRAIN_END, SPLIT_VALID_END, WARIANTY_TRENINGU
from .metryki import policz_metryki
from .srodowisko import SrodowiskoHandlu
from .trening import (DLUGOSC_EPIZODU, MNOZNIK_STOPU,
                      normalizacja_ze_zbioru_uczacego, oceń, wczytaj)

# Progi, na których zatrzymujemy się i mierzymy. Ostatni jest dziesięciokrotnie
# wyższy od tego, którego użyto w badaniu głównym.
PROGI = [300_000, 1_000_000, 3_000_000]

ZIARNA = [0, 1, 2]


def main():
    poczatek = WARIANTY_TRENINGU["15lat"]

    print("Wczytuję dane...", flush=True)
    swiece_uczace, m5_uczace = wczytaj(poczatek.date(), SPLIT_TRAIN_END.date())
    swiece_wal, m5_wal = wczytaj(SPLIT_TRAIN_END.date(), SPLIT_VALID_END.date())

    normalizacja = normalizacja_ze_zbioru_uczacego(swiece_uczace, m5_uczace)

    print("Progi: %s, ziarna: %s\n" % (PROGI, ZIARNA), flush=True)

    wiersze = []

    for ziarno in ZIARNA:
        srodowisko = SrodowiskoHandlu(
            swiece_uczace, m5_uczace, normalizacja=normalizacja,
            mnoznik_stopu=MNOZNIK_STOPU, dlugosc_epizodu=DLUGOSC_EPIZODU,
            ziarno=ziarno,
        )
        model = PPO("MlpPolicy", srodowisko, seed=ziarno, verbose=0)

        wykonane = 0
        for prog in PROGI:
            start = time.time()
            model.learn(total_timesteps=prog - wykonane, reset_num_timesteps=False)
            wykonane = prog
            czas = time.time() - start

            transakcje, krzywa = oceń(model, swiece_wal, m5_wal, normalizacja,
                                     nagroda="prosta")
            metryki = policz_metryki(krzywa, transakcje, pd.Timedelta("1h"))

            wiersze.append({
                "ziarno": ziarno,
                "kroków": prog,
                "transakcji": len(transakcje),
                "zwrot [%]": metryki["zwrot całkowity [%]"],
                "oczekiwana [R]": metryki.get("oczekiwana wartość [R]", np.nan),
                "Sharpe": metryki["Sharpe"],
                "obsunięcie [%]": metryki["maks. obsunięcie [%]"],
                "czas etapu [s]": round(czas),
            })

            print("  ziarno %d, %9d kroków: %4d transakcji, zwrot %+7.2f%%, "
                  "oczek. %+.4f R  (%.0f s)"
                  % (ziarno, prog, len(transakcje), metryki["zwrot całkowity [%]"],
                     wiersze[-1]["oczekiwana [R]"], czas), flush=True)

        print(flush=True)

    tabela = pd.DataFrame(wiersze)

    print("=" * 90)
    print(tabela.to_string(index=False))

    print("\nPodsumowanie po progach (mediana z trzech ziaren):")
    podsumowanie = tabela.groupby("kroków").agg({
        "zwrot [%]": ["median", "min", "max"],
        "oczekiwana [R]": "median",
        "transakcji": "median",
    }).round(3)
    print(podsumowanie.to_string())

    RESULTS.mkdir(parents=True, exist_ok=True)
    tabela.to_csv(RESULTS / "dlugosc_treningu.csv", index=False)
    print("\nZapisane: results/dlugosc_treningu.csv")


if __name__ == "__main__":
    main()
