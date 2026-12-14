# Badania porównawcze i wnioski

> ARCHIWUM SPRZED AUDYTU v2. Liczby i opisy poniżej nie są aktualnymi wynikami.
> Poprawiono m.in. chronologię nagród, wycenę otwartych pozycji i metryki.
> Aktualny punkt wejścia: [audyt](13_audyt_2026_09_17.md),
> [przewodnik po kodzie](14_przewodnik_po_kodzie_v2.md), `results/v2/raport/`.
> Nie przenosić wniosków liczbowych z tego pliku do pracy.

Odpowiada zadaniom 6 i 7 z karty. Kod: `src/gold/porownanie.py`.

Zbiór testowy (styczeń–sierpień 2026) został uruchomiony **raz**, po zamrożeniu
wszystkich parametrów: wariantu systemu (V3, wybranego na etapie 4), dziesięciu
wytrenowanych modeli i ustawień silnika. Po obejrzeniu tych liczb nie zmieniono
niczego.

---

## 1. Co porównujemy

Wszystko przechodzi przez **ten sam silnik symulacji**: te same ceny bid i ask,
ta sama wielkość pozycji liczona z ryzyka 1%, ten sam stop 4 ATR, ten sam filtr
sesji 9–19, to samo rozstrzyganie kolejności SL/TP danymi M5.

| podejście | opis |
|---|---|
| system V0–V3 | wskaźnikowy, V3 zamrożony jako wybrany |
| agent 5lat | PPO uczony na danych 2021–2024, mediana z pięciu ziaren |
| agent 15lat | PPO uczony na danych 2011–2024, mediana z pięciu ziaren |
| kup i trzymaj | pasywny benchmark |
| agent losowy | kontrola poprawności |

## 2. Wyniki na zbiorze testowym

| miara | V0 | V1 | V2 | **V3** | agent 5lat | **agent 15lat** | kup i trzymaj | losowy |
|---|---|---|---|---|---|---|---|---|
| zwrot całkowity [%] | −1,77 | +1,73 | +3,79 | **+5,51** | +9,58 | **+17,82** | +2,45 | −3,15 |
| CAGR [%] | −2,66 | +2,62 | +5,78 | +8,43 | +14,81 | **+28,09** | +3,71 | −4,72 |
| Sharpe | −0,199 | 0,267 | 0,545 | 1,056 | 0,973 | **1,898** | 0,249 | −0,480 |
| Calmar | −0,364 | 0,413 | 1,071 | 2,838 | 1,239 | **7,129** | 0,134 | −0,570 |
| maks. obsunięcie [%] | −7,31 | −6,34 | −5,40 | **−2,97** | −11,95 | −3,94 | **−27,69** | −8,27 |
| liczba transakcji | 39 | 38 | 36 | 17 | 67 | 54 | — | 28 |
| transakcji zyskownych [%] | 38,46 | 42,11 | 44,44 | **52,94** | 46,27 | 51,85 | — | 35,71 |
| oczekiwana wartość [R] | −0,0385 | +0,0526 | +0,1111 | **+0,3235** | +0,1443 | +0,3118 | — | −0,1071 |
| profit factor | 0,923 | 1,077 | 1,184 | 1,664 | 1,240 | 1,652 | — | 0,827 |

### Trzy rzeczy widoczne od razu

**Oba podejścia biją benchmark na miarach skorygowanych o ryzyko.** System V3
osiąga Sharpe 1,056, agent uczony na 15 latach 1,898, a „kup i trzymaj" zaledwie
0,249. Różnica w obsunięciu jest jeszcze wyraźniejsza: −2,97% i −3,94% wobec
**−27,69%** benchmarku.

**Ablacja utrzymuje się poza próbą.** Kolejność V0 < V1 < V2 < V3 zachowuje się
na danych, których system nigdy nie widział: zwrot rośnie z −1,77% do +5,51%,
a wartość oczekiwana z −0,0385 R do +0,3235 R. Filtry nie zostały więc dopasowane
do zbioru uczącego — działają tak, jak zaprojektowano.

