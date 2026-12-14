# Uruchamianie i archiwa wyników (dawne README)

> Szczegółowy opis z czasu prac nad badaniem. Ścieżki zaczynające się od `../`
> (np. `../output`, `../Praca_Dokument`) to lokalne foldery autora poza repozytorium.

## Stan po audycie i poprawkach — 03.10.2026

Naprawiono niezgodność obserwacji między uczeniem i oceną modeli z nagrodą
różnicowego Sharpe’a. Każda ocena jawnie określa rodzaj nagrody; nowe przebiegi
zachowują wszystkie oceniane zapisy modelu. Dotychczasowe `results/v2` i wyniki
ulepszeń pozostają archiwami. Ich plików nie nadpisuje się nową procedurą.

Odtworzono wszystkie 10 modeli i selekcję w `results/poprawka_sharpe_20260929`.
Raport tej serii łączy je z 57 zachowanymi przebiegami. Przeliczono 378 scenariuszy
kosztowych i zależne zestawienia. Kod przeszedł 213 testów; 2448 niezależnych
porównań miar nie wykazało rozbieżności. Stan i ograniczenia opisuje
`../output/poprawki_2026-09-27/STAN_PO_POPRAWKACH.md`.
Mediana zwrotu `sharpe` za styczeń–sierpień 2026 wynosi teraz −3,87%;
archiwalne +0,77% nie jest aktualnym wynikiem.

Projekt jest częścią pracy inżynierskiej o porównaniu systemu wskaźnikowego,
agenta PPO i strategii kup i trzymaj. Rok 2026 jest oceną retrospektywną,
ponieważ był wcześniej analizowany. Nowe obliczenie nie przywraca mu statusu
niezależnego testu poza próbą.

## Środowisko

