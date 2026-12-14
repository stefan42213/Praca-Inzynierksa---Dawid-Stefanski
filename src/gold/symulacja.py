"""Adapter sygnałów do wspólnego SilnikHandlu oraz pomocniczy rachunek.

To jest fundament całej pracy. System na wskaźnikach i agent uczenia ze
wzmocnieniem muszą działać na dokładnie tym samym silniku i tym samym modelu
kosztów - inaczej porównanie ich wyników niczego nie dowodzi, bo nie wiadomo,
czy różnica bierze się ze strategii, czy z tego, że jedna z nich handlowała
na łatwiejszych zasadach.

Trzy rzeczy, które ten silnik robi porządnie:

1. NIE ZAGLĄDA W PRZYSZŁOŚĆ. Sygnał powstaje na zamknięciu świecy, a pozycja
   otwiera się dopiero na otwarciu następnej. Inaczej symulacja handlowałaby
   po cenie, której w momencie decyzji nikt jeszcze nie znał.

2. KUPUJE PO ASK, SPRZEDAJE PO BID. Mamy pobrane obie strony rynku, więc
   spread nie jest tu żadnym założeniem - jest po prostu policzony.

3. ROZSTRZYGA KOLEJNOŚĆ SL/TP DANYMI M5. Gdy jedna świeca M15 dotyka i stop
   lossa, i take profitu, z samych OHLC nie wynika, co było pierwsze. Typowe
   dane M5 mogą ograniczyć niepewność, ale jej nie eliminują. Przy niepełnym
   wycinku lub dotknięciu obu poziomów w tym samym M5 przyjmujemy stop.
"""

import numpy as np
import pandas as pd

from .config import (KAPITAL_POCZATKOWY, MNOZNIK_ATR_STOP, PUNKTY_SWAPOWE,
                     RISK_REWARD, RYZYKO_NA_TRANSAKCJE)


# Kierunki pozycji - czytelniej niż 1 i -1 rozsiane po całym kodzie.
DLUGA = 1
KROTKA = -1


def policz_poziomy(cena_wejscia, atr, kierunek, mnoznik=None, rr=None):
    """Wylicza stop loss i take profit dla nowej pozycji.

    Stop stawiamy w odległości `mnoznik` razy ATR, więc przy spokojnym rynku
    jest bliżej, a przy rozchwianym dalej. Take profit wynika ze stosunku `rr` -
    promotor ustalił minimum 1:1,5.

    Oba parametry można podać z zewnątrz, żeby dało się zbadać ich wpływ bez
    ruszania konfiguracji. Pominięte biorą wartości domyślne z config.py.
    """
    mnoznik = MNOZNIK_ATR_STOP if mnoznik is None else mnoznik
    rr = RISK_REWARD if rr is None else rr

    odleglosc_stopu = mnoznik * atr
    odleglosc_celu = odleglosc_stopu * rr

    if kierunek == DLUGA:
        stop = cena_wejscia - odleglosc_stopu
        cel = cena_wejscia + odleglosc_celu
    else:
        stop = cena_wejscia + odleglosc_stopu
        cel = cena_wejscia - odleglosc_celu

    return stop, cel




def policz_zysk(pozycja, cena_wyjscia):
    """Zysk lub strata w dolarach. Dla krótkiej pozycji znak się odwraca."""
    roznica = cena_wyjscia - pozycja["cena_wejscia"]
    return pozycja["wielkosc"] * roznica * pozycja["kierunek"]


def policz_swap(pozycja, czas_wyjscia, stawka):
    """Koszt utrzymania pozycji przez noc.

    Naliczany od nominalnej wartości wejścia za każde przekroczenie rollover
    o 22:00 UTC. Nawet krótka pozycja przechodząca przez tę godzinę ponosi
    opłatę. To uproszczony model: bez stawek historycznych i triple-swap.

    Traktujemy swap jako koszt dla obu kierunków. U brokerów bywa dodatni dla
    jednej ze stron, ale zakładanie tego byłoby liczeniem na korzyść systemu.
    """
    if stawka <= 0:
        return 0.0

    # Jawny model uproszczony: opłata na rollover o 22:00 UTC, każdego dnia
    # kalendarzowego (bez historycznych stawek kierunkowych i triple-swap).
    rollover = pd.Timedelta("22h")
    dni = ((czas_wyjscia - rollover).normalize()
           - (pozycja["czas_wejscia"] - rollover).normalize()).days
    if dni <= 0:
        return 0.0

    wartosc_pozycji = pozycja["wielkosc"] * pozycja["cena_wejscia"]
    return wartosc_pozycji * dni * stawka


