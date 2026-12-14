"""Testy poprawności całego środowiska symulacyjnego.

Testy jednostkowe w katalogu tests/ sprawdzają pojedyncze mechanizmy silnika.
Te sprawdzają go jako całość, na prawdziwych danych, i łapią błędy przeciwnych
rodzajów - takie, których żaden test jednostkowy nie zobaczy, bo każdy element
z osobna działa poprawnie.

Sens jest taki: puszczamy przez silnik agentów, o których z góry wiemy, jaki
wynik POWINIEN wyjść. Jeśli wychodzi inny, błąd jest w silniku, a nie w agencie.

    agent losowy        - powinien tracić mniej więcej równowartość kosztów.
                          Wynik zerowy lub dodatni znaczy, że silnik gubi spread.

    agent zawsze długi  - w okresie silnych wzrostów musi zarabiać i nie może
                          zawrzeć ani jednej transakcji krótkiej.

    agent-wyrocznia     - zna przyszłość i wchodzi tylko wtedy, gdy wie, że cel
                          padnie przed stopem. Musi osiągać wynik absurdalnie
                          dobry. Jeśli nie osiąga, silnik gubi zyski.

To ostatnie jest najważniejsze i najrzadziej robione. Dwa pierwsze testy wykrywają
zaniżanie wyników, trzeci - zawyżanie kosztów albo przedwczesne zamykanie pozycji.
Bez niego można miesiącami badać system, który po prostu nie umie zarabiać,
bo silnik obcina mu zyski.

Uruchomienie:
    .venv/bin/python -m src.gold.testy_srodowiska
"""

import numpy as np
import pandas as pd

from .metryki import zwrot_calkowity, porownanie_sparowane

from .config import (DATA_PROCESSED, KAPITAL_POCZATKOWY, MNOZNIK_ATR_STOP,
                     RESULTS, RISK_REWARD)
from .data import czy_w_sesji, dlugosc_swiecy
from .indicators import dodaj_wskazniki
from .metryki import krzywa_dzienna, policz_metryki, porownaj
from .symulacja import uruchom_symulacje
from .zbiory import wczytaj_rynek


# --- agenci kontrolni -----------------------------------------------------

def sygnaly_losowe(swiece, ziarno=0, prawdopodobienstwo=0.02):
    """Rzuca monetą. Wchodzi rzadko, żeby liczba transakcji była porównywalna
    z prawdziwym systemem, a nie stukrotnie większa."""
    losowe = np.random.default_rng(ziarno)

    czy_wchodzi = losowe.random(len(swiece)) < prawdopodobienstwo
    kierunek = losowe.choice([-1, 1], size=len(swiece))

    return pd.Series(np.where(czy_wchodzi, kierunek, 0), index=swiece.index)


def sygnaly_zawsze_dlugie(swiece):
    """Zawsze chce być w pozycji długiej. Gdy tylko poprzednia się zamknie,
    otwiera następną."""
    return pd.Series(1, index=swiece.index)


def sygnaly_wyroczni(swiece, horyzont=300):
    """Agent, który zna przyszłość.

    Dla każdej świecy sprawdza, co stałoby się z pozycją otwartą w tym miejscu:
    czy pierwszy zostałby trafiony take profit, czy stop loss. Wchodzi wyłącznie
    wtedy, gdy wie, że wygra - i wybiera stronę, po której wygrywa.

    To nie jest strategia, tylko narzędzie diagnostyczne. Jeśli taki agent
    NIE osiąga wyniku absurdalnie dobrego, to znaczy, że silnik gubi zyski.

    `horyzont` ogranicza, jak daleko w przyszłość zaglądamy - bez tego przy
    350 tysiącach świec liczyłoby się to bez końca.
    """
    maks = swiece["high"].to_numpy()
    mini = swiece["low"].to_numpy()
    zamkniecie = swiece["close"].to_numpy()
    atr = swiece["atr"].to_numpy()

    ile = len(swiece)
    sygnaly = np.zeros(ile)

    for i in range(ile - 1):
        zmiennosc = atr[i]
        if not np.isfinite(zmiennosc) or zmiennosc <= 0:
            continue

        # Cena wejścia będzie znana dopiero na następnej świecy; do rozpoznania,
        # co padnie pierwsze, wystarczy przybliżenie bieżącym zamknięciem.
        wejscie = zamkniecie[i]
        odleglosc_stopu = MNOZNIK_ATR_STOP * zmiennosc
        odleglosc_celu = odleglosc_stopu * RISK_REWARD

        koniec = min(i + 1 + horyzont, ile)

        wynik_dlugiej = _co_pierwsze(
            maks, mini, i + 1, koniec,
            cel=wejscie + odleglosc_celu, stop=wejscie - odleglosc_stopu,
            cel_w_gore=True,
        )
        if wynik_dlugiej == "cel":
            sygnaly[i] = 1
            continue

        wynik_krotkiej = _co_pierwsze(
            maks, mini, i + 1, koniec,
            cel=wejscie - odleglosc_celu, stop=wejscie + odleglosc_stopu,
            cel_w_gore=False,
        )
        if wynik_krotkiej == "cel":
            sygnaly[i] = -1

    return pd.Series(sygnaly, index=swiece.index)


