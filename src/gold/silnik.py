"""Wspólny, chronologiczny rachunek dla backtestu i środowiska RL.

Krok: stan po poprzednim close -> ewentualne wejście na open -> SL/TP ->
wycena na close. Jeśli pozycja istniała na początku kroku, akcja jest ignorowana,
nawet gdy pozycja zostanie zamknięta później w tej świecy.
"""

import numpy as np
import pandas as pd

from .config import (KAPITAL_POCZATKOWY, MAKS_DZWIGNIA, MNOZNIK_ATR_STOP,
                     POSLIZG, PROWIZJA, PUNKTY_SWAPOWE, RISK_REWARD,
                     RYZYKO_NA_TRANSAKCJE)
from .data import dlugosc_swiecy
from .symulacja import policz_poziomy, policz_swap, policz_zysk, zbuduj_wpis, zrzut_wskaznikow

KOLUMNY_REJESTRU = [
    "wejscie", "wyjscie", "kierunek", "cena_wejscia", "cena_wyjscia", "stop", "cel",
    "wielkosc", "powod", "zysk", "zysk_w_R", "koszt_spreadu", "koszt_swapu",
    "koszt_prowizji", "koszt_poslizgu", "kwota_ryzyka", "dzwignia", "kapital_po",
]


def kwotowania(df, mnoznik_spreadu=1.0):
    """Tablice cen; modyfikacja spreadu służy wyłącznie analizie wrażliwości."""
    wynik = {}
    for pole in ("open", "high", "low", "close"):
        bid = df["bid_" + pole].to_numpy(dtype=float)
        ask = df["ask_" + pole].to_numpy(dtype=float)
        mid = (bid + ask) / 2
        polowa = (ask - bid) * mnoznik_spreadu / 2
        wynik["bid_" + pole] = mid - polowa
        wynik["ask_" + pole] = mid + polowa
    return wynik


def trafienie(ceny, j, pozycja, czas, koniec):
    """Cena stop-market w luce, limit TP, pesymistyczne SL przed TP w OHLC.

    Czas dotknięcia poziomu nie jest znany w OHLC: zapisujemy koniec świecy
    jako górną granicę czasu wykonania; wykonanie w luce znamy na otwarciu.
    """
    k = pozycja["kierunek"]
    strona = "bid_" if k == 1 else "ask_"
    otwarcie = ceny[strona + "open"][j]
    stop, cel = pozycja["stop"], pozycja["cel"]
    if k * (otwarcie - stop) <= 0:
        return "stop", float(otwarcie), czas
    if k * (otwarcie - cel) >= 0:
        # Konserwatywne wykonanie limitu bez poprawy ceny w korzystnej luce.
        return "cel", cel, czas
    nisko, wysoko = ceny[strona + "low"][j], ceny[strona + "high"][j]
    stop_dotkniety = nisko <= stop if k == 1 else wysoko >= stop
    cel_dotkniety = wysoko >= cel if k == 1 else nisko <= cel
    if stop_dotkniety:
        return "stop", stop, koniec
    if cel_dotkniety:
        return "cel", cel, koniec
    return None


