"""Wczytywanie danych z dysku i sklejanie ich w świece M15 i H1.

Dwie rzeczy, które warto wiedzieć czytając ten plik:

1. Znacznik czasu świecy to jej POCZĄTEK. Świeca M15 o godzinie 9:00 obejmuje
   okres od 9:00 do 9:15. Tak samo są opisane dane z Dukascopy, więc trzymam
   się tego wszędzie, żeby się nie pogubić.

2. Puste okresy (weekendy, przerwy, święta) po prostu wyrzucam. Kusi, żeby je
   wypełnić ostatnią ceną, ale wtedy powstają świece z zerową zmiennością,
   które psują wskaźniki i pozwalają symulacji handlować, gdy rynek jest
   zamknięty.
"""

import numpy as np
import pandas as pd

from .config import DATA_RAW, SESSION_END_HOUR, SESSION_START_HOUR, SESSION_TZ


def utc(wartosc):
    """Datę bez strefy interpretujemy jawnie jako UTC, nigdy czas komputera."""
    czas = pd.Timestamp(wartosc)
    return czas.tz_localize("UTC") if czas.tz is None else czas.tz_convert("UTC")


def wytnij_okres(df, od=None, do=None):
    """Przedział półotwarty [od, do): zbiory nie mają wspólnej świecy."""
    maska = np.ones(len(df), dtype=bool)
    if od is not None:
        maska &= df.index >= utc(od)
    if do is not None:
        maska &= df.index < utc(do)
    return df.loc[maska].copy()


def dlugosc_swiecy(df):
    """Stały interwał świecy; luki weekendowe nie wydłużają świecy."""
    if "interwal" in df.attrs:
        return pd.Timedelta(df.attrs["interwal"])
    if df.index.freq is not None:
        return pd.Timedelta(df.index.freq.nanos, unit="ns")
    if len(df) < 2:
        raise ValueError("Dla pojedynczej świecy podaj attrs['interwal']")
    roznice = df.index.to_series().diff().dropna()
    return roznice.mode().iloc[0]


def sprawdz_ohlc(df):
    """Walidacja surowej strony rynku; nie naprawia cen arbitralnie."""
    if not isinstance(df.index, pd.DatetimeIndex) or df.index.tz is None:
        raise ValueError("Dane muszą mieć DatetimeIndex ze strefą czasową")
    ceny = df[["open", "high", "low", "close"]]
    niepoprawne = (~np.isfinite(ceny).all(axis=1) | (ceny <= 0).any(axis=1)
                  | (df.high < ceny[["open", "close", "low"]].max(axis=1))
                  | (df.low > ceny[["open", "close", "high"]].min(axis=1)))
    if niepoprawne.any():
        raise ValueError("Niepoprawne OHLC: %d świec, pierwsza %s"
                         % (niepoprawne.sum(), df.index[niepoprawne][0]))
    if not np.isfinite(df.volume).all() or (df.volume < 0).any():
        raise ValueError("Wolumen musi być skończony i nieujemny")


# Jak sklejać świece przy przechodzeniu na wyższy interwał.
# Otwarcie bierzemy z pierwszej świecy, zamknięcie z ostatniej, maksimum
# to największe z maksimów, minimum najmniejsze z minimów, wolumen sumujemy.
JAK_SKLEJAC = {
    "open": "first",
    "high": "max",
    "low": "min",
    "close": "last",
    "volume": "sum",
}


