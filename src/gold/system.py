"""System transakcyjny na wskaźnikach analizy technicznej.

Zgodnie z ustaleniem z promotorem to ma być JEDEN spójny system, a nie kilka
osobnych strategii. MACD jest wyzwalaczem zleceń, a pozostałe wskaźniki pełnią
rolę filtrów - mają odsiewać śmieciowe sygnały.

Budujemy go warstwami, żeby dało się zmierzyć, ile każdy filtr wnosi:

    V0  samo przecięcie MACD, bez niczego     <- punkt odniesienia
    V1  V0 + filtr trendu EMA(200) na H1
    V2  V1 + filtr wykupienia/wyprzedania RSI
    V3  V2 + filtr zmienności ATR

To nie są cztery strategie, tylko cztery warianty tego samego systemu. Różnica
w wynikach między nimi mówi wprost, czy dany filtr pomaga, czy szkodzi.
"""

import numpy as np
import pandas as pd

from .indicators import ema
from .data import dlugosc_swiecy


# Progi RSI. Wartości klasyczne, przyjęte jako punkt wyjścia - ich ewentualny
# dobór odbywa się wyłącznie na zbiorze uczącym.
RSI_WYKUPIENIE = 70
RSI_WYPRZEDANIE = 30

# Okno, po którym liczymy typową zmienność. 500 świec M15 to około tygodnia
# handlu, czyli dość, żeby "spokojny rynek" znaczyło coś więcej niż "ostatnia
# godzina była nudna".
OKNO_ZMIENNOSCI = 500


def dodaj_trend_z_h1(m15, h1, okres=200):
    """Przenosi EMA(200) z interwału godzinowego na świece 15-minutowe.

    UWAGA, to jest miejsce, w którym najłatwiej przypadkiem zajrzeć w przyszłość.
    Świeca godzinowa opisana godziną 10:00 obejmuje okres od 10:00 do 11:00,
    więc jej wartości NIE SĄ ZNANE o 10:15 ani o 10:45 - są znane dopiero
    o 11:00, gdy świeca się zamknie.

    Dlatego przesuwamy indeks o godzinę do przodu i dopiero wtedy dopasowujemy
    do świec M15. Bez tego przesunięcia system podejmowałby decyzje na podstawie
    średniej policzonej częściowo z przyszłości, a wyniki byłyby nie do powtórzenia.
    """
    ema_h1 = ema(h1["close"], okres)

    # Wartość świecy zaczynającej się o T jest znana dopiero o T + 1h.
    znane_od = ema_h1.copy()
    znane_od.index = znane_od.index + pd.Timedelta("1h")

    wynik = m15.copy()
    # Decyzja zapada na ZAMKNIĘCIU świecy M15/H1.
    chwile_decyzji = m15.index + dlugosc_swiecy(m15)
    wynik["ema200_h1"] = znane_od.reindex(chwile_decyzji, method="ffill").to_numpy()
    wynik["nad_ema200_h1"] = wynik["close"] > wynik["ema200_h1"]

    return wynik


def przeciecie_macd(m15):
    """Wyzwalacz: histogram MACD przecina zero.

    Histogram to różnica linii MACD i linii sygnału. Gdy przechodzi z minusa
    na plus, znaczy że linia MACD przecięła sygnał od dołu - klasyczny moment
    wejścia w pozycję długą. Symetrycznie w drugą stronę.
    """
    hist = m15["hist"]
    poprzedni = hist.shift(1)

    w_gore = (hist > 0) & (poprzedni <= 0)
    w_dol = (hist < 0) & (poprzedni >= 0)

    return pd.Series(np.where(w_gore, 1, np.where(w_dol, -1, 0)),
                     index=m15.index, dtype=float)


def filtr_trendu(sygnaly, m15):
    """Nie handlujemy pod prąd głównego trendu.

    Długie pozycje tylko powyżej EMA(200) na H1, krótkie tylko poniżej.
    Sygnał wbrew trendowi jest kasowany, a nie odwracany.
    """
    nad = m15["nad_ema200_h1"]

    dozwolone = ((sygnaly > 0) & nad) | ((sygnaly < 0) & ~nad)
    if "ema200_h1" in m15:
        dozwolone &= m15["ema200_h1"].notna()
        # Równość z EMA nie oznacza trendu spadkowego.
        dozwolone &= m15["close"] != m15["ema200_h1"]

    return sygnaly.where(dozwolone, 0.0)


def filtr_rsi(sygnaly, m15):
    """Nie kupujemy tego, co już jest wykupione, i nie sprzedajemy wyprzedanego.

    Sygnał MACD potrafi przyjść dopiero wtedy, gdy ruch jest już w dużej części
    za nami. RSI powyżej 70 przy sygnale kupna znaczy zwykle, że wchodzimy
    na samym szczycie - stop dostajemy przy pierwszej korekcie.
    """
    rsi = m15["rsi"]

    dozwolone = (
        ((sygnaly > 0) & (rsi < RSI_WYKUPIENIE))
        | ((sygnaly < 0) & (rsi > RSI_WYPRZEDANIE))
    )

    return sygnaly.where(dozwolone, 0.0)


def filtr_zmiennosci(sygnaly, m15, okno=OKNO_ZMIENNOSCI):
    """Nie handlujemy na martwym rynku.

    Gdy zmienność jest wyraźnie niższa niż zwykle, cena dryfuje w wąskim
    przedziale, a take profit oddalony o 3 ATR po prostu nie ma jak zostać
    trafiony - za to stop owszem, przy pierwszym drgnięciu.

    Porównujemy bieżący ATR z jego własną medianą kroczącą, więc próg dostosowuje
    się do rynku, zamiast być sztywną liczbą dolarów. Mediana liczona jest
    wyłącznie z przeszłości.
    """
    typowa = (m15["atr_typowa"] if okno == OKNO_ZMIENNOSCI and "atr_typowa" in m15
              else m15["atr"].rolling(okno, min_periods=max(1, okno // 2)).median())

    return sygnaly.where(m15["atr"] > typowa, 0.0)


# --- warianty systemu -----------------------------------------------------

def wariant_v0(m15):
    """Samo przecięcie MACD. Promotorowy "karabin maszynowy" - punkt odniesienia."""
    return przeciecie_macd(m15)


def wariant_v1(m15):
    """V0 z filtrem trendu."""
    return filtr_trendu(wariant_v0(m15), m15)


def wariant_v2(m15):
    """V1 z filtrem RSI."""
    return filtr_rsi(wariant_v1(m15), m15)


def wariant_v3(m15):
    """V2 z filtrem zmienności. Pełny system."""
    return filtr_zmiennosci(wariant_v2(m15), m15)


WARIANTY = {
    "V0": wariant_v0,
    "V1": wariant_v1,
    "V2": wariant_v2,
    "V3": wariant_v3,
}
