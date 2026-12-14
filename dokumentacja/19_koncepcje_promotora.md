# Rozszerzenie z listopada 2026: algorytm SMA/MACD, agent nakarmiony i hybryda

Materiał do nowego rozdziału pracy (rozdział 7). Odpowiada propozycjom promotora
ze spotkania w listopadzie 2026 (koncepcje 1–3). Wybrano
**koncepcję 1 jako trzon i koncepcję 3 jako dodatek**.

Kod: `src/gold/interwaly.py`, `dane_koncepcji.py`, `pobierz_nowe.py`,
`koncepcje.py`, `srodowisko_koncepcji.py`, `badanie_koncepcji.py`,
`wykres_dukascopy.py`, `wykresy_koncepcji.py`. Testy: `tests/test_koncepcje.py`.
Wyniki: `results/koncepcje_20261114/`.

---

## 1. Założenia od promotora i jak je odczytano

Kierunek wyznaczają średnie MA(20) i MA(200), zlecenia otwiera MACD z linią
sygnału, interwał bazowy to wykres dzienny (1D).

| Fragment | Przyjęta interpretacja | Druga możliwość (liczona pomocniczo) |
|---|---|---|
| MA(20), MA(200) | zwykłe średnie arytmetyczne (SMA) z zamknięć | — |
| kierunek | SMA(20) > SMA(200) na D1 → tylko kupno; odwrotnie → tylko sprzedaż | — |
| „MACD + samo signal” | przecięcie linii MACD z linią sygnału, bez filtrów RSI i ATR | przecięcie zera przez samą linię sygnału |
| TF: 1D | kierunek z D1; zlecenia otwiera MACD na H1 (A-H1) | wszystko na D1 (A-D1) |
| „nakarmiony agent” | agent PPO, którego obserwacja zawiera cechy i sygnały algorytmu | dotychczasowy PPO (zostaje jako kontrola „nienakarmiona”) |
| „koniunkcja” | koniunkcja w sensie logicznym (SJP PWN: zdanie złożone spójnikiem „i”, prawdziwe, gdy prawdziwe są wszystkie składowe) — jednoczesne spełnienie warunków na D1, H4, H1 i M15 | — |

Ważna tożsamość: histogram MACD to różnica linii MACD i sygnału, więc
„przecięcie MACD z sygnałem” to dokładnie „histogram przecina zero” — ten sam
wyzwalacz co w V0–V3. Zmienia się wyłącznie filtr kierunku.

Dlaczego głównym wariantem jest A-H1, a nie A-D1? Na D1 przecięć MACD zgodnych
z trendem było w latach 2011–2024 tylko 126 (ok. 9 rocznie). W 10 tygodniach
nowych danych byłyby to 1–2 sygnały, a agent zatwierdzający sygnały nie miałby
się na czym uczyć. Promotor sam wskazał wyzwalacz „1H oraz 15 min” w koncepcji 3.
A-D1 jest liczony i raportowany jako wariant dosłowny.

## 2. Świece D1 i H4 — gdzie kończy się dzień na rynku złota

Doba handlowa złota spot kończy się o **17:00 czasu nowojorskiego** (przerwa
17:00–18:00). Cięcie o północy UTC dawałoby co niedzielę kilkugodzinną
„świeczkę” liczoną w SMA(20) jak pełny dzień.

- Kluczem świecy jest data na zegarze nowojorskim przesuniętym o +7 h
  (17:00 → północ). Zmiana czasu w USA wypada w niedzielę o 2:00, przy
  zamkniętym rynku, więc zegar ścienny jest jednoznaczny.
- H4 liczone od tej samej granicy: 17, 21, 1, 5, 9, 13 czasu NY.
- W latach 2011–2012 źródło ma notowania po piątkowym zamknięciu i w niedzielne
  popołudnie. Tworzyły 170 „świec weekendowych” (mediana 13 notowań M5).
  Doklejamy je do poniedziałku, jak robią to brokerzy.
- Świece z mniej niż 36 notowaniami M5 (3 godziny; dla H4: 6 notowań) doklejamy
  do następnej świecy. Po tych regułach: **3969 świec D1**, 257–260 na pełny rok,
  zamknięcie zawsze o 17:00 NY; **23 751 świec H4**.

