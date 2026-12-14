"""Walidacja krocząca - rozszerzenie badania poza pojedynczy podział danych.

Główne ograniczenie całej pracy to za mała próba poza próbą. Zbiór testowy
(2026) dał zaledwie 17 transakcji systemu i 54 agenta, a przy odchyleniu wyniku
pojedynczej transakcji rzędu 1,25 R żadna przewaga nie mogła wyjść istotna.

Walidacja krocząca atakuje ten problem wprost. Zamiast jednego podziału
robimy ich osiem:

    trening 2011-2018  ->  test 2019
    trening 2011-2019  ->  test 2020
    ...
    trening 2011-2025  ->  test 2026

Za każdym razem agent uczy się WYŁĄCZNIE na danych sprzed okresu testowego,
a wyniki ze wszystkich okien sklejamy w jeden ciąg. Daje to około ośmiokrotnie
więcej obserwacji poza próbą - i dopiero przy takiej liczbie ma sens pytanie,
czy przewaga jest istotna.

Okno treningowe jest ROZSZERZAJĄCE SIĘ, a nie przesuwane. Wynika to wprost
z ustalenia z etapu 6: dłuższy okres uczenia wyraźnie poprawia powtarzalność
wyników agenta, więc odcinanie starszych danych działałoby na jego niekorzyść.

WAŻNE ZASTRZEŻENIE co do systemu wskaźnikowego: jego struktura (wybór wariantu
V3, interwał H1, stop 4 ATR) została dobrana na danych 2011-2024, więc dla okien
testowych sprzed 2025 roku NIE JEST to wynik poza próbą. System pokazujemy tu
jako linię odniesienia, a właściwym przedmiotem walidacji kroczącej jest agent,
który w każdym oknie uczy się od zera.

Uruchomienie:
    .venv/bin/python -m src.gold.walidacja_kroczaca
    .venv/bin/python -m src.gold.walidacja_kroczaca --szybki       # dwa okna, dwa ziarna
    .venv/bin/python -m src.gold.walidacja_kroczaca --swap 0.0001  # z punktami swapowymi
"""

import datetime as dt
import sys
import time

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .metryki import zwrot_calkowity, porownanie_sparowane

from .config import DATE_END, HISTORY_START, RESULTS
from .data import czy_w_sesji
from .metryki import czy_przewaga_istotna, przedzial_ufnosci, wymagana_liczba_transakcji
from .symulacja import uruchom_symulacje
from .system import wariant_v3
from .trening import (MNOZNIK_STOPU, normalizacja_ze_zbioru_uczacego, oceń,
                      wczytaj, wytrenuj)

PIERWSZY_ROK_TESTOWY = 2019
ZIARNA_KROCZACE = [0, 1, 2]      # trzy zamiast pięciu - osiem okien to i tak 24 treningi
KROKOW = 300_000


def okna(pierwszy_rok=PIERWSZY_ROK_TESTOWY):
    """Kolejne okna: (początek treningu, koniec treningu = początek testu, koniec testu).

    Trening zawsze zaczyna się na początku historii i kończy dokładnie tam, gdzie
    zaczyna się okres testowy. Agent nie widzi ani jednej świecy z przyszłości.
    """
    rok = pierwszy_rok
    while dt.datetime(rok, 1, 1) < DATE_END:
        koniec_testu = min(dt.datetime(rok + 1, 1, 1), DATE_END)
        yield HISTORY_START, dt.datetime(rok, 1, 1), koniec_testu
        rok += 1


def system_w_oknie(swiece, m5, swap=0.0):
    """Zamrożony wariant V3 na oknie testowym."""
    transakcje, _ = uruchom_symulacje(
        swiece, wariant_v3(swiece), m5, czy_w_sesji(swiece.index),
        mnoznik_stopu=MNOZNIK_STOPU, swap=swap,
    )
    return transakcje


