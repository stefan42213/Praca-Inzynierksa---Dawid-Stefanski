# Dokumentacja części projektowej

> ARCHIWUM SPRZED AUDYTU v2. Liczby i opisy poniżej nie są aktualnymi wynikami.
> Poprawiono m.in. chronologię nagród, wycenę otwartych pozycji i metryki.
> Aktualny punkt wejścia: [audyt](13_audyt_2026_09_17.md),
> [przewodnik po kodzie](14_przewodnik_po_kodzie_v2.md), `results/v2/raport/`.
> Nie przenosić wniosków liczbowych z tego pliku do pracy.

Te pliki opisują, co robi kod i **dlaczego akurat tak**. Są pisane jako materiał
do przepisania do pracy inżynierskiej, więc zawierają wzory, uzasadnienia decyzji
i konkretne liczby z uruchomień — a nie samą listę funkcji.

## Spis

| Plik | Zawartość | Odpowiada zadaniu z karty |
|------|-----------|---------------------------|
| `01_dane.md` | źródło danych, pobieranie, weryfikacja jakości, agregacja, filtr sesji | 2 |
| `02_wskazniki.md` | wzory wskaźników i uzasadnienie ich doboru | 4 |
| `03_symulacja.md` | silnik symulacji, model kosztów, zarządzanie ryzykiem | 3 |
| `05_metryki_i_testy_srodowiska.md` | miary skuteczności, agenci kontrolni, benchmark | 3 |
| `06_system_wskaznikowy.md` | reguły systemu, warianty V0–V3, pętla badawcza, wrażliwość na koszty | 4 |
| `07_srodowisko_rl.md` | środowisko gymnasium, obserwacje, nagroda, trening PPO | 5 |
| `08_porownanie_i_wnioski.md` | wyniki na zbiorze testowym, istotność, wnioski, ograniczenia | 6, 7 |
| `09_walidacja_kroczaca.md` | rozszerzenie: osiem okien zamiast jednego podziału | — |
| `10_mapa_pracy.md` | co z czego napisać: mapa dokumentacji na rozdziały pracy | 8 |
| `11_audyt_kompletnosci.md` | co z karty, planu i literatury zrobiono, a czego nie | — |
| `12_trening_wieloinstrumentowy.md` | rozszerzenie: nauka na trzech instrumentach, handel złotem | — |
| `04_stan_i_nastepne_kroki.md` | stan prac, plan na kolejne miesiące, decyzje do potwierdzenia | — |

## Stan na teraz

Szczegóły w `04_stan_i_nastepne_kroki.md` — tam jest aktualny stan, plan na kolejne
miesiące i lista decyzji do potwierdzenia u promotora.

## Jak to jest zbudowane

```
src/gold/
    config.py          wszystkie ustawienia w jednym miejscu
    download.py        pobieranie danych z Dukascopy
    data.py            wczytywanie, agregacja świec, filtr sesji, raport jakości
    indicators.py      EMA, MACD, RSI, ATR
    symulacja.py       silnik symulacji handlu
    metryki.py         miary skuteczności i porównywanie podejść
    testy_srodowiska.py agenci kontrolni i benchmark "kup i trzymaj"
    system.py          reguły systemu wskaźnikowego, warianty V0-V3
    badanie_systemu.py pętla badawcza na zbiorze uczącym
    srodowisko.py      środowisko gymnasium dla agenta
    trening.py         trening PPO na wielu ziarnach losowych
    porownanie.py      badania porównawcze na zbiorze testowym
    walidacja_kroczaca.py  osiem okien treningowo-testowych zamiast jednego
    dlugosc_treningu.py    badanie kontrolne: czy 300 tys. kroków wystarcza
    trening_finalny.py     wersja końcowa: 10 ziaren, wybór modelu na walidacji
    porownanie_nagrod.py   zwykła nagroda kontra różnicowy wskaźnik Sharpe'a
    srodowisko_wielo.py    nauka na kilku instrumentach, handel wyłącznie złotem
    trening_wielo.py       trening wieloinstrumentowy i porównanie z jednoinstrumentowym
    przygotuj_dane.py  skrypt: dane surowe -> gotowe zbiory + raport + wykres
tests/                 136 testów
```

Cały projekt stoi na Pythonie 3.12, z zamrożonymi wersjami bibliotek
w `requirements.txt`. Odtwarzalność jest tu istotna: praca ma dać się powtórzyć,
a wyniki uczenia ze wzmocnieniem i tak zależą od ziarna losowego, więc reszta
otoczenia musi być stała.