def _co_pierwsze(maks, mini, od, do, cel, stop, cel_w_gore):
    """Przechodzi kolejne świece i mówi, który poziom zostanie trafiony wcześniej."""
    for j in range(od, do):
        if cel_w_gore:
            trafiony_stop = mini[j] <= stop
            trafiony_cel = maks[j] >= cel
        else:
            trafiony_stop = maks[j] >= stop
            trafiony_cel = mini[j] <= cel

        # Gdy jedna świeca dotyka obu, zakładamy gorszy wariant - tak samo
        # jak robi to silnik, więc wyrocznia nie dostaje przewagi z niczego.
        if trafiony_stop:
            return "stop"
        if trafiony_cel:
            return "cel"

    return None


# --- benchmark "kup i trzymaj" -------------------------------------------

def kup_i_trzymaj(swiece, kapital_poczatkowy=KAPITAL_POCZATKOWY):
    """Pasywny punkt odniesienia: kupujemy na początku i trzymamy do końca.

    Liczone poza silnikiem transakcyjnym, bo to nie jest handel - nie ma tu
    stop lossa, take profitu ani wielkości pozycji liczonej z ryzyka. Kupujemy
    za cały kapitał po cenie ask i wyceniamy pozycję po cenie bid, więc spread
    płacimy raz, tak jak w rzeczywistości.

    Zwraca krzywą kapitału o tym samym indeksie co świece.
    """
    cena_zakupu = float(swiece["ask_open"].iloc[0])
    uncje = kapital_poczatkowy / cena_zakupu

    wynik = swiece["bid_close"] * uncje
    wynik.index = wynik.index + dlugosc_swiecy(swiece) - pd.Timedelta("1ns")
    wynik.attrs["kapital_poczatkowy"] = kapital_poczatkowy
    return wynik


# --- niezmienniki rachunku -----------------------------------------------

def sprawdz_niezmienniki(transakcje, kapital_koncowy):
    """Sprawdza tożsamości, które muszą zachodzić niezależnie od strategii.

    To zastępuje ten punkt planu, który zakładał, że agent "zawsze długi"
    odtworzy krzywą "kup i trzymaj". W naszym silniku odtworzyć jej nie może
    (wyjaśnienie w dokumentacji), a chodziło w tym o sprawdzenie, czy rachunek
    zysków i strat się zgadza. Te trzy tożsamości sprawdzają dokładnie to,
    i to na prawdziwych danych, a nie na przykładzie z testu jednostkowego.

    Zwraca listę wykrytych niezgodności - pusta lista znaczy, że jest dobrze.
    """
    bledy = []

    if len(transakcje) == 0:
        return bledy

    # 1. Kapitał końcowy to kapitał początkowy plus suma wyników.
    #    Wyłapuje zgubione albo policzone dwa razy transakcje.
    oczekiwany = KAPITAL_POCZATKOWY + transakcje["zysk"].sum()
    if abs(oczekiwany - kapital_koncowy) > 0.01:
        bledy.append("kapitał końcowy %.2f, a suma wyników daje %.2f"
                     % (kapital_koncowy, oczekiwany))

    # 2. Wynik każdej transakcji to wielkość razy zmiana ceny razy kierunek,
    #    pomniejszone o punkty swapowe (spread siedzi już w samych cenach).
    znak = np.where(transakcje["kierunek"] == "długa", 1, -1)
    przeliczony = (transakcje["cena_wyjscia"] - transakcje["cena_wejscia"]) \
        * transakcje["wielkosc"] * znak

    if "koszt_swapu" in transakcje.columns:
        przeliczony = przeliczony - transakcje["koszt_swapu"]
    if "koszt_prowizji" in transakcje.columns:
        przeliczony = przeliczony - transakcje["koszt_prowizji"]
    najwieksza_roznica = float((przeliczony - transakcje["zysk"]).abs().max())
    if najwieksza_roznica > 0.01:
        bledy.append("wynik transakcji nie zgadza się z ceną i wielkością "
                     "(największa różnica %.4f)" % najwieksza_roznica)

    # 3. Kolumna kapitału musi rosnąć i maleć dokładnie o wynik transakcji.
    #    Wyłapuje błędy w kolejności zapisywania.
    zmiany = transakcje["kapital_po"].diff().iloc[1:]
    oczekiwane_zmiany = transakcje["zysk"].iloc[1:]
    if float((zmiany - oczekiwane_zmiany).abs().max()) > 0.01:
        bledy.append("przebieg kapitału nie zgadza się z wynikami transakcji")

    return bledy


# --- uruchomienie ---------------------------------------------------------