class SilnikHandlu:
    """Jedna pozycja, wycena likwidacyjna bid/ask, koszty i rejestr."""

    def __init__(self, swiece, m5, wolno_otwierac=None, mnoznik_stopu=None,
                 rr=None, swap=None, prowizja=PROWIZJA, poslizg=POSLIZG,
                 maks_dzwignia=MAKS_DZWIGNIA, mnoznik_spreadu=1.0):
        if len(swiece) < 2:
            raise ValueError("Potrzebne są co najmniej dwie świece")
        for nazwa, ramka in (("świece", swiece), ("M5", m5)):
            if (not isinstance(ramka.index, pd.DatetimeIndex) or ramka.index.tz is None
                    or not ramka.index.is_monotonic_increasing or not ramka.index.is_unique):
                raise ValueError("%s: indeks musi być rosnący, unikalny i ze strefą" % nazwa)
        self.swiece = swiece
        self.czasy = swiece.index
        self.interwal = dlugosc_swiecy(swiece)
        self.konce = self.czasy + self.interwal
        self.ceny = kwotowania(swiece, mnoznik_spreadu)
        if any(not np.isfinite(a).all() or (a <= 0).any() for a in self.ceny.values()):
            raise ValueError("Ceny wykonania muszą być dodatnie i skończone")
        surowe_m5 = m5[[s + p for s in ("bid_", "ask_")
                        for p in ("open", "high", "low", "close")]].to_numpy(dtype=float)
        if not np.isfinite(surowe_m5).all() or (surowe_m5 <= 0).any():
            raise ValueError("Ceny M5 muszą być dodatnie i skończone")
        self.m5_ceny = kwotowania(m5, mnoznik_spreadu)
        # Komplet znaczników czasu nie wystarcza: NaN w low/high może ukryć
        # wcześniejszy stop i pozwolić wybrać późniejszy, korzystny take profit.
        if any(not np.isfinite(a).all() or (a <= 0).any()
               for a in self.m5_ceny.values()):
            raise ValueError("Ceny M5 muszą być dodatnie i skończone")
        for strona in ("bid_", "ask_"):
            # Relacje OHLC sprawdzamy na danych wejściowych. Przeliczenie
            # przez mid i spread może wprowadzić błąd zaokrąglenia rzędu ulp.
            o, h, l, c = (m5[strona + pole].to_numpy(dtype=float)
                          for pole in ("open", "high", "low", "close"))
            if ((h < np.maximum.reduce([o, l, c])).any()
                    or (l > np.minimum.reduce([o, h, c])).any()):
                raise ValueError("Niepoprawne OHLC M5: " + strona)
        for pole in ("open", "close"):
            if (m5["ask_" + pole] < m5["bid_" + pole]).any():
                raise ValueError("Skrzyżowane kwotowania M5: " + pole)
        self.m5_czasy = m5.index
        self.m5_ns = m5.index.as_unit("ns").asi8
        self.atr = swiece["atr"].to_numpy(dtype=float)
        self.wolno = (np.ones(len(swiece), dtype=bool) if wolno_otwierac is None
                      else np.asarray(wolno_otwierac, dtype=bool))
        if len(self.wolno) != len(swiece):
            raise ValueError("Maska sesji ma złą długość")
        if hasattr(wolno_otwierac, "index") and not wolno_otwierac.index.equals(swiece.index):
            raise ValueError("Maska sesji ma inny indeks niż świece")
        self.otwarcie_dostepne = swiece.get(
            "otwarcie_dostepne", pd.Series(True, index=swiece.index)).to_numpy(dtype=bool)
        self.mnoznik = MNOZNIK_ATR_STOP if mnoznik_stopu is None else float(mnoznik_stopu)
        self.rr = RISK_REWARD if rr is None else float(rr)
        self.swap = PUNKTY_SWAPOWE if swap is None else float(swap)
        self.prowizja, self.poslizg = float(prowizja), float(poslizg)
        self.maks_dzwignia = float(maks_dzwignia)
        parametry = [self.mnoznik, self.rr, self.swap, self.prowizja, self.poslizg,
                     self.maks_dzwignia, mnoznik_spreadu]
        if (not np.isfinite(parametry).all() or self.mnoznik <= 0 or self.rr < 1.5
                or min(self.swap, self.prowizja, self.poslizg, mnoznik_spreadu) < 0
                or self.maks_dzwignia <= 0):
            raise ValueError("Niepoprawne parametry ryzyka/kosztów; wymagane RR >= 1.5")
        self.reset()

    def reset(self):
        self.kapital = float(KAPITAL_POCZATKOWY)
        self.equity = self.kapital
        self.pozycja = None
        self.transakcje = []
        self.przebieg = []
        self.ostatni_krok = None

    def _otworz(self, i, kierunek):
        if (i < 1 or not self.wolno[i] or not self.otwarcie_dostepne[i]
                or not np.isfinite(self.atr[i - 1]) or self.atr[i - 1] <= 0
                or self.kapital <= 0):
            return
        cena = float(self.ceny["ask_open" if kierunek == 1 else "bid_open"][i])
        cena += kierunek * self.poslizg
        if cena <= 0:
            raise ValueError("Poślizg daje niedodatnią cenę")
        stop, cel = policz_poziomy(cena, self.atr[i - 1], kierunek, self.mnoznik, self.rr)
        if min(stop, cel) <= 0:
            return
        ryzyko = self.kapital * RYZYKO_NA_TRANSAKCJE
        wielkosc = min(ryzyko / abs(cena - stop), self.kapital * self.maks_dzwignia / cena)
        # R oznacza faktyczną kwotę ryzyka cenowego po ograniczeniu dźwigni.
        self.pozycja = {
            "czas_wejscia": self.czasy[i], "kierunek": kierunek, "cena_wejscia": cena,
            "stop": stop, "cel": cel, "wielkosc": wielkosc,
            "kwota_ryzyka": wielkosc * abs(cena - stop),
            "koszt_spreadu": wielkosc * (self.ceny["ask_open"][i] - self.ceny["bid_open"][i]),
            "prowizja_wejscia": self.prowizja * wielkosc * cena,
            "dzwignia": wielkosc * cena / self.kapital,
            "wskazniki": zrzut_wskaznikow(self.swiece.iloc[i - 1]),
        }

    def _wyjscie(self, i):
        p = self.pozycja
        wynik = trafienie(self.ceny, i, p, self.czasy[i], self.konce[i])
        if wynik is None or wynik[2] == self.czasy[i]:
            return wynik
        a, b = np.searchsorted(self.m5_ns, [self.czasy[i].value, self.konce[i].value])
        # M5 rozstrzyga kolejność tylko przy kompletnym pokryciu tej świecy.
        # Dziura nie daje prawa uznać późniejszego TP za pierwsze zdarzenie.
        oczekiwane = int(self.interwal / pd.Timedelta("5min"))
        komplet = (b - a == oczekiwane and oczekiwane > 0
                   and self.m5_czasy[a] == self.czasy[i]
                   and (b - a < 2 or np.all(np.diff(self.m5_ns[a:b]) == pd.Timedelta("5min").value)))
        if komplet:
            for j in range(a, b):
                znalezione = trafienie(self.m5_ceny, j, p, self.m5_czasy[j],
                                       self.m5_czasy[j] + pd.Timedelta("5min"))
                if znalezione is not None:
                    return znalezione
        return wynik

    def _zamknij(self, powod, cena, czas):
        p = self.pozycja
        poslizg_wyjscia = 0.0 if powod == "cel" else self.poslizg
        cena -= p["kierunek"] * poslizg_wyjscia
        koszt_swapu = policz_swap(p, czas, self.swap)
        prowizja = p["prowizja_wejscia"] + p["wielkosc"] * cena * self.prowizja
        self.kapital += policz_zysk(p, cena) - koszt_swapu - prowizja
        wpis = zbuduj_wpis(p, czas, cena, powod, self.kapital, koszt_swapu,
                          prowizja=prowizja)
        wpis["koszt_poslizgu"] = p["wielkosc"] * (self.poslizg + poslizg_wyjscia)
        wpis["dzwignia"] = p["dzwignia"]
        wpis["kwota_ryzyka"] = p["kwota_ryzyka"]
        self.transakcje.append(wpis)
        self.pozycja = None

    def krok(self, i, sygnal=0, ostatni=False):
        if i < 1 or i >= len(self.swiece):
            raise IndexError("Krok poza danymi")
        if self.ostatni_krok is not None and i != self.ostatni_krok + 1:
            raise ValueError("Kroki muszą być kolejne")
        if sygnal not in (-1, 0, 1):
            raise ValueError("Sygnał musi być -1, 0 lub 1")
        if self.pozycja is None and sygnal:
            self._otworz(i, int(sygnal))
        if self.pozycja is not None:
            wyjscie = self._wyjscie(i)
            if wyjscie is not None:
                self._zamknij(*wyjscie)
        if ostatni and self.pozycja is not None:
            strona = "bid_close" if self.pozycja["kierunek"] == 1 else "ask_close"
            self._zamknij("koniec próby", float(self.ceny[strona][i]), self.konce[i])
        self.equity = self.kapital
        if self.pozycja is not None:
            p = self.pozycja
            cena = float(self.ceny["bid_close" if p["kierunek"] == 1 else "ask_close"][i])
            # Wycena likwidacyjna wraz z naliczonym finansowaniem i prowizją.
            cena -= p["kierunek"] * self.poslizg
            self.equity += (policz_zysk(p, cena) - policz_swap(p, self.konce[i], self.swap)
                            - p["prowizja_wejscia"] - self.prowizja * p["wielkosc"] * cena)
            if self.equity <= 0:
                self._zamknij("brak kapitału", float(self.ceny[
                    "bid_close" if p["kierunek"] == 1 else "ask_close"][i]), self.konce[i])
                self.equity = self.kapital
        # Wartość po świecy kończącej się o 00:00 należy do poprzedniego dnia.
        self.przebieg.append((self.konce[i] - pd.Timedelta("1ns"), self.equity))
        self.ostatni_krok = i
        return self.equity

    def rejestr(self):
        return (pd.DataFrame(self.transakcje) if self.transakcje
                else pd.DataFrame(columns=KOLUMNY_REJESTRU))

    def krzywa(self):
        seria = pd.Series([w for _, w in self.przebieg],
                          index=pd.DatetimeIndex([t for t, _ in self.przebieg]), dtype=float)
        seria.attrs["kapital_poczatkowy"] = KAPITAL_POCZATKOWY
        return seria
