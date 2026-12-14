"""Dane dla aplikacji „Symulator modeli na złocie” (folder aplikacja/).

Aplikacja to statyczna strona: aplikacja/index.html czyta aplikacja/dane.json,
więc cały folder można wrzucić na dowolny hosting plików (GitHub Pages,
Netlify, Cloudflare Pages). Ten skrypt tworzy tylko dane.json:

- świece D1/H4/H1/M15 ze wskaźnikami, te same co na stronie z wykresami
  (strona_wykresow.py), razem ze świecami dociągniętymi z Dukascopy do teraz,
- wyniki każdego modelu z raport/wszystkie_przebiegi.csv - z nich strona
  układa ranking (3 okresy x 2 scenariusze kosztów),
- transakcje każdego modelu w zwartej postaci, do odtworzenia w symulacji,
- krzywe kapitału skrócone do kilkudziesięciu punktów (miniatury w rankingu).

Nic tu nie jest liczone od nowa: strona pokazuje zapisane wyniki zamrożonej
oceny z 14.11.2026. Przed zapisem skrypt sprawdza, czy transakcje odtwarzają
tabelę wyników (liczba transakcji i kapitał końcowy), i przerywa, jeśli nie.

Uruchomienie:
    .venv/bin/python -m src.gold.aplikacja_modeli
    .venv/bin/python -m src.gold.aplikacja_modeli --bez-dociagania
Podgląd na komputerze (fetch nie działa z file://):
    cd aplikacja && python3 -m http.server 8000
"""

import argparse
import datetime as dt
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from . import strona_wykresow as sw
from .config import ROOT

WYNIKI = sw.WYNIKI
FOLDER = ROOT / "aplikacja"
OKRESY = {  # te same granice co w badanie_koncepcji.OKRESY
    "walidacja": ("2025-01-01", "2026-01-01", "walidacja 2025"),
    "rekonstrukcja": ("2026-01-01", "2026-09-01", "rekonstrukcja 01–08.2026"),
    "nowe": ("2026-09-01", "2026-11-14", "nowe dane 09–11.2026"),
}
SCENARIUSZE = ("bazowy", "koszty")
ALGORYTMY = ["A-H1", "A-D1", "K-H1", "K-M15", "V3", "trend D1"]
POWODY = {"stop": 0, "cel": 1, "koniec próby": 2}
# Kolumna tabeli wyników -> krótki klucz w JSON-ie (plik i tak ma kilka MB).
METRYKI = {
    "zwrot całkowity [%]": "z", "Sharpe": "s", "Sortino": "so",
    "maks. obsunięcie [%]": "dd", "Calmar": "ca", "liczba transakcji": "n",
    "transakcji zyskownych [%]": "w", "profit factor": "pf",
    "oczekiwana wartość [R]": "ev", "kapitał końcowy [USD]": "k",
    "czas w rynku [%]": "cr", "średni czas trzymania [h]": "h",
}
PUNKTY_MINIATURY = 48


def liczba(v, miejsca=3):
    """NaN i nieskończoność zamienia na None, bo JSON ich nie zna."""
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return None
    return round(float(v), miejsca)


def nazwa_pliku(ramie, ziarno):
    # Ta sama zamiana nazw co przy zapisie raportu w badanie_koncepcji.
    nazwa = ramie.replace(" ", "_").replace("+", "plus")
    return nazwa if ziarno is None else "%s_%d" % (nazwa, ziarno)


def id_modelu(ramie, ziarno):
    return ramie if ziarno is None else "%s|%d" % (ramie, ziarno)


def sekundy(znacznik):
    """Chwila jako sekundy zegara ściennego w Polsce, jak oś czasu na wykresach."""
    return int(sw.czas_lokalny(pd.DatetimeIndex([pd.Timestamp(znacznik)]))[0])


def transakcje_zwarte(plik):
    """[wejście, wyjście, kierunek, cena wejścia, cena wyjścia, stop, cel, wynik w R,
    kapitał po, powód, wielkość pozycji] - wielkość jest potrzebna, żeby strona
    mogła liczyć wynik otwartej pozycji świeca po świecy."""
    t = pd.read_csv(plik, parse_dates=["wejscie", "wyjscie"])
    if t.empty:
        return []
    we = sw.czas_lokalny(pd.DatetimeIndex(t["wejscie"]))
    wy = sw.czas_lokalny(pd.DatetimeIndex(t["wyjscie"]))
    return [[int(we[i]), int(wy[i]), 1 if w["kierunek"] == "długa" else -1,
             round(w["cena_wejscia"], 3), round(w["cena_wyjscia"], 3),
             round(w["stop"], 3), round(w["cel"], 3), round(w["zysk_w_R"], 3),
             round(w["kapital_po"], 2), POWODY[w["powod"]], round(w["wielkosc"], 5)]
            for i, (_, w) in enumerate(t.iterrows())]


def miniatura(wartosci):
    """Krzywa kapitału skrócona do PUNKTY_MINIATURY punktów (pierwszy i ostatni zostają)."""
    wartosci = np.asarray(wartosci, dtype=float)
    if len(wartosci) <= PUNKTY_MINIATURY:
        wybrane = wartosci
    else:
        wybrane = wartosci[np.linspace(0, len(wartosci) - 1, PUNKTY_MINIATURY).round().astype(int)]
    return [round(float(v), 1) for v in wybrane]


