# Dostosowanie formatowania do WTIiE

Data: 18.09.2026. Zakres: wyłącznie skład dokumentu, bez zmian kodu modeli,
wyników badań i treści rozdziałów.

Wzorzec: `Wymogi/formatka_pracy_dyplomowej_WTIiE.pdf` oraz dostarczone
pliki `style.tex`, `front.tex`, `MSc.tex` i `back.tex`.

## Zastosowany układ

- Klasa memoir, A4, jednostronnie, rozmiar podstawowy 12 pt, interlinia 1,3.
- Blok tekstu 16 × 23 cm, prawy margines 2 cm, geometria według formatki.
- Rodzina bezszeryfowa Latin Modern Sans, odpowiednik domyślnej rodziny
  bezszeryfowej wzorca dla kompilacji Unicode/XeTeX.
- Logo u góry strony tytułowej, bloki tytułów PL/EN, autora i promotora.
- Metryki PL/EN: dane ogólne oraz dane pracy, dwie kolumny 3 i 12 cm.
- Nagłówki rozdziałów z dwiema liniami poziomymi; rozmiary nagłówków według wzoru.
- Wcięcia pierwszych akapitów, spis treści do poziomu podpodrozdziałów.
- Ciągła numeracja arabska; strona tytułowa liczona, bez widocznego numeru.
  Numery w stopce, bez bieżących nagłówków. Nie przeniesiono dodatkowego
  przesunięcia licznika stron z pliku przykładowego.
- Bibliografia oraz osobne spisy rysunków i tabel.

## Dostosowania techniczne i kontrola

Tabele metryk nie mają dodatkowego wcięcia akapitowego, aby nie wychodziły
poza blok tekstu. Szerokość tytułu na okładce uwzględnia wcięcie i odstępy
tabeli; tekst jest wyrównany do lewej, bez dzielenia wyrazów na okładce.
Zmniejszono odstęp między pozycjami bibliografii, aby ostatnia pozycja
nie tworzyła osobnej, niemal pustej strony. Zachowano 18 pozycji.

Końcowy dokument ma 57 stron i siedem rozdziałów. Sprawdzono render stron,
metryki, okładkę, tabele, wykresy, numerację i spisy. Kompilacja nie zgłasza
przekroczeń szerokości, brakujących znaków ani niezdefiniowanych odwołań.
Pozostaje informacyjne ostrzeżenie o wersji PDF osadzonego oryginalnego logo
(1.6 wobec domyślnego wyjścia 1.5); logo jest poprawnie widoczne w renderze.

Poprzedni PDF zachowano w `Praca_Dokument/archiwum/przed_formatowaniem_54_strony.pdf`.
Plik końcowy: `output/pdf/Praca_Inzynierska_Dawid_Stefanski.pdf`.

To potwierdzenie zgodności składu z dostarczonym wzorem, nie formalna akceptacja
promotora ani potwierdzenie danych z APD. Opis pracy w metryce zachowuje treść
dotychczasowego opracowania; przed złożeniem należy porównać go z wpisem APD.
