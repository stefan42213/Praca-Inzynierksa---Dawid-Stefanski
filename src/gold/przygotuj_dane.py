"""Składa pobrane fragmenty w gotowe zbiory M5, M15 i H1.

Robi trzy rzeczy:
  1. sprawdza jakość danych i zapisuje tabelę do pracy (wymaga tego zadanie 2),
  2. skleja świece M5 w M15 i H1 i zapisuje wszystko do data/processed,
  3. rysuje wykres ceny złota z zaznaczonym podziałem na zbiory.

Uruchomienie:
    .venv/bin/python -m src.gold.przygotuj_dane
"""

import sys

import matplotlib
matplotlib.use("Agg")   # rysujemy do pliku, bez otwierania okna

import matplotlib.pyplot as plt

from .config import (DATA_PROCESSED, RESULTS, SPLIT_TRAIN_END, SPLIT_VALID_END,
                     HISTORY_START, DATE_END)
from .data import agreguj, raport_jakosci, wczytaj_m5, wytnij_okres


def zapisz_raport_jakosci(m5):
    raport = raport_jakosci(m5)

    print("\n--- jakość danych M5 ---")
    print(raport.to_string())

    RESULTS.mkdir(parents=True, exist_ok=True)
    raport.to_csv(RESULTS / "jakosc_danych_m5.csv")

    # Od razu wersja do wklejenia w pracę.
    with open(RESULTS / "jakosc_danych_m5.tex", "w", encoding="utf-8") as plik:
        plik.write(raport.to_latex())


def narysuj_wykres_ceny(h1):
    """Wykres ceny złota z zaznaczonym podziałem na zbiory.

    Podpisy zbiorów rysuję jako zacieniowane tło, a nie napisy przy liniach -
    zbiór walidacyjny i testowy są tak wąskie w skali 15 lat, że napisy
    nachodziły na siebie i nic nie było widać.
    """
    fig, ax = plt.subplots(figsize=(12, 5))

    # Matplotlib nie radzi sobie ze strefą czasową na osi, a do wykresu i tak
    # nie jest potrzebna - zdejmuję ją tylko na czas rysowania.
    daty = h1.index.tz_localize(None)

    ax.plot(daty, h1["close"], linewidth=0.7, color="#b8860b")

    poczatek = daty[0]
    koniec = daty[-1]

    # Trzy okresy, każdy innym odcieniem. Od razu widać, że agent uczy się
    # głównie na spokojnym rynku, a sprawdzany jest na bardzo mocnej hossie.
    ax.axvspan(poczatek, SPLIT_TRAIN_END, color="#4c72b0", alpha=0.08,
               label="uczący (07.2011 - 12.2024)")
    ax.axvspan(SPLIT_TRAIN_END, SPLIT_VALID_END, color="#dd8452", alpha=0.20,
               label="walidacyjny (2025)")
    ax.axvspan(SPLIT_VALID_END, koniec, color="#c44e52", alpha=0.20,
               label="testowy (2026)")

    ax.set_title("Złoto (XAU/USD), świece godzinowe, z podziałem na zbiory")
    ax.set_xlabel("data")
    ax.set_ylabel("cena [USD za uncję]")
    ax.grid(alpha=0.3)
    ax.legend(loc="upper left", framealpha=0.9)
    ax.set_xlim(poczatek, koniec)

    fig.tight_layout()

    sciezka = RESULTS / "figures" / "cena_zlota_podzial.png"
    sciezka.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(sciezka, dpi=150)
    plt.close(fig)

    print("\nWykres zapisany: %s" % sciezka)


def przygotuj_pomocniczy(instrument):
    """Skleja świece dla instrumentu treningowego - bez raportu i bez wykresu.

    Instrumenty pomocnicze nie trafiają do żadnej tabeli w pracy, więc nie
    potrzebują tabeli jakości ani ilustracji. Potrzebujemy z nich wyłącznie
    świec godzinowych do treningu i pięciominutowych do rozstrzygania SL/TP.
    """
    print("Wczytuję dane M5 dla instrumentu %s..." % instrument)
    m5 = wczytaj_m5(instrument)
    m5 = wytnij_okres(m5, HISTORY_START, DATE_END)
    RESULTS.mkdir(parents=True, exist_ok=True)
    raport_jakosci(m5).to_csv(RESULTS / ("jakosc_danych_%s.csv" % instrument))
    print("Wczytane: %d świec, od %s do %s" % (len(m5), m5.index[0], m5.index[-1]))

    h1 = agreguj(m5, "1h")
    print("H1: %d świec" % len(h1))

    DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    m5.to_parquet(DATA_PROCESSED / ("%s_m5.parquet" % instrument))
    h1.to_parquet(DATA_PROCESSED / ("%s_h1.parquet" % instrument))
    print("Zapisane do %s" % DATA_PROCESSED)


def main():
    if "--instrument" in sys.argv:
        przygotuj_pomocniczy(sys.argv[sys.argv.index("--instrument") + 1])
        return

    print("Wczytuję dane M5...")
    m5 = wczytaj_m5()
    m5 = wytnij_okres(m5, HISTORY_START, DATE_END)
    print("Wczytane: %d świec, od %s do %s" % (len(m5), m5.index[0], m5.index[-1]))

    zapisz_raport_jakosci(m5)

    print("\nSklejam świece M15 i H1...")
    m15 = agreguj(m5, "15min")
    h1 = agreguj(m5, "1h")
    print("M15: %d świec, H1: %d świec" % (len(m15), len(h1)))

    DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    m5.to_parquet(DATA_PROCESSED / "xauusd_m5.parquet")
    m15.to_parquet(DATA_PROCESSED / "xauusd_m15.parquet")
    h1.to_parquet(DATA_PROCESSED / "xauusd_h1.parquet")
    print("Zapisane do %s" % DATA_PROCESSED)

    narysuj_wykres_ceny(h1)


if __name__ == "__main__":
    main()
