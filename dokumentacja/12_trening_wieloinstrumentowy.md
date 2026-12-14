# Trening na kilku instrumentach

> ARCHIWUM SPRZED AUDYTU v2. Liczby i opisy poniżej nie są aktualnymi wynikami.
> Poprawiono m.in. chronologię nagród, wycenę otwartych pozycji i metryki.
> Aktualny punkt wejścia: [audyt](13_audyt_2026_09_17.md),
> [przewodnik po kodzie](14_przewodnik_po_kodzie_v2.md), `results/v2/raport/`.
> Nie przenosić wniosków liczbowych z tego pliku do pracy.

Rozszerzenie wykraczające poza kartę pracy. Kod: `src/gold/srodowisko_wielo.py`,
`src/gold/trening_wielo.py`, testy: `tests/test_srodowisko_wielo.py`.

---

## 1. Rzecz, którą trzeba wyjaśnić na wstępie

**Handlujemy wyłącznie złotem.** Ocena, wybór modelu i wszystkie raportowane
w pracy liczby pochodzą ze złota. Srebro i ropa nie trafiają do żadnej tabeli
wynikowej i nigdy nie są przedmiotem handlu.

Występują wyłącznie jako **dodatkowy materiał treningowy**. Jest to zabieg
regularyzacyjny, a nie zmiana tematu pracy.

## 2. Po co, skoro i tak gramy złotem

Powód jest zmierzony, a nie teoretyczny.

Badanie w `dlugosc_treningu.py` pokazało, że **głównym problemem agenta jest
przeuczenie**. Mediana zwrotu na danych, których nie widział, spada wraz
z długością treningu: +9,84% przy 300 tysiącach kroków, +8,97% przy milionie,
+2,74% przy trzech milionach. Im dłużej agent uczy się na złocie z lat 2011–2024,
tym gorzej radzi sobie poza tym okresem — uczy się osobliwości tego jednego
szeregu zamiast handlu.

Zhang i in. raportują, że **trening na przekroju wielu kontraktów istotnie
ogranicza to zjawisko**. Notatki z literatury komentują naszą sytuację wprost:
przy jednym instrumencie jesteśmy „w najgorszym możliwym układzie".

Mechanizm jest prosty. Wzorzec, który działa jednocześnie na złocie, srebrze
i ropie, ma znacznie większą szansę odpowiadać czemuś rzeczywistemu niż wzorzec
dopasowany do jednego szeregu. Jest to ta sama zasada, co nauka jazdy na kilku
samochodach: prowadzi się potem swój, ale nauczyło się jeżdżenia, a nie obsługi
tego konkretnego egzemplarza.

## 3. Dlaczego to w ogóle wykonalne

Bo wszystkie cechy w obserwacji agenta są **bezwymiarowe**: histogram MACD
w jednostkach ATR, RSI podzielone przez 100, odległość od EMA(200) wyrażona
w ATR, zmienność względem własnej średniej.

Decyzja ta została podjęta z zupełnie innego powodu — żeby agent uczony przy
złocie po 1200 dolarów umiał działać przy 4500. Skutkiem ubocznym jest to, że
**ta sama obserwacja znaczy to samo na srebrze po 25 dolarów i na ropie po 80**.
Gdyby cechy były wyrażone w dolarach, przeniesienie polityki między
instrumentami byłoby niemożliwe i całego rozszerzenia nie dałoby się zrobić.

Normalizację liczymy **osobno dla każdego instrumentu**. Chodzi o to, żeby
„RSI wysokie" albo „zmienność powyżej typowej" znaczyło to samo wszędzie.
Wspólna normalizacja przenosiłaby różnice poziomów między instrumentami,
a agent ma się uczyć wzorców, nie poziomów.

## 4. Dobór instrumentów

Sprawdzono dostępność w Dukascopy:

| instrument | historia | decyzja |
|---|---|---|
| złoto XAU/USD | od 2011 | instrument docelowy |
| ropa Brent | od 2011 | **wzięty** — inna klasa aktywów, pełna historia |
| srebro XAG/USD | od 2016 | **wzięty** — najbliższy krewny złota |
| platyna XPT | brak danych sprzed 2024 | odrzucona |

Dane: ropa 1 029 052 świec M5 (86 609 H1), srebro 754 599 świec M5 (63 016 H1).
W danych ropy brakuje listopada i grudnia 2011 — luka po stronie dostawcy,
bez znaczenia przy losowaniu epizodów.

Nierówna głębokość historii nie przeszkadza, bo epizody losowane są z tego,
co dla danego instrumentu istnieje.

## 5. Jak to działa

`SrodowiskoWieloinstrumentowe` na początku każdego epizodu losuje instrument
i oddaje mu sterowanie. Dla algorytmu uczącego wygląda to jak jedno środowisko:
obserwacje mają ten sam kształt, nagrody tę samą skalę. **Agent nie wie, na czym
akurat gra** — i o to chodzi, bo ma się nauczyć czegoś, co działa niezależnie
od tego.

Domyślnie instrumenty losowane są po równo. Wagi można zmienić, gdyby złoto
miało się pojawiać częściej niż pomocnicze.

**Ocena i wybór modelu odbywają się wyłącznie na złocie** — środowisko oceniające
przekazywane do `EvalCallback` zbudowane jest tylko z danych złota, z okresu
walidacyjnego.

## 6. Zabezpieczenie, które okazało się potrzebne

Środowisko odrzuca zestaw instrumentów o niezgodnym kształcie obserwacji.
Najczęstsza przyczyna takiej niezgodności to brak kolumny `ema200_h1` w jednym
z instrumentów — wtedy wektor obserwacji jest krótszy o jedną pozycję.

Bez tego sprawdzenia agent dostawałby naprzemiennie wektory o różnym znaczeniu
i nic by tego nie zdradziło. Test `test_niezgodne_obserwacje_sa_odrzucane_glosno`
pilnuje, żeby taki zestaw kończył się wyjątkiem, a nie cichym błędem.

## 7. Błąd wykryty przez kontrolę gymnasium

Przy dopisywaniu testów `gymnasium.utils.env_checker` wykrył, że
`reset(seed=X)` **nie był powtarzalny**. Umowa gymnasium mówi, że reset z podanym
ziarnem ma dać ten sam epizod, a u nas losowanie instrumentu oraz początku
epizodu korzystało z własnego generatora, którego reset nie przestawiał.

Naprawione w obu środowiskach. Nie wpływało to na dotychczasowe wyniki (nigdzie
nie polegaliśmy na powtarzalności pojedynczego resetu), ale było naruszeniem
kontraktu interfejsu i mogło ugryźć przy każdym późniejszym użyciu.

## 8. Porównanie

Zestawienie jest uczciwe tylko wtedy, gdy różni je **wyłącznie zestaw
instrumentów treningowych**: te same ziarna losowe, ta sama funkcja nagrody,
ta sama liczba kroków, ten sam sposób wyboru modelu, ta sama ocena na złocie.
Skrypt wybiera z pliku odniesienia dokładnie odpowiadające wiersze.

**Czego oczekujemy:** przede wszystkim **mniejszego rozrzutu między ziarnami**
i płytszego obsunięcia. Regularyzacja ma stabilizować wynik, niekoniecznie
podnosić medianę — i tak też należy ten wynik czytać.

## 9. Wyniki — hipoteza się nie potwierdziła

Wszystkie liczby na zbiorze walidacyjnym (2025), dziesięć ziaren losowych,
nagroda prosta, wybór modelu na walidacji.

### Przebieg pierwszy: ta sama liczba kroków

| | mediana zwrotu | Sharpe | obsunięcie | rozrzut |
|---|---|---|---|---|
| tylko złoto | **+32,75%** | **1,938** | −6,83% | **43,3 pkt** |
| złoto + srebro + ropa | +27,83% | 1,602 | −6,88% | 51,7 pkt |