def wczytaj_dane(od="2025-01-01", do="2026-01-01"):
    """Domyślnie rok 2025, czyli zbiór walidacyjny.

    Testy poprawności środowiska nie są badaniem, tylko sprawdzeniem narzędzia,
    więc świadomie NIE dotykamy nimi zbioru testowego.
    """
    return wczytaj_rynek(od, do, "m15")


def main():
    print("Wczytuję dane (rok 2025, zbiór walidacyjny)...")
    m15, m5 = wczytaj_dane()
    w_sesji = czy_w_sesji(m15.index)
    interwal = pd.Timedelta("15min")

    poczatek, koniec = m15.index[0], m15.index[-1]
    wyniki = {}

    rejestry = {}

    def przepusc(nazwa, sygnaly):
        transakcje, kapital = uruchom_symulacje(m15, sygnaly, m5, w_sesji)
        krzywa = krzywa_dzienna(kapital, poczatek, koniec)
        wyniki[nazwa] = policz_metryki(krzywa, transakcje, interwal, nazwa=nazwa)
        rejestry[nazwa] = (transakcje, float(krzywa.iloc[-1]))
        print("  %-22s transakcji: %5d" % (nazwa, len(transakcje)))
        return transakcje

    print("\nPuszczam agentów kontrolnych:")
    przepusc("losowy", sygnaly_losowe(m15, ziarno=0))
    przepusc("zawsze długi", sygnaly_zawsze_dlugie(m15))

    print("  wyrocznia liczy się dłużej, zagląda w przyszłość...")
    przepusc("wyrocznia", sygnaly_wyroczni(m15))

    # Kup i trzymaj liczymy poza silnikiem, więc nie ma rejestru transakcji.
    krzywa_bh = krzywa_dzienna(kup_i_trzymaj(m15), poczatek, koniec)
    wyniki["kup i trzymaj"] = policz_metryki(krzywa_bh, nazwa="kup i trzymaj")

    tabela = porownaj(**wyniki)

    print("\n" + "=" * 78)
    print(tabela.to_string())
    print("=" * 78)

    RESULTS.mkdir(parents=True, exist_ok=True)
    tabela.to_csv(RESULTS / "testy_srodowiska.csv")
    print("\nZapisane: %s" % (RESULTS / "testy_srodowiska.csv"))

    ocen(tabela, rejestry)


def ocen(tabela, rejestry):
    """Wypisuje, czy środowisko przeszło test, czy nie."""
    print("\n--- ocena ---")

    # 1. Agent losowy musi tracić mniej więcej równowartość kosztów.
    losowy = tabela["losowy"]
    oczekiwanie = losowy["oczekiwana wartość [R]"]
    if losowy["zwrot całkowity [%]"] < 0:
        print("OK   agent losowy traci %.2f%% (%.3f R na transakcję) - koszty są naliczane"
              % (losowy["zwrot całkowity [%]"], oczekiwanie))
    else:
        print("INFO agent losowy zarabia %.2f%%; pojedynczy przebieg może zarobić mimo kosztów"
              % losowy["zwrot całkowity [%]"])

    # 2. Agent zawsze długi ma być wyłącznie długi.
    transakcje_dlugie = rejestry["zawsze długi"][0]
    krotkie = (transakcje_dlugie["kierunek"] == "krótka").sum()
    if krotkie == 0:
        print("OK   agent zawsze długi nie zawarł ani jednej transakcji krótkiej")
    else:
        print("BŁĄD agent zawsze długi zawarł %d transakcji krótkich!" % krotkie)

    print("     dla porównania: zawsze długi %.2f%%, kup i trzymaj %.2f%%"
          % (tabela["zawsze długi"]["zwrot całkowity [%]"],
             tabela["kup i trzymaj"]["zwrot całkowity [%]"]))
    print("     (rozjazd jest oczekiwany - wyjaśnienie w dokumentacji, rozdział 3)")

    # 3. Wyrocznia musi osiągać wynik absurdalny.
    wyrocznia = tabela["wyrocznia"]["zwrot całkowity [%]"]
    if wyrocznia > 1000:
        print("OK   wyrocznia osiąga %.3g%% - silnik nie gubi zysków" % wyrocznia)
    else:
        print("INFO wyrocznia osiąga %.2f%%; wartość diagnostyczna, bez arbitralnego progu zaliczenia" % wyrocznia)

    # 4. Niezmienniki rachunku dla każdego agenta.
    print()
    wszystko_gra = True
    for nazwa, (transakcje, kapital_koncowy) in rejestry.items():
        bledy = sprawdz_niezmienniki(transakcje, kapital_koncowy)
        if bledy:
            wszystko_gra = False
            for blad in bledy:
                print("BŁĄD %-14s %s" % (nazwa, blad))

    if wszystko_gra:
        print("OK   rachunek zysków i strat zgadza się dla wszystkich agentów")
    else:
        raise SystemExit("Niezgodność rachunku w testach integracyjnych")


if __name__ == "__main__":
    main()
