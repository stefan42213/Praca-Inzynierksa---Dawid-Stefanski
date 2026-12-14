"""Badania porównawcze na zbiorze testowym - etap 6.

Zestawia wszystkie podejścia na dokładnie tych samych danych i w tej samej
symulacji:

    system wskaźnikowy V3   - zamrożony na etapie 4
    agent PPO               - pięć ziaren losowych, dwa warianty okresu uczenia
    kup i trzymaj           - pasywny benchmark
    agent losowy            - kontrola poprawności

ZASADA, KTÓREJ NIE WOLNO ZŁAMAĆ: zbiór testowy uruchamiamy **raz**, po zamrożeniu
wszystkich parametrów. Każde poprawianie czegokolwiek po obejrzeniu wyniku
testowego oznacza, że wynik przestaje być wynikiem poza próbą - choć nadal
tak wygląda.

Uruchomienie:
    .venv/bin/python -m src.gold.porownanie                # zbiór testowy (2026)
    .venv/bin/python -m src.gold.porownanie --walidacyjny  # próba na 2025
"""

import sys

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .metryki import zwrot_calkowity, porownanie_sparowane
from stable_baselines3 import PPO

from .config import (RESULTS, SPLIT_TRAIN_END, SPLIT_VALID_END, DATE_END,
                     WARIANTY_TRENINGU)
from .data import czy_w_sesji
from .metryki import (czy_przewaga_istotna, krzywa_dzienna, policz_metryki,
                      porownaj, test_permutacyjny)
from .srodowisko import SrodowiskoHandlu
from .artefakty import wczytaj_model, nagroda_z_metadanych
from .symulacja import uruchom_symulacje
from .system import WARIANTY, wariant_v3
from .testy_srodowiska import kup_i_trzymaj, sygnaly_losowe
from .trening import (MNOZNIK_STOPU, ZIARNA, normalizacja_ze_zbioru_uczacego,
                      oceń, wczytaj)

INTERWAL = pd.Timedelta("1h")


def oceń_system(swiece, m5, sygnaly=None):
    """Uruchamia system wskaźnikowy. Domyślnie zamrożony wariant V3."""
    if sygnaly is None:
        sygnaly = wariant_v3(swiece)

    transakcje, kapital = uruchom_symulacje(
        swiece, sygnaly, m5, czy_w_sesji(swiece.index),
        mnoznik_stopu=MNOZNIK_STOPU,
    )
    krzywa = krzywa_dzienna(kapital, swiece.index[0], swiece.index[-1])
    return transakcje, krzywa


def oceń_losowego(swiece, m5, ziarno=0):
    """Kontrola: agent losowy ma tracić mniej więcej równowartość kosztów."""
    transakcje, kapital = uruchom_symulacje(
        swiece, sygnaly_losowe(swiece, ziarno=ziarno, prawdopodobienstwo=0.02),
        m5, czy_w_sesji(swiece.index), mnoznik_stopu=MNOZNIK_STOPU,
    )
    krzywa = krzywa_dzienna(kapital, swiece.index[0], swiece.index[-1])
    return transakcje, krzywa


def oceń_agentow(swiece, m5):
    """Puszcza wszystkie wytrenowane modele przez ten sam okres.

    Zwraca słownik: wariant treningu -> lista (ziarno, transakcje, krzywa).
    Pojedynczy przebieg niczego nie dowodzi, więc trzymamy wszystkie i dopiero
    z nich liczymy medianę i rozrzut.
    """
    wyniki = {}

    for nazwa_wariantu, poczatek in WARIANTY_TRENINGU.items():
        swiece_uczace, m5_uczace = wczytaj(poczatek.date(), SPLIT_TRAIN_END.date())
        normalizacja = normalizacja_ze_zbioru_uczacego(swiece_uczace, m5_uczace)

        przebiegi = []
        for ziarno in ZIARNA:
            plik = RESULTS / ("model_ppo_%s_ziarno%d.zip" % (nazwa_wariantu, ziarno))
            if not plik.exists():
                print("  brak modelu: %s" % plik.name)
                continue

            model, normalizacja_modelu, metadane = wczytaj_model(plik)
            transakcje, krzywa = oceń(model, swiece, m5, normalizacja_modelu,
                                     nagroda=nagroda_z_metadanych(metadane, "prosta"))
            przebiegi.append((ziarno, transakcje, krzywa))

            print("  %-6s ziarno %d: %4d transakcji, zwrot %+7.2f%%"
                  % (nazwa_wariantu, ziarno, len(transakcje),
                     zwrot_calkowity(krzywa) * 100), flush=True)

        if przebiegi:
            wyniki[nazwa_wariantu] = przebiegi

    return wyniki