**Kontrola działa.** Agent losowy traci 3,15%, czyli mniej więcej równowartość
kosztów. Gdyby wyszedł na zero lub na plus, cała reszta tabeli byłaby podejrzana.

## 3. Rok testowy nie był tym, czego się spodziewaliśmy

Na etapie planowania zakładaliśmy, że okres badawczy będzie skrajnie sprzyjał
pasywnemu „kup i trzymaj", bo złoto rosło. **Na zbiorze testowym stało się
odwrotnie.**

W 2026 roku złoto najpierw wzrosło o 27% do marca, po czym spadło poniżej punktu
wyjścia w lipcu i odbiło pod koniec okresu. Benchmark skończył na +2,45%
z maksymalnym obsunięciem −27,69%. Rok testowy okazał się zatem rynkiem
zmiennym i bez wyraźnego kierunku, czyli takim, w którym handel ze stop lossem
ma przewagę nad trzymaniem pozycji.

To odwrócenie warto w pracy opisać wprost: **wynik porównania w dużej mierze
zależy od tego, jaki akurat charakter miał okres testowy**, a nie wyłącznie od
jakości strategii. Przy okresie testowym w rodzaju lat 2023–2024 tabela
wyglądałaby zupełnie inaczej.

## 4. Wpływ długości okresu uczenia na agenta

To był powód, dla którego agent trenowany jest w dwóch wariantach.

**Zbiór walidacyjny (2025), pięć ziaren losowych:**

| wariant | najgorszy | mediana | najlepszy | rozrzut |
|---|---|---|---|---|
| 5 lat | −12,81% | +16,32% | +47,34% | **60,2 pkt proc.** |
| 15 lat | +9,80% | +17,73% | +20,78% | **11,0 pkt proc.** |

**Zbiór testowy (2026), pięć ziaren losowych:**

| wariant | najgorszy | mediana | najlepszy | rozrzut |
|---|---|---|---|---|
| 5 lat | −0,01% | +9,58% | +19,33% | 19,4 pkt proc. |
| 15 lat | +9,10% | +17,82% | +25,85% | 16,8 pkt proc. |

Wniosek jest bardziej subtelny, niż „więcej danych to lepiej". Mediana obu
wariantów na zbiorze walidacyjnym jest niemal identyczna (+16,3% i +17,7%).
Różni je natomiast **powtarzalność**: przy pięciu latach wynik pojedynczego
treningu waha się od straty 13% do zysku 47%, czyli jest w dużej mierze
loterią. Przy piętnastu latach wszystkie pięć przebiegów kończy się na plusie
w wąskim przedziale.

Na zbiorze testowym wariant piętnastoletni wypada lepiej również co do mediany
(+17,82% wobec +9,58%) i ani razu nie schodzi poniżej +9%.

**Dłuższy okres uczenia nie podnosi więc sufitu, tylko podnosi podłogę.**
Jest to argument merytoryczny za rozszerzeniem danych, mocniejszy niż samo
„agent widział więcej".

## 5. Decyzja, która się obroniła

Na etapie 4 odrzuciliśmy filtr „tylko pozycje długie", mimo że na zbiorze
uczącym poprawiał wartość oczekiwaną czterokrotnie (pozycje długie +0,181 R,
krótkie −0,099 R). Uzasadnienie brzmiało: w okresie, w którym złoto zdrożało
z 1500 do 2600 dolarów, pozycje długie wygrywają z samej konstrukcji, a nie
z jakości sygnału.

Na zbiorze testowym proporcje się odwróciły:

| podejście | pozycje długie [R] | pozycje krótkie [R] |
|---|---|---|
| system V3 | +0,111 | **+0,563** |
| agent 15lat | +0,250 | **+0,369** |
| agent 5lat | +0,042 | **+0,264** |

**Krótkie wypadły lepiej niż długie.** Filtr „tylko długie", gdyby go wprowadzić,
zaszkodziłby na zbiorze testowym — usunąłby właśnie te transakcje, które
zarobiły najwięcej.

