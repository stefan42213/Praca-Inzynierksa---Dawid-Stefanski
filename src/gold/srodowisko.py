"""Środowisko Gymnasium: decyzja po close, wykonanie na kolejnym open.

Mechanikę zleceń i wycenę realizuje wyłącznie SilnikHandlu. Epizod ma jawny
skończony horyzont i kończy się likwidacją; pozostały czas jest w obserwacji.
To zakończenie zadania (terminated), a nie zewnętrzny TimeLimit (truncated).
"""

import gymnasium as gym
import numpy as np
import pandas as pd
from gymnasium import spaces

from .config import KAPITAL_POCZATKOWY, RYZYKO_NA_TRANSAKCJE, SESSION_TZ
from .data import czy_w_sesji
from .silnik import SilnikHandlu

NIC_NIE_ROB, KUP, SPRZEDAJ = 0, 1, 2
DLUGOSC_OKNA = 20
NAGRODA_PROSTA = "prosta"
NAGRODA_SHARPE = "sharpe"
ETA_SHARPE = 0.01


class SrodowiskoHandlu(gym.Env):
    metadata = {"render_modes": []}

    def __init__(self, swiece, m5, normalizacja=None, mnoznik_stopu=None,
                 rr=None, swap=None, dlugosc_epizodu=None, ziarno=0,
                 nagroda=NAGRODA_PROSTA, **koszty):
        super().__init__()
        if nagroda not in (NAGRODA_PROSTA, NAGRODA_SHARPE):
            raise ValueError("Nieznana funkcja nagrody: " + str(nagroda))
        if dlugosc_epizodu is not None and (
                not isinstance(dlugosc_epizodu, int) or dlugosc_epizodu < 1
                or dlugosc_epizodu > len(swiece) - DLUGOSC_OKNA):
            raise ValueError("Epizod musi mieścić się w danych po oknie obserwacji")
        self.swiece, self.m5, self.czasy = swiece, m5, swiece.index
        self.silnik = SilnikHandlu(swiece, m5, czy_w_sesji(swiece.index),
                                  mnoznik_stopu, rr, swap, **koszty)
        self.dlugosc_epizodu = dlugosc_epizodu
        self.rodzaj_nagrody = nagroda
        self.losowe = np.random.default_rng(ziarno)
        self.w_sesji = self.silnik.wolno
        self.cechy = self._przygotuj_cechy()
        ceny = swiece["close"].to_numpy(dtype=float)
        if not np.isfinite(ceny).all() or (ceny <= 0).any():
            raise ValueError("Close musi być dodatnie i skończone")
        self._zwroty = np.r_[0.0, np.diff(np.log(ceny))]
        self.normalizacja = (policz_normalizacje(self.cechy, self._zwroty[1:])
                              if normalizacja is None else normalizacja)
        self._znormalizowane = self._znormalizuj()
        # Poza rynkiem: odległości SL/TP, niezrealizowane R, equity/start,
        # momenty DSR, czas do likwidacji, kierunek i maska wejścia.
        rozmiar = DLUGOSC_OKNA + self._znormalizowane.shape[1] + 9
        self.observation_space = spaces.Box(-10.0, 10.0, shape=(rozmiar,), dtype=np.float32)
        self.action_space = spaces.Discrete(3)
        self.reset()

    @property
    def kapital(self):
        return self.silnik.kapital

    @property
    def pozycja(self):
        return self.silnik.pozycja

    @property
    def transakcje(self):
        return self.silnik.transakcje

    def _przygotuj_cechy(self):
        df = self.swiece
        cechy = pd.DataFrame(index=df.index)
        cechy["hist_atr"] = df["hist"] / df["atr"]
        cechy["macd_atr"] = df["macd"] / df["atr"]
        cechy["rsi"] = df["rsi"] / 100
        typowy = (df["atr_sredni"] if "atr_sredni" in df else
                  df["atr"].rolling(200, min_periods=50).mean())
        cechy["atr_wzgl"] = df["atr"] / typowy
        if "ema200_h1" in df:
            cechy["nad_ema"] = (df["close"] - df["ema200_h1"]) / df["atr"]
        lokalny = (df.index + self.silnik.interwal).tz_convert(SESSION_TZ)
        cechy["pora_dnia"] = (lokalny.hour + lokalny.minute / 60 - 9) / 10
        return cechy.replace([np.inf, -np.inf], np.nan).fillna(0.0)

    def _znormalizuj(self):
        srednie, odchylenia = self.normalizacja["srednie"], self.normalizacja["odchylenia"]
        if not srednie.index.equals(self.cechy.columns) or not odchylenia.index.equals(self.cechy.columns):
            raise ValueError("Normalizacja dotyczy innego zestawu lub kolejności cech")
        if (not np.isfinite(srednie).all() or not np.isfinite(odchylenia).all()
                or (odchylenia <= 0).any()
                or not np.isfinite(self.normalizacja["odchylenie_zwrotow"])
                or self.normalizacja["odchylenie_zwrotow"] <= 0):
            raise ValueError("Niepoprawne statystyki normalizacji")
        return ((self.cechy - srednie) / odchylenia).clip(-10, 10).to_numpy(dtype=np.float32)

    def _obserwacja(self):
        # i jest INDEKSEM NASTĘPNEJ świecy. Nic o niej poza harmonogramem nie
        # trafia do obserwacji, wyceny rachunku ani nagrody.
        zwroty = np.zeros(DLUGOSC_OKNA, dtype=np.float32)
        wycinek = self._zwroty[max(1, self.i - DLUGOSC_OKNA):self.i]
        if len(wycinek):
            zwroty[-len(wycinek):] = wycinek / self.normalizacja["odchylenie_zwrotow"]
        stan = [0.0, 0.0, 0.0]
        p = self.pozycja
        if p is not None:
            cena = self.silnik.ceny["bid_close" if p["kierunek"] == 1 else "ask_close"][self.i - 1]
            odleglosc = abs(p["cena_wejscia"] - p["stop"])
            stan = [(cena - p["stop"]) * p["kierunek"] / odleglosc,
                    (p["cel"] - cena) * p["kierunek"] / odleglosc,
                    (self.silnik.equity - self.kapital) / p["kwota_ryzyka"]]
        stan += [
            self.silnik.equity / KAPITAL_POCZATKOWY - 1,
            self.srednia_zwrotow, np.sqrt(max(self.srednia_kwadratow, 0)),
            (self.koniec_epizodu - self.i) / (self.koniec_epizodu - self.poczatek_epizodu),
            0.0 if p is None else float(p["kierunek"]),
            float(not self._koniec and self.w_sesji[self.i] and p is None),
        ]
        return np.clip(np.concatenate([zwroty, self._znormalizowane[self.i - 1], stan]),
                       -10, 10).astype(np.float32)

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        if seed is not None:
            self.losowe = np.random.default_rng(seed)
        if self.dlugosc_epizodu is None:
            self.poczatek_epizodu = 1
            self.koniec_epizodu = len(self.swiece)
        else:
            ostatni_start = len(self.swiece) - self.dlugosc_epizodu
            self.poczatek_epizodu = int(self.losowe.integers(DLUGOSC_OKNA, ostatni_start + 1))
            self.koniec_epizodu = self.poczatek_epizodu + self.dlugosc_epizodu
        self.i = self.poczatek_epizodu
        self._koniec = False
        self.silnik.reset()
        self.srednia_zwrotow = self.srednia_kwadratow = 0.0
        return self._obserwacja(), {}

    def step(self, akcja):
        if self._koniec:
            raise RuntimeError("Epizod zakończony; wywołaj reset()")
        if not self.action_space.contains(akcja):
            raise ValueError("Akcja musi być 0, 1 lub 2")
        kapital_przed = self.silnik.equity
        ostatni = self.i == self.koniec_epizodu - 1
        self.silnik.krok(self.i, {0: 0, 1: 1, 2: -1}[int(akcja)], ostatni=ostatni)
        self.i += 1
        # Gymnasium wymaga bool Pythona, nie numpy.bool_ z wyceny portfela.
        self._koniec = bool(ostatni or self.silnik.equity <= 0)
        nagroda = self._nagroda(kapital_przed)
        return self._obserwacja(), nagroda, self._koniec, False, {
            "kapital": self.kapital, "equity": self.silnik.equity,
        }

    def _wartosc_rachunku(self):
        return self.silnik.equity

    def _nagroda(self, kapital_przed):
        # Zmiana equity / poprzednie equity, skalowana przez stałe ryzyko 1%.
        zmiana = (self.silnik.equity - kapital_przed) / max(
            kapital_przed * RYZYKO_NA_TRANSAKCJE, 1e-9)
        zmiana = float(np.clip(zmiana, -10, 10))
        if self.rodzaj_nagrody == NAGRODA_SHARPE:
            return self._nagroda_sharpe(zmiana)
        return zmiana

    def _nagroda_sharpe(self, zwrot):
        """Różnicowy wskaźnik Sharpe'a (Moody i Saffell).

        Nagroda prosta nie zawiera jawnej kary za wariancję. Suma zwrotów
        skalowanych i obciętych nie jest jednak tożsama ze zwrotem łącznym.

        Ten wariant premiuje zysk, który POPRAWIA stosunek zwrotu do zmienności.
        Utrzymujemy wykładniczo wygładzone oszacowania średniej zwrotów (A)
        i średniej ich kwadratów (B), a nagrodą jest przyrost wskaźnika Sharpe'a
        wynikający z bieżącego zwrotu:

            D = (B·ΔA − ½·A·ΔB) / (B − A²)^{3/2}

        gdzie ΔA = zwrot − A, ΔB = zwrot² − B, a A i B pochodzą z poprzedniego
        kroku. D jest pochodną względem współczynnika aktualizacji momentów
        w zerze, przy ustalonych poprzednich momentach. Opisuje lokalny wpływ
        nowego zwrotu na wygładzony Sharpe, a nie dokładny przyrost końcowej
        miary. Dyskonto PPO, przycinanie nagród i skończone epizody oznaczają,
        że maksymalizacja sumy nagród nie jest równoważna maksymalizacji
        rocznego Sharpe'a raportowanego w wynikach.
        """
        A, B = self.srednia_zwrotow, self.srednia_kwadratow

        delta_A = zwrot - A
        delta_B = zwrot ** 2 - B

        wariancja = B - A ** 2

        # Na początku epizodu wariancja jest zerowa albo ujemna numerycznie -
        # nie ma jeszcze czego dzielić, więc nagroda wynosi zero, a my tylko
        # zbieramy statystyki.
        if wariancja <= 1e-9:
            nagroda = 0.0
        else:
            nagroda = (B * delta_A - 0.5 * A * delta_B) / (wariancja ** 1.5)
            nagroda = float(np.clip(nagroda, -10.0, 10.0))

        self.srednia_zwrotow = A + ETA_SHARPE * delta_A
        self.srednia_kwadratow = B + ETA_SHARPE * delta_B

        return nagroda


    def rejestr_transakcji(self):
        return self.silnik.rejestr()

    def krzywa_kapitalu(self):
        return self.silnik.krzywa()


def policz_normalizacje(cechy, zwroty=None):
    """Statystyki wyłącznie danych uczących; zapisujemy je razem z modelem."""
    if len(cechy) < 2 or not np.isfinite(cechy.to_numpy()).all():
        raise ValueError("Normalizacja wymaga co najmniej dwóch skończonych obserwacji")
    odchylenia = cechy.std().where(lambda x: x > 1e-12, 1.0)
    odchylenie_zwrotow = float(np.std(zwroty)) if zwroty is not None else 0.01
    if not np.isfinite(odchylenie_zwrotow) or odchylenie_zwrotow <= 1e-12:
        odchylenie_zwrotow = 0.01
    return {"srednie": cechy.mean(), "odchylenia": odchylenia,
            "odchylenie_zwrotow": odchylenie_zwrotow}
