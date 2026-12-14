"""Pobieranie NOWYCH danych złota: od 1 września 2026 do dnia uruchomienia badania.

Po co osobny skrypt, skoro jest download.py? Zamrożone dane kończą się
31 sierpnia 2026 i na nich policzono wszystkie dotychczasowe wyniki. Nie chcę
dopisywać nic do tamtego katalogu, bo sumy kontrolne w protokołach przestałyby
się zgadzać, a ktoś mógłby pomyśleć, że stare wyniki liczono na innych danych.

Dlatego nowe miesiące lądują w osobnym katalogu data/raw/m5_chunks_nowe.
To jest jedyny okres, którego nikt wcześniej nie oglądał przy projektowaniu
systemów - stanowi więc prawdziwy test na nowych danych.

Uruchomienie:
    .venv/bin/python -m src.gold.pobierz_nowe
"""

import datetime as dt

import dukascopy_python as dk
from dukascopy_python.instruments import INSTRUMENT_FX_METALS_XAU_USD

from .config import DATA_RAW, DATE_END
from .data import utc, wytnij_okres
from .download import STRONY, kolejne_miesiace

# Pierwszy dzień po zamrożonych danych i koniec nowego okresu (wyłącznie).
# 14.11.2026 to sobota - rynek złota jest zamknięty od piątku 22:00 UTC,
# więc mamy komplet notowań do piątkowego zamknięcia.
NOWE_OD = DATE_END
NOWE_DO = dt.datetime(2026, 11, 14)
KATALOG_NOWYCH = DATA_RAW / "m5_chunks_nowe"


def main():
    KATALOG_NOWYCH.mkdir(parents=True, exist_ok=True)
    for strona, typ in STRONY.items():
        for od, do in kolejne_miesiace(NOWE_OD, NOWE_DO):
            plik = KATALOG_NOWYCH / ("xauusd_m5_%s_%s.parquet" % (strona, od.strftime("%Y-%m")))
            if plik.exists():
                print("jest  ", plik.name)
                continue
            # Daty podajemy ze strefą UTC. Biblioteka traktuje datę bez strefy
            # jako czas lokalny komputera i ucięłaby dwie godziny z brzegu.
            df = dk.fetch(INSTRUMENT_FX_METALS_XAU_USD, dk.INTERVAL_MIN_5, typ,
                          utc(od).to_pydatetime(), utc(do).to_pydatetime(),
                          max_retries=7)
            df = wytnij_okres(df, od, do)
            df.to_parquet(plik)
            print("OK    %s %s: %d świec" % (strona, od.strftime("%Y-%m"), len(df)), flush=True)


if __name__ == "__main__":
    main()