Polecenia poniżej wykonuje się z katalogu `Praca Inzynierksa`. Protokół
historyczny korzystał z Python 3.12.14. Pełne wersje zależności zapisano
w `requirements.txt`, a pochodzenie każdego nowego modelu w jego pliku JSON.
Na innym komputerze należy przygotować osobne środowisko:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest -q
```

Dane lokalne znajdują się w `data/raw` i `data/processed`. Odtwarzanie ich
pobrania oraz agregacji opisują moduły `download` i `przygotuj_dane`; suma
kontrolna pliku musi zgadzać się z protokołem ocenianego eksperymentu.
Samo ponowne pobranie notowań nie gwarantuje identyczności historycznej kopii.

## Kontrola istniejącego archiwum bez zapisu

```sh
.venv/bin/python -m src.gold.raport_koncowy --tylko-weryfikacja --katalog-wynikow results/v2
```

Ta komenda sprawdza protokół, pliki danych i sumy artefaktów. Nie uruchamia
uczenia, nie aktualizuje raportu i nie zapisuje nowego protokołu.

## Nowe badanie i odtworzenie poprawionej gałęzi

Każda nowa konfiguracja otrzymuje osobny katalog. Program odrzuca niezgodny
istniejący protokół przed zapisem wyników. Nie należy usuwać protokołu,
aby wymusić wznowienie po zmianie kodu.

```sh
.venv/bin/python -m src.gold.badania --profil szybki --procesy 2 --katalog-wynikow results/nowa_kontrola
.venv/bin/python -m src.gold.badania --profil pelny --procesy 4 --katalog-wynikow results/nowe_badanie
```

Pełny plan obejmuje 67 jednostek wykonania. Profil szybki służy kontroli
przepływu i nie zastępuje pełnego eksperymentu. Do odtworzenia samej gałęzi
objętej naprawą służy:

```sh
.venv/bin/python -m src.gold.badania --profil pelny --rodzaj finalny --nagroda sharpe --procesy 4 --katalog-wynikow results/poprawka_sharpe_20260929
.venv/bin/python -m src.gold.raport_koncowy --katalog-wynikow results/poprawka_sharpe_20260929 --baza-zachowanych-wynikow results/v2
```

Drugie polecenie można wykonać dopiero po ukończeniu wszystkich 10 przebiegów.
Raport czyta 57 nieobjętych błędem przebiegów z poprzedniej serii i 10 nowych;
pochodzenie każdego zapisuje w `raport/kolekcja_zrodlowa.json`. Wyniki,
scenariusze kosztowe, wykresy i manifest trafiają do nowego katalogu.
Archiwalnych modeli z nagrodą różnicowego Sharpe’a nie używa w tej kolekcji.

## Rozszerzenie z listopada 2026: koncepcje promotora

Algorytm SMA(20)/SMA(200) z D1 + MACD, agent zasilony cechami algorytmu (N),
hybryda zatwierdzająca sygnały algorytmu (N+A) i zgodność interwałów
D1 = H4 = H1 = M15 (koncepcja 3). Opis: `dokumentacja/19_koncepcje_promotora.md`,
rozdział pracy `../Praca_Dokument/rozdzialy/08_koncepcje.tex`.

```sh
.venv/bin/python -m src.gold.pobierz_nowe            # nowe M5 01.09-13.11.2026, osobny katalog
.venv/bin/python -m src.gold.dane_koncepcji          # M5+M15+H1+H4+D1 w data/processed_koncepcje
.venv/bin/python -m src.gold.badanie_koncepcji --etap rozwoj
.venv/bin/python -m src.gold.badanie_koncepcji --etap trening --procesy 6   # ok. 1 h
.venv/bin/python -m src.gold.badanie_koncepcji --etap zamrozenie            # protokół SHA-256
.venv/bin/python -m src.gold.badanie_koncepcji --etap ocena                 # jednorazowo
.venv/bin/python -m src.gold.wykresy_koncepcji        # rysunki do rozdziału
```

Etap oceny odmawia działania, jeśli kod obliczeń, dane albo modele różnią się
od `results/koncepcje_20261114/protokol_zamrozenia.json`.

Wykres zgodności interwałów prosto z Dukascopy (dowolny dzień, dowolny
obsługiwany instrument), np. przykład promotora z EURGBP:

```sh
.venv/bin/python -m src.gold.wykres_dukascopy --instrument EURGBP
.venv/bin/python -m src.gold.wykres_dukascopy --instrument EURGBP --na-dzien "2026-10-30 12:00"
.venv/bin/python -m src.gold.wykres_dukascopy --instrument XAUUSD --szukaj-od 2026-10-01
```

Interaktywna strona z wykresami złota i transakcjami z badania:
`.venv/bin/python -m src.gold.strona_wykresow --wyjscie wykresy_zlota.html`.

## Dokumentacja i praca

- Mapa plików oraz status przygotowania: `../PAKIET_DO_PRACY.md`.
- Pełny audyt zastanej wersji: `../output/audyt_2026-09-26/RAPORT_AUDYTU.md`.
- Rejestr bieżących poprawek i testów: `../output/poprawki_2026-09-27/`.
- Źródło pracy i bibliografia: `../Praca_Dokument/`.
- Przewodnik po zasadach programu: `dokumentacja/14_przewodnik_po_kodzie_v2.md`.
- Historyczne eksperymenty ulepszeń: `results/ulepszenia_20260918/`.

Starsza dokumentacja podaje historyczne wyniki i liczby testów. Ostateczny
status naprawy należy czytać razem z rejestrem poprawek, a nie wnioskować
wyłącznie z daty lub nazwy katalogu v2.

<details>
<summary>Archiwalny README sprzed audytu — nie używać podanych niżej wyników</summary>

Część projektowa pracy inżynierskiej *„Badanie skuteczności algorytmów handlu
automatycznego na rynku złota"* (Politechnika Bydgoska, Informatyka stosowana).

Praca porównuje dwa podejścia na tych samych danych i w tej samej symulacji:

1. **System na wskaźnikach analizy technicznej** — jeden spójny system, w którym
   MACD jest wyzwalaczem zleceń, a pozostałe wskaźniki filtrami. Risk to reward
   minimum 1:1,5.
2. **Agent uczenia ze wzmocnieniem** — uczy się handlować sam, metodą prób i błędów,
   dostając nagrody za zyski i kary za straty.

Punktem odniesienia jest zwykłe „kup i trzymaj".

## Wyniki w skrócie

Zbiór testowy (styczeń–sierpień 2026), uruchomiony raz po zamrożeniu parametrów:

| | system V3 | agent PPO (15 lat) | kup i trzymaj | agent losowy |
|---|---|---|---|---|
| zwrot całkowity | +5,51% | **+17,82%** | +2,45% | −3,15% |
| Sharpe | 1,056 | **1,898** | 0,249 | −0,480 |
| maks. obsunięcie | **−2,97%** | −3,94% | −27,69% | −8,27% |

Oba podejścia biją benchmark na miarach skorygowanych o ryzyko, przede wszystkim
dzięki wielokrotnie mniejszemu obsunięciu.

**Przy pojedynczym podziale danych żadna z tych przewag nie jest istotna
statystycznie** — kilkadziesiąt transakcji to za mało. Walidacja krocząca na
ośmiu oknach podniosła liczbę obserwacji poza próbą do około 750 i wtedy
przewaga agenta próg istotności przekracza (2 z 3 ziaren), ale jej oszacowanie
spada z +0,31 R do +0,08–0,13 R.

Pełne omówienie z zastrzeżeniami: `dokumentacja/08_porownanie_i_wnioski.md`
oraz `dokumentacja/09_walidacja_kroczaca.md`.

## Jak uruchomić

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt

.venv/bin/python -m src.gold.download        # pobiera dane (~1 h, ~72 MB)
.venv/bin/python -m src.gold.przygotuj_dane  # skleja świece, raport jakości, wykres
.venv/bin/python -m src.gold.testy_srodowiska # sprawdza poprawność silnika (~1 min)
.venv/bin/python -m src.gold.badanie_systemu # warianty V0-V3 na zbiorze uczącym
.venv/bin/python -m src.gold.trening         # trening agenta PPO (~12 min)
.venv/bin/python -m src.gold.porownanie      # badania porównawcze na zbiorze testowym
.venv/bin/python -m src.gold.walidacja_kroczaca  # osiem okien zamiast jednego (~30 min)
.venv/bin/python -m src.gold.dlugosc_treningu    # czy 300 tys. kroków wystarcza
.venv/bin/python -m src.gold.trening_finalny     # wersja końcowa: 10 ziaren, 2 nagrody
.venv/bin/python -m src.gold.trening_wielo       # nauka na 3 instrumentach, handel złotem
.venv/bin/python -m pytest tests/ -q         # 136 testów, ułamek sekundy
```

