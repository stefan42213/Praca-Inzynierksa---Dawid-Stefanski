"""Rysunki do rozdziału o koncepcjach promotora.

Nie liczy żadnych wyników - czyta gotowe pliki z results/koncepcje_20261114
i dane świecowe, więc można go poprawiać bez naruszania protokołu zamrożenia.

    rysunek_setupu()     cztery interwały złota w chwili sygnału K-H1, z wejściem,
                         stopem i celem (ostatnia transakcja części rozwojowej)
    rysunki_wynikow()    wartość rachunku głównych ramion i rozrzut ziaren

Uruchomienie:
    .venv/bin/python -m src.gold.wykresy_koncepcji
"""

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .config import ROOT
from .koncepcje import plik, wskazniki
from .wykres_dukascopy import NAZWY, rysuj_interwal

WYNIKI = ROOT / "results" / "koncepcje_20261114"
# Rysunki trafiają do folderu z tekstem pracy, jeśli leży obok repozytorium;
# po samym sklonowaniu kodu zapisują się w results/rysunki_pracy.
_PRACA = ROOT.parent / "Praca_Dokument" / "wygenerowane"
DOKUMENT = _PRACA if _PRACA.parent.exists() else ROOT / "results" / "rysunki_pracy"
KOLORY = {"A-H1": "#ef6c00", "N": "#1565c0", "N+A": "#2e7d32", "kup i trzymaj": "#757575",
          "PPO bez nakarmienia": "#8e24aa", "K-H1": "#c62828", "V3": "#6d4c41"}


def swiece_interwalu(nazwa):
    swiece = plik(nazwa)
    if "koniec" not in swiece:
        krok = pd.Timedelta("1h" if nazwa == "h1" else "15min")
        swiece = swiece.assign(koniec=swiece.index + krok)
    return swiece, wskazniki(nazwa)


def rysunek_setupu(nr=-1, plik_wyjscia=None):
    """Sytuacja na czterech interwałach w chwili sygnału koncepcji 3 (K-H1).

    D1 i H4 pokazujemy do chwili decyzji, bo tyle wiedział system. H1 i M15
    przedłużamy do zamknięcia pozycji, żeby było widać, co stało się dalej;
    pionowa linia oznacza moment wejścia.
    """
    transakcje = pd.read_csv(WYNIKI / "rozwoj" / "K-H1_transakcje.csv",
                             parse_dates=["wejscie", "wyjscie"])
    t = transakcje.iloc[nr]
    wejscie, wyjscie = pd.Timestamp(t["wejscie"]), pd.Timestamp(t["wyjscie"])
    fig = plt.figure(figsize=(15, 11))
    siatka = fig.add_gridspec(2, 2, hspace=0.2, wspace=0.12, top=0.91, bottom=0.05)
    for k, nazwa in enumerate(["d1", "h4", "h1", "m15"]):
        swiece, wsk = swiece_interwalu(nazwa)
        if nazwa in ("d1", "h4"):
            widoczne = pd.DatetimeIndex(swiece["koniec"]) <= wejscie
        elif nazwa == "h1":
            widoczne = ((swiece.index >= wejscie - pd.Timedelta("80h"))
                        & (swiece.index < wyjscie + pd.Timedelta("6h")))
        else:
            widoczne = ((swiece.index >= wejscie - pd.Timedelta("20h"))
                        & (swiece.index < wejscie + pd.Timedelta("10h")))
        swiece, wsk = swiece[widoczne], wsk[widoczne]
        ile = 90 if nazwa in ("d1", "h4") else len(swiece)
        wiersz, kolumna = divmod(k, 2)
        komorka = siatka[wiersz, kolumna].subgridspec(2, 1, height_ratios=[3, 1], hspace=0.05)
        ax_cena = fig.add_subplot(komorka[0])
        ax_macd = fig.add_subplot(komorka[1], sharex=ax_cena)
        rysuj_interwal(ax_cena, ax_macd, swiece, wsk, nazwa, ile)
        if nazwa in ("h1", "m15"):
            x_wejscia = int(np.searchsorted(swiece.index, wejscie))
            for ax in (ax_cena, ax_macd):
                ax.axvline(x_wejscia - 0.5, color="black", linestyle="--", linewidth=1)
            ax_cena.axhline(t["stop"], color="#c62828", linestyle=":", linewidth=1.3)
            ax_cena.axhline(t["cel"], color="#2e7d32", linestyle=":", linewidth=1.3)
            ax_cena.axhline(t["cena_wejscia"], color="black", linestyle=":", linewidth=0.9)
            # Tytuł opisuje stan w chwili decyzji (świeca przed wejściem), a nie
            # stan na końcu pokazanego wycinka.
            w = wsk.iloc[x_wejscia - 1]
            opis = {1: "stan byczy", -1: "stan niedźwiedzi", 0: "brak zgody"}[int(w["stan"])]
            ax_cena.set_title("%s w chwili decyzji: %s, %s, %s" % (
                NAZWY[nazwa], "SMA20 > SMA200" if w["trend"] > 0 else "SMA20 < SMA200",
                "MACD > sygnał" if w["pęd"] > 0 else "MACD < sygnał", opis),
                fontsize=10, loc="left")
    lokalnie = wejscie.tz_convert("Europe/Warsaw").strftime("%d.%m.%Y %H:%M")
    fig.suptitle("XAU/USD: sygnał koncepcji 3 (K-H1), wejście %s czasu polskiego, pozycja %s\n"
                 "wynik: %s, %+.2f R (linie kropkowane: wejście, stop i cel)"
                 % (lokalnie, t["kierunek"], "stop" if t["powod"] == "stop" else t["powod"],
                    t["zysk_w_R"]), fontsize=12)
    plik_wyjscia = plik_wyjscia or DOKUMENT / "koncepcja3_setup.png"
    Path(plik_wyjscia).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(plik_wyjscia, dpi=140, bbox_inches="tight")
    plt.close(fig)
    return plik_wyjscia


