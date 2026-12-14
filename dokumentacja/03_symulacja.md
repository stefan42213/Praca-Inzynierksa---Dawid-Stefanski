# Silnik symulacji

> ARCHIWUM SPRZED AUDYTU v2. Liczby i opisy poniżej nie są aktualnymi wynikami.
> Poprawiono m.in. chronologię nagród, wycenę otwartych pozycji i metryki.
> Aktualny punkt wejścia: [audyt](13_audyt_2026_09_17.md),
> [przewodnik po kodzie](14_przewodnik_po_kodzie_v2.md), `results/v2/raport/`.
> Nie przenosić wniosków liczbowych z tego pliku do pracy.

Odpowiada zadaniu 3 z karty: *implementacja środowiska symulacyjnego
odwzorowującego proces zawierania transakcji, uwzględniającego spread oraz koszty
transakcyjne.*

Kod: `src/gold/symulacja.py`, testy: `tests/test_symulacja.py`.

---

## 1. Rola silnika w całej pracy

To jest fundament badania. System na wskaźnikach analizy technicznej i agent
uczenia ze wzmocnieniem muszą działać na **dokładnie tym samym** silniku i tym
samym modelu kosztów. Gdyby każde podejście miało własną symulację, różnica
w wynikach nie mówiłaby nic o jakości strategii — mogłaby wynikać z tego, że jedna
z nich handlowała na łagodniejszych zasadach.

Silnik przyjmuje na wejściu ciąg sygnałów (1 — pozycja długa, −1 — krótka,
0 — nic nie robimy) i zwraca listę transakcji wraz z przebiegiem kapitału.
Skąd biorą się sygnały — z reguł wskaźnikowych czy z sieci neuronowej agenta —
silnika nie interesuje. Dzięki temu porównanie jest z definicji uczciwe.

## 2. Brak zaglądania w przyszłość

Sygnał powstaje na **zamknięciu** świecy, a pozycja otwiera się na **otwarciu
świecy następnej**.

Gdyby silnik wchodził po cenie ze świecy sygnału, handlowałby po cenie, której
w chwili podejmowania decyzji nikt jeszcze nie znał. Jest to najczęstszy sposób,
w jaki backtest zaczyna pokazywać zyski niemożliwe do osiągnięcia — i najtrudniejszy
do zauważenia, bo nic się nie psuje, tylko wyniki wychodzą lepsze.

Test `test_wchodzimy_po_cenie_z_NASTEPNEJ_swiecy` ustawia świecę sygnału w okolicy
ceny 1900, a świecę wejścia w okolicy 2000, i sprawdza, po której z nich pozycja
faktycznie została otwarta.

## 3. Koszty transakcyjne

**Kupujemy po cenie ask, sprzedajemy po cenie bid.**

Ponieważ pobraliśmy obie strony rynku osobno (patrz `01_dane.md`), spread nie jest
tu parametrem przyjętym z góry ani wartością uśrednioną — jest prawdziwą różnicą
kwotowań dla konkretnej świecy. Koszt wchodzi do wyniku sam z siebie, przez sam
sposób wyznaczania cen:

| kierunek | wejście | wyjście |
|---|---|---|
| długa | ask | bid |
| krótka | bid | ask |

Ta sama zasada obowiązuje przy sprawdzaniu poziomów obronnych: dla pozycji długiej
patrzymy na maksimum i minimum po stronie bid (bo tą stroną będziemy zamykać),
dla krótkiej po stronie ask.

### Punkty swapowe

Silnik nalicza również **punkty swapowe**, czyli koszt utrzymania pozycji przez
noc — od wartości pozycji za każdą rozpoczętą dobę trzymania, dla obu kierunków.
Odpowiada za to stała `PUNKTY_SWAPOWE` w `config.py` oraz parametr `swap`
funkcji `uruchom_symulacje`.

**Wartość domyślna wynosi zero** i wymaga wyjaśnienia. Przy handlu
wewnątrzdziennym pozycja nie przechodzi przez noc, więc cały koszt siedzi
w spreadzie i zero jest wartością poprawną. Okazało się jednak (etap 4,
`06_system_wskaznikowy.md`), że system na interwale godzinowym z szerokim stopem
trzyma pozycje średnio blisko czterech dni — i wtedy swap przestaje być
pomijalny. Przy stawce 0,02% za dobę, typowej u brokerów detalicznych, **znika
cały zysk systemu**.

Zero pozostaje wartością domyślną, żeby wyniki dały się porównywać między
etapami, a wpływ stawki pokazujemy analizą wrażliwości. Jest to odpowiedź
mocniejsza niż dobranie jednej, arbitralnej wartości: zamiast twierdzić, że
system zarabia albo traci, podajemy próg opłacalności i zostawiamy ocenę temu,
kto zna warunki swojego brokera.