Kontrola z zewnętrznym źródłem (zalecenie doradcy): świece dzienne pobrane
wprost z Dukascopy (`INTERVAL_DAY_1`) dzielą dobę o północy UTC i zawierają
niedzielne świece o zakresie kilku dolarów (9.03 i 16.03.2025). Piątkowe
zamknięcia są identyczne z naszymi (2909,355 i 2983,795 bid, 7.03 i 14.03.2025),
maksima dni roboczych w większości też. Dane te same, różni się tylko granica doby.

Wartość świecy wyższego interwału trafia do niższego dopiero od chwili jej
zamknięcia (kolumna `koniec`, `np.searchsorted(..., side="right")`). Test:
świeca H1 kończąca się o 20:00 UTC latem widzi poprzedni dzień, kończąca się
o 21:00 UTC — już bieżący.

## 3. Dane

- Zamrożone M5 07.2011–08.2026: 1 083 695 świec, bez zmian.
- **Nowe M5 01.09–13.11.2026: 14 850 świec** (Dukascopy, bid i ask osobno),
  w osobnym katalogu `data/raw/m5_chunks_nowe`. Pobrane przed jakąkolwiek oceną.
- Rozszerzony zbiór w `data/processed_koncepcje`. Kontrola: M5, M15 i H1
  z okresu zamrożonego są **bit w bit identyczne** z plikami w `data/processed`
  (1 083 695, 362 061 i 91 041 świec). Stare cechy agenta PPO też są identyczne
  (test `test_stare_cechy_na_rozszerzonych_danych_sa_identyczne`), więc stary
  agent i V3 dają się ocenić na nowych danych bez żadnej zmiany.

## 4. Ramiona badania

Ustalone **z góry**, przed obejrzeniem wyników (zapisane w protokole zamrożenia):

| Ramię | Rola | Opis |
|---|---|---|
| **A-H1** | główne | kierunek SMA20/SMA200 z D1, wyzwalacz MACD H1, stop 4 ATR(H1), RR 1:1,5 |
| **N** | główne | PPO, obserwacja = dotychczasowe cechy + 14 cech algorytmu |
| **N+A** | główne | N z maską: wolno otworzyć pozycję tylko przy sygnale A-H1 i tylko w jego kierunku |
| A-D1 | dodatkowe | wariant dosłowny „TF 1D”, stop 2 ATR(D1) („2N” z reguł Żółwi) |
| K-H1, K-M15 | dodatkowe (koncepcja 3) | pełna zgodność stanów D1 = H4 = H1 = M15, wyzwalacz H1 albo M15 |
| N+A kierunek | dodatkowe | maska tylko kierunku D1, moment wejścia wybiera agent |
| N z maską tylko w ocenie | ablacja | agent N uczony bez maski, oceniany z maską A-H1 |
| N+A na sygnałach K-H1 | koncepcja 3 z agentem | agent N+A zatwierdza tylko sygnały pełnej zgodności |
| PPO bez nakarmienia | kontrola | dotychczasowe modele `finalny_prosta_0..9` |
| trend D1 | kontrola maski kierunku | wejście zawsze w kierunku D1, gdy brak pozycji |
| V3, kup i trzymaj | odniesienie | jak w dotychczasowej pracy |

Stan interwału (koncepcja 3): **byczy**, gdy SMA(20) > SMA(200) i MACD > sygnał;
**niedźwiedzi**, gdy obie nierówności są odwrotne; inaczej brak zgody.
K-H1: przecięcie MACD na H1 w kierunku trendu H1, a D1, H4 i M15 (ostatnia
zamknięta M15) w zgodnym stanie. K-M15: przecięcie na M15, a D1, H4 i H1
w zgodnym stanie; stop 4 ATR(H1), żeby ryzyko na transakcję było porównywalne.

### Agent nakarmiony — 14 nowych cech

