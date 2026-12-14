"""Środowisko dla "nakarmionego agenta" i hybrydy agent + algorytm.

NAKARMIONY AGENT (N)
To ten sam agent PPO co wcześniej, ale do obserwacji dostaje wszystko, czym
posługuje się algorytm wskaźnikowy: położenie SMA(20) względem SMA(200) na D1,
H4 i H1, MACD dzienny, stany zgodności na D1, H4 i M15 oraz gotowe sygnały
algorytmu A-H1 i koncepcji 3. Agent nie musi więc sam odkrywać tych zależności
z surowych cen - jest nimi "nakarmiony" i może z nich skorzystać albo nie.

HYBRYDA (N+A)
Ten sam nakarmiony agent, ale algorytm ma prawo weta. Gdy agent chce kupić
albo sprzedać, a algorytm na to nie pozwala, akcja zamienia się w "nic nie
rób". Maska działa tak samo w treningu i w ocenie. Warianty maski:

    "sygnal"    wolno otworzyć pozycję tylko wtedy, gdy algorytm A-H1 daje
                sygnał, i tylko w jego kierunku. Agent pełni więc rolę
                filtra, który zatwierdza albo odrzuca sygnały algorytmu.
                To wariant główny: transakcje hybrydy są podzbiorem
                transakcji algorytmu, więc porównanie jest czyste.
    "kierunek"  wolno otwierać tylko w kierunku trendu D1, ale w dowolnej
                chwili - algorytm wyznacza kierunek, agent moment wejścia.
    "sygnal_K"  jak "sygnal", ale tylko przy pełnej zgodności interwałów
                (koncepcja 3). Używane wyłącznie w ocenie.

N i N+A mają IDENTYCZNĄ obserwację. Jedyną różnicą jest maska, więc różnica
wyników mówi wprost, ile daje sama maska.
"""

import numpy as np

from .srodowisko import SrodowiskoHandlu

MASKI = {None: None, "sygnal": "sygnal_A_H1", "kierunek": "kierunek_d1",
         "sygnal_K": "sygnal_K_H1"}

# Cechy liczone ze świec wyższych interwałów. Każda jest bezwymiarowa
# (odległości w jednostkach ATR albo stany -1/0/+1), tak jak dotychczasowe.
NOWE_CECHY = ["d1_sma", "d1_cena_sma20", "d1_cena_sma200", "d1_hist", "d1_macd",
              "h4_sma", "h4_hist", "h1_sma", "stan_d1", "stan_h4", "stan_m15",
              "kierunek_d1", "sygnal_A", "sygnal_K"]


def nowe_cechy(df):
    cechy = {}
    cechy["d1_sma"] = (df["sma20_d1"] - df["sma200_d1"]) / df["atr_d1"]
    cechy["d1_cena_sma20"] = (df["close"] - df["sma20_d1"]) / df["atr_d1"]
    cechy["d1_cena_sma200"] = (df["close"] - df["sma200_d1"]) / df["atr_d1"]
    cechy["d1_hist"] = df["hist_d1"] / df["atr_d1"]
    cechy["d1_macd"] = df["macd_d1"] / df["atr_d1"]
    cechy["h4_sma"] = (df["sma20_h4"] - df["sma200_h4"]) / df["atr_h4"]
    cechy["h4_hist"] = df["hist_h4"] / df["atr_h4"]
    cechy["h1_sma"] = (df["sma20_h1"] - df["sma200_h1"]) / df["atr"]
    cechy["stan_d1"] = df["stan_d1"]
    cechy["stan_h4"] = df["stan_h4"]
    cechy["stan_m15"] = df["stan_m15"]
    cechy["kierunek_d1"] = df["kierunek_d1"]
    cechy["sygnal_A"] = df["sygnal_A_H1"]
    cechy["sygnal_K"] = df["sygnal_K_H1"]
    return cechy


class SrodowiskoKoncepcji(SrodowiskoHandlu):
    def __init__(self, swiece, m5, *args, maska=None, **kwargs):
        if maska not in MASKI:
            raise ValueError("Nieznana maska: %r" % (maska,))
        self.maska = maska
        kolumna = MASKI[maska]
        self._dozwolone = (None if kolumna is None
                           else swiece[kolumna].fillna(0.0).to_numpy(dtype=float))
        self.odrzucone_przez_maske = 0
        super().__init__(swiece, m5, *args, **kwargs)

    def _przygotuj_cechy(self):
        cechy = super()._przygotuj_cechy()
        for nazwa, wartosc in nowe_cechy(self.swiece).items():
            cechy[nazwa] = wartosc
        return cechy.replace([np.inf, -np.inf], np.nan).fillna(0.0)

    def dozwolony_kierunek(self, i=None):
        """Kierunek, w którym maska pozwala otworzyć pozycję na świecy i.

        Decyzja wykonywana na otwarciu świecy i zapada na zamknięciu świecy i-1,
        więc maskę czytamy ze świecy i-1 - tej samej, którą widzi agent.
        """
        i = self.i if i is None else i
        if self._dozwolone is None:
            return None
        return self._dozwolone[i - 1]

    def step(self, akcja):
        akcja = int(akcja)
        if self._dozwolone is not None and akcja != 0 and self.pozycja is None:
            kierunek = 1 if akcja == 1 else -1
            if self.dozwolony_kierunek() != kierunek:
                akcja = 0
                self.odrzucone_przez_maske += 1
        return super().step(akcja)
