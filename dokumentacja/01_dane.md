# Dane

> ARCHIWUM SPRZED AUDYTU v2. Liczby i opisy poniżej nie są aktualnymi wynikami.
> Poprawiono m.in. chronologię nagród, wycenę otwartych pozycji i metryki.
> Aktualny punkt wejścia: [audyt](13_audyt_2026_09_17.md),
> [przewodnik po kodzie](14_przewodnik_po_kodzie_v2.md), `results/v2/raport/`.
> Nie przenosić wniosków liczbowych z tego pliku do pracy.

Odpowiada zadaniu 2 z karty pracy: *pozyskanie historycznych danych 5-minutowych
dla rynku złota z okresu 5 lat oraz ich przygotowanie, obejmujące weryfikację
kompletności i czyszczenie szeregów czasowych.*

Kod: `src/gold/download.py`, `src/gold/data.py`, `src/gold/przygotuj_dane.py`.

---

## 1. Wybór instrumentu

Badanie prowadzimy na **złocie spot w kwotowaniu brokerskim (XAU/USD)**, a nie na
kontrakcie terminowym (GC z giełdy COMEX). To nie są zamienniki, mimo że wykres
wygląda podobnie:

- kontrakt terminowy ma określony termin wygaśnięcia, więc długi szereg czasowy
  trzeba sklejać z kolejnych serii, a każde sklejenie wprowadza sztuczny skok ceny;
- kontrakt ma standaryzowaną wielkość (100 uncji), przez co przy kapitale
  rzędu 10 000 dolarów nie da się sensownie skalować wielkości pozycji;
- godziny notowań i koszt utrzymania pozycji są inne.

XAU/USD nie ma terminu wygaśnięcia, kwotowany jest w sposób ciągły przez pięć dni
w tygodniu i pozwala handlować dowolnym ułamkiem uncji, co jest niezbędne przy
przyjętym sposobie liczenia wielkości pozycji (rozdział o symulacji).

## 2. Źródło i sposób pobierania

Dane pochodzą z **Dukascopy Bank SA**, przez bibliotekę `dukascopy-python`.
Wybór wynikał z głębokości historii: darmowe źródła w rodzaju Yahoo Finance
udostępniają dane minutowe tylko za ostatnie kilkadziesiąt dni, co przy pięcio-
czy piętnastoletnim badaniu jest bezużyteczne. Dukascopy udostępnia dane
5-minutowe co najmniej od 2005 roku.

**Pobieramy osobno stronę kupna (bid) i sprzedaży (ask).** To ważna decyzja
metodyczna: dzięki niej spread nie jest parametrem przyjętym z góry, tylko
wielkością odczytaną z rynku dla każdej świecy osobno. Karta wymaga uwzględnienia
spreadu i kosztów transakcyjnych — przy tym podejściu wymóg jest spełniony
bez żadnego założenia upraszczającego.

Pobieranie idzie miesiąc po miesiącu, a każdy miesiąc trafia od razu na dysk jako
osobny plik. Pełne pobranie trwa około godziny, więc przerwanie w połowie nie może
oznaczać zaczynania od zera — powtórne uruchomienie pomija to, co już jest.

## 3. Zakres czasowy

| | od | do |
|---|---|---|
| historia pobrana | 2011-07-01 | 2026-09-01 |
| okno badania z karty | 2021-07-01 | 2026-09-01 |

Karta mówi o pięciu latach i **okno badania porównawczego pozostaje pięcioletnie**.
Dłuższa historia służy wyłącznie treningowi agenta uczenia ze wzmocnieniem, i to
w wariancie porównawczym: agent jest trenowany dwukrotnie, raz na pięciu latach,
raz na piętnastu, a oba warianty ocenia się na tym samym zbiorze testowym.

Uzasadnienie merytoryczne jest następujące. Okres 2021–2024, który przypadałby na
zbiór uczący w wariancie pięcioletnim, to na złocie niemal wyłącznie trend wzrostowy.
Agent uczony wyłącznie na takim materiale może osiągnąć bardzo dobre wyniki, nie
nabywając żadnej umiejętności poza utrzymywaniem pozycji długiej. Rozszerzenie
historii do 2011 roku wprowadza do zbioru uczącego trend spadkowy z lat 2011–2015
(spadek z okolic 1900 do 1050 dolarów za uncję) oraz kilkuletnią konsolidację
2015–2019. Porównanie obu wariantów odpowiada wprost na pytanie, ile daje dłuższy
i bardziej zróżnicowany okres uczenia.