Mediana niższa, Sharpe niższy, obsunięcie takie samo, a rozrzut — który miał
zmaleć — **wzrósł**. Efektu regularyzacyjnego nie widać.

### Zafałszowanie, które trzeba było rozplątać

Rozkład epizodów wyszedł mniej więcej po równo: `[143, 168, 190]`. Agent
wieloinstrumentowy zobaczył zatem **jedną trzecią tyle złota** co jednoinstrumentowy,
przy tej samej liczbie kroków. Porównanie mierzyło więc nie „czy dodanie
instrumentów pomaga", lecz „czy dodanie instrumentów kosztem dwóch trzecich
danych o złocie pomaga" — a to zupełnie inne pytanie.

### Przebieg drugi: wyrównana ekspozycja na złoto

Powtórzone z trzema milionami kroków, żeby przy jednej trzeciej epizodów na
złoto dać mniej więcej milion kroków złota, czyli tyle samo co w wariancie
jednoinstrumentowym. Srebro i ropa dochodzą wtedy jako czysty dodatek.
Pięć ziaren.

| | mediana zwrotu | Sharpe | obsunięcie | rozrzut |
|---|---|---|---|---|
| tylko złoto, 1 mln kroków | +31,48% | 1,848 | **−6,34%** | **20,9 pkt** |
| złoto + srebro + ropa, 3 mln | **+33,97%** | **1,881** | −6,90% | 51,7 pkt |

Mediana i Sharpe minimalnie lepsze, obsunięcie minimalnie gorsze, rozrzut nadal
ponad dwukrotnie większy. Przy pięciu ziarnach i rozrzucie rzędu pięćdziesięciu
punktów procentowych **wszystkie te różnice mieszczą się w szumie**.

### Wniosek

**Trening na kilku instrumentach nie przyniósł tu spodziewanego efektu
regularyzacyjnego.** Nie potwierdza to obserwacji Zhanga i in., ale też jej nie
obala — różnice są zbyt małe wobec rozrzutu między ziarnami, żeby cokolwiek
rozstrzygać.

Możliwe wyjaśnienie, warte podania w pracy: Zhang i in. pracowali na
pięćdziesięciu kontraktach terminowych z różnych klas aktywów. Trzy instrumenty,
z których dwa są metalami szlachetnymi silnie ze sobą skorelowanymi, to znacznie
słabsza regularyzacja. Ropa wnosi rzeczywistą różnorodność, ale sama jedna może
nie wystarczyć.

### Wynik uboczny: potwierdzenie przeuczenia

Przy tym samym ziarnie pierwszy milion kroków przebiegu trzymilionowego jest
identyczny z przebiegiem milionowym. Dla **czterech ziaren na pięć najlepszy
model został znaleziony w tym pierwszym milionie** — dodatkowe dwa miliony kroków
nie dały nic lepszego. Poprawiło się wyłącznie ziarno 0.

Jest to niezależne potwierdzenie wyniku z `dlugosc_treningu.py`, tym razem
zmierzone już przy włączonym wyborze modelu na walidacji.

### Zastrzeżenie wspólne dla wszystkich liczb w tym rozdziale

Zbiór walidacyjny posłużył do **wyboru modelu**, więc każda z tych wartości jest
obciążona optymistycznie i **żadna nie jest oszacowaniem poza próbą**.
Porównania między wariantami pozostają sensowne, bo obciążenie jest w nich
takie samo, ale bezwzględne poziomy — nie. Bezstronną ocenę daje wyłącznie
walidacja krocząca albo zbiór testowy.

## 10. Jak uruchomić

    .venv/bin/python -m src.gold.download --instrument brent
    .venv/bin/python -m src.gold.download --instrument xagusd
    .venv/bin/python -m src.gold.przygotuj_dane --instrument brent
    .venv/bin/python -m src.gold.przygotuj_dane --instrument xagusd
    .venv/bin/python -m src.gold.trening_wielo
