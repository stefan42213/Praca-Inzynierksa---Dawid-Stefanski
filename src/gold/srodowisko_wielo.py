"""Środowisko uczące agenta na kilku instrumentach naraz.

HANDLUJEMY WYŁĄCZNIE ZŁOTEM. Wszystkie wyniki w pracy pochodzą ze złota, ocena
odbywa się wyłącznie na złocie, a srebro i ropa nie trafiają do żadnej tabeli.
Służą jedynie jako dodatkowy materiał treningowy.

Powód jest zmierzony, a nie teoretyczny. Badanie w `dlugosc_treningu.py`
pokazało, że głównym problemem agenta jest przeuczenie: im dłużej uczy się
na złocie z lat 2011-2024, tym gorzej wypada na danych, których nie widział
(mediana zwrotu spada z +9,84% przy 300 tys. kroków do +2,74% przy 3 mln).
Agent uczy się osobliwości tego jednego szeregu zamiast handlu.

Zhang i in. raportują, że trening na przekroju wielu kontraktów istotnie
ogranicza to zjawisko. Mechanizm jest prosty: wzorzec, który działa jednocześnie
na złocie, srebrze i ropie, ma znacznie większą szansę być czymś rzeczywistym
niż wzorzec dopasowany do jednego szeregu.

Jest to wykonalne tylko dlatego, że wszystkie cechy w obserwacji są bezwymiarowe
- histogram MACD w jednostkach ATR, RSI podzielone przez 100, odległość od EMA
w ATR. Ta sama obserwacja znaczy więc to samo na złocie po 4500 dolarów
i na srebrze po 25. Gdyby cechy były wyrażone w dolarach, przeniesienie
nauczonej polityki byłoby niemożliwe.
"""

import gymnasium as gym
import numpy as np

from .srodowisko import SrodowiskoHandlu


class SrodowiskoWieloinstrumentowe(gym.Env):
    """Losuje instrument na początku każdego epizodu i oddaje mu sterowanie.

    Dla algorytmu uczącego wygląda to jak jedno środowisko - dostaje obserwacje
    o tym samym kształcie i nagrody w tej samej skali. Agent nie wie, na którym
    instrumencie akurat gra, i o to właśnie chodzi: ma się nauczyć czegoś, co
    działa niezależnie od tego.
    """

    metadata = {"render_modes": []}

    def __init__(self, srodowiska, wagi=None, ziarno=0):
        """
        srodowiska - lista gotowych obiektów SrodowiskoHandlu, po jednym
                     na instrument
        wagi       - jak często losować każdy z nich; None znaczy po równo.
                     Przydatne, gdy chcemy, żeby złoto pojawiało się częściej
                     niż instrumenty pomocnicze.
        """
        super().__init__()

        if not srodowiska:
            raise ValueError("Trzeba podać co najmniej jedno środowisko")

        ksztalty = {s.observation_space.shape for s in srodowiska}
        if len(ksztalty) > 1:
            raise ValueError(
                "Środowiska różnią się kształtem obserwacji: %s. Najczęstsza "
                "przyczyna to brak kolumny ema200_h1 w jednym z instrumentów."
                % ksztalty
            )

        self.srodowiska = srodowiska
        self.losowe = np.random.default_rng(ziarno)

        if wagi is None:
            self.wagi = np.ones(len(srodowiska)) / len(srodowiska)
        else:
            wagi = np.asarray(wagi, dtype=float)
            if (wagi.shape != (len(srodowiska),) or not np.isfinite(wagi).all()
                    or (wagi < 0).any() or wagi.sum() <= 0):
                raise ValueError("Wagi muszą być nieujemne, skończone, zgodne z liczbą instrumentów i mieć dodatnią sumę")
            self.wagi = wagi / wagi.sum()

        self.observation_space = srodowiska[0].observation_space
        self.action_space = srodowiska[0].action_space

        self.biezace = srodowiska[0]
        self.ile_epizodow = np.zeros(len(srodowiska), dtype=int)

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)

        # Umowa gymnasium: reset z podanym ziarnem ma być powtarzalny. Dotyczy
        # to również wyboru instrumentu, nie tylko przebiegu w jego obrębie.
        if seed is not None:
            self.losowe = np.random.default_rng(seed)

        numer = int(self.losowe.choice(len(self.srodowiska), p=self.wagi))
        self.ile_epizodow[numer] += 1
        self.biezace = self.srodowiska[numer]

        # Ziarno potomne także przy seed=None: zresetowanie rodzica steruje
        # pełną sekwencją epizodów, nie tylko wyborem instrumentu.
        potomne = int(self.losowe.integers(0, 2**31 - 1))
        return self.biezace.reset(seed=potomne, options=options)

    def step(self, akcja):
        return self.biezace.step(akcja)

    def rozklad_epizodow(self):
        """Ile epizodów przypadło na każdy instrument - do sprawdzenia w logach."""
        return self.ile_epizodow.copy()
