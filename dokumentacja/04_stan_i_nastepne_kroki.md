# Stan prac i następne kroki

> ARCHIWUM SPRZED AUDYTU v2. Liczby i opisy poniżej nie są aktualnymi wynikami.
> Poprawiono m.in. chronologię nagród, wycenę otwartych pozycji i metryki.
> Aktualny punkt wejścia: [audyt](13_audyt_2026_09_17.md),
> [przewodnik po kodzie](14_przewodnik_po_kodzie_v2.md), `results/v2/raport/`.
> Nie przenosić wniosków liczbowych z tego pliku do pracy.

Stan na **10 września 2026**, wieczór. Obrona: **luty 2027**.

---

## Tryb pracy

Najpierw działający program, potem pytanie do promotora, którą wersję przyjmujemy.
Promotor dostaje gotowy system do oceny, a nie listę pytań do rozstrzygnięcia.

Wynika z tego konkretna zasada projektowa: **tam, gdzie założenie jest sporne,
implementujemy oba warianty zamiast wybierać jeden**. Promotor ma wtedy wskazywać
wersję, a nie odblokowywać pracę. Tak zrobiony jest już okres treningu agenta
(5 i 15 lat, `WARIANTY_TRENINGU` w `src/gold/config.py`).

Lista decyzji do potwierdzenia jest na końcu tego pliku i rośnie w miarę pracy.

---

## Co jest gotowe

| Etap | Zakres | Stan |
|---|---|---|
| 0 | struktura projektu, środowisko Python 3.12, zamrożone wersje | gotowe |
| 2 | dane M5 XAU/USD 2011–2026, weryfikacja jakości, agregacja M15/H1, filtr sesji | gotowe |
| 3 | silnik symulacji, moduł metryk, testy poprawności środowiska | gotowe |
| 4 | system V0–V3, benchmark, pętla badawcza, istotność, wybór wariantu | gotowe |
| 5 | środowisko gymnasium, trening PPO na 10 przebiegach | gotowe |
| 6 | badania porównawcze na zbiorze testowym | **gotowe** |
| 7 | analiza wyników, istotność, wnioski | gotowe |
| — | rozszerzenie: walidacja krocząca na ośmiu oknach | **gotowe** |

Liczby: 1 083 696 świec M5, 362 063 M15, 91 043 H1. Testów: **122**, wszystkie
przechodzą. Dokumentacja: pliki `01`–`03` i `05`–`09` w tym katalogu.

**Zbiór testowy uruchomiony raz, 10 września 2026**, po zamrożeniu wariantu V3
i dziesięciu wytrenowanych modeli. Po obejrzeniu wyników nie zmieniono niczego.
Pełne omówienie w `08_porownanie_i_wnioski.md`.

**Etap 3 domknięty 9 września 2026.** Powstały moduł metryk, agenci kontrolni
(losowy, zawsze długi, wyrocznia), benchmark „kup i trzymaj" oraz kontrola
niezmienników rachunku. Przy okazji wykryto i naprawiono trzy błędy: wynik w R
liczony z kapitału po transakcji zamiast sprzed niej, wskaźnik Sharpe'a rzędu
10¹⁴ przy zerowej zmienności oraz — najpoważniejszy — niezgodność stref czasowych
przy budowie krzywej dziennej, przez którą **wszystkie metryki wychodziły zerowe
mimo zyskownych transakcji**, i to bez żadnego komunikatu o błędzie.
Szczegóły w `05_metryki_i_testy_srodowiska.md`.

## Wynik testów poprawności środowiska

Przebieg na roku 2025 (zbiór walidacyjny), pełna tabela w
`results/testy_srodowiska.csv`:

| | losowy | zawsze długi | wyrocznia | kup i trzymaj |
|---|---|---|---|---|
| zwrot całkowity [%] | −14,60 | −61,84 | 4,14 · 10⁷ | 65,72 |
| oczekiwana wartość [R] | −0,0819 | −0,0644 | +1,3225 | — |
| transakcji zyskownych [%] | 36,72 | 37,43 | 92,90 | — |

Wszystkie trzy testy zdane, niezmienniki rachunku zachodzą.

**Najciekawszy wynik uboczny:** w roku, w którym złoto wzrosło o 65,7%, agent
kupujący wyłącznie pozycje długie stracił 61,8%. Zawarł 1344 transakcje o średnim
czasie trzymania 4,5 godziny — stop o szerokości 2 ATR na interwale 15-minutowym
jest raz po raz zabierany przez szum, mimo bezbłędnie odgadniętego kierunku przez
cały rok. Wniosek: **sam trafny kierunek nie wystarcza, o wyniku decyduje
konstrukcja wyjścia z pozycji.** To gotowy materiał na akapit w pracy.

