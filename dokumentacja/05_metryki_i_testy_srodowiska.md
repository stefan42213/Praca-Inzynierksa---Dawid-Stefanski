# Metryki i testy poprawności środowiska

> ARCHIWUM SPRZED AUDYTU v2. Liczby i opisy poniżej nie są aktualnymi wynikami.
> Poprawiono m.in. chronologię nagród, wycenę otwartych pozycji i metryki.
> Aktualny punkt wejścia: [audyt](13_audyt_2026_09_17.md),
> [przewodnik po kodzie](14_przewodnik_po_kodzie_v2.md), `results/v2/raport/`.
> Nie przenosić wniosków liczbowych z tego pliku do pracy.

Domyka zadanie 3 z karty. Kod: `src/gold/metryki.py`, `src/gold/testy_srodowiska.py`.
Testy: `tests/test_metryki.py`, `tests/test_srodowisko.py`.

---

# Część I — moduł metryk

## 1. Po co osobny moduł

Wszystkie podejścia w pracy — system wskaźnikowy, agent uczenia ze wzmocnieniem,
benchmark „kup i trzymaj" oraz agenci kontrolni — przechodzą przez **te same
funkcje liczące**. Gdyby każde miało własny sposób liczenia wskaźnika Sharpe'a,
różnice w tabeli wynikowej mogłyby brać się z arytmetyki, a nie ze strategii.

## 2. Miary i ich wzory

Krzywa kapitału jest najpierw sprowadzana do **jednej wartości na dzień**.
Silnik zapisuje kapitał tylko w chwilach zamknięcia pozycji, a tych bywa kilka
dziennie albo ani jednej przez tydzień — bez regularnej siatki dni z wieloma
transakcjami ważyłyby więcej niż dni spokojne.

**Zwrot całkowity i CAGR**

    zwrot  = kapitał_końcowy / kapitał_początkowy − 1
    CAGR   = (kapitał_końcowy / kapitał_początkowy)^(1/lata) − 1

**Wskaźnik Sharpe'a** — zwrot na jednostkę zmienności, w skali rocznej:

    Sharpe = (średnia zwrotów dziennych − rf) / odchylenie standardowe · √252

Stopę wolną od ryzyka `rf` przyjmujemy zerową (założenie powszechne w literaturze
o handlu algorytmicznym, ale trzeba je wymienić wprost). Liczba 252 to przybliżona
liczba sesji w roku przy handlu pięć dni w tygodniu.

**Wskaźnik Sortino** — jak Sharpe, ale w mianowniku odchylenie liczone wyłącznie
ze zwrotów ujemnych. Sharpe karze za każde wahanie, także za gwałtowne wzrosty,
a nikt nie uważa nagłego zysku za ryzyko. Sortino jest więc bliższy temu, co
inwestor odczuwa jako ryzyko.

**Maksymalne obsunięcie** — największy spadek kapitału od dotychczasowego szczytu:

    obsunięcie_t = kapitał_t / max(kapitał_0..t) − 1

Raportujemy też **czas pod wodą**, czyli najdłuższy nieprzerwany okres poniżej
poprzedniego szczytu. Dla inwestora bywa on dotkliwszy niż sama głębokość:
system odrabiający stratę przez półtora roku jest w praktyce nie do wytrzymania,
nawet jeśli ostatecznie wychodzi na plus.

**Calmar** = CAGR / |maksymalne obsunięcie|.

**Miary z rejestru transakcji:** profit factor (suma zysków dzielona przez sumę
strat), odsetek transakcji zyskownych, oczekiwana wartość w jednostkach R,
najlepsza i najgorsza transakcja, średni czas trzymania pozycji, koszty spreadu
w dolarach i jako procent zysku brutto.

## 3. Jednostka R

Wynik każdej transakcji podajemy również w **jednostkach R**, czyli
wielokrotnościach kwoty ryzykowanej przy wejściu. Forma ta jest niezależna od
stanu rachunku i od ceny złota w danym roku, więc transakcję z 2012 roku da się
porównać z transakcją z 2026 bez żadnych przeliczeń.

Przy okazji wykryto tu błąd wart odnotowania: pierwotnie wynik w R był liczony
przez podzielenie zysku przez kwotę ryzyka wyznaczoną z kapitału **po**
transakcji. Kapitał zdążył się już wtedy zmienić, więc strata na stopie wychodziła
−1,01 R zamiast równo −1 R. Drobiazg, ale skaziłby każdą statystykę liczoną w R.
Poprawka polega na zapamiętaniu kwoty ryzyka w chwili otwarcia pozycji.
Pilnują tego testy `test_wynik_w_R_jest_rowny_dokladnie_jeden`
oraz `test_kolejne_straty_wciaz_daja_rowno_minus_jeden_R`.

