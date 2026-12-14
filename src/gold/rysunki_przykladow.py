"""Rysunki z przykładami do rozdziałów 1, 2, 5 i 7 pracy.

Niczego nie liczy od nowa: bierze świece z data/processed_koncepcje (cena
środkowa bid/ask), wskaźniki z indicators.py i koncepcje.py oraz gotowe
rejestry transakcji z results/. Zamrożone wyniki zostają bez zmian.

    okresy       cena złota 2011-2026 i podział na okresy badania (rozdz. 1)
    macd         przecięcia MACD z linią sygnału na H1 i filtr EMA200 (rozdz. 2)
    transakcja   wejście, stop i cel jednej transakcji V3 (rozdz. 2)
    luka         transakcja V0 zamknięta po luce weekendowej (rozdz. 5)
    v3_ppo       wejścia V3 i agenta PPO w czerwcu 2026 (rozdz. 5)
    ah1_nowe     transakcje A-H1 na nowych danych 09-11.2026 (rozdz. 7)

Uruchomienie:
    .venv/bin/python -m src.gold.rysunki_przykladow
"""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .config import ROOT
from .indicators import atr, ema, macd
from .koncepcje import plik, wskazniki

# Rysunki trafiają do folderu z tekstem pracy, jeśli leży obok repozytorium;
# po samym sklonowaniu kodu zapisują się w results/rysunki_pracy.
_PRACA = ROOT.parent / "Praca_Dokument" / "wygenerowane"
DOKUMENT = _PRACA if _PRACA.parent.exists() else ROOT / "results" / "rysunki_pracy"
RAPORT = ROOT / "results" / "koncepcje_20261114" / "raport"
ZIELONY, CZERWONY, NIEBIESKI, POMARANCZ = "#2e7d32", "#c62828", "#1565c0", "#ef6c00"
SZARY, FIOLET = "#757575", "#6a1b9a"
STREFA = "Europe/Warsaw"
plt.rcParams.update({"font.size": 9, "axes.titlesize": 10, "axes.spines.top": False,
                     "axes.spines.right": False})


def pl(v, miejsc=2):
    """Liczba z przecinkiem dziesiętnym, jak w tekście pracy."""
    return ("%.*f" % (miejsc, v)).replace(".", ",").replace("-", "−")


def transakcje_slownie(n):
    if n == 1:
        return "1 transakcja"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return "%d transakcje" % n
    return "%d transakcji" % n


def wycinek(ramka, od, do):
    return ramka[(ramka.index >= pd.Timestamp(od, tz="UTC")) & (ramka.index < pd.Timestamp(do, tz="UTC"))]


def swiece(ax, df, szerokosc=0.6):
    """Świece rysowane na osi numerów świec, żeby weekendy nie robiły dziur."""
    for i, (o, h, l, c) in enumerate(df[["open", "high", "low", "close"]].to_numpy()):
        kolor = ZIELONY if c >= o else CZERWONY
        ax.vlines(i, l, h, color=kolor, linewidth=0.7)
        ax.add_patch(plt.Rectangle((i - szerokosc / 2, min(o, c)), szerokosc, max(abs(c - o), 1e-9),
                                   color=kolor, linewidth=0))
    ax.set_xlim(-1, len(df))


