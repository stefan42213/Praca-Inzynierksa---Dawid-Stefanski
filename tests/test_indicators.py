"""Testy wskaźników.

Najważniejszy jest ostatni test - ten o zaglądaniu w przyszłość. Wskaźnik,
który po dołożeniu nowych świec zmienia swoje stare wartości, daje w backteście
wyniki nie do powtórzenia na żywym rynku. I co gorsza, nic tego nie zdradza:
krzywa kapitału wygląda wtedy po prostu ładnie.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.gold import indicators as w


def zrob_serie(wartosci):
    """Zamienia zwykłą listę liczb w serię z indeksem czasowym."""
    index = pd.date_range("2025-01-01", periods=len(wartosci), freq="15min", tz="UTC")
    return pd.Series([float(x) for x in wartosci], index=index)


def zrob_ramke(ceny_zamkniecia):
    """Prosta ramka OHLC - maksimum dolar wyżej, minimum dolar niżej."""
    close = zrob_serie(ceny_zamkniecia)

    return pd.DataFrame({
        "open": close,
        "high": close + 1.0,
        "low": close - 1.0,
        "close": close,
        "volume": 1.0,
    })


def test_ema_wychodzi_tak_samo_jak_liczona_recznie():
    ceny = zrob_serie([10, 11, 12, 13, 14])
    wynik = w.ema(ceny, okres=3)

    # Liczę to samo po kolei, wzorem: nowa = alfa * cena + (1 - alfa) * stara
    alfa = 2 / (3 + 1)
    recznie = ceny.iloc[0]
    for i in range(1, 3):
        recznie = alfa * ceny.iloc[i] + (1 - alfa) * recznie

    assert wynik.iloc[:2].isna().all()      # za mało świec na pełne okno
    assert wynik.iloc[2] == pytest.approx(recznie)


def test_histogram_macd_to_roznica_dwoch_linii():
    wynik = w.macd(zrob_serie(np.linspace(100, 200, 120)))
    roznica = wynik["macd"] - wynik["signal"]

    assert wynik["hist"].dropna().equals(roznica.dropna())


def test_rsi_na_samych_wzrostach_i_samych_spadkach():
    # Same wzrosty - nie ma ani jednej straty, więc z definicji RSI = 100.
    rosnace = w.rsi(zrob_serie(range(100, 140)))
    # Same spadki - symetrycznie, RSI = 0.
    malejace = w.rsi(zrob_serie(range(140, 100, -1)))

    assert rosnace.dropna().iloc[-1] == pytest.approx(100.0)
    assert malejace.dropna().iloc[-1] == pytest.approx(0.0)


def test_rsi_nigdy_nie_wychodzi_poza_zakres():
    losowe = np.random.default_rng(42).normal(0, 2, 500)
    ceny = zrob_serie(1800 + np.cumsum(losowe))

    wynik = w.rsi(ceny).dropna()

    assert len(wynik) > 400
    assert wynik.between(0, 100).all()


def test_zakres_rzeczywisty_liczy_luke_cenowa():
    """Po luce w górę zakres mierzymy od poprzedniego zamknięcia, nie od minimum."""
    index = pd.date_range("2025-01-01", periods=2, freq="15min", tz="UTC")
    df = pd.DataFrame({
        "high": [100.0, 120.0],
        "low": [99.0, 118.0],
        "close": [99.5, 119.0],
    }, index=index)

    wynik = w.zakres_rzeczywisty(df)

    assert wynik.iloc[1] == pytest.approx(120.0 - 99.5)   # a nie 120 - 118


def test_atr_jest_dodatni_i_spokojniejszy_niz_surowy_zakres():
    losowe = np.random.default_rng(7).normal(0, 2, 300)
    df = zrob_ramke(1800 + np.cumsum(losowe))

    wynik = w.atr(df).dropna()

    assert (wynik > 0).all()
    # Na tym polega wygładzanie - ATR skacze mniej niż surowy zakres.
    assert wynik.std() < w.zakres_rzeczywisty(df).std()


@pytest.mark.parametrize("nazwa, policz", [
    ("ema200", lambda df: w.ema(df["close"], 200)),
    ("macd",   lambda df: w.macd(df["close"])["macd"]),
    ("hist",   lambda df: w.macd(df["close"])["hist"]),
    ("rsi",    lambda df: w.rsi(df["close"])),
    ("atr",    lambda df: w.atr(df)),
])
def test_wskazniki_nie_zagladaja_w_przyszlosc(nazwa, policz):
    """Liczę wskaźnik dwa razy: raz na 600 świecach, raz na pierwszych 400.
    Pierwsze 400 wartości musi wyjść identycznie. Jeśli się różnią, to znaczy,
    że wskaźnik podejrzał przyszłość."""
    losowe = np.random.default_rng(123).normal(0, 2, 600)
    caly_szereg = zrob_ramke(1800 + np.cumsum(losowe))
    ucięty_szereg = caly_szereg.iloc[:400]

    z_calego = policz(caly_szereg).iloc[:400]
    z_ucietego = policz(ucięty_szereg)

    pd.testing.assert_series_equal(z_calego, z_ucietego, check_names=False)


def test_dodaj_wskazniki_doklada_wszystkie_kolumny():
    losowe = np.random.default_rng(1).normal(0, 2, 400)
    df = zrob_ramke(1800 + np.cumsum(losowe))

    wynik = w.dodaj_wskazniki(df)

    for kolumna in ["macd", "signal", "hist", "rsi", "atr", "ema200"]:
        assert kolumna in wynik.columns, "brakuje kolumny " + kolumna

    assert len(wynik) == len(df)   # nic nie zginęło po drodze
