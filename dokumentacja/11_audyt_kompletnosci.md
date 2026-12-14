# Audyt kompletności

> ARCHIWUM SPRZED AUDYTU v2. Liczby i opisy poniżej nie są aktualnymi wynikami.
> Poprawiono m.in. chronologię nagród, wycenę otwartych pozycji i metryki.
> Aktualny punkt wejścia: [audyt](13_audyt_2026_09_17.md),
> [przewodnik po kodzie](14_przewodnik_po_kodzie_v2.md), `results/v2/raport/`.
> Nie przenosić wniosków liczbowych z tego pliku do pracy.

Sprawdzenie, czy wszystko z trzech źródeł wymagań zostało zrobione: **karty pracy**,
**planu zadań** (`Materialy_Zrodlowe/04_zadania.md`) oraz **zaleceń z literatury**
(`Materialy_Zrodlowe/07_wnioski_z_literatury.md`).

Stan na 10 września 2026.

---

## 1. Zadania z karty pracy

| # | zadanie | stan |
|---|---|---|
| 1 | przegląd literatury | **częściowo** — sześć prac przeczytanych, notatki gotowe, rozdziału 2 nie napisano |
| 2 | dane M5, 5 lat, weryfikacja kompletności, czyszczenie | zrobione (15 lat) |
| 3 | środowisko symulacyjne ze spreadem i kosztami | zrobione |
| 4 | system wskaźnikowy + „kup i trzymaj" | zrobione (V0–V3) |
| 5 | implementacja i trening agenta | zrobione (10 przebiegów) |
| 6 | badania porównawcze, podział chronologiczny | zrobione + walidacja krocząca |
| 7 | analiza wyników, miary skuteczności, wnioski | zrobione |

## 2. Etapy z planu zadań

| etap | stan | uwagi |
|---|---|---|
| 0 — warsztat i sprawy formalne | częściowo | LaTeX i maile świadomie odłożone |
| 1 — literatura | częściowo | notatki tak, proza nie |
| 2 — dane | zrobione | |
| 3 — środowisko symulacyjne | zrobione | prowizja od wolumenu pominięta świadomie |
| 4 — system i benchmark | zrobione | |
| 5 — agent | **z brakami** | patrz punkt 3 |
| 6 — badania porównawcze | zrobione | walk-forward wykonany, choć był opcjonalny |
| 7 — analiza i wnioski | zrobione | wszystkie cztery wymagane wykresy |
| 8 — redakcja | niezaczęte | mapa w `10_mapa_pracy.md` |

## 3. Braki wobec planu i literatury

Poniżej wszystko, czego nie zrobiono, z oceną, ile to kosztuje i ile daje.

### 3.1 Funkcja nagrody karząca za zmienność — **plan wymienia to wprost**