def rozrzut_miedzy_ziarnami(przebiegi):
    """Mediana i rozrzut wyników agenta między ziarnami losowymi.

    To jest liczba, którą trzeba podać w pracy zamiast najlepszego przebiegu.
    Duży rozrzut oznacza, że wynik pojedynczego treningu jest w dużej mierze
    dziełem przypadku - a to samo w sobie jest wynikiem.
    """
    zwroty = [zwrot_calkowity(k) * 100 for _, _, k in przebiegi]
    liczby = [len(t) for _, t, _ in przebiegi]

    return pd.Series({
        "przebiegów": len(przebiegi),
        "zwrot: mediana [%]": round(float(np.median(zwroty)), 2),
        "zwrot: najgorszy [%]": round(float(np.min(zwroty)), 2),
        "zwrot: najlepszy [%]": round(float(np.max(zwroty)), 2),
        "zwrot: rozrzut [pkt proc.]": round(float(np.max(zwroty) - np.min(zwroty)), 2),
        "transakcji: mediana": int(np.median(liczby)),
    })


def przebieg_medianowy(przebiegi):
    """Wybiera ten przebieg, który wypadł pośrodku - reprezentant do tabeli."""
    zwroty = [1 + zwrot_calkowity(k) for _, _, k in przebiegi]
    srodkowy = int(np.argsort(zwroty)[len(zwroty) // 2])
    return przebiegi[srodkowy]


def zachowanie(rejestr):
    """Czy agent czegoś się nauczył, czy tylko kupuje zawsze.

    Bez tej diagnostyki wyniku agenta nie da się uczciwie zinterpretować.
    W okresie silnego trendu wzrostowego polityka "zawsze kupuj" osiąga dobre
    liczby, nie zawierając w sobie żadnej wiedzy o rynku - i wygląda wtedy
    identycznie jak agent, który się czegoś nauczył.

    Podejrzane są dwa skrajne przypadki: udział pozycji długich bliski 100%
    (agent gra dryf, a nie sygnały) oraz bliski zeru (agent gra pod prąd).
    """
    if rejestr is None or len(rejestr) == 0:
        return pd.Series({"transakcji": 0})

    dlugie = (rejestr["kierunek"] == "długa").sum()

    wynik = {
        "transakcji": len(rejestr),
        "pozycji długich [%]": round(dlugie / len(rejestr) * 100, 1),
    }

    for kierunek, grupa in rejestr.groupby("kierunek"):
        wynik["%s: wynik [R]" % kierunek] = round(float(grupa["zysk_w_R"].mean()), 4)

    return pd.Series(wynik)


def narysuj(krzywe, tytul, nazwa_pliku):
    fig, ax = plt.subplots(figsize=(12, 6))

    for nazwa, krzywa in krzywe.items():
        gruba = 2.0 if nazwa in ("kup i trzymaj", "system V3") else 1.2
        styl = "--" if nazwa == "agent losowy" else "-"
        ax.plot(krzywa.index, krzywa, label=nazwa, linewidth=gruba, linestyle=styl)

    ax.set_title(tytul)
    ax.set_xlabel("data")
    ax.set_ylabel("kapitał [USD]")
    ax.grid(alpha=0.3)
    ax.legend()

    fig.tight_layout()
    sciezka = RESULTS / "figures" / nazwa_pliku
    sciezka.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(sciezka, dpi=150)
    plt.close(fig)
    return sciezka


def narysuj_obsuniecia(krzywe, tytul, nazwa_pliku):
    """Przebieg obsunięcia w czasie - ile procent poniżej dotychczasowego szczytu.

    Krzywa kapitału pokazuje, ile się zarobiło. Ta pokazuje, ile trzeba było
    po drodze wytrzymać - a to jest miara, po której inwestor realnie ocenia
    system. Dwie strategie o tym samym zwrocie mogą się tu różnić diametralnie.
    """
    fig, ax = plt.subplots(figsize=(12, 5))

    for nazwa, krzywa in krzywe.items():
        obsuniecie = (krzywa / krzywa.cummax() - 1) * 100
        gruba = 2.0 if nazwa in ("kup i trzymaj", "system V3") else 1.2
        styl = "--" if nazwa == "agent losowy" else "-"
        ax.plot(obsuniecie.index, obsuniecie, label=nazwa, linewidth=gruba,
                linestyle=styl)

    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_title(tytul)
    ax.set_xlabel("data")
    ax.set_ylabel("obsunięcie od szczytu [%]")
    ax.grid(alpha=0.3)
    ax.legend()

    fig.tight_layout()
    sciezka = RESULTS / "figures" / nazwa_pliku
    sciezka.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(sciezka, dpi=150)
    plt.close(fig)
    return sciezka


def narysuj_rozklad_R(rejestry, tytul, nazwa_pliku):
    """Rozkład wyników pojedynczych transakcji w jednostkach ryzyka.

    Pokazuje, skąd bierze się wynik. Przy stopie i take proficie o stałym
    stosunku rozkład jest niemal dwumodalny: skupisko przy -1 R (stop) i przy
    +1,5 R (cel). Widać na nim od razu, czy przewaga bierze się z częstszego
    trafiania celu, czy z czegoś innego - i dlaczego odchylenie wyniku
    pojedynczej transakcji jest tak duże, że utrudnia wykazanie istotności.
    """
    do_pokazania = {n: r for n, r in rejestry.items() if len(r) > 0}
    if not do_pokazania:
        return None

    ile = len(do_pokazania)
    fig, osie = plt.subplots(1, ile, figsize=(3.2 * ile, 4), sharey=True)
    if ile == 1:
        osie = [osie]

    for os, (nazwa, rejestr) in zip(osie, do_pokazania.items()):
        wyniki = rejestr["zysk_w_R"]
        os.hist(wyniki, bins=20, color="#4c72b0", alpha=0.75)
        os.axvline(0, color="black", linewidth=0.8)
        os.axvline(wyniki.mean(), color="#c44e52", linewidth=1.6,
                   label="średnia %.3f R" % wyniki.mean())
        os.set_title("%s\n(n = %d)" % (nazwa, len(wyniki)), fontsize=10)
        os.set_xlabel("wynik [R]")
        os.grid(alpha=0.3, axis="y")
        os.legend(fontsize=8)

    osie[0].set_ylabel("liczba transakcji")
    fig.suptitle(tytul)
    fig.tight_layout()

    sciezka = RESULTS / "figures" / nazwa_pliku
    sciezka.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(sciezka, dpi=150)
    plt.close(fig)
    return sciezka


def main():
    walidacyjny = "--walidacyjny" in sys.argv

    if walidacyjny:
        od, do, opis = SPLIT_TRAIN_END.date(), SPLIT_VALID_END.date(), "walidacyjny (2025)"
    else:
        od, do, opis = SPLIT_VALID_END.date(), DATE_END.date(), "TESTOWY (2026)"

    print("Zbiór %s: %s - %s" % (opis, od, do))
    if not walidacyjny:
        print("UWAGA: zbiór testowy uruchamiamy raz, po zamrożeniu parametrów.\n")

    swiece, m5 = wczytaj(od, do)
    print("Świec H1: %d\n" % len(swiece))

    metryki, krzywe, rejestry = {}, {}, {}

    # --- system wskaźnikowy ---
    # Zamrożony wariant to V3. Pozostałe pokazujemy dla kompletności, ale ich
    # wynik na zbiorze testowym niczego nie wybiera - wybór zapadł wcześniej,
    # na zbiorze uczącym, i po obejrzeniu tych liczb nie wolno go zmienić.
    for nazwa_wariantu, zbuduj_sygnaly in WARIANTY.items():
        etykieta = ("system %s (zamrożony)" if nazwa_wariantu == "V3" else "system %s") \
            % nazwa_wariantu

        transakcje, krzywa = oceń_system(swiece, m5, zbuduj_sygnaly(swiece))

        metryki[etykieta] = policz_metryki(krzywa, transakcje, INTERWAL, nazwa=etykieta)
        rejestry[etykieta] = transakcje
        if nazwa_wariantu == "V3":
            krzywe["system V3"] = krzywa

        print("%-26s %4d transakcji, zwrot %+7.2f%%"
              % (etykieta, len(transakcje), metryki[etykieta]["zwrot całkowity [%]"]),
              flush=True)

    # --- agenci ---
    print("\nagenci PPO:")
    agenci = oceń_agentow(swiece, m5)

    rozrzuty = {}
    for nazwa_wariantu, przebiegi in agenci.items():
        etykieta = "agent %s" % nazwa_wariantu
        _, transakcje_a, krzywa_a = przebieg_medianowy(przebiegi)

        metryki[etykieta] = policz_metryki(krzywa_a, transakcje_a, INTERWAL, nazwa=etykieta)
        krzywe[etykieta] = krzywa_a
        rejestry[etykieta] = transakcje_a
        rozrzuty[etykieta] = rozrzut_miedzy_ziarnami(przebiegi)

    # --- benchmark i kontrola ---
    bh = krzywa_dzienna(kup_i_trzymaj(swiece), swiece.index[0], swiece.index[-1])
    metryki["kup i trzymaj"] = policz_metryki(bh, nazwa="kup i trzymaj")
    krzywe["kup i trzymaj"] = bh

    transakcje_l, krzywa_l = oceń_losowego(swiece, m5)
    metryki["agent losowy"] = policz_metryki(krzywa_l, transakcje_l, INTERWAL,
                                             nazwa="agent losowy")
    krzywe["agent losowy"] = krzywa_l
    rejestry["agent losowy"] = transakcje_l

    # --- tabela centralna ---
    tabela = porownaj(**metryki)
    print("\n" + "=" * 95)
    print(tabela.to_string())
    print("=" * 95)

    # --- rozrzut agenta między ziarnami ---
    if rozrzuty:
        print("\nRozrzut agenta między ziarnami losowymi:")
        print(porownaj(**rozrzuty).to_string())

    # --- istotność ---
    print("\nIstotność przewagi (przedział ufności bootstrap):")
    istotnosc = porownaj(**{
        nazwa: czy_przewaga_istotna(rejestr)
        for nazwa, rejestr in rejestry.items() if len(rejestr) > 1
    })
    print(istotnosc.to_string())

    # --- czy agent faktycznie czegoś się nauczył ---
    print("\nZachowanie: udział kierunków i wynik każdego z nich")
    print(porownaj(**{
        nazwa: zachowanie(rejestr) for nazwa, rejestr in rejestry.items()
    }).to_string())

    # --- czy system różni się od agenta ---
    print("\nTest permutacyjny - czy podejścia różnią się istotnie:")
    for etykieta in [n for n in rejestry if n.startswith("agent ") and n != "agent losowy"]:
        if len(rejestry[etykieta]) > 1 and len(rejestry["system V3 (zamrożony)"]) > 1:
            roznica, p = test_permutacyjny(
                rejestry["system V3 (zamrożony)"]["zysk_w_R"], rejestry[etykieta]["zysk_w_R"],
                powtorzen=20000,
            )
            print("  system V3 kontra %-16s różnica %+.4f R, p = %.4f%s"
                  % (etykieta, roznica, p, "  <- istotna" if p < 0.05 else ""))

    # --- zapis ---
    przyrostek = "walidacyjny" if walidacyjny else "testowy"
    RESULTS.mkdir(parents=True, exist_ok=True)
    tabela.to_csv(RESULTS / ("porownanie_%s.csv" % przyrostek))
    istotnosc.to_csv(RESULTS / ("istotnosc_%s.csv" % przyrostek))
    if rozrzuty:
        porownaj(**rozrzuty).to_csv(RESULTS / ("rozrzut_ziaren_%s.csv" % przyrostek))

    # Rejestry transakcji - potrzebne do analizy najgorszych transakcji
    # i do odtworzenia wykresów bez ponownego uruchamiania całości.
    for nazwa, rejestr in rejestry.items():
        if len(rejestr):
            plik = nazwa.replace(" ", "_").replace("(", "").replace(")", "")
            rejestr.to_csv(RESULTS / ("transakcje_%s_%s.csv" % (plik, przyrostek)),
                           index=False)

    wykresy = [
        narysuj(krzywe, "Porównanie podejść, zbiór %s" % opis,
                "porownanie_%s.png" % przyrostek),
        narysuj_obsuniecia(krzywe, "Przebieg obsunięcia, zbiór %s" % opis,
                           "obsuniecia_%s.png" % przyrostek),
        narysuj_rozklad_R(
            {n: r for n, r in rejestry.items()
             if n in ("system V3 (zamrożony)", "agent 15lat", "agent losowy")},
            "Rozkład wyników transakcji, zbiór %s" % opis,
            "rozklad_R_%s.png" % przyrostek),
    ]

    print("\nZapisane: results/porownanie_%s.csv, istotnosc_%s.csv" % (przyrostek, przyrostek))
    print("Rejestry transakcji: results/transakcje_*_%s.csv" % przyrostek)
    for sciezka in wykresy:
        if sciezka:
            print("Wykres:   %s" % sciezka.name)


if __name__ == "__main__":
    main()
