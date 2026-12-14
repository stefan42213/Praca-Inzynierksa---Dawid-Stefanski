# Dodatkowy audyt zabezpieczeń i zgodności pracy

Data: 18.09.2026. Zakres: poprawki po przeglądzie kodu, bez ponownego
strojenia modeli i bez nadpisywania zapisanych eksperymentów.

## Usunięte problemy

1. Silnik przyjmował kompletne czasowo M5 z brakującą ceną. Na przykładzie
   syntetycznym `NaN` w minimum bid ukrywało wcześniejszy stop (-100 USD)
   i pozwalało wskazać późniejszy cel (+150 USD). Teraz odrzuca nieskończone,
   brakujące i niedodatnie ceny, niespójne OHLC oraz skrzyżowane bid/ask
   na otwarciu i zamknięciu. Puste M5 nadal dopuszcza konserwatywny fallback.
2. Potwierdzenie ulepszeń przed zapisem i uruchomieniem procesów porównuje
   aktualne sumy kontrolne oraz zestaw plików złota z protokołem selekcji.
   Odrzuca podmianę, usunięcie, dodatkowy plik oraz pusty zapis danych.
   Sumy aktualnych danych wchodzą również do nowej sygnatury potwierdzenia.
3. Poprawiono komentarz o różnicowym Sharpe: nie jest on gwarancją dokładnej
   maksymalizacji rocznego Sharpe'a. Ujednolicono też opis rollover i czasu
   utrzymywania pozycji z faktycznymi obliczeniami.

Relacje OHLC sprawdzane są na surowych kolumnach bid/ask, przed przeliczeniem
mid/spread. Próba sprawdzania ich po przeliczeniu ujawniła drobne błędy
zaokrągleń na rzeczywistej świecy; osobny test chroni przed odrzucaniem z
tego powodu poprawnych danych. Nie zmieniono rachunku cen wykonania.

## Wyniki kontroli

- `python -m pytest -q`: **193 zaliczone testy, bez ostrzeżeń** (wcześniej 173).
- Kontrola zależności: 37 pakietów, zgodne zależności.
- Na etapie przeglądu potwierdzono poprawne OHLC, brak duplikatów i rosnący
  indeks złota: 1 083 695 świec M5, 362 062 M15 i 91 042 H1.
- Kontrola Gymnasium/SB3 przed poprawkami: obie nagrody, 35 cech, bez błędów.
- Po poprawkach ponownie sprawdzono integralność 1578 plików raportu v2,
  152 plików pierwszego etapu ulepszeń i 174 plików potwierdzenia.
- Bieżące trzy pliki danych złota zgadzają się z protokołem rodzica.

Porównanie silnika z archiwum `pelne/kod_wykonany.tar.gz` z poprawionym
silnikiem wykonano bez zapisywania nowych wyników do katalogów eksperymentów:

| Kontrola | Zakres | Wynik |
|---|---|---|
| PPO `koszty_ostrozny_0`, wspólne koszty | cały 2025 | Identyczny pełny rejestr 91 transakcji i 365 dziennych wycen |
| V3 M15, stop 2 ATR | 01.01–01.09.2026, koniec wyłączony | Identyczne 107 transakcji i 15 677 wycen świecowych |
| V3 H1, stop 4 ATR | 01.01–01.09.2026, koniec wyłączony | Identyczne 22 transakcje i 3920 wycen świecowych |

Porównania wykonano przez `pandas.testing` z `check_exact=True`, a nie tylko
przez zgodność zaokrąglonych tabel. Nie oznacza to ponownego wykonania wszystkich
93 uczeń ani pełnego dowodu równoważności dla każdej możliwej konfiguracji.

## Pochodzenie wyników

Nie zmieniano historycznych protokołów, archiwów kodu, wag ani manifestów.
Nowy kod ma inne sumy kontrolne i celowo nie jest zgodny z sygnaturą ukończonego
treningu. Nie należy usuwać tej blokady ani aktualizować starych sygnatur po
fakcie. Odtwarzanie historycznej wersji korzysta z zapisanego archiwum; nowa
seria wymaga odrębnego katalogu/protokołu. Nie wykonano nowych uczeń.

## Kontrola pracy

Uzupełniono opis zabezpieczeń i ich wprowadzenia po badaniach. Jednoznacznie
rozdzielono M5 jako źródło/pomoc w wykonaniu, M15 jako badany interwał reguł
oraz H1 jako interwał głównego PPO. Doprecyzowano, że rok 2026 jest wyłączony
z przedziałów eksperymentu ulepszeń, mimo technicznego odczytywania całych
plików przez wspólny potok przed wycięciem okresu. Przyczynowe wskaźniki nie
korzystają z późniejszych wierszy.

Zweryfikowano opisy chronologii, kosztów, nagród, podziałów czasowych oraz
interpretację wyników i ograniczeń. PDF po kompilacji nadal ma 57 stron;
sprawdzono render wszystkich stron. Brak przekroczeń marginesów,
niezdefiniowanych odwołań i brakujących znaków w logu. Pozostaje ostrzeżenie
o wersji PDF oryginalnego logo, które renderuje się poprawnie.

Nie jest to potwierdzenie formalnej akceptacji pracy ani rentowności systemu.
Nadal wymagają potwierdzenia przez promotora rozszerzenie historii i
utrzymywanie pozycji poza godzinami 9–19. Dane metryki należy porównać z APD.