Drugi wynik wart odnotowania: „kup i trzymaj" osiąga w 2025 roku wskaźnik
Sharpe'a 2,49 i Calmar 6,66. Są to wartości skrajnie wysokie, co potwierdza,
że badany okres był dla złota rynkiem wyjątkowo sprzyjającym pasywnemu trzymaniu
pozycji — i że porównanie trzeba prowadzić po miarach skorygowanych o ryzyko.

## Etap 4 — wynik

Pełny opis w `06_system_wskaznikowy.md`. Trzy iteracje pętli badawczej:

**Punkt wyjścia (M15, stop 2 ATR):** wszystkie warianty tracą, od −80% do −99%.
Trafność 38% przy progu opłacalności 40%.

**Iteracja 1 — rozłożenie straty:** przewaga brutto jest dodatnia we wszystkich
wariantach (+0,03 do +0,05 R). Straty biorą się wyłącznie z kosztów. Kluczowa
zależność: koszt spreadu w jednostkach ryzyka = `spread / odległość stopa`,
więc przy stopie o szerokości 4,29 USD i spreadzie 0,39 USD spread zjada 9%
ryzyka na każdej transakcji.

**Iteracja 2 — szerszy stop i interwał H1:** koszt spada odwrotnie proporcjonalnie
do szerokości stopa, dokładnie jak przewidywał wzór. Na H1 ze stopem 4 ATR system
przekracza próg 40% trafień i wychodzi na plus. Ablacja zaczyna działać:
wartość oczekiwana rośnie monotonicznie V0 → V3 (−0,017 → +0,047 R), a maksymalne
obsunięcie spada z −45% do −14%.

**Iteracja 3 — punkty swapowe:** system trzyma pozycje średnio 3,8 dnia, więc
przestał być wewnątrzdzienny. Próg opłacalności wypada przy stawce **0,012% za
dobę**, a u brokerów detalicznych typowe stawki dla złota to 0,01–0,03%.
**Przy realistycznych kosztach zysk znika.** To jest najważniejszy wynik etapu.

Dodatkowo: wynik jest niestabilny w czasie (6 lat stratnych na 14, rozrzut od
−9 do +10,5 R rocznie), a pozycje długie są znacznie lepsze od krótkich — czego
świadomie **nie** wykorzystaliśmy jako filtra, bo byłoby to dopasowanie do
kierunku, jaki miał akurat zbiór uczący.

## Wynik końcowy — zbiór testowy 2026

| miara | system V3 | agent 15lat | kup i trzymaj | agent losowy |
|---|---|---|---|---|
| zwrot całkowity [%] | +5,51 | **+17,82** | +2,45 | −3,15 |
| Sharpe | 1,056 | **1,898** | 0,249 | −0,480 |
| maks. obsunięcie [%] | **−2,97** | −3,94 | −27,69 | −8,27 |
| liczba transakcji | 17 | 54 | — | 28 |

Oba podejścia biją benchmark na miarach skorygowanych o ryzyko, głównie dzięki
wielokrotnie mniejszemu obsunięciu. Agent uczony na 15 latach wypada najlepiej.

**Ale żaden wynik nie jest istotny statystycznie** — wszystkie przedziały ufności
zawierają zero, a test permutacyjny między systemem a agentem daje p = 0,86.
Przy kilkudziesięciu transakcjach nie da się orzec, które podejście jest lepsze.

Trzy rzeczy warte podkreślenia w pracy:

**Ablacja utrzymała się poza próbą.** Kolejność V0 < V1 < V2 < V3 zachowuje się
na danych testowych, więc filtry nie były dopasowane do zbioru uczącego.

**Dłuższy okres uczenia podnosi podłogę, nie sufit.** Mediana obu wariantów
agenta jest podobna, ale rozrzut między ziarnami spada z 60 do 11 punktów
procentowych. Wynik pojedynczego treningu na pięciu latach jest loterią.

**Odrzucenie filtru „tylko długie" się obroniło.** Na zbiorze testowym pozycje
krótkie wypadły lepiej niż długie (+0,563 R wobec +0,111 R w V3), więc filtr
dobrany na dryfie zbioru uczącego zaszkodziłby. Konkretny, mierzalny dowód
na mechanizm przeuczenia.

## Walidacja krocząca — najmocniejszy wynik pracy

