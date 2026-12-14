# Walidacja krocząca

> ARCHIWUM SPRZED AUDYTU v2. Liczby i opisy poniżej nie są aktualnymi wynikami.
> Poprawiono m.in. chronologię nagród, wycenę otwartych pozycji i metryki.
> Aktualny punkt wejścia: [audyt](13_audyt_2026_09_17.md),
> [przewodnik po kodzie](14_przewodnik_po_kodzie_v2.md), `results/v2/raport/`.
> Nie przenosić wniosków liczbowych z tego pliku do pracy.

Rozszerzenie badania poza pojedynczy podział chronologiczny. Nie wynika wprost
z karty pracy — plan zadań wymieniał je jako opcjonalne, „jeśli zostanie czas".

Kod: `src/gold/walidacja_kroczaca.py`, testy: `tests/test_walidacja_kroczaca.py`.

---

## 1. Problem, który to rozwiązuje

Głównym ograniczeniem całego badania jest **za mała próba poza próbą**. Zbiór
testowy obejmował osiem miesięcy 2026 roku i dał 17 transakcji systemu oraz
54 agenta. Przy odchyleniu wyniku pojedynczej transakcji rzędu 1,25 R błąd
standardowy średniej sięga wtedy 0,17–0,30 R i pochłania każdą realną przewagę —
żaden wynik nie mógł wyjść istotny statystycznie, niezależnie od tego, jak dobra
byłaby strategia.

Nie jest to problem ilości danych. Danych mamy piętnaście lat. Problemem jest
to, że **przy pojedynczym podziale chronologicznym tylko ostatni fragment liczy
się jako wynik poza próbą**, a reszta historii idzie na trening.

## 2. Metoda

Zamiast jednego podziału robimy osiem, przesuwając granicę rok po roku:

| okno | trening | test |
|---|---|---|
| 1 | 07.2011 – 12.2018 | 2019 |
| 2 | 07.2011 – 12.2019 | 2020 |
| 3 | 07.2011 – 12.2020 | 2021 |
| 4 | 07.2011 – 12.2021 | 2022 |
| 5 | 07.2011 – 12.2022 | 2023 |
| 6 | 07.2011 – 12.2023 | 2024 |
| 7 | 07.2011 – 12.2024 | 2025 |
| 8 | 07.2011 – 12.2025 | 01–08.2026 |

W każdym oknie agent uczy się **od zera**, wyłącznie na danych sprzed okresu
testowego, po czym jest oceniany na roku, którego nigdy nie widział. Wyniki ze
wszystkich ośmiu okien sklejamy w jeden ciąg transakcji.

Daje to około **ośmiokrotnie więcej obserwacji poza próbą** — i dopiero przy
takiej liczbie pytanie o istotność przewagi ma sens.

### Okno rozszerzające się, nie przesuwane

Trening zawsze zaczyna się w lipcu 2011 i kończy tam, gdzie zaczyna się okres
testowy. Nie odcinamy starszych danych.

Decyzja wynika wprost z wyniku etapu 6: agent uczony na piętnastu latach miał
rozrzut wyników między ziarnami losowymi na poziomie 11 punktów procentowych,
a uczony na pięciu — 60 punktów. Skracanie okna treningowego działałoby więc
wprost na niekorzyść agenta i mieszałoby dwa efekty naraz.

### Zastrzeżenie co do systemu wskaźnikowego

**Właściwym przedmiotem walidacji kroczącej jest agent**, bo tylko on uczy się
od nowa w każdym oknie.

Struktura systemu wskaźnikowego — wybór wariantu V3, interwał godzinowy, stop
o szerokości 4 ATR — została dobrana na danych z lat 2011–2024. Dla okien
testowych sprzed 2025 roku **nie jest to zatem wynik poza próbą**, tylko wynik
na danych, które brały udział w projektowaniu systemu.

System pokazujemy mimo to jako linię odniesienia, ale w pracy trzeba to
zastrzeżenie podać wprost, a nie chować w przypisie.

## 3. Koszt obliczeniowy

Osiem okien razy trzy ziarna losowe to 24 pełne treningi. Ziaren jest trzy,
a nie pięć jak w badaniu głównym, właśnie ze względu na ten mnożnik — przy
pięciu byłoby ich 40.

Wyniki sklejamy **osobno dla każdego ziarna**. Mieszanie przebiegów z różnych
ziaren w jeden worek zawyżałoby liczbę obserwacji, bo przebiegi na tym samym
oknie testowym są ze sobą skorelowane — widzą przecież ten sam rynek.

## 4. Wyniki

Przebieg: 8 okien × 3 ziarna = 24 pełne treningi, łącznie 27,7 minuty.
Punkty swapowe wyłączone (osobne badanie w punkcie 4.4).

### 4.1 Poszczególne okna