## 4. Ograniczenie, które trzeba opisać w pracy

**Krzywa kapitału zmienia się dopiero przy zamknięciu pozycji**, więc nie obejmuje
niezrealizowanych zysków i strat pozycji otwartej. Rzeczywiste obsunięcie w trakcie
trwania transakcji bywa głębsze niż tu policzone. Przy stopie o szerokości 2 ATR
rozbieżność jest ograniczona, ale przemilczeć jej nie wypada.

## 5. Dwa błędy wykryte przez testy

**Zerowa zmienność liczona zmiennoprzecinkowo.** Seria zwrotów „co do grosza
takich samych" daje odchylenie standardowe rzędu 10⁻¹⁷, a nie dokładnie zero.
Porównanie `odchylenie == 0` nie łapało tego przypadku i wskaźnik Sharpe'a
wychodził rzędu 10¹⁴. Rozwiązanie: próg `PROG_ZEROWEJ_ZMIENNOSCI = 1e-12`,
poniżej którego miara jest zwracana jako nieokreślona.

**Strefa czasowa przy budowie krzywej dziennej.** Dane rynkowe są w UTC, a krzywa
dzienna operuje na samych datach. Zdejmowanie strefy z jednego indeksu, a nie
z drugiego, powodowało, że dopasowanie po datach po cichu dawało same puste
wartości — krzywa wychodziła płaska, a **wszystkie metryki zerowe, mimo że
transakcje były zyskowne**. Nic przy tym nie wybuchało. Ten błąd wyszedł dopiero
przy pierwszym uruchomieniu testów poprawności środowiska, co dobrze pokazuje,
po co one są.

---

# Część II — testy poprawności środowiska

## 6. Idea

Testy jednostkowe sprawdzają pojedyncze mechanizmy silnika. Te sprawdzają go
**jako całość, na prawdziwych danych**, i wykrywają błędy przeciwnych rodzajów.

Metoda polega na puszczeniu przez silnik agentów, o których **z góry wiadomo, jaki
wynik powinien wyjść**. Jeśli wychodzi inny, błąd jest w silniku, a nie w agencie.

Przebieg wykonywany jest na **roku 2025, czyli zbiorze walidacyjnym** — testy
poprawności nie są badaniem, tylko sprawdzeniem narzędzia, więc świadomie nie
dotykają zbioru testowego.

## 7. Wyniki

| miara | losowy | zawsze długi | wyrocznia | kup i trzymaj |
|---|---|---|---|---|
| zwrot całkowity [%] | −14,60 | −61,84 | 4,14 · 10⁷ | 65,72 |
| CAGR [%] | −14,61 | −61,86 | 4,18 · 10⁷ | 65,78 |
| Sharpe | −0,722 | −1,095 | 17,14 | 2,487 |
| Sortino | −1,380 | −1,470 | — | 3,289 |
| Calmar | −0,541 | −0,887 | 4,18 · 10⁷ | 6,664 |
| maks. obsunięcie [%] | −26,99 | −69,71 | −1,00 | −9,87 |
| najdłuższe obsunięcie [dni] | 345 | 325 | 3 | 64 |
| liczba transakcji | 177 | 1344 | 986 | — |
| transakcji zyskownych [%] | 36,72 | 37,43 | 92,90 | — |
| profit factor | 0,852 | 0,893 | 25,48 | — |
| oczekiwana wartość [R] | −0,0819 | −0,0644 | +1,3225 | — |
| koszty spreadu [USD] | 973 | 6 146 | 1,51 · 10⁸ | — |
| średni czas trzymania [h] | 7,57 | 4,50 | 6,23 | — |

## 8. Agent losowy — czy koszty są naliczane

**Oczekiwanie:** ma tracić mniej więcej równowartość kosztów transakcyjnych.
Wynik zerowy lub dodatni oznaczałby, że silnik nie nalicza spreadu.

**Wynik: −0,082 R na transakcję.** Test zdany.

Warto to rozłożyć, bo liczba ładnie się tłumaczy. Przy stosunku zysku do ryzyka
1:1,5 próg opłacalności to 1/(1+1,5) ≈ **40% trafień**. Agent losowy osiąga 36,72%,
czyli poniżej progu — i traci. Skąd te brakujące 3 punkty procentowe:

- **spread**: 973 USD na 177 transakcji to około 5,5 USD na transakcję, przy
  kwocie ryzyka rzędu 85–100 USD, czyli mniej więcej 0,06 R;
- **ostrożne rozstrzyganie remisów**: gdy pojedyncza świeca M5 dotyka obu poziomów
  naraz, silnik przyjmuje stop. Reguła jest celowo pesymistyczna i tu widać jej
  koszt — pozostałe około 0,02 R.

Suma zgadza się z zaobserwowanymi −0,082 R.

