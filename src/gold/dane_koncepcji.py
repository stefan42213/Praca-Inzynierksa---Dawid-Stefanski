"""Rozszerzony zbiór danych do badania koncepcji promotora (listopad 2026).

Składa trzy rzeczy:
  1. zamrożone dane M5 z lat 2011-07 - 2026-08 (bez zmian, wczytane z pliku),
  2. nowe dane M5 od 1 września do 13 listopada 2026 (pobierz_nowe.py),
  3. świece M15, H1, H4 i D1 sklejone z całości.

Wszystko trafia do osobnego katalogu data/processed_koncepcje. Zamrożone pliki
w data/processed zostają nietknięte, bo ich sumy kontrolne zapisano
w protokołach wcześniejszych badań.

Kontrola zgodności: świece M15 i H1 z okresu zamrożonego muszą wyjść
identyczne jak w starych plikach. Jeżeli różnią się choćby jedną liczbą,
skrypt przerywa pracę - wtedy nowe wyniki nie byłyby porównywalne ze starymi.

Uruchomienie:
    .venv/bin/python -m src.gold.dane_koncepcji
"""

import numpy as np
import pandas as pd

from .artefakty import hash_pliku, zapisz_json
from .config import DATA_PROCESSED, DATA_RAW, DATE_END, ROOT
from .data import agreguj, raport_jakosci, sprawdz_ohlc, wytnij_okres
from .interwaly import agreguj_ny
from .pobierz_nowe import KATALOG_NOWYCH, NOWE_DO

KATALOG = ROOT / "data" / "processed_koncepcje"


def wczytaj_nowa_strone(strona):
    pliki = sorted(KATALOG_NOWYCH.glob("xauusd_m5_%s_*.parquet" % strona))
    if not pliki:
        raise FileNotFoundError("Brak nowych danych; uruchom: python -m src.gold.pobierz_nowe")
    df = pd.concat([pd.read_parquet(p) for p in pliki]).sort_index()
    df = df[~df.index.duplicated(keep="first")]
    df.index = df.index.tz_convert("UTC")
    sprawdz_ohlc(df)
    return df[["open", "high", "low", "close", "volume"]]


def wczytaj_nowe_m5():
    """Te same kroki co data.wczytaj_m5, tylko dla katalogu z nowymi miesiącami."""
    bid, ask = wczytaj_nowa_strone("bid"), wczytaj_nowa_strone("ask")
    if not bid.index.equals(ask.index):
        raise ValueError("Niezgodne znaczniki bid/ask w nowych danych")
    df = pd.DataFrame(index=bid.index)
    for kolumna in ["open", "high", "low", "close", "volume"]:
        df["bid_" + kolumna] = bid[kolumna]
        df["ask_" + kolumna] = ask[kolumna]
    for kolumna in ["open", "high", "low", "close"]:
        df[kolumna] = (bid[kolumna] + ask[kolumna]) / 2
    df["volume"] = bid["volume"] + ask["volume"]
    df["spread"] = ask["close"] - bid["close"]
    skrzyzowane = ((ask[["open", "close"]] - bid[["open", "close"]]) < 0).any(axis=1)
    df = df.loc[~skrzyzowane].copy()
    df.index.name = "timestamp"
    df.attrs["interwal"] = "5min"
    df.attrs["wykluczone_ujemny_spread"] = [t.isoformat() for t in bid.index[skrzyzowane]]
    return wytnij_okres(df, DATE_END, NOWE_DO)


def sprawdz_zgodnosc(nowe, stare, nazwa):
    """Okres zamrożony musi wyjść co do liczby taki sam jak w starym pliku."""
    wspolne = wytnij_okres(nowe, None, DATE_END)
    # Ostatnia świeca przed granicą może być niepełna w starym pliku, a pełna
    # w nowym (doklejone M5 z września); porównujemy więc wszystko poza nią.
    if nazwa != "m5":
        wspolne = wspolne.iloc[:-1]
        stare = stare.iloc[:-1]
    kolumny = [k for k in stare.columns if k in wspolne.columns]
    if not wspolne.index.equals(stare.index):
        raise ValueError("%s: inne znaczniki czasu niż w zamrożonym pliku" % nazwa)
    a = wspolne[kolumny].to_numpy(dtype=float)
    b = stare[kolumny].to_numpy(dtype=float)
    if not np.array_equal(a, b, equal_nan=True):
        raise ValueError("%s: wartości różnią się od zamrożonego pliku" % nazwa)
    return len(wspolne)


def main():
    stare_m5 = pd.read_parquet(DATA_PROCESSED / "xauusd_m5.parquet")
    nowe_m5 = wczytaj_nowe_m5()
    if nowe_m5.index[0] <= stare_m5.index[-1]:
        raise ValueError("Nowe dane nachodzą na zamrożone")
    m5 = pd.concat([stare_m5, nowe_m5])
    m5.attrs["interwal"] = "5min"
    sprawdz_ohlc(m5)
    print("M5: %d świec zamrożonych + %d nowych" % (len(stare_m5), len(nowe_m5)))

    swiece = {"m5": m5, "m15": agreguj(m5, "15min"), "h1": agreguj(m5, "1h"),
              "h4": agreguj_ny(m5, "4h"), "d1": agreguj_ny(m5, "1D")}
    kontrola = {}
    for nazwa in ("m5", "m15", "h1"):
        stare = pd.read_parquet(DATA_PROCESSED / ("xauusd_%s.parquet" % nazwa))
        kontrola[nazwa] = sprawdz_zgodnosc(swiece[nazwa], stare, nazwa)
        print("zgodność %s z zamrożonym plikiem: %d świec identycznych" % (nazwa, kontrola[nazwa]))

    KATALOG.mkdir(parents=True, exist_ok=True)
    for nazwa, ramka in swiece.items():
        ramka.to_parquet(KATALOG / ("xauusd_%s.parquet" % nazwa))
        print("%-4s %7d świec, %s - %s" % (nazwa, len(ramka), ramka.index[0], ramka.index[-1]))

    raport_jakosci(nowe_m5).to_csv(KATALOG / "jakosc_nowych_m5.csv")
    d1 = swiece["d1"]
    zapisz_json(KATALOG / "opis.json", {
        "nowe_od": str(nowe_m5.index[0]), "nowe_do": str(nowe_m5.index[-1]),
        "nowych_m5": len(nowe_m5),
        "wykluczone_nowe_m5": nowe_m5.attrs["wykluczone_ujemny_spread"],
        "zgodnosc_z_zamrozonymi": kontrola,
        "d1_swiec": len(d1), "d1_niepelne_ponizej_200_m5": int((d1.liczba_m5 < 200).sum()),
        "h4_swiec": len(swiece["h4"]),
        "sha256": {p.name: hash_pliku(p) for p in sorted(KATALOG.glob("*.parquet"))},
        "surowe_nowe_sha256": {p.name: hash_pliku(p) for p in sorted(KATALOG_NOWYCH.glob("*.parquet"))},
    })


if __name__ == "__main__":
    main()
