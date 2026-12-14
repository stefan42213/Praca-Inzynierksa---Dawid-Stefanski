# Mapa pracy — co z czego napisać

> ARCHIWUM SPRZED AUDYTU v2. Liczby i opisy poniżej nie są aktualnymi wynikami.
> Poprawiono m.in. chronologię nagród, wycenę otwartych pozycji i metryki.
> Aktualny punkt wejścia: [audyt](13_audyt_2026_09_17.md),
> [przewodnik po kodzie](14_przewodnik_po_kodzie_v2.md), `results/v2/raport/`.
> Nie przenosić wniosków liczbowych z tego pliku do pracy.

Spina wszystko, co powstało, ze strukturą dokumentu wymaganą przez formatkę
wydziałową (`Wymogi/formatka_pracy_dyplomowej_WTIiE/`). Formatka ma cztery
rozdziały: **Wstęp**, **Wstęp teoretyczny**, **Prezentacja i omówienie wyników
pracy**, **Wnioski**, plus załącznik.

Kolumna „stan" mówi, czy materiał jest gotowy do przepisania, czy trzeba go
dopiero napisać.

---

## Rozdział 1 — Wstęp

Pisany **na końcu**, kiedy wiadomo już, co w pracy jest.

| sekcja | źródło | stan |
|---|---|---|
| wprowadzenie do tematu | `Materialy_Zrodlowe/07_wnioski_z_literatury.md`, pkt 8 | notatki |
| cel pracy | karta pracy, sekcja „Cel pracy" | gotowe |
| zakres i struktura pracy | ten dokument | **do napisania** |

---

## Rozdział 2 — Wstęp teoretyczny  *(zadanie 1 z karty)*

