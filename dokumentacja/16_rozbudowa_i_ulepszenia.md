# Rozbudowa i ulepszenia — 18.09.2026

## Porównanie z inną pracą inżynierską

Źródło: praca inżynierska innego studenta (plik PDF, nie dołączony do repozytorium).
Sprawdzono spis treści, strukturę, opis implementacji i testów, podsumowanie
oraz reprezentatywne strony po renderowaniu. Nie audytowano kodu ani
prawdziwości wyników kolegi i nie przeniesiono jego treści.

Dokument ma 90 fizycznych stron PDF, siedem rozdziałów i około 20,8 tys.
wyrazów z ekstrakcji, łącznie z wykazami i bibliografią. Część główna zaczyna
się na stronie PDF 11. Numery wydrukowane mogą różnić się od indeksu PDF.

| Element | Strony PDF pracy referencyjnej | Wniosek dla naszego projektu |
|---|---|---|
| Wstęp | 11–12 | Wskazać zadanie inżynierskie |
| Teoria | 13–31 | Wyjaśnić pojęcia używane w kodzie i metrykach |
| Wymagania | 32–42 | Dodać wymagania, kryteria kontroli i scenariusze |
| Projekt | 43–50 | Pokazać przepływ danych, odpowiedzialności i wybory |
| Implementacja | 51–59 | Opisać moduły, formaty danych i odtwarzanie |
| Testy i wyniki | 60–79 | Pokazać eksperymenty, nie tylko końcową liczbę |
| Wnioski | 80–84 | Oddzielić osiągnięcia, ograniczenia i dalsze kroki |

Nie kopiowano liczby stron: inna gęstość tekstu, wykazy i zrzuty interfejsu
utrudniają bezpośrednie porównanie. Nie dodawano technologii nieobecnych
w projekcie złota. Formatka nie narzuca udowodnionej reguły dokładnie czterech
rozdziałów. Nowa wersja ma siedem: wstęp, teorię, metodykę, realizację,
wyniki, ulepszenia i wnioski. Wersja przed dostosowaniem formatowania miała 54 strony i około 15,5 tys. wyrazów; po zastosowaniu układu WTIiE ma 57 stron, bez rozszerzania treści rozdziałów.

Dopisano wymagania, potok danych, kontrakt 35 cech, przykład rachunkowy,
scenariusze testów, architekturę, pseudokod, scenariusze użycia, wszystkie
ziarna, wyniki roczne, zachowanie polityk oraz eksperymenty ulepszeń.
Wersję 32-stronicową zachowano w `Praca_Dokument/archiwum/`.

## Nowe modele i protokół

Kod: `src/gold/ulepszenia.py`, `src/gold/potwierdz_ulepszenia.py`.
Wyniki: `results/ulepszenia_20260918/`. Poprzednie 67 przebiegów zachowano.

- Etap 1: cztery warianty × trzy ziarna, po 300 tys. planowanych kroków.
- Uczenie przed 2023. Selekcja: gorsza mediana Sharpe'a z lat 2023 i 2024,
  przy medianie co najmniej 10 transakcji w każdym roku.
- Wybór zapisany przed oceną 2025. Rok 2026 nie był używany.
- Etap 2: wybrany wariant i kontrola × siedem nowych ziaren, bez strojenia.
- Łącznie 26 nowych pełnych przebiegów. Krótkie kontrole techniczne osobno.

Wspólne koszty oceny: bid/ask, prowizja 0,01% na stronę, finansowanie 0,01%
dziennie, poślizg 0,1 USD. To scenariusz, nie taryfa rzeczywistego brokera.
Ostrożny PPO: learning_rate=0.0001, n_epochs=5, clip_range=0.1, target_kl=0.02.

## Wynik i granice poprawy

Wybrano `koszty_ostrozny`. W ocenie 2025:

| Zestaw | Wariant | Mediana zwrotu | Sharpe | MDD |
|---|---|---:|---:|---:|
| Wszystkie 10 ziaren | Kontrola | −9,595% | −0,8275 | −16,270% |
| Wszystkie 10 ziaren | Ulepszenie | +7,790% | +0,6975 | −11,740% |
| Tylko 7 nowych | Kontrola | −10,06% | −0,841 | −16,55% |
| Tylko 7 nowych | Ulepszenie | −5,80% | −0,451 | −12,76% |

Poprawa względem kontroli występuje w agregatach, ale nowe ziarna nie
potwierdziły dodatniej medianowej rentowności. Ulepszenie wygrywa w 6/10 par.
Bootstrap dni 2025: dwa przedziały dodatnie, jeden ujemny, siedem obejmuje
zero; bez korekty wielokrotnych porównań. Nie wykazano uniwersalnej przewagi.
Nie porównywać wprost z główną tabelą v2: tam inne daty końca uczenia,
budżet, koszty i wybór checkpointów. Krótsza historia zaszkodziła w nowym
protokole; zachowano także jej wyniki.

## Odtworzenie

Każdy etap ma protokół, snapshot kodu, metadane, rejestry, equity i manifest.
Potwierdzenie wskazuje hash wcześniejszego wyboru. Dodanie pliku kodu zmienia
globalne pochodzenie; do dokładnego wznowienia służą odpowiednie snapshoty,
nie podmiana hashy protokołu. Odczyt wag nie wymaga ponownego uczenia.
Zestaw testów: 173 zaliczone. Wykresy dokumentu generuje
`Praca_Dokument/rozbuduj_rysunki.py`, bez uczenia.

Wskazówki implementacyjne: oficjalna dokumentacja
[Stable-Baselines3](https://stable-baselines3.readthedocs.io/en/master/guide/rl_tips.html).
Hipotezy i wyniki powyżej są własnym eksperymentem, nie twierdzeniem źródła.