def wczytaj_strone(strona, instrument="xauusd"):
    """Skleja wszystkie miesięczne pliki jednej strony rynku ('bid' albo 'ask').

    Instrument domyślnie złoto. Pozostałe (srebro, ropa) służą wyłącznie jako
    materiał treningowy dla agenta - nie handlujemy nimi i nie raportujemy
    ich wyników.
    """
    katalog = (DATA_RAW / "m5_chunks" if instrument == "xauusd"
               else DATA_RAW / ("m5_chunks_%s" % instrument))
    pliki = sorted(katalog.glob("%s_m5_%s_*.parquet" % (instrument, strona)))

    if not pliki:
        raise FileNotFoundError(
            "Brak danych %s dla strony '%s'. Najpierw pobierz je poleceniem:\n"
            "    .venv/bin/python -m src.gold.download --instrument %s"
            % (instrument, strona, instrument)
        )

    kawalki = []
    for plik in pliki:
        kawalki.append(pd.read_parquet(plik))

    df = pd.concat(kawalki).sort_index()

    # Miesięczne pliki mogą się stykać brzegami, więc na wszelki wypadek
    # wyrzucam powtórzone znaczniki czasu.
    powtorzone = df[df.index.duplicated(keep=False)]
    if len(powtorzone) and powtorzone.groupby(level=0).nunique().gt(1).any().any():
        raise ValueError("Sprzeczne duplikaty danych %s/%s" % (instrument, strona))
    df = df[~df.index.duplicated(keep="first")]
    df.index = df.index.tz_convert("UTC")
    sprawdz_ohlc(df)

    return df[["open", "high", "low", "close", "volume"]]


def wczytaj_m5(instrument="xauusd"):
    """Wczytuje dane M5 razem ze spreadem.

    Pobieramy osobno bid i ask, więc spread nie jest tu żadnym założeniem -
    to prawdziwa różnica z rynku. Do liczenia wskaźników używam ceny średniej
    (mid), a spread dochodzi dopiero przy zawieraniu transakcji.
    """
    bid = wczytaj_strone("bid", instrument)
    ask = wczytaj_strone("ask", instrument)

    # Zostawiam tylko te świece, które są po obu stronach.
    wspolne = bid.index.intersection(ask.index)
    if not bid.index.equals(ask.index):
        raise ValueError("Niezgodne znaczniki bid/ask: %d tylko bid, %d tylko ask"
                         % (len(bid.index.difference(ask.index)),
                            len(ask.index.difference(bid.index))))
    bid = bid.loc[wspolne]
    ask = ask.loc[wspolne]

    df = pd.DataFrame(index=wspolne)
    for kolumna in ["open", "high", "low", "close", "volume"]:
        df["bid_" + kolumna] = bid[kolumna]
        df["ask_" + kolumna] = ask[kolumna]

    # Cena średnia - to na niej liczymy wskaźniki.
    for kolumna in ["open", "high", "low", "close"]:
        df[kolumna] = (bid[kolumna] + ask[kolumna]) / 2

    df["volume"] = bid["volume"] + ask["volume"]
    df["spread"] = ask["close"] - bid["close"]
    skrzyzowane = ((ask[["open", "close"]] - bid[["open", "close"]]) < 0).any(axis=1)
    # Wadliwe kwotowania są wykluczane, a ich znaczniki jawnie raportowane.
    # Surowe pliki pozostają nienaruszone; nie zamieniamy stron ani nie zerujemy kosztu.
    wykluczone = [t.isoformat() for t in df.index[skrzyzowane]]
    df = df.loc[~skrzyzowane].copy()
    df.index.name = "timestamp"
    df.attrs["interwal"] = "5min"
    df.attrs["wykluczone_ujemny_spread"] = wykluczone

    return df


