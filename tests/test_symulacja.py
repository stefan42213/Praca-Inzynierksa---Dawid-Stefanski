"""Testy silnika symulacji.

Jeśli coś w całym projekcie ma być przetestowane porządnie, to właśnie to.
Błąd w silniku nie objawia się wyjątkiem ani dziwnym wykresem - objawia się
ładnymi wynikami, których nikt nie kwestionuje, dopóki nie spróbuje ich
powtórzyć na żywym rynku.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.gold.config import KAPITAL_POCZATKOWY, RYZYKO_NA_TRANSAKCJE
from src.gold.symulacja import uruchom_symulacje

# Ile dolarów ryzykujemy na transakcji przy kapitale startowym.
RYZYKO_W_DOLARACH = KAPITAL_POCZATKOWY * RYZYKO_NA_TRANSAKCJE   # 100 USD

KOLUMNY_M5 = ["bid_open", "bid_high", "bid_low", "bid_close",
              "ask_open", "ask_high", "ask_low", "ask_close"]


def zrob_swiece(lista_ohlc, spread=0.0, atr=10.0, freq="15min"):
    """Buduje ramkę świec ze stron bid i ask.

    Podajemy ceny środkowe, a bid i ask rozjeżdżają się o pół spreadu w każdą
    stronę - dokładnie tak, jak wygląda to w prawdziwych danych.
    """
    index = pd.date_range("2025-06-02 09:00", periods=len(lista_ohlc),
                          freq=freq, tz="UTC")

    df = pd.DataFrame(index=index)
    nazwy = ["open", "high", "low", "close"]

    for numer, nazwa in enumerate(nazwy):
        srodek = np.array([swieca[numer] for swieca in lista_ohlc], dtype=float)
        df[nazwa] = srodek
        df["bid_" + nazwa] = srodek - spread / 2
        df["ask_" + nazwa] = srodek + spread / 2

    df["atr"] = atr
    return df


def pusty_m5():
    """Puste dane M5 - wystarczą, gdy świeca nie jest sporna."""
    return pd.DataFrame(columns=KOLUMNY_M5,
                        index=pd.DatetimeIndex([], tz="UTC"), dtype=float)


def sygnaly_z_listy(swiece, lista):
    return pd.Series(lista, index=swiece.index, dtype=float)


# --- podstawy: czy w ogóle liczy poprawnie -------------------------------

def test_dluga_pozycja_na_take_proficie_daje_poltora_R():
    # ATR 10, mnożnik 2 -> stop 20 dolarów pod wejściem, cel 30 nad wejściem.
    swiece = zrob_swiece([
        (2000, 2005, 1995, 2000),   # tu pada sygnał
        (2000, 2005, 1995, 2000),   # tu wchodzimy, po cenie otwarcia 2000
        (2000, 2035, 2000, 2030),   # tu sięgamy celu 2030
    ])
    sygnaly = sygnaly_z_listy(swiece, [1, 0, 0])

    transakcje, kapital = uruchom_symulacje(swiece, sygnaly, pusty_m5())

    assert len(transakcje) == 1
    t = transakcje.iloc[0]
    assert t["powod"] == "cel"
    assert t["cena_wejscia"] == pytest.approx(2000)
    assert t["cena_wyjscia"] == pytest.approx(2030)
    # Ryzykowaliśmy 100 dolarów przy RR 1:1,5, więc zysk to 150.
    assert t["zysk"] == pytest.approx(1.5 * RYZYKO_W_DOLARACH)
    assert kapital.iloc[-1] == pytest.approx(KAPITAL_POCZATKOWY + 150)


def test_dluga_pozycja_na_stopie_traci_dokladnie_jedno_R():
    swiece = zrob_swiece([
        (2000, 2005, 1995, 2000),
        (2000, 2005, 1995, 2000),
        (2000, 2000, 1975, 1980),   # spadamy poniżej stopu 1980
    ])
    sygnaly = sygnaly_z_listy(swiece, [1, 0, 0])

    transakcje, _ = uruchom_symulacje(swiece, sygnaly, pusty_m5())

    assert transakcje.iloc[0]["powod"] == "stop"
    # Cały sens liczenia wielkości pozycji: strata na stopie ma być równa
    # dokładnie przyjętemu ryzyku, ani grosza więcej.
    assert transakcje.iloc[0]["zysk"] == pytest.approx(-RYZYKO_W_DOLARACH)


def test_krotka_pozycja_dziala_symetrycznie():
    swiece = zrob_swiece([
        (2000, 2005, 1995, 2000),
        (2000, 2005, 1995, 2000),
        (2000, 2000, 1965, 1970),   # cel krótkiej to 1970
    ])
    sygnaly = sygnaly_z_listy(swiece, [-1, 0, 0])

    transakcje, _ = uruchom_symulacje(swiece, sygnaly, pusty_m5())

    t = transakcje.iloc[0]
    assert t["kierunek"] == "krótka"
    assert t["powod"] == "cel"
    assert t["zysk"] == pytest.approx(1.5 * RYZYKO_W_DOLARACH)


# --- to, co najłatwiej zepsuć --------------------------------------------

def test_wchodzimy_po_cenie_z_NASTEPNEJ_swiecy():
    """Sygnał powstaje na zamknięciu świecy, więc wejść można najwcześniej
    po cenie otwarcia następnej. Gdyby silnik wchodził po cenie ze świecy
    sygnału, handlowałby po cenie, której w chwili decyzji nikt nie znał."""
    swiece = zrob_swiece([
        (1900, 1905, 1895, 1900),   # sygnał tutaj, ceny w okolicy 1900
        (2000, 2005, 1995, 2000),   # a wejście dopiero tutaj, po 2000
        (2000, 2035, 2000, 2030),
    ])
    sygnaly = sygnaly_z_listy(swiece, [1, 0, 0])

    transakcje, _ = uruchom_symulacje(swiece, sygnaly, pusty_m5())

    assert transakcje.iloc[0]["cena_wejscia"] == pytest.approx(2000)
    assert transakcje.iloc[0]["wejscie"] == swiece.index[1]


def test_za_dluga_pozycje_placimy_spread():
    """Kupujemy po ask, czyli drożej niż cena środkowa."""
    swiece = zrob_swiece([
        (2000, 2005, 1995, 2000),
        (2000, 2005, 1995, 2000),
        (2000, 2040, 2000, 2035),
    ], spread=1.0)
    sygnaly = sygnaly_z_listy(swiece, [1, 0, 0])

    transakcje, _ = uruchom_symulacje(swiece, sygnaly, pusty_m5())

    # Cena środkowa to 2000, ask to 2000,5 - i po tyle wchodzimy.
    assert transakcje.iloc[0]["cena_wejscia"] == pytest.approx(2000.5)


def test_wieksza_zmiennosc_daje_mniejsza_pozycje():
    """Przy szerszym stopie kupujemy mniej uncji, żeby ryzyko zostało to samo."""
    wielkosci = []

    for atr in [10.0, 20.0]:
        swiece = zrob_swiece([
            (2000, 2005, 1995, 2000),
            (2000, 2005, 1995, 2000),
            (2000, 2100, 2000, 2090),
        ], atr=atr)
        sygnaly = sygnaly_z_listy(swiece, [1, 0, 0])

        transakcje, _ = uruchom_symulacje(swiece, sygnaly, pusty_m5())
        wielkosci.append(transakcje.iloc[0]["wielkosc"])

    # Dwa razy szerszy stop to dwa razy mniejsza pozycja.
    assert wielkosci[0] == pytest.approx(2 * wielkosci[1])


def test_filtr_sesji_blokuje_otwarcie_pozycji():
    swiece = zrob_swiece([
        (2000, 2005, 1995, 2000),
        (2000, 2005, 1995, 2000),
        (2000, 2035, 2000, 2030),
    ])
    sygnaly = sygnaly_z_listy(swiece, [1, 0, 0])
    poza_sesja = pd.Series(False, index=swiece.index)

    transakcje, _ = uruchom_symulacje(swiece, sygnaly, pusty_m5(), poza_sesja)

    assert len(transakcje) == 0


def test_bez_sygnalu_nie_ma_transakcji():
    swiece = zrob_swiece([(2000, 2100, 1900, 2050)] * 5)
    sygnaly = sygnaly_z_listy(swiece, [0] * 5)

    transakcje, kapital = uruchom_symulacje(swiece, sygnaly, pusty_m5())

    assert len(transakcje) == 0
    assert len(kapital) == len(swiece) - 1
    assert (kapital == KAPITAL_POCZATKOWY).all()


# --- rozstrzyganie sporu SL/TP danymi M5 ---------------------------------
#
# To jest ten fragment, dla którego w ogóle pobieramy dane 5-minutowe.
# Gdy jedna świeca M15 sięga i stop lossa, i take profitu, z jej otwarcia,
# maksimum, minimum i zamknięcia NIE WYNIKA, co stało się pierwsze. Typowe
# narzędzia przyjmują wtedy założenie z sufitu. My mamy dane M5 i sprawdzamy.

def zrob_m5(lista_ohlc, poczatek="2025-06-02 09:30", spread=0.0):
    """Świece M5 do wnętrza jednej świecy M15."""
    index = pd.date_range(poczatek, periods=len(lista_ohlc), freq="5min", tz="UTC")

    df = pd.DataFrame(index=index)
    for numer, nazwa in enumerate(["open", "high", "low", "close"]):
        srodek = np.array([s[numer] for s in lista_ohlc], dtype=float)
        df["bid_" + nazwa] = srodek - spread / 2
        df["ask_" + nazwa] = srodek + spread / 2

    return df


def swiece_ze_sporna_trzecia():
    """Trzecia świeca sięga i stopu (1980), i celu (2030) - sama z siebie
    nie mówi, co było pierwsze."""
    return zrob_swiece([
        (2000, 2005, 1995, 2000),
        (2000, 2005, 1995, 2000),   # wejście po 2000
        (2000, 2035, 1975, 2000),   # dotyka obu poziomów
    ])


def test_gdy_M5_pokazuje_cel_jako_pierwszy_liczymy_zysk():
    swiece = swiece_ze_sporna_trzecia()
    sygnaly = sygnaly_z_listy(swiece, [1, 0, 0])

    # Pierwsza pięciominutówka idzie w górę do 2035 - cel pada przed stopem.
    m5 = zrob_m5([
        (2000, 2035, 2000, 2030),   # 09:30 - tu pada cel
        (2030, 2030, 1975, 1980),   # 09:35 - stop dopiero teraz
        (1980, 1990, 1975, 1985),
    ])

    transakcje, _ = uruchom_symulacje(swiece, sygnaly, m5)

    assert transakcje.iloc[0]["powod"] == "cel"
    assert transakcje.iloc[0]["zysk"] == pytest.approx(1.5 * RYZYKO_W_DOLARACH)


def test_gdy_M5_pokazuje_stop_jako_pierwszy_liczymy_strate():
    swiece = swiece_ze_sporna_trzecia()
    sygnaly = sygnaly_z_listy(swiece, [1, 0, 0])

    # Ta sama świeca M15, ale w środku najpierw spadek na stop.
    m5 = zrob_m5([
        (2000, 2005, 1975, 1980),   # 09:30 - tu pada stop
        (1980, 2035, 1980, 2030),   # 09:35 - cel dopiero teraz, ale już po ptakach
        (2030, 2035, 2020, 2030),
    ])

    transakcje, _ = uruchom_symulacje(swiece, sygnaly, m5)

    assert transakcje.iloc[0]["powod"] == "stop"
    assert transakcje.iloc[0]["zysk"] == pytest.approx(-RYZYKO_W_DOLARACH)


def test_te_same_swiece_M15_daja_rozny_wynik_zaleznie_od_M5():
    """Sedno sprawy: identyczne świece M15, a wynik transakcji przeciwny.
    Dokładnie tę niejednoznaczność usuwają dane 5-minutowe."""
    swiece = swiece_ze_sporna_trzecia()
    sygnaly = sygnaly_z_listy(swiece, [1, 0, 0])

    najpierw_cel = zrob_m5([
        (2000, 2035, 2000, 2030),
        (2030, 2030, 1975, 1980),
        (1980, 1990, 1975, 1985),
    ])
    najpierw_stop = zrob_m5([
        (2000, 2005, 1975, 1980),
        (1980, 2035, 1980, 2030),
        (2030, 2035, 2020, 2030),
    ])

    wynik_a, _ = uruchom_symulacje(swiece, sygnaly, najpierw_cel)
    wynik_b, _ = uruchom_symulacje(swiece, sygnaly, najpierw_stop)

    assert wynik_a.iloc[0]["zysk"] > 0
    assert wynik_b.iloc[0]["zysk"] < 0


def test_bez_danych_M5_zakladamy_wariant_gorszy():
    """Gdy w danych M5 jest dziura, nie zgadujemy na swoją korzyść -
    przyjmujemy, że pierwszy padł stop. Lepiej zaniżyć wynik niż go zawyżyć."""
    swiece = swiece_ze_sporna_trzecia()
    sygnaly = sygnaly_z_listy(swiece, [1, 0, 0])

    transakcje, _ = uruchom_symulacje(swiece, sygnaly, pusty_m5())

    assert transakcje.iloc[0]["powod"] == "stop"


def test_pozycja_moze_polec_na_swiecy_wejscia():
    """Stop 2 ATR na M15 potrafi zostać zabrany jeszcze tą samą świecą,
    na której weszliśmy - silnik musi to zauważyć, a nie czekać do następnej."""
    swiece = zrob_swiece([
        (2000, 2005, 1995, 2000),
        (2000, 2005, 1975, 1980),   # wchodzimy po 2000 i od razu lecimy na stop
        (1980, 1985, 1975, 1980),
    ])
    sygnaly = sygnaly_z_listy(swiece, [1, 0, 0])

    transakcje, _ = uruchom_symulacje(swiece, sygnaly, pusty_m5())

    assert len(transakcje) == 1
    assert transakcje.iloc[0]["wyjscie"] - transakcje.iloc[0]["wejscie"] == pd.Timedelta("15min")
    assert transakcje.iloc[0]["powod"] == "stop"


# --- rejestr transakcji ---------------------------------------------------

def test_wynik_w_R_jest_rowny_dokladnie_jeden():
    """Strata na stopie to dokładnie -1 R, a zysk na celu dokładnie +1,5 R.

    Wynik w R musi odnosić się do kwoty ryzykowanej PRZY WEJŚCIU. Liczony
    z kapitału po transakcji dawałby -1,01 R zamiast -1 R, bo kapitał zdążył
    się już zmienić - drobiazg, ale psuje wszystkie statystyki liczone w R.
    """
    na_stopie = zrob_swiece([
        (2000, 2005, 1995, 2000),
        (2000, 2005, 1995, 2000),
        (2000, 2000, 1975, 1980),
    ])
    na_celu = zrob_swiece([
        (2000, 2005, 1995, 2000),
        (2000, 2005, 1995, 2000),
        (2000, 2035, 2000, 2030),
    ])
    sygnaly = sygnaly_z_listy(na_stopie, [1, 0, 0])

    strata, _ = uruchom_symulacje(na_stopie, sygnaly, pusty_m5())
    zysk, _ = uruchom_symulacje(na_celu, sygnaly, pusty_m5())

    assert strata.iloc[0]["zysk_w_R"] == pytest.approx(-1.0)
    assert zysk.iloc[0]["zysk_w_R"] == pytest.approx(1.5)


def test_kolejne_straty_wciaz_daja_rowno_minus_jeden_R():
    """Po kilku stratach kapitał jest niższy, więc kwota ryzyka też - ale
    wynik w R musi dalej wynosić -1, bo taki jest sens tej jednostki."""
    swiece = zrob_swiece([
        (2000, 2005, 1995, 2000),
        (2000, 2005, 1995, 2000),
        (2000, 2000, 1975, 1980),   # pierwsza strata
        (2000, 2005, 1995, 2000),
        (2000, 2005, 1995, 2000),
        (2000, 2000, 1975, 1980),   # druga strata
    ])
    sygnaly = sygnaly_z_listy(swiece, [1, 0, 0, 1, 0, 0])

    transakcje, _ = uruchom_symulacje(swiece, sygnaly, pusty_m5())

    assert len(transakcje) == 2
    assert transakcje["zysk_w_R"].tolist() == pytest.approx([-1.0, -1.0])
    # W dolarach druga strata jest już mniejsza, bo kapitał zmalał.
    assert abs(transakcje.iloc[1]["zysk"]) < abs(transakcje.iloc[0]["zysk"])


def test_rejestr_zapisuje_stan_wskaznikow_z_chwili_sygnalu():
    """Bez tego nie da się odpowiedzieć na pytanie, co łączyło najgorsze
    transakcje - a to jest metoda badawcza wskazana przez promotora."""
    swiece = zrob_swiece([
        (2000, 2005, 1995, 2000),
        (2000, 2005, 1995, 2000),
        (2000, 2035, 2000, 2030),
    ])
    # Doklejamy wskaźniki ręcznie, z rozpoznawalnymi wartościami.
    swiece["rsi"] = [55.0, 61.0, 70.0]
    swiece["hist"] = [0.5, 0.9, 1.2]
    swiece["ema200"] = [1990.0, 1990.0, 1990.0]

    sygnaly = sygnaly_z_listy(swiece, [1, 0, 0])

    transakcje, _ = uruchom_symulacje(swiece, sygnaly, pusty_m5())
    t = transakcje.iloc[0]

    # Sygnał padł na świecy 0, więc zapisany ma być JEJ stan, a nie świecy wejścia.
    assert t["we_rsi"] == pytest.approx(55.0)
    assert t["we_hist"] == pytest.approx(0.5)
    assert t["we_atr"] == pytest.approx(10.0)
    # Zamknięcie 2000 leży nad EMA(200) równą 1990. Pandas trzyma to jako swój
    # typ logiczny, więc porównujemy wartość, a nie tożsamość obiektu.
    assert bool(t["we_nad_ema200"]) is True


def test_brak_wskaznikow_w_danych_nie_wywraca_symulacji():
    """Silnik ma działać także na gołych świecach, np. w testach poprawności."""
    swiece = zrob_swiece([
        (2000, 2005, 1995, 2000),
        (2000, 2005, 1995, 2000),
        (2000, 2035, 2000, 2030),
    ])
    sygnaly = sygnaly_z_listy(swiece, [1, 0, 0])

    transakcje, _ = uruchom_symulacje(swiece, sygnaly, pusty_m5())

    assert len(transakcje) == 1
    assert "we_rsi" not in transakcje.columns


# --- punkty swapowe -------------------------------------------------------

def swiece_z_dluga_pozycja():
    """Pozycja otwarta na drugiej świecy, zamknięta na celu dwie doby później."""
    index = pd.date_range("2025-06-02 09:00", periods=3, freq="1D", tz="UTC")
    df = pd.DataFrame(index=index)
    for numer, nazwa in enumerate(["open", "high", "low", "close"]):
        srodek = np.array([
            [2000, 2005, 1995, 2000],
            [2000, 2005, 1995, 2000],
            [2000, 2035, 2000, 2030],
        ], dtype=float)[:, numer]
        df[nazwa] = srodek
        df["bid_" + nazwa] = srodek
        df["ask_" + nazwa] = srodek
    df["atr"] = 10.0
    return df


def test_swap_zerowy_nie_zmienia_wyniku():
    swiece = swiece_z_dluga_pozycja()
    sygnaly = sygnaly_z_listy(swiece, [1, 0, 0])

    bez, _ = uruchom_symulacje(swiece, sygnaly, pusty_m5(), swap=0.0)

    assert bez.iloc[0]["zysk"] == pytest.approx(1.5 * RYZYKO_W_DOLARACH)
    assert bez.iloc[0]["koszt_swapu"] == pytest.approx(0.0)


def test_swap_pomniejsza_wynik_o_policzalna_kwote():
    """Pozycja trzymana dobę, wartość 5 uncji po 2000 USD = 10 000 USD.
    Przy stawce 0,01% za dobę swap wynosi równo 1 USD."""
    swiece = swiece_z_dluga_pozycja()
    sygnaly = sygnaly_z_listy(swiece, [1, 0, 0])

    ze_swapem, _ = uruchom_symulacje(swiece, sygnaly, pusty_m5(), swap=0.0001)
    t = ze_swapem.iloc[0]

    # Dzienne OHLC: czas dotknięcia estymowany końcem świecy, dwa rollovery.
    assert t["koszt_swapu"] == pytest.approx(10000 * 2 * 0.0001)
    assert t["zysk"] == pytest.approx(1.5 * RYZYKO_W_DOLARACH - t["koszt_swapu"])


def test_pozycja_zamknieta_tego_samego_dnia_nie_placi_swapu():
    """Handel wewnątrzdniowy nie przechodzi przez noc, więc swapu nie ma."""
    swiece = zrob_swiece([
        (2000, 2005, 1995, 2000),
        (2000, 2005, 1975, 1980),   # wejście i stop na tej samej świecy
        (1980, 1985, 1975, 1980),
    ])
    sygnaly = sygnaly_z_listy(swiece, [1, 0, 0])

    transakcje, _ = uruchom_symulacje(swiece, sygnaly, pusty_m5(), swap=0.001)

    assert transakcje.iloc[0]["koszt_swapu"] == pytest.approx(0.0)
    assert transakcje.iloc[0]["zysk_w_R"] == pytest.approx(-1.0)


def test_dluzsze_trzymanie_kosztuje_wiecej_swapu():
    swiece = swiece_z_dluga_pozycja()
    sygnaly = sygnaly_z_listy(swiece, [1, 0, 0])

    maly, _ = uruchom_symulacje(swiece, sygnaly, pusty_m5(), swap=0.0001)
    duzy, _ = uruchom_symulacje(swiece, sygnaly, pusty_m5(), swap=0.0005)

    assert duzy.iloc[0]["koszt_swapu"] == pytest.approx(5 * maly.iloc[0]["koszt_swapu"])
    assert duzy.iloc[0]["zysk"] < maly.iloc[0]["zysk"]
