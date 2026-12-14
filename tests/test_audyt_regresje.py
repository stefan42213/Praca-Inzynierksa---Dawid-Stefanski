"""Przykłady, które wykrywają błędy pomijane w oryginalnych 136 testach."""

import numpy as np
import pandas as pd
import pytest

from src.gold.data import agreguj, wytnij_okres
from src.gold.indicators import rsi, srednia_wildera
from src.gold.metryki import (czy_przewaga_istotna, krzywa_dzienna, policz_metryki,
                              porownanie_sparowane, przedzial_ufnosci,
                              wskaznik_sortino, zdeflowany_sharpe, zwroty_dzienne)
from src.gold.silnik import SilnikHandlu
from src.gold.srodowisko import SrodowiskoHandlu, KUP
from src.gold.srodowisko_wielo import SrodowiskoWieloinstrumentowe
from src.gold.symulacja import policz_swap, uruchom_symulacje
from src.gold.system import dodaj_trend_z_h1, filtr_trendu
from test_symulacja import pusty_m5, zrob_swiece, zrob_m5
from test_srodowisko_rl import zrob_rynek


def plaski_rynek(ile=100):
    df = zrob_rynek(ile)
    for pole in ("open", "high", "low", "close"):
        df[pole] = 2000.0
        df["bid_" + pole] = 1999.8
        df["ask_" + pole] = 2000.2
    df["atr"] = 10.0
    return df


def test_nagroda_i_obserwacja_nie_widza_nastepnej_swiecy():
    df = plaski_rynek()
    a = SrodowiskoHandlu(df, pusty_m5())
    zmiana = df.copy()
    # Pierwszy krok przetwarza i=1. i=2 jest jeszcze przyszłością.
    zmiana.iloc[2, zmiana.columns.get_loc("bid_close")] = 2500
    zmiana.iloc[2, zmiana.columns.get_loc("close")] = 2500.2
    b = SrodowiskoHandlu(zmiana, pusty_m5(), normalizacja=a.normalizacja)
    oa, ra, _, _, ia = a.step(KUP)
    ob, rb, _, _, ib = b.step(KUP)
    assert ra == pytest.approx(-0.02)
    assert rb == pytest.approx(ra)
    np.testing.assert_array_equal(oa, ob)
    assert ia == ib


def test_krotki_epizod_likwiduje_po_ostatniej_przetworzonej_cenie():
    df = plaski_rynek(100)
    a = SrodowiskoHandlu(df, pusty_m5(), dlugosc_epizodu=3)
    a.reset(seed=7)
    koniec = a.koniec_epizodu
    zmiana = df.copy()
    zmiana.iloc[koniec, zmiana.columns.get_loc("bid_close")] = 2500
    b = SrodowiskoHandlu(zmiana, pusty_m5(), dlugosc_epizodu=3, normalizacja=a.normalizacja)
    b.reset(seed=7)
    for env in (a, b):
        for _ in range(3):
            _, _, terminated, truncated, _ = env.step(KUP)
        assert terminated and not truncated
        assert env.pozycja is None
    pd.testing.assert_frame_equal(a.rejestr_transakcji(), b.rejestr_transakcji())
    assert a.rejestr_transakcji().iloc[-1].cena_wyjscia == pytest.approx(1999.8)


def test_zamkniecie_w_srodku_swiecy_nie_pozwala_cofnac_sie_do_jej_open():
    df = zrob_swiece([(2000, 2001, 1999, 2000), (2000, 2001, 1999, 2000),
                     (2000, 2040, 1999, 2030), (2030, 2031, 2029, 2030)])
    t, _ = uruchom_symulacje(df, pd.Series([1, 1, 0, 0], index=df.index), pusty_m5())
    assert len(t) == 1


@pytest.mark.parametrize("kierunek,otwarcie,cena_stopu", [(1, 1960, 1980), (-1, 2040, 2020)])
def test_stop_w_luce_ponosi_rzeczywista_strate(kierunek, otwarcie, cena_stopu):
    df = zrob_swiece([(2000, 2001, 1999, 2000), (2000, 2001, 1999, 2000),
                     (otwarcie, otwarcie + 1, otwarcie - 1, otwarcie)])
    t, _ = uruchom_symulacje(df, pd.Series([kierunek, 0, 0], index=df.index), pusty_m5())
    assert t.iloc[0].cena_wyjscia == otwarcie
    assert t.iloc[0].stop == cena_stopu
    assert t.iloc[0].zysk_w_R == pytest.approx(-2)