def agreguj(df, interwal):
    """Skleja świece do wyższego interwału. Interwał podajemy jak w pandas:
    '15min' dla M15, '1h' dla H1.
    """
    # Ramka ma kolumny typu 'bid_open' albo zwykłe 'open', a regułę sklejania
    # wybieram po ostatnim członie nazwy.
    reguly = {}
    for kolumna in df.columns:
        koncowka = kolumna.split("_")[-1]
        if koncowka in JAK_SKLEJAC:
            reguly[kolumna] = JAK_SKLEJAC[koncowka]

    # Spread uśredniamy - suma spreadów nie znaczyłaby nic sensownego.
    if "spread" in df.columns:
        reguly["spread"] = "mean"

    sklejone = df.resample(interwal, label="left", closed="left").agg(reguly)

    # resample tworzy puste wiersze na weekendy i przerwy - wyrzucamy je.
    sklejone = sklejone.dropna(subset=["close"])
    licznik = df["close"].resample(interwal, label="left", closed="left").count()
    sklejone["liczba_m5"] = licznik.reindex(sklejone.index)
    # Etykieta częściowej świecy nie oznacza, że znamy cenę o jej początku.
    pierwsze = pd.Series(df.index, index=df.index).resample(interwal).first()
    sklejone["otwarcie_dostepne"] = (pierwsze.reindex(sklejone.index)
                                     == sklejone.index)
    sklejone.attrs["interwal"] = interwal
    return sklejone


def czy_w_sesji(index):
    """Czy świeca mieści się w oknie 9:00-19:00 czasu polskiego.

    UWAGA: to jest warunek OTWARCIA pozycji, a nie filtr na dane. Wskaźniki
    liczymy na pełnym szeregu, bo inaczej EMA(200) na H1 liczyłaby się na
    poszatkowanych danych i wychodziłyby bzdury.
    """
    lokalny = index.tz_convert(SESSION_TZ)
    godzina = lokalny.hour

    w_sesji = (godzina >= SESSION_START_HOUR) & (godzina < SESSION_END_HOUR)

    return pd.Series(w_sesji, index=index, name="w_sesji")


def raport_jakosci(df, interwal="5min"):
    """Tabela jakości danych - zadanie 2 z karty wprost każe sprawdzić kompletność.

    Wynik idzie prosto do pracy, więc opisy są po polsku i po ludzku.
    """
    index = df.index

    # Ile świec by było, gdyby rynek działał bez przerwy 24/7. Sam w sobie ten
    # licznik nic nie mówi - dopiero porównanie z liczbą świec pokazuje, ile
    # czasu rynek jest zamknięty.
    wszystkie_sloty = pd.date_range(index[0], index[-1], freq=interwal, tz="UTC")

    dzien_tygodnia = index.weekday
    weekend = (dzien_tygodnia == 5) | (dzien_tygodnia == 6)

    # Świeca jest popsuta, jeśli maksimum jest niższe niż minimum albo niż
    # zamknięcie. Nie powinno się zdarzyć, ale lepiej sprawdzić niż zakładać.
    popsute = (
        (df["high"] < df["low"])
        | (df["high"] < df["close"])
        | (df["low"] > df["close"])
        | (df["high"] < df["open"])
        | (df["low"] > df["open"])
    )

    wiersze = {
        "świec w zbiorze": len(df),
        "zakres od": index[0],
        "zakres do": index[-1],
        "slotów gdyby rynek działał 24/7": len(wszystkie_sloty),
        "powtórzone znaczniki czasu": int(index.duplicated().sum()),
        "świece z zerowym wolumenem": int((df["volume"] == 0).sum()),
        "świece w sobotę lub niedzielę": int(weekend.sum()),
        "braki w cenach OHLC": int(df[["open", "high", "low", "close"]].isna().sum().sum()),
        "świece z popsutym high/low": int(popsute.sum()),
        "wykluczone świece ze skrzyżowanym bid/ask": len(df.attrs.get("wykluczone_ujemny_spread", [])),
        "luki > interwał (łącznie z zamknięciem rynku)": int((index.to_series().diff() > pd.Timedelta(interwal)).sum()),
        "najdłuższa luka [h]": float(index.to_series().diff().max().total_seconds() / 3600),
    }

    if "spread" in df.columns:
        wiersze["spread ujemny (nie powinno być)"] = int((df["spread"] < 0).sum())
        wiersze["mediana spreadu [USD]"] = round(float(df["spread"].median()), 4)

    return pd.DataFrame({"wartość": pd.Series(wiersze, dtype=object)})
