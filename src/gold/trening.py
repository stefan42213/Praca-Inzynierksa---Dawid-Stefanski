"""Trening agenta uczenia ze wzmocnieniem algorytmem PPO.

Agent uczy się handlować metodą prób i błędów: dostaje stan rynku, wybiera akcję,
dostaje nagrodę albo karę, i po wielu tysiącach powtórzeń wypracowuje politykę
działania.

Dwie rzeczy, które w pracach o uczeniu ze wzmocnieniem w tradingu bywają robione
źle, a tu są zrobione świadomie:

1. TRENUJEMY NA KILKU ZIARNACH LOSOWYCH. Pojedynczy przebieg niczego nie dowodzi -
   wyniki potrafią różnić się skrajnie między ziarnami, bo inicjalizacja sieci
   i kolejność losowanych epizodów są przypadkowe. Raportujemy medianę i rozrzut,
   a nie najlepszy przebieg.

2. NORMALIZACJA LICZONA WYŁĄCZNIE NA ZBIORZE UCZĄCYM. Policzona na całości
   oznaczałaby, że agent zna średnie z okresu, którego jeszcze nie widział.
   To jest zaglądanie w przyszłość tylnymi drzwiami i najczęstsza przyczyna
   nierealnie dobrych wyników w tego typu pracach.

Uruchomienie:
    .venv/bin/python -m src.gold.trening              # pełny trening
    .venv/bin/python -m src.gold.trening --szybki     # krótki przebieg kontrolny
"""

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import EvalCallback
from stable_baselines3.common.callbacks import BaseCallback
import torch
from stable_baselines3.common.monitor import Monitor

from .config import (DATA_PROCESSED, RESULTS, SPLIT_TRAIN_END, SPLIT_VALID_END,
                     WARIANTY_TRENINGU)
from .indicators import dodaj_wskazniki
from .metryki import krzywa_dzienna, policz_metryki, wskaznik_sharpea, zwroty_dzienne
from .srodowisko import (NAGRODA_PROSTA, SrodowiskoHandlu,
                         policz_normalizacje, DLUGOSC_OKNA)
from .system import dodaj_trend_z_h1
from .zbiory import wczytaj_rynek
from .artefakty import zapisz_model

torch.set_num_threads(1)

# Interwał decyzyjny wybrany na etapie 4: na M15 koszty transakcyjne zjadały
# całą przewagę, na H1 system wychodzi na plus. Agent gra na tych samych
# zasadach co system regułowy, więc musi używać tego samego interwału.
INTERWAL = "H1"
MNOZNIK_STOPU = 4.0

# Długość epizodu w świecach. Około trzech miesięcy handlu - dość, żeby agent
# zobaczył sensowny kawałek rynku, i dość mało, żeby zdążył zaliczyć wiele
# różnych okresów zamiast wciąż tego samego przebiegu od początku zbioru.
DLUGOSC_EPIZODU = 2000

ZIARNA = [0, 1, 2, 3, 4]
KROKOW_TRENINGU = 300_000


def wczytaj(od, do):
    return wczytaj_rynek(od, do)


def normalizacja_ze_zbioru_uczacego(swiece_uczace, m5):
    """Liczy statystyki normalizacji na zbiorze uczącym i tylko na nim."""
    wzorzec = SrodowiskoHandlu(swiece_uczace, m5, mnoznik_stopu=MNOZNIK_STOPU)

    zwroty = np.diff(np.log(swiece_uczace["close"].to_numpy()))

    return policz_normalizacje(wzorzec.cechy, zwroty)


