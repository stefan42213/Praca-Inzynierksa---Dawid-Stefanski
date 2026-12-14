# Jak zrozumieć i obronić kod v2

To narzędzie badawcze na poziomie pracy inżynierskiej, nie system do zawierania
rzeczywistych transakcji. Rdzeń jest celowo zwykłym Pythonem: funkcje, jedna klasa
rachunku i jedna klasa środowiska. Sieci oraz optymalizatora PPO nie implementujemy
od nowa — dostarcza je Stable-Baselines3. Trzeba umieć wyjaśnić, co biblioteka
otrzymuje od naszego programu.

## Kolejność czytania

1. `config.py`: daty, kapitał, sesja i ryzyko. Daty końcowe są wyłączne.
2. `indicators.py`: policz na kartce jeden krok EMA, RSI oraz ATR. Zwróć uwagę
   na różnicę współczynników `2/(n+1)` i `1/n` oraz inicjalizację.
3. `system.py`: przecięcie MACD daje sygnał, filtry go usuwają lub zachowują.
4. `silnik.py`: prześledź jedną długą pozycję od ask wejścia do bid wyjścia.
5. `symulacja.py`, funkcja `uruchom_symulacje`: pętla podaje sygnał poprzedniej
   świecy do tego samego rachunku, którego używa agent.
6. `srodowisko.py`: `reset`, `_obserwacja`, `step`, `_nagroda`. Obserwacja nie
   może zawierać cen świecy, którą dopiero przetworzy następny krok.
7. `trening.py`: rozdziel zbiór uczący, walidację, normalizację i wybór modelu.
8. `metryki.py`: od equity do zwrotów dziennych, następnie do wskaźników.
9. `badania.py`: zwykła lista eksperymentów, cztery procesy i zapis zakończenia.
10. `raport_koncowy.py`: gromadzenie wyników; nie zmienia reguł ani nie uczy agenta.

## Przykład rachunku bez bibliotek

Kapitał 10 000 USD, ryzyko 1%, ATR 5 USD, stop 4 ATR: ryzyko wynosi 100 USD,
odległość stopu 20 USD, pozycja 5 uncji. Wejście długo po 2000,40 oznacza stop
1980,40 i cel 2030,40. Zwykłe wykonanie na stopie daje -100 USD przed dodatkowymi
kosztami. Otwarcie rynku po bid 1970,40 daje -150 USD: stop nie gwarantuje ceny.
Jeśli prowizja wynosi 0,01% obrotu na stronę, obciążenie obejmuje oddzielnie
5 × cenę wejścia i 5 × cenę wyjścia. Spread jest już w cenach wykonania.

## Dlaczego są dwie wartości rachunku?

`kapital` oznacza saldo po rozliczonych transakcjach. `equity` obejmuje również
otwartą pozycję i koszt jej likwidacji. Nagroda i miary ryzyka muszą opierać się
na equity. W przeciwnym razie agent może ukrywać straty przez niezamykanie pozycji.
Na końcu próby pozycja jest zamykana, więc saldo i equity się zrównują.

## Nazwy i konstrukcje, które warto znać

- `Series` to jedna kolumna z indeksem, `DataFrame` — tabela.
- `shift(1)` oznacza wartość z poprzedniej obserwacji, nie z poprzedniej godziny
  zegarowej w przypadku luki.
- `rolling(500)` wykorzystuje ostatnich 500 dostępnych świec, a nie 500 godzin
  kalendarzowych.
- `attrs` przechowuje m.in. interwał i kapitał początkowy. CSV nie zachowuje tych
  atrybutów; funkcja odczytu krzywej przywraca kapitał początkowy.
- `terminated` kończy zadanie, `truncated` oznacza zewnętrzne ucięcie. Tutaj
  skończony horyzont i obowiązkowa likwidacja są elementami zadania.
- Callback to funkcja wykonywana w wybranych krokach treningu. Nasz callback
  ocenia model na roku 2025 i zapisuje najlepszy według Sharpe'a.
- Hash SHA-256 sprawdza zgodność plików; nie dowodzi prawidłowości ekonomicznej.

## Pytania, na które kod musi dawać konkretną odpowiedź

- Czy agent może zamknąć pozycję? Nie; wybiera wejścia. Wyjście realizuje SL/TP
  lub koniec epizodu.
- Czy akcja „nic” oznacza pozycję zerową? Nie; istniejąca pozycja pozostaje.
- Czy nagroda Sharpe to końcowy Sharpe z tabeli? Nie; lokalna, wygładzona i
  przycinana nagroda tylko przybliża cel związany z relacją wyniku do ryzyka.
- Dlaczego nie zawsze 252? Ponieważ raport ma siatkę wszystkich dni, zatem
  przyjęto 365,25. Nie wolno mieszać częstotliwości.
- Czy 2026 jest nietkniętym testem? Nie, został obejrzany przed audytem.
- Czy 10 ziaren oznacza 10 niezależnych historii rynku? Nie.
- Czy same dodatnie wyniki potwierdzają kod? Nie — potrzebne są testy rachunku.

## Sprawdzenie na małym przykładzie

Uruchom `python -m pytest tests/test_audyt_regresje.py -q`, a następnie wybierz
jeden test i prześledź jego wartości ręcznie. Scenariusze są krótkie: kilka świec,
jedno zdarzenie i jedno oczekiwane zachowanie. To lepszy punkt wejścia niż analiza
miliona kroków PPO. Pełne badanie uruchamia `python -m src.gold.badania --profil pelny`;
wariant `--profil szybki` sprawdza przepływ, ale nie daje wyników do wniosków pracy.
