"""Pomocnicze funkcje uczenia wieloinstrumentowego i archiwalny punkt wejścia.

Pełne wyniki v2 odtwarza `python -m src.gold.badania --profil pelny`.
Samodzielny main poniżej jest dawną procedurą (wybór według sumy nagród),
nie protokołem v2 z finansowym Sharpe'em. Nie używać go do tabel pracy.

HANDLUJEMY ZŁOTEM. Srebro i ropa pojawiają się tylko w treningu i nie trafiają
do żadnej tabeli wynikowej. Ocena, wybór modelu i wszystkie raportowane liczby
pochodzą ze złota.

Wpływ dodatkowych instrumentów jest hipotezą sprawdzaną empirycznie.
Aktualne wyniki znajdują się w results/v2/raport; nie gwarantują poprawy.

Porównujemy wprost dwa warianty: trening na samym złocie i trening na trzech
instrumentach, przy identycznej reszcie ustawień. Różnica jest odpowiedzią
na pytanie, czy zabieg działa.

Uruchomienie:
    .venv/bin/python -m src.gold.trening_wielo
    .venv/bin/python -m src.gold.trening_wielo --kroki 300000 --ziarna 3
"""

import sys

import numpy as np
import pandas as pd
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import EvalCallback
from stable_baselines3.common.monitor import Monitor

from .config import (DATA_PROCESSED, INSTRUMENTY_TRENINGOWE, RESULTS,
                     SPLIT_TRAIN_END, SPLIT_VALID_END, WARIANTY_TRENINGU)
from .indicators import dodaj_wskazniki
from .metryki import policz_metryki
from .srodowisko import NAGRODA_PROSTA, SrodowiskoHandlu, policz_normalizacje
from .srodowisko_wielo import SrodowiskoWieloinstrumentowe
from .system import dodaj_trend_z_h1
from .zbiory import wczytaj_rynek
from .trening import (DLUGOSC_EPIZODU, MNOZNIK_STOPU,
                      normalizacja_ze_zbioru_uczacego, oceń, wczytaj)

KROKOW = 1_000_000
LICZBA_ZIAREN = 5
CO_ILE_OCENA = 50_000


def wczytaj_pomocniczy(instrument, do):
    """Wczytuje instrument treningowy i przepuszcza przez ten sam potok cech
    co złoto - te same wskaźniki, ten sam filtr trendu z H1.

    Bez tego wektor obserwacji miałby inną długość i środowisko wieloinstrumentowe
    odrzuciłoby zestaw (jest na to test)."""
    plik_h1 = DATA_PROCESSED / ("%s_h1.parquet" % instrument)
    plik_m5 = DATA_PROCESSED / ("%s_m5.parquet" % instrument)

    if not plik_h1.exists():
        raise FileNotFoundError(
            "Brak przetworzonych danych dla %s. Uruchom:\n"
            "    .venv/bin/python -m src.gold.download --instrument %s\n"
            "    .venv/bin/python -m src.gold.przygotuj_dane --instrument %s"
            % (instrument, instrument, instrument)
        )

    return wczytaj_rynek(None, do, instrument=instrument)


def zbuduj_srodowiska(swiece_zloto, m5_zloto, ziarno, nagroda):
    """Jedno środowisko na instrument, każde z własną normalizacją.

    Normalizacja liczona osobno dla każdego instrumentu jest celowa: chodzi o to,
    żeby „wysokie RSI" albo „zmienność powyżej typowej" znaczyło to samo na
    złocie i na ropie. Wspólna normalizacja przenosiłaby różnice poziomów
    między instrumentami, a agent ma się uczyć wzorców, nie poziomów.
    """
    srodowiska = []
    opisy = []

    wzorzec = SrodowiskoHandlu(swiece_zloto, m5_zloto, mnoznik_stopu=MNOZNIK_STOPU)
    zwroty = np.diff(np.log(swiece_zloto["close"].to_numpy()))

    srodowiska.append(SrodowiskoHandlu(
        swiece_zloto, m5_zloto,
        normalizacja=policz_normalizacje(wzorzec.cechy, zwroty),
        mnoznik_stopu=MNOZNIK_STOPU, dlugosc_epizodu=DLUGOSC_EPIZODU,
        ziarno=ziarno, nagroda=nagroda,
    ))
    opisy.append("xauusd (%d świec)" % len(swiece_zloto))

    for instrument in INSTRUMENTY_TRENINGOWE:
        try:
            swiece, m5 = wczytaj_pomocniczy(instrument, SPLIT_TRAIN_END.date())
        except FileNotFoundError as brak:
            print("  pomijam %s: %s" % (instrument, str(brak).split("\n")[0]), flush=True)
            continue

        wzorzec = SrodowiskoHandlu(swiece, m5, mnoznik_stopu=MNOZNIK_STOPU)
        zwroty = np.diff(np.log(swiece["close"].to_numpy()))

        srodowiska.append(SrodowiskoHandlu(
            swiece, m5,
            normalizacja=policz_normalizacje(wzorzec.cechy, zwroty),
            mnoznik_stopu=MNOZNIK_STOPU, dlugosc_epizodu=DLUGOSC_EPIZODU,
            ziarno=ziarno, nagroda=nagroda,
        ))
        opisy.append("%s (%d świec)" % (instrument, len(swiece)))

    return srodowiska, opisy


