"""Szybkie testy agentów kontrolnych i benchmarku.

Pełny przebieg testów poprawności środowiska chodzi na prawdziwych danych
i trwa kilkadziesiąt sekund (wyrocznia zagląda w przyszłość dla każdej świecy).
Tutaj sprawdzamy same mechanizmy, na danych sztucznych, żeby zestaw testów
dało się puszczać po każdej zmianie.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.gold import testy_srodowiska as ts
from src.gold.config import KAPITAL_POCZATKOWY


def zrob_swiece(lista_ohlc, spread=0.4, atr=10.0):
    index = pd.date_range("2025-06-02 09:00", periods=len(lista_ohlc),
                          freq="15min", tz="UTC")

    df = pd.DataFrame(index=index)
    for numer, nazwa in enumerate(["open", "high", "low", "close"]):
        srodek = np.array([s[numer] for s in lista_ohlc], dtype=float)
        df[nazwa] = srodek
        df["bid_" + nazwa] = srodek - spread / 2
        df["ask_" + nazwa] = srodek + spread / 2

    df["atr"] = atr
    return df


# --- agenci kontrolni -----------------------------------------------------

def test_agent_losowy_daje_tylko_dozwolone_sygnaly():
    swiece = zrob_swiece([(2000, 2005, 1995, 2000)] * 500)

    sygnaly = ts.sygnaly_losowe(swiece, ziarno=0)

    assert set(sygnaly.unique()) <= {-1, 0, 1}
    assert len(sygnaly) == len(swiece)


def test_agent_losowy_jest_powtarzalny():
    """Bez tego nie da się powtórzyć wyników w pracy."""
    swiece = zrob_swiece([(2000, 2005, 1995, 2000)] * 200)

    a = ts.sygnaly_losowe(swiece, ziarno=7)
    b = ts.sygnaly_losowe(swiece, ziarno=7)
    c = ts.sygnaly_losowe(swiece, ziarno=8)

    assert a.equals(b)
    assert not a.equals(c)


def test_agent_losowy_wchodzi_mniej_wiecej_tak_czesto_jak_kazano():
    swiece = zrob_swiece([(2000, 2005, 1995, 2000)] * 10000)

    sygnaly = ts.sygnaly_losowe(swiece, ziarno=1, prawdopodobienstwo=0.05)
    udzial = (sygnaly != 0).mean()

    assert udzial == pytest.approx(0.05, abs=0.01)


def test_agent_zawsze_dlugi_chce_tylko_dlugich_pozycji():
    swiece = zrob_swiece([(2000, 2005, 1995, 2000)] * 50)

    assert (ts.sygnaly_zawsze_dlugie(swiece) == 1).all()


def test_wyrocznia_wchodzi_dlugo_gdy_rynek_ma_wzrosnac():
    """Cel leży 30 dolarów nad wejściem (2 ATR razy 1,5), stop 20 pod.
    Rynek idzie prosto w górę, więc wyrocznia musi to zobaczyć."""
    ceny = [2000 + i * 5 for i in range(20)]
    swiece = zrob_swiece([(c, c + 1, c - 1, c) for c in ceny])

    sygnaly = ts.sygnaly_wyroczni(swiece, horyzont=20)

    assert sygnaly.iloc[0] == 1


def test_wyrocznia_wchodzi_krotko_gdy_rynek_ma_spasc():
    ceny = [2000 - i * 5 for i in range(20)]
    swiece = zrob_swiece([(c, c + 1, c - 1, c) for c in ceny])

    sygnaly = ts.sygnaly_wyroczni(swiece, horyzont=20)

    assert sygnaly.iloc[0] == -1


def test_wyrocznia_nie_wchodzi_gdy_rynek_stoi_w_miejscu():
    """Ani cel, ani stop nie zostaną trafione, więc nie ma po co wchodzić."""
    swiece = zrob_swiece([(2000, 2002, 1998, 2000)] * 30)

    sygnaly = ts.sygnaly_wyroczni(swiece, horyzont=30)

    assert (sygnaly == 0).all()


# --- benchmark "kup i trzymaj" -------------------------------------------

def test_kup_i_trzymaj_odwzorowuje_zmiane_ceny():
    """Kupujemy po ask na początku, wyceniamy po bid - spread płacimy raz."""
    swiece = zrob_swiece([
        (2000, 2005, 1995, 2000),
        (2000, 2105, 1995, 2100),
    ], spread=1.0)

    krzywa = ts.kup_i_trzymaj(swiece, kapital_poczatkowy=10000.0)

    # Kupujemy po 2000,5 (ask), na końcu wyceniamy po 2099,5 (bid).
    oczekiwany = 10000.0 * 2099.5 / 2000.5

    assert krzywa.iloc[-1] == pytest.approx(oczekiwany)
    # Zaraz po zakupie jesteśmy pod kreską o wartość spreadu.
    assert krzywa.iloc[0] < 10000.0


def test_kup_i_trzymaj_nie_rusza_kapitalu_gdy_cena_stoi():
    swiece = zrob_swiece([(2000, 2005, 1995, 2000)] * 5, spread=0.0)

    krzywa = ts.kup_i_trzymaj(swiece, kapital_poczatkowy=10000.0)

    assert krzywa.to_numpy() == pytest.approx(10000.0)


# --- niezmienniki rachunku -----------------------------------------------

def poprawny_rejestr():
    return pd.DataFrame({
        "kierunek": ["długa", "krótka"],
        "cena_wejscia": [2000.0, 2100.0],
        "cena_wyjscia": [2030.0, 2120.0],
        "wielkosc": [5.0, 5.0],
        "zysk": [150.0, -100.0],
        "kapital_po": [KAPITAL_POCZATKOWY + 150.0, KAPITAL_POCZATKOWY + 50.0],
    })


def test_poprawny_rejestr_nie_zglasza_bledow():
    bledy = ts.sprawdz_niezmienniki(poprawny_rejestr(), KAPITAL_POCZATKOWY + 50.0)

    assert bledy == []


def test_niezgodny_kapital_koncowy_jest_wykrywany():
    """Wyłapuje zgubioną albo policzoną dwa razy transakcję."""
    bledy = ts.sprawdz_niezmienniki(poprawny_rejestr(), KAPITAL_POCZATKOWY + 999.0)

    assert len(bledy) > 0
    assert "kapitał końcowy" in bledy[0]


def test_wynik_niezgodny_z_cena_i_wielkoscia_jest_wykrywany():
    rejestr = poprawny_rejestr()
    rejestr.loc[0, "zysk"] = 500.0     # cena i wielkość dają 150, nie 500

    bledy = ts.sprawdz_niezmienniki(rejestr, KAPITAL_POCZATKOWY + 50.0)

    assert any("wielkością" in b for b in bledy)


def test_pusty_rejestr_nie_zglasza_bledow():
    assert ts.sprawdz_niezmienniki(pd.DataFrame(), KAPITAL_POCZATKOWY) == []
