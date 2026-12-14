# Aplikacja „Symulator modeli na złocie” (02.12.2026)

Następca strony z wykresami (`strona_wykresow.py`, opis w
`19_koncepcje_promotora.md`). Tamta strona pokazywała trzy stałe boty
(A-H1, K-H1 i N+A z ziarnem o medianowym wyniku). Nowa wersja jest aplikacją
z rankingiem wszystkich modeli z oceny koncepcji. Użytkownik wybiera model
z listy, a symulacja odtwarza jego transakcje świeca po świecy. Stara strona
zostaje bez zmian (jej zrzuty są w archiwum, patrz niżej).

## Pliki

| plik | rola |
|---|---|
| `src/gold/aplikacja_modeli.py` | buduje `aplikacja/dane.json` |
| `aplikacja/index.html` | cała aplikacja (HTML, CSS, JavaScript), czyta `dane.json` |
| `aplikacja/README.md` | podgląd lokalny i hosting |

Podział na stronę i plik danych wynika z hostingu: `index.html` się nie
zmienia, a odświeżenie danych to podmiana jednego pliku JSON.

## Co trafia do dane.json

- świece D1, H4, H1 i M15 ze wskaźnikami, liczone tymi samymi funkcjami co na
  starej stronie (`strona_wykresow.rynek`, `dane_interwalu`). H1 zaczyna się
  od 01.11.2024, a nie od 01.01.2025, żeby symulacja walidacji miała kilka
  tygodni wykresu przed startem;
- wyniki 67 modeli z `raport/wszystkie_przebiegi.csv`: 6 algorytmów,
  6 rodzin agentów po 10 ziaren i kup i trzymaj, każdy w 3 okresach
  i 2 scenariuszach kosztów;
- 12 194 transakcje w zwartej postaci `[wejście, wyjście, kierunek, cena
  wejścia, cena wyjścia, stop, cel, wynik w R, kapitał po, powód, wielkość]`;
- krzywe kapitału z plików `*_equity.csv` skrócone do 48 punktów (miniatury
  na liście rankingu).

Plik ma 3,6 MB, po kompresji gzip ok. 1,2 MB.

## Kontrola zgodności

Przed zapisem skrypt sprawdza dla każdego modelu, okresu i scenariusza, czy
liczba transakcji i kapitał po ostatniej z nich są takie same jak w tabeli
wyników (tolerancja 0,05 USD). Przy pierwszym uruchomieniu kontrolę przeszły
wszystkie 396 przebiegów z transakcjami (402 wiersze tabeli bez 6 wierszy kup i trzymaj). Żadna z 12 194 transakcji nie nachodzi
na poprzednią, więc model ma w każdej chwili najwyżej jedną otwartą pozycję.

## Logika symulacji

Symulacja niczego nie liczy od nowa. Odtwarza zapisane transakcje na
świecach H1 i niczego nie dopisuje do oceny z 14.11.2026, więc okres
09–11.2026 nadal jest oceniony tylko raz.

Rachunek po świecy *i* to kapitał po ostatniej zamkniętej transakcji plus
wynik otwartej pozycji liczony z ceny zamknięcia świecy:

$$K_i = K_{\text{zamk}} + k \cdot (C_i - P_{\text{we}}) \cdot w,$$

gdzie $k = \pm 1$ to kierunek, $P_{\text{we}}$ cena wejścia, a $w$ wielkość
pozycji w uncjach. Na starej stronie rachunek zmieniał się dopiero przy
zamknięciu pozycji. W scenariuszu z pełnymi kosztami od wyniku otwartej
pozycji odejmowane są jeszcze koszty, tak jak w wycenie w `silnik.py`:
poślizg przy wyjściu ($C_i - k \cdot 0{,}10$), prowizja 0,01% za wejście
i wyjście oraz finansowanie 0,01% wartości wejścia za każde przejście przez
22:00 UTC do końca świecy. Dokładna kwota pojawia się w chwili zamknięcia
i zawsze zgadza się z tabelą.

Sprawdzenie z krzywymi kapitału z badania (`*_equity.csv`, koniec każdej
doby UTC) dla 8 modeli we wszystkich okresach: przy pełnych kosztach
największa różnica spadła z 23,06 USD (bez odejmowania kosztów) do 7,09 USD.
Tyle samo zostaje w scenariuszu bazowym, więc reszta nie wynika z kosztów.
Strona wycenia z ceny środkowej, a silnik z bid albo ask.