# Kolumny wskaźników zapisywane do rejestru w chwili wejścia w pozycję.
# Bez nich nie da się wykonać pętli badawczej, o którą prosił promotor:
# posortuj transakcje po stracie, obejrzyj najgorsze, znajdź wspólną cechę,
# dołóż filtr, zmierz wpływ. Cecha musi być z czegoś odczytana.
WSKAZNIKI_DO_REJESTRU = ["macd", "signal", "hist", "rsi", "atr", "ema200"]


def zrzut_wskaznikow(swieca_sygnalu):
    """Zapamiętuje stan wskaźników z chwili podjęcia decyzji.

    Bierzemy świecę SYGNAŁU, a nie świecę wejścia - to na jej zamknięciu zapadła
    decyzja i to te wartości widział system, gdy ją podejmował.

    Nazwy kolumn dostają przedrostek "we_" (jak "wejście"), żeby w rejestrze
    nie myliły się z niczym innym.
    """
    zrzut = {}

    for nazwa in WSKAZNIKI_DO_REJESTRU:
        if nazwa in swieca_sygnalu.index:
            zrzut["we_" + nazwa] = swieca_sygnalu[nazwa]

    # Położenie ceny względem EMA(200) to filtr trendu, więc zapisujemy je
    # osobno jako gotową odpowiedź prawda/fałsz, a nie dwie liczby do porównania.
    if "ema200" in swieca_sygnalu.index and "close" in swieca_sygnalu.index:
        zrzut["we_nad_ema200"] = bool(swieca_sygnalu["close"] > swieca_sygnalu["ema200"])

    return zrzut


def zbuduj_wpis(pozycja, czas_wyjscia, cena_wyjscia, powod, kapital_po, swap=0.0,
               prowizja=0.0):
    """Składa jeden wiersz rejestru transakcji.

    Wynik podajemy dwojako: w dolarach i w jednostkach R, czyli wielokrotnościach
    kwoty, którą ryzykowaliśmy wchodząc. Forma w R jest niezależna od stanu
    rachunku i od ceny złota w danym roku, więc transakcję z 2012 roku da się
    porównać z transakcją z 2026 bez żadnych przeliczeń.

    UWAGA: dzielimy przez kwotę ryzyka zapamiętaną PRZY WEJŚCIU, a nie
    przeliczoną z kapitału po transakcji. Inaczej strata na stopie wychodziłaby
    -1,01 R zamiast równo -1 R, bo kapitał zdążył się już zmienić.
    """
    zysk = policz_zysk(pozycja, cena_wyjscia) - swap - prowizja

    wpis = {
        "wejscie": pozycja["czas_wejscia"],
        "wyjscie": czas_wyjscia,
        "kierunek": "długa" if pozycja["kierunek"] == DLUGA else "krótka",
        "cena_wejscia": pozycja["cena_wejscia"],
        "cena_wyjscia": cena_wyjscia,
        "stop": pozycja["stop"],
        "cel": pozycja["cel"],
        "wielkosc": pozycja["wielkosc"],
        "powod": powod,
        "zysk": zysk,
        "zysk_w_R": zysk / pozycja["kwota_ryzyka"],
        # Ile z tego wyniku zjadł spread. Kupujemy po ask, a wychodzimy po bid,
        # więc pozycja startuje na minusie równym szerokości spreadu razy
        # wielkość. Zapisujemy to osobno, żeby dało się pokazać w pracy, jaki
        # udział w zysku brutto mają koszty.
        "koszt_spreadu": pozycja["koszt_spreadu"],
        "koszt_swapu": swap,
        "koszt_prowizji": prowizja,
        "kapital_po": kapital_po,
    }

    # Stan wskaźników dokładamy na końcu, żeby kolumny opisujące transakcję
    # zostały z przodu i rejestr dawał się czytać oczami.
    wpis.update(pozycja["wskazniki"])

    return wpis


def uruchom_symulacje(swiece, sygnaly, m5, wolno_otwierac=None,
                      mnoznik_stopu=None, rr=None, swap=None, **koszty):
    """Wspólny silnik wykonuje sygnały z poprzedniej świecy.

    Zwraca rejestr i pełną krzywą equity po każdej świecy. Ostatnia pozycja
    jest likwidowana po ostatnim close. Koszty opcjonalne: prowizja, poslizg,
    maks_dzwignia, mnoznik_spreadu (patrz SilnikHandlu).
    """
    from .silnik import SilnikHandlu

    if not sygnaly.index.equals(swiece.index):
        raise ValueError("Sygnały muszą mieć taki sam indeks jak świece")
    if not sygnaly.isin([-1, 0, 1]).all():
        raise ValueError("Sygnały muszą mieć wartości -1, 0 lub 1")
    silnik = SilnikHandlu(swiece, m5, wolno_otwierac, mnoznik_stopu, rr, swap, **koszty)
    wartosci = sygnaly.to_numpy()
    for i in range(1, len(swiece)):
        silnik.krok(i, wartosci[i - 1], ostatni=i == len(swiece) - 1)
    return silnik.rejestr(), silnik.krzywa()
