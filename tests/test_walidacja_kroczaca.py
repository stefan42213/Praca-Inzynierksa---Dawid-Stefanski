"""Testy walidacji kroczącej.

Najważniejsze są testy podziału na okna. Jeśli okno treningowe zahaczy choćby
o jeden dzień okresu testowego, agent uczy się na danych, które ma dopiero
przewidzieć - a cały sens walidacji kroczącej znika. Błąd tego rodzaju nie daje
żadnego objawu poza lepszymi wynikami.
"""

import datetime as dt
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.gold.config import DATE_END, HISTORY_START
from src.gold.walidacja_kroczaca import okna, podsumuj


# --- podział na okna ------------------------------------------------------

def test_trening_konczy_sie_dokladnie_tam_gdzie_zaczyna_sie_test():
    """Ani dnia zakładki - inaczej agent widzi przyszłość."""
    for poczatek_treningu, koniec_treningu, koniec_testu in okna():
        assert koniec_treningu < koniec_testu
        assert poczatek_treningu < koniec_treningu


def test_okno_treningowe_sie_rozszerza_a_nie_przesuwa():
    """Każde kolejne okno uczy się na wszystkim, co było wcześniej.

    Wynika to z ustalenia z etapu 6: dłuższy okres uczenia wyraźnie poprawia
    powtarzalność wyników agenta, więc odcinanie starszych danych szkodziłoby.
    """
    lista = list(okna())

    for poczatek, _, _ in lista:
        assert poczatek == HISTORY_START

    konce = [koniec for _, koniec, _ in lista]
    assert konce == sorted(konce)
    assert len(set(konce)) == len(konce)


def test_okna_testowe_nie_zachodza_na_siebie():
    lista = list(okna())

    for wczesniejsze, pozniejsze in zip(lista, lista[1:]):
        koniec_wczesniejszego = wczesniejsze[2]
        poczatek_pozniejszego = pozniejsze[1]
        assert koniec_wczesniejszego <= poczatek_pozniejszego


def test_okna_nie_wychodza_poza_dostepne_dane():
    for _, _, koniec_testu in okna():
        assert koniec_testu <= DATE_END


def test_pierwszy_rok_testowy_da_sie_przesunac():
    lista = list(okna(pierwszy_rok=2023))

    assert lista[0][1] == dt.datetime(2023, 1, 1)
    assert len(lista) < len(list(okna()))


def test_kazde_okno_ma_sensowna_dlugosc_treningu():
    """Pierwsze okno musi mieć już kilka lat danych, inaczej nie ma czego uczyć."""
    poczatek, koniec, _ = list(okna())[0]

    assert (koniec - poczatek).days > 5 * 365


# --- podsumowanie ---------------------------------------------------------

def test_podsumowanie_liczy_statystyki_sklejonych_transakcji():
    # Trzydzieści wygranych po 1,5 R i siedemdziesiąt strat po -1 R.
    wyniki = [1.5] * 30 + [-1.0] * 70

    podsumowanie = podsumuj(wyniki, "próba")

    assert podsumowanie["transakcji"] == 100
    assert podsumowanie["transakcji zyskownych [%]"] == pytest.approx(30.0)
    assert podsumowanie["średni wynik [R]"] == pytest.approx((30 * 1.5 - 70) / 100)


def test_podsumowanie_wykrywa_wyrazna_przewage():
    """Przy dużej próbie i mocnej przewadze przedział ufności nie obejmuje zera."""
    rng = np.random.default_rng(0)
    wyniki = np.where(rng.random(3000) < 0.55, 1.5, -1.0)

    podsumowanie = podsumuj(wyniki, "próba")

    assert podsumowanie["średni wynik [R]"] > 0
    assert bool(podsumowanie["istotna"]) is True


def test_podsumowanie_nie_wykrywa_przewagi_przy_progu_oplacalnosci():
    """Przy 40% trafień i stosunku 1:1,5 wartość oczekiwana wynosi dokładnie zero.
    Taka próba nie może wyjść istotna, choćby była ogromna."""
    wyniki = [1.5] * 400 + [-1.0] * 600

    podsumowanie = podsumuj(wyniki, "próba")

    assert podsumowanie["średni wynik [R]"] == pytest.approx(0.0, abs=1e-9)
    assert bool(podsumowanie["istotna"]) is False


def test_podsumowanie_radzi_sobie_z_pusta_lista():
    assert podsumuj([], "nic")["transakcji"] == 0
    assert podsumuj([0.5], "jedna")["transakcji"] == 1