Kolejność zdarzeń w jednej świecy: najpierw zamknięcie pozycji otwartej
wcześniej, potem nowe wejście, a na końcu zamknięcie transakcji, która
weszła i wyszła w tej samej świecy. Wejścia K-M15 (o :15, :30, :45) trafiają
do świecy H1, w której wypadły.

Odniesienie kup i trzymaj w symulacji to 10 000 USD × $C_i / O_{\text{start}}$
z cen H1. Na kafelku „Zwrot” podawana jest wartość z tabeli wyników.

## Wynik na żywo

Nad wykresem jest licznik, który w trakcie odtwarzania pokazuje, ile model
jest na plusie albo na minusie względem 10 000 USD. Wynik rozbija się na dwie
części: zamknięte transakcje ($K_{\text{zamk}} - 10\,000$) i otwartą pozycję
($K_i - K_{\text{zamk}}$). Przykład dla A-H1 o 21.09.2026 22:00: zamknięte
transakcje −51,99 USD, otwarta krótka pozycja +34,98 USD, razem −17,01 USD
(rachunek 9982,99 USD).

Obok jest obsunięcie do bieżącej chwili, czyli najgłębszy spadek rachunku od
jego dotychczasowego szczytu, liczony po każdej świecy H1. Jest głębsze niż
maksymalne obsunięcie z tabeli wyników, bo tabela liczy je z rachunku na koniec
dnia. Dla A-H1 na nowych danych tabela daje −1,59% (szczyt 10 056 USD na koniec
01.09, dołek 9897 USD na koniec 09.09), a licznik godzinowy −2,54% (szczyt
10 098 USD w trakcie pierwszej pozycji, dołek 9842 USD 10.09 o 7:00). Oba
wyniki są poprawne, różnią się tylko gęstością próbkowania. W aplikacji
oba są podpisane.

## Zrzuty

`results/wykresy_dukascopy/panel_light.png`, `panel_dark.png`, `panel_sym.png`
i `panel_rynek.png` zrobiono z nowej aplikacji 02.12.2026 (A-H1, nowe dane,
stan na 21.09.2026 22:00, tak jak na starych zrzutach) z włączonym
„Tylko spread”, żeby liczby zgadzały się z tabelami w pracy. Zrzuty starej strony
są w `results/wykresy_dukascopy/archiwum_stary_dashboard_2026-11-21/`.

## Koszty

Strona domyślnie pokazuje scenariusz z pełnymi kosztami (spread z notowań,
prowizja 0,01% za stronę, finansowanie 0,01% za dobę, poślizg 0,10 USD na
uncję, czyli `KOSZTY_DODATKOWE` z `badanie_koncepcji.py`). Przełącznik
„Tylko spread” włącza scenariusz bazowy, w którym podane są tabele w pracy.
Pod kafelkami jest podpis, który scenariusz widać, a kafelek zwrotu ma w nazwie
zakres dat okresu (np. „Zwrot 01.09–13.11.2026”). Ustawienia są zapamiętywane
pod kluczem `symulator.2`. Stary klucz `symulator` pamiętał scenariusz bazowy
jako domyślny, dlatego go nie czytam.

## Ranking

Kolejność wg wskaźnika Sharpe’a (domyślnie), zwrotu, obsunięcia, Calmara albo
Sortino, liczona na wybranym okresie i scenariuszu. Modele bez wyniku danej
miary (np. bez transakcji) trafiają na koniec. Ranking na tym samym okresie,
który się odtwarza, to wybór po fakcie. Dlatego przy modelu jest kafelek
„Na walidacji 2025” z miejscem tego modelu na walidacji. Przykład z nowych
danych: lider wg Sharpe’a, agent N z ziarnem 1 (+15,30%, Sharpe 5,95), był na
walidacji 59. z 67 (Sharpe 0,94). Na walidacji nie dałoby się go wybrać.

## Uruchomienie

```sh
.venv/bin/python -m src.gold.aplikacja_modeli
cd aplikacja && python3 -m http.server 8000
```
