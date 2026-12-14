# Wskaźniki analizy technicznej

> ARCHIWUM SPRZED AUDYTU v2. Liczby i opisy poniżej nie są aktualnymi wynikami.
> Poprawiono m.in. chronologię nagród, wycenę otwartych pozycji i metryki.
> Aktualny punkt wejścia: [audyt](13_audyt_2026_09_17.md),
> [przewodnik po kodzie](14_przewodnik_po_kodzie_v2.md), `results/v2/raport/`.
> Nie przenosić wniosków liczbowych z tego pliku do pracy.

Odpowiada części zadania 4 z karty. Kod: `src/gold/indicators.py`,
testy: `tests/test_indicators.py`.

---

## 1. Dlaczego liczone od zera, a nie z biblioteki

Wskaźniki są zaimplementowane samodzielnie, mimo że istnieją gotowe biblioteki
(`pandas-ta`, TA-Lib). Powody są dwa i oba warto podać w pracy.

**Praca musi zawierać wzory.** Opisanie wskaźnika, którego się nie policzyło,
grozi tym, że opis rozjedzie się z tym, co faktycznie liczy kod.

**Biblioteki różnią się definicjami.** Największa rozbieżność dotyczy RSI i ATR:
jedne implementacje wygładzają zwykłą średnią kroczącą, inne metodą Wildera
(z innym współczynnikiem). Wyniki różnią się na tyle, że przy porównywaniu
wariantów systemu nie dałoby się odróżnić wpływu zmiany parametru od wpływu
zmiany biblioteki.

Samodzielna implementacja z testami usuwa tę niejednoznaczność.

## 2. EMA — wykładnicza średnia krocząca

Średnia, w której waga obserwacji maleje wykładniczo wraz z jej wiekiem.
Reaguje szybciej niż zwykła średnia arytmetyczna, bo nowa cena od razu wpływa
na wynik zamiast czekać na wypadnięcie starej z okna.

Wzór rekurencyjny:

    EMA_t = α · P_t + (1 − α) · EMA_{t−1}

gdzie:

    α = 2 / (N + 1)

a `N` to długość okresu. Pierwszą wartość przyjmujemy równą pierwszej cenie.
Wartości dla pierwszych `N − 1` świec zostają puste — liczenie średniej z okresu
200 na podstawie trzech świec byłoby wartością bez sensu, a wpuszczone do systemu
generowałoby sygnały w pierwszych dniach zbioru.

W kodzie odpowiada temu `adjust=False` (zwykła rekurencja, tak liczą to platformy
handlowe) oraz `min_periods=N`.

**Zastosowanie w systemie:** EMA(200) na interwale godzinowym jako filtr trendu —
pozycje długie dopuszczamy powyżej niej, krótkie poniżej. Jest to jeden z filtrów,
o których pisał promotor: mają odsiewać sygnały wbrew głównemu kierunkowi rynku.

## 3. MACD — wyzwalacz zleceń

Zgodnie z ustaleniem z promotorem MACD jest **wyzwalaczem zleceń**, a pozostałe
wskaźniki pełnią rolę filtrów.

    linia MACD    = EMA_12(P) − EMA_26(P)
    linia sygnału = EMA_9(linia MACD)
    histogram     = linia MACD − linia sygnału

Interpretacja: linia MACD mierzy, o ile szybka średnia wyprzedza wolną, czyli jak
bardzo ruch przyspiesza. Linia sygnału to jej wygładzenie. Przecięcie histogramu
przez zero oznacza, że linia MACD przecięła linię sygnału — i to jest klasyczny
moment wejścia.

Parametry 12/26/9 są wartościami domyślnymi, powszechnie stosowanymi i przyjętymi
tu jako punkt wyjścia. Ich ewentualny dobór odbywa się na zbiorze uczącym.

## 4. RSI — wskaźnik siły względnej

