"""Koncepcje promotora z listopada 2026: algorytm SMA/MACD i zgodność interwałów.

Mail promotora:
    "MA(20) oraz MA(200) do wyznaczania kierunku, MACD + samo signal MACD
     do otwierania zleceń, TF: 1D"
oraz koncepcja 3: handel z trendem tylko wtedy, gdy te same zdarzenia
występują jednocześnie na D1, H4, H1 i M15, z wyzwalaczem na H1 albo M15.

JAK TO ROZUMIEMY
Kierunek: SMA(20) powyżej SMA(200) na świecach dziennych oznacza trend
wzrostowy - wolno tylko kupować. Poniżej - wolno tylko sprzedawać.

Wyzwalacz: linia MACD przecina linię sygnału w kierunku trendu. To jest ten
sam moment, w którym histogram MACD przechodzi przez zero, bo histogram to
właśnie różnica MACD i sygnału. Wyzwalacz jest więc identyczny jak w V0-V3,
zmienia się tylko filtr kierunku. "Samo signal" czytamy jako "bez dodatkowych
filtrów RSI i ATR". Drugą możliwą interpretację (przecięcie zera przez linię
sygnału) liczymy tylko pomocniczo, na części rozwojowej.

WARIANTY ALGORYTMU
    A-H1   kierunek z D1, wyzwalacz MACD na H1, stop 4 ATR(H1)  <- główny
    A-D1   kierunek i wyzwalacz z D1, wejście o 9:00 następnego dnia
           handlowego, stop 2 ATR(D1)                           <- dosłowny
    K-H1   zgodność stanów D1, H4, M15 + wyzwalacz MACD na H1
    K-M15  zgodność stanów D1, H4, H1 + wyzwalacz MACD na M15

Główny wariant wybraliśmy z góry, przed obejrzeniem jakichkolwiek wyników:
na D1 przecięć MACD zgodnych z trendem jest kilka w roku, za mało na
porównanie z agentem. Promotor sam wskazał zresztą wyzwalacz na 1H i 15 min.

Stan "byczy" na interwale (używany w koncepcji 3): SMA(20) > SMA(200)
oraz MACD > sygnał. Stan "niedźwiedzi": obie nierówności odwrotnie.
"""

from functools import lru_cache

import numpy as np
import pandas as pd

from .data import czy_w_sesji, wytnij_okres
from .indicators import atr, macd
from .interwaly import dodaj_koniec, przenies
from .dane_koncepcji import KATALOG
from .system import OKNO_ZMIENNOSCI, dodaj_trend_z_h1
from .indicators import dodaj_wskazniki

SMA_KROTKA = 20
SMA_DLUGA = 200

# Odległość stopu w wielokrotnościach ATR. Dla H1 i M15 zostaje 4 ATR(H1),
# jak w dotychczasowym systemie V3. Dla wariantu dziennego przyjmujemy
# z góry 2 ATR(D1) - tzw. "2N" znane z reguł Żółwi (Faith, Way of the Turtle).
# Wrażliwość na 1,5 i 3 ATR sprawdzamy wyłącznie na części rozwojowej.
STOP_H1 = 4.0
STOP_D1 = 2.0

INTERWALY = {"m5": "5min", "m15": "15min", "h1": "1h", "h4": "4h", "d1": "1D"}


def sma(ceny, okres):
    """Zwykła średnia arytmetyczna z ostatnich `okres` zamknięć."""
    return ceny.rolling(okres, min_periods=okres).mean()


def wskazniki_interwalu(swiece):
    """SMA(20), SMA(200), MACD(12, 26, 9) i ATR(14) dla jednego interwału."""
    wynik = pd.DataFrame(index=swiece.index)
    wynik["close"] = swiece["close"]
    wynik["sma20"] = sma(swiece["close"], SMA_KROTKA)
    wynik["sma200"] = sma(swiece["close"], SMA_DLUGA)
    wynik = wynik.join(macd(swiece["close"]))
    wynik["atr"] = atr(swiece)
    gotowe = wynik["sma200"].notna() & wynik["signal"].notna()
    wynik["trend"] = np.where(gotowe, np.sign(wynik["sma20"] - wynik["sma200"]), 0.0)
    wynik["pęd"] = np.where(gotowe, np.sign(wynik["hist"]), 0.0)
    # Stan +1: trend wzrostowy i MACD nad sygnałem; -1: oba w dół; 0: niezgodne.
    wynik["stan"] = np.where(wynik["trend"] == wynik["pęd"], wynik["trend"], 0.0)
    poprzedni = wynik["hist"].shift(1)
    wynik["przeciecie"] = np.where((wynik["hist"] > 0) & (poprzedni <= 0), 1.0,
                                   np.where((wynik["hist"] < 0) & (poprzedni >= 0), -1.0, 0.0))
    poprzedni_sygnal = wynik["signal"].shift(1)
    wynik["sygnal_zero"] = np.where((wynik["signal"] > 0) & (poprzedni_sygnal <= 0), 1.0,
                                    np.where((wynik["signal"] < 0) & (poprzedni_sygnal >= 0), -1.0, 0.0))
    if "koniec" in swiece:
        wynik["koniec"] = swiece["koniec"]
    return wynik