Osiem okien treningowo-testowych zamiast jednego podziału, granica przesuwana
rok po roku od 2019 do 2026. W każdym oknie agent uczy się od zera, wyłącznie
na danych sprzed okresu testowego. 24 pełne treningi, 27,7 minuty.

| | system V3 | agent z0 | agent z1 | agent z2 |
|---|---|---|---|---|
| transakcji poza próbą | 217 | 754 | 751 | 771 |
| średni wynik [R] | +0,083 | +0,095 | +0,083 | **+0,133** |
| dolna granica 95% [R] | −0,078 | **+0,007** | −0,005 | **+0,046** |
| istotna | nie | **tak** | na granicy | **tak** |

**To pierwszy moment w całej pracy, w którym przewaga przekracza próg istotności
statystycznej.** Liczba obserwacji poza próbą wzrosła z 54 do około 750,
czyli czternastokrotnie.

Mediana agenta jest dodatnia we **wszystkich ośmiu oknach** — od +4,07% w 2022
do +13,88% w 2020.

Dwie rzeczy do zapamiętania przy pisaniu:

**Oszacowanie przewagi spadło ponad dwukrotnie** — z +0,312 R na pojedynczym
oknie testowym do +0,083–0,133 R na ośmiu. Wysoki wynik ze zbioru testowego był
w dużej mierze szczęśliwym przebiegiem. Walidacja krocząca daje wynik mniej
efektowny, ale znacznie wiarygodniejszy, i to jest jej właściwa wartość.

**Trzy ziarna to nie trzy niezależne potwierdzenia.** Uczą się na tych samych
danych i są oceniane na tym samym rynku. Wszystkie zastrzeżenia wyliczone
w `09_walidacja_kroczaca.md`, punkt 4.3.

**Ze swapem 0,01% za dobę** (osobny przebieg, kolejne 24 treningi): koszt wynosi
około 0,030 R na transakcję, jednakowo dla wszystkich podejść — zależy od czasu
trzymania pozycji, a nie od jakości sygnałów. Przewaga agenta spada do
+0,054–0,104 R, czyli traci jedną trzecią, i istotność utrzymuje już tylko jedno
z trzech ziaren. System wskaźnikowy potrzebowałby wtedy 2210 transakcji, czyli
około dziewięćdziesięciu lat handlu.

Najuczciwsze podsumowanie pracy brzmi więc: **agent nauczył się czegoś, czego
system regułowy się nie nauczył — jego przewaga jest dwukrotnie większa i jako
jedyna przeżywa realistyczny koszt utrzymania pozycji — ale margines jest cieńszy
niż rozrzut stawek brokerskich.**

## Etap 5 — stan

Środowisko `gymnasium` gotowe i przetestowane. Najważniejsze: **test zgodności
z backtestem przechodzi** — te same sygnały puszczone przez środowisko i przez
backtest dają identyczne transakcje co do grosza. To warunek, bez którego
porównanie agenta z systemem regułowym nic by nie znaczyło.

Agent gra na tych samych zasadach co system: interwał H1, stop 4 ATR, filtr sesji
9–19, ten sam spread, ten sam sposób rozstrzygania SL/TP danymi M5. Akcje:
nic nie rób, kup, sprzedaj — wyjściem zajmuje się stop i take profit, tak samo
jak w systemie regułowym.

Trening PPO na pięciu ziarnach losowych i dwóch wariantach okresu uczenia
(5 i 15 lat) — razem dziesięć przebiegów. Szczegóły w `07_srodowisko_rl.md`.

## Co zostało

**Etap 1 — literatura** (2–3 tygodnie). Jedyny etap, którego nie da się zrobić
kodem, i jedyny nietknięty. Przeczytać pozycje priorytetowe z `05_literatura.md`,
zacząć od Théate & Ernst (2021), Zhang i in. (2020) oraz Park & Irwin (2007),
i napisać rozdział 2.

**Etap 8 — redakcja pracy** (2–3 tygodnie plus czas promotora). Materiał opisowy
jest gotowy — pliki `01`–`03` i `05`–`08` w tym katalogu zawierają wzory,
uzasadnienia decyzji, tabele wyników i wnioski. Zostaje przełożenie tego na
formatkę wydziałową, napisanie wstępu i streszczeń oraz kontrola zgodności
z regułami pisowni wydziału.

**Rozszerzenia, jeśli zostanie czas** (opisane w `08_...`, punkt 9): walidacja
krocząca, funkcja nagrody karząca za zmienność, badanie na kilku instrumentach.
Pierwsza z nich jest najbardziej wartościowa — wielokrotnie zwiększyłaby liczbę
obserwacji poza próbą, czyli uderzyłaby wprost w główne ograniczenie badania.