`d1_sma`, `d1_cena_sma20`, `d1_cena_sma200`, `d1_hist`, `d1_macd` (w ATR(D1)),
`h4_sma`, `h4_hist` (w ATR(H4)), `h1_sma` (w ATR(H1)), stany `stan_d1`,
`stan_h4`, `stan_m15`, `kierunek_d1` oraz gotowe sygnały `sygnal_A` i `sygnal_K`.
Wszystkie bezwymiarowe, normalizowane statystykami wyłącznie z części uczącej.

**N i N+A mają identyczną obserwację** (test `test_nakarmiony_agent_i_hybryda_widza_to_samo`).
Jedyną różnicą jest maska, więc różnica wyników mierzy wkład samej maski.

### Maska

Akcja „kup” albo „sprzedaj” niezgodna z maską zamienia się w „nic nie rób”,
w treningu i w ocenie. Maskę czytamy ze świecy i−1, tej samej, którą widzi agent.
Nie użyto MaskablePPO, żeby jedyną zmianą względem dotychczasowego PPO były
cechy i maska.

**Test integracyjny:** polityka „zawsze akceptuj” pod maską odtwarza transakcje
A-H1 co do jednej (54 w 2025, 116 w latach 2023–2024). Hybryda otwiera pozycje
**wyłącznie na sygnałach A-H1**, ale nie jest to ściśle podzbiór transakcji
algorytmu: po odrzuceniu sygnału agent może przyjąć późniejszy, który algorytm
pominął, bo miał wtedy otwartą pozycję (uwaga doradcy, 14.11). Maska działa
tylko przy braku pozycji. W literaturze takie podejście nazywa się
meta-etykietowaniem (López de Prado).

### Kontrola losowa

Każdy sygnał A-H1 zostaje zachowany z prawdopodobieństwem p, reszta odrzucona.
p kalibrowane **bisekcją** (8 kroków po 40 losowań), tak by średnia liczba
transakcji losowego filtra równała się liczbie transakcji agenta. Prosty iloraz
„transakcje agenta / transakcje algorytmu” zawyżałby p z powodu opisanego wyżej
(losowy filtr z takim p zawierałby więcej transakcji niż agent).
Potem 1000 losowań i kwantyl zwrotu agenta w ich rozkładzie. Tylko scenariusz bazowy.

### Trening

3 rodziny (N, N+A, N+A kierunek) × 10 ziaren × 1 mln kroków. Uczenie
07.2011–12.2024, epizody po 2000 świec H1, nagroda prosta, domyślne
hiperparametry Stable-Baselines3 — wszystko jak w głównym badaniu PPO.
Co 50 tys. kroków ocena na walidacji 2025; zostaje punkt o najwyższym dziennym
Sharpe (21 punktów). Rok 2026 nie bierze udziału w wyborze.

## 5. Okresy oceny i zamrożenie

| Okres | Zakres | Status |
|---|---|---|
| rozwój | 07.2011–12.2024 | tylko algorytmy; dla agentów to zbiór uczący |
| walidacja | 2025 | wybór punktu kontrolnego agentów |
| rekonstrukcja | 01–08.2026 | oglądany wcześniej, a nowe decyzje zapadły po jego obejrzeniu — **podwójnie skażony** |
| **nowe dane** | 01.09–13.11.2026 | **pierwsza i jedyna ocena**, po zamrożeniu |

Przed oceną zapisano `protokol_zamrozenia.json`: SHA-256 kodu obliczeń, danych,
30 nowych i 10 starych modeli, listę ramion głównych, miary i scenariusz kosztów.
Etap oceny odmawia działania, jeśli cokolwiek różni się od protokołu.

Uczciwe zastrzeżenia do nowych danych:
- to około 10 tygodni, czyli kilkanaście transakcji na ramię — kontrola
  prospektywna, a nie test rozstrzygający;
- dane pobrano przed zapisaniem protokołu (ale przed jakąkolwiek oceną);
- ogólny kierunek cen złota w tym okresie mógł być znany z mediów.

## 6. Wyniki części rozwojowej (07.2011–12.2024)

