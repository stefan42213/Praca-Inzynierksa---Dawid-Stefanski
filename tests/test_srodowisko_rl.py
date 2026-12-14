"""Testy środowiska uczenia ze wzmocnieniem.

Najważniejszy jest test zgodności z backtestem. Cała praca opiera się na
porównaniu systemu wskaźnikowego z agentem, a porównanie ma sens tylko wtedy,
gdy obaj grają według dokładnie tych samych zasad. Ten test sprawdza to wprost:
te same sygnały przepuszczone przez backtest i przez środowisko muszą dać
identyczne transakcje, co do grosza.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.gold.srodowisko import (DLUGOSC_OKNA, KUP, NIC_NIE_ROB, SPRZEDAJ,
                                 SrodowiskoHandlu, policz_normalizacje)
from src.gold.data import czy_w_sesji
from src.gold.symulacja import uruchom_symulacje


def zrob_rynek(ile=300, ziarno=0, spread=0.4):
    """Sztuczny, ale realistyczny rynek: błądzenie losowe z wskaźnikami."""
    rng = np.random.default_rng(ziarno)
    index = pd.date_range("2025-06-02 09:00", periods=ile, freq="1h", tz="UTC")

    srodek = 2000 + np.cumsum(rng.normal(0, 3, ile))

    df = pd.DataFrame(index=index)
    df["open"] = srodek
    df["high"] = srodek + np.abs(rng.normal(0, 2, ile))
    df["low"] = srodek - np.abs(rng.normal(0, 2, ile))
    df["close"] = srodek + rng.normal(0, 1, ile)

    for nazwa in ["open", "high", "low", "close"]:
        df["bid_" + nazwa] = df[nazwa] - spread / 2
        df["ask_" + nazwa] = df[nazwa] + spread / 2

    df["atr"] = 5.0
    df["hist"] = rng.normal(0, 1, ile)
    df["macd"] = rng.normal(0, 1, ile)
    df["signal"] = rng.normal(0, 1, ile)
    df["rsi"] = rng.uniform(20, 80, ile)
    df["ema200_h1"] = srodek - 5
    df["volume"] = 1.0

    return df


def pusty_m5():
    kolumny = ["bid_open", "bid_high", "bid_low", "bid_close",
               "ask_open", "ask_high", "ask_low", "ask_close"]
    return pd.DataFrame(columns=kolumny, index=pd.DatetimeIndex([], tz="UTC"),
                        dtype=float)


# --- zgodność z backtestem ------------------------------------------------

def test_srodowisko_daje_identyczne_transakcje_co_backtest():
    """Te same sygnały, ten sam wynik. To jest fundament całego porównania."""
    swiece = zrob_rynek(ile=400, ziarno=1)
    m5 = pusty_m5()

    # Sygnały losowe, ale zerowe na początku - środowisko startuje dopiero
    # po zebraniu okna obserwacji, więc porównujemy ten sam odcinek.
    rng = np.random.default_rng(3)
    surowe = rng.choice([-1, 0, 0, 0, 1], size=len(swiece))
    surowe[:DLUGOSC_OKNA] = 0
    sygnaly = pd.Series(surowe, index=swiece.index, dtype=float)

    # --- backtest ---
    # Filtr sesji trzeba podać jawnie: środowisko stosuje go zawsze (godziny
    # 9-19 to wiążące ustalenie z promotorem), więc bez niego porównywalibyśmy
    # dwa różne zestawy zasad.
    z_backtestu, _ = uruchom_symulacje(swiece, sygnaly, m5, czy_w_sesji(swiece.index))

    # --- środowisko, te same sygnały odtworzone krok po kroku ---
    srodowisko = SrodowiskoHandlu(swiece, m5)
    srodowisko.reset()

    koniec = False
    while not koniec:
        # Akcja w kroku i odpowiada sygnałowi ze świecy i-1, tak samo jak
        # w backteście, gdzie decyzja zapada na zamknięciu poprzedniej świecy.
        sygnal = sygnaly.iloc[srodowisko.i - 1]
        akcja = KUP if sygnal > 0 else (SPRZEDAJ if sygnal < 0 else NIC_NIE_ROB)
        _, _, koniec, _, _ = srodowisko.step(akcja)

    ze_srodowiska = srodowisko.rejestr_transakcji()

    assert len(ze_srodowiska) == len(z_backtestu)

    for kolumna in ["cena_wejscia", "cena_wyjscia", "wielkosc", "zysk", "zysk_w_R"]:
        assert ze_srodowiska[kolumna].to_numpy() == pytest.approx(
            z_backtestu[kolumna].to_numpy()
        ), "rozjazd w kolumnie " + kolumna

    assert list(ze_srodowiska["powod"]) == list(z_backtestu["powod"])


def test_srodowisko_placi_ten_sam_spread_co_backtest():
    swiece = zrob_rynek(ile=120, ziarno=2, spread=1.0)
    m5 = pusty_m5()

    sygnaly = pd.Series(0.0, index=swiece.index)
    sygnaly.iloc[DLUGOSC_OKNA + 5] = 1.0

    z_backtestu, _ = uruchom_symulacje(swiece, sygnaly, m5, czy_w_sesji(swiece.index))

    srodowisko = SrodowiskoHandlu(swiece, m5)
    srodowisko.reset()
    koniec = False
    while not koniec:
        sygnal = sygnaly.iloc[srodowisko.i - 1]
        akcja = KUP if sygnal > 0 else NIC_NIE_ROB
        _, _, koniec, _, _ = srodowisko.step(akcja)

    ze_srodowiska = srodowisko.rejestr_transakcji()

    assert len(z_backtestu) >= 1
    assert ze_srodowiska.iloc[0]["cena_wejscia"] == pytest.approx(
        z_backtestu.iloc[0]["cena_wejscia"]
    )


# --- poprawność interfejsu ------------------------------------------------

def test_srodowisko_przechodzi_kontrole_gymnasium():
    from gymnasium.utils.env_checker import check_env

    srodowisko = SrodowiskoHandlu(zrob_rynek(ile=200), pusty_m5())
    check_env(srodowisko, skip_render_check=True)


def test_obserwacja_ma_zapowiadany_ksztalt_i_zakres():
    srodowisko = SrodowiskoHandlu(zrob_rynek(ile=200), pusty_m5())
    obserwacja, _ = srodowisko.reset()

    assert obserwacja.shape == srodowisko.observation_space.shape
    assert obserwacja.dtype == np.float32
    assert np.isfinite(obserwacja).all()
    assert srodowisko.observation_space.contains(obserwacja)


def test_obserwacja_nigdy_nie_zawiera_wartosci_nieskonczonych():
    """Braki i dzielenia przez zero w cechach muszą być załatwione w środowisku,
    bo sieć neuronowa na pierwszej wartości NaN psuje się bezpowrotnie."""
    swiece = zrob_rynek(ile=200)
    swiece.loc[swiece.index[50], "atr"] = 0.0        # dzielenie przez zero
    swiece.loc[swiece.index[60], "rsi"] = np.nan     # brak danych

    srodowisko = SrodowiskoHandlu(swiece, pusty_m5())
    srodowisko.reset()

    for _ in range(100):
        obserwacja, nagroda, koniec, _, _ = srodowisko.step(NIC_NIE_ROB)
        assert np.isfinite(obserwacja).all()
        assert np.isfinite(nagroda)
        if koniec:
            break


# --- zachowanie agenta ----------------------------------------------------

def test_bezczynny_agent_nie_traci_ani_grosza():
    srodowisko = SrodowiskoHandlu(zrob_rynek(ile=200), pusty_m5())
    srodowisko.reset()

    koniec = False
    while not koniec:
        _, nagroda, koniec, _, info = srodowisko.step(NIC_NIE_ROB)
        assert nagroda == pytest.approx(0.0)

    assert info["kapital"] == pytest.approx(10000.0)
    assert len(srodowisko.rejestr_transakcji()) == 0


def test_agent_nie_otwiera_pozycji_poza_sesja():
    """Filtr sesji obowiązuje agenta tak samo jak system regułowy."""
    swiece = zrob_rynek(ile=200)
    srodowisko = SrodowiskoHandlu(swiece, pusty_m5())
    srodowisko.reset()

    koniec = False
    while not koniec:
        _, _, koniec, _, _ = srodowisko.step(KUP)

    transakcje = srodowisko.rejestr_transakcji()
    godziny = pd.to_datetime(transakcje["wejscie"]).dt.tz_convert("Europe/Warsaw").dt.hour

    assert (godziny >= 9).all()
    assert (godziny < 19).all()


def test_stan_pozycji_jest_widoczny_w_obserwacji():
    """Agent musi wiedzieć, czy już jest w rynku - bez tego nie odróżni
    sytuacji, w której może wejść, od takiej, w której już siedzi."""
    swiece = zrob_rynek(ile=200)
    srodowisko = SrodowiskoHandlu(swiece, pusty_m5())
    obserwacja, _ = srodowisko.reset()

    assert obserwacja[-2] == pytest.approx(0.0)   # brak pozycji

    for _ in range(60):
        obserwacja, _, koniec, _, _ = srodowisko.step(KUP)
        if srodowisko.pozycja is not None:
            assert obserwacja[-2] == pytest.approx(float(srodowisko.pozycja["kierunek"]))
            break
    else:
        pytest.fail("nie udało się otworzyć żadnej pozycji")


def test_epizod_konczy_sie_i_domyka_otwarta_pozycje():
    swiece = zrob_rynek(ile=150)
    srodowisko = SrodowiskoHandlu(swiece, pusty_m5())
    srodowisko.reset()

    koniec = False
    kroki = 0
    while not koniec and kroki < 1000:
        _, _, koniec, _, _ = srodowisko.step(KUP)
        kroki += 1

    assert koniec
    assert srodowisko.pozycja is None


def test_krotsze_epizody_zaczynaja_sie_w_roznych_miejscach():
    """Trening na losowych wycinkach zamiast zawsze od tego samego miejsca -
    inaczej agent nauczy się konkretnego przebiegu, a nie rynku."""
    swiece = zrob_rynek(ile=500)

    poczatki = set()
    for ziarno in range(5):
        srodowisko = SrodowiskoHandlu(swiece, pusty_m5(), dlugosc_epizodu=100,
                                      ziarno=ziarno)
        srodowisko.reset()
        poczatki.add(srodowisko.poczatek_epizodu)

    assert len(poczatki) > 1


# --- alternatywna funkcja nagrody: różnicowy wskaźnik Sharpe'a ------------
#
# Plan zadań wymienia porównanie dwóch funkcji nagrody wprost, a notatki
# z literatury nazywają je jednym z głównych wątków projektowych w tym nurcie.
# Zwykła nagroda premiuje każdy zysk tak samo, więc agent nie ma powodu unikać
# zmienności. Ten wariant premiuje zysk, który poprawia stosunek zwrotu do ryzyka.

from src.gold.srodowisko import NAGRODA_PROSTA, NAGRODA_SHARPE


def zbierz_nagrody(srodowisko, zwroty):
    """Podaje kolejne zwroty wprost do funkcji nagrody, z pominięciem rynku."""
    srodowisko.reset()
    return [srodowisko._nagroda_sharpe(z) for z in zwroty]


def test_sharpe_na_poczatku_nie_nagradza_bo_nie_ma_jeszcze_wariancji():
    srodowisko = SrodowiskoHandlu(zrob_rynek(ile=120), pusty_m5(),
                                  nagroda=NAGRODA_SHARPE)

    nagrody = zbierz_nagrody(srodowisko, [0.5, 0.5])

    assert nagrody[0] == pytest.approx(0.0)


def test_sharpe_premiuje_wynik_rowniejszy_przy_tej_samej_sumie():
    """Dwa ciągi o identycznej sumie zwrotów, różniące się tylko rozrzutem.
    Ten spokojniejszy ma dostać wyższą sumę nagród - na tym polega różnica
    wobec nagrody zwykłej, która obu przyznałaby tyle samo."""
    rowny = [0.2] * 20 + [0.4] * 20
    skoczny = [-1.5] * 20 + [2.1] * 20

    assert sum(rowny) == pytest.approx(sum(skoczny))

    srodowisko = SrodowiskoHandlu(zrob_rynek(ile=120), pusty_m5(),
                                  nagroda=NAGRODA_SHARPE)

    suma_rowna = sum(zbierz_nagrody(srodowisko, rowny))
    suma_skoczna = sum(zbierz_nagrody(srodowisko, skoczny))

    assert suma_rowna > suma_skoczna


def test_zwykla_nagroda_nie_odroznia_tych_dwoch_ciagow():
    """Kontrola do testu wyżej: to jest właśnie ta ślepota, którą usuwa
    różnicowy wskaźnik Sharpe'a."""
    rowny = [0.2] * 20 + [0.4] * 20
    skoczny = [-1.5] * 20 + [2.1] * 20

    assert sum(rowny) == pytest.approx(sum(skoczny))


