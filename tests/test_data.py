"""Testy sklejania świec i filtra sesji.

Sklejanie M5 w M15 i H1 to fundament całej pracy - na tych świecach zapadają
wszystkie decyzje. Jak tu coś się rozjedzie, to rozjedzie się każdy późniejszy
wynik i nie będzie po czym poznać, że coś jest nie tak. Stąd te testy.
"""

import sys
from pathlib import Path

import pandas as pd
import pytest

# Żeby dało się uruchomić testy bez instalowania paczki.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.gold.data import agreguj, czy_w_sesji


def zrob_swiece_m5(poczatek, ile):
    """Sztuczne świece M5 do testów - ceny rosną po 1, żeby łatwo liczyć w głowie."""
    index = pd.date_range(poczatek, periods=ile, freq="5min", tz="UTC")

    return pd.DataFrame({
        "open": [float(i) for i in range(ile)],
        "high": [float(i + 10) for i in range(ile)],
        "low": [float(i - 10) for i in range(ile)],
        "close": [float(i + 1) for i in range(ile)],
        "volume": [1.0] * ile,
    }, index=index)


def test_trzy_swiece_m5_daja_jedna_swiece_m15():
    m5 = zrob_swiece_m5("2025-06-02 09:00", 6)
    m15 = agreguj(m5, "15min")

    assert len(m15) == 2
    assert m15.index[0] == pd.Timestamp("2025-06-02 09:00", tz="UTC")

    # Pierwsza świeca M15 powstaje ze świec M5 numer 0, 1 i 2.
    pierwsza = m15.iloc[0]
    assert pierwsza["open"] == 0       # otwarcie z pierwszej świecy
    assert pierwsza["close"] == 3      # zamknięcie z ostatniej
    assert pierwsza["high"] == 12      # największe z maksimów
    assert pierwsza["low"] == -10      # najmniejsze z minimów
    assert pierwsza["volume"] == 3     # wolumeny się sumują


def test_dwanascie_swiec_m5_daje_jedna_godzinowa():
    m5 = zrob_swiece_m5("2025-06-02 09:00", 12)
    h1 = agreguj(m5, "1h")

    assert len(h1) == 1
    assert h1.iloc[0]["open"] == m5.iloc[0]["open"]
    assert h1.iloc[0]["close"] == m5.iloc[-1]["close"]
    assert h1.iloc[0]["high"] == m5["high"].max()
    assert h1.iloc[0]["low"] == m5["low"].min()
    assert h1.iloc[0]["volume"] == m5["volume"].sum()


def test_przerwa_w_danych_nie_tworzy_pustych_swiec():
    """Godzinna dziura w danych ma zostać dziurą, a nie zamienić się w świece
    o zerowej zmienności."""
    m5 = pd.concat([
        zrob_swiece_m5("2025-06-02 09:00", 3),
        zrob_swiece_m5("2025-06-02 12:00", 3),
    ])

    m15 = agreguj(m5, "15min")

    assert len(m15) == 2   # a nie 13
    assert m15.index[1] == pd.Timestamp("2025-06-02 12:00", tz="UTC")


def test_swieca_jest_opisana_swoim_poczatkiem():
    # Świece o 9:05 i 9:10 należą do okresu od 9:00 do 9:15.
    m5 = zrob_swiece_m5("2025-06-02 09:05", 2)
    m15 = agreguj(m5, "15min")

    assert m15.index[0] == pd.Timestamp("2025-06-02 09:00", tz="UTC")


# Latem Polska jest 2 godziny przed UTC, zimą tylko 1. Gdyby zamiast strefy
# czasowej użyć stałego przesunięcia, to przez pół roku okno sesji byłoby
# przesunięte o godzinę - i nikt by tego nie zauważył.
@pytest.mark.parametrize("czas_utc, w_sesji, opis", [
    ("2025-06-02 07:00", True,  "9:00 latem to 7:00 UTC - sesja się zaczyna"),
    ("2025-06-02 06:55", False, "5 minut przed otwarciem, latem"),
    ("2025-06-02 16:55", True,  "18:55 latem - jeszcze zdążamy"),
    ("2025-06-02 17:00", False, "19:00 latem - już po sesji"),
    ("2025-12-01 08:00", True,  "9:00 zimą to 8:00 UTC"),
    ("2025-12-01 07:00", False, "8:00 zimą - jeszcze za wcześnie"),
    ("2025-12-01 17:55", True,  "18:55 zimą - jeszcze w sesji"),
    ("2025-12-01 18:00", False, "19:00 zimą - już po sesji"),
])
def test_sesja_dziala_tak_samo_latem_i_zima(czas_utc, w_sesji, opis):
    index = pd.DatetimeIndex([pd.Timestamp(czas_utc, tz="UTC")])

    assert bool(czy_w_sesji(index).iloc[0]) is w_sesji, opis
