"""Regresje audytu: uszkodzone M5 i podmiana danych przed potwierdzeniem."""

import json

import numpy as np
import pandas as pd
import pytest

from src.gold.artefakty import hash_pliku
from src.gold.potwierdz_ulepszenia import sprawdz_dane_rodzica
from src.gold.silnik import SilnikHandlu
from test_symulacja import zrob_swiece


def rynek_z_wczesniejszym_stopem():
    swiece = zrob_swiece([(2000, 2001, 1999, 2000),
                         (2000, 2001, 1999, 2000),
                         (2000, 2040, 1970, 2000)])
    m5 = zrob_swiece([(2000, 2001, 1970, 2000),
                     (2000, 2040, 1999, 2030),
                     (2030, 2031, 2029, 2030)], freq='5min')
    m5.index = pd.date_range(swiece.index[2], periods=3, freq='5min')
    return swiece, m5


@pytest.mark.parametrize('wartosc', [np.nan, np.inf, -np.inf, 0, -1])
@pytest.mark.parametrize('strona', ['bid', 'ask'])
def test_nieprawidlowa_cena_m5_nie_moze_ukryc_stopu(wartosc, strona):
    swiece, m5 = rynek_z_wczesniejszym_stopem()
    m5.iloc[0, m5.columns.get_loc(strona + '_low')] = wartosc
    with pytest.raises(ValueError, match='M5'):
        SilnikHandlu(swiece, m5)


@pytest.mark.parametrize('kolumna,wartosc', [('bid_high', 1900), ('ask_low', 2100),
                                          ('ask_open', 1999)])
def test_niespojne_ohlc_lub_spread_m5_sa_odrzucane(kolumna, wartosc):
    swiece, m5 = rynek_z_wczesniejszym_stopem()
    m5.iloc[0, m5.columns.get_loc(kolumna)] = wartosc
    with pytest.raises(ValueError, match='M5'):
        SilnikHandlu(swiece, m5)


def test_poprawne_m5_zachowuje_wczesniejszy_stop():
    swiece, m5 = rynek_z_wczesniejszym_stopem()
    silnik = SilnikHandlu(swiece, m5)
    silnik.krok(1, 1)
    silnik.krok(2, ostatni=True)
    transakcja = silnik.rejestr().iloc[0]
    assert transakcja.powod == 'stop'
    assert transakcja.zysk == pytest.approx(-100)


def test_poprawne_ohlc_nie_jest_odrzucane_przez_zaokraglenie_mid_spread():
    swiece, m5 = rynek_z_wczesniejszym_stopem()
    # Rzeczywista świeca: bid_open == bid_low; rekonstrukcja przez mid
    # różni je o ułamek ulp wskutek odmiennych spreadów obu pól.
    wartosci = {'bid_open': 2643.975, 'bid_high': 2646.265,
                'bid_low': 2643.975, 'bid_close': 2645.525,
                'ask_open': 2644.575, 'ask_high': 2646.802,
                'ask_low': 2644.535, 'ask_close': 2645.985}
    for kolumna, wartosc in wartosci.items():
        m5.iloc[0, m5.columns.get_loc(kolumna)] = wartosc
    SilnikHandlu(swiece, m5)


@pytest.mark.parametrize('zmiana', ['brak', 'tresc', 'usuniecie', 'dodatkowy', 'pusty_protokol'])
def test_potwierdzenie_wymaga_dokladnie_danych_selekcji(tmp_path, zmiana):
    parent = tmp_path / 'rodzic'
    dane = tmp_path / 'dane'
    parent.mkdir()
    dane.mkdir()
    plik = dane / 'xauusd_h1.parquet'
    plik.write_bytes(b'oryginalne dane')
    oczekiwane = {plik.name: hash_pliku(plik)}
    protokol = {'dane': oczekiwane if zmiana != 'pusty_protokol' else {}}
    (parent / 'protokol.json').write_text(json.dumps(protokol))
    if zmiana == 'tresc':
        plik.write_bytes(b'inne dane')
    elif zmiana == 'usuniecie':
        plik.unlink()
    elif zmiana == 'dodatkowy':
        (dane / 'xauusd_m5.parquet').write_bytes(b'nowy plik')
    if zmiana == 'brak':
        assert sprawdz_dane_rodzica(parent, dane) == oczekiwane
    else:
        with pytest.raises(RuntimeError, match='Dane złota niezgodne'):
            sprawdz_dane_rodzica(parent, dane)