Porównuje średni wzrost do średniej straty z ostatnich `N` świec.

    zmiana_t   = P_t − P_{t−1}
    wzrost_t   = max(zmiana_t, 0)
    strata_t   = max(−zmiana_t, 0)

    śr. wzrost_t = α · wzrost_t + (1 − α) · śr. wzrost_{t−1}
    śr. strata_t = α · strata_t + (1 − α) · śr. strata_{t−1}

    RS_t  = śr. wzrost_t / śr. strata_t
    RSI_t = 100 − 100 / (1 + RS_t)

**gdzie α = 1 / N, a nie 2 / (N + 1)** — to jest właśnie wygładzanie Wildera,
wolniejsze niż zwykła EMA. Trzymamy się oryginalnej definicji Wildera, bo tak
liczy to większość platform handlowych i tak wygląda RSI, który widzi handlujący.

Przypadek brzegowy: gdy w oknie nie było ani jednej straty, `śr. strata` wynosi
zero i wzór dzieli przez zero. Z definicji RSI wynosi wtedy 100 i tak to
obsługujemy.

Umownie okolice 30 oznaczają wyprzedanie, a 70 wykupienie. W naszym systemie RSI
nie jest wyzwalaczem, tylko filtrem — ma nie dopuszczać do wejścia w kierunku
przeciwnym niż wskazuje skrajne wychylenie.

## 5. ATR — średni zakres rzeczywisty

Miara zmienności. Najpierw zakres rzeczywisty pojedynczej świecy:

    TR_t = max( H_t − L_t ,  |H_t − C_{t−1}| ,  |L_t − C_{t−1}| )

Sama różnica maksimum i minimum nie wystarcza, bo rynek potrafi otworzyć się
z luką daleko od poprzedniego zamknięcia — wtedy rzeczywisty ruch ceny jest
większy, niż wynika z samej świecy. Dwa dodatkowe człony wzoru tę lukę obejmują.

Następnie wygładzenie metodą Wildera (α = 1/N):

    ATR_t = α · TR_t + (1 − α) · ATR_{t−1}

**Zastosowanie:** ATR wyznacza odległość stop lossa i przez to wielkość pozycji.
Sztywny stop, na przykład 5 dolarów od wejścia, miałby zupełnie inne znaczenie
przy złocie po 1200 dolarów niż po 4500 — w pierwszym przypadku byłby sensowny,
w drugim zostałby zabrany przez zwykły szum. Stop wyrażony w jednostkach ATR
skaluje się z rynkiem automatycznie.

## 6. Brak zaglądania w przyszłość

Wszystkie wskaźniki liczone są wyłącznie z danych do bieżącej świecy włącznie.
Brzmi to oczywisto, ale jest to najczęstszy cichy błąd w tego typu pracach:
normalizacja policzona na całym zbiorze, wskaźnik wyśrodkowany, przesunięcie
w złą stronę. Efektem są wyniki niemożliwe do powtórzenia w rzeczywistym handlu,
a objawem — po prostu ładna krzywa kapitału, której nic nie podważa.

Testujemy to wprost. Każdy wskaźnik liczymy dwukrotnie: raz na 600 świecach, raz
na pierwszych 400. Pierwsze 400 wartości musi wyjść identycznie. Jeśli się różni,
to znaczy, że wskaźnik podglądał przyszłość.

## 7. Testy

Plik `tests/test_indicators.py`, 12 testów:

- EMA porównana z ręcznie rozwiniętą rekurencją;
- histogram MACD równy różnicy linii;
- RSI równy 100 przy samych wzrostach i 0 przy samych spadkach;
- RSI nigdy nie wychodzi poza przedział [0, 100] na 500 losowych świecach;
- zakres rzeczywisty uwzględnia lukę cenową (liczy od poprzedniego zamknięcia,
  a nie od minimum świecy);
- ATR dodatni i o mniejszym rozrzucie niż surowy zakres rzeczywisty;
- brak zaglądania w przyszłość, osobno dla EMA(200), linii MACD, histogramu,
  RSI i ATR.
