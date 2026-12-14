# Zgodność z zaleceniami promotora — audyt 18.09.2026

## Werdykt

Podstawowe zalecenia techniczne zostały uwzględnione. **Nie ma podstaw do
deklaracji pełnej zgodności formalnej ani akceptacji pracy przez promotora.**
Dwa istotne założenia wymagają potwierdzenia: rozszerzenie historii oraz
utrzymywanie pozycji poza godzinami 9–19. Nie wysłano żadnej wiadomości.

Podstawą jest `Materialy_Zrodlowe/02_korespondencja_z_promotorem.md`, wiadomość
promotora sprzed 24.06.2026 i odpowiedź z 30.06.2026, a także karta pracy.
Pliki 03 i 07 są wcześniejszymi opracowaniami, nie poleceniami promotora.
Pliki 06 i 08 to projekty wiadomości; nie są dowodem wysłania ani uzyskania zgody.
Status APD pochodzi z zapisanej deklaracji autora, nie z niezależnego sprawdzenia APD.

| Wymaganie | Realizacja i dowód | Ocena |
|---|---|---|
| Jeden spójny system, nie zbiór niezależnych oscylatorów | `system.py`: V0–V3 to kolejne warstwy jednego systemu | Spełnione |
| MACD jako wyzwalacz | Przecięcie MACD/signal; trend EMA, RSI i ATR filtrują wejścia | Spełnione |
| Interwały M15 i H1 | Oba zbadano; M5 służy do danych i pomocniczego rozstrzygania wykonania | Spełnione; M5 nie usuwa całej niejednoznaczności |
| Godziny 9–19 czasu polskiego | `Europe/Warsaw`, uwzględniana zmiana czasu, wejścia w [9,19) | Spełnione dla wejść; utrzymanie pozycji poza oknem to niepotwierdzona interpretacja |
| RR minimum 1:1,5 | Początkowy cel jest 1,5 razy dalej od wejścia niż stop | Spełnione nominalnie; po kosztach/lukach zrealizowany wynik nie musi mieć tej relacji |
| Znaleźć największe straty i badać kolejne filtry | Pełne rejestry, 15 najgorszych w USD i R, cechy zyskownych/stratnych, porównanie V0–V3 | Zrealizowano analizę retrospektywną; brak dowodu pierwotnej kolejności odkrywania filtrów |
| Porównywać po uzyskaniu rentowności | H1 V3 dodatni w części rozwojowej długiej i krótkiej; M15 stratny | Warunkowo: bazowy spread, rentowność nieodporna na dowolne koszty |
| Pięć lat danych M5 | Dostępny zakres podstawowy 07.2021–08.2026, czyli 5 lat i 2 miesiące | Co najmniej pięć lat; nie dokładny pięcioletni wycinek |
| Zakres historii ponad pięć lat | Pełne główne uczenie i rozwój reguł korzystają z historii od 2011 | Rozszerzenie niezatwierdzone w dostępnych źródłach; nie wolno utożsamiać z samą kartą |
| Symulator z kosztami | Wspólny silnik, bid/ask, prowizja, poślizg, finansowanie; 378 ocen wrażliwości | Spełnione jako model badawczy, bez pełnej taryfy konkretnego brokera |
| Strategia klasyczna i kup i trzymaj | Reguły oraz pasywny benchmark bez dźwigni | Spełnione; benchmark kwotowań nie jest zakupem fizycznego złota |
| Agent RL | PPO, dwie nagrody, 10 ziaren głównych, pozostałe eksperymenty | Spełnione, 67/67 jednostek wykonania |
| Chronologiczne porównanie i wnioski | Rozdzielone okresy, wspólne metryki, analiza krocząca, bootstrap, DSR | Spełnione z zastrzeżeniem: 2026 wcześniej oglądano, nie jest nietkniętym testem |
| Przegląd literatury | Teoria, bibliografia, `09_weryfikacja_zrodel_v2.md` | Zweryfikowane wskazane źródła i fragmenty; nie deklaruje się przeczytania wszystkich książek |

## Co wynika z uzupełniającej kontroli

W `results/v2/raport/audyt_promotora/` zapisano 16 rejestrów kombinacji
M15/H1 × krótka/długa historia × V0–V3, rankingi strat i porównania cech.
Sprawdzono programowo, że wszystkie wejścia tych rejestrów należą do okna sesji.
Analiza kończy się przed 2025: nie dopasowywano nowych reguł do 2026.

Dla krótszej części rozwojowej (07.2021–12.2024) H1 V0–V3 uzyskały zwroty
−2,28%, 9,88%, 12,97%, 5,86%; obsunięcia −22,63%, −12,55%, −10,09%, −8,10%.
Ostatni filtr ograniczył ryzyko i zwrot jednocześnie. Nie należy pisać, że
każdy filtr poprawia każdą miarę. Luki weekendowe powodowały straty przekraczające 1R.

## Formatka wydziału

Dostarczona formatka opisuje wstęp, teorię, najobszerniejszą część realizacyjną
i wnioski. Po porównaniu pracy referencyjnej dokument rozbudowano do siedmiu
rozdziałów zachowujących te elementy. Formatka nie dowodzi obowiązku dokładnie czterech rozdziałów.
Zawiera bibliografię, tabele i podpisane wykresy. Wskazane w formatce około
50 stron jest orientacyjną objętością, nie powodem do sztucznego wydłużania.
Rozbudowany dokument po dostosowaniu formatowania do wzoru WTIiE ma 57 stron. Strona tytułowa i metryka wymagają autorskiej kontroli
względem aktualnych dokumentów uczelni; nie potwierdzono obowiązującego dziś
formularza APD, oświadczeń ani zasad wykazania wykorzystania narzędzi AI.

## Czego nie można potwierdzić samym kodem

Akceptacji rozszerzonej historii, rozumienia godzin sesji, formalnej gotowości
do złożenia i samodzielnego opanowania treści przez autora. To nie są usterki,
które można usunąć dopisaniem testu. Nie zmieniono po cichu zasad ukończonych
badań ani nie przedstawiono braku odpowiedzi promotora jako zgody.