## 9. Agent zawsze długi — odstępstwo od planu

**Plan zakładał**, że agent zawsze długi odtworzy krzywą „kup i trzymaj".
**W naszym silniku odtworzyć jej nie może i nie jest to błąd.**

Powód jest strukturalny. „Kup i trzymaj" to jedna pozycja za cały kapitał,
trzymana bez stop lossa przez cały okres. Nasz silnik z założenia otwiera pozycje
o wielkości wynikającej z ryzyka 1% kapitału i zawsze zabezpiecza je stopem.
Są to dwa różne sposoby bycia na rynku, a nie dwa sposoby liczenia tego samego.

**I to właśnie jest tu najciekawszy wynik.** W roku, w którym złoto wzrosło
o 65,7%, agent zawsze długi **stracił 61,8%**. Zawarł 1344 transakcje o średnim
czasie trzymania 4,5 godziny — stop o szerokości 2 ATR na interwale 15-minutowym
jest raz po raz zabierany przez zwykły szum, mimo że kierunek był odgadnięty
bezbłędnie przez cały rok.

Wniosek do pracy: **sam trafny kierunek nie wystarcza**. O wyniku decyduje
konstrukcja wyjścia z pozycji, a nie tylko trafność wejścia. Jest to zarazem
argument, dlaczego porównanie z pasywnym benchmarkiem trzeba prowadzić po miarach
skorygowanych o ryzyko, a nie po samym zwrocie.

W miejsce sprawdzenia, którego nie da się wykonać, wprowadzono **kontrolę
niezmienników rachunku** (punkt 11) — realizuje ona ten sam cel, czyli weryfikację
poprawności rachunku zysków i strat.

## 10. Agent-wyrocznia — czy silnik nie gubi zysków

Agent zna przyszłość: dla każdej świecy sprawdza, czy pierwszy zostałby trafiony
take profit, czy stop loss, i wchodzi **wyłącznie wtedy, gdy wie, że wygra**.

**Oczekiwanie:** wynik absurdalnie dobry. Jeśli taki agent nie zarabia krocie,
znaczy to, że silnik gubi zyski — na przykład zamyka pozycje przed czasem albo
zawyża koszty.

**Wynik: +1,3225 R na transakcję, 92,9% trafień, profit factor 25,5.** Test zdany.

Dwie rzeczy warte komentarza. Po pierwsze, trafność nie wynosi 100%, bo wyrocznia
przybliża cenę wejścia zamknięciem świecy sygnału, a silnik wchodzi po cenie
otwarcia świecy następnej — te dwie ceny nie są identyczne. Po drugie, koszty
spreadu stanowią u wyrocznia zaledwie **3,5% zysku brutto**, podczas gdy agenta
losowego zjadają w całości. Pokazuje to, że model kosztów nie jest ani pominięty,
ani przesadzony — jest po prostu proporcjonalny do jakości sygnałów.

## 11. Niezmienniki rachunku

Trzy tożsamości sprawdzane na prawdziwych danych dla każdego agenta:

1. kapitał końcowy = kapitał początkowy + suma wyników wszystkich transakcji
   (wykrywa transakcje zgubione lub policzone dwukrotnie);
2. wynik każdej transakcji = wielkość × zmiana ceny × kierunek
   (wykrywa błędy w samym rachunku zysku);
3. kolejne wartości kapitału w rejestrze różnią się dokładnie o wynik transakcji
   (wykrywa błędy w kolejności zapisywania).

Wszystkie trzy zachodzą dla wszystkich czterech podejść.

## 12. Uwaga o benchmarku

„Kup i trzymaj" w roku 2025 osiąga wskaźnik Sharpe'a **2,487** i Calmar **6,664**.
Są to wartości wyjątkowo wysokie — dla porównania, fundusze inwestycyjne uznaje się
za bardzo dobre przy Sharpe około 1. Potwierdza to obawę sformułowaną na etapie
planowania: **badany okres był dla złota rynkiem skrajnie sprzyjającym pasywnemu
trzymaniu pozycji**, co systematycznie faworyzuje benchmark. Trzeba to w pracy
napisać wprost przy omawianiu wyników końcowych.

## 13. Jak uruchomić

    .venv/bin/python -m src.gold.testy_srodowiska

Przebieg trwa kilkadziesiąt sekund (wyrocznia zagląda w przyszłość dla każdej
z ponad 23 tysięcy świec) i zapisuje tabelę do `results/testy_srodowiska.csv`.

Szybkie testy tych samych mechanizmów, na danych sztucznych, są w
`tests/test_srodowisko.py` (13 testów) i wykonują się w ułamku sekundy.
Sam moduł metryk pokrywa `tests/test_metryki.py` (26 testów), w tym miary
istotności statystycznej opisane w `06_system_wskaznikowy.md`.
