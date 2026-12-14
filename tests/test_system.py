"""Testy reguł systemu wskaźnikowego.

Najważniejszy jest pierwszy: przenoszenie EMA(200) z interwału godzinowego
na świece 15-minutowe. Świeca H1 opisana godziną 10:00 zamyka się dopiero
o 11:00, więc o 10:15 jej wartości NIE SĄ jeszcze znane. Pomyłka w tym miejscu
daje systemowi dostęp do przyszłości i nie objawia się niczym poza lepszymi
wynikami.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.gold import system as s


def zrob_h1(ceny, poczatek="2025-06-02 09:00"):
    index = pd.date_range(poczatek, periods=len(ceny), freq="1h", tz="UTC")
    return pd.DataFrame({"close": [float(c) for c in ceny]}, index=index)


def zrob_m15(ile, poczatek="2025-06-02 09:00", cena=2000.0):
    index = pd.date_range(poczatek, periods=ile, freq="15min", tz="UTC")
    return pd.DataFrame({"close": [cena] * ile}, index=index)


# --- przenoszenie trendu z H1 --------------------------------------------

def test_swiece_m15_uzywaja_wartosci_h1_dopiero_po_jej_zamknieciu():
    """Świeca H1 z godziny 10:00 zamyka się o 11:00. Świece M15 o 10:15, 10:30
    i 10:45 muszą więc korzystać jeszcze z wartości ze świecy 09:00."""
    h1 = zrob_h1([100.0, 200.0, 300.0])          # 09:00, 10:00, 11:00
    m15 = zrob_m15(12)                            # 09:00 - 11:45

    wynik = s.dodaj_trend_z_h1(m15, h1, okres=1)  # okres 1 -> EMA równa cenie

    ema = wynik["ema200_h1"]

    # Przed zamknięciem pierwszej świecy H1 nie ma jeszcze żadnej wartości.
    assert pd.isna(ema.loc["2025-06-02 09:00+00:00"])
    assert pd.isna(ema.loc["2025-06-02 09:30+00:00"])
    # Decyzja ze świecy 09:45 zapada o 10:00, gdy H1 09:00 jest już zamknięta.
    assert ema.loc["2025-06-02 09:45+00:00"] == pytest.approx(100.0)

    # O 10:00 zamknęła się świeca 09:00, więc znamy jej wartość: 100.
    assert ema.loc["2025-06-02 10:00+00:00"] == pytest.approx(100.0)
    assert ema.loc["2025-06-02 10:30+00:00"] == pytest.approx(100.0)
    assert ema.loc["2025-06-02 10:45+00:00"] == pytest.approx(200.0)

    # Dopiero o 11:00 dochodzi wartość ze świecy 10:00, czyli 200.
    assert ema.loc["2025-06-02 11:00+00:00"] == pytest.approx(200.0)


def test_wartosc_z_przyszlosci_nigdy_nie_wycieka_wstecz():
    """Dołożenie kolejnych świec godzinowych nie może zmienić wartości
    przypisanych wcześniejszym świecom M15."""
    krotkie_h1 = zrob_h1([100.0, 200.0, 300.0])
    dlugie_h1 = zrob_h1([100.0, 200.0, 300.0, 999.0, 999.0])
    m15 = zrob_m15(12)

    z_krotkich = s.dodaj_trend_z_h1(m15, krotkie_h1, okres=1)["ema200_h1"]
    z_dlugich = s.dodaj_trend_z_h1(m15, dlugie_h1, okres=1)["ema200_h1"]

    pd.testing.assert_series_equal(z_krotkich, z_dlugich)


def test_polozenie_wzgledem_ema_jest_liczone_wzgledem_ceny_m15():
    h1 = zrob_h1([100.0, 100.0, 100.0])
    m15 = zrob_m15(12, cena=150.0)

    wynik = s.dodaj_trend_z_h1(m15, h1, okres=1)

    assert bool(wynik["nad_ema200_h1"].loc["2025-06-02 10:00+00:00"]) is True


# --- wyzwalacz MACD -------------------------------------------------------

def zrob_swiece_z_histogramem(wartosci):
    index = pd.date_range("2025-06-02 09:00", periods=len(wartosci),
                          freq="15min", tz="UTC")
    return pd.DataFrame({"hist": [float(h) for h in wartosci]}, index=index)


def test_macd_wyzwala_przy_przejsciu_przez_zero():
    swiece = zrob_swiece_z_histogramem([-1.0, -0.5, 0.5, 1.0, -0.2])

    sygnaly = s.przeciecie_macd(swiece)

    assert sygnaly.iloc[0] == 0     # brak poprzedniej świecy
    assert sygnaly.iloc[1] == 0     # nadal pod zerem
    assert sygnaly.iloc[2] == 1     # przejście w górę
    assert sygnaly.iloc[3] == 0     # już po przecięciu, nie powtarzamy
    assert sygnaly.iloc[4] == -1    # przejście w dół


# --- filtry ---------------------------------------------------------------

def test_filtr_trendu_kasuje_sygnal_pod_prad():
    index = pd.date_range("2025-06-02 09:00", periods=2, freq="15min", tz="UTC")
    swiece = pd.DataFrame({"nad_ema200_h1": [True, False]}, index=index)
    sygnaly = pd.Series([1.0, 1.0], index=index)

    wynik = s.filtr_trendu(sygnaly, swiece)

    assert wynik.iloc[0] == 1     # długa nad EMA - przechodzi
    assert wynik.iloc[1] == 0     # długa pod EMA - kasowana


def test_filtr_rsi_nie_pozwala_kupowac_wykupionego():
    index = pd.date_range("2025-06-02 09:00", periods=3, freq="15min", tz="UTC")
    swiece = pd.DataFrame({"rsi": [50.0, 85.0, 15.0]}, index=index)
    sygnaly = pd.Series([1.0, 1.0, -1.0], index=index)

    wynik = s.filtr_rsi(sygnaly, swiece)

    assert wynik.iloc[0] == 1     # RSI w normie
    assert wynik.iloc[1] == 0     # kupno przy RSI 85 - kasowane
    assert wynik.iloc[2] == 0     # sprzedaż przy RSI 15 - kasowana


def test_filtr_zmiennosci_kasuje_sygnaly_na_martwym_rynku():
    # Zmienność waha się wokół 5, a na końcu rynek zamiera.
    # ATR musi się wahać, bo filtr porównuje go z jego własną medianą -
    # przy dosłownie stałej zmienności mediana równa się bieżącej wartości
    # i nie przechodzi nic.
    atr = [4.0, 6.0] * 20 + [0.5] * 10
    index = pd.date_range("2025-06-02", periods=len(atr), freq="15min", tz="UTC")
    swiece = pd.DataFrame({"atr": atr}, index=index)
    sygnaly = pd.Series(1.0, index=index)

    wynik = s.filtr_zmiennosci(sygnaly, swiece, okno=20)

    assert wynik.iloc[-1] == 0    # ATR 0,5 przy medianie 5,0 - kasowane
    assert wynik.iloc[35] == 1    # ATR 6,0, powyżej mediany - przechodzi
    assert wynik.iloc[34] == 0    # ATR 4,0, poniżej mediany - kasowane


def test_filtr_zmiennosci_przy_stalej_zmiennosci_nie_przepuszcza_nic():
    """Zachowanie brzegowe warte odnotowania: gdy ATR jest dokładnie równy
    swojej medianie, warunek "powyżej typowej zmienności" nie jest spełniony.
    Na prawdziwych danych nie ma to znaczenia, bo zmienność zawsze faluje,
    ale w pracy warto wiedzieć, że filtr z definicji odsiewa mniej więcej
    połowę sygnałów."""
    atr = [5.0] * 50
    index = pd.date_range("2025-06-02", periods=len(atr), freq="15min", tz="UTC")
    swiece = pd.DataFrame({"atr": atr}, index=index)
    sygnaly = pd.Series(1.0, index=index)

    wynik = s.filtr_zmiennosci(sygnaly, swiece, okno=20)

    assert (wynik == 0).all()


# --- warianty -------------------------------------------------------------

def test_kolejne_warianty_sa_coraz_bardziej_wybredne():
    """Każdy wariant tylko dokłada filtr, więc nie może dopuścić sygnału,
    którego nie dopuścił poprzedni."""
    rng = np.random.default_rng(5)
    ile = 600
    index = pd.date_range("2025-06-02", periods=ile, freq="15min", tz="UTC")

    swiece = pd.DataFrame({
        "hist": rng.normal(0, 1, ile),
        "rsi": rng.uniform(10, 90, ile),
        "atr": rng.uniform(1, 5, ile),
        "nad_ema200_h1": rng.random(ile) > 0.5,
    }, index=index)

    v0 = s.wariant_v0(swiece) != 0
    v1 = s.wariant_v1(swiece) != 0
    v2 = s.wariant_v2(swiece) != 0
    v3 = s.wariant_v3(swiece) != 0

    assert v1.sum() <= v0.sum()
    assert v2.sum() <= v1.sum()
    assert v3.sum() <= v2.sum()

    # I to nie byle jak - każdy sygnał wariantu węższego musi być w szerszym.
    assert (~v1 | v0).all()
    assert (~v2 | v1).all()
    assert (~v3 | v2).all()