class WyborModelu(BaseCallback):
    """Jedno kryterium dla obu nagród: dzienny Sharpe equity na walidacji."""

    def __init__(self, swiece, m5, normalizacja, katalog, co_ile, *, nagroda):
        super().__init__()
        self.swiece, self.m5, self.normalizacja = swiece, m5, normalizacja
        self.katalog, self.co_ile = Path(katalog), co_ile
        self.nagroda = nagroda
        self.best_mean_reward = -np.inf
        self.najlepszy_krok = None
        self.oceny = []

    def ocen_teraz(self):
        transakcje, krzywa = oceń(self.model, self.swiece, self.m5, self.normalizacja,
                                 nagroda=self.nagroda)
        metryki = policz_metryki(krzywa, transakcje, pd.Timedelta("1h"))
        sharpe = wskaznik_sharpea(zwroty_dzienne(krzywa))
        wynik = sharpe if np.isfinite(sharpe) else -np.inf
        self.oceny.append({"krok": self.num_timesteps, "Sharpe": sharpe,
                           "zwrot [%]": metryki["zwrot całkowity [%]"],
                           "transakcji": len(transakcje)})
        # Zachowujemy każdy oceniany checkpoint, by późniejszy audyt mógł
        # odtworzyć selekcję bez powtarzania uczenia i bez wyboru na roku 2026.
        zapisz_model(self.model, self.katalog / "checkpointy" / f"krok_{self.num_timesteps}.zip",
                     self.normalizacja, nagroda=self.nagroda,
                     kryterium="checkpoint przed selekcją; ocena na walidacji")
        # Pierwsza ocena zawsze zapisuje model bieżącego przebiegu. Brak transakcji
        # nie pozwala załadować checkpointu pozostałego po innym uruchomieniu.
        if self.najlepszy_krok is None or wynik > self.best_mean_reward:
            self.best_mean_reward = wynik
            self.najlepszy_krok = self.num_timesteps
            self.katalog.mkdir(parents=True, exist_ok=True)
            self.model.save(self.katalog / "best_model.zip")

    def _on_step(self):
        if self.num_timesteps % self.co_ile == 0:
            self.ocen_teraz()
        return True

    def _on_training_end(self):
        if not self.oceny or self.oceny[-1]["krok"] != self.num_timesteps:
            self.ocen_teraz()
        pd.DataFrame(self.oceny).to_csv(self.katalog / "oceny.csv", index=False)


def wytrenuj_z_wyborem_modelu(swiece_uczace, m5_uczace, swiece_wal, m5_wal,
                              normalizacja, ziarno, krokow,
                              nagroda=NAGRODA_PROSTA, co_ile=50_000, katalog=None):
    """Stały budżet, checkpoint selection na walidacji (bez early stopping).

    Ten sam finansowy Sharpe jest kryterium dla obu funkcji nagrody. Każdy
    przebieg ocenia też ostatni krok, nawet gdy budżet jest mniejszy od co_ile.
    """
    if krokow < 1 or co_ile < 1:
        raise ValueError("Budżet i częstotliwość oceny muszą być dodatnie")
    if swiece_uczace.index[-1] >= swiece_wal.index[0]:
        raise ValueError("Zbiór uczący i walidacyjny muszą być rozłączne chronologicznie")
    katalog = (RESULTS / "modele" / ("ziarno%d_%s" % (ziarno, nagroda))
               if katalog is None else Path(katalog))
    srodowisko = SrodowiskoHandlu(
        swiece_uczace, m5_uczace, normalizacja=normalizacja,
        mnoznik_stopu=MNOZNIK_STOPU,
        dlugosc_epizodu=min(DLUGOSC_EPIZODU, len(swiece_uczace) - DLUGOSC_OKNA),
        ziarno=ziarno, nagroda=nagroda,
    )
    kontrola = WyborModelu(swiece_wal, m5_wal, normalizacja, katalog, co_ile,
                           nagroda=nagroda)
    model = PPO("MlpPolicy", srodowisko, seed=ziarno, verbose=0, device="cpu")
    start = time.time()
    model.learn(total_timesteps=krokow, callback=kontrola)
    czas = time.time() - start
    zapisz_model(model, katalog / "last_model.zip", normalizacja,
                 ziarno=ziarno, nagroda=nagroda, budzet=krokow, kryterium="ostatni krok")
    model = PPO.load(katalog / "best_model.zip", device="cpu")
    zapisz_model(model, katalog / "best_model.zip", normalizacja,
                 ziarno=ziarno, nagroda=nagroda, budzet=krokow,
                 wybrany_krok=kontrola.najlepszy_krok, kryterium="Sharpe dzienny equity",
                 od_uczenia=str(swiece_uczace.index[0]), do_uczenia=str(swiece_uczace.index[-1]),
                 od_walidacji=str(swiece_wal.index[0]), do_walidacji=str(swiece_wal.index[-1]))
    return model, czas, float(kontrola.best_mean_reward)


def wytrenuj(swiece, m5, normalizacja, ziarno, krokow, nagroda=NAGRODA_PROSTA):
    """Jeden przebieg treningu. Zwraca (model, czas w sekundach)."""
    srodowisko = SrodowiskoHandlu(
        swiece, m5, normalizacja=normalizacja, mnoznik_stopu=MNOZNIK_STOPU,
        dlugosc_epizodu=min(DLUGOSC_EPIZODU, len(swiece) - DLUGOSC_OKNA), ziarno=ziarno, nagroda=nagroda,
    )

    if krokow < 1:
        raise ValueError("Budżet treningu musi być dodatni")
    model = PPO("MlpPolicy", srodowisko, seed=ziarno, verbose=0, device="cpu")

    start = time.time()
    model.learn(total_timesteps=krokow, progress_bar=False)

    return model, time.time() - start