Jest to konkretny, mierzalny dowód na to, że dyscyplina metodyczna przy doborze
filtrów nie jest formalnością. Warto go w pracy opisać, bo pokazuje mechanizm
przeuczenia na przykładzie, a nie w teorii.

## 6. Istotność statystyczna — i tu robi się poważnie

| | V0 | V1 | V2 | V3 | agent 5lat | agent 15lat | losowy |
|---|---|---|---|---|---|---|---|
| liczba transakcji | 39 | 38 | 36 | 17 | 67 | 54 | 28 |
| średni wynik [R] | −0,0385 | +0,0526 | +0,1111 | +0,3235 | +0,1443 | +0,3118 | −0,1071 |
| dolna granica [R] | −0,4231 | −0,3421 | −0,3056 | −0,2647 | −0,1542 | −0,0275 | −0,5536 |
| górna granica [R] | +0,3462 | +0,4474 | +0,5278 | +0,9118 | +0,4428 | +0,6359 | +0,3393 |
| **istotna** | nie | nie | nie | nie | nie | nie | nie |

**Żaden z wyników nie jest istotny statystycznie.** Każdy 95-procentowy przedział
ufności zawiera zero. Agent uczony na 15 latach jest najbliżej — jego dolna
granica wynosi −0,0275 R, czyli tuż poniżej progu — ale nadal go nie przekracza.

Test permutacyjny na różnicy między podejściami:

| porównanie | różnica | p |
|---|---|---|
| system V3 kontra agent 5lat | +0,1792 R | 0,598 |
| system V3 kontra agent 15lat | +0,0117 R | 0,859 |

**Nie da się wykazać, że którekolwiek podejście jest lepsze od drugiego.**

### Dlaczego to nie jest porażka badania

Przyczyna jest strukturalna. Wynik pojedynczej transakcji ma rozkład niemal
dwumodalny — albo −1 R, albo +1,5 R — więc jego odchylenie standardowe wynosi
około 1,25 R. Przy kilkudziesięciu transakcjach błąd standardowy średniej sięga
0,17 R i pochłania każdą realną przewagę.

Warto też porównać wartość oczekiwaną między zbiorami. System V3 osiągnął
**+0,047 R na zbiorze uczącym przy 413 transakcjach** i **+0,324 R na testowym
przy 17 transakcjach**. Siedmiokrotna różnica przy dwudziestokrotnie mniejszej
próbie to najpewniej nie nagła poprawa systemu, tylko szczęśliwy przebieg.
Uczciwe oszacowanie przewagi pochodzi ze zbioru uczącego, bo tam próba jest
największa — i wynosi ono około 0,05 R, czyli mniej więcej tyle, co koszty.

## 7. Ile wariantów przetestowano — rachunek uczciwości

Literatura o przeuczeniu backtestu (Bailey i in., Bailey i López de Prado) mówi
jednoznacznie: **wynik jest interpretowalny dopiero wtedy, gdy podamy liczbę
przetestowanych wariantów**. Bailey i in. pokazali, że na losowych danych
o zerowej średniej — czyli na czystym szumie — przeszukanie kombinacji zaledwie
czterech parametrów daje najlepszą strategię o wskaźniku Sharpe'a **1,59 w próbie
i −0,18 poza próbą**. Bez liczby prób nie da się odróżnić odkrycia od przypadku.

Poniżej pełny rachunek. Nie ma tu nic do ukrycia i właśnie o to chodzi.

### System wskaźnikowy

| co testowano | ile wariantów | gdzie |
|---|---|---|
| warianty filtrów V0–V3 na M15 | 4 | etap 4, punkt 3 |
| interwał × szerokość stopa (na V1) | 8 | etap 4, punkt 5 |
| warianty filtrów V0–V3 na H1, stop 4 ATR | 4 | etap 4, punkt 6 |
| **razem konfiguracji, z których wybierano** | **16** | |

