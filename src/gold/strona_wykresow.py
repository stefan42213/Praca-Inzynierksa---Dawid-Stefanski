"""Interaktywna strona z wykresami złota (D1, H4, H1, M15) i transakcjami z badania.

Bierze świece z data/processed_koncepcje (notowania Dukascopy), a brakujące
świece od końca danych badania do chwili uruchomienia dociąga prosto
z Dukascopy (cena środkowa bid/ask, tak jak w badaniu). Wskaźniki liczy
koncepcje.wskazniki_interwalu, transakcje bierze z results/koncepcje_20261114/raport.
Zapisuje jeden plik HTML z danymi w środku - można go otworzyć w przeglądarce
bez serwera albo opublikować.

Uruchomienie:
    .venv/bin/python -m src.gold.strona_wykresow --wyjscie wykresy_zlota.html
    .venv/bin/python -m src.gold.strona_wykresow --wyjscie wykresy_zlota.html --bez-dociagania
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .config import ROOT
import datetime as dt

from .interwaly import agreguj_ny, dodaj_koniec
from .koncepcje import plik, wskazniki_interwalu

WYNIKI = ROOT / "results" / "koncepcje_20261114" / "raport"
SZABLON = Path(__file__).with_name("strona_wykresow.html")
ZAKRES = {"d1": "2012-01-01", "h4": "2024-01-01", "h1": "2025-01-01", "m15": "2026-09-01"}
KOLUMNY = ["open", "high", "low", "close"]
STREFA = "Europe/Warsaw"


def czas_lokalny(index):
    """Sekundy UNIX zegara ściennego w Polsce - wykres pokaże czas polski."""
    lokalny = index.tz_convert(STREFA).tz_localize(None)
    # Indeks z parquetu bywa w mikrosekundach, a nie w nanosekundach -
    # jawna zamiana jednostki chroni przed datami z 1970 roku.
    return lokalny.as_unit("s").asi8.astype(int)


def pobierz_srodek(interwal, od, do):
    """Świece z Dukascopy jako średnia stron bid i ask - ta sama cena co w badaniu."""
    import dukascopy_python as dk
    from dukascopy_python.instruments import INSTRUMENT_FX_METALS_XAU_USD
    kod = {"h1": dk.INTERVAL_HOUR_1, "m15": dk.INTERVAL_MIN_15}[interwal]
    strony = []
    for strona in (dk.OFFER_SIDE_BID, dk.OFFER_SIDE_ASK):
        df = dk.fetch(INSTRUMENT_FX_METALS_XAU_USD, kod, strona,
                      od.to_pydatetime(), do.to_pydatetime(), max_retries=5)
        df.index = df.index.tz_convert("UTC")
        strony.append(df[KOLUMNY].astype(float))
    wspolne = strony[0].index.intersection(strony[1].index)
    return (strony[0].loc[wspolne] + strony[1].loc[wspolne]) / 2


def rynek(dociagnij=True):
    """Cztery interwały: dane badania plus (opcjonalnie) świece dociągnięte do teraz.

    Do wykresu trafiają tylko świece zamknięte. D1 i H4 dla dociągniętego
    odcinka skleja agreguj_ny z H1, z tą samą dobą 17:00-17:00 czasu
    nowojorskiego co w badaniu.
    """
    teraz = pd.Timestamp(dt.datetime.now(dt.timezone.utc)).floor("15min")
    baza = {n: plik(n) for n in ("d1", "h4", "h1", "m15")}
    koniec_badania = baza["m15"].index[-1] + pd.Timedelta("15min")
    swiece = {}
    for n in ("h1", "m15"):
        ramka = baza[n][KOLUMNY]
        if dociagnij:
            krok = pd.Timedelta("1h" if n == "h1" else "15min")
            ogon = pobierz_srodek(n, ramka.index[-1] + krok, teraz)
            ogon = ogon[(ogon.index > ramka.index[-1]) & (ogon.index + krok <= teraz)]
            ramka = pd.concat([ramka, ogon])
        ramka.attrs["interwal"] = "1h" if n == "h1" else "15min"
        swiece[n] = dodaj_koniec(ramka)
    for n, kod in (("d1", "1D"), ("h4", "4h")):
        ramka = baza[n][KOLUMNY + ["koniec"]]
        granica = ramka["koniec"].iloc[-1]
        h1 = swiece["h1"][KOLUMNY]
        ogon = h1[h1.index >= granica]
        if len(ogon):
            ogon = agreguj_ny(ogon, kod)[KOLUMNY + ["koniec"]]
            ogon = ogon[pd.DatetimeIndex(ogon["koniec"]) <= teraz]
            ramka = pd.concat([ramka, ogon])
        swiece[n] = ramka
    wynik = {n: (s, wskazniki_interwalu(s)) for n, s in swiece.items()}
    return wynik, koniec_badania


def dane_interwalu(nazwa, swiece, wsk):
    maska = swiece.index >= pd.Timestamp(ZAKRES[nazwa], tz="UTC")
    swiece, wsk = swiece[maska], wsk[maska]
    zaokr = lambda s: [None if not np.isfinite(v) else round(float(v), 3) for v in s]
    czasy = czas_lokalny(swiece.index)
    zgodne = ((wsk["przeciecie"] != 0) & (wsk["przeciecie"] == wsk["trend"])).to_numpy()
    return {
        "t": czasy.tolist(),
        "o": zaokr(swiece["open"]), "h": zaokr(swiece["high"]),
        "l": zaokr(swiece["low"]), "c": zaokr(swiece["close"]),
        "sma20": zaokr(wsk["sma20"]), "sma200": zaokr(wsk["sma200"]),
        "macd": zaokr(wsk["macd"]), "sig": zaokr(wsk["signal"]), "hist": zaokr(wsk["hist"]),
        "stan": [int(v) for v in wsk["stan"]],
        # Przecięcia MACD z linią sygnału zgodne z kierunkiem SMA20/SMA200 tego interwału.
        "syg": [[int(czasy[i]), int(wsk["przeciecie"].iloc[i])] for i in np.flatnonzero(zgodne)],
    }


def transakcje(ramie, ziarno=None, wyniki=WYNIKI):
    nazwa = ramie.replace(" ", "_").replace("+", "plus")
    if ziarno is not None:
        nazwa += "_%d" % ziarno
    wynik = []
    for okres in ("walidacja", "rekonstrukcja", "nowe"):
        plik_csv = wyniki / okres / "bazowy" / ("%s_transakcje.csv" % nazwa)
        if not plik_csv.exists():
            continue
        t = pd.read_csv(plik_csv, parse_dates=["wejscie", "wyjscie"])
        for _, w in t.iterrows():
            wynik.append({
                "we": int(czas_lokalny(pd.DatetimeIndex([w["wejscie"]]))[0]),
                "wy": int(czas_lokalny(pd.DatetimeIndex([w["wyjscie"]]))[0]),
                "k": 1 if w["kierunek"] == "długa" else -1,
                "cw": round(float(w["cena_wejscia"]), 2), "cy": round(float(w["cena_wyjscia"]), 2),
                "sl": round(float(w["stop"]), 2), "tp": round(float(w["cel"]), 2),
                "r": round(float(w["zysk_w_R"]), 2), "okres": okres,
                "kap": round(float(w["kapital_po"]), 2), "powod": str(w["powod"])})
    return wynik


def ziarno_medianowe(ramie="N+A", okres="rekonstrukcja", wyniki=WYNIKI):
    """Ziarno o medianowym zwrocie - reprezentant rodziny agentów na wykresie."""
    tabela = pd.read_csv(wyniki / "wszystkie_przebiegi.csv")
    g = tabela[(tabela["ramię"] == ramie) & (tabela.scenariusz == "bazowy")]
    if (g.okres == okres).any():
        g = g[g.okres == okres]
    g = g.sort_values("zwrot całkowity [%]")
    return int(g["ziarno"].iloc[len(g) // 2])


def stan_biezacy(dane):
    wynik = {}
    for nazwa in ("d1", "h4", "h1", "m15"):
        w = dane[nazwa][1].iloc[-1]
        wynik[nazwa.upper()] = {"stan": int(w["stan"]), "trend": int(w["trend"]), "ped": int(w["pęd"])}
    m15 = dane["m15"][0]
    ostatnia = m15.index[-1] + pd.Timedelta("15min")
    d1 = dane["d1"][0]
    cena = float(m15["close"].iloc[-1])
    # Po zamknięciu doby (np. w weekend) ostatnia świeca D1 kończy się razem z M15,
    # więc porównujemy z dobą wcześniejszą, żeby zmiana nie wychodziła zerowa.
    ostatnia_d1 = pd.Timestamp(pd.DatetimeIndex(d1["koniec"])[-1])
    odniesienie = d1["close"].iloc[-2] if ostatnia_d1 >= ostatnia else d1["close"].iloc[-1]
    zmiana = (cena / float(odniesienie) - 1) * 100
    return wynik, ostatnia.tz_convert(STREFA).strftime("%d.%m.%Y %H:%M"), round(cena, 2), round(zmiana, 2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wyjscie", type=Path, required=True)
    parser.add_argument("--raport", type=Path, default=WYNIKI)
    parser.add_argument("--bez-dociagania", action="store_true",
                        help="tylko dane badania, bez pobierania świeżych świec z Dukascopy")
    args = parser.parse_args()
    ziarno = ziarno_medianowe(wyniki=args.raport)
    rynek_dane, koniec_badania = rynek(dociagnij=not args.bez_dociagania)
    stany, chwila, cena, zmiana = stan_biezacy(rynek_dane)
    dane = {
        "swiece": {n.upper(): dane_interwalu(n, *rynek_dane[n]) for n in ("d1", "h4", "h1", "m15")},
        "transakcje": {"A-H1": transakcje("A-H1", wyniki=args.raport),
                       "N+A": transakcje("N+A", ziarno, args.raport),
                       "K-H1": transakcje("K-H1", wyniki=args.raport)},
        "ziarno": ziarno, "stany": stany, "chwila": chwila, "cena": cena, "zmiana": zmiana,
        "koniec_badania": koniec_badania.tz_convert(STREFA).strftime("%d.%m.%Y %H:%M"),
    }
    html = SZABLON.read_text(encoding="utf-8").replace(
        "/*DANE*/null", json.dumps(dane, ensure_ascii=False, separators=(",", ":")))
    args.wyjscie.write_text(html, encoding="utf-8")
    print("Zapisano %s (%.1f MB), ziarno N+A: %d, stan na %s" % (
        args.wyjscie, args.wyjscie.stat().st_size / 1e6, ziarno, chwila))


if __name__ == "__main__":
    main()
