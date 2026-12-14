# Wyniki

Kopie tabel z zamrożonych wyników badań. Z nich pochodzą liczby w tabelach
i tekście pracy. Pełne katalogi z modelami, krzywymi kapitału i rejestrami
transakcji (ok. 340 MB) zostają lokalnie w `results/`.

| folder | część pracy | skopiowane z |
|---|---|---|
| `1_badanie_glowne/` | rozdz. 5: system V0–V3, agent PPO, okna kroczące, koszty | `results/poprawka_sharpe_20260929/raport/`, `results/v2/system_*.csv` |
| `2_usprawnienia/` | rozdz. 6: uczenie z kosztami i ostrożniejsze PPO | `results/ulepszenia_20260918/pelne/`, `.../potwierdzenie/` |
| `3_rozszerzenie/` | rozdz. 7: A-H1, agent N, hybryda N+A, zgodność interwałów | `results/koncepcje_20261114/raport/`, `.../rozwoj/` |
| `4_analiza_po_fakcie/` | rozdz. 7: linia sygnału i zgodność trzech interwałów | `results/koncepcje_po_fakcie_20261115/raport/` |

Najważniejsze pliki:

- `wszystkie_przebiegi.csv` – każdy model, okres i scenariusz kosztów w jednym wierszu,
- `porownanie_mediany.csv`, `mediany.csv` – mediany po ziarnach,
- `sparowane_przedzialy_95.csv`, `porownania_sparowane.csv` – przedziały z bootstrapu,
- `3_rozszerzenie/protokol_zamrozenia.json` – protokół zapisany 14.11.2026 przed oceną
  nowych danych (sumy kontrolne kodu, danych i modeli).

Zwroty i obsunięcia są w procentach, a „bazowy” oznacza scenariusz z samym spreadem
z notowań, bez prowizji, finansowania i poślizgu.