@lru_cache(maxsize=8)
def plik(interwal):
    ramka = pd.read_parquet(KATALOG / ("xauusd_%s.parquet" % interwal))
    ramka.attrs["interwal"] = INTERWALY[interwal]
    return ramka


@lru_cache(maxsize=8)
def wskazniki(interwal):
    swiece = plik(interwal)
    if interwal in ("m15", "h1"):
        swiece = dodaj_koniec(swiece)
    return wskazniki_interwalu(swiece)


PRZENOSZONE = ["sma20", "sma200", "macd", "signal", "hist", "atr", "close",
               "trend", "stan"]


def dolacz_wyzsze(siatka, interwaly):
    """Dokleja do świec siatki wartości wyższych interwałów, znane w chwili decyzji."""
    wynik = siatka.copy()
    for interwal in interwaly:
        wyzsze = wskazniki(interwal)
        przeniesione = przenies(wyzsze, siatka, PRZENOSZONE)
        for kolumna in PRZENOSZONE:
            wynik["%s_%s" % (kolumna, interwal)] = przeniesione[kolumna].to_numpy()
    return wynik


def stan_m15_na_h1(siatka_h1):
    """Stan M15 widziany na zamknięciu świecy H1 (ostatnia zamknięta M15)."""
    m15 = wskazniki("m15")
    return przenies(m15, siatka_h1, ["stan", "trend"])