def test_m5_wewnatrz_swiecy_obsluguje_luke_na_stopie():
    df = zrob_swiece([(2000, 2001, 1999, 2000), (2000, 2001, 1999, 2000),
                     (2000, 2001, 1959, 1960)])
    m5 = zrob_m5([(2000, 2001, 1999, 2000), (1960, 1961, 1959, 1960),
                  (1960, 1961, 1959, 1960)])
    t, _ = uruchom_symulacje(df, pd.Series([1, 0, 0], index=df.index), m5)
    assert t.iloc[0].cena_wyjscia == 1960
    assert t.iloc[0].wyjscie == m5.index[1]


def test_niekompletne_m5_nie_uzasadnia_korzystnego_rozstrzygniecia():
    df = zrob_swiece([(2000, 2001, 1999, 2000), (2000, 2001, 1999, 2000),
                     (2000, 2040, 1970, 2000)])
    m5 = zrob_m5([(2000, 2040, 1999, 2030)], poczatek="2025-06-02 09:35")
    t, _ = uruchom_symulacje(df, pd.Series([1, 0, 0], index=df.index), m5)
    assert t.iloc[0].powod == "stop"


def test_equity_pokazuje_niezrealizowana_strate_i_likwidacje():
    df = zrob_swiece([(2000, 2001, 1999, 2000), (2000, 2001, 1990, 1990),
                     (1990, 2010, 1990, 2010)])
    t, k = uruchom_symulacje(df, pd.Series([1, 0, 0], index=df.index), pusty_m5())
    assert k.iloc[0] == pytest.approx(9950)
    assert k.iloc[-1] == pytest.approx(10050)
    assert t.iloc[0].powod == "koniec próby"
    assert 10000 + t.zysk.sum() == pytest.approx(k.iloc[-1])


def test_prowizja_i_poslizg_obciazaja_obie_strony():
    df = zrob_swiece([(2000, 2001, 1999, 2000)] * 3)
    t, k = uruchom_symulacje(df, pd.Series([1, 0, 0], index=df.index), pusty_m5(),
                            prowizja=0.001, poslizg=1)
    assert t.iloc[0].cena_wejscia == 2001
    assert t.iloc[0].cena_wyjscia == 1999
    assert t.iloc[0].koszt_prowizji == pytest.approx(20)
    assert t.iloc[0].koszt_poslizgu == pytest.approx(10)
    assert t.iloc[0].zysk == pytest.approx(-30)
    assert k.iloc[-1] == pytest.approx(9970)


def test_limit_dzwigni_ogranicza_pozycje_na_niskim_atr():
    df = zrob_swiece([(2000, 2000, 2000, 2000)] * 3, atr=0.001)
    t, _ = uruchom_symulacje(df, pd.Series([1, 0, 0], index=df.index), pusty_m5(), maks_dzwignia=2)
    assert t.iloc[0].wielkosc == pytest.approx(10)
    assert t.iloc[0].dzwignia == pytest.approx(2)


def test_rollover_jest_zdarzeniem_a_nie_ulamkiem_doby():
    p = {"czas_wejscia": pd.Timestamp("2025-06-02 21:00", tz="UTC"),
         "wielkosc": 5, "cena_wejscia": 2000}
    assert policz_swap(p, pd.Timestamp("2025-06-02 21:59", tz="UTC"), .0001) == 0
    assert policz_swap(p, pd.Timestamp("2025-06-02 22:00", tz="UTC"), .0001) == 1


def test_pierwszy_dzien_uwzgledniony_w_zwrocie_i_obsunieciu():
    k = krzywa_dzienna(pd.Series([9000., 9900.], index=pd.date_range("2025-01-01", periods=2)),
                      "2025-01-01", "2025-01-02")
    m = policz_metryki(k)
    assert m["zwrot całkowity [%]"] == -1
    assert m["maks. obsunięcie [%]"] == -10
    np.testing.assert_allclose(zwroty_dzienne(k), [-.1, .1])


