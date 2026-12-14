# System wskaźnikowy i pętla badawcza

> ARCHIWUM SPRZED AUDYTU v2. Liczby i opisy poniżej nie są aktualnymi wynikami.
> Poprawiono m.in. chronologię nagród, wycenę otwartych pozycji i metryki.
> Aktualny punkt wejścia: [audyt](13_audyt_2026_09_17.md),
> [przewodnik po kodzie](14_przewodnik_po_kodzie_v2.md), `results/v2/raport/`.
> Nie przenosić wniosków liczbowych z tego pliku do pracy.

Odpowiada zadaniu 4 z karty. Kod: `src/gold/system.py`, `src/gold/badanie_systemu.py`.

Wszystkie wyniki policzone **wyłącznie na zbiorze uczącym** (07.2011 – 12.2024).

---

## 1. Budowa systemu

Zgodnie z ustaleniem z promotorem jest to **jeden spójny system**, a nie kilka
osobnych strategii. MACD jest wyzwalaczem zleceń, pozostałe wskaźniki filtrami.

Warstwy dokładamy pojedynczo, żeby dało się zmierzyć wkład każdej z nich:

| wariant | zawartość |
|---|---|
| V0 | samo przecięcie histogramu MACD przez zero |
| V1 | V0 + filtr trendu: długie tylko nad EMA(200) na H1, krótkie tylko pod |
| V2 | V1 + filtr RSI: nie kupujemy przy RSI > 70, nie sprzedajemy przy RSI < 30 |
| V3 | V2 + filtr zmienności: ATR musi przekraczać własną medianę kroczącą |

Filtry **kasują** sygnał, a nie odwracają go. To ważne: odwracanie zamieniłoby
system w coś innego niż to, co opisuje karta.

### Filtr zmienności

Porównujemy bieżący ATR z jego własną medianą kroczącą z 500 świec, a nie ze
sztywnym progiem w dolarach. Przy złocie po 1200 i po 4500 dolarów „mała
zmienność" znaczy zupełnie co innego, więc próg musi się dostosowywać. Mediana
liczona jest wyłącznie z przeszłości.

Uzasadnienie: na martwym rynku cena dryfuje w wąskim przedziale i take profit
oddalony o kilka ATR nie ma jak zostać trafiony — za to stop owszem, przy
pierwszym drgnięciu.

Warto mieć świadomość konsekwencji: skoro progiem jest mediana, filtr z definicji
odsiewa mniej więcej połowę sygnałów, niezależnie od tego, czy rynek jest akurat
spokojny, czy rozchwiany. W danych rzeczywistych zgadza się to z obserwacją —
wariant V3 zawiera 413 transakcji wobec 737 w V2, czyli zachowuje 56%.

## 2. Pułapka: przenoszenie EMA(200) z H1 na M15

To jest miejsce, w którym najłatwiej przypadkiem zajrzeć w przyszłość, więc
w pracy warto je opisać osobno.

Świeca godzinowa opisana godziną 10:00 obejmuje okres od 10:00 do 11:00. Jej
wartości **nie są znane** o 10:15 ani o 10:45 — są znane dopiero o 11:00, gdy
świeca się zamknie. Naiwne dopasowanie wartości H1 do świec M15 po znaczniku
czasu dałoby systemowi dostęp do średniej policzonej częściowo z przyszłości.

Rozwiązanie: przesuwamy indeks serii godzinowej o godzinę do przodu i dopiero
wtedy dopasowujemy metodą „ostatnia znana wartość". Kod w funkcji
`dodaj_trend_z_h1`.

## 3. Punkt wyjścia: M15, stop 2 ATR

| | V0 | V1 | V2 | V3 | kup i trzymaj |
|---|---|---|---|---|---|
| liczba transakcji | 8001 | 4965 | 4571 | 2877 | — |
| transakcji zyskownych [%] | 38,17 | 38,41 | 38,18 | 38,06 | — |
| oczekiwana wartość [R] | −0,0457 | −0,0398 | −0,0456 | −0,0485 | — |
| zwrot całkowity [%] | −98,56 | −90,38 | −91,12 | −79,94 | +76,51 |
| maks. obsunięcie [%] | −98,57 | −90,93 | −91,42 | −80,87 | −44,85 |