def podsumuj(wyniki_w_R, nazwa):
    """Ocena istotności dla sklejonego ciągu transakcji ze wszystkich okien."""
    wyniki = np.asarray(wyniki_w_R, dtype=float)

    if len(wyniki) < 2:
        return pd.Series({"transakcji": len(wyniki)}, name=nazwa)

    srednia = float(wyniki.mean())
    odchylenie = float(wyniki.std(ddof=1))
    dol, gora = przedzial_ufnosci(wyniki)

    return pd.Series({
        "transakcji": len(wyniki),
        "średni wynik [R]": round(srednia, 4),
        "odchylenie [R]": round(odchylenie, 4),
        "dolna granica [R]": round(dol, 4),
        "górna granica [R]": round(gora, 4),
        "istotna": bool(dol > 0 or gora < 0),
        "potrzeba transakcji": round(wymagana_liczba_transakcji(srednia, odchylenie), 0),
        "transakcji zyskownych [%]": round(float((wyniki > 0).mean() * 100), 2),
    }, name=nazwa)


def czytaj_swap():
    """Stawka punktów swapowych podana z wiersza poleceń, domyślnie zero.

    Pytanie, czy przewaga agenta przeżyje koszt utrzymania pozycji przez noc,
    jest osobnym badaniem - system regułowy na tym właśnie poległ (etap 4).
    """
    if "--swap" not in sys.argv:
        return 0.0
    return float(sys.argv[sys.argv.index("--swap") + 1])


def narysuj_okna(tabela_okien, nazwa_pliku="walidacja_kroczaca.png"):
    """Wynik w każdym oknie osobno - ilustracja do pracy.

    Górny panel: zwrot agenta, mediana z zaznaczonym rozrzutem między ziarnami.
    Rozrzut jest tu równie ważny jak sama mediana, bo pokazuje, ile z wyniku
    zależy od losowego przebiegu treningu.

    Dolny panel: wynik systemu wskaźnikowego w jednostkach R.
    """
    fig, (gora, dol) = plt.subplots(2, 1, figsize=(11, 7), sharex=True)

    okna_etykiety = tabela_okien["okno testowe"].astype(str)
    mediana = tabela_okien["agent: mediana zwrotu [%]"]
    najgorszy = tabela_okien["agent: najgorszy [%]"]
    najlepszy = tabela_okien["agent: najlepszy [%]"]

    # Rozrzut jako pionowa kreska od najgorszego do najlepszego przebiegu.
    gora.vlines(okna_etykiety, najgorszy, najlepszy, color="#4c72b0",
                linewidth=6, alpha=0.25, label="rozrzut między ziarnami")
    gora.plot(okna_etykiety, mediana, "o-", color="#4c72b0", linewidth=1.5,
              markersize=7, label="mediana z trzech ziaren")
    gora.axhline(0, color="black", linewidth=0.8)

    gora.set_ylabel("zwrot agenta [%]")
    gora.set_title("Walidacja krocząca: wynik w każdym oknie testowym osobno")
    gora.grid(alpha=0.3)
    gora.legend()

    kolory = ["#55a868" if w > 0 else "#c44e52"
              for w in tabela_okien["system: wynik [R]"]]
    dol.bar(okna_etykiety, tabela_okien["system: wynik [R]"], color=kolory, alpha=0.8)
    dol.axhline(0, color="black", linewidth=0.8)

    dol.set_ylabel("system: wynik [R]")
    dol.set_xlabel("okno testowe")
    dol.grid(alpha=0.3, axis="y")

    fig.tight_layout()
    sciezka = RESULTS / "figures" / nazwa_pliku
    sciezka.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(sciezka, dpi=150)
    plt.close(fig)
    return sciezka