def test_sortino_uwzglednia_czestosc_strat_w_calym_szeregu():
    zwroty = pd.Series([.03, -.01, 0, 0])
    assert wskaznik_sortino(zwroty) == pytest.approx(np.sqrt(365.25))


@pytest.mark.parametrize("n", [0, 1])
def test_istotnosc_nie_crashuje_na_malej_ramce(n):
    t = pd.DataFrame({"zysk_w_R": [1.5] * n})
    assert czy_przewaga_istotna(t)["liczba transakcji"] == n


def test_bootstrap_blokowy_zachowuje_serie_strat():
    r = np.repeat([1., -1., 1., -1.], 50)
    iid = przedzial_ufnosci(r, powtorzen=2000, dlugosc_bloku=1)
    blok = przedzial_ufnosci(r, powtorzen=2000, dlugosc_bloku=20)
    assert blok[1] - blok[0] > 2 * (iid[1] - iid[0])


def test_dsr_spada_gdy_rosnie_liczba_prob():
    r = np.random.default_rng(2).normal(.002, .02, 1000)
    proby = [.01, .04, .10, .15]
    assert zdeflowany_sharpe(r, proby, 100) < zdeflowany_sharpe(r, proby, 2)
    assert 0 <= zdeflowany_sharpe(r, proby) <= 1


def test_sparowane_identyczne_krzywe_nie_daja_roznicy():
    k = krzywa_dzienna(pd.Series([10000., 10100., 9900.],
                                index=pd.date_range("2025-01-01", periods=3)),
                      "2025-01-01", "2025-01-03")
    wynik = porownanie_sparowane(k, k, powtorzen=100)
    assert wynik["dolna granica [bp]"] == 0
    assert wynik["górna granica [bp]"] == 0


def test_wilder_zaczyna_od_sredniej_a_nie_od_pierwszej_obserwacji():
    s = pd.Series([1., 5., 3., 7.])
    np.testing.assert_allclose(srednia_wildera(s, 3), [np.nan, np.nan, 3, 13 / 3], equal_nan=True)
    assert rsi(pd.Series([100.] * 20)).dropna().eq(50).all()


def test_brak_trendu_nie_oznacza_ze_wolno_sprzedawac():
    df = plaski_rynek(30)
    df["ema200_h1"] = np.nan
    df["nad_ema200_h1"] = False
    assert filtr_trendu(pd.Series(-1., index=df.index), df).eq(0).all()


def test_h1_na_zamknieciu_uzywa_biezacej_zamknietej_h1():
    df = plaski_rynek(30)
    wynik = dodaj_trend_z_h1(df, df, okres=1)
    np.testing.assert_allclose(wynik.ema200_h1, df.close)


def test_okresy_sa_rozlaczne_nawet_gdy_swieca_lezy_dokladnie_na_granicy():
    df = plaski_rynek(100)
    granica = df.index[40]
    a = wytnij_okres(df, df.index[0], granica)
    b = wytnij_okres(df, granica, df.index[-1] + pd.Timedelta("1h"))
    assert a.index.intersection(b.index).empty
    assert len(a) + len(b) == len(df)


def test_czesciowa_swieca_nie_udaje_dostepnego_otwarcia():
    m5 = plaski_rynek(10).iloc[:2].copy()
    m5.index = pd.date_range("2025-06-02 09:05", periods=2, freq="5min", tz="UTC")
    zlozone = agreguj(m5, "15min")
    assert not zlozone.otwarcie_dostepne.iloc[0]
    assert zlozone.liczba_m5.iloc[0] == 2


@pytest.mark.parametrize("wagi", [[0, 0], [1, -1], [np.nan, 1], [1]])
def test_niepoprawne_wagi_instrumentow_odrzucane(wagi):
    env = SrodowiskoHandlu(plaski_rynek(), pusty_m5())
    with pytest.raises(ValueError):
        SrodowiskoWieloinstrumentowe([env, env], wagi=wagi)


def test_bledny_sygnal_i_krok_po_koncu_nie_przechodza_cicho():
    df = plaski_rynek(2)
    with pytest.raises(ValueError):
        uruchom_symulacje(df, pd.Series([np.nan, 0], index=df.index), pusty_m5())
    env = SrodowiskoHandlu(df, pusty_m5())
    with pytest.raises(ValueError):
        env.step(7)
    env.step(0)
    with pytest.raises(RuntimeError):
        env.step(0)
