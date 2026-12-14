"""Ustawienia całego projektu w jednym miejscu.

Trzymam to osobno, żeby nie szukać po całym kodzie, gdzie zmienić datę albo
godziny sesji. Wszystkie daty i godziny w danych są w UTC.
"""

import datetime as dt
import os
from pathlib import Path


# --- gdzie co leży -------------------------------------------------------

# Idziemy dwa katalogi w górę od tego pliku (src/gold/config.py -> korzeń repo).
ROOT = Path(__file__).resolve().parents[2]

DATA_RAW = ROOT / "data" / "raw"
DATA_PROCESSED = ROOT / "data" / "processed"
# Oddzielna wersja zapobiega użyciu modeli uczonych na wadliwym silniku v1.
WERSJA_BADANIA = "v2"
RESULTS = Path(os.environ.get("GOLD_RESULTS_DIR", ROOT / "results" / WERSJA_BADANIA))


# --- co badamy -----------------------------------------------------------

# Złoto spot w kwotowaniu brokerskim (XAU/USD), a nie kontrakt terminowy GC.
# To nie są zamienniki: różnią się spreadem, godzinami notowań i kosztem
# utrzymania pozycji. Wybór trzeba uzasadnić w pracy.
INSTRUMENT = "XAU/USD"


# --- zakres danych -------------------------------------------------------

# Pobieramy 15 lat historii, mimo że karta mówi o 5 latach.
#
# Powód: pięć ostatnich lat na złocie to prawie sama hossa. Agent uczony tylko
# na tym może wyjść świetnie, nie umiejąc nic poza trzymaniem długiej pozycji.
# Cofnięcie się do 2011 roku daje mu też bessę (1900 -> 1050 dolarów) i kilka
# lat konsolidacji, więc ma się czego uczyć.
#
# Do wysłania promotorowi: Materialy_Zrodlowe/08_mail_do_promotora_dane.md
HISTORY_START = dt.datetime(2011, 7, 1)
DATE_END = dt.datetime(2026, 9, 1)

# Pięcioletnie okno z karty pracy. Zostaje, bo przyda się jako wariant
# porównawczy - można pokazać w pracy, ile daje dłuższy trening.
DATE_START = dt.datetime(2021, 7, 1)


# --- podział na zbiory ---------------------------------------------------

# Podział jest chronologiczny, tak jak wymaga karta. Zbiór testowy odpalamy
# RAZ, na samym końcu, po zamrożeniu wszystkich parametrów. Jak się na niego
# podejrzy i coś poprawi, to przestaje być wynik poza próbą.
TRAIN_START = HISTORY_START            # uczący:      07.2011 - 12.2024
SPLIT_TRAIN_END = dt.datetime(2025, 1, 1)
SPLIT_VALID_END = dt.datetime(2026, 1, 1)   # walidacyjny: 2025
                                            # testowy:     2026


# --- sesja handlowa ------------------------------------------------------

# Promotor kazał ograniczyć się do godzin 9-19 czasu polskiego, bo to pokrywa
# sesję europejską i początek amerykańskiej. Uwaga: liczymy to w strefie
# Europe/Warsaw, a nie jako stały offset od UTC - inaczej przez pół roku
# (czas letni) okno byłoby przesunięte o godzinę.
SESSION_TZ = "Europe/Warsaw"
SESSION_START_HOUR = 9
SESSION_END_HOUR = 19


# --- dwa warianty treningu agenta ---------------------------------------

# Agenta trenujemy dwa razy: raz na pięciu latach z karty, raz na pełnych
# piętnastu. Oba warianty sprawdzamy na tym samym zbiorze testowym, więc
# różnica w wynikach mówi wprost, ile daje dłuższy okres uczenia.
# To zamienia odstępstwo od karty w osobny wynik badania.
WARIANTY_TRENINGU = {
    "5lat": DATE_START,        # zgodny z literą karty
    "15lat": HISTORY_START,    # pełna historia, z bessą i konsolidacją
}


