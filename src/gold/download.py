"""Pobieranie danych M5 złota (XAU/USD) z Dukascopy.

Pobieram osobno stronę kupna (bid) i sprzedaży (ask). Dzięki temu spread nie
jest zgadywany ani przyjmowany na oko, tylko odczytany z rynku - a karta pracy
wprost każe uwzględnić spread i koszty transakcyjne.

Ściągam miesiąc po miesiącu i każdy zapisuję od razu na dysk. Pobranie 15 lat
trwa dobrą godzinę i szkoda byłoby zaczynać od nowa, gdyby coś się urwało -
przy ponownym uruchomieniu skrypt pomija to, co już ma.

Ten sam skrypt pobiera instrumenty pomocnicze, na których agent jest DODATKOWO
uczony - srebro i ropę. Handlujemy wyłącznie złotem, ale trening na przekroju
kilku instrumentów ogranicza przeuczenie (patrz INSTRUMENTY_TRENINGOWE w config).

Uruchomienie:
    .venv/bin/python -m src.gold.download                 # złoto
    .venv/bin/python -m src.gold.download --instrument xagusd
    .venv/bin/python -m src.gold.download --instrument brent
"""

import datetime as dt
import sys
import time

import dukascopy_python as dk
from dukascopy_python import instruments as dk_instrumenty
from dukascopy_python.instruments import INSTRUMENT_FX_METALS_XAU_USD

from .config import (DATA_RAW, DATE_END, HISTORY_START, INSTRUMENTY_TRENINGOWE)
from .data import utc, wytnij_okres, wczytaj_strone


# Nazwa strony rynku -> stała, której oczekuje biblioteka.
STRONY = {
    "bid": dk.OFFER_SIDE_BID,
    "ask": dk.OFFER_SIDE_ASK,
}


def kolejne_miesiace(od, do):
    """Dzieli cały okres na kolejne miesiące kalendarzowe."""
    poczatek = dt.datetime(od.year, od.month, 1)

    while poczatek < do:
        # Następny miesiąc; przy grudniu przeskakujemy na styczeń kolejnego roku.
        if poczatek.month == 12:
            nastepny = dt.datetime(poczatek.year + 1, 1, 1)
        else:
            nastepny = dt.datetime(poczatek.year, poczatek.month + 1, 1)

        yield max(poczatek, od), min(nastepny, do)
        poczatek = nastepny


def wybierz_instrument():
    """Który instrument pobieramy: złoto domyślnie, pomocnicze na żądanie.

    Zwraca (nazwa, symbol dukascopy, początek historii, katalog na fragmenty).
    """
    if "--instrument" not in sys.argv or sys.argv[sys.argv.index("--instrument") + 1] == "xauusd":
        return "xauusd", INSTRUMENT_FX_METALS_XAU_USD, HISTORY_START, DATA_RAW / "m5_chunks"

    nazwa = sys.argv[sys.argv.index("--instrument") + 1]
    if nazwa not in INSTRUMENTY_TRENINGOWE:
        raise SystemExit("Nieznany instrument: %s. Dostępne: %s"
                         % (nazwa, ", ".join(INSTRUMENTY_TRENINGOWE)))

    klucz, poczatek = INSTRUMENTY_TRENINGOWE[nazwa]
    return (nazwa, getattr(dk_instrumenty, klucz), poczatek,
            DATA_RAW / ("m5_chunks_%s" % nazwa))


def sciezka_pliku(katalog, nazwa, strona, miesiac):
    return katalog / ("%s_m5_%s_%s.parquet" % (nazwa, strona, miesiac.strftime("%Y-%m")))


def uzupelnij_koniec(nazwa, symbol, katalog):
    """Uzupełnia wyłącznie brakujący koniec zakresu po błędzie naiwnych dat.

    Zapis do oddzielnych plików zachowuje pierwotne pobranie. Jeden wspólny
    timestamp sprawdza zgodność próbki z dostawcą przed dopisaniem danych.
    """
    import numpy as np

    for strona, typ in STRONY.items():
        stare = wczytaj_strone(strona, nazwa)
        ostatni = stare.index[-1]
        koniec = utc(DATE_END)
        nowe = dk.fetch(symbol, dk.INTERVAL_MIN_5, typ, ostatni.to_pydatetime(),
                       koniec.to_pydatetime(), max_retries=2)
        nowe = wytnij_okres(nowe, ostatni, koniec)
        if ostatni in nowe.index and not np.allclose(
                stare.loc[ostatni, ["open", "high", "low", "close"]].to_numpy(dtype=float),
                nowe.loc[ostatni, ["open", "high", "low", "close"]].to_numpy(dtype=float),
                rtol=0, atol=1e-6):
            raise ValueError("Źródło zmieniło świecę kontrolną %s/%s %s" % (nazwa, strona, ostatni))
        nowe = nowe.loc[~nowe.index.isin(stare.index)]
        if len(nowe):
            plik = katalog / ("%s_m5_%s_%s_uzupelnienie.parquet"
                              % (nazwa, strona, ostatni.strftime("%Y-%m")))
            # Plik zawiera wyłącznie nowe znaczniki. Powtórne uruchomienie
            # odczyta go razem z resztą, więc niczego nie pobierze podwójnie.
            nowe.to_parquet(plik)
        print("Uzupełnienie %s/%s: %d świec" % (nazwa, strona, len(nowe)), flush=True)


def main():
    nazwa, symbol, poczatek, katalog = wybierz_instrument()
    katalog.mkdir(parents=True, exist_ok=True)
    if "--uzupelnij-koniec" in sys.argv:
        uzupelnij_koniec(nazwa, symbol, katalog)
        return

    print("Instrument: %s, historia od %s" % (nazwa, poczatek.date()), flush=True)

    # Lista wszystkiego, co trzeba pobrać: każdy miesiąc razy dwie strony rynku.
    do_pobrania = []
    for strona in STRONY:
        for od, do in kolejne_miesiace(poczatek, DATE_END):
            do_pobrania.append((strona, od, do))

    gotowe = 0

    for strona, od, do in do_pobrania:
        plik = sciezka_pliku(katalog, nazwa, strona, od)

        if plik.exists():
            gotowe += 1
            continue

        try:
            df = dk.fetch(symbol, dk.INTERVAL_MIN_5,
                          STRONY[strona], utc(od).to_pydatetime(),
                          utc(do).to_pydatetime(), max_retries=7)
        except Exception as blad:
            # Jeden nieudany miesiąc nie może zatrzymać całego pobierania -
            # wystarczy potem puścić skrypt jeszcze raz.
            print("BŁĄD  %s %s: %s" % (strona, od.strftime("%Y-%m"), blad), flush=True)
            time.sleep(5)
            continue

        if df is None or df.empty:
            print("PUSTY %s %s" % (strona, od.strftime("%Y-%m")), flush=True)
            continue

        df = wytnij_okres(df, od, do)
        df.to_parquet(plik)
        gotowe += 1
        print("OK    %s %s: %6d świec  (%d/%d)" % (
            strona, od.strftime("%Y-%m"), len(df), gotowe, len(do_pobrania)), flush=True)

    print("\nKoniec. Pobrane fragmenty: %d z %d" % (gotowe, len(do_pobrania)), flush=True)
    if gotowe != len(do_pobrania):
        raise SystemExit("Pobieranie niekompletne; uruchom ponownie, aby uzupełnić brakujące miesiące")


if __name__ == "__main__":
    main()