Do tego sześć poziomów punktów swapowych, ale **nie liczymy ich jako prób**:
nie wybieraliśmy spośród nich najlepszego, tylko raportujemy wpływ każdego.
Jest to analiza wrażliwości, a nie przeszukiwanie.

Nie testowano natomiast **żadnych innych wartości parametrów wskaźników**:
MACD pozostał przy klasycznym 12/26/9, RSI przy 14 z progami 30/70, EMA przy 200,
stosunek zysku do ryzyka przy 1:1,5 z ustalenia promotora. Są to wartości
domyślne, przyjęte przed obejrzeniem jakichkolwiek wyników.

### Agent

| co testowano | ile wariantów |
|---|---|
| okres uczenia (5 i 15 lat) | 2 |
| ziarna losowe (raportowane wszystkie, nie najlepsze) | 5 na wariant |
| **hiperparametry PPO** | **0 — użyto wartości domyślnych Stable-Baselines3** |

Architektura sieci, współczynnik uczenia, czynnik dyskontowania i pozostałe
hiperparametry nie były w ogóle dobierane. Przestrzeń obserwacji, przestrzeń
akcji i funkcja nagrody zostały zaprojektowane raz i nie zmieniane po
obejrzeniu wyników.

### Jak to wpływa na interpretację

Szesnaście konfiguracji systemu to liczba, przy której — zgodnie z rachunkiem
zdeflowanego wskaźnika Sharpe'a — **próg istotności rośnie**, a nie maleje.
Nasze wyniki i tak nie były istotne przy zwykłym przedziale ufności, więc
uwzględnienie liczby prób może ten wniosek jedynie wzmocnić.

Warto to w pracy postawić wprost: **nie twierdzimy, że system działa**.
Twierdzimy, że po szesnastu sprawdzonych konfiguracjach i dziesięciu przebiegach
treningu najlepszy uzyskany wynik nadal nie daje się odróżnić od przypadku —
i że jest to informacja sama w sobie, zgodna z tym, co o handlu algorytmicznym
na pojedynczym instrumencie mówi literatura.

### Zgodność z literaturą

Nasz wynik zgadza się z tym, co raportują **Théate i Ernst**: ich agent osiągnął
średni wskaźnik Sharpe'a 0,404 wobec 0,369 dla „kup i trzymaj", a przewagę tę
autorzy sami określają jako minimalną i tłumaczą wzrostowym charakterem okresu
testowego. U nas relacja jest odwrotna co do skali (1,898 wobec 0,249), ale
z tego samego powodu — **rok testowy miał odwrotny charakter**, był zmienny
i bez kierunku, co sprzyja handlowi ze stop lossem zamiast trzymaniu pozycji.
Obie prace pokazują więc to samo zjawisko: wynik porównania zależy przede
wszystkim od charakteru okresu testowego.

Potwierdziła się też przewidywana w notatkach z literatury zależność dotycząca
kosztów. Théate i Ernst notują załamanie strategii aktywnej przy koszcie 0,2%
obracanej kwoty, Zhang i in. przy 25 punktach bazowych — obie liczby dotyczą
interwału dziennego. Na interwale 15-minutowym liczba transakcji jest o rząd
wielkości wyższa, więc **ten sam koszt jednostkowy daje wielokrotnie większy
koszt łączny** — i dokładnie to zmierzyliśmy: spread pochłaniał 0,09 R na
transakcję przy przewadze brutto 0,05 R.

## 8. Uzupełnienie: walidacja krocząca zmienia wniosek 5

Ograniczenie wymienione w punkcie 11 jako pierwsze — za mała próba poza próbą —
zostało zaatakowane wprost w rozszerzeniu opisanym w `09_walidacja_kroczaca.md`.
Zamiast jednego podziału wykonano osiem, przesuwając granicę rok po roku od 2019
do 2026, i sklejono transakcje ze wszystkich okien.

| | pojedynczy podział (2026) | walidacja krocząca (8 okien) |
|---|---|---|
| transakcji agenta | 54 | ~750 |
| średni wynik agenta [R] | +0,3118 | +0,083 do +0,133 |
| **istotna** | **nie** | **tak, dla 2 z 3 ziaren** |

