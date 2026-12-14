"""Wskaźniki analizy technicznej.

Liczę je sam, zamiast brać gotową bibliotekę, z dwóch powodów. Po pierwsze
w pracy trzeba podać wzory, więc muszę wiedzieć, co dokładnie się dzieje.
Po drugie biblioteki różnią się definicją RSI i ATR - jedne wygładzają
zwykłą średnią, inne metodą Wildera - i potem nie wiadomo, skąd biorą się
różnice w wynikach.

Ważne: żaden z tych wskaźników nie zagląda w przyszłość. Wartość dla świecy
z godziny 10:00 korzysta wyłącznie z danych do 10:00 włącznie. Jest na to
osobny test w tests/test_indicators.py.
"""

import numpy as np
import pandas as pd


def srednia_wildera(seria, okres):
    """SMA pierwszych n obserwacji, następnie (poprzednia*(n-1)+x)/n.

    Samo ewm(min_periods=n) ukrywa początek, ale nie inicjalizuje go SMA.
    Braki wewnętrzne są odrzucane; początkowe NaN (np. diff) są dozwolone.
    """
    if not isinstance(okres, int) or okres < 1:
        raise ValueError("Okres musi być dodatnią liczbą całkowitą")
    gotowe = seria.dropna()
    if len(gotowe) < okres:
        return pd.Series(np.nan, index=seria.index, name=seria.name)
    start = seria.index.get_loc(gotowe.index[0])
    if seria.iloc[start:].isna().any():
        raise ValueError("Brak danych wewnątrz szeregu Wildera")
    zasiew = seria.astype(float).copy()
    koniec = start + okres - 1
    zasiew.iloc[:koniec] = np.nan
    zasiew.iloc[koniec] = seria.iloc[start:koniec + 1].mean()
    return zasiew.ewm(alpha=1 / okres, adjust=False, min_periods=1).mean()


def ema(ceny, okres):
    """Wykładnicza średnia krocząca.

    Waga najnowszej ceny to alfa = 2 / (okres + 1), reszta wagi zostaje przy
    poprzedniej wartości średniej. Dzięki temu średnia reaguje szybciej niż
    zwykła średnia arytmetyczna.

    adjust=False oznacza zwykłą rekurencję (tak liczą to platformy handlowe),
    a min_periods sprawia, że pierwsze wartości są puste zamiast liczone
    z jednej czy dwóch świec.
    """
    return ceny.ewm(span=okres, adjust=False, min_periods=okres).mean()


def macd(ceny, szybka=12, wolna=26, sygnal=9):
    """MACD - w naszym systemie to on jest wyzwalaczem zleceń (ustalenie promotora).

    Linia MACD to różnica dwóch średnich: szybkiej i wolnej. Gdy szybka rośnie
    ponad wolną, znaczy że ruch przyspiesza w górę. Linia sygnału to wygładzona
    linia MACD, a histogram to różnica między nimi - i to jego przecięcie zera
    najczęściej służy za sygnał.
    """
    linia = ema(ceny, szybka) - ema(ceny, wolna)
    linia_sygnalu = ema(linia, sygnal)

    return pd.DataFrame({
        "macd": linia,
        "signal": linia_sygnalu,
        "hist": linia - linia_sygnalu,
    })


def rsi(ceny, okres=14):
    """RSI, czyli wskaźnik siły względnej, w oryginalnej wersji Wildera.

    Idea: porównujemy średni wzrost do średniej straty z ostatnich świec.
    Jeśli same wzrosty, RSI wychodzi 100. Jeśli same spadki - 0. Okolice 30
    to tradycyjnie wyprzedanie, okolice 70 wykupienie.

    Wilder wygładzał średnie z alfa = 1 / okres (wolniej niż zwykła EMA),
    i tej wersji się trzymam, bo tak liczy to większość platform.
    """
    zmiana = ceny.diff()

    wzrosty = zmiana.clip(lower=0)        # spadki zamieniamy na zera
    spadki = (-zmiana).clip(lower=0)      # wzrosty na zera, spadki na dodatnie

    sredni_wzrost = srednia_wildera(wzrosty, okres)
    srednia_strata = srednia_wildera(spadki, okres)

    rs = sredni_wzrost / srednia_strata
    wynik = 100 - 100 / (1 + rs)

    # Gdy w oknie nie było ani jednej straty, dzielimy przez zero i wychodzi
    # nieskończoność. Z definicji RSI jest wtedy równe 100.
    wynik = wynik.where(srednia_strata != 0, 100.0)
    # Przy całkowicie płaskiej cenie brak kierunku: przyjmujemy neutralne 50.
    wynik = wynik.where((sredni_wzrost != 0) | (srednia_strata != 0), 50.0)

    # Pierwsze świece nie mają jeszcze pełnego okna - zostawiamy je puste.
    return wynik.where(sredni_wzrost.notna())


def zakres_rzeczywisty(df):
    """True Range - jak daleko cena zawędrowała w trakcie jednej świecy.

    Nie wystarczy odjąć minimum od maksimum, bo rynek potrafi otworzyć się
    z luką daleko od poprzedniego zamknięcia. Dlatego bierzemy największą
    z trzech odległości i tak uwzględniamy lukę.
    """
    poprzednie_zamkniecie = df["close"].shift(1)

    trzy_odleglosci = pd.concat([
        df["high"] - df["low"],                          # zwykły zakres świecy
        (df["high"] - poprzednie_zamkniecie).abs(),      # luka w górę
        (df["low"] - poprzednie_zamkniecie).abs(),       # luka w dół
    ], axis=1)

    return trzy_odleglosci.max(axis=1)


def atr(df, okres=14):
    """ATR - średni zakres rzeczywisty, czyli miara zmienności.

    Przyda się w dwóch miejscach: do ustawiania stop lossa (żeby nie stawiać go
    sztywno co 5 dolarów niezależnie od tego, czy rynek stoi, czy szaleje)
    i do liczenia wielkości pozycji.
    """
    return srednia_wildera(zakres_rzeczywisty(df), okres)


def dodaj_wskazniki(df, okres_ema=200):
    """Dokłada komplet wskaźników naszego systemu do ramki ze świecami.

    EMA(200) służy za filtr trendu: kupujemy tylko powyżej niej, sprzedajemy
    tylko poniżej. To jeden z tych filtrów, o których pisał promotor - mają
    odsiewać śmieciowe sygnały.
    """
    wynik = df.copy()

    wynik = wynik.join(macd(df["close"]))
    wynik["rsi"] = rsi(df["close"])
    wynik["atr"] = atr(df)
    wynik["ema%d" % okres_ema] = ema(df["close"], okres_ema)

    return wynik