## 4. Podział na zbiory

Podział jest **chronologiczny**, zgodnie z wymaganiem karty:

| zbiór | okres | zastosowanie |
|---|---|---|
| uczący | do 2024-12-31 | dobór parametrów systemu, trening agenta |
| walidacyjny | 2025 | wybór wariantu, kontrola przeuczenia |
| testowy | 2026 | jednorazowa ocena końcowa |

**Zbiór testowy uruchamiamy raz**, po zamrożeniu wszystkich parametrów. Każde
poprawianie systemu po obejrzeniu wyniku testowego oznacza, że wynik przestaje być
wynikiem poza próbą, choć nadal tak wygląda.

## 5. Weryfikacja kompletności

Tabela poniżej powstaje automatycznie (`raport_jakosci` w `src/gold/data.py`)
i jest zapisywana do `results/jakosc_danych_m5.csv` oraz `.tex`.

| miara | wartość |
|---|---|
| świec w zbiorze | 1 083 696 |
| zakres | 2011-06-30 22:00 UTC – 2026-08-31 22:00 UTC |
| slotów, gdyby rynek działał 24/7 | 1 595 809 |
| powtórzone znaczniki czasu | 0 |
| świece z zerowym wolumenem | 13 893 |
| świece w sobotę lub niedzielę | 19 827 |
| braki w cenach OHLC | 0 |
| świece z popsutym high/low | 0 |
| spread ujemny | 0 |
| mediana spreadu | 0,337 USD |

### Jak to czytać

**Pokrycie 67,9%** (1 083 696 z 1 595 809 slotów) nie jest brakiem danych, tylko
odzwierciedleniem godzin pracy rynku. Rynek złota jest czynny pięć dni w tygodniu
z krótką przerwą dobową. Oczekiwane pokrycie to zatem 5/7 × 23/24 ≈ 68,5%.
Zaobserwowane 67,9% zgadza się z tym z dokładnością do świąt — to sprawdzenie
warto podać w pracy jako dowód, że w danych nie ma systematycznych dziur.

**19 827 świec w sobotę lub niedzielę** to niedzielne otwarcia rynku po godzinie
22:00 UTC. Około 24 świec M5 na każdą niedzielę przez 15 lat daje mniej więcej tę
liczbę. Nie są to dane błędne, a w dodatku wypadają poza okno sesji 9:00–19:00,
więc nie mają wpływu na handel.

**13 893 świec z zerowym wolumenem** (1,3% zbioru) to momenty bez zawartych
transakcji, głównie w okolicach świąt i przerw dobowych. Zostawiamy je, bo cena
jest w nich prawidłowa, a usunięcie zrobiłoby dziury w ciągłości szeregu.

**Zero powtórzeń, zero braków, zero popsutych świec i zero ujemnych spreadów** —
dane nie wymagały czyszczenia. Warto to napisać wprost, bo zadanie 2 mówi
o „czyszczeniu szeregów czasowych", a uczciwa odpowiedź brzmi: sprawdziliśmy
wszystkie te rzeczy i nie było czego czyścić.

## 6. Spread na przestrzeni lat

Rozszerzając historię do 2011 roku, trzeba było sprawdzić, czy koszty transakcyjne
sprzed kilkunastu lat nie są tak inne, że uczenie na nich mija się z celem.

| rok | mediana spreadu [USD] | spread jako % ceny | mediana ceny |
|---|---|---|---|
| 2011 | 0,394 | 0,0233% | 1693 |
| 2013 | 0,318 | 0,0232% | 1373 |
| 2015 | 0,300 | 0,0257% | 1168 |
| 2017 | 0,236 | 0,0187% | 1262 |
| 2019 | 0,287 | 0,0204% | 1406 |
| 2021 | 0,347 | 0,0193% | 1794 |
| 2023 | 0,327 | 0,0168% | 1945 |
| 2025 | 0,567 | 0,0170% | 3344 |
| 2026 | 0,620 | 0,0136% | 4569 |