def kup_i_trzymaj(h1, od, do):
    """Miniatura dla odniesienia: 10 000 USD w złocie od pierwszej świecy okresu."""
    okres = h1[(h1.index >= pd.Timestamp(od, tz="UTC")) & (h1.index < pd.Timestamp(do, tz="UTC"))]
    dzienne = okres["close"].resample("1D").last().dropna()
    return miniatura(10000 * dzienne / okres["open"].iloc[0])


def modele(h1):
    """Lista modeli z wynikami oraz ich transakcje, sprawdzone z tabelą wyników."""
    tabela = pd.read_csv(WYNIKI / "wszystkie_przebiegi.csv")
    lista, transakcje, bledy = {}, {}, []
    for _, w in tabela.iterrows():
        ramie, okres, scen = w["ramię"], w["okres"], w["scenariusz"]
        ziarno = None if pd.isna(w["ziarno"]) else int(w["ziarno"])
        klucz = id_modelu(ramie, ziarno)
        model = lista.setdefault(klucz, {
            "id": klucz, "ramie": ramie, "ziarno": ziarno,
            "rodzina": ("odniesienie" if ramie == "kup i trzymaj"
                        else "algorytm" if ramie in ALGORYTMY else "agent"),
            "wyniki": {}, "krzywe": {}})
        model["wyniki"].setdefault(okres, {})[scen] = {
            klucz_json: liczba(w[kolumna]) for kolumna, klucz_json in METRYKI.items()}
        if ramie == "kup i trzymaj":
            model["krzywe"].setdefault(okres, {})[scen] = kup_i_trzymaj(h1, *OKRESY[okres][:2])
            continue
        katalog = WYNIKI / okres / scen
        nazwa = nazwa_pliku(ramie, ziarno)
        lista_tr = transakcje_zwarte(katalog / ("%s_transakcje.csv" % nazwa))
        transakcje.setdefault(klucz, {})["%s|%s" % (okres, scen)] = lista_tr
        krzywa = pd.read_csv(katalog / ("%s_equity.csv" % nazwa))["equity"]
        model["krzywe"].setdefault(okres, {})[scen] = miniatura(krzywa)
        # Kontrola: transakcje muszą dać ten sam wynik, co tabela z raportu.
        oczekiwana = 0 if pd.isna(w["liczba transakcji"]) else int(w["liczba transakcji"])
        koniec = lista_tr[-1][8] if lista_tr else 10000.0
        if len(lista_tr) != oczekiwana or abs(koniec - w["kapitał końcowy [USD]"]) > 0.05:
            bledy.append("%s %s %s: %d tr., %.2f USD zamiast %d tr., %.2f USD" % (
                klucz, okres, scen, len(lista_tr), koniec, oczekiwana, w["kapitał końcowy [USD]"]))
    if bledy:
        raise SystemExit("Transakcje nie zgadzają się z tabelą wyników:\n" + "\n".join(bledy))
    return list(lista.values()), transakcje


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wyjscie", type=Path, default=FOLDER / "dane.json")
    parser.add_argument("--bez-dociagania", action="store_true",
                        help="tylko dane badania, bez pobierania świeżych świec z Dukascopy")
    args = parser.parse_args()
    # Symulacja walidacji startuje 01.01.2025, a wykres pokazuje też kilka tygodni
    # przed startem - stąd H1 od listopada 2024, a nie od stycznia 2025.
    sw.ZAKRES["h1"] = "2024-11-01"
    rynek, koniec_badania = sw.rynek(dociagnij=not args.bez_dociagania)
    stany, chwila, cena, zmiana = sw.stan_biezacy(rynek)
    lista, transakcje = modele(rynek["h1"][0])
    dane = {
        "meta": {"chwila": chwila, "cena": cena, "zmiana": zmiana,
                 "koniec_badania": koniec_badania.tz_convert(sw.STREFA).strftime("%d.%m.%Y %H:%M"),
                 "utworzono": dt.datetime.now().strftime("%d.%m.%Y %H:%M")},
        "stany": stany,
        "okresy": {k: {"od": sekundy(pd.Timestamp(od, tz="UTC")), "do": sekundy(pd.Timestamp(do, tz="UTC")),
                       "opis": opis} for k, (od, do, opis) in OKRESY.items()},
        "swiece": {n.upper(): sw.dane_interwalu(n, *rynek[n]) for n in ("d1", "h4", "h1", "m15")},
        "modele": lista,
        "transakcje": transakcje,
    }
    args.wyjscie.parent.mkdir(parents=True, exist_ok=True)
    args.wyjscie.write_text(json.dumps(dane, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    liczba_tr = sum(len(v) for m in transakcje.values() for v in m.values())
    print("Zapisano %s (%.1f MB): %d modeli, %d transakcji, stan na %s" % (
        args.wyjscie, args.wyjscie.stat().st_size / 1e6, len(lista), liczba_tr, chwila))


if __name__ == "__main__":
    main()
