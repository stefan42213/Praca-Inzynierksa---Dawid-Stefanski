"""Testy rozszerzenia z listopada 2026: świece D1/H4, sygnały algorytmu i maska hybrydy.

Najważniejsze są dwa pierwsze bloki. Wartość świecy dziennej wolno wykorzystać
dopiero po jej zamknięciu o 17:00 czasu nowojorskiego - pomyłka dawałaby
systemowi wgląd w przyszłość. Maska hybrydy musi z kolei dokładnie odtwarzać
algorytm, gdy agent akceptuje każdy sygnał.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.gold import interwaly as iw
from src.gold.dane_koncepcji import KATALOG

DANE = (KATALOG / "xauusd_h1.parquet").exists()
wymaga_danych = pytest.mark.skipif(not DANE, reason="brak danych data/processed_koncepcje")


def zrob_m5(poczatek, ile, cena=2000.0):
    index = pd.date_range(poczatek, periods=ile, freq="5min", tz="UTC")
    ceny = cena + np.arange(ile, dtype=float)
    return pd.DataFrame({"open": ceny, "high": ceny + 1, "low": ceny - 1,
                         "close": ceny, "volume": 1.0}, index=index)


# --- doba handlowa 17:00 - 17:00 czasu nowojorskiego -------------------------

def test_doba_konczy_sie_o_17_w_nowym_jorku_latem_i_zima():
    # Lato (EDT, UTC-4): 17:00 NY = 21:00 UTC. Zima (EST, UTC-5): 22:00 UTC.
    for dzien, godzina_utc in (("2025-07-08", 21), ("2025-01-14", 22)):
        m5 = zrob_m5(pd.Timestamp(dzien + " 12:00", tz="UTC"), 12 * 24)
        d1 = iw.agreguj_ny(m5, "1D")
        konce = pd.DatetimeIndex(d1["koniec"])
        assert set(konce.hour) == {godzina_utc}
        assert (konce.tz_convert("America/New_York").hour == 17).all()


def test_swieca_dzienna_zawiera_m5_do_17_i_nic_po_niej():
    # 12:00-21:55 UTC: 108 notowań przed 17:00 NY (21:00 UTC) i 12 po niej.
    m5 = zrob_m5(pd.Timestamp("2025-07-08 12:00", tz="UTC"), 120)
    d1 = iw.agreguj_ny(m5, "1D")
    assert len(d1) == 2
    assert d1["liczba_m5"].tolist() == [108, 12]
    assert d1["close"].iloc[0] == m5["close"].iloc[107]


def test_krotki_okruch_doklejany_do_nastepnej_swiecy():
    # 12 notowań przed zamknięciem to mniej niż próg 36 - nie robimy z nich dnia.
    m5 = zrob_m5(pd.Timestamp("2025-07-08 20:00", tz="UTC"), 12 + 200)
    d1 = iw.agreguj_ny(m5, "1D")
    assert d1["liczba_m5"].tolist() == [212]


def test_weekendowe_okruchy_trafiaja_do_poniedzialku():
    # Piątek po zamknięciu (22:30 UTC latem = 18:30 NY) i niedziela przed otwarciem.
    piatek = zrob_m5(pd.Timestamp("2012-07-13 22:30", tz="UTC"), 3)
    niedziela = zrob_m5(pd.Timestamp("2012-07-15 18:00", tz="UTC"), 3)
    poniedzialek = zrob_m5(pd.Timestamp("2012-07-15 22:00", tz="UTC"), 100)
    m5 = pd.concat([piatek, niedziela, poniedzialek])
    d1 = iw.agreguj_ny(m5, "1D")
    assert len(d1) == 1
    koniec = pd.Timestamp(d1["koniec"].iloc[0]).tz_convert("America/New_York")
    assert koniec.day_name() == "Monday" and koniec.hour == 17
    assert d1["liczba_m5"].iloc[0] == 106


# --- przenoszenie bez zaglądania w przyszłość --------------------------------

def test_wartosc_dzienna_widoczna_dopiero_po_zamknieciu_dnia():
    # Od niedzieli 18:00 NY: dni handlowe kończą się 7, 8 i 9 lipca o 21:00 UTC.
    m5 = zrob_m5(pd.Timestamp("2025-07-06 22:00", tz="UTC"), 12 * 24 * 3)
    d1 = iw.agreguj_ny(m5, "1D")
    h1 = pd.DataFrame(index=pd.date_range("2025-07-08 18:00", periods=6, freq="1h", tz="UTC"))
    h1.attrs["interwal"] = "1h"
    wynik = iw.przenies(d1, h1, ["close"])
    # Świece H1 18:00, 19:00 kończą się przed 21:00 UTC: widzą tylko dzień poprzedni.
    # Świeca 20:00-21:00 kończy się dokładnie o zamknięciu dnia: widzi już nowy dzień.
    pierwszy, drugi = d1["close"].iloc[0], d1["close"].iloc[1]
    assert wynik["close"].tolist()[:2] == [pierwszy, pierwszy]
    assert wynik["close"].iloc[2] == drugi
    assert (wynik["close"].iloc[2:] == drugi).all()


def test_brak_zamknietej_swiecy_daje_brak_wartosci():
    m5 = zrob_m5(pd.Timestamp("2025-07-08 12:00", tz="UTC"), 24)
    d1 = iw.agreguj_ny(m5, "1D")
    h1 = pd.DataFrame(index=pd.date_range("2025-07-08 12:00", periods=2, freq="1h", tz="UTC"))
    h1.attrs["interwal"] = "1h"
    assert iw.przenies(d1, h1, ["close"])["close"].isna().all()


# --- sygnały na prawdziwych danych -------------------------------------------

@wymaga_danych
def test_stare_cechy_na_rozszerzonych_danych_sa_identyczne():
    from src.gold import koncepcje, zbiory
    nowe = koncepcje.rynek_h1()
    stare = zbiory._cechy("xauusd", "h1")
    wspolne = stare.columns.intersection(nowe.columns)
    a = nowe.loc[:stare.index[-1], wspolne].to_numpy(dtype=float)
    assert np.array_equal(a, stare[wspolne].to_numpy(dtype=float), equal_nan=True)


@wymaga_danych
def test_sygnaly_K_sa_podzbiorem_sygnalow_A():
    from src.gold import koncepcje
    h1 = koncepcje.rynek_h1()
    k = h1["sygnal_K_H1"] != 0
    assert k.sum() > 0
    assert (h1.loc[k, "sygnal_K_H1"] == h1.loc[k, "sygnal_A_H1"]).all()


@wymaga_danych
def test_sygnal_dzienny_pojawia_sie_po_zamknieciu_dnia_i_przed_sesja():
    from src.gold import koncepcje
    from src.gold.data import czy_w_sesji
    h1 = koncepcje.rynek_h1()
    d1 = koncepcje.wskazniki("d1")
    zdarzenia = d1[(d1["przeciecie"] != 0) & (d1["przeciecie"] == d1["trend"])]
    konce_d1 = pd.DatetimeIndex(zdarzenia["koniec"])
    sesja = czy_w_sesji(h1.index).to_numpy()
    pozycje = np.flatnonzero(h1["sygnal_A_D1"].to_numpy() != 0)
    assert len(pozycje) > 50
    for p in pozycje:
        koniec_swiecy = h1.index[p] + pd.Timedelta("1h")
        poprzednie = konce_d1[konce_d1 <= koniec_swiecy]
        assert len(poprzednie), "sygnał przed pierwszym zdarzeniem dziennym"
        assert sesja[p + 1], "wykonanie musi wypaść w godzinach 9-19"


@wymaga_danych
def test_zawsze_akceptuj_pod_maska_odtwarza_algorytm():
    from src.gold.badanie_koncepcji import ocen_algorytm
    from src.gold.koncepcje import wczytaj_okres
    from src.gold.srodowisko_koncepcji import SrodowiskoKoncepcji
    od, do = "2025-01-01", "2026-01-01"
    swiece, m5 = wczytaj_okres(od, do)
    env = SrodowiskoKoncepcji(swiece, m5, mnoznik_stopu=4.0, maska="sygnal")
    env.reset()
    koniec = False
    while not koniec:
        kierunek = env.dozwolony_kierunek()
        akcja = {1: 1, -1: 2}.get(int(kierunek), 0) if env.pozycja is None else 0
        _, _, koniec, _, _ = env.step(akcja)
    agent = env.rejestr_transakcji()
    algorytm, _, _, _ = ocen_algorytm("A-H1", od, do)
    kolumny = ["wejscie", "wyjscie", "kierunek", "cena_wejscia", "cena_wyjscia", "zysk"]
    assert len(agent) > 10
    pd.testing.assert_frame_equal(agent[kolumny], algorytm[kolumny])


@wymaga_danych
def test_maska_blokuje_wejscia_wbrew_algorytmowi():
    from src.gold.koncepcje import wczytaj_okres
    from src.gold.srodowisko_koncepcji import SrodowiskoKoncepcji
    swiece, m5 = wczytaj_okres("2025-01-01", "2025-07-01")
    for maska, kolumna in (("sygnal", "sygnal_A_H1"), ("kierunek", "kierunek_d1")):
        env = SrodowiskoKoncepcji(swiece, m5, mnoznik_stopu=4.0, maska=maska)
        env.reset()
        koniec = False
        while not koniec:
            _, _, koniec, _, _ = env.step(2)          # agent chce wyłącznie sprzedawać
        rejestr = env.rejestr_transakcji()
        dozwolone = swiece[kolumna].shift(1)          # maska ze świecy przed wejściem
        for wejscie in rejestr["wejscie"]:
            assert dozwolone.loc[wejscie] == -1


@wymaga_danych
def test_nakarmiony_agent_i_hybryda_widza_to_samo():
    from src.gold.koncepcje import wczytaj_okres
    from src.gold.srodowisko_koncepcji import NOWE_CECHY, SrodowiskoKoncepcji
    swiece, m5 = wczytaj_okres("2025-01-01", "2025-03-01")
    n = SrodowiskoKoncepcji(swiece, m5, mnoznik_stopu=4.0)
    na = SrodowiskoKoncepcji(swiece, m5, mnoznik_stopu=4.0, maska="sygnal")
    pd.testing.assert_frame_equal(n.cechy, na.cechy)
    assert set(NOWE_CECHY) <= set(n.cechy.columns)
    assert np.isfinite(n.cechy.to_numpy()).all()


# --- analiza po fakcie (15.11.2026) ------------------------------------------

@wymaga_danych
def test_zawsze_akceptuj_pod_maska_linii_sygnalu_odtwarza_algorytm():
    from src.gold import badanie_po_fakcie as pf
    od, do = "2023-01-01", "2025-01-01"
    swiece, m5 = pf.wczytaj_okres(od, do)
    env = pf.SrodowiskoZero(swiece, m5, mnoznik_stopu=4.0, maska="sygnal_zero")
    env.reset()
    koniec = False
    while not koniec:
        kierunek = env.dozwolony_kierunek()
        akcja = {1: 1, -1: 2}.get(int(kierunek), 0) if env.pozycja is None else 0
        _, _, koniec, _, _ = env.step(akcja)
    agent = env.rejestr_transakcji()
    algorytm, _ = pf.ocen_alg("A-H1 zero sygnału", od, do)
    kolumny = ["wejscie", "wyjscie", "kierunek", "cena_wejscia", "cena_wyjscia", "zysk"]
    assert len(agent) == 59
    pd.testing.assert_frame_equal(agent[kolumny], algorytm[kolumny])


@wymaga_danych
def test_sygnaly_K_sa_podzbiorem_sygnalow_K3():
    from src.gold import badanie_po_fakcie as pf
    swiece, _ = pf.wczytaj_okres("2011-07-01", "2025-01-01")
    k = swiece["sygnal_K_H1"] != 0
    assert (swiece.loc[k, "sygnal_K_H1"] == swiece.loc[k, pf.SYGNAL_K3]).all()