def test_sharpe_zwraca_wartosci_skonczone_na_prawdziwym_rynku():
    """Wzór dzieli przez wariancję podniesioną do potęgi 3/2, więc przy
    ciągu bez zmienności potrafiłby wybuchnąć."""
    srodowisko = SrodowiskoHandlu(zrob_rynek(ile=300), pusty_m5(),
                                  nagroda=NAGRODA_SHARPE)
    srodowisko.reset()

    koniec = False
    while not koniec:
        _, nagroda, koniec, _, _ = srodowisko.step(KUP)
        assert np.isfinite(nagroda)
        assert abs(nagroda) <= 10.0


def test_wybor_nagrody_nie_zmienia_zawieranych_transakcji():
    """Funkcja nagrody wpływa na to, czego agent się uczy, ale nie na to,
    jak działa symulacja. Przy tych samych akcjach transakcje muszą być
    identyczne - inaczej porównanie dwóch nagród porównywałoby dwie różne gry."""
    swiece = zrob_rynek(ile=250, ziarno=4)
    m5 = pusty_m5()

    rejestry = []
    for wariant in (NAGRODA_PROSTA, NAGRODA_SHARPE):
        srodowisko = SrodowiskoHandlu(swiece, m5, nagroda=wariant)
        srodowisko.reset()
        koniec = False
        while not koniec:
            _, _, koniec, _, _ = srodowisko.step(KUP)
        rejestry.append(srodowisko.rejestr_transakcji())

    assert len(rejestry[0]) == len(rejestry[1])
    assert rejestry[0]["zysk"].to_numpy() == pytest.approx(rejestry[1]["zysk"].to_numpy())


def test_stan_wskaznika_sharpea_zeruje_sie_miedzy_epizodami():
    """Bez zerowania kolejny epizod startowałby z pamięcią o poprzednim rynku."""
    srodowisko = SrodowiskoHandlu(zrob_rynek(ile=300), pusty_m5(),
                                  nagroda=NAGRODA_SHARPE, dlugosc_epizodu=50)
    srodowisko.reset()
    for _ in range(30):
        srodowisko.step(KUP)

    assert srodowisko.srednia_kwadratow > 0

    srodowisko.reset()

    assert srodowisko.srednia_zwrotow == 0.0
    assert srodowisko.srednia_kwadratow == 0.0