def os_dat(ax, index, ile=7, fmt="%d.%m", strefa=STREFA):
    krok = max(1, len(index) // ile)
    pozycje = np.arange(0, len(index), krok)
    lokalne = index.tz_convert(strefa)
    ax.set_xticks(pozycje)
    ax.set_xticklabels([lokalne[p].strftime(fmt) for p in pozycje])


def pozycja(index, chwila):
    """Numer świecy, w której wypadła dana chwila (świeca zaczyna się nie później)."""
    return int(np.searchsorted(index, pd.Timestamp(chwila), side="right") - 1)


def transakcja(ax, index, t, kolor_we, rozmiar=55, poziomy=True):
    a, b = pozycja(index, t["wejscie"]), pozycja(index, t["wyjscie"])
    dluga = t["kierunek"] == "długa"
    krok = index[-1] - index[-2]
    poza_oknem = pd.Timestamp(t["wyjscie"]) >= index[-1] + krok
    if poziomy:
        ax.hlines(t["stop"], a, b, color=CZERWONY, linewidth=1, linestyles="--")
        ax.hlines(t["cel"], a, b, color=ZIELONY, linewidth=1, linestyles="--")
    ax.scatter(a, t["cena_wejscia"], marker="^" if dluga else "v", s=rozmiar, color=kolor_we,
               edgecolor="black", linewidth=0.5, zorder=5)
    if not poza_oknem:
        ax.scatter(b, t["cena_wyjscia"], marker="o", s=rozmiar * 0.6, zorder=5,
                   color=ZIELONY if t["zysk_w_R"] > 0 else CZERWONY, edgecolor="black", linewidth=0.5)


def zapisz(fig, nazwa):
    DOKUMENT.mkdir(parents=True, exist_ok=True)
    fig.savefig(DOKUMENT / nazwa, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print("Zapisano", DOKUMENT / nazwa)


def rejestr(sciezka):
    return pd.read_csv(sciezka, parse_dates=["wejscie", "wyjscie"])


def rysunek_okresy():
    d1 = plik("d1")
    d1 = d1[d1.index >= pd.Timestamp("2011-07-01", tz="UTC")]
    fig, ax = plt.subplots(figsize=(9, 3.4))
    x = d1.index.tz_convert(STREFA).tz_localize(None)
    okresy = [("2011-07-01", "2025-01-01", "#dde2e6", "uczenie agentów i część rozwojowa algorytmów"),
              ("2025-01-01", "2026-01-01", "#bbdefb", "walidacja 2025 (wybór modeli)"),
              ("2026-01-01", "2026-09-01", "#ffe0b2", "rekonstrukcja 01–08.2026"),
              ("2026-09-01", "2026-11-14", "#c8e6c9", "nowe dane 09–11.2026")]
    for od, do, kolor, opis in okresy:
        ax.axvspan(pd.Timestamp(od), pd.Timestamp(do), color=kolor, linewidth=0, label=opis)
    ax.axvline(pd.Timestamp("2021-07-01"), color=SZARY, linestyle=":", linewidth=1,
               label="początek zakresu podstawowego (07.2021)")
    ax.plot(x, d1["close"], color="#3e2723", linewidth=0.9)
    ax.set_ylabel("USD za uncję")
    ax.set_xlim(x[0], x[-1])
    ax.grid(axis="y", alpha=0.3)
    ax.legend(loc="upper left", fontsize=7.5, frameon=False)
    zapisz(fig, "przyklad_okresy.png")


def rysunek_macd(od="2026-01-20", do="2026-01-28"):
    h1 = plik("h1")
    wsk = macd(h1["close"]).assign(ema200=ema(h1["close"], 200))
    df, w = wycinek(h1, od, do), wycinek(wsk, od, do)
    fig, (ax, axm) = plt.subplots(2, 1, figsize=(9, 5), sharex=True, gridspec_kw={"height_ratios": [2.2, 1]})
    swiece(ax, df)
    x = np.arange(len(df))
    ax.plot(x, w["ema200"], color=POMARANCZ, linewidth=1.3, label="EMA(200) z H1")
    axm.bar(x, w["hist"], color=np.where(w["hist"] >= 0, ZIELONY, CZERWONY), alpha=0.45, label="histogram")
    axm.plot(x, w["macd"], color=NIEBIESKI, linewidth=1.1, label="linia MACD")
    axm.plot(x, w["signal"], color=POMARANCZ, linewidth=1.1, label="linia sygnału")
    axm.axhline(0, color="black", linewidth=0.5)
    poprzedni = wsk["hist"].shift(1).reindex(w.index)
    for i, (h, p, c, e) in enumerate(zip(w["hist"], poprzedni, df["close"], w["ema200"])):
        if h > 0 >= p or h < 0 <= p:
            w_gore = h > 0
            zgodne = (c > e) == w_gore
            ax.scatter(i, df["low"].iloc[i] - 8 if w_gore else df["high"].iloc[i] + 8,
                       marker="^" if w_gore else "v", s=45, zorder=5,
                       color=(ZIELONY if w_gore else CZERWONY) if zgodne else "white",
                       edgecolor=ZIELONY if w_gore else CZERWONY, linewidth=1.2)
    ax.scatter([], [], marker="^", color=ZIELONY, label="przecięcie zgodne z EMA(200)")
    ax.scatter([], [], marker="v", color="white", edgecolor=CZERWONY, label="przecięcie przeciw EMA(200)")
    ax.legend(loc="upper left", fontsize=7.5, frameon=False)
    axm.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), fontsize=7.5, frameon=False, ncol=3)
    ax.set_ylabel("USD"); axm.set_ylabel("MACD")
    ax.grid(alpha=0.25); axm.grid(alpha=0.25)
    os_dat(axm, df.index, fmt="%d.%m %H:%M")
    zapisz(fig, "przyklad_macd.png")