def oceń(model, swiece, m5, normalizacja, swap=None, *, nagroda, **koszty):
    """Puszcza wytrenowanego agenta przez cały podany okres, bez uczenia się.

    Epizod obejmuje całość, a nie losowy wycinek - to jest ocena, a nie trening.
    `swap` pozwala doliczyć punkty swapowe na etapie oceny; None bierze wartość
    domyślną z config. Rodzaj nagrody jest obowiązkowy: steruje również
    aktualizacją momentów będących częścią obserwacji polityki. Pomijanie
    nagrody w czasie oceny nie pozwala wyzerować tych wejść sieci.
    """
    srodowisko = SrodowiskoHandlu(
        swiece, m5, normalizacja=normalizacja, mnoznik_stopu=MNOZNIK_STOPU,
        swap=swap, nagroda=nagroda, **koszty,
    )
    obserwacja, _ = srodowisko.reset()

    koniec = False
    while not koniec:
        akcja, _ = model.predict(obserwacja, deterministic=True)
        obserwacja, _, koniec, _, _ = srodowisko.step(int(akcja))

    transakcje = srodowisko.rejestr_transakcji()
    kapital = srodowisko.krzywa_kapitalu()

    krzywa = krzywa_dzienna(kapital, swiece.index[0], swiece.index[-1])

    return transakcje, krzywa


def main():
    szybki = "--szybki" in sys.argv

    krokow = 20_000 if szybki else KROKOW_TRENINGU
    ziarna = [0] if szybki else ZIARNA
    warianty = {"15lat": WARIANTY_TRENINGU["15lat"]} if szybki else WARIANTY_TRENINGU

    print("Trening PPO: %d kroków, ziarna %s, warianty %s"
          % (krokow, ziarna, list(warianty)))

    swiece_wal, m5_wal = wczytaj(SPLIT_TRAIN_END.date(), SPLIT_VALID_END.date())

    wyniki = []

    for nazwa_wariantu, poczatek in warianty.items():
        print("\n=== wariant treningu: %s (od %s) ==="
              % (nazwa_wariantu, poczatek.date()), flush=True)

        swiece, m5 = wczytaj(poczatek.date(), SPLIT_TRAIN_END.date())
        print("świec H1 w zbiorze uczącym: %d" % len(swiece))

        normalizacja = normalizacja_ze_zbioru_uczacego(swiece, m5)

        for ziarno in ziarna:
            model, czas = wytrenuj(swiece, m5, normalizacja, ziarno, krokow)

            transakcje, krzywa = oceń(model, swiece_wal, m5_wal, normalizacja,
                                     nagroda=NAGRODA_PROSTA)
            metryki = policz_metryki(krzywa, transakcje, pd.Timedelta("1h"))

            wyniki.append({
                "wariant": nazwa_wariantu,
                "ziarno": ziarno,
                "transakcji": len(transakcje),
                "zwrot walid. [%]": metryki["zwrot całkowity [%]"],
                "oczek. [R]": metryki.get("oczekiwana wartość [R]", np.nan),
                "obsunięcie [%]": metryki["maks. obsunięcie [%]"],
                "czas treningu [s]": round(czas),
            })

            print("  ziarno %d: %5d transakcji, zwrot %+7.2f%%, %.0f s"
                  % (ziarno, len(transakcje), metryki["zwrot całkowity [%]"], czas),
                  flush=True)

            if not szybki:
                zapisz_model(model, RESULTS / ("model_ppo_%s_ziarno%d" % (nazwa_wariantu, ziarno)),
                             normalizacja, ziarno=ziarno, wariant=nazwa_wariantu,
                             budzet=krokow, nagroda=NAGRODA_PROSTA)

    tabela = pd.DataFrame(wyniki)

    print("\n" + "=" * 70)
    print(tabela.to_string(index=False))

    if not szybki:
        RESULTS.mkdir(parents=True, exist_ok=True)
        tabela.to_csv(RESULTS / "trening_agenta.csv", index=False)
        print("\nZapisane: results/trening_agenta.csv")


if __name__ == "__main__":
    main()