Układ wynika wprost z notatek z literatury (`07_wnioski_z_literatury.md`,
sekcja „Co z tego wynika dla rozdziału 2"). Wymogi wydziału mówią, że ze wstępu
teoretycznego musi wynikać, **co zostało do zrobienia dla autora** — temu służy
sekcja 2.4.

| sekcja | źródło | stan |
|---|---|---|
| 2.1 Rynek złota i jego charakterystyka | `07_wnioski`, pkt 8 (Baur i Lucey) | notatki |
| 2.2 Analiza techniczna i pytanie o skuteczność | `07_wnioski`, pkt 2; wzory z `02_wskazniki.md` | notatki + gotowe wzory |
| 2.3 Uczenie ze wzmocnieniem w handlu | `07_wnioski`, pkt 3 | notatki |
| 2.4 Krytyka nurtu i luka badawcza | `07_wnioski`, pkt 4 | notatki |
| 2.5 Metodyka oceny i pułapki backtestu | `07_wnioski`, pkt 5; `05_metryki...`, cz. I | notatki + gotowe |

**Uwaga wydziałowa:** nie wolno przepisywać treści z literatury. Należy pisać,
kto co próbował zrobić i z jakim skutkiem, tak żeby wynikało z tego, co zostaje
do zrobienia. Notatki są już tak ułożone — według decyzji, na które wpływają,
a nie według źródeł.

---

## Rozdział 3 — Prezentacja i omówienie wyników  *(zadania 2–6)*

Największy rozdział. Materiał jest w całości gotowy — to przepisywanie,
nie pisanie od zera.

| sekcja | źródło | ilustracje i tabele |
|---|---|---|
| 3.1 Dane i ich przygotowanie | `01_dane.md` | `cena_zlota_podzial.png`, `jakosc_danych_m5.csv` |
| 3.2 Wskaźniki analizy technicznej | `02_wskazniki.md` | wzory w tekście |
| 3.3 Środowisko symulacyjne | `03_symulacja.md` | — |
| 3.4 Miary skuteczności i weryfikacja poprawności | `05_metryki_i_testy_srodowiska.md` | `testy_srodowiska.csv` |
| 3.5 System wskaźnikowy i pętla badawcza | `06_system_wskaznikowy.md` | `krzywe_kapitalu_uczacy.png`, `system_m15_stop2.csv`, `system_h1_stop4.csv`, `wrazliwosc_na_swap.csv` |
| 3.6 Agent uczenia ze wzmocnieniem | `07_srodowisko_rl.md` | `trening_agenta.csv` |
| 3.7 Badania porównawcze | `08_porownanie_i_wnioski.md`, pkt 1–7 | `porownanie_testowy.png`, `obsuniecia_testowy.png`, `rozklad_R_testowy.png`, `porownanie_testowy.csv`, `istotnosc_testowy.csv`, `rozrzut_ziaren_testowy.csv` |
| 3.8 Walidacja krocząca | `09_walidacja_kroczaca.md` | `walidacja_kroczaca.png`, `walidacja_kroczaca_swap0.0001.png`, oba pliki `walidacja_kroczaca_*.csv` |

### Sekcje, które warto wyróżnić

Trzy fragmenty są mocniejsze niż reszta i szkoda byłoby je rozmyć:

**Pętla badawcza (3.5)** — trzy iteracje z liczbami, dokładnie ta metoda, o którą
prosił promotor. Rozłożenie straty na przewagę brutto i koszty ze wzorem
`koszt w R = spread / odległość stopa` jest sednem całej pracy.

**Odrzucony filtr „tylko długie" (3.7)** — konkretny, mierzalny dowód mechanizmu
przeuczenia. Filtr poprawiał statystykę czterokrotnie na zbiorze uczącym
i zaszkodziłby na testowym.

**Rachunek liczby przetestowanych wariantów (3.7)** — szesnaście konfiguracji,
podane wprost. Większość prac tego nie robi, a literatura wskazuje to jako
warunek interpretowalności wyniku.

---

## Rozdział 4 — Wnioski  *(zadanie 7)*

| sekcja | źródło | stan |
|---|---|---|
| 4.1 Wnioski w punktach | `08_...`, pkt 10 | gotowe (8 punktów) |
| 4.2 Ograniczenia badania | `08_...`, pkt 11 | gotowe (5 punktów) |
| 4.3 Kierunki dalszych prac | `08_...`, pkt 12 | gotowe |

Wymóg wydziałowy: wnioski mają **wynikać z treści pracy, a nie streszczać
wykonane czynności**. Punkty w `08_...` są już tak sformułowane.

Zdanie, wokół którego warto zbudować ten rozdział:

> Agent nauczył się czegoś, czego system regułowy się nie nauczył — jego przewaga
> jest dwukrotnie większa i jako jedyna przeżywa realistyczny koszt utrzymania
> pozycji — ale margines jest cieńszy niż rozrzut stawek brokerskich.

---

## Załącznik

| co | źródło |
|---|---|
| opis repozytorium i sposób uruchomienia | `README.md` |
| krótkie, istotne fragmenty kodu | `src/gold/` |

Wymóg wydziałowy: **kodu nie wklejać hurtem**. Do pracy trafiają wyłącznie
krótkie, istotne fragmenty; całość idzie do repozytorium.

Kandydaci na fragmenty warte pokazania w tekście: funkcja `co_bylo_pierwsze`
(rozstrzyganie SL/TP danymi M5), `dodaj_trend_z_h1` (przesunięcie o godzinę
zapobiegające zaglądaniu w przyszłość) oraz `policz_wielkosc_pozycji`.

---

## Czego jeszcze nie ma

Wszystko poniżej trzeba napisać od zera — reszta jest do przepisania.

1. **Rozdział 1 (Wstęp)** — pisany na końcu.
2. **Rozdział 2 w formie ciągłej** — notatki są, prozy nie ma. To jedyny duży
   kawałek pisania merytorycznego, jaki został.
3. **Streszczenia PL i EN** — maksymalnie pół strony każde, do metryki pracy.
4. **Strona tytułowa i metryka** — dane z karty pracy.

### Prace formatki do wykonania przed pisaniem

Formatka wydziałowa leży nadal wyłącznie w `Wymogi/` — katalog `Praca_Dokument/`
zawiera pusty plik.

**Uszkodzenia formatki po błędnej konwersji CP1250 → UTF-8.** Lista sprawdzona
w plikach, nie przepisana z wcześniejszych notatek — te zawierały nieścisłość
i pomijały jeden realny problem.

| plik i wiersz | jest | ma być |
|---|---|---|
| `chap2/chap2.tex:133` | `\cite{pawluk200ąjak}` | `\cite{pawluk2001jak}` |
| `chap2/chap2.tex:172` | `\cite{srodowiska200łz,...}` | `\cite{srodowiska2003z,...}` |
| `chap2/chap2.tex:8` | `\label{sec:ą:chapter2}` | `\label{sec:1:chapter2}` |
| `chap2/chap2.tex:16` | „maksymalnie ą00" | „maksymalnie 100" |
| `chap3/chap3.tex:3` | `\label{sec:chapterł}` | `\label{sec:chapter3}` |

Klucze `pawluk2001jak` i `srodowiska2003z` są w `MSc.bib` **poprawne** — zepsute
są wyłącznie odwołania w `chap2.tex`. Poprawki idą więc w tekst, nie w bibliografię.

**Osobny problem, niezwiązany z kodowaniem:** `chap2.tex:172` cytuje
`pernice_2022`, którego **w `MSc.bib` w ogóle nie ma**. Bez uzupełnienia tej
pozycji albo usunięcia odwołania bibliografia się nie złoży.

**Pozostałe kroki:**

- skopiować formatkę do `Praca_Dokument/`;
- uzupełnić `MSc.bib` pozycjami z `Materialy_Zrodlowe/literatura.bib`;
- zdecydować: MacTeX lokalnie czy Overleaf (w systemie nie ma dystrybucji TeX-a).

---

## Kontrola przed oddaniem

Z wymogów wydziału, warto mieć jako listę:

- forma bezosobowa, brak kropek w tytułach rozdziałów;
- podpisy **pod** rysunkami, tytuły **nad** tabelami;
- odwołanie w tekście do **każdego** rysunku i **każdej** tabeli;
- rozwinięcia akronimów kursywą przy pierwszym użyciu;
- brak sierot na końcach wierszy, wcięcia akapitowe;
- każdy rozdział od nowej strony;
- objętość docelowo około 50 stron, maksymalnie 100.