def rysunek_transakcji():
    t = rejestr(RAPORT / "rekonstrukcja" / "bazowy" / "V3_transakcje.csv")
    t = t[t["wejscie"] == pd.Timestamp("2026-01-22 11:00", tz="UTC")].iloc[0]
    h1 = plik("h1")
    df = wycinek(h1, "2026-01-20 12:00", "2026-01-24 00:00")
    a_atr = atr(h1).reindex(df.index)
    fig, ax = plt.subplots(figsize=(9, 3.8))
    swiece(ax, df)
    transakcja(ax, df.index, t, NIEBIESKI, rozmiar=80)
    a, b = pozycja(df.index, t["wejscie"]), pozycja(df.index, t["wyjscie"])
    d = t["cena_wejscia"] - t["stop"]
    ax.hlines(t["cena_wejscia"], a, len(df) + 0.5, color="black", linewidth=0.8, linestyles=":")
    ax.hlines([t["cel"], t["stop"]], b, len(df) + 0.5, colors=[ZIELONY, CZERWONY], linewidth=1, linestyles="--")
    for y, opis, kolor in [(t["cel"], "cel = wejście + 1,5 · 4 ATR\n%s USD (+1,5R)" % pl(t["cel"]), ZIELONY),
                           (t["cena_wejscia"], "wejście (cena ask)\n%s USD" % pl(t["cena_wejscia"]), "black"),
                           (t["stop"], "stop = wejście − 4 ATR\n%s USD (−1R)" % pl(t["stop"]), CZERWONY)]:
        ax.text(len(df) + 1, y, opis, va="center", ha="left", fontsize=8, color=kolor)
    ax.annotate("", xy=(a - 1.5, t["cena_wejscia"]), xytext=(a - 1.5, t["stop"]),
                arrowprops={"arrowstyle": "<->", "color": SZARY})
    ax.text(a + 1.5, (t["cena_wejscia"] + t["stop"]) / 2,
            "odległość stopu: 4 ATR = %s USD\n(ATR z poprzedniej świecy = %s USD)" % (pl(d, 1), pl(d / 4, 1)),
            ha="left", va="center", fontsize=8, color=SZARY)
    ax.set_xlim(-1, len(df) + 22)
    ax.set_ylabel("USD"); ax.grid(alpha=0.25)
    os_dat(ax, df.index, ile=6, fmt="%d.%m\n%H:%M")
    zapisz(fig, "przyklad_transakcja.png")
    return float(a_atr.iloc[a - 1]) if a > 0 else float("nan")


def rysunek_luki():
    t = rejestr(ROOT / "results" / "v2" / "transakcje_V0_h1_uczacy.csv")
    t = t[t["wejscie"] == pd.Timestamp("2020-06-16 14:00", tz="UTC")].iloc[0]
    df = wycinek(plik("h1"), "2020-06-15 12:00", "2020-06-22 06:00")
    fig, ax = plt.subplots(figsize=(9, 3.6))
    swiece(ax, df)
    transakcja(ax, df.index, t, CZERWONY, rozmiar=70)
    b = pozycja(df.index, t["wyjscie"])
    ax.axvline(b - 0.5, color=SZARY, linestyle=":", linewidth=1)
    ax.text(b - 0.8, t["cel"] + 2, "przerwa weekendowa", rotation=90, ha="right", va="bottom", fontsize=8, color=SZARY)
    ax.hlines(t["cena_wyjscia"], b - 6, b + 1, color="black", linewidth=1)
    a = pozycja(df.index, t["wejscie"])
    ax.text(b - 6.5, t["cena_wyjscia"], "wyjście %s USD (%sR)" % (pl(t["cena_wyjscia"]), pl(t["zysk_w_R"])),
            ha="right", va="center", fontsize=8)
    ax.text(a + 1, t["stop"] + 0.8, "stop %s USD (−1R)" % pl(t["stop"]), color=CZERWONY, fontsize=8, va="bottom")
    ax.text(a + 1, t["cel"] + 0.8, "cel %s USD (+1,5R)" % pl(t["cel"]), color=ZIELONY, fontsize=8, va="bottom")
    ax.text(a, t["cena_wejscia"] - 3, "wejście\n%s USD" % pl(t["cena_wejscia"]), ha="center", va="top", fontsize=8)
    ax.set_ylim(t["cel"] - 4, df["high"].max() + 3)
    ax.set_ylabel("USD"); ax.grid(alpha=0.25)
    os_dat(ax, df.index, fmt="%d.%m %H:%M", strefa="UTC")
    zapisz(fig, "przyklad_luka.png")