Dwie rzeczy wynikają z tego zestawienia i obie trzeba w pracy napisać wprost.

**Przewaga agenta jest wykrywalna, gdy próba jest dość duża.** Przy około 750
transakcjach poza próbą przedział ufności dwóch z trzech przebiegów leży w całości
powyżej zera. Wniosek 5 z punktu 10 w brzmieniu „nie da się orzec" dotyczy więc pojedynczego
podziału, a nie metody jako takiej.

**Oszacowanie przewagi spadło ponad dwukrotnie.** Wynik +0,312 R z jednego okna
testowego okazał się mocno zawyżony wobec +0,083–0,133 R z ośmiu okien. Potwierdza
to podejrzenie z punktu 6: wysoka wartość oczekiwana na zbiorze testowym była
w dużej mierze szczęśliwym przebiegiem, a nie miarą jakości agenta.

Zastrzeżenia do tego wyniku — nieniezależność ziaren i korelacja transakcji
w obrębie okna — są wyliczone w punkcie 4.3 dokumentu `09_walidacja_kroczaca.md`.

**Punkty swapowe zostały zmierzone osobno** (tamże, punkt 4.4). Przy stawce
0,01% za dobę koszt wynosi około 0,030 R na transakcję, jednakowo dla systemu
i dla agenta — zależy bowiem od czasu trzymania pozycji, a nie od jakości
sygnałów. Przewaga agenta spada wtedy z +0,083–0,133 R do +0,054–0,104 R,
czyli traci mniej więcej jedną trzecią, a istotność statystyczną utrzymuje
już tylko jedno z trzech ziaren.

## 9. Ilustracje do pracy

Plan zadań wymienia cztery wykresy jako obowiązkowe w rozdziale z wynikami.
Wszystkie powstają automatycznie przy uruchomieniu `porownanie.py` i trafiają
do `results/figures/`.

| plik | co pokazuje | dlaczego wart miejsca w pracy |
|---|---|---|
| `porownanie_testowy.png` | krzywe kapitału na wspólnej osi | podstawowe porównanie przebiegu |
| `obsuniecia_testowy.png` | przebieg obsunięcia od szczytu | najmocniejsza ilustracja całej pracy |
| `rozklad_R_testowy.png` | rozkład wyników transakcji w R | wyjaśnia, skąd bierze się brak istotności |
| `walidacja_kroczaca.png` | wynik w każdym oknie osobno, z rozrzutem ziaren | pokazuje powtarzalność, nie pojedynczy wynik |

**Wykres obsunięcia** wart jest osobnego komentarza. Widać na nim, że „kup
i trzymaj" spędza większość roku 15–27% poniżej swojego szczytu, podczas gdy
system V3 i agent nie schodzą poniżej −3% do −4%. Tabela podaje tylko maksimum
obsunięcia; wykres pokazuje, jak długo trzeba było je znosić — a to jest miara,
po której inwestor realnie ocenia system.

**Rozkład wyników w jednostkach R** wyjaśnia obrazowo, dlaczego wykazanie
istotności jest w tej pracy tak trudne. Przy stałym stosunku zysku do ryzyka
rozkład jest niemal dwumodalny: skupisko przy −1 R (stop) i przy +1,5 R (cel),
prawie nic pomiędzy. Odchylenie standardowe wynosi stąd około 1,25 R niezależnie
od jakości strategii, a przewaga rzędu 0,1 R po prostu w tym szumie tonie.

Pojedyncze obserwacje poza tymi dwoma skupiskami to pozycje domknięte na koniec
okresu oceny, a nie na poziomie obronnym.

## 10. Wnioski

1. **Na zbiorze testowym oba podejścia przewyższają benchmark pasywny na miarach
   skorygowanych o ryzyko**, przede wszystkim dzięki wielokrotnie mniejszemu
   obsunięciu (−3% i −4% wobec −27,7%).