OKRESY = {"walidacja": ("2025-01-01", "2026-01-01"),
          "rekonstrukcja": ("2026-01-01", "2026-09-01"),
          "nowe": ("2026-09-01", "2026-11-14")}


def wczytaj_krzywa(okres, ramie, ziarno=None, scenariusz="bazowy"):
    if ramie == "kup i trzymaj":
        # Ocena nie zapisuje krzywej benchmarku do pliku - liczymy ją tak samo
        # jak w badanie_koncepcji (kup po ask na początku, wycena po bid).
        from .koncepcje import wczytaj_okres
        from .metryki import krzywa_dzienna
        from .testy_srodowiska import kup_i_trzymaj
        swiece, _ = wczytaj_okres(*OKRESY[okres])
        return krzywa_dzienna(kup_i_trzymaj(swiece), swiece.index[0], swiece.index[-1])
    nazwa = ramie.replace(" ", "_").replace("+", "plus").replace(",", "")
    if ziarno is not None:
        nazwa += "_%d" % ziarno
    plik_krzywej = WYNIKI / "raport" / okres / scenariusz / ("%s_equity.csv" % nazwa)
    return pd.read_csv(plik_krzywej, index_col=0, parse_dates=True)["equity"]


def rysunki_wynikow(plik_wyjscia=None):
    """Wartość rachunku w trzech okresach: algorytm, mediany agentów i benchmark."""
    okresy = [("walidacja", "Walidacja 2025"), ("rekonstrukcja", "Rekonstrukcja 01-08.2026"),
              ("nowe", "Nowe dane 09-11.2026")]
    fig, osie = plt.subplots(3, 1, figsize=(9, 11), sharey=False)
    for ax, (okres, tytul) in zip(osie, okresy):
        for ramie in ("A-H1", "kup i trzymaj", "K-H1"):
            k = wczytaj_krzywa(okres, ramie)
            ax.plot(k.index, k / 100, label=ramie, color=KOLORY[ramie],
                    linewidth=2 if ramie == "A-H1" else 1.3,
                    linestyle="--" if ramie == "kup i trzymaj" else "-")
        for ramie in ("N", "N+A"):
            krzywe = pd.concat([wczytaj_krzywa(okres, ramie, z) for z in range(10)], axis=1)
            ax.fill_between(krzywe.index, krzywe.min(axis=1) / 100, krzywe.max(axis=1) / 100,
                            color=KOLORY[ramie], alpha=0.12, linewidth=0)
            ax.plot(krzywe.index, krzywe.median(axis=1) / 100, color=KOLORY[ramie],
                    linewidth=1.8, label="%s (mediana, pasmo min-maks)" % ramie)
        ax.axhline(100, color="black", linewidth=0.6)
        ax.set_title(tytul)
        ax.set_ylabel("rachunek [% kapitału]")
        ax.grid(alpha=0.3)
        ax.tick_params(axis="x", labelsize=9)
    osie[0].legend(fontsize=9, loc="upper left")
    fig.tight_layout()
    plik_wyjscia = plik_wyjscia or DOKUMENT / "koncepcje_rachunek.png"
    fig.savefig(plik_wyjscia, dpi=140, bbox_inches="tight")
    plt.close(fig)
    return plik_wyjscia


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tylko-setup", action="store_true")
    args = parser.parse_args()
    print(rysunek_setupu())
    if not args.tylko_setup:
        print(rysunki_wynikow())


if __name__ == "__main__":
    main()
