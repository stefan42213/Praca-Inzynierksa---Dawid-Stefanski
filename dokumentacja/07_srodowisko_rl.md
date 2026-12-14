# Środowisko uczenia ze wzmocnieniem

> ARCHIWUM SPRZED AUDYTU v2. Liczby i opisy poniżej nie są aktualnymi wynikami.
> Poprawiono m.in. chronologię nagród, wycenę otwartych pozycji i metryki.
> Aktualny punkt wejścia: [audyt](13_audyt_2026_09_17.md),
> [przewodnik po kodzie](14_przewodnik_po_kodzie_v2.md), `results/v2/raport/`.
> Nie przenosić wniosków liczbowych z tego pliku do pracy.

Odpowiada zadaniu 5 z karty. Kod: `src/gold/srodowisko.py`, `src/gold/trening.py`.
Testy: `tests/test_srodowisko_rl.py`.

---

## 1. Czym jest uczenie ze wzmocnieniem

Agent obserwuje stan środowiska, wykonuje akcję, dostaje nagrodę albo karę
i przechodzi do kolejnego stanu. Po wielu tysiącach powtórzeń wypracowuje
**politykę** — regułę mówiącą, co robić w danym stanie. Nikt nie podaje mu
poprawnych odpowiedzi; uczy się wyłącznie z konsekwencji własnych decyzji.