def wytrenuj_na_wielu(srodowiska, srodowisko_oceny, ziarno, krokow, nazwa):
    """Trening na losowanych instrumentach, wybór modelu na złocie."""
    uczace = SrodowiskoWieloinstrumentowe(srodowiska, ziarno=ziarno)

    katalog = RESULTS / "modele_wielo" / ("ziarno%d_%s" % (ziarno, nazwa))
    kontrola = EvalCallback(
        Monitor(srodowisko_oceny), best_model_save_path=str(katalog),
        eval_freq=CO_ILE_OCENA, n_eval_episodes=1, deterministic=True, verbose=0,
    )

    model = PPO("MlpPolicy", uczace, seed=ziarno, verbose=0)
    model.learn(total_timesteps=krokow, callback=kontrola)

    najlepszy = katalog / "best_model.zip"
    if najlepszy.exists():
        model = PPO.load(najlepszy)

    return model, uczace.rozklad_epizodow()


def czytaj(nazwa, domyslnie):
    if nazwa not in sys.argv:
        return domyslnie
    return int(sys.argv[sys.argv.index(nazwa) + 1])


def main():
    krokow = czytaj("--kroki", KROKOW)
    ziarna = list(range(czytaj("--ziarna", LICZBA_ZIAREN)))

    poczatek = WARIANTY_TRENINGU["15lat"]

    print("Trening wieloinstrumentowy: %d kroków, %d ziaren" % (krokow, len(ziarna)),
          flush=True)
    print("Ocena i wybór modelu WYŁĄCZNIE na złocie.\n", flush=True)

    swiece_zloto, m5_zloto = wczytaj(poczatek.date(), SPLIT_TRAIN_END.date())
    swiece_wal, m5_wal = wczytaj(SPLIT_TRAIN_END.date(), SPLIT_VALID_END.date())
    normalizacja_zlota = normalizacja_ze_zbioru_uczacego(swiece_zloto, m5_zloto)

    wiersze = []

    for ziarno in ziarna:
        srodowiska, opisy = zbuduj_srodowiska(
            swiece_zloto, m5_zloto, ziarno, NAGRODA_PROSTA
        )
        if ziarno == ziarna[0]:
            print("Instrumenty treningowe: %s\n" % ", ".join(opisy), flush=True)

        srodowisko_oceny = SrodowiskoHandlu(
            swiece_wal, m5_wal, normalizacja=normalizacja_zlota,
            mnoznik_stopu=MNOZNIK_STOPU, nagroda=NAGRODA_PROSTA,
        )

        model, rozklad = wytrenuj_na_wielu(
            srodowiska, srodowisko_oceny, ziarno, krokow, "wielo"
        )

        transakcje, krzywa = oceń(model, swiece_wal, m5_wal, normalizacja_zlota,
                                 nagroda=NAGRODA_PROSTA)
        metryki = policz_metryki(krzywa, transakcje, pd.Timedelta("1h"))

        wiersze.append({
            "ziarno": ziarno,
            "transakcji": len(transakcje),
            "zwrot [%]": metryki["zwrot całkowity [%]"],
            "oczekiwana [R]": metryki.get("oczekiwana wartość [R]", np.nan),
            "Sharpe": metryki["Sharpe"],
            "obsunięcie [%]": metryki["maks. obsunięcie [%]"],
            "epizodów na instrument": list(rozklad),
        })

        print("  ziarno %d: %4d transakcji, zwrot %+7.2f%%, Sharpe %+.3f, "
              "obsunięcie %+6.2f%%   epizody %s"
              % (ziarno, len(transakcje), metryki["zwrot całkowity [%]"],
                 metryki["Sharpe"], metryki["maks. obsunięcie [%]"], list(rozklad)),
              flush=True)

    tabela = pd.DataFrame(wiersze)

    print("\n" + "=" * 88)
    print(tabela.to_string(index=False))

    print("\nMediana: zwrot %+.2f%%, Sharpe %+.3f, obsunięcie %+.2f%%"
          % (tabela["zwrot [%]"].median(), tabela["Sharpe"].median(),
             tabela["obsunięcie [%]"].median()))
    print("Rozrzut zwrotu: %.2f pkt proc."
          % (tabela["zwrot [%]"].max() - tabela["zwrot [%]"].min()))
    # Porównanie z treningiem na samym złocie musi dotyczyć TYCH SAMYCH ziaren
    # i tej samej funkcji nagrody, inaczej porównywalibyśmy dwie różne rzeczy.
    plik_odniesienia = RESULTS / "trening_finalny.csv"
    if plik_odniesienia.exists():
        odniesienie = pd.read_csv(plik_odniesienia)
        odniesienie = odniesienie[
            (odniesienie["nagroda"] == NAGRODA_PROSTA)
            & (odniesienie["ziarno"].isin(ziarna))
        ]
        if len(odniesienie):
            print("\n--- porównanie: te same ziarna, ta sama nagroda ---")
            print("%-28s %10s %10s %12s" % ("", "zwrot [%]", "Sharpe", "obsunięcie"))
            for etykieta, dane in [("tylko złoto", odniesienie), ("złoto + srebro + ropa", tabela)]:
                print("%-28s %10.2f %10.3f %12.2f"
                      % (etykieta, dane["zwrot [%]"].median(),
                         dane["Sharpe"].median(), dane["obsunięcie [%]"].median()))
            print("\nRozrzut zwrotu: tylko złoto %.2f pkt, wieloinstrumentowo %.2f pkt"
                  % (odniesienie["zwrot [%]"].max() - odniesienie["zwrot [%]"].min(),
                     tabela["zwrot [%]"].max() - tabela["zwrot [%]"].min()))
            print("\nSpodziewamy się głównie MNIEJSZEGO ROZRZUTU i płytszego obsunięcia -")
            print("regularyzacja ma stabilizować, niekoniecznie podnosić medianę.")
    else:
        print("\nBrak results/trening_finalny.csv - nie ma z czym porównać.")

    RESULTS.mkdir(parents=True, exist_ok=True)
    tabela.to_csv(RESULTS / "trening_wielo.csv", index=False)
    print("Zapisane: results/trening_wielo.csv")


if __name__ == "__main__":
    main()
