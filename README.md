# Handel automatyczny na rynku złota

Kod, wyniki i tekst pracy inżynierskiej „Badanie skuteczności algorytmów handlu
automatycznego na rynku złota” (Politechnika Bydgoska, Wydział Telekomunikacji,
Informatyki i Elektrotechniki, kierunek Informatyka stosowana).

## Co gdzie jest

| folder | zawartość |
|---|---|
| [`praca/`](praca/) | PDF pracy |
| [`src/gold/`](src/gold/) | kod: dane, wskaźniki, silnik transakcji, środowisko RL, badania |
| [`tests/`](tests/) | testy (227, pytest) |
| [`wyniki/`](wyniki/) | tabele wyników, z których pochodzą liczby w pracy |
| [`aplikacja/`](aplikacja/) | strona z rankingiem modeli i odtwarzaniem ich transakcji |
| [`dokumentacja/`](dokumentacja/) | opis kodu i kolejnych etapów badania |

## Co porównano

Na notowaniach złota XAU/USD z Dukascopy porównano:

- system oparty na wskaźnikach (MACD z filtrami EMA, RSI i ATR, warianty V0–V3),
- agenta uczenia ze wzmocnieniem (PPO, Stable-Baselines3),
- algorytm SMA–MACD z kierunkiem z wykresu dziennego (A-H1) i jego połączenie z agentem,
- strategię „kup i trzymaj”.

Wszystkie podejścia korzystają z tego samego silnika transakcji: ceny bid/ask,
stop i cel liczone z ATR, ryzyko 1% rachunku, koszty transakcyjne.

## Najważniejsze wyniki

- Żadne z podejść nie miało przewagi, która powtarzałaby się w kolejnych okresach.
- W styczniu–sierpniu 2026 system V3 zarobił 4,63%, a środkowy agent PPO 6,13% przy
  większym obsunięciu. Różnice mieszczą się w niepewności oszacowania.
- Na nowych danych z września–listopada 2026 (złoto −12,8%) algorytm A-H1 zarobił 7,17%
  z ośmiu transakcji, ale prosty filtr kierunku z wykresu dziennego zarobił jeszcze więcej.

Szczegóły i ograniczenia są w [pracy](praca/) i w [dokumentacji](dokumentacja/).

## Aplikacja

Folder `aplikacja/` to statyczna strona (`index.html` i `dane.json`). Można w niej
wybrać dowolny z 67 modeli z rankingu i obejrzeć, jak świeca po świecy otwiera
i zamyka pozycje. Strona tylko odtwarza zapisane wyniki, niczego nie liczy od nowa.

Podgląd na komputerze:

```sh
cd aplikacja && python3 -m http.server 8000
# potem http://localhost:8000
```

## Uruchomienie kodu

Potrzebny jest Python 3.12.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest -q
```

Testy działają bez danych, wtedy kilka z nich zostaje pominiętych. Notowania
(ok. 0,5 GB) i pełne wyniki z modelami (ok. 340 MB) nie są w repozytorium.
Notowania pobiera się z Dukascopy (pełna historia od 2011 roku pobiera się długo):

```sh
.venv/bin/python -m src.gold.download          # świece M5 bid i ask
.venv/bin/python -m src.gold.przygotuj_dane    # łączenie stron i agregacja do M15 i H1
.venv/bin/python -m src.gold.pobierz_nowe      # dane od 1.09.2026
.venv/bin/python -m src.gold.dane_koncepcji    # świece D1 i H4
```

Polecenia do powtórzenia badań są w
[`dokumentacja/20_uruchamianie_i_archiwa.md`](dokumentacja/20_uruchamianie_i_archiwa.md).

> To symulacja na danych historycznych. Kod nie łączy się z brokerem i nie składa
> prawdziwych zleceń. Wyniki nie są rekomendacją inwestycyjną.

## Autor

Dawid Stefański