| Algorytm | Zwrot [%] | Sharpe | MDD [%] | Transakcje | Trafień [%] | E[R] | Czas w rynku [%] |
|---|---:|---:|---:|---:|---:|---:|---:|
| A-H1 | −0,49 | 0,041 | −36,10 | 720 | 40,28 | 0,007 | 48,2 |
| A-D1 | −5,50 | −0,132 | −11,61 | 90 | 37,78 | −0,056 | 33,3 |
| K-H1 | 6,71 | 0,154 | −9,75 | 122 | 42,62 | 0,061 | 7,7 |
| K-M15 | 24,40 | 0,480 | −7,67 | 117 | 47,86 | 0,195 | 5,6 |
| V3 | 21,77 | 0,251 | −14,96 | 407 | 42,26 | 0,056 | 31,6 |
| trend D1 | −23,97 | −0,125 | −47,85 | 1137 | 39,40 | −0,017 | 89,2 |
| A-H1, zero sygnału | 42,00 | 0,456 | −14,31 | 325 | 44,62 | 0,116 | 19,9 |
| A-D1, zero sygnału | −4,95 | −0,229 | −8,79 | 28 | 32,14 | −0,175 | 11,1 |
| A-D1, stop 1,5 ATR | −2,28 | −0,035 | −12,99 | 109 | 39,45 | −0,014 | 24,2 |
| A-D1, stop 3 ATR | −0,36 | 0,002 | −7,93 | 63 | 39,68 | 0,002 | 53,5 |
| kup i trzymaj | 74,76 | 0,344 | −44,85 | — | — | — | — |

Liczby sygnałów (cały okres / wykonalnych w godzinach 9–19): A-H1 2896 / 1421,
K-H1 265 / 159, K-M15 443 / 180, A-D1 126 / 126.

Obserwacje:
- Sam filtr kierunku z D1 nie wystarczył: A-H1 zakończył okres na zero
  z obsunięciem −36%. Próg opłacalności przy RR 1:1,5 to 40% trafień,
  a A-H1 trafiał w 40,3%.
- Koncepcja 3 zachowała się tak, jak przewidywał promotor: mało sygnałów
  (ok. 9 transakcji rocznie), krótki czas w rynku i wyższy wynik na transakcję.
  K-M15: 47,9% trafień i 0,19R na transakcję. Słowa „niezwykle dochodowe”
  dane jednak nie potwierdzają: przez 13,5 roku K-M15 zarobił 24%, czyli 1,6%
  rocznie, a K-H1 0,5% rocznie.
- Wariant „zero sygnału” wypadł lepiej niż główny, ale **nie zmieniono na tej
  podstawie ramienia głównego** — wybór zapadł wcześniej i zmiana po obejrzeniu
  wyników byłaby dopasowaniem do danych.
- Wariant dzienny był stratny dla każdego z trzech stopów.

## 7. Ocena po zamrożeniu (protokół 14.11.2026, 16:36 czasu polskiego)

Protokół: 19 plików kodu obliczeń, 5 plików danych, 30 nowych i 10 starych
modeli. Ocena trwała ok. 10 min na 6 procesach. Kontrola spójności: stare PPO
na rozszerzonych danych dało dokładnie archiwalne liczby (2025: mediana 37,245%,
Sharpe 2,8805; 01–08.2026: 6,13%), V3 2,30% i 4,63%.

Mediany (scenariusz bazowy). Zwrot [%] / MDD [%] / transakcje:

