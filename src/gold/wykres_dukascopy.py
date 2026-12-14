"""Wykres zgodności interwałów D1 / H4 / H1 / M15 prosto z notowań Dukascopy.

Promotor pokazał w mailu, jak na parze EURGBP te same zdarzenia układają się
jednocześnie na wykresie dziennym, czterogodzinnym i godzinowym. Ten skrypt
rysuje dokładnie taki zestaw dla dowolnego instrumentu z Dukascopy:

    - świece, SMA(20) i SMA(200) na każdym interwale,
    - pod spodem MACD(12, 26, 9): linia, sygnał i histogram,
    - tło zielone, gdy interwał jest w stanie "byczym" (SMA20 > SMA200
      i MACD > sygnał), czerwone w stanie "niedźwiedzim", białe przy braku zgody,
    - trójkąty w miejscach przecięcia MACD z sygnałem zgodnego z trendem.

Na górze wypisuje, czy w ostatniej zamkniętej świecy występuje pełna zgodność
wszystkich czterech interwałów, czyli warunek koncepcji 3.

Dane: świece godzinowe (do budowy H1, H4 i D1) i 15-minutowe ze strony bid.
Dobę liczymy od 17:00 do 17:00 czasu nowojorskiego, tak samo jak w badaniu.

Uruchomienie:
    .venv/bin/python -m src.gold.wykres_dukascopy                     # złoto, dziś
    .venv/bin/python -m src.gold.wykres_dukascopy --instrument EURGBP
    .venv/bin/python -m src.gold.wykres_dukascopy --na-dzien 2026-11-06
"""

import argparse
import datetime as dt

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import numpy as np
import pandas as pd

import dukascopy_python as dk
from dukascopy_python import instruments as dk_instrumenty

from .config import ROOT
from .interwaly import agreguj_ny
from .koncepcje import wskazniki_interwalu

INSTRUMENTY = {
    "XAUUSD": "INSTRUMENT_FX_METALS_XAU_USD",
    "EURGBP": "INSTRUMENT_FX_CROSSES_EUR_GBP",
    "EURUSD": "INSTRUMENT_FX_MAJORS_EUR_USD",
    "GBPUSD": "INSTRUMENT_FX_MAJORS_GBP_USD",
    "XAGUSD": "INSTRUMENT_FX_METALS_XAG_USD",
}
KATALOG = ROOT / "results" / "wykresy_dukascopy"
NAZWY = {"d1": "D1", "h4": "H4", "h1": "H1", "m15": "M15"}
ZIELONY, CZERWONY = "#2e7d32", "#c62828"


def pobierz(instrument, interwal, od, do):
    """Świece strony bid z Dukascopy; daty podajemy w UTC, żeby nic nie ucięło."""
    symbol = getattr(dk_instrumenty, INSTRUMENTY[instrument])
    df = dk.fetch(symbol, interwal, dk.OFFER_SIDE_BID,
                  od.to_pydatetime(), do.to_pydatetime(), max_retries=5)
    df.index = df.index.tz_convert("UTC")
    df = df[(df.index >= od) & (df.index < do)]
    return df[["open", "high", "low", "close", "volume"]].astype(float)


def przygotuj(instrument, chwila):
    """Cztery interwały ze wskaźnikami; tylko świece zamknięte przed `chwila`.

    D1 potrzebuje 200 dni handlowych na SMA(200) i jeszcze trochę zapasu,
    stąd ponad rok świec godzinowych. M15 wystarczy kilkanaście dni.
    """
    h1 = pobierz(instrument, dk.INTERVAL_HOUR_1, chwila - pd.Timedelta(days=420), chwila)
    h1.attrs["interwal"] = "1h"
    m15 = pobierz(instrument, dk.INTERVAL_MIN_15, chwila - pd.Timedelta(days=21), chwila)
    m15.attrs["interwal"] = "15min"
    swiece = {
        "d1": agreguj_ny(h1, "1D"),
        "h4": agreguj_ny(h1, "4h"),
        "h1": h1.assign(koniec=h1.index + pd.Timedelta("1h")),
        "m15": m15.assign(koniec=m15.index + pd.Timedelta("15min")),
    }
    wynik = {}
    for nazwa, ramka in swiece.items():
        zamkniete = ramka[pd.DatetimeIndex(ramka["koniec"]) <= chwila]
        wynik[nazwa] = (zamkniete, wskazniki_interwalu(zamkniete))
    return wynik


