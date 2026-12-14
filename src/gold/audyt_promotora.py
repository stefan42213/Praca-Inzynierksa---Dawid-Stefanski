"""Uzupełnienie audytu: straty, warstwy filtrów i krótszy zakres rozwojowy.

Nie wybiera parametrów na podstawie 2025 ani 2026. Jest analizą retrospektywną,
a nie dowodem, że historycznie odkrywano filtry właśnie w tej kolejności.
"""

import pandas as pd

from .badanie_systemu import wczytaj, zbadaj, porownaj_wygrane_z_przegranymi
from .config import RESULTS
from .data import czy_w_sesji


def main():
    katalog = RESULTS / "raport" / "audyt_promotora"
    katalog.mkdir(parents=True, exist_ok=True)
    podsumowanie = []
    for interwal, stop in [("M15", 2), ("H1", 4)]:
        for zakres, od in [("rozszerzony", "2011-07-01"), ("podstawowy", "2021-07-01")]:
            swiece, m5 = wczytaj(interwal, od, "2025-01-01")
            miary, rejestry, _ = zbadaj(swiece, m5, interwal, stop)
            for wariant, metryki in miary.items():
                podsumowanie.append({"interwal": interwal, "zakres": zakres,
                                     "wariant": wariant, **metryki.to_dict()})
            for wariant, transakcje in rejestry.items():
                prefiks = f"{zakres}_{interwal}_{wariant}"
                transakcje.to_csv(katalog / f"{prefiks}_transakcje.csv", index=False)
                transakcje.nsmallest(15, "zysk").to_csv(katalog / f"{prefiks}_straty_USD.csv", index=False)
                transakcje.nsmallest(15, "zysk_w_R").to_csv(katalog / f"{prefiks}_straty_R.csv", index=False)
                porownaj_wygrane_z_przegranymi(transakcje).to_csv(katalog / f"{prefiks}_cechy.csv")
                if len(transakcje):
                    assert czy_w_sesji(pd.DatetimeIndex(pd.to_datetime(transakcje.wejscie, utc=True))).all()
            print(f"Gotowe: {zakres} {interwal}", flush=True)
    pd.DataFrame(podsumowanie).to_csv(katalog / "warstwy_i_zakresy.csv", index=False)


if __name__ == "__main__":
    main()