Wniosek jest ciekawszy, niż się spodziewaliśmy. Spread wyrażony w dolarach
**wzrósł** (0,39 → 0,62), ale wyłącznie dlatego, że cena złota wzrosła prawie
trzykrotnie. Liczony jako procent ceny spread **spadł** — z 0,023% do 0,014%.
Handel jest więc dziś relatywnie tańszy, ale różnica to około 1,7 raza, a nie rząd
wielkości. Uczenie na starszych danych nie jest zatem obarczone nierealistycznie
wysokimi kosztami.

Dodatkowo symulacja i tak korzysta z prawdziwego spreadu przypisanego do każdej
świecy, więc różnice między latami są w niej uwzględnione automatycznie.

## 7. Agregacja do M15 i H1

Decyzje transakcyjne zapadają na interwałach 15-minutowym i godzinowym (ustalenie
z promotorem), a dane M5 pełnią dwie role: są materiałem źródłowym do agregacji
i służą do rozstrzygania kolejności zdarzeń wewnątrz świecy (opisane w dokumentacji
symulacji).

Reguła agregacji:

| pole | sposób |
|---|---|
| otwarcie | z pierwszej świecy okresu |
| maksimum | największe z maksimów |
| minimum | najmniejsze z minimów |
| zamknięcie | z ostatniej świecy okresu |
| wolumen | suma |
| spread | średnia |

**Konwencja etykietowania:** znacznik czasu świecy to jej **początek**. Świeca M15
opisana godziną 9:00 obejmuje okres od 9:00 do 9:15. Tak samo opisane są dane
źródłowe z Dukascopy, więc konwencja jest jednolita w całym projekcie.

**Puste okresy usuwamy, a nie wypełniamy.** Kusi, żeby weekendy i przerwy uzupełnić
ostatnią znaną ceną, ale powstałyby wtedy świece o zerowej zmienności, które
zaniżają ATR, fałszują wskaźniki i — co najgorsze — pozwalają symulacji zawierać
transakcje w czasie, gdy rynek był zamknięty.

Wynik agregacji:

| interwał | liczba świec |
|---|---|
| M5 | 1 083 696 |
| M15 | 362 063 |
| H1 | 91 043 |

## 8. Filtr sesji 9:00–19:00

Promotor ograniczył handel do godzin 9:00–19:00 czasu polskiego, co pokrywa sesję
europejską i początek amerykańskiej.

Dwie rzeczy wymagają podkreślenia w pracy.

**Filtr jest warunkiem otwarcia pozycji, a nie cięciem danych.** Wskaźniki liczymy
na pełnym, ciągłym szeregu. Gdyby najpierw wyciąć z danych wszystko poza godzinami
9–19, a dopiero potem policzyć EMA(200) na H1, średnia liczyłaby się na szeregu
poszatkowanym i jej wartości nie odpowiadałyby niczemu, co widzi handlujący.

**Godziny liczymy w strefie `Europe/Warsaw`, a nie jako stałe przesunięcie od UTC.**
Polska jest latem dwie godziny przed UTC, a zimą jedną. Przy stałym przesunięciu
okno sesji byłoby przez pół roku przesunięte o godzinę — błąd niewidoczny
w wynikach, ale unieważniający całe założenie. Test `test_sesja_dziala_tak_samo_latem_i_zima`
sprawdza oba warianty czasu.

## 9. Testy

Plik `tests/test_data.py`, 12 testów:

- sklejanie trzech świec M5 w jedną M15 i dwunastu w jedną godzinową — sprawdzane
  po każdym polu osobno (otwarcie z pierwszej, zamknięcie z ostatniej, maksimum,
  minimum, suma wolumenu);
- przerwa w danych zostaje przerwą i nie zamienia się w świece o zerowej zmienności;
- świeca jest opisana swoim początkiem (konwencja etykiety);
- filtr sesji dla ośmiu momentów: początek i koniec okna, po jednym po każdej
  stronie granicy, latem i zimą.