Prowizji od wolumenu nie doliczamy — u brokerów oferujących złoto spot
z rachunkiem bezprowizyjnym całość kosztu transakcyjnego zawarta jest
w spreadzie.

## 4. Zarządzanie ryzykiem

### Stop loss i take profit

Stop loss stawiamy w odległości wielokrotności ATR od ceny wejścia:

    odległość stopu = mnożnik_ATR · ATR
    odległość celu  = odległość stopu · RR

przy przyjętych wartościach `mnożnik_ATR = 2,0` oraz `RR = 1,5`. Stosunek zysku
do ryzyka 1:1,5 to minimum wskazane przez promotora.

Stop w jednostkach ATR zamiast w sztywnych dolarach jest konieczny przy tak długim
okresie badania: przy złocie po 1200 dolarów stop 5-dolarowy jest sensowny,
przy złocie po 4500 zostaje zabrany przez zwykły szum.

### Wielkość pozycji

Wielkość pozycji wynika z założenia, że **każda transakcja ryzykuje ten sam
procent kapitału**:

    kwota ryzyka = kapitał · ryzyko_na_transakcję
    wielkość     = kwota ryzyka / |cena wejścia − stop|

przy `ryzyko_na_transakcję = 1%`.

Konsekwencja jest taka, że strata na stopie zawsze wynosi dokładnie 1% kapitału,
niezależnie od tego, czy stop stał 5 dolarów, czy 40 dolarów od wejścia. Bez tego
mechanizmu wyniki zdominowałyby pojedyncze duże pozycje otwarte akurat w okresach
niskiej zmienności, a statystyki mówiłyby więcej o przypadkowym rozkładzie
wielkości pozycji niż o jakości sygnałów.

Pozwala to też raportować wyniki transakcji w **jednostkach R** (wielokrotnościach
ryzyka), co jest formą niezależną od poziomu kapitału i od ceny złota w danym roku.

## 5. Rozstrzyganie kolejności SL/TP danymi M5

To jest najciekawszy element silnika i element wart osobnego akapitu w pracy.

**Problem.** Gdy jedna świeca M15 sięga zarówno stop lossa, jak i take profitu,
z jej otwarcia, maksimum, minimum i zamknięcia **nie wynika**, który poziom został
osiągnięty pierwszy. A wynik transakcji jest w obu przypadkach przeciwny: raz
zysk 1,5 R, raz strata 1 R.

**Jak robi to większość narzędzi.** Przyjmuje założenie — zwykle pesymistyczne,
że pierwszy padł stop. Jest to rozwiązanie bezpieczne, ale systematycznie zaniża
wyniki i, co gorsza, zaniża je tym bardziej, im bardziej zmienny jest rynek.

**Jak robimy to my.** Mamy dane 5-minutowe, więc zaglądamy do wnętrza spornej
świecy i sprawdzamy, jak było naprawdę. Przechodzimy kolejne świece M5 należące do
badanego okresu i zatrzymujemy się na pierwszej, która dotyka któregoś z poziomów.

Zostają dwa przypadki brzegowe, oba rozstrzygnięte na niekorzyść wyniku:

- pojedyncza świeca M5 dotyka obu poziomów naraz — głębszych danych nie mamy,
  więc przyjmujemy stop;
- w danych M5 jest dziura — również przyjmujemy stop.

Zasada jest taka, że przy niepewności wolimy zaniżyć wynik niż go zawyżyć.

Trzy testy pilnują tego mechanizmu, przy czym najważniejszy jest
`test_te_same_swiece_M15_daja_rozny_wynik_zaleznie_od_M5`: przy identycznych
świecach M15, a różnych danych M5, transakcja raz kończy się zyskiem, a raz stratą.
Pokazuje to wprost, że niejednoznaczność jest realna i że dane M5 faktycznie ją
usuwają.

## 6. Zamknięcie na świecy wejścia

Przy stopie o szerokości 2 ATR na interwale 15-minutowym pozycja może zostać
zamknięta jeszcze tą samą świecą, na której została otwarta. Silnik to obsługuje:
po otwarciu pozycji od razu sprawdza resztę bieżącej świecy, zamiast czekać
do następnej. Pominięcie tego zaniżałoby liczbę szybkich strat i tym samym
zawyżało wyniki.

## 7. Filtr sesji

Silnik przyjmuje opcjonalną serię prawda/fałsz mówiącą, kiedy wolno **otwierać**
pozycję. Podajemy tam filtr sesji 9:00–19:00. Pozycja już otwarta nie jest
zamykana z powodu końca sesji — kończy się na stopie albo na celu.