| okno testowe | świec uczących | transakcji systemu | system [R] | agent: mediana zwrotu [%] | najgorszy | najlepszy |
|---|---|---|---|---|---|---|
| 2019 | 45 721 | 30 | −0,167 | +10,52 | +4,84 | +16,98 |
| 2020 | 51 632 | 25 | +0,200 | +13,88 | +2,53 | +22,63 |
| 2021 | 57 558 | 28 | +0,250 | +5,53 | −5,39 | +15,55 |
| 2022 | 63 465 | 28 | −0,286 | +4,07 | −2,78 | +13,40 |
| 2023 | 69 380 | 33 | +0,212 | +11,84 | +6,09 | +17,16 |
| 2024 | 75 271 | 28 | +0,071 | +7,09 | +3,02 | +9,97 |
| 2025 | 81 209 | 28 | +0,161 | +9,84 | +9,80 | +20,03 |
| 2026 | 87 122 | 17 | +0,324 | +4,22 | −0,26 | +36,84 |

**Mediana agenta jest dodatnia we wszystkich ośmiu oknach.** Nie jest to wynik
jednego szczęśliwego roku — obejmuje lata 2019–2026, w tym pandemiczny 2020,
spadkowy 2022 i zmienny 2026.

Rozrzut między ziarnami pozostaje jednak duży: w trzech oknach (2021, 2022, 2026)
przynajmniej jeden przebieg zakończył się stratą. Potwierdza to wniosek z etapu 6,
że **pojedynczy trening jest w znacznej mierze loterią**, nawet gdy metoda jako
całość działa.

System wskaźnikowy wypada dodatnio w sześciu oknach na osiem.

### 4.2 Sklejone transakcje poza próbą — główny wynik

| | system V3 | agent ziarno 0 | agent ziarno 1 | agent ziarno 2 |
|---|---|---|---|---|
| transakcji | 217 | 754 | 751 | 771 |
| średni wynik [R] | +0,0829 | +0,0946 | +0,0834 | **+0,1328** |
| odchylenie [R] | 1,2417 | 1,2356 | 1,2349 | 1,2404 |
| dolna granica 95% [R] | −0,0783 | **+0,0068** | −0,0050 | **+0,0457** |
| górna granica 95% [R] | +0,2442 | +0,1821 | +0,1714 | +0,2206 |
| **istotna** | nie | **tak** | na granicy | **tak** |
| transakcji zyskownych [%] | 43,32 | 43,90 | 43,41 | 45,53 |

**To jest pierwszy moment w całej pracy, w którym przewaga przekracza próg
istotności statystycznej.** Dwa z trzech ziaren dają przedział ufności w całości
powyżej zera, trzecie zatrzymuje się dokładnie na granicy (−0,005).

Mechanizm jest dokładnie ten, który miała uruchomić walidacja krocząca: liczba
obserwacji poza próbą wzrosła z 54 do około 750, czyli czternastokrotnie, a błąd
standardowy średniej spadł proporcjonalnie do pierwiastka z tej liczby.

Warto zestawić to z pojedynczym podziałem:

| | pojedynczy podział (2026) | walidacja krocząca |
|---|---|---|
| transakcji agenta | 54 | ~750 |
| średni wynik [R] | +0,3118 | +0,083 do +0,133 |
| istotna | nie | tak (2 z 3 ziaren) |

Zwróćmy uwagę, że **oszacowanie przewagi spadło ponad dwukrotnie**: z +0,312 R
na pojedynczym oknie testowym do +0,083–0,133 R na ośmiu oknach. Potwierdza to
podejrzenie z etapu 7, że wysoki wynik na zbiorze testowym był w dużej mierze
szczęśliwym przebiegiem. **Walidacja krocząca daje wynik mniej efektowny,
ale znacznie wiarygodniejszy** — i to jest jej właściwa wartość, ważniejsza
nawet niż samo przekroczenie progu istotności.

System wskaźnikowy przy 217 transakcjach nie osiąga istotności; do jej wykazania
potrzebowałby około 861 transakcji, czyli mniej więcej czterokrotnie dłuższego
okresu.

### 4.3 Czego ten wynik NIE dowodzi

Cztery zastrzeżenia, wszystkie do podania w pracy.

**Trzy ziarna to nie trzy niezależne potwierdzenia.** Przebiegi różnią się
wyłącznie inicjalizacją sieci i kolejnością losowanych epizodów. Uczą się na tych
samych danych, tym samym algorytmem, i są oceniane na tym samym rynku. Fakt, że
dwa z trzech przekroczyły próg, nie jest więc trzykrotnym powtórzeniem
eksperymentu.

**Bootstrap zakłada niezależność transakcji, a te nie są niezależne.**
Transakcje z tego samego okna testowego dzielą warunki rynkowe — jeśli rok był
trendowy, wszystkie skorzystały naraz. Rzeczywisty przedział ufności jest zatem
szerszy niż policzony, a przewaga bliżej granicy istotności, niż wynika z tabeli.

**Punkty swapowe są wyłączone.** Agent trzyma pozycje po kilka dni, więc realnie
płaciłby za noc. Przy stawce 0,01% za dobę i średnim czasie trzymania rzędu
czterech dni koszt wynosi około 0,04 R na transakcję, czyli **od jednej trzeciej
do połowy zmierzonej przewagi**. Osobne badanie w punkcie 4.4.