def main():
    szybki = "--szybki" in sys.argv
    swap = czytaj_swap()

    ziarna = [0, 1] if szybki else ZIARNA_KROCZACE
    krokow = 30_000 if szybki else KROKOW
    lista_okien = list(okna())[:2] if szybki else list(okna())

    print("Walidacja krocząca: %d okien, %d ziaren, %d kroków treningu"
          % (len(lista_okien), len(ziarna), krokow), flush=True)
    print("Punkty swapowe: %.4f%% za dobę" % (swap * 100), flush=True)
    print("Razem treningów: %d\n" % (len(lista_okien) * len(ziarna)), flush=True)

    # Transakcje sklejane przez wszystkie okna: osobno dla każdego ziarna,
    # żeby nie mieszać przebiegów, które są ze sobą skorelowane.
    agent_po_ziarnach = {ziarno: [] for ziarno in ziarna}
    system_wszystkie = []
    wiersze_okien = []

    start_calosci = time.time()

    for poczatek_treningu, koniec_treningu, koniec_testu in lista_okien:
        etykieta = "%d" % koniec_treningu.year
        print("--- okno testowe %s (trening %s - %s) ---"
              % (etykieta, poczatek_treningu.date(), koniec_treningu.date()), flush=True)

        swiece_uczace, m5_uczace = wczytaj(poczatek_treningu.date(), koniec_treningu.date())
        swiece_test, m5_test = wczytaj(koniec_treningu.date(), koniec_testu.date())

        normalizacja = normalizacja_ze_zbioru_uczacego(swiece_uczace, m5_uczace)

        # --- system wskaźnikowy jako linia odniesienia ---
        transakcje_systemu = system_w_oknie(swiece_test, m5_test, swap)
        if len(transakcje_systemu):
            system_wszystkie.extend(transakcje_systemu["zysk_w_R"].tolist())

        # --- agent, uczony od zera na danych sprzed okna testowego ---
        wyniki_agenta = []
        for ziarno in ziarna:
            model, czas = wytrenuj(swiece_uczace, m5_uczace, normalizacja, ziarno, krokow)
            transakcje, krzywa = oceń(model, swiece_test, m5_test, normalizacja, swap,
                                     nagroda="prosta")

            if len(transakcje):
                agent_po_ziarnach[ziarno].extend(transakcje["zysk_w_R"].tolist())

            zwrot = zwrot_calkowity(krzywa) * 100
            wyniki_agenta.append(zwrot)
            print("    ziarno %d: %3d transakcji, zwrot %+7.2f%%  (%.0f s)"
                  % (ziarno, len(transakcje), zwrot, czas), flush=True)

        wiersze_okien.append({
            "okno testowe": etykieta,
            "świec uczących": len(swiece_uczace),
            "transakcji systemu": len(transakcje_systemu),
            "system: wynik [R]": round(float(transakcje_systemu["zysk_w_R"].mean()), 4)
                                 if len(transakcje_systemu) else np.nan,
            "agent: mediana zwrotu [%]": round(float(np.median(wyniki_agenta)), 2),
            "agent: najgorszy [%]": round(float(np.min(wyniki_agenta)), 2),
            "agent: najlepszy [%]": round(float(np.max(wyniki_agenta)), 2),
        })

    tabela_okien = pd.DataFrame(wiersze_okien)

    print("\n" + "=" * 100)
    print("WYNIKI W POSZCZEGÓLNYCH OKNACH")
    print(tabela_okien.to_string(index=False))

    # --- sklejone wyniki poza próbą ---
    print("\n" + "=" * 100)
    print("SKLEJONE TRANSAKCJE POZA PRÓBĄ (wszystkie okna razem)")

    podsumowania = {"system V3 (patrz zastrzeżenie)": podsumuj(system_wszystkie, "system")}
    for ziarno in ziarna:
        podsumowania["agent ziarno %d" % ziarno] = podsumuj(
            agent_po_ziarnach[ziarno], "agent %d" % ziarno
        )

    tabela = pd.DataFrame(podsumowania)
    print(tabela.to_string())

    print("\nCzas całości: %.1f min" % ((time.time() - start_calosci) / 60))

    if not szybki:
        RESULTS.mkdir(parents=True, exist_ok=True)
        koncowka = "" if swap == 0 else "_swap%.4f" % swap
        tabela_okien.to_csv(RESULTS / ("walidacja_kroczaca_okna%s.csv" % koncowka),
                            index=False)
        tabela.to_csv(RESULTS / ("walidacja_kroczaca_podsumowanie%s.csv" % koncowka))

        sciezka = narysuj_okna(tabela_okien, "walidacja_kroczaca%s.png" % koncowka)
        print("Zapisane: results/walidacja_kroczaca_*%s.csv" % koncowka)
        print("Wykres:   %s" % sciezka)


if __name__ == "__main__":
    main()