# --- parametry symulacji handlu ------------------------------------------

# Kapitał startowy. Okrągła liczba, żeby wyniki procentowe łatwo się czytało.
KAPITAL_POCZATKOWY = 10000.0

# Ile kapitału ryzykujemy na jednej transakcji. 1% to standard w zarządzaniu
# ryzykiem: nawet seria kilkunastu strat pod rząd nie wykańcza rachunku.
# Wielkość pozycji wyliczamy z tego i z odległości do stop lossa, więc pozycja
# jest mniejsza, gdy rynek jest bardziej zmienny.
RYZYKO_NA_TRANSAKCJE = 0.01

# Założenia symulacyjne, a nie deklaracja warunków konkretnego brokera.
MAKS_DZWIGNIA = 20.0
PROWIZJA = 0.0                 # od wartości obrotu na każdej stronie transakcji
POSLIZG = 0.0                 # USD/uncję, niekorzystne wykonanie zleceń rynkowych

# Stosunek zysku do ryzyka. Promotor postawił minimum 1:1,5, czyli take profit
# musi być co najmniej półtora raza dalej od wejścia niż stop loss.
RISK_REWARD = 1.5

# Stop loss stawiamy w odległości ilu ATR-ów od ceny wejścia. Mnożnik zamiast
# sztywnej liczby dolarów, bo przy złocie po 4500 stop 5-dolarowy zostałby
# zabrany przez zwykły szum, a przy złocie po 1200 był już sensowny.
MNOZNIK_ATR_STOP = 2.0


# Punkty swapowe: koszt utrzymania pozycji przez noc, jako ułamek wartości
# pozycji za każdą dobę.
#
# Domyślnie zero, bo przy handlu wewnątrzdziennym pozycja nie przechodzi przez
# noc i cały koszt siedzi w spreadzie. Okazało się jednak, że system na
# interwale godzinowym z szerokim stopem trzyma pozycje średnio blisko czterech
# dni - i wtedy swap przestaje być pomijalny. U brokerów detalicznych stawka
# dla złota to zwykle 0,01-0,03% za noc, a przy 0,02% cały zysk systemu znika.
#
# Trzymamy zero jako wartość domyślną, żeby wyniki dało się porównać
# z wcześniejszymi, a wpływ stawki pokazujemy analizą wrażliwości.
PUNKTY_SWAPOWE = 0.0


# --- instrumenty pomocnicze do treningu ----------------------------------
#
# Handlujemy WYŁĄCZNIE złotem i wszystkie wyniki pochodzą ze złota. Pozostałe
# instrumenty służą tylko jako materiał treningowy dla agenta.
#
# Powód: badanie długości treningu pokazało, że głównym problemem agenta jest
# przeuczenie - im dłużej uczy się na złocie z lat 2011-2024, tym gorzej wypada
# na danych, których nie widział. Uczy się osobliwości tego jednego szeregu,
# a nie handlu. Zhang i in. raportują, że trening na przekroju wielu kontraktów
# istotnie ogranicza to zjawisko.
#
# Jest to możliwe tylko dlatego, że wszystkie cechy w obserwacji agenta są
# bezwymiarowe (histogram MACD w jednostkach ATR, RSI/100, odległość od EMA
# w ATR). Gdyby były w dolarach, agent uczony na srebrze po 25 dolarów nie
# umiałby nic zrobić ze złotem po 4500.
#
# Wartość to (nazwa stałej w dukascopy_python.instruments, początek historii).
INSTRUMENTY_TRENINGOWE = {
    "xagusd": ("INSTRUMENT_FX_METALS_XAG_USD", dt.datetime(2016, 1, 1)),
    "brent": ("INSTRUMENT_CMD_ENERGY_E_BRENT", dt.datetime(2011, 7, 1)),
}
