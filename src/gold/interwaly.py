"""Świece dzienne (D1) i czterogodzinne (H4) oraz przenoszenie ich na niższe interwały.

Promotor w listopadzie 2026 zaproponował, żeby kierunek wyznaczać na świecach
dziennych, a w koncepcji 3 sprawdzać zgodność sygnałów na D1, H4, H1 i M15.
Do tej pory mieliśmy tylko M15 i H1, więc ten moduł dokłada dwa wyższe interwały.

GDZIE KOŃCZY SIĘ DZIEŃ NA RYNKU ZŁOTA?
Nie o północy UTC. Handel złotem spot zamyka się codziennie o 17:00 czasu
nowojorskiego i rusza ponownie godzinę później. Ta godzina jest umownym końcem
doby handlowej u większości brokerów. Gdyby ciąć dni o północy UTC, w każdą
niedzielę powstawałaby kilkugodzinna "świeczka" od otwarcia rynku do północy.
Taki niedzielny ogryzek liczyłby się w SMA(20) jak pełny dzień i psuł średnie.

Dlatego dobę liczę od 17:00 do 17:00 czasu nowojorskiego. Niedzielny wieczór
dokleja się wtedy do poniedziałku i w tygodniu jest pięć pełnych świec.
Świece H4 liczę tak samo od 17:00: 17, 21, 1, 5, 9 i 13 czasu nowojorskiego.

Zmiana czasu w USA wypada w niedzielę o 2:00 w nocy, kiedy rynek jest
zamknięty. Liczenie na "zegarze ściennym" Nowego Jorku jest więc jednoznaczne.

KIEDY WARTOŚĆ WYŻSZEGO INTERWAŁU JEST ZNANA?
Dokładnie tak jak przy EMA z H1 przenoszonej na M15: dopiero po zamknięciu
świecy. Świeca dzienna z czwartku kończy się w czwartek o 17:00 czasu
nowojorskiego. Wcześniej żadna decyzja nie może korzystać z jej zamknięcia,
SMA(20) ani MACD. Funkcja `przenies` pilnuje tego jawnie przez kolumnę `koniec`.
"""

import numpy as np
import pandas as pd

from .data import JAK_SKLEJAC, dlugosc_swiecy

STREFA_NY = "America/New_York"
# Przesunięcie, po którym 17:00 czasu nowojorskiego staje się północą.
# Wtedy "dzień handlowy" to zwykła data kalendarzowa przesuniętego zegara.
PRZESUNIECIE_DOBY = pd.Timedelta("7h")

INTERWALY_NY = {"1D": pd.Timedelta("1D"), "4h": pd.Timedelta("4h")}


# Najmniejsza świeca, którą zostawiamy jako osobną. Krótsze "okruchy"
# (np. kilka notowań w Wielki Piątek) doklejamy do następnej świecy.
MIN_M5 = {"1D": 36, "4h": 6}


def klucz_ny(index, interwal):
    """Etykieta świecy na przesuniętym zegarze nowojorskim (bez strefy).

    W latach 2011-2012 źródło ma notowania także po piątkowym zamknięciu
    i w niedzielę przed otwarciem. Tworzyłyby one świece "sobotnie"
    i "niedzielne" z kilkoma notowaniami. Robimy z nimi to samo co brokerzy:
    doklejamy je do pierwszej świecy poniedziałku (na przesuniętym zegarze
    poniedziałek zaczyna się w niedzielę o 17:00 czasu nowojorskiego).
    """
    sciana = index.tz_convert(STREFA_NY).tz_localize(None) + PRZESUNIECIE_DOBY
    klucze = sciana.floor(interwal)
    dzien = klucze.dayofweek
    weekend = dzien >= 5
    poniedzialek = klucze.normalize() + pd.to_timedelta(7 - dzien, unit="D")
    return pd.DatetimeIndex(np.where(weekend, poniedzialek, klucze))


def doklej_okruchy(klucze, interwal, prog=None):
    """Świece z bardzo małą liczbą notowań łączy z następną świecą."""
    prog = MIN_M5[interwal] if prog is None else prog
    klucze = pd.Series(klucze)
    for _ in range(10):
        liczby = klucze.value_counts().sort_index()
        male = liczby[liczby < prog]
        # Ostatniej świecy nie ma z czym połączyć - zostaje taka, jaka jest.
        male = male[male.index < liczby.index[-1]]
        if male.empty:
            break
        nastepne = pd.Series(liczby.index[1:], index=liczby.index[:-1])
        klucze = klucze.replace(nastepne.loc[male.index].to_dict())
    return pd.DatetimeIndex(klucze)