def rysunek_v3_ppo(od="2026-06-01", do="2026-07-01", ziarno=4):
    h4 = wycinek(plik("h4"), od, do)
    katalog = RAPORT / "rekonstrukcja" / "bazowy"
    zestawy = [("System V3", rejestr(katalog / "V3_transakcje.csv"), POMARANCZ),
               ("Agent PPO z nagrodą prostą, ziarno %d" % ziarno,
                rejestr(katalog / ("PPO_bez_nakarmienia_%d_transakcje.csv" % ziarno)), FIOLET)]
    fig, osie = plt.subplots(2, 1, figsize=(9, 5.6), sharex=True, sharey=True)
    for ax, (tytul, t, kolor) in zip(osie, zestawy):
        swiece(ax, h4)
        t = t[(t["wejscie"] >= pd.Timestamp(od, tz="UTC")) & (t["wejscie"] < pd.Timestamp(do, tz="UTC"))]
        for _, w in t.iterrows():
            transakcja(ax, h4.index, w, kolor, rozmiar=50, poziomy=False)
        dlugie = int((t["kierunek"] == "długa").sum())
        sklad = "wszystkie krótkie" if dlugie == 0 else "w tym %d długich" % dlugie
        ax.set_title("%s: %s, %s" % (tytul, transakcje_slownie(len(t)), sklad), loc="left")
        ax.set_ylabel("USD"); ax.grid(alpha=0.25)
    os_dat(osie[1], h4.index)
    zapisz(fig, "przyklad_v3_ppo.png")


def rysunek_ah1_nowe():
    t = rejestr(RAPORT / "nowe" / "bazowy" / "A-H1_transakcje.csv")
    h4 = wycinek(plik("h4"), "2026-08-27", "2026-11-14")
    d1 = wskazniki("d1")
    # Średnie dzienne znane w chwili zamknięcia każdej świecy H4 (bez zaglądania w przyszłość).
    koniec = pd.DatetimeIndex(plik("h4")["koniec"]).to_series(index=plik("h4").index).reindex(h4.index)
    konce_d1 = pd.DatetimeIndex(d1["koniec"])
    idx = np.searchsorted(konce_d1, koniec.to_numpy(), side="right") - 1
    fig, ax = plt.subplots(figsize=(9, 4.2))
    swiece(ax, h4, szerokosc=0.7)
    x = np.arange(len(h4))
    ax.plot(x, d1["sma20"].to_numpy()[idx], color=NIEBIESKI, linewidth=1.2, drawstyle="steps-post", label="SMA(20) z D1")
    ax.plot(x, d1["sma200"].to_numpy()[idx], color=POMARANCZ, linewidth=1.4, drawstyle="steps-post", label="SMA(200) z D1")
    for _, w in t.iterrows():
        transakcja(ax, h4.index, w, CZERWONY, rozmiar=55)
    ax.scatter([], [], marker="v", color=CZERWONY, edgecolor="black", label="wejście w pozycję krótką")
    ax.scatter([], [], marker="o", color=ZIELONY, edgecolor="black", label="wyjście na celu")
    ax.scatter([], [], marker="o", color=CZERWONY, edgecolor="black", label="wyjście na stopie")
    ax.legend(loc="upper right", fontsize=7.5, frameon=False, ncol=2)
    ax.set_ylabel("USD"); ax.grid(alpha=0.25)
    os_dat(ax, h4.index, ile=9)
    zapisz(fig, "przyklad_ah1_nowe.png")


def main():
    rysunek_okresy()
    rysunek_macd()
    rysunek_transakcji()
    rysunek_luki()
    rysunek_v3_ppo()
    rysunek_ah1_nowe()


if __name__ == "__main__":
    main()