Jest to zgodne z ustaleniem z promotorem, że ograniczenie godzinowe dotyczy
momentu wejścia, a nie całego szeregu.

## 8. Co zwraca silnik

Ramka `transakcje` — po jednym wierszu na zamkniętą pozycję:

| kolumna | znaczenie |
|---|---|
| `wejscie`, `wyjscie` | znaczniki czasu |
| `kierunek` | długa albo krótka |
| `cena_wejscia`, `cena_wyjscia` | ceny rzeczywiście zapłacone |
| `stop`, `cel` | poziomy obronne |
| `wielkosc` | wielkość pozycji w uncjach |
| `powod` | `stop` albo `cel` |
| `zysk` | wynik w dolarach |
| `zysk_w_R` | wynik w jednostkach ryzyka |
| `koszt_spreadu` | ile z wyniku zabrał spread |
| `koszt_swapu` | ile zabrały punkty swapowe |
| `kapital_po` | kapitał po transakcji |
| `we_macd`, `we_signal`, `we_hist` | stan MACD w chwili sygnału |
| `we_rsi`, `we_atr`, `we_ema200` | pozostałe wskaźniki w chwili sygnału |
| `we_nad_ema200` | czy cena była nad filtrem trendu |

Oraz seria `kapital` — przebieg kapitału po każdej zamkniętej transakcji, podstawa
do liczenia obsunięcia i miar skorygowanych o ryzyko.

### Dlaczego rejestr zapisuje stan wskaźników

Kolumny z przedrostkiem `we_` (jak „wejście") przechowują wartości wskaźników
**z chwili podjęcia decyzji**, czyli ze świecy sygnału, a nie ze świecy wejścia.
To na jej zamknięciu zapadła decyzja i to te liczby widział system.

Bez tego nie da się wykonać pętli badawczej wskazanej przez promotora: posortuj
transakcje po stracie, obejrzyj kilkanaście najgorszych, znajdź ich wspólną cechę,
dołóż filtr, zmierz wpływ. Wspólna cecha musi być z czegoś odczytana.

### Koszt spreadu jako osobna kolumna

Spread płacony jest niejawnie, przez samo wejście po cenie ask i wyjście po bid.
Zapisujemy go dodatkowo wprost jako `wielkość × (ask − bid)` przy wejściu, żeby
dało się w pracy pokazać, jaki udział w wyniku mają koszty. Bez osobnej kolumny
byłaby to wielkość nie do odzyskania z samego rejestru.

## 9. Testy

Plik `tests/test_symulacja.py`, 21 testów w czterech grupach.

**Poprawność rachunku:** pozycja długa na take proficie daje dokładnie 1,5 R;
pozycja długa na stopie traci dokładnie 1 R; pozycja krótka działa symetrycznie.

**Rzeczy, które najłatwiej zepsuć:** wejście po cenie z następnej świecy;
zapłacony spread przy wejściu; dwa razy szerszy stop daje dwa razy mniejszą
pozycję; filtr sesji blokuje otwarcie; brak sygnału to brak transakcji.

**Rozstrzyganie SL/TP danymi M5:** dane M5 wskazujące cel jako pierwszy dają zysk;
wskazujące stop jako pierwszy dają stratę; te same świece M15 przy różnych danych
M5 dają przeciwny wynik; brak danych M5 daje wariant ostrożny; pozycja może zostać
zamknięta na świecy wejścia.

**Rejestr i punkty swapowe:** wynik w R równy dokładnie −1 na stopie i +1,5 na
celu, również po serii strat, gdy kapitał zdążył się już zmienić; rejestr zapisuje
stan wskaźników z chwili sygnału, a nie z chwili wejścia; brak wskaźników w danych
nie wywraca symulacji; swap zerowy nie zmienia wyniku, swap dodatni pomniejsza go
o policzalną kwotę, a pozycja zamknięta tego samego dnia swapu nie płaci.

## 10. Stan

Silnik jest gotowy i sprawdzony na dwa sposoby: testami jednostkowymi
(`tests/test_symulacja.py`) oraz testami poprawności całego środowiska na
prawdziwych danych, opisanymi w `05_metryki_i_testy_srodowiska.md`.

Nikt jednak nadal nie podaje mu sensownych sygnałów. Następne kroki to reguły
systemu wskaźnikowego (MACD jako wyzwalacz, reszta jako filtry) oraz opakowanie
silnika w środowisko zgodne z interfejsem `gymnasium`, żeby mógł z niego korzystać
agent uczenia ze wzmocnieniem.