2. **Agent uczony na piętnastu latach wypada najlepiej** w każdej mierze
   skorygowanej o ryzyko: Sharpe 1,898, Calmar 7,129, zwrot +17,82%.

3. **Struktura filtrów systemu wskaźnikowego potwierdziła się poza próbą.**
   Kolejność V0 < V1 < V2 < V3 zachowuje się na danych testowych, co oznacza,
   że filtry nie były dopasowane do zbioru uczącego.

4. **Dłuższy okres uczenia podnosi powtarzalność, a nie sufit.** Mediana wyników
   obu wariantów agenta jest podobna, ale rozrzut między ziarnami spada
   z 60 do 11 punktów procentowych.

5. **Przy pojedynczym podziale chronologicznym żadna z przewag nie jest istotna
   statystycznie**, a różnica między systemem wskaźnikowym a agentem jest
   nieodróżnialna od przypadku (p = 0,86). Przyczyną jest liczba transakcji,
   a nie brak przewagi — patrz punkt 8 i `09_walidacja_kroczaca.md`.

6. **Wynik zależy od charakteru okresu testowego.** Rok 2026 okazał się rynkiem
   zmiennym bez wyraźnego kierunku, co sprzyja handlowi ze stop lossem. W okresie
   silnego trendu wzrostowego tabela wyglądałaby inaczej.

7. **Przy realistycznych punktach swapowych przewaga systemu wskaźnikowego znika**
   (próg opłacalności 0,012% za dobę wobec stawek brokerskich 0,01–0,03%).
   Po doliczeniu stawki 0,01% system potrzebowałby 2210 transakcji do wykazania
   istotności, czyli przy swoim tempie około dziewięćdziesięciu lat handlu.

8. **Przewaga agenta jako jedyna przeżywa doliczenie kosztu utrzymania pozycji
   przez noc**, ale traci przy tym około jednej trzeciej i utrzymuje istotność
   tylko dla jednego z trzech przebiegów treningu. Jest to najuczciwsze
   podsumowanie całej pracy: **agent nauczył się czegoś, czego system regułowy
   się nie nauczył, ale margines jest cieńszy niż rozrzut kosztów brokerskich.**

## 11. Ograniczenia badania

- **Za mała próba przy pojedynczym podziale.** Kilkadziesiąt transakcji na zbiorze
  testowym to za mało na wnioski istotne statystycznie. Ograniczenie to zostało
  częściowo usunięte walidacją kroczącą (punkt 8), która podniosła liczbę
  obserwacji poza próbą do około 750.
- **Jeden instrument, jeden okres.** Wszystkie wnioski dotyczą złota w latach
  2011–2026.
- **Krzywa kapitału obejmuje tylko wynik zrealizowany**, więc rzeczywiste
  obsunięcie w trakcie trwania pozycji bywa głębsze niż raportowane.
- **Prowizja i punkty swapowe nie są doliczane domyślnie** — ich wpływ pokazuje
  analiza wrażliwości.
- **Jedna architektura agenta i jeden algorytm.** Nie badano DQN ani innych
  przestrzeni obserwacji czy funkcji nagrody.

## 12. Kierunki dalszych prac

- ~~walidacja krocząca~~ — **wykonana**, opisana w `09_walidacja_kroczaca.md`;
- funkcja nagrody karząca za zmienność (różnicowy wskaźnik Sharpe'a);
- badanie na kilku instrumentach, żeby oddzielić wnioski o metodzie od wniosków
  o złocie;
- doliczenie punktów swapowych do modelu kosztów jako wartości domyślnej,
  po ustaleniu stawki z konkretnym brokerem.

## 13. Jak uruchomić

    .venv/bin/python -m src.gold.porownanie --walidacyjny   # próba na 2025
    .venv/bin/python -m src.gold.porownanie                 # zbiór testowy 2026

Zapisuje `porownanie_testowy.csv`, `istotnosc_testowy.csv`,
`rozrzut_ziaren_testowy.csv` oraz wykres `porownanie_testowy.png`.