Tym różni się to od uczenia nadzorowanego, w którym model dostaje gotowe etykiety
(„tu trzeba było kupić") i uczy się je odtwarzać. Agent uczenia ze wzmocnieniem
sam odkrywa, które zachowania się opłacają.

## 2. Założenie, na którym stoi całe porównanie

**Agent i system wskaźnikowy działają na dokładnie tym samym silniku.**

Środowisko nie ma własnej symulacji — wywołuje te same funkcje z `symulacja.py`,
których używa backtest systemu regułowego: `policz_poziomy`,
`policz_wielkosc_pozycji`, `sprawdz_zamkniecie`, `policz_zysk`, `policz_swap`
i `zbuduj_wpis`. Te same ceny bid i ask, ten sam sposób liczenia wielkości
pozycji, to samo rozstrzyganie kolejności SL/TP danymi M5, ten sam swap, ten sam
filtr sesji.

Gdyby agent handlował na choćby odrobinę łagodniejszych zasadach, różnica
w wynikach nie mówiłaby nic o jakości strategii.

Nie jest to deklaracja, tylko rzecz sprawdzana testem — patrz punkt 8.

## 3. Przestrzeń akcji

Trzy akcje: **nic nie rób**, **kup**, **sprzedaj**.

Celowo mało i celowo prosto. Wyjściem z pozycji zajmuje się stop loss i take
profit, dokładnie tak samo jak w systemie regułowym. Gdyby agent mógł zamykać
pozycje w dowolnym momencie, a system regułowy nie, porównanie straciłoby sens —
agent dostałby narzędzie, którego druga strona nie ma.

## 4. Przestrzeń obserwacji

Agent widzi wektor złożony z trzech części:

**Okno 20 ostatnich zwrotów logarytmicznych**, przeskalowanych przez typową
zmienność ze zbioru uczącego. Daje to obraz najbliższej historii ceny w formie
niezależnej od poziomu cen.

**Bieżące wartości wskaźników**, wszystkie bezwymiarowe:

| cecha | postać | dlaczego tak |
|---|---|---|
| `hist_atr` | histogram MACD / ATR | siła sygnału w jednostkach zmienności |
| `macd_atr` | linia MACD / ATR | jw. |
| `rsi` | RSI / 100 | sprowadzone do przedziału [0, 1] |
| `atr_wzgl` | ATR / średnia ATR z 200 świec | czy rynek jest dziś żywy |
| `nad_ema` | (cena − EMA200 z H1) / ATR | położenie względem trendu |
| `pora_dnia` | godzina w ramach sesji 9–19 | rynek rano zachowuje się inaczej niż po południu |

**Stan własny**: kierunek otwartej pozycji (−1, 0, +1) oraz informacja, czy
wolno teraz otwierać pozycję (sesja).

### Dlaczego nic nie jest podane w dolarach

Podanie agentowi surowej ceny złota nie miałoby sensu. Agent uczony przy cenie
1200 dolarów nie umiałby nic zrobić przy 4500, bo nigdy takich liczb nie widział.
Wszystko jest więc wyrażone w proporcjach albo w jednostkach ATR, dzięki czemu
ta sama wartość cechy znaczy to samo w 2011 i w 2026 roku.

### Stan pozycji w obserwacji

Bez tej informacji agent nie odróżniłby sytuacji, w której może wejść, od takiej,
w której już siedzi w rynku. Jest to klasyczny błąd przy budowie takich środowisk
i sprawdza go osobny test.

## 5. Funkcja nagrody

Nagrodą jest **zmiana wartości rachunku wyrażona w jednostkach ryzyka (R)**,
przycięta do przedziału [−10, +10].

Dwie decyzje projektowe warte uzasadnienia:

**Wycena bieżąca, nie tylko zrealizowany wynik.** Wartość rachunku obejmuje
niezrealizowany zysk lub stratę otwartej pozycji. Gdyby nagroda pojawiała się
dopiero przy zamknięciu pozycji — czasem kilka dni później — agent miałby
znacznie trudniej powiązać decyzję z jej skutkiem.

**Skala w R, nie w dolarach.** Nagroda znaczy wtedy to samo niezależnie od stanu
rachunku i od ceny złota w danym roku. Bez tego ta sama decyzja dawałaby
w 2011 roku inną nagrodę niż w 2026, co utrudniałoby uczenie.

### Wariant drugi: różnicowy wskaźnik Sharpe'a

Zwykła nagroda premiuje każdy zysk tak samo, więc agent nie ma powodu unikać
zmienności — dwie strategie o identycznym zysku, ale zupełnie różnym przebiegu,
zbierają tę samą sumę nagród. Plan zadań wymienia porównanie z wariantem karzącym
za zmienność wprost, a notatki z literatury nazywają je *„gotowym, wartościowym
podrozdziałem"*.

Zaimplementowany jest różnicowy wskaźnik Sharpe'a w postaci Moody'ego i Saffella.
Utrzymujemy wykładniczo wygładzone oszacowania średniej zwrotów `A` i średniej
ich kwadratów `B`, a nagrodą jest przyrost wskaźnika Sharpe'a wynikający
z bieżącego zwrotu:

    D = (B·ΔA − ½·A·ΔB) / (B − A²)^{3/2}

gdzie `ΔA = zwrot − A`, `ΔB = zwrot² − B`, a `A` i `B` pochodzą z poprzedniego
kroku. Jest to pochodna wskaźnika Sharpe'a po ostatniej obserwacji, więc agent
maksymalizując sumę nagród maksymalizuje **wprost wskaźnik Sharpe'a**, a nie
sam zysk.

Wariant wybiera się parametrem `nagroda` środowiska (`"prosta"` albo `"sharpe"`).
Test `test_wybor_nagrody_nie_zmienia_zawieranych_transakcji` pilnuje, żeby wybór
nagrody wpływał wyłącznie na to, czego agent się uczy, a nie na to, jak działa
symulacja — inaczej porównanie dwóch nagród porównywałoby dwie różne gry.

### Sztuczka Théate'a, której nie da się tu zastosować

Notatki z literatury wskazują jako *„tanie ulepszenie eksploracji, warte
przepisania"* zabieg z pracy Théate'a i Ernsta: w każdym kroku wykonać wybraną
akcję w środowisku, a akcję przeciwną w jego kopii, i obie zapisać.

**Tego zabiegu nie da się przenieść na PPO i trzeba to w pracy wyjaśnić.**
Théate i Ernst używają TDQN, czyli wariantu DQN — algorytmu **poza polityką**,
uczącego się z bufora powtórek. Do takiego bufora można dołożyć dowolne
przejścia, również kontrfaktyczne, i algorytm nadal działa poprawnie.

PPO jest algorytmem **na polityce**: jego gradient jest poprawny tylko wtedy,
gdy trajektorie pochodzą z bieżącej polityki. Dołożenie przejść dla akcji, której
polityka nie wybrała, obciążyłoby estymator gradientu i zepsułoby uczenie.

Zabieg ten pozostaje więc argumentem za dołożeniem wariantu z DQN jako drugiego
algorytmu — plan zadań wymienia go zresztą jako opcjonalny — a nie usterką
obecnej implementacji.

## 6. Brak zaglądania w przyszłość

Przepływ jednego kroku jest dokładnie taki sam jak w backteście:

    agent widzi stan na ZAMKNIĘCIU świecy i-1
      -> wybiera akcję
      -> pozycja otwiera się po cenie OTWARCIA świecy i
      -> sprawdzamy, czy świeca i zamyka pozycję
      -> nagrodą jest zmiana wartości rachunku

Drugie zabezpieczenie dotyczy **normalizacji cech**. Średnie i odchylenia są
liczone wyłącznie na zbiorze uczącym i przekazywane do środowisk walidacyjnego
i testowego. Policzenie ich na całości oznaczałoby, że agent zna średnią z okresu,
którego jeszcze nie widział — jest to zaglądanie w przyszłość tylnymi drzwiami
i częsta przyczyna nierealnie dobrych wyników w pracach o uczeniu ze wzmocnieniem
w handlu.

## 7. Epizody

Jeden epizod to **2000 świec godzinowych**, czyli około trzech miesięcy handlu,
zaczynających się w losowym miejscu zbioru uczącego.

Uzasadnienie: gdyby każdy epizod zaczynał się od początku zbioru, agent widziałby
wciąż ten sam przebieg i nauczyłby się go na pamięć zamiast nauczyć się rynku.
Losowy początek sprawia, że w trakcie treningu ogląda tysiące różnych okresów.

Pozycja otwarta na końcu epizodu jest domykana po bieżącej cenie, żeby nagroda
obejmowała całość wyniku, a nie urywała się w połowie transakcji.

## 8. Test zgodności z backtestem — najważniejszy w tym rozdziale

`test_srodowisko_daje_identyczne_transakcje_co_backtest` bierze ten sam zestaw
sygnałów, przepuszcza go raz przez backtest, a raz przez środowisko krok po kroku,
i sprawdza, czy powstałe transakcje są identyczne: te same ceny wejścia i wyjścia,
te same wielkości pozycji, te same wyniki w dolarach i w R, te same powody
zamknięcia.

Jeśli ten test przechodzi, wiadomo że agent i system regułowy grają według tych
samych zasad — a to jest warunek, bez którego cała praca traci sens.

Przy pisaniu tego testu wyszła rzecz warta odnotowania: początkowo wyniki się
rozjeżdżały (11 transakcji wobec 17), bo środowisko stosuje filtr sesji zawsze,
a wywołanie backtestu w teście go pomijało. Nie był to błąd kodu, tylko
porównywanie dwóch różnych zestawów zasad — dokładnie ta pomyłka, przed którą
ten test ma chronić.

## 9. Trening

Algorytm: **PPO** (Proximal Policy Optimization) z biblioteki Stable-Baselines3.
Wybrany, bo jest stabilniejszy i mniej wrażliwy na dobór hiperparametrów niż DQN,
co przy jednym podejściu i ograniczonym czasie ma znaczenie.

**Trenujemy na pięciu ziarnach losowych.** Pojedynczy przebieg niczego nie
dowodzi — wyniki potrafią różnić się skrajnie między ziarnami, bo inicjalizacja
sieci i kolejność losowanych epizodów są przypadkowe. Raportujemy medianę
i rozrzut, nigdy najlepszy przebieg.

**Dwa warianty okresu uczenia**, zgodnie z ustaleniem z etapu 2: pięcioletni
(zgodny z literą karty) i piętnastoletni. Razem daje to dziesięć przebiegów.

Interwał i szerokość stopa wzięte z etapu 4: **H1, stop 4 ATR**. Agent gra na
tych samych zasadach co system regułowy, więc musi używać tych samych parametrów.

## 10. Długość treningu i wybór modelu

### Pytanie: czy 300 tysięcy kroków wystarczy

Podejrzenie było zasadne — pełny trening trwał 68 sekund, a w literaturze
o uczeniu ze wzmocnieniem typowe budżety są o rząd wielkości wyższe. Gdyby agent
nie zdążył się nauczyć, wszystkie jego wyniki byłyby zaniżone.

Badanie kontrolne (`dlugosc_treningu.py`): jeden model trenowany **coraz dłużej**,
mierzony na progach 300 tys., 1 mln i 3 mln kroków. Trening jest kontynuowany,
a nie powtarzany od zera, więc widać krzywą uczenia, a nie trzy niezależne
losowania. Ocena na zbiorze walidacyjnym.

Wynik (zwrot na zbiorze walidacyjnym):

| ziarno | 300 tys. | 1 mln | 3 mln |
|---|---|---|---|
| 0 | +9,80% | −4,80% | +2,74% |
| 1 | +9,84% | +24,36% | +14,54% |
| 2 | +20,03% | +8,97% | −3,38% |
| **mediana** | **+9,84%** | **+8,97%** | **+2,74%** |
| rozrzut | 10,2 pkt | 29,2 pkt | 17,9 pkt |
| oczekiwana wartość [R] | +0,094 | +0,090 | +0,030 |

**Wydłużanie treningu pogarsza wynik.** Mediana spada z +9,84% przez +8,97%
do +2,74%, a wartość oczekiwana z +0,094 R do +0,030 R. Jednocześnie rozrzut
między ziarnami rośnie prawie trzykrotnie.

Jest to klasyczny obraz **przeuczenia**: im dłużej agent trenuje, tym lepiej
dopasowuje się do zbioru uczącego i tym gorzej wypada na danych, których nie
widział. Podejrzenie, że trening był za krótki, okazało się więc słuszne co do
tego, że wymagał sprawdzenia, ale odwrotne co do kierunku — 300 tysięcy kroków
wypadło przypadkiem blisko rozsądnego punktu zatrzymania.

Zgadza się to zresztą z listą środków przeciw przeuczeniu, którą Zhang i in.
zalecają dla tego typu modeli: małe sieci, wydzielony zbiór walidacyjny
i **wczesne zatrzymanie po dwudziestu epokach bez poprawy**.

Wniosek jest ważniejszy niż samo „nie warto trenować dłużej": **agent nie zbiega
do stabilnej polityki**. Błądzi po przestrzeni polityk o zbliżonej, przeciętnej
jakości, a to, którą z nich zastanie ostatni krok treningu, jest w dużej mierze
przypadkiem. Zgadza się to z obserwacją Théate'a i Ernsta, którzy nazywają
wariancję kluczowym ograniczeniem swojego algorytmu i uśredniają wyniki
po pięćdziesięciu przebiegach.

### Odpowiedź: wybór modelu na zbiorze walidacyjnym

Skoro model z ostatniego kroku jest losowaniem, nie należy go brać. Podręcznikowe
rozwiązanie polega na ocenianiu modelu co jakiś czas na osobnym zbiorze
i zachowaniu tego, który wypadł najlepiej — w Stable-Baselines3 służy do tego
`EvalCallback` z `best_model_save_path`.

Zamienia to wariancję z wady w zaletę: im więcej sprawdzonych punktów, tym lepszy
najlepszy. Przy milionie kroków i ocenie co 50 tysięcy sprawdzamy dwadzieścia
polityk zamiast brać jedną na chybił trafił.

**Uwaga metodyczna do napisania w pracy wprost:** zbiór walidacyjny jest tu użyty
do **wyboru modelu**. Jest to jego właściwe przeznaczenie — od tego są zbiory
walidacyjne — ale po tym zabiegu wynik na zbiorze walidacyjnym przestaje być
oceną bezstronną. Bezstronne pozostają wyłącznie **walidacja krocząca**
(gdzie każde okno testowe jest dla swojego modelu nowe) oraz **zbiór testowy**.

### Konfiguracja końcowa

| parametr | wartość | uzasadnienie |
|---|---|---|
| ziaren losowych | 10 | notatki z literatury: „minimum pięć, lepiej dziesięć" |
| kroków treningu | 1 000 000 | dłużej nie pomaga systematycznie |
| ocena co | 50 000 kroków | dwadzieścia sprawdzonych polityk na przebieg |
| wybór modelu | najlepszy na walidacji | zamiast ostatniego kroku |
| funkcje nagrody | obie, porównane | plan zadań i literatura |

Razem dwadzieścia przebiegów treningu. Kod: `trening_finalny.py`.

## 11. Testy

Plik `tests/test_srodowisko_rl.py`, 10 testów:

- zgodność z backtestem (transakcje i spread) — opisana wyżej;
- środowisko przechodzi kontrolę `gymnasium.utils.env_checker`;
- obserwacja ma zapowiadany kształt i mieści się w zadeklarowanej przestrzeni;
- obserwacja nigdy nie zawiera wartości nieskończonych ani brakujących, nawet
  gdy w danych trafi się ATR równy zero albo brak RSI — sieć neuronowa psuje się
  na pierwszym NaN bezpowrotnie;
- bezczynny agent nie traci ani grosza i nie zawiera żadnej transakcji;
- agent nie otwiera pozycji poza sesją 9–19;
- stan pozycji jest widoczny w obserwacji;
- epizod się kończy i domyka otwartą pozycję;
- krótsze epizody zaczynają się w różnych miejscach zbioru.

## 12. Jak uruchomić

    .venv/bin/python -m src.gold.trening --szybki      # krótki przebieg kontrolny
    .venv/bin/python -m src.gold.trening               # badanie główne, 10 przebiegów
    .venv/bin/python -m src.gold.dlugosc_treningu      # czy 300 tys. kroków wystarcza
    .venv/bin/python -m src.gold.trening_finalny       # wersja końcowa, 20 przebiegów

Wersja końcowa zapisuje najlepsze modele do `results/modele/` i tabelę wyników
do `results/trening_finalny.csv`.
