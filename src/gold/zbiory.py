"""Jeden potok danych: ciągłe wskaźniki, rozłączne przedziały UTC."""

from functools import lru_cache

import pandas as pd

from .config import DATA_PROCESSED
from .data import wytnij_okres
from .indicators import dodaj_wskazniki
from .system import OKNO_ZMIENNOSCI, dodaj_trend_z_h1


@lru_cache(maxsize=6)
def _plik(instrument, interwal):
    ramka = pd.read_parquet(DATA_PROCESSED / f"{instrument}_{interwal}.parquet")
    ramka.attrs["interwal"] = {"m5": "5min", "m15": "15min", "h1": "1h"}[interwal]
    return ramka


@lru_cache(maxsize=4)
def _cechy(instrument, interwal):
    swiece = _plik(instrument, interwal)
    wynik = dodaj_trend_z_h1(dodaj_wskazniki(swiece), _plik(instrument, "h1"))
    wynik["atr_typowa"] = wynik.atr.rolling(
        OKNO_ZMIENNOSCI, min_periods=OKNO_ZMIENNOSCI // 2).median()
    wynik["atr_sredni"] = wynik.atr.rolling(200, min_periods=50).mean()
    return wynik


def wczytaj_rynek(od, do, interwal="h1", instrument="xauusd"):
    """Wskaźniki są przyczynowe i liczone przed wycięciem [od, do).

    Historia przed początkiem walidacji jest legalnym kontekstem wskaźników;
    normalizacja jest osobną operacją wyłącznie na zbiorze uczącym.
    """
    interwal = interwal.lower()
    swiece = wytnij_okres(_cechy(instrument, interwal), od, do)
    m5 = wytnij_okres(_plik(instrument, "m5"), od, do)
    if len(swiece) < 2 or m5.empty:
        raise ValueError(f"Brak wystarczających danych {instrument}: [{od}, {do})")
    return swiece, m5