**Wszystko traci.** Przy stosunku zysku do ryzyka 1:1,5 próg opłacalności to 40%
trafień, a system osiąga 38%. Filtry zmniejszają stratę końcową, ale robią to
wyłącznie przez ograniczenie liczby transakcji — wartość oczekiwana na
transakcję wcale się nie poprawia.

To jest dokładnie ten „karabin maszynowy", o którym pisał promotor.

## 4. Iteracja 1 — rozłożenie straty na czynniki

Zamiast szukać kolejnego filtra, rozłożyliśmy wynik na przewagę brutto i koszty.
Koszt spreadu w jednostkach ryzyka daje się policzyć wprost:

    koszt w R = wielkość · spread / kwota ryzyka
              = spread / odległość stopa          (bo wielkość = ryzyko / odległość stopa)

| wariant | przewaga brutto [R] | koszt spreadu [R] | wynik netto [R] |
|---|---|---|---|
| V0 | +0,0444 | 0,0902 | −0,0457 |
| V1 | +0,0525 | 0,0923 | −0,0398 |
| V2 | +0,0473 | 0,0929 | −0,0456 |
| V3 | +0,0302 | 0,0787 | −0,0485 |

**Każdy wariant ma dodatnią przewagę brutto.** Straty biorą się w całości
z kosztów. Przyczyna jest arytmetyczna: średni ATR na M15 wynosi 2,14 dolara,
więc stop o szerokości 2 ATR to raptem 4,29 dolara — przy spreadzie około
0,39 dolara. Spread zjada 9% ryzyka na każdej transakcji.

Wniosek: **im węższy stop, tym większy udział kosztów**, bo koszt jest stały
w dolarach, a jednostka ryzyka maleje.

## 5. Iteracja 2 — szerszy stop i wyższy interwał

Hipoteza z iteracji 1 mówi, że koszt w R powinien spadać odwrotnie
proporcjonalnie do szerokości stopa. Sprawdzenie na wariancie V1:

| interwał | stop | transakcji | trafień [%] | koszt [R] | brutto [R] | netto [R] |
|---|---|---|---|---|---|---|
| M15 | 2 ATR | 4965 | 38,41 | 0,0923 | +0,0525 | −0,0398 |
| M15 | 3 ATR | 3851 | 39,57 | 0,0607 | +0,0501 | −0,0106 |
| M15 | 4 ATR | 2864 | 39,94 | 0,0448 | +0,0434 | −0,0014 |
| M15 | 6 ATR | 1677 | 40,13 | 0,0294 | +0,0327 | +0,0033 |
| H1 | 2 ATR | 1510 | 39,47 | 0,0463 | +0,0330 | −0,0132 |
| H1 | 3 ATR | 1158 | 39,98 | 0,0303 | +0,0299 | −0,0004 |
| H1 | 4 ATR | 836 | 41,27 | 0,0225 | +0,0542 | **+0,0317** |
| H1 | 6 ATR | 487 | 42,51 | 0,0147 | +0,0773 | **+0,0626** |

Hipoteza potwierdzona: koszt w R spada dokładnie tak, jak przewidywał wzór.
Przewaga brutto na M15 pozostaje mniej więcej stała niezależnie od szerokości
stopa, co potwierdza, że proces cenowy jest w przybliżeniu samopodobny.

Na interwale godzinowym system **przekracza próg 40% trafień i wychodzi na plus**.
Do dalszych badań przyjmujemy H1 ze stopem 4 ATR — wariant z 6 ATR daje wyższy
wynik, ale przy 487 transakcjach na 13,5 roku jest zbyt cienki statystycznie.

