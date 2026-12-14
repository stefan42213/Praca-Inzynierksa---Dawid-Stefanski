"""Testy funkcji porównawczych.

Sprawdzają sposób podsumowywania wielu przebiegów treningu. Jest to istotne,
bo najczęstszy błąd w pracach o uczeniu ze wzmocnieniem polega na pokazaniu
najlepszego przebiegu zamiast typowego - a przy dużym rozrzucie między ziarnami
losowymi te dwie liczby potrafią się różnić kilkukrotnie.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.gold import porownanie as p


def krzywa(od, do, dni=100):
    """Krzywa kapitału rosnąca liniowo od `od` do `do`."""
    index = pd.date_range("2026-01-01", periods=dni, freq="D")
    return pd.Series(np.linspace(od, do, dni), index=index)


def przebieg(ziarno, od, do, transakcji=50):
    transakcje = pd.DataFrame({"zysk_w_R": np.zeros(transakcji)})
    return (ziarno, transakcje, krzywa(od, do))


def test_rozrzut_podaje_mediane_a_nie_najlepszy_przebieg():
    """Cztery przebiegi słabe i jeden świetny - mediana ma pokazać ten typowy."""
    przebiegi = [
        przebieg(0, 10000, 10100),   # +1%
        przebieg(1, 10000, 10200),   # +2%
        przebieg(2, 10000, 10300),   # +3%
        przebieg(3, 10000, 10400),   # +4%
        przebieg(4, 10000, 15000),   # +50%, przebieg szczęśliwy
    ]

    wynik = p.rozrzut_miedzy_ziarnami(przebiegi)

    assert wynik["przebiegów"] == 5
    assert wynik["zwrot: mediana [%]"] == pytest.approx(3.0)
    assert wynik["zwrot: najlepszy [%]"] == pytest.approx(50.0)
    assert wynik["zwrot: najgorszy [%]"] == pytest.approx(1.0)
    assert wynik["zwrot: rozrzut [pkt proc.]"] == pytest.approx(49.0)


def test_rozrzut_pokazuje_gdy_wyniki_sa_zgodne():
    przebiegi = [przebieg(i, 10000, 10200 + i) for i in range(5)]

    wynik = p.rozrzut_miedzy_ziarnami(przebiegi)

    assert wynik["zwrot: rozrzut [pkt proc.]"] < 0.1


def test_rozrzut_obejmuje_przebiegi_stratne():
    przebiegi = [
        przebieg(0, 10000, 8000),    # -20%
        przebieg(1, 10000, 9000),    # -10%
        przebieg(2, 10000, 11000),   # +10%
    ]

    wynik = p.rozrzut_miedzy_ziarnami(przebiegi)

    assert wynik["zwrot: mediana [%]"] == pytest.approx(-10.0)
    assert wynik["zwrot: najgorszy [%]"] == pytest.approx(-20.0)


def test_przebieg_medianowy_wybiera_srodkowy():
    przebiegi = [
        przebieg(0, 10000, 10400),
        przebieg(1, 10000, 10100),
        przebieg(2, 10000, 10300),   # środkowy z pięciu
        przebieg(3, 10000, 10500),
        przebieg(4, 10000, 10200),
    ]

    ziarno, _, wybrana = p.przebieg_medianowy(przebiegi)

    assert ziarno == 2
    assert wybrana.iloc[-1] == pytest.approx(10300)


def test_przebieg_medianowy_dziala_dla_jednego_przebiegu():
    przebiegi = [przebieg(7, 10000, 11000)]

    ziarno, _, wybrana = p.przebieg_medianowy(przebiegi)

    assert ziarno == 7


def test_mediana_liczby_transakcji_jest_calkowita():
    """Pół transakcji nie istnieje, więc mediana ma być liczbą całkowitą.
    Typ sprawdzamy przez wartość, a nie przez isinstance - pandas i tak
    sprowadza całą serię do wspólnego typu zmiennoprzecinkowego."""
    przebiegi = [przebieg(i, 10000, 10100, transakcji=40 + i * 10) for i in range(5)]

    wynik = p.rozrzut_miedzy_ziarnami(przebiegi)
    mediana = wynik["transakcji: mediana"]

    assert mediana == 60
    assert float(mediana).is_integer()


# --- diagnostyka zachowania agenta ---------------------------------------

def rejestr(kierunki, wyniki):
    return pd.DataFrame({"kierunek": kierunki, "zysk_w_R": wyniki})


def test_zachowanie_wykrywa_agenta_ktory_tylko_kupuje():
    """Polityka "zawsze kupuj" w hossie daje dobre liczby, nie zawierając
    żadnej wiedzy o rynku. Musi dać się to rozpoznać."""
    wynik = p.zachowanie(rejestr(["długa"] * 50, [0.1] * 50))

    assert wynik["pozycji długich [%]"] == pytest.approx(100.0)
    assert wynik["transakcji"] == 50


def test_zachowanie_pokazuje_wynik_osobno_dla_kazdego_kierunku():
    wynik = p.zachowanie(rejestr(
        ["długa"] * 3 + ["krótka"] * 2,
        [1.5, 1.5, -1.0, -1.0, -1.0],
    ))

    assert wynik["pozycji długich [%]"] == pytest.approx(60.0)
    # Wartości są zaokrąglane do czterech miejsc, bo trafiają wprost do tabeli.
    assert wynik["długa: wynik [R]"] == pytest.approx((1.5 + 1.5 - 1.0) / 3, abs=1e-4)
    assert wynik["krótka: wynik [R]"] == pytest.approx(-1.0)


def test_zachowanie_radzi_sobie_z_pustym_rejestrem():
    """Agent, który nigdy nie wszedł w rynek, też musi dać się opisać."""
    assert p.zachowanie(pd.DataFrame())["transakcji"] == 0