## Dane

Złoto spot (XAU/USD) z Dukascopy, świece 5-minutowe od lipca 2011 do sierpnia 2026.
Pobierane osobno po stronie kupna i sprzedaży, więc spread jest wielkością odczytaną
z rynku, a nie przyjętym założeniem.

Karta pracy mówi o pięciu latach — dłuższa historia służy wyłącznie treningowi agenta,
bo pięć ostatnich lat na złocie to prawie sama hossa i agent nie miałby się na czym
uczyć poza trzymaniem długiej pozycji. Okno badania porównawczego zostaje bez zmian.

Podział chronologiczny: uczący do końca 2024, walidacyjny 2025, testowy 2026.
**Zbiór testowy uruchamiamy raz**, po zamrożeniu wszystkich parametrów.

Dane nie są trzymane w repozytorium — odtwarza je skrypt pobierania.

## Co gdzie leży

```
src/gold/
    config.py          ustawienia: daty, podział zbiorów, godziny sesji
    download.py        pobieranie danych z Dukascopy
    data.py            wczytywanie, sklejanie świec M15/H1, filtr sesji
    indicators.py      EMA, MACD, RSI, ATR (liczone od zera, nie z biblioteki)
    symulacja.py       silnik symulacji: wykonanie zleceń, koszty, ryzyko
    metryki.py         Sharpe, Sortino, Calmar, obsunięcie, statystyki transakcji
    testy_srodowiska.py agenci kontrolni i benchmark „kup i trzymaj"
    system.py          reguły systemu: MACD jako wyzwalacz, reszta jako filtry
    badanie_systemu.py pętla badawcza: warianty V0-V3, wrażliwość na koszty
    srodowisko.py      środowisko gymnasium - agent gra na tym samym silniku
    trening.py         trening PPO na pięciu ziarnach i dwóch okresach uczenia
    porownanie.py      badania porównawcze: wszystkie podejścia na tym samym silniku
    walidacja_kroczaca.py  rozszerzenie: osiem okien treningowo-testowych
    dlugosc_treningu.py    badanie kontrolne długości treningu
    trening_finalny.py     10 ziaren, obie nagrody, wybór modelu na walidacji
    srodowisko_wielo.py    nauka na kilku instrumentach naraz
    trening_wielo.py       trening wieloinstrumentowy jako regularyzacja
    przygotuj_dane.py  raport jakości danych + wykres do pracy
tests/                 136 testów
dokumentacja/          opis kodu i decyzji, materiał do pracy inżynierskiej
data/                  dane, poza repozytorium
results/               tabele i wykresy do pracy
```

## Założenia z ustaleń z promotorem

- Handel tylko w godzinach **9:00–19:00 czasu polskiego** (z obsługą czasu letniego).
- Decyzje na interwałach **M15 i H1**; dane M5 służą też do rozstrzygania, czy
  wewnątrz świecy pierwszy został trafiony stop loss, czy take profit.
- Filtr sesji to **warunek otwarcia pozycji**, a nie cięcie danych — wskaźniki
  liczymy na ciągłym szeregu.
- Porównanie z „kup i trzymaj" prowadzimy po miarach skorygowanych o ryzyko
  (Sharpe, Sortino, Calmar, maksymalne obsunięcie), a nie po samym zwrocie.

</details>