@lru_cache(maxsize=2)
def rynek_h1():
    """Świece H1 z kompletem cech: dotychczasowe (jak w zbiory.py) i nowe.

    Dotychczasowe cechy liczymy dokładnie tak jak w zbiory._cechy, żeby
    stary agent PPO i system V3 dało się ocenić na nowych danych tak samo
    jak wcześniej. Nowe kolumny opisują D1, H4 i własne SMA H1.
    """
    h1 = plik("h1")
    wynik = dodaj_trend_z_h1(dodaj_wskazniki(h1), h1)
    wynik["atr_typowa"] = wynik.atr.rolling(
        OKNO_ZMIENNOSCI, min_periods=OKNO_ZMIENNOSCI // 2).median()
    wynik["atr_sredni"] = wynik.atr.rolling(200, min_periods=50).mean()
    wynik["koniec"] = wynik.index + pd.Timedelta("1h")
    wlasne = wskazniki("h1")
    for kolumna in ("sma20", "sma200", "trend", "stan", "przeciecie", "sygnal_zero"):
        wynik[kolumna + "_h1"] = wlasne[kolumna].to_numpy()
    wynik = dolacz_wyzsze(wynik, ["d1", "h4"])
    stan15 = stan_m15_na_h1(wynik)
    wynik["stan_m15"] = stan15["stan"].to_numpy()
    wynik["trend_m15"] = stan15["trend"].to_numpy()
    wynik = wynik.drop(columns=["koniec"])
    wynik.attrs["interwal"] = "1h"
    return dodaj_sygnaly_h1(wynik)


@lru_cache(maxsize=2)
def rynek_m15():
    """Świece M15 do wariantu K-M15. Stop liczymy z ATR(H1), nie z ATR(M15)."""
    m15 = plik("m15")
    wynik = dodaj_wskazniki(m15)
    wynik["koniec"] = wynik.index + pd.Timedelta("15min")
    wlasne = wskazniki("m15")
    for kolumna in ("sma20", "sma200", "trend", "stan", "przeciecie"):
        wynik[kolumna + "_m15"] = wlasne[kolumna].to_numpy()
    h1 = wskazniki("h1")
    przeniesione = przenies(h1, wynik, ["stan", "atr"])
    wynik["stan_h1"] = przeniesione["stan"].to_numpy()
    wynik["atr_h1"] = przeniesione["atr"].to_numpy()
    wynik = dolacz_wyzsze(wynik, ["d1", "h4"])
    wynik = wynik.drop(columns=["koniec"])
    wynik.attrs["interwal"] = "15min"
    kierunek = wynik["przeciecie_m15"]
    zgodne = ((wynik["trend_m15"] == kierunek) & (wynik["stan_h1"] == kierunek)
              & (wynik["stan_h4"] == kierunek) & (wynik["stan_d1"] == kierunek))
    wynik["sygnal_K_M15"] = kierunek.where(zgodne & (kierunek != 0), 0.0)
    return wynik


def dodaj_sygnaly_h1(h1):
    """Sygnały wszystkich wariantów na siatce H1 (wartość -1, 0 albo +1).

    Sygnał na świecy i oznacza decyzję podjętą na jej zamknięciu. Silnik
    wykona go na otwarciu świecy i+1, jeśli wypada ona w godzinach 9-19.
    """
    wynik = h1.copy()
    kierunek_d1 = wynik["trend_d1"].fillna(0.0)
    wyzwalacz = wynik["przeciecie_h1"]
    wynik["sygnal_A_H1"] = wyzwalacz.where((wyzwalacz == kierunek_d1) & (wyzwalacz != 0), 0.0)
    zero = wynik["sygnal_zero_h1"]
    wynik["sygnal_A_H1_zero"] = zero.where((zero == kierunek_d1) & (zero != 0), 0.0)
    zgodne = ((wynik["trend_h1"] == wyzwalacz) & (wynik["stan_d1"] == wyzwalacz)
              & (wynik["stan_h4"] == wyzwalacz) & (wynik["stan_m15"] == wyzwalacz))
    wynik["sygnal_K_H1"] = wyzwalacz.where(zgodne & (wyzwalacz != 0), 0.0)
    wynik["kierunek_d1"] = kierunek_d1
    wynik["sygnal_A_D1"] = sygnaly_dzienne(wynik, "przeciecie")
    wynik["sygnal_A_D1_zero"] = sygnaly_dzienne(wynik, "sygnal_zero")
    return wynik


def sygnaly_dzienne(h1, kolumna):
    """Przecięcie MACD na D1 w kierunku trendu D1, wykonywane w najbliższej sesji.

    Świeca dzienna zamyka się o 17:00 w Nowym Jorku (23:00 lub 22:00 w Polsce),
    gdy okno 9-19 jest już zamknięte. Sygnał przenosimy więc na pierwszą
    godzinę sesji następnego dnia: wpisujemy go na świecę H1 poprzedzającą
    tę godzinę, a silnik wykonuje go na jej otwarciu. Świeca, na której
    zapisujemy sygnał, kończy się po zamknięciu dnia - nic nie jest więc
    użyte przed chwilą, w której było znane.
    """
    d1 = wskazniki("d1")
    zdarzenia = d1[(d1[kolumna] != 0) & (d1[kolumna] == d1["trend"])]
    sygnaly = pd.Series(0.0, index=h1.index)
    w_sesji = czy_w_sesji(h1.index).to_numpy()
    otwarcie = h1.get("otwarcie_dostepne", pd.Series(True, index=h1.index)).to_numpy(dtype=bool)
    konce = (h1.index + pd.Timedelta("1h")).asi8
    dozwolone = np.flatnonzero(w_sesji & otwarcie)
    for koniec_dnia, kierunek in zip(pd.DatetimeIndex(zdarzenia["koniec"]).asi8,
                                     zdarzenia[kolumna].to_numpy()):
        # Pierwsza dozwolona świeca j, której poprzedniczka kończy się po zamknięciu dnia.
        kandydaci = dozwolone[dozwolone >= 1]
        ktore = kandydaci[konce[kandydaci - 1] >= koniec_dnia]
        if len(ktore):
            sygnaly.iloc[ktore[0] - 1] = kierunek
    return sygnaly


def atr_dzienny_jako_stop(h1):
    """Ramka do silnika z ATR(D1) w kolumnie 'atr' - stop wariantu dziennego.

    Silnik stawia stop w odległości mnożnik x atr świecy sygnału. Dla wariantu
    dziennego chcemy zmienności dziennej, więc podmieniamy kolumnę w kopii.
    """
    kopia = h1.copy()
    kopia["atr"] = h1["atr_d1"]
    return kopia


def atr_godzinowy_jako_stop(m15):
    kopia = m15.copy()
    kopia["atr"] = m15["atr_h1"]
    return kopia


def wczytaj_okres(od, do, siatka="h1"):
    """Wskaźniki liczone na całej historii, potem wycięcie [od, do)."""
    swiece = rynek_h1() if siatka == "h1" else rynek_m15()
    wynik = wytnij_okres(swiece, od, do)
    m5 = wytnij_okres(plik("m5"), od, do)
    wynik.attrs["interwal"] = swiece.attrs["interwal"]
    return wynik, m5