---

## Rozłożenie na kalendarz

Szacunki nakładu pochodzą z planu zadań i nie były zmieniane — poniżej tylko
naniesienie ich na miesiące.

| miesiąc | zakres |
|---|---|
| wrzesień 2026 | ~~etapy 3 i 4~~ (zrobione 09–10.09), literatura równolegle |
| październik 2026 | ~~etap 4~~ (zrobione) — pisanie rozdziałów, literatura |
| listopad 2026 | ~~etap 5~~ (zrobione 10.09) — zapas na rozszerzenia |
| grudzień 2026 | ~~etapy 6 i 7~~ (zrobione 10.09) — zapas |
| styczeń 2027 | etap 8 — redakcja, wersja do recenzji dla promotora |
| luty 2027 | poprawki, złożenie w APD, obrona |

Cała część projektowa (etapy 0, 2–7) została zamknięta we wrześniu, znacznie
przed planem — zostały tylko literatura i redakcja. Zapas wynosi około czterech
miesięcy, co warto wykorzystać na rozszerzenia z punktu 9 dokumentu
`08_porownanie_i_wnioski.md`, a nie na odkładanie pisania.

Uwaga o zbiorze testowym: został już wykorzystany. Każde rozszerzenie badania
wymaga albo nowego podziału danych, albo jawnego zaznaczenia w pracy, że wynik
pochodzi z powtórnego użycia tego samego zbioru.

---

## Sprawy formalne

- **LaTeX** — Dawid pisze samodzielnie. Formatka wydziałowa leży w `Wymogi/`
  i ma uszkodzenia po błędnej konwersji kodowania (opisane w planie zadań, etap 0).
- **Maile do promotora** — dwa gotowe szkice w `Materialy_Zrodlowe/`
  (`06_...interwaly.md`, `08_...dane.md`) czekają **niewysłane**, zgodnie z przyjętym
  trybem pracy.

---

## Decyzje do potwierdzenia u promotora

Lista rośnie w miarę pracy. Do przedstawienia razem z działającym programem.

| # | decyzja | co przyjęliśmy | wariant alternatywny |
|---|---|---|---|
| 1 | okres danych | 15 lat do treningu agenta | karta mówi o 5 latach; oba warianty zaimplementowane |
| 2 | interwały | dane M5, decyzje na M15 i H1 | karta mówi o danych 5-minutowych; szkic maila gotowy |
| 3 | instrument | złoto spot XAU/USD | kontrakt terminowy GC |
| 4 | prowizja i swap | nie doliczamy, całość kosztu w spreadzie | analiza wrażliwości pokaże próg opłacalności |
| 5 | mnożnik ATR dla stopu | 2,0 | do dobrania na zbiorze uczącym |
| 6 | ryzyko na transakcję | 1% kapitału | wartość standardowa, nieuzgadniana |
| 7 | pozycja poza sesją | otwarta pozycja nie jest zamykana o 19:00 | filtr dotyczy tylko otwarcia — zgodne z ustaleniem |
| 8 | stopa wolna od ryzyka | zerowa, w Sharpe i Sortino | założenie powszechne w literaturze, do wymienienia wprost |
| 9 | krzywa kapitału | tylko wynik zrealizowany, bez otwartych pozycji | obsunięcie w trakcie transakcji bywa głębsze niż raportowane |
| 10 | agent „zawsze długi" | nie odtwarza „kup i trzymaj" — inna konstrukcja | plan zakładał inaczej; w zamian kontrola niezmienników rachunku |
| 11 | interwał decyzyjny | H1 zamiast M15 — na M15 koszty zjadają przewagę | oba mieszczą się w zaleceniu promotora |
| 12 | szerokość stopa | 4 ATR zamiast 2 | 6 ATR daje lepszy wynik, ale tylko 487 transakcji na 13,5 roku |
| 13 | punkty swapowe | domyślnie 0, wpływ pokazany analizą wrażliwości | przy stawce brokerskiej system traci — do rozstrzygnięcia |
| 14 | filtr „tylko długie" | **nie** wprowadzony, mimo czterokrotnie lepszej statystyki | uznany za dopasowanie do dryfu zbioru uczącego |
| 15 | wybrany wariant systemu | V3, zamrożony przed zbiorem testowym | wybór na podstawie zbioru uczącego, walidacyjny za mały by rozstrzygać |
| 16 | akcje agenta | tylko wejście; wyjściem zajmuje się SL/TP | agent z dowolnym wyjściem miałby przewagę, której system nie ma |