Plan, etap 5: *„Warto porównać z wariantem karzącym za zmienność (różnicowy
wskaźnik Sharpe'a) — w literaturze jest to jeden z głównych wątków projektowych."*

Notatki z literatury idą dalej i podają gotową postać z pracy Zhanga i in.:

    nagroda = (σ_docelowa / σ_{t−1}) · A_{t−1} · r_t − koszt · |zmiana pozycji|

gdzie `σ_{t−1}` to bieżące oszacowanie zmienności. Efekt: nagroda przestaje być
zdominowana przez zmienność rynku i zaczyna zależeć głównie od decyzji agenta.
Notatki rekomendują wprost: zacząć od nagrody prostej, a wariant Zhanga
potraktować jako drugi eksperyment — *„porównanie dwóch funkcji nagrody to gotowy,
wartościowy podrozdział"*.

**Stan: ZAIMPLEMENTOWANE** (10.09.2026). Różnicowy wskaźnik Sharpe'a w postaci
Moody'ego i Saffella, wybierany parametrem `nagroda` środowiska. Sześć testów,
w tym sprawdzenie, że przy tej samej sumie zwrotów wyżej punktowany jest przebieg
spokojniejszy, oraz że wybór nagrody nie zmienia zawieranych transakcji.
Do wykonania: porównanie obu wariantów w treningu.

### 3.2 Sztuczka treningowa Théate'a — **z literatury, nie zastosowana**

Notatki, punkt 2: *„w każdym kroku wykonują wybraną akcję w środowisku, a akcję
przeciwną w jego kopii. Tanie ulepszenie eksploracji, warte przepisania."*

**Stan: NIEWYKONALNE PRZY PPO — i to jest wynik, nie zaniedbanie.** Théate
i Ernst używają TDQN, czyli algorytmu **poza polityką**, uczącego się z bufora
powtórek; do takiego bufora można dołożyć przejścia kontrfaktyczne. PPO jest
algorytmem **na polityce** i jego gradient jest poprawny tylko dla trajektorii
z bieżącej polityki — dołożenie akcji, której polityka nie wybrała, obciążyłoby
estymator.

Zabieg pozostaje argumentem za dołożeniem wariantu z DQN (punkt 3.6), a nie
usterką obecnej implementacji. Wyjaśnienie w `07_srodowisko_rl.md`.

### 3.3 Liczba ziaren losowych

Théate i Ernst uśredniają po **50 przebiegach**. Notatki zalecają *„minimum pięć,
lepiej dziesięć"*. Badanie główne używa pięciu, walidacja krocząca trzech.

**Stan: PODNIESIONE DO DZIESIĘCIU** w treningu końcowym (`trening_finalny.py`).

### 3.4 Długość treningu — **podniesione przez Dawida**

300 tysięcy kroków, 68 sekund na przebieg, przy budżecie obliczeniowym
praktycznie nietkniętym. W literaturze o uczeniu ze wzmocnieniem typowe budżety
są o rząd wielkości wyższe.

**Stan: ZBADANE — wynik odwrotny do oczekiwanego.** Mediana zwrotu na zbiorze
walidacyjnym spada wraz z długością treningu: +9,84% przy 300 tys., +8,97%
przy 1 mln, +2,74% przy 3 mln kroków. Wartość oczekiwana spada z +0,094 R
do +0,030 R, a rozrzut między ziarnami rośnie prawie trzykrotnie.

Trening nie był więc za krótki — dłuższy **przeucza**. Dotychczasowe wyniki
agenta nie są zaniżone. Odpowiedzią nie jest jednak zostawienie 300 tysięcy
kroków, bo to była wartość trafiona przypadkiem, tylko **wybór modelu
na zbiorze walidacyjnym** — zaimplementowany w `wytrenuj_z_wyborem_modelu`.

### 3.5 Trening na kilku instrumentach jako regularyzacja

Zhang i in. raportują, że *„trenowanie na przekroju wielu kontraktów zamiast na
jednym istotnie ograniczyło przeuczenie"*. Notatki komentują to bez ogródek:
przy jednym instrumencie jesteśmy *„w najgorszym możliwym układzie"*, i proponują
dorzucić srebro oraz ropę do treningu, testując wyłącznie na złocie.

**Stan: WYKONANE, wynik negatywny.** Pobrano ropę Brent (2011–2026) i srebro
(2016–2026), zbudowano środowisko wieloinstrumentowe, przeprowadzono porównanie
w dwóch wariantach — przy tej samej liczbie kroków i przy wyrównanej ekspozycji
na złoto. Efektu regularyzacyjnego nie widać; różnice mieszczą się w rozrzucie
między ziarnami. Szczegóły w `12_trening_wieloinstrumentowy.md`.

### 3.6 Wariant z DQN

Plan, etap 5: *„Opcjonalnie drugi wariant z DQN, co pozwala nawiązać wprost
do pracy Théate i Ernsta."* Oznaczone jako opcjonalne.

**Ocena:** najmniej pilne. Porównanie dwóch funkcji nagrody daje więcej niż
porównanie dwóch algorytmów.

### 3.7 Środki przeciw przeuczeniu według Zhanga

Notatki wymieniają: małe sieci, dropout, 10% zbioru uczącego na walidację
wewnętrzną, wczesne zatrzymanie po 20 epokach bez poprawy.

Częściowo spełnione mimowolnie: domyślna sieć `MlpPolicy` w Stable-Baselines3
to dwie warstwy po 64 neurony, czyli sieć mała.

**Stan: wczesne zatrzymanie ZAIMPLEMENTOWANE** w formie mocniejszej niż zalecana.
Zamiast przerywać trening po serii bez poprawy, oceniamy model co 50 tysięcy
kroków na zbiorze walidacyjnym i zachowujemy najlepszy (`EvalCallback`
z `best_model_save_path`). Przy milionie kroków daje to dwadzieścia sprawdzonych
polityk na przebieg zamiast jednej wziętej na chybił trafił.

Dropoutu i wewnętrznego podziału zbioru uczącego nadal nie ma — do odnotowania
w ograniczeniach.

### 3.8 Prowizja od wolumenu

Świadomie pominięta — u brokerów oferujących złoto spot z rachunkiem
bezprowizyjnym całość kosztu siedzi w spreadzie. Wpływ dodatkowych kosztów
pokazuje analiza wrażliwości. **Nie jest to brak, lecz udokumentowana decyzja.**

---

## 4. Kolejność nadrabiania

1. ~~Długość treningu~~ (3.4) — **zbadane**: dłużej znaczy gorzej, odpowiedzią
   jest wybór modelu na walidacji.
2. ~~Nagroda karząca za zmienność~~ (3.1) — **zaimplementowana**, porównanie w toku.
3. ~~Sztuczka Théate'a~~ (3.2) — **niewykonalna przy PPO**, wyjaśnione.
4. ~~Więcej ziaren~~ (3.3) — **dziesięć** w treningu końcowym.
5. ~~Trening wieloinstrumentowy~~ (3.5) — **wykonany**, wynik negatywny.
6. DQN (3.6) — zyskał na wadze: to jedyny sposób, żeby wykorzystać sztuczkę
   treningową Théate'a i nawiązać wprost do pracy, która jest najbliższym
   odpowiednikiem tej pracy w literaturze.