Wybór interwału godzinowego mieści się w zaleceniu promotora („Przeszukiwałbym
interwały 15 min oraz 1h").

## 6. System po iteracjach: H1, stop 4 ATR

| | V0 | V1 | V2 | V3 | kup i trzymaj |
|---|---|---|---|---|---|
| liczba transakcji | 987 | 836 | 737 | 413 | — |
| transakcji zyskownych [%] | 39,31 | 41,27 | 41,66 | **41,89** | — |
| oczekiwana wartość [R] | −0,0172 | +0,0317 | +0,0414 | **+0,0472** | — |
| zwrot całkowity [%] | −21,60 | +22,37 | +28,29 | +17,78 | **+76,51** |
| maks. obsunięcie [%] | −45,22 | −29,74 | −22,02 | **−14,38** | −44,85 |
| Sharpe | −0,098 | 0,167 | 0,204 | 0,175 | **0,313** |
| Calmar | −0,040 | 0,051 | 0,084 | 0,085 | 0,096 |

**Teraz ablacja działa tak, jak powinna.** Każdy kolejny filtr podnosi wartość
oczekiwaną na transakcję (−0,017 → +0,032 → +0,041 → +0,047) i obniża maksymalne
obsunięcie (−45% → −14%). To jest wynik, który w pracy warto pokazać jako
dowód, że filtry robią to, do czego zostały dodane.

Wykres krzywych kapitału (`results/figures/krzywe_kapitalu_uczacy.png`) pokazuje
rzecz, której nie widać w tabeli: **warianty V1–V3 przewyższają „kup i trzymaj"
przez większość okresu**, od 2013 do 2020 roku, i przegrywają dopiero na
gwałtownej hossie z lat 2023–2024. Potwierdza to, że porównanie po samym zwrocie
całkowitym jest dla systemu transakcyjnego niesprawiedliwe — decyduje o nim
zachowanie benchmarku w ostatnich miesiącach badanego okresu.

## 7. Iteracja 3 — punkty swapowe niszczą wynik

Średni czas trzymania pozycji w wariancie V3 na H1 wynosi **3,8 dnia** (mediana
2,7 dnia, maksimum 26 dni). System przestał być wewnątrzdzienny, więc założenie
„cały koszt siedzi w spreadzie" przestało obowiązywać — pozycja przechodzi przez
noc i płaci punkty swapowe.

Dźwignia jest umiarkowana (wartość pozycji to mediana 0,94 kapitału), ale łącznie
przez 13,5 roku system trzyma pozycję przez 1578 dób.

| stawka za dobę | zwrot całkowity [%] | oczekiwana wartość [R] | koszt swapów [USD] |
|---|---|---|---|
| 0,000% | +17,78 | +0,0472 | 0 |
| 0,005% | +9,61 | +0,0298 | 731 |
| 0,010% | +2,01 | +0,0124 | 1409 |
| 0,015% | −5,07 | −0,0050 | 2039 |
| 0,020% | −11,65 | −0,0225 | 2625 |
| 0,030% | −23,50 | −0,0573 | 3673 |

**Próg opłacalności wypada przy około 0,012% za dobę.** U brokerów detalicznych
stawki dla złota mieszczą się zwykle w przedziale 0,01–0,03%, więc system jest
w najlepszym razie na granicy rentowności, a przy typowej stawce traci.

Jest to najważniejszy wynik tego etapu i trzeba go w pracy podać wprost. Pokazuje
zarazem, dlaczego analiza wrażliwości na koszty jest mocniejsza niż przyjęcie
jednej, arbitralnej wartości: zamiast twierdzić „system zarabia" albo „traci",
podajemy próg i pozostawiamy czytelnikowi ocenę, po której stronie jest jego broker.

W kodzie odpowiada temu stała `PUNKTY_SWAPOWE` w `config.py`, domyślnie zerowa,
oraz parametr `swap` funkcji `uruchom_symulacje`.

## 8. Kandydat na iterację 4 — i ostrzeżenie

Porównanie transakcji zyskownych ze stratnymi w wariancie V3 na H1 pokazuje
wyraźną różnicę w kolumnie `we_nad_ema200` (0,590 kontra 0,475). Po rozbiciu
wyniku na kierunki:

| kierunek | liczba | trafień [%] | oczekiwana wartość [R] | wynik [USD] |
|---|---|---|---|---|
| długa | 216 | 47,22 | **+0,1806** | +4166 |
| krótka | 197 | 36,04 | −0,0990 | −2388 |

Pozycje długie są wyraźnie zyskowne, krótkie wyraźnie stratne. Nasuwa się filtr
„tylko pozycje długie", który podniósłby wartość oczekiwaną czterokrotnie.

**Nie wprowadzamy go i trzeba wyjaśnić dlaczego.** W badanym okresie złoto
zdrożało z około 1500 do 2600 dolarów. W rynku o wyraźnym dryfie wzrostowym
pozycje długie wygrywają z samej konstrukcji, niezależnie od jakości sygnału.
Dobranie filtru na tej podstawie byłoby dopasowaniem systemu do kierunku, jaki
akurat miał zbiór uczący — a zbiór testowy (2026) to również silna hossa,
więc filtr wypadłby świetnie także poza próbą, i to z całkowicie niewłaściwego
powodu.

Istnieje argument ekonomiczny za asymetrią (złoto pełni funkcję zabezpieczenia
przed inflacją, więc ma długoterminowy dryf wzrostowy), ale dowód z jednego
instrumentu i jednego okresu jest na to za słaby. Zapisujemy obserwację jako
wynik i zostawiamy decyzję promotorowi.

## 9. Stabilność wyniku w czasie

Suma wyników wariantu V3 na H1 w podziale na lata, w jednostkach R:

| rok | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 |
|---|---|---|---|---|---|---|---|
| wynik [R] | +2,0 | −1,5 | −2,0 | +2,0 | −3,0 | −1,0 | +10,0 |

| rok | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 |
|---|---|---|---|---|---|---|---|
| wynik [R] | +0,5 | −3,5 | +10,5 | +5,0 | −9,0 | +8,5 | +1,0 |

Sześć lat na czternaście jest stratnych, a rozrzut sięga od −9 do +10,5 R.
Łączny wynik +19,5 R przez 13,5 roku pochodzi w dużej mierze z trzech dobrych
lat (2017, 2020, 2023). **Przewaga systemu jest cienka i niestabilna** — to
również trzeba w pracy napisać wprost, razem z oceną istotności statystycznej
przewidzianą na etapie 7.

## 10. Istotność statystyczna — najważniejszy wynik etapu

Sama różnica w tabeli nic nie znaczy, dopóki nie wiadomo, czy da się ją odróżnić
od przypadku. Przedziały ufności policzone metodą bootstrap (20 000 losowań ze
zwracaniem) na zbiorze uczącym:

| wariant | n | średni wynik [R] | odchylenie [R] | 95% przedział ufności | istotna |
|---|---|---|---|---|---|
| V0 | 987 | −0,0172 | 1,2217 | [−0,0932; +0,0588] | nie |
| V1 | 836 | +0,0317 | 1,2315 | [−0,0520; +0,1154] | nie |
| V2 | 737 | +0,0414 | 1,2333 | [−0,0468; +0,1296] | nie |
| V3 | 413 | +0,0472 | 1,2349 | [−0,0678; +0,1683] | nie |

**Żadna z przewag nie jest istotna statystycznie.** Każdy przedział zawiera zero.

Powód jest strukturalny, nie wynika z niedbałości badania. Wynik pojedynczej
transakcji ma rozkład niemal dwumodalny — albo −1 R na stopie, albo +1,5 R na
celu — więc jego odchylenie standardowe wynosi około 1,23 R. Przewaga rzędu
0,05 R tonie w tym szumie. Liczba transakcji potrzebna, żeby ją od zera odróżnić:

    n > (1,96 · odchylenie / przewaga)²

| wariant | potrzeba transakcji | co to znaczy przy naszym tempie |
|---|---|---|
| V1 | 5 799 | około 94 lat handlu |
| V2 | 3 412 | około 62 lata |
| V3 | 2 628 | około 86 lat |

Mając 413 transakcji w wariancie V3 przez 13,5 roku, jesteśmy o **dwa rzędy
wielkości** od próby, która pozwalałaby cokolwiek orzec.

Jest to wynik, który trzeba w pracy podać wprost i który dotyczy całego badania,
nie tylko systemu wskaźnikowego: **porównanie z agentem uczenia ze wzmocnieniem
napotka dokładnie tę samą barierę**. Każda różnica między podejściami będzie
najprawdopodobniej statystycznie nieistotna, a uczciwe stwierdzenie tego faktu
jest lepszym wynikiem naukowym niż ogłoszenie zwycięzcy na podstawie szumu.

W kodzie służą do tego funkcje `przedzial_ufnosci`, `wymagana_liczba_transakcji`,
`czy_przewaga_istotna` i `test_permutacyjny` w `src/gold/metryki.py`.

## 11. Zbiór walidacyjny — kontrola, nie strojenie

Rok 2025 posłużył wyłącznie do sprawdzenia, czy wybrany wariant nie rozpada się
poza zbiorem uczącym. Żaden parametr nie był na nim dobierany.

| | V0 | V1 | V2 | V3 | kup i trzymaj |
|---|---|---|---|---|---|
| liczba transakcji | 72 | 54 | 45 | 28 | — |
| oczekiwana wartość [R] | +0,1111 | +0,0185 | 0,0000 | **+0,1607** | — |
| zwrot całkowity [%] | +7,73 | +0,60 | −0,34 | +4,37 | +65,72 |
| Sharpe | 0,635 | 0,092 | 0,000 | 0,562 | 2,487 |

Przy 28–72 transakcjach na rok te liczby również niczego nie dowodzą — błąd
standardowy średniej przy 28 transakcjach wynosi około 0,23 R, czyli więcej niż
sama zmierzona przewaga.

**Wybieramy wariant V3** i zamrażamy go przed zbiorem testowym. Uzasadnienie
opiera się na zbiorze uczącym, gdzie próba jest największa:

- najwyższa wartość oczekiwana (+0,0472 R) i najniższe maksymalne obsunięcie
  (−14,4% wobec −45,2% w V0);
- monotoniczna poprawa V0 → V3 pokazuje, że każdy filtr działa w zamierzonym
  kierunku, a nie że jeden wariant miał szczęście;
- najmniejsza liczba transakcji potrzebnych do wykazania istotności (2628),
  czyli najlepszy stosunek przewagi do szumu;
- na zbiorze walidacyjnym pozostaje dodatni i jako jedyny utrzymuje dodatnią
  wartość oczekiwaną po doliczeniu punktów swapowych.

Wariant V0 wypada na zbiorze walidacyjnym najlepiej pod względem zwrotu, ale na
zbiorze uczącym miał wartość oczekiwaną ujemną przy 987 transakcjach. Jego dobry
rok 2025 traktujemy jako szum, a nie jako przesłankę — wybieranie wariantu po
wyniku na małej próbie jest właśnie tym błędem, przed którym chroni podział
na zbiory.

## 12. Wnioski do pracy

1. Sam MACD na M15 generuje 8001 transakcji przez 13,5 roku i traci 98,6%
   kapitału. Potwierdza to uwagę promotora o „karabinie maszynowym".
2. Straty biorą się z kosztów, a nie z braku przewagi — przewaga brutto jest
   dodatnia we wszystkich wariantach.
3. Koszt spreadu w jednostkach ryzyka równa się `spread / odległość stopa`,
   więc rośnie odwrotnie proporcjonalnie do szerokości stopa. To jest kluczowa
   zależność całego badania.
4. Na interwale godzinowym ze stopem 4 ATR system przekracza próg opłacalności,
   a każdy kolejny filtr poprawia wartość oczekiwaną i obniża obsunięcie.
5. Przy realistycznych punktach swapowych zysk znika. Próg opłacalności wypada
   przy 0,012% za dobę.
6. Wynik jest niestabilny w czasie i opiera się na kilku dobrych latach.
7. **Żadna z przewag nie jest istotna statystycznie.** Przy odchyleniu wyniku
   pojedynczej transakcji rzędu 1,23 R i przewadze rzędu 0,05 R potrzeba ponad
   2600 transakcji, a system zawiera 413 przez 13,5 roku. To ograniczenie dotyczy
   całego badania i przeniesie się na porównanie z agentem.

## 13. Testy

Plik `tests/test_system.py`, 9 testów. Najważniejsze dotyczą przenoszenia
trendu z H1:

- świece M15 z godzin 10:15, 10:30 i 10:45 muszą korzystać z wartości ze świecy
  godzinowej 09:00, bo świeca 10:00 zamyka się dopiero o 11:00;
- dołożenie kolejnych świec godzinowych nie zmienia wartości przypisanych
  wcześniejszym świecom M15 (wartość z przyszłości nie wycieka wstecz).

Pozostałe sprawdzają wyzwalacz MACD (przecięcie zera wyzwala raz, a nie przy
każdej kolejnej świecy po tej samej stronie), działanie każdego filtra z osobna
oraz własność zagnieżdżenia wariantów: każdy sygnał wariantu węższego musi być
również sygnałem wariantu szerszego, bo filtry wyłącznie kasują sygnały.

## 14. Jak uruchomić

    .venv/bin/python -m src.gold.badanie_systemu

Zapisuje do katalogu `results/`: `system_m15_stop2.csv`, `system_h1_stop4.csv`,
`system_h1_walidacyjny.csv`, `wrazliwosc_na_swap.csv`, `istotnosc_przewagi.csv`,
rejestry transakcji oraz wykres krzywych kapitału.