def z_klucza_do_utc(klucze):
    """Odwrotność klucz_ny: zegar ścienny Nowego Jorku z powrotem na UTC."""
    sciana = pd.DatetimeIndex(klucze) - PRZESUNIECIE_DOBY
    return sciana.tz_localize(STREFA_NY).tz_convert("UTC")


def agreguj_ny(df, interwal):
    """Skleja świece M5 do D1 albo H4 według doby kończącej się o 17:00 w Nowym Jorku.

    Reguły sklejania są te same co w data.agreguj: otwarcie z pierwszej świecy,
    zamknięcie z ostatniej, maksimum z maksimów, minimum z minimów, wolumen
    sumujemy, spread uśredniamy.

    Indeks wyniku to POCZĄTEK świecy w UTC, a kolumna `koniec` to chwila jej
    zamknięcia w UTC. Przy dobie handlowej długość świecy nie zawsze wynosi
    równe 24 godziny w UTC (zmiana czasu), dlatego koniec zapisuję wprost,
    zamiast liczyć go jako początek plus stała.
    """
    if interwal not in INTERWALY_NY:
        raise ValueError("Obsługiwane interwały: 1D i 4h")
    krok = INTERWALY_NY[interwal]

    reguly = {}
    for kolumna in df.columns:
        koncowka = kolumna.split("_")[-1]
        if koncowka in JAK_SKLEJAC:
            reguly[kolumna] = JAK_SKLEJAC[koncowka]
    if "spread" in df.columns:
        reguly["spread"] = "mean"

    # Próg okruchu podany jest w świecach M5. Dla danych godzinowych (np. świeżo
    # pobranych do wykresu) przeliczamy go proporcjonalnie, minimum jedna świeca.
    zrodlo = dlugosc_swiecy(df)
    prog = max(1, int(MIN_M5[interwal] * pd.Timedelta("5min") / zrodlo))
    klucze = doklej_okruchy(klucz_ny(df.index, interwal), interwal, prog)
    grupy = df.groupby(klucze, sort=True)
    sklejone = grupy.agg(reguly)
    sklejone["liczba_m5"] = grupy.size()

    poczatki = z_klucza_do_utc(sklejone.index)
    konce = z_klucza_do_utc(sklejone.index + krok)
    sklejone.index = poczatki
    sklejone.index.name = "timestamp"
    sklejone["koniec"] = konce
    # Pierwsza świeca M5 w grupie musi zaczynać się dokładnie na początku
    # świecy, żeby jej otwarcie było prawdziwym otwarciem interwału.
    pierwsze = grupy.apply(lambda g: g.index[0])
    sklejone["otwarcie_dostepne"] = pd.DatetimeIndex(pierwsze.to_numpy()) == poczatki
    sklejone.attrs["interwal"] = interwal
    return sklejone


def chwile_decyzji(siatka):
    """Kiedy zapada decyzja na danej świecy: na jej zamknięciu."""
    if "koniec" in siatka:
        return pd.DatetimeIndex(siatka["koniec"])
    return siatka.index + dlugosc_swiecy(siatka)


def przenies(wyzsze, siatka, kolumny):
    """Przenosi kolumny z wyższego interwału na świece niższego, bez zaglądania w przyszłość.

    Dla każdej świecy siatki bierzemy ostatnią świecę wyższego interwału,
    która była ZAMKNIĘTA w chwili decyzji, czyli na zamknięciu świecy siatki.
    Wartość świecy dziennej z czwartku jest widoczna dla świecy godzinowej
    kończącej się w czwartek o 17:00 czasu nowojorskiego i dla późniejszych,
    ale nie dla świecy kończącej się godzinę wcześniej.
    """
    if "koniec" not in wyzsze:
        raise ValueError("Wyższy interwał musi mieć kolumnę 'koniec'")
    znane = wyzsze[list(kolumny)].copy()
    znane.index = pd.DatetimeIndex(wyzsze["koniec"])
    if not znane.index.is_monotonic_increasing:
        raise ValueError("Końce świec wyższego interwału muszą rosnąć")
    decyzje = chwile_decyzji(siatka)
    # searchsorted z side="right": świeca zamknięta DOKŁADNIE w chwili decyzji
    # jest już znana (jej zamknięcie właśnie nastąpiło).
    pozycje = np.searchsorted(znane.index.asi8, decyzje.asi8, side="right") - 1
    wynik = pd.DataFrame(index=siatka.index, columns=list(kolumny), dtype=float)
    dostepne = pozycje >= 0
    wartosci = znane.to_numpy(dtype=float)
    wynik.loc[dostepne, :] = wartosci[pozycje[dostepne]]
    return wynik


def dodaj_koniec(swiece):
    """Dla M15 i H1 koniec świecy to po prostu początek plus stały interwał."""
    wynik = swiece.copy()
    wynik["koniec"] = wynik.index + dlugosc_swiecy(swiece)
    return wynik