**Dla systemu wskaźnikowego wcześniejsze okna nie są poza próbą** — jego struktura
była projektowana na danych 2011–2024. Liczba 217 transakcji dotyczy więc
w większości okresu, który brał udział w projektowaniu.

### 4.4 Czy przewaga przeżywa punkty swapowe

To było ostatnie otwarte pytanie techniczne pracy. System wskaźnikowy poległ
na tym koszcie już na etapie 4 — próg opłacalności wypadał przy 0,012% za dobę,
poniżej typowych stawek brokerskich. Przewaga agenta jest około dwukrotnie
większa, więc miała szansę przetrwać.

Ten sam przebieg powtórzono ze stawką **0,01% za dobę**, czyli z dolnej granicy
przedziału spotykanego u brokerów detalicznych. Kolejne 24 treningi, 28,7 minuty.

| | system V3 | agent z0 | agent z1 | agent z2 |
|---|---|---|---|---|
| średni wynik bez swapu [R] | +0,0829 | +0,0946 | +0,0834 | +0,1328 |
| średni wynik ze swapem [R] | +0,0517 | +0,0648 | +0,0537 | **+0,1038** |
| **różnica** | −0,031 | −0,030 | −0,030 | −0,029 |
| dolna granica 95% [R] | −0,110 | −0,023 | −0,035 | **+0,017** |
| istotna bez swapu | nie | tak | na granicy | tak |
| **istotna ze swapem** | **nie** | **nie** | **nie** | **tak** |
| potrzeba transakcji | 2210 | 1399 | 2019 | 548 |

### Trzy rzeczy, które z tego wynikają

**Koszt jest zdumiewająco równy: około 0,030 R na transakcję dla każdego
podejścia.** Nie jest to przypadek — wynika wprost z konstrukcji. Wielkość
pozycji liczymy z ryzyka 1% kapitału, dźwignia wychodzi zbliżona do jedności,
a średni czas trzymania jest podobny dla systemu i agenta. Koszt utrzymania
pozycji przez noc nie zależy więc od tego, jak dobre były sygnały, tylko od
tego, jak długo pozycja żyje. **Jest to koszt stały, odejmowany od przewagi
niezależnie od jej wielkości** — i dlatego uderza tym mocniej, im przewaga jest
mniejsza.

**Przewaga agenta przeżywa, ale traci około jednej trzeciej.** Z +0,083–0,133 R
schodzi do +0,054–0,104 R. Mediana zwrotu pozostaje dodatnia we wszystkich ośmiu
oknach, choć w 2022 roku już tylko +1,02%.

**Istotność statystyczna w większości znika.** Bez swapu przedział ufności
dwóch z trzech ziaren leżał powyżej zera; ze swapem zostaje jedno. Pozostałe
dwa potrzebowałyby odpowiednio 1399 i 2019 transakcji zamiast posiadanych 750.

### Wniosek, który trzeba postawić wprost

**Przewaga agenta jest realna, ale mniejsza od kosztów, przy których przestaje
być mierzalna.** Nie jest to wynik, który pozwala ogłosić działający system
transakcyjny. Jest to wynik, który mówi coś ciekawszego i uczciwszego:
agent nauczył się czegoś, czego system regułowy się nie nauczył — jego przewaga
jest dwukrotnie większa i jako jedyna przetrwała doliczenie realistycznego
kosztu utrzymania pozycji — ale margines jest na tyle cienki, że przy typowej
stawce brokerskiej z górnej części przedziału (0,02–0,03% za dobę) zniknąłby
w całości.

Dla porównania: system wskaźnikowy po doliczeniu tej samej stawki potrzebowałby
**2210 transakcji** do wykazania istotności, czyli przy swoim tempie około
dziewięćdziesięciu lat handlu.

## 5. Testy

Plik `tests/test_walidacja_kroczaca.py`, 10 testów. Najważniejsze dotyczą
podziału na okna, bo tam błąd jest niewidoczny:

- okno treningowe kończy się dokładnie tam, gdzie zaczyna się testowe —
  ani dnia zakładki, bo agent uczyłby się na tym, co ma dopiero przewidzieć;
- okna treningowe rozszerzają się, a nie przesuwają;
- okna testowe nie zachodzą na siebie;
- żadne okno nie wychodzi poza zakres dostępnych danych;
- pierwsze okno ma co najmniej pięć lat danych treningowych.

Pozostałe sprawdzają podsumowanie statystyczne, w tym przypadek brzegowy:
przy 40% trafień i stosunku zysku do ryzyka 1:1,5 wartość oczekiwana wynosi
dokładnie zero, więc taka próba nie może wyjść istotna, choćby była ogromna.

## 6. Jak uruchomić

    .venv/bin/python -m src.gold.walidacja_kroczaca --szybki   # dwa okna, pół minuty
    .venv/bin/python -m src.gold.walidacja_kroczaca            # osiem okien, ~30 minut