| Wariant | 2025 | 01–08.2026 | 09–11.2026 (nowe) |
|---|---|---|---|
| **A-H1** | 20,67 / −6,06 / 54 | −0,85 / −9,32 / 33 | **7,17** / −1,59 / 8 |
| **N** | 19,24 / −7,34 / 91 | 0,50 / −9,02 / 56 | −1,96 / −5,98 / 19 |
| **N+A** | 17,22 / −3,10 / 20,5 | 0,15 / −5,02 / 10 | 0,49 / −0,98 / 2 |
| PPO bez nowych cech | 37,25 / −6,22 / 93,5 | 6,13 / −7,70 / 52 | −3,88 / −6,02 / 20,5 |
| N z maską tylko w ocenie | 13,23 / −4,36 | −1,68 / −4,89 | 0,97 / −1,55 |
| N+A kierunek | 38,52 / −4,00 | −4,18 / −13,16 | 7,20 / −2,88 |
| trend D1 | 39,35 / −5,17 | −11,14 / −19,18 | 9,34 / −3,16 |
| A-D1 | 6,65 | −0,52 | 3,02 |
| K-H1 | 7,61 (20 tr.) | −0,52 (3) | 0,49 (2) |
| K-M15 | 11,40 (24) | 6,14 (4) | −0,52 (3) |
| N+A na sygnałach K-H1 | 4,53 (8) | 0,00 (0,5) | 0,00 (0) |
| V3 | 2,30 | 4,63 | 1,50 (1 tr.) |
| kup i trzymaj | 64,42 | 2,86 | **−12,79** |

Najważniejsze:
- **Nowe dane to rynek spadkowy** (złoto −12,8%). Trend D1 odwrócił się na
  spadkowy 11.06.2026. A-H1 zawarł 8 pozycji krótkich, 6 trafiło cel → +7,17%.
  **Ale kontrola „trend D1” zarobiła więcej (9,34%)** — zysk A-H1 to kierunek
  (krótko w trendzie spadkowym), a nie wyzwalacz MACD (uwaga doradcy).
- Z 6/10 przedziałów „N+A gorsza od A-H1” na nowych danych 4 to modele bez
  żadnej transakcji; wśród handlujących istotne tylko 2 (ziarna 8 i 9).
- **N nie poprawił PPO**: gorzej w 2025 i 01–08.2026, lepiej tylko na nowych
  danych (obaj stratni). Rozrzut N ogromny (−12,3…9,6% i −11,3…15,3%).
