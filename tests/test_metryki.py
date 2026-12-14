"""Testy modułu metryk.

Metryki są tym, na podstawie czego zapadną wnioski całej pracy. Błąd w liczeniu
wskaźnika Sharpe'a albo obsunięcia nie objawi się żadnym wyjątkiem - objawi się
tabelą, w której zwycięża niewłaściwe podejście. Dlatego każda miara jest tu
sprawdzona na przykładzie, który da się policzyć w pamięci.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.gold import metryki as m


def krzywa_z_listy(wartosci, poczatek="2025-01-01"):
    index = pd.date_range(poczatek, periods=len(wartosci), freq="D")
    return pd.Series([float(x) for x in wartosci], index=index)


# --- krzywa dzienna -------------------------------------------------------

def test_krzywa_dzienna_wypelnia_dni_bez_transakcji():
    """W dni bez transakcji kapitał się nie zmienia i tak ma być zapisany."""
    kapital = pd.Series(
        [10100.0, 10250.0],
        index=pd.DatetimeIndex(["2025-01-02", "2025-01-05"]),
    )

    krzywa = m.krzywa_dzienna(
        kapital,
        pd.Timestamp("2025-01-01"),
        pd.Timestamp("2025-01-06"),
        kapital_poczatkowy=10000.0,
    )

    assert len(krzywa) == 6
    assert krzywa.iloc[0] == 10000.0    # przed pierwszą transakcją
    assert krzywa.iloc[1] == 10100.0    # 2 stycznia
    assert krzywa.iloc[2] == 10100.0    # 3 stycznia, brak transakcji
    assert krzywa.iloc[3] == 10100.0    # 4 stycznia, weekend
    assert krzywa.iloc[4] == 10250.0    # 5 stycznia
    assert krzywa.iloc[5] == 10250.0    # 6 stycznia


def test_krzywa_dzienna_bez_zadnej_transakcji():
    """Podejście, które nie zawarło ani jednej transakcji, ma płaską krzywą."""
    krzywa = m.krzywa_dzienna(
        pd.Series(dtype=float),
        pd.Timestamp("2025-01-01"),
        pd.Timestamp("2025-01-10"),
        kapital_poczatkowy=10000.0,
    )

    assert len(krzywa) == 10
    assert (krzywa == 10000.0).all()


# --- obsunięcie -----------------------------------------------------------

def test_maksymalne_obsuniecie_liczone_od_szczytu():
    # Szczyt 120, dołek 90 -> spadek o 25%.
    krzywa = krzywa_z_listy([100, 120, 90, 110, 130])

    glebokosc, dni = m.maksymalne_obsuniecie(krzywa)

    assert glebokosc == pytest.approx(-25.0)
    # Pod wodą byliśmy dwa dni: przy 90 i przy 110, bo dopiero 130 bije szczyt.
    assert dni == 2


def test_krzywa_rosnaca_nie_ma_obsuniecia():
    krzywa = krzywa_z_listy([100, 110, 120, 130])

    glebokosc, dni = m.maksymalne_obsuniecie(krzywa)

    assert glebokosc == pytest.approx(0.0)
    assert dni == 0


def test_obsuniecie_bez_odrobienia_liczy_sie_do_konca():
    """Gdy kapitał nie wraca do szczytu, czas pod wodą liczymy do końca okresu."""
    krzywa = krzywa_z_listy([100, 90, 85, 80])

    glebokosc, dni = m.maksymalne_obsuniecie(krzywa)

    assert glebokosc == pytest.approx(-20.0)
    assert dni == 3


# --- miary skorygowane o ryzyko -------------------------------------------

def test_sharpe_bez_zmiennosci_jest_nieokreslony():
    """Stały zwrot dzienny to zerowe odchylenie, czyli dzielenie przez zero.
    Zwracamy wtedy wartość nieokreśloną zamiast nieskończoności."""
    krzywa = krzywa_z_listy([100 * (1.001 ** i) for i in range(50)])

    assert np.isnan(m.wskaznik_sharpea(krzywa.pct_change().dropna()))


def test_sharpe_jest_dodatni_dla_rosnacego_kapitalu():
    losowe = np.random.default_rng(1).normal(0.001, 0.005, 300)
    krzywa = krzywa_z_listy(100 * np.cumprod(1 + losowe))

    assert m.wskaznik_sharpea(krzywa.pct_change().dropna()) > 0


def test_sharpe_jest_ujemny_dla_malejacego_kapitalu():
    losowe = np.random.default_rng(1).normal(-0.001, 0.005, 300)
    krzywa = krzywa_z_listy(100 * np.cumprod(1 + losowe))

    assert m.wskaznik_sharpea(krzywa.pct_change().dropna()) < 0


def test_sortino_bez_ani_jednej_straty_jest_nieokreslony():
    """Nie ma zmienności w dół, więc nie ma czym dzielić."""
    krzywa = krzywa_z_listy([100, 101, 103, 106, 110])

    assert np.isnan(m.wskaznik_sortino(krzywa.pct_change().dropna()))


def test_sortino_przy_identycznych_stratach_ma_dodatnie_ryzyko_w_dol():
    """Identyczne straty nadal oznaczają odchylenie od celu zero."""
    krzywa = krzywa_z_listy([100 * (0.999 ** i) for i in range(30)])

    assert m.wskaznik_sortino(krzywa.pct_change().dropna()) == pytest.approx(-np.sqrt(365.25))


def test_sortino_wyzszy_od_sharpea_gdy_wahania_sa_glownie_w_gore():
    """Sharpe karze za każde wahanie, także za gwałtowne wzrosty.
    Sortino patrzy tylko na spadki, więc przy takim przebiegu wypada lepiej."""
    # Dużo drobnych, zróżnicowanych spadków i kilka dużych skoków w górę.
    # Straty muszą się między sobą różnić - seria identycznych dałaby zerowe
    # odchylenie w dół i miara byłaby nieokreślona.
    losowe = np.random.default_rng(3)
    spadki = -losowe.uniform(0.0005, 0.0015, 40)
    skoki = losowe.uniform(0.04, 0.06, 5)

    krzywa = krzywa_z_listy(100 * np.cumprod(1 + np.concatenate([spadki, skoki])))
    dzienne = krzywa.pct_change().dropna()

    assert m.wskaznik_sortino(dzienne) > m.wskaznik_sharpea(dzienne)


# --- komplet metryk -------------------------------------------------------

def test_podwojenie_kapitalu_w_rok_daje_okolo_stu_procent_CAGR():
    dni = 366
    krzywa = krzywa_z_listy(
        [10000 * (2 ** (i / (dni - 1))) for i in range(dni)]
    )

    wynik = m.policz_metryki(krzywa)

    assert wynik["zwrot całkowity [%]"] == pytest.approx(100.0, abs=0.1)
    assert wynik["CAGR [%]"] == pytest.approx(100.0, abs=1.0)


def test_metryki_transakcji_licza_sie_recznie():
    transakcje = pd.DataFrame({
        "zysk": [150.0, -100.0, 150.0, -100.0],
        "zysk_w_R": [1.5, -1.0, 1.5, -1.0],
        "powod": ["cel", "stop", "cel", "stop"],
        "wejscie": pd.to_datetime(["2025-01-01 09:00"] * 4),
        "wyjscie": pd.to_datetime(["2025-01-01 10:00"] * 4),
        "koszt_spreadu": [5.0, 5.0, 5.0, 5.0],
    })

    wynik = m.metryki_transakcji(transakcje, pd.Timedelta("15min"))

    assert wynik["liczba transakcji"] == 4
    assert wynik["transakcji zyskownych [%]"] == pytest.approx(50.0)
    assert wynik["zamkniętych na celu [%]"] == pytest.approx(50.0)
    # 300 dolarów zysku na 200 dolarów straty.
    assert wynik["profit factor"] == pytest.approx(1.5)
    # Średnia z 1,5 i -1 na przemian.
    assert wynik["oczekiwana wartość [R]"] == pytest.approx(0.25)
    # Wyjście ma znacznik wykonania, nie początku świecy: bez dodawania interwału.
    assert wynik["średni czas trzymania [h]"] == pytest.approx(1.0)
    # Zysk netto 100, koszty 20, więc brutto 120.
    assert wynik["koszty spreadu [USD]"] == pytest.approx(20.0)
    assert wynik["koszty jako % zysku brutto"] == pytest.approx(20 / 120 * 100, abs=0.01)


def test_brak_transakcji_nie_wywraca_metryk():
    """Agent, który nigdy nie wszedł w rynek, też musi dać się opisać."""
    krzywa = krzywa_z_listy([10000] * 30)

    wynik = m.policz_metryki(krzywa, transakcje=pd.DataFrame())

    assert wynik["liczba transakcji"] == 0
    assert wynik["zwrot całkowity [%]"] == pytest.approx(0.0)


def test_porownanie_zestawia_podejscia_w_jedna_tabele():
    a = m.policz_metryki(krzywa_z_listy([100, 110, 120]), nazwa="system")
    b = m.policz_metryki(krzywa_z_listy([100, 105, 103]), nazwa="agent")

    tabela = m.porownaj(system=a, agent=b)

    assert list(tabela.columns) == ["system", "agent"]
    assert tabela.loc["zwrot całkowity [%]", "system"] == pytest.approx(20.0)
    assert tabela.loc["zwrot całkowity [%]", "agent"] == pytest.approx(3.0)


def test_krzywa_dzienna_radzi_sobie_ze_strefa_czasowa():
    """Dane rynkowe są w UTC, a krzywa dzienna operuje na samych datach.
    Gdy jeden indeks ma strefę, a drugi nie, dopasowanie po cichu daje puste
    wartości - krzywa wychodzi płaska i WSZYSTKIE metryki są zerowe, mimo że
    transakcje były zyskowne. Nic przy tym nie wybucha, więc bez tego testu
    błąd przechodzi niezauważony."""
    kapital = pd.Series(
        [10500.0, 11000.0],
        index=pd.DatetimeIndex(["2025-01-02 14:00", "2025-01-03 16:00"], tz="UTC"),
    )

    krzywa = m.krzywa_dzienna(
        kapital,
        pd.Timestamp("2025-01-01 09:00", tz="UTC"),
        pd.Timestamp("2025-01-04 22:00", tz="UTC"),
        kapital_poczatkowy=10000.0,
    )

    assert len(krzywa) == 4
    assert krzywa.iloc[0] == 10000.0
    assert krzywa.iloc[1] == 10500.0
    assert krzywa.iloc[2] == 11000.0
    assert krzywa.iloc[3] == 11000.0
    # Najważniejsze: krzywa NIE jest płaska.
    assert krzywa.iloc[-1] > krzywa.iloc[0]


# --- istotność statystyczna ----------------------------------------------

def test_przedzial_ufnosci_obejmuje_srednia():
    wyniki = np.random.default_rng(0).normal(0.05, 1.2, 500)

    dol, gora = m.przedzial_ufnosci(wyniki, ziarno=0)

    assert dol < wyniki.mean() < gora


def test_wyrazna_przewaga_jest_wykryta_jako_istotna():
    """Przy dużej próbie i wyraźnej przewadze przedział nie obejmuje zera."""
    wyniki = np.random.default_rng(1).normal(0.5, 1.0, 2000)

    dol, gora = m.przedzial_ufnosci(wyniki, ziarno=0)

    assert dol > 0


def test_brak_przewagi_daje_przedzial_obejmujacy_zero():
    wyniki = np.random.default_rng(2).normal(0.0, 1.2, 400)

    dol, gora = m.przedzial_ufnosci(wyniki, ziarno=0)

    assert dol < 0 < gora


def test_wymagana_liczba_transakcji_rosnie_gdy_przewaga_maleje():
    """Dwa razy mniejsza przewaga wymaga czterokrotnie większej próby."""
    duza = m.wymagana_liczba_transakcji(efekt=0.10, odchylenie=1.2)
    mala = m.wymagana_liczba_transakcji(efekt=0.05, odchylenie=1.2)

    assert mala == pytest.approx(4 * duza)


def test_wymagana_liczba_transakcji_zgadza_sie_ze_wzorem():
    wynik = m.wymagana_liczba_transakcji(efekt=0.05, odchylenie=1.2)

    assert wynik == pytest.approx((1.96 * 1.2 / 0.05) ** 2)


def test_ocena_przewagi_zwraca_komplet_liczb():
    rng = np.random.default_rng(3)
    transakcje = pd.DataFrame({
        "zysk_w_R": np.where(rng.random(600) < 0.42, 1.5, -1.0),
    })

    ocena = m.czy_przewaga_istotna(transakcje)

    assert ocena["liczba transakcji"] == 600
    assert "istotna" in ocena.index
    assert ocena["potrzeba transakcji"] > 0


def test_test_permutacyjny_nie_widzi_roznicy_tam_gdzie_jej_nie_ma():
    """Sprawdzamy na sześciu losowaniach, a nie na jednym.

    Test o progu 5% z definicji myli się raz na dwadzieścia razy - pojedyncze
    losowanie potrafi więc dać wynik "istotny" tam, gdzie żadnej różnicy nie ma.
    Wymagamy zatem, żeby zdecydowana większość losowań wypadła poprawnie, bo to
    właśnie jest własność, którą chcemy sprawdzić.
    """
    ile_poprawnych = 0

    for ziarno in range(6):
        rng = np.random.default_rng(ziarno)
        a = rng.normal(0.0, 1.0, 300)
        b = rng.normal(0.0, 1.0, 300)

        _, p = m.test_permutacyjny(a, b, powtorzen=2000, ziarno=0)
        if p > 0.05:
            ile_poprawnych += 1

    assert ile_poprawnych >= 5


def test_identyczne_dane_daja_zerowa_roznice():
    """Skrajny przypadek: te same liczby po obu stronach."""
    wyniki = np.random.default_rng(9).normal(0.2, 1.0, 200)

    roznica, p = m.test_permutacyjny(wyniki, wyniki, powtorzen=500, ziarno=0)

    assert roznica == pytest.approx(0.0)
    assert p > 0.5


def test_test_permutacyjny_wykrywa_prawdziwa_roznice():
    rng = np.random.default_rng(5)
    a = rng.normal(0.8, 1.0, 300)
    b = rng.normal(0.0, 1.0, 300)

    roznica, p = m.test_permutacyjny(a, b, powtorzen=2000, ziarno=0)

    assert roznica > 0
    assert p < 0.01


def test_znikoma_przewaga_daje_nieskonczonosc_a_nie_liczbe_absurdalna():
    """Przewaga rzędu 10^-9 nie jest zerem, ale wzór daje z niej liczbę
    trzydziestocyfrową, która niczego nie komunikuje. Lepiej powiedzieć wprost,
    że żadna próba tego nie wykaże."""
    assert m.wymagana_liczba_transakcji(efekt=1e-9, odchylenie=1.2) == np.inf
    assert m.wymagana_liczba_transakcji(efekt=0.0, odchylenie=1.2) == np.inf
    # Przewaga realna, choć mała, nadal daje konkretną liczbę.
    assert np.isfinite(m.wymagana_liczba_transakcji(efekt=0.01, odchylenie=1.2))