def rysuj_swiece(ax, swiece):
    x = np.arange(len(swiece))
    szerokosc = 0.6
    for i, (o, h, l, c) in enumerate(swiece[["open", "high", "low", "close"]].to_numpy()):
        kolor = ZIELONY if c >= o else CZERWONY
        ax.vlines(i, l, h, color=kolor, linewidth=0.8)
        ax.add_patch(Rectangle((i - szerokosc / 2, min(o, c)), szerokosc,
                               max(abs(c - o), 1e-9), color=kolor))
    ax.set_xlim(-1, len(x))


def rysuj_interwal(ax_cena, ax_macd, swiece, wsk, nazwa, ile):
    swiece, wsk = swiece.iloc[-ile:], wsk.iloc[-ile:]
    x = np.arange(len(swiece))
    for i, stan in enumerate(wsk["stan"].to_numpy()):
        if stan != 0:
            kolor = ZIELONY if stan > 0 else CZERWONY
            ax_cena.axvspan(i - 0.5, i + 0.5, color=kolor, alpha=0.07, linewidth=0)
    rysuj_swiece(ax_cena, swiece)
    ax_cena.plot(x, wsk["sma20"], color="#1565c0", linewidth=1.2, label="SMA(20)")
    ax_cena.plot(x, wsk["sma200"], color="#ef6c00", linewidth=1.4, label="SMA(200)")
    zgodne = (wsk["przeciecie"] != 0) & (wsk["przeciecie"] == wsk["trend"])
    for i in np.flatnonzero(zgodne.to_numpy()):
        w_gore = wsk["przeciecie"].iloc[i] > 0
        y = swiece["low"].iloc[i] if w_gore else swiece["high"].iloc[i]
        ax_cena.scatter(i, y, marker="^" if w_gore else "v", s=60, zorder=5,
                        color=ZIELONY if w_gore else CZERWONY, edgecolor="black", linewidth=0.5)
    ostatni = wsk.iloc[-1]
    opis_stanu = {1: "stan byczy", -1: "stan niedźwiedzi", 0: "brak zgody"}[int(ostatni["stan"])]
    trend = "SMA20 > SMA200" if ostatni["trend"] > 0 else "SMA20 < SMA200"
    ped = "MACD > sygnał" if ostatni["pęd"] > 0 else "MACD < sygnał"
    ax_cena.set_title("%s: %s, %s, %s" % (NAZWY[nazwa], trend, ped, opis_stanu),
                      fontsize=10, loc="left")
    ax_cena.legend(loc="upper left", fontsize=7)
    ax_cena.grid(alpha=0.25)
    ax_macd.bar(x, wsk["hist"], color=np.where(wsk["hist"] >= 0, ZIELONY, CZERWONY), alpha=0.5)
    ax_macd.plot(x, wsk["macd"], color="#1565c0", linewidth=1.0, label="MACD")
    ax_macd.plot(x, wsk["signal"], color="#ef6c00", linewidth=1.0, label="sygnał")
    ax_macd.axhline(0, color="black", linewidth=0.6)
    ax_macd.legend(loc="upper left", fontsize=7)
    ax_macd.grid(alpha=0.25)
    krok = max(1, len(swiece) // 6)
    lokalne = swiece.index.tz_convert("Europe/Warsaw")
    format_daty = "%d.%m" if nazwa in ("d1", "h4") else "%d.%m %H:%M"
    ax_macd.set_xticks(x[::krok])
    ax_macd.set_xticklabels([t.strftime(format_daty) for t in lokalne[::krok]], fontsize=7)
    ax_cena.tick_params(labelbottom=False)
    return int(ostatni["stan"])


def narysuj(instrument, chwila, ile=120, plik=None):
    dane = przygotuj(instrument, chwila)
    fig = plt.figure(figsize=(16, 12))
    siatka = fig.add_gridspec(2, 2, hspace=0.18, wspace=0.12, top=0.90, bottom=0.04)
    stany = {}
    for k, nazwa in enumerate(["d1", "h4", "h1", "m15"]):
        wiersz, kolumna = divmod(k, 2)
        komorka = siatka[wiersz, kolumna].subgridspec(2, 1, height_ratios=[3, 1], hspace=0.05)
        ax_cena = fig.add_subplot(komorka[0])
        ax_macd = fig.add_subplot(komorka[1], sharex=ax_cena)
        stany[nazwa] = rysuj_interwal(ax_cena, ax_macd, *dane[nazwa], nazwa, ile)
    wartosci = set(stany.values())
    if len(wartosci) == 1 and 0 not in wartosci:
        werdykt = "PEŁNA ZGODNOŚĆ D1 = H4 = H1 = M15 (%s)" % ("długie" if stany["d1"] > 0 else "krótkie")
    else:
        liczby = [sum(1 for s in stany.values() if s == w) for w in (1, -1, 0)]
        werdykt = ("brak pełnej zgodności (byczych: %d, niedźwiedzich: %d, bez zgody: %d)"
                   % tuple(liczby))
    ostatnia = pd.Timestamp(dane["m15"][0]["koniec"].iloc[-1]).tz_convert("Europe/Warsaw")
    fig.suptitle("%s, Dukascopy (bid), ostatnia zamknięta świeca M15: %s czasu polskiego\n%s"
                 % (instrument, ostatnia.strftime("%d.%m.%Y %H:%M"), werdykt), fontsize=13)
    KATALOG.mkdir(parents=True, exist_ok=True)
    plik = plik or KATALOG / ("%s_%s.png" % (instrument.lower(), chwila.strftime("%Y%m%d_%H%M")))
    fig.savefig(plik, dpi=130, bbox_inches="tight")
    plt.close(fig)
    return plik, stany, werdykt


def szukaj_zgodnosci(instrument, od, do):
    """Godziny, w których wszystkie cztery interwały są w tym samym stanie.

    Dla każdej zamkniętej świecy H1 bierzemy stany D1, H4 i M15 znane w chwili
    jej zamknięcia (funkcja przenies), więc wynik nie korzysta z przyszłości.
    """
    from .interwaly import przenies
    dane = przygotuj(instrument, do)
    h1, h1_wsk = dane["h1"]
    siatka = h1_wsk[h1.index >= od].copy()
    for nazwa in ("d1", "h4", "m15"):
        siatka["stan_" + nazwa] = przenies(dane[nazwa][1], siatka, ["stan"])["stan"].to_numpy()
    zgodne = ((siatka["stan"] != 0) & (siatka["stan"] == siatka["stan_d1"])
              & (siatka["stan"] == siatka["stan_h4"]) & (siatka["stan"] == siatka["stan_m15"]))
    wynik = siatka.loc[zgodne, ["stan", "przeciecie"]]
    wynik.index = wynik.index.tz_convert("Europe/Warsaw")
    return wynik, len(siatka)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--instrument", default="XAUUSD", choices=sorted(INSTRUMENTY))
    parser.add_argument("--na-dzien", help="data i godzina (czas polski), np. 2026-11-06 12:00")
    parser.add_argument("--swiec", type=int, default=120, help="ile świec pokazać na każdym interwale")
    parser.add_argument("--szukaj-od", help="wypisz godziny pełnej zgodności od tej daty do --na-dzien")
    args = parser.parse_args()
    if args.szukaj_od:
        od = pd.Timestamp(args.szukaj_od, tz="Europe/Warsaw").tz_convert("UTC")
        do = (pd.Timestamp(args.na_dzien, tz="Europe/Warsaw").tz_convert("UTC") if args.na_dzien
              else pd.Timestamp(dt.datetime.now(dt.timezone.utc)).floor("15min"))
        wynik, ile = szukaj_zgodnosci(args.instrument, od, do)
        print("Świec H1: %d, z pełną zgodnością: %d" % (ile, len(wynik)))
        print(wynik.to_string())
        return
    if args.na_dzien:
        chwila = pd.Timestamp(args.na_dzien, tz="Europe/Warsaw").tz_convert("UTC")
    else:
        chwila = pd.Timestamp(dt.datetime.now(dt.timezone.utc)).floor("15min")
    plik, stany, werdykt = narysuj(args.instrument, chwila, args.swiec)
    print("Stany:", {NAZWY[k]: v for k, v in stany.items()})
    print(werdykt)
    print("Wykres:", plik)


if __name__ == "__main__":
    main()