- **N+A zawsze ma najmniejsze obsunięcie, ale prawie nie handluje**: 10 vs 33
  transakcji w rekonstrukcji, 2 vs 8 na nowych danych; 4 z 10 modeli bez
  ani jednej transakcji na nowych danych. Część modeli wybranych na 2025
  zawarła tam tylko 5–7 transakcji (wybór według Sharpe'a premiuje bezczynność).
- **N+A kierunek ≈ trend D1** (0/10 ziaren z zyskiem w rekonstrukcji, 10/10 na nowych).
- Koszty dodatkowe obniżyły zwroty w rekonstrukcji o 0,5–1,8 pkt proc.

## 8. Kontrola losowa i przedziały

| Okres | p | tr. agenta | tr. losowe | agent | losowe | kwantyl (mediana) | >50% | ≥95% |
|---|---|---|---|---|---|---|---|---|
| 2025 | 25,4% | 20,5 | 21,0 | 17,22% | 8,41% | 94,4% | 10 | 4 |
| 01–08.2026 | 19,5% | 10 | 9,8 | 0,15% | −1,07% | 66,2% | 7 | 0 |
| 09–11.2026 | 12,3% | 2 | 1,9 | 0,49% | 1,50% | 29,1% | 3 | 0 |

2025 zawyżone przez wybór punktu kontrolnego. Na nowych danych 4 modele bez
transakcji (kontrola bez sensu); pozostałe 6: 27.–70. centyl, mediana ~53.
**Agent nie wybiera sygnałów lepiej niż los.**

Przedziały 95% (blok 10 dni): w rekonstrukcji prawie wszystkie obejmują zero.
Na nowych danych N+A − A-H1: 6/10 poniżej zera; N − A-H1: 3/10 poniżej zera.

## 9. Odpowiedzi na pytania rozszerzenia (skrót)

1. Kierunek z D1 nie dał trwałej przewagi (rozwój ≈ 0, rekonstrukcja −0,85%);
   dobry wynik na nowych danych to 8 transakcji w trendzie spadkowym.
2. Nakarmienie agenta cechami algorytmu nie poprawiło wyników.
3. Hybryda ogranicza ekspozycję i obsunięcie, ale nie jest lepszym selekcjonerem
   sygnałów niż losowy filtr o tej samej częstości.

Pliki: `results/koncepcje_20261114/raport/` (`mediany.csv`, `wszystkie_przebiegi.csv`,
`kontrola_losowa.csv`, `porownania_sparowane.csv`, `algorytmy_rok_po_roku.csv`,
`manifest.json` z SHA-256 wszystkich plików raportu). Tabele do pracy generuje
`Praca_Dokument/tabele_koncepcji.py`, rysunki `src/gold/wykresy_koncepcji.py`.

## 10. Analiza po fakcie (15.11.2026) — notatki ze spotkania

Notatki Dawida ze spotkania z promotorem: „Zmienić macd na line signal”,
„Łapać trend z H1, H4 i H24, jak się nachodzą”. Policzone **po obejrzeniu
wszystkich okresów** (także 09–11.2026) — to nie jest test poza próbą.
Kod: `src/gold/badanie_po_fakcie.py` (zamrożony kod nietknięty, archiwum
`results/koncepcje_20261114/kod_wykonany.tar.gz` zgodne z protokołem).
Wyniki: `results/koncepcje_po_fakcie_20261115/`. Testy: 227.

| Wariant | 2011–2024 | 2025 | 01–08.2026 | 09–11.2026 |
|---|---|---|---|---|
| A-H1 (przecięcie MACD/sygnał) | −0,49% (720 tr.) | 20,67% | −0,85% (33) | 7,17% (8) |
| A-H1 zero (linia sygnału przez zero) | **42,00%** (325) | 21,81% | −3,77% (11) | 5,58% (7) |
| K-H1 (D1=H4=H1=M15) | 6,71% (122) | 7,61% | −0,52% (3) | 0,49% (2) |
| K3-H1 (D1=H4=H1) | 6,16% (125) | 7,61% | −0,52% (3) | 0,49% (2) |
| N+A zero (hybryda, 10 ziaren) | — | 19,48% | −3,02% (2/10 z zyskiem) | 3,52% (10/10) |

- Linia sygnału: dużo lepsza na historii (z kosztami 14,81% wobec −40,60%),
  mniej transakcji, ale **nie poprawia 2026**. Przedziały sparowane obejmują zero.
- K3 ≈ K: warunek M15 prawie nigdy nie odrzuca sygnału.
- N+A zero: kontrola losowa 44. i 37. centyl → nadal brak umiejętności wyboru.

## 11. Liczba transakcji a wynik (20.11.2026) — uwaga ze spotkania

Promotor: wcześniejsza wersja miała „bardzo dużo transakcji”, patrzyła na
krótkie interwały, może to złe podejście. Sprawdzone **bez nowych obliczeń** —
zestawienie zapisanych wyników części rozwojowej (07.2011–12.2024).
Tabelę generuje `tabela_liczba_transakcji()` w `Praca_Dokument/tabele_koncepcji.py`
z plików `results/v2/system_m15_stop2.csv`, `results/v2/system_h1_stop4.csv`
i `results/koncepcje_20261114/rozwoj/algorytmy.csv` → `wygenerowane/koncepcje_liczba_transakcji.tex`.
W pracy: sekcja 7.16 i zdanie w punkcie 8 wniosków.

| Wariant | Tr. | Tr./rok | R̄ | spread / wynik przed spreadem | Zwrot |
|---|---|---|---|---|---|
| V0 M15, stop 2 ATR(M15) | 7605 | 563 | −0,076 | strata już przed spreadem | −99,82% |
| V3 M15, stop 2 ATR(M15) | 2838 | 210 | −0,052 | 493% | −81,66% |
| A-H1 | 720 | 53 | 0,007 | 103% | −0,49% |
| V3 H1 | 407 | 30 | 0,056 | 28% | 21,77% |
| A-H1 zero | 325 | 24 | 0,116 | 18% | 42,00% |
| K-M15 | 117 | 9 | 0,195 | 10% | 24,40% |
| A-D1 | 90 | 7 | −0,056 | strata już przed spreadem | −5,50% |

- 13 wariantów wchodzących na H1/M15: korelacja rang Spearmana liczba
  transakcji ~ zwrot −0,86 (opis, warianty zależne). Z wariantami A-D1 (17): −0,56.
- Wyjątek: A-D1 — mało transakcji, a strata. Liczy się sposób wyboru wejść.
- 2026 (krótkie okresy): zależności brak, decyduje kierunek rynku.
- „Koszty jako % zysku brutto” (`metryki.py`): koszt / (zysk netto + koszt);
  puste, gdy wynik przed kosztami ≤ 0.

## 12. Strona z wykresami (20.11.2026) — dopracowanie środowiska

Zamiast MetaTradera zostajemy przy własnym narzędziu (decyzja Dawida 20.11.2026).
`src/gold/strona_wykresow.py` + szablon `strona_wykresow.html`:
- dociąga z Dukascopy świece H1 i M15 od końca danych badania do chwili uruchomienia
  (`pobierz_srodek`: średnia stron bid i ask, jak w badaniu), D1 i H4 dla tego odcinka
  skleja `agreguj_ny` (doba 17:00–17:00 NY); tylko świece zamknięte;
- interwały D1, H4, H1 i M15, znaczniki przecięć MACD zgodnych z trendem interwału,
  kafelki stanu każdego interwału, werdykt pełnej zgodności, cena i zmiana od zamknięcia doby,
  przełącznik motywu; transakcje A-H1, N+A (ziarno medianowe) i K-H1 jak wcześniej.
- `--bez-dociagania` — tylko dane badania (bez sieci).

    .venv/bin/python -m src.gold.strona_wykresow --wyjscie results/wykresy_dukascopy/zloto_interwaly.html

Strona nie wpływa na wyniki badań; zamrożone moduły bez zmian.

## 13. Rysunki z przykładami (21.11.2026)

Na prośbę Dawida dodano do pracy sześć rysunków z prawdziwymi danymi i transakcjami.
Generuje je `src/gold/rysunki_przykladow.py` (tylko czyta świece i rejestry transakcji)
do `Praca_Dokument/wygenerowane/przyklad_*.png`:

| Rysunek | Plik | Miejsce w pracy |
|---|---|---|
| 1.1 cena złota 2011–2026 i okresy badania | `przyklad_okresy.png` | 1.2 |
| 2.1 przecięcia MACD na H1 i filtr EMA(200) | `przyklad_macd.png` | 2.1.3 |
| 2.2 wejście, stop i cel transakcji V3 (22.01.2026) | `przyklad_transakcja.png` | 2.1.5 |
| 5.2 pozycja V0 zamknięta po luce (06.2020) | `przyklad_luka.png` | 5.4 |
| 5.6 wejścia V3 i PPO (ziarno 4) w czerwcu 2026 | `przyklad_v3_ppo.png` | 5.10 |
| 7.3 transakcje A-H1 na nowych danych | `przyklad_ah1_nowe.png` | 7.9 |

Przy każdym rysunku jedno zdanie odsyłające; istniejących akapitów nie przepisywano.
PDF: 85 stron. Kopia sprzed zmian: `Praca_Dokument/archiwum/przed_rysunkami_2026-11-21/`.

    .venv/bin/python -m src.gold.rysunki_przykladow

### 12a. Zakładki i symulacja (21.11.2026)

Strona ma cztery zakładki: Rynek, Symulacja, Transakcje, Jak czytać (adres `#rynek`,
`#symulacja`, `#transakcje`, `#opis`). Fonty IBM Plex Sans/Mono z pełnym zestawem polskich
znaków (sprawdzone w Chrome: załadowane kroje z zakresem U+0100–02BA). Teksty uproszczone
(„wzrost / spadek / bez kierunku”).

Symulacja odtwarza świece H1 jedna po drugiej (1, 5, 20 albo 100 na sekundę) i pokazuje
zapisane w badaniu wejścia i wyjścia wybranego bota (A-H1, N+A model medianowy, K-H1)
w wybranym okresie: znaczniki, linie stopu i celu, saldo rachunku z rejestru (`kapital_po`)
i dziennik. Kontrola: A-H1 na nowych danych daje 8 transakcji, 6 na celu, 10 716,84 USD
(+7,17%), K-H1 zgadza się z tabelą 7.8. To odtworzenie, a nie handel na żywo.
