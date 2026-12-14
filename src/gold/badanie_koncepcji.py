"""Badanie koncepcji promotora: algorytm vs nakarmiony agent vs hybryda.

Koncepcja 1 (trzon badania) porównuje trzy podejścia na tych samych danych
i w tym samym silniku:
    A-H1   algorytm wskaźnikowy: kierunek SMA(20)/SMA(200) z D1, wyzwalacz MACD H1
    N      nakarmiony agent PPO: obserwacja zawiera cechy i sygnały algorytmu
    N+A    hybryda: nakarmiony agent zatwierdza albo odrzuca sygnały A-H1
Te trzy ramiona wyznaczono jako główne PRZED obejrzeniem jakichkolwiek wyników.
Wszystko inne (A-D1, maska kierunku, koncepcja 3, wariant "zero") to analizy
dodatkowe i tak są nazywane w raporcie.

Koncepcja 3 (dodatek): pełna zgodność stanów D1 = H4 = H1 = M15, wyzwalacz H1
albo M15, w wersji czysto regułowej (K-H1, K-M15) i z agentem (N+A ocenianym
tylko na sygnałach K-H1).

Etapy, uruchamiane po kolei:
    --etap rozwoj       algorytmy na części rozwojowej 2011-2024 (bez agentów)
    --etap trening      30 agentów: 3 rodziny x 10 ziaren, wybór na walidacji 2025
    --etap zamrozenie   zapis protokołu z sumami SHA-256 kodu, danych i modeli
    --etap ocena        jednorazowa ocena: 2025, 01-08.2026 i NOWE dane 09-11.2026

Ocena odmawia działania, jeśli kod, dane albo modele różnią się od protokołu.
Dzięki temu okres wrzesień-listopad 2026 jest oceniany dokładnie raz,
zamrożoną procedurą.

Przykład:
    .venv/bin/python -m src.gold.badanie_koncepcji --etap rozwoj
    .venv/bin/python -m src.gold.badanie_koncepcji --etap trening --procesy 6
    .venv/bin/python -m src.gold.badanie_koncepcji --etap zamrozenie
    .venv/bin/python -m src.gold.badanie_koncepcji --etap ocena
"""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import datetime as dt
import json
from pathlib import Path
import time

import numpy as np
import pandas as pd
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback

from . import trening  # noqa: F401  (ustawia torch.set_num_threads(1))
from .artefakty import hash_pliku, pochodzenie, wczytaj_model, zapisz_json, zapisz_model
from .badania import liczby_json
from .config import RESULTS, ROOT
from .dane_koncepcji import KATALOG as KATALOG_DANYCH
from .data import czy_w_sesji
from .koncepcje import (STOP_D1, STOP_H1, atr_dzienny_jako_stop,
                        atr_godzinowy_jako_stop, wczytaj_okres)
from .metryki import (krzywa_dzienna, policz_metryki, porownanie_sparowane,
                      wskaznik_sharpea, zwrot_calkowity, zwroty_dzienne)
from .pobierz_nowe import KATALOG_NOWYCH
from .srodowisko import DLUGOSC_OKNA, policz_normalizacje
from .srodowisko_koncepcji import SrodowiskoKoncepcji
from .symulacja import uruchom_symulacje
from .system import wariant_v3
from .testy_srodowiska import kup_i_trzymaj

KATALOG_DOMYSLNY = ROOT / "results" / "koncepcje_20261114"
STARE_MODELE = ROOT / "results" / "v2" / "badania"

OKRESY = {
    "rozwoj": ("2011-07-01", "2025-01-01"),
    "walidacja": ("2025-01-01", "2026-01-01"),
    "rekonstrukcja": ("2026-01-01", "2026-09-01"),
    "nowe": ("2026-09-01", "2026-11-14"),
}
OPIS_OKRESOW = {
    "rozwoj": "część rozwojowa 07.2011-12.2024",
    "walidacja": "walidacja 2025 (wybór punktu kontrolnego agentów)",
    "rekonstrukcja": "rekonstrukcja 01-08.2026 (okres wcześniej oglądany)",
    "nowe": "nowe dane 01.09-13.11.2026 (pierwsza i jedyna ocena)",
}

# Scenariusz kosztów dodatkowych, ten sam co w badaniu usprawnień:
# prowizja 0,01% obrotu na stronę, finansowanie 0,01% wartości za dobę,
# poślizg 0,10 USD na uncję przy zleceniach rynkowych.
KOSZTY_DODATKOWE = dict(prowizja=0.0001, swap=0.0001, poslizg=0.1)
SCENARIUSZE = {"bazowy": {}, "koszty": KOSZTY_DODATKOWE}

RAMIONA_GLOWNE = ["A-H1", "N", "N+A"]

# Algorytm: (siatka, kolumna sygnału albo "V3", mnożnik stopu, ATR stopu)
ALGORYTMY = {
    "A-H1": ("h1", "sygnal_A_H1", STOP_H1, None),
    "A-D1": ("h1", "sygnal_A_D1", STOP_D1, "d1"),
    "K-H1": ("h1", "sygnal_K_H1", STOP_H1, None),
    "K-M15": ("m15", "sygnal_K_M15", STOP_H1, "h1"),
    "V3": ("h1", "V3", STOP_H1, None),
    "trend D1": ("h1", "kierunek_d1", STOP_H1, None),
}
# Tylko na części rozwojowej: druga interpretacja wyzwalacza i wrażliwość stopu.
ALGORYTMY_ROZWOJOWE = {
    "A-H1 zero sygnału": ("h1", "sygnal_A_H1_zero", STOP_H1, None),
    "A-D1 zero sygnału": ("h1", "sygnal_A_D1_zero", STOP_D1, "d1"),
    "A-D1 stop 1,5 ATR": ("h1", "sygnal_A_D1", 1.5, "d1"),
    "A-D1 stop 3 ATR": ("h1", "sygnal_A_D1", 3.0, "d1"),
}

# Rodziny agentów: nazwa -> maska akcji w treningu i ocenie.
RODZINY = {"N": None, "N+A": "sygnal", "N+A kierunek": "kierunek"}
ZIARNA = list(range(10))
KROKI, CO_ILE = 1_000_000, 50_000
DLUGOSC_EPIZODU = 2000
LOSOWAN_KONTROLI = 1000


# --- algorytmy --------------------------------------------------------------

def ocen_algorytm(nazwa, od, do, **koszty):
    siatka, kolumna, stop, atr_stopu = {**ALGORYTMY, **ALGORYTMY_ROZWOJOWE}[nazwa]
    swiece, m5 = wczytaj_okres(od, do, siatka)
    sygnaly = wariant_v3(swiece) if kolumna == "V3" else swiece[kolumna].fillna(0.0)
    do_silnika = (atr_dzienny_jako_stop(swiece) if atr_stopu == "d1"
                  else atr_godzinowy_jako_stop(swiece) if atr_stopu == "h1" else swiece)
    transakcje, kapital = uruchom_symulacje(do_silnika, sygnaly, m5, czy_w_sesji(swiece.index),
                                            mnoznik_stopu=stop, **koszty)
    krzywa = krzywa_dzienna(kapital, swiece.index[0], swiece.index[-1])
    return transakcje, krzywa, swiece, sygnaly


def interwal_algorytmu(nazwa):
    siatka = {**ALGORYTMY, **ALGORYTMY_ROZWOJOWE}[nazwa][0]
    return pd.Timedelta("15min" if siatka == "m15" else "1h")


# --- agenci -----------------------------------------------------------------

def normalizacja(swiece, m5):
    """Statystyki cech wyłącznie z części uczącej; maska nie zmienia cech."""
    wzorzec = SrodowiskoKoncepcji(swiece, m5, mnoznik_stopu=STOP_H1)
    zwroty = np.diff(np.log(swiece["close"].to_numpy()))
    return policz_normalizacje(wzorzec.cechy, zwroty)


def ocen_agenta(model, swiece, m5, norm, maska, **koszty):
    """Cały okres jednym epizodem, polityka deterministyczna, bez uczenia."""
    srodowisko = SrodowiskoKoncepcji(swiece, m5, normalizacja=norm, mnoznik_stopu=STOP_H1,
                                     nagroda="prosta", maska=maska, **koszty)
    obserwacja, _ = srodowisko.reset()
    koniec = False
    while not koniec:
        akcja, _ = model.predict(obserwacja, deterministic=True)
        obserwacja, _, koniec, _, _ = srodowisko.step(int(akcja))
    krzywa = krzywa_dzienna(srodowisko.krzywa_kapitalu(), swiece.index[0], swiece.index[-1])
    return srodowisko.rejestr_transakcji(), krzywa, srodowisko.odrzucone_przez_maske


class WyborPunktuKontrolnego(BaseCallback):
    """Co 50 tys. kroków ocena na 2025; zostaje punkt o najwyższym Sharpe.

    To samo kryterium co w dotychczasowym badaniu PPO. Rok 2026 nie bierze
    udziału w wyborze.
    """

    def __init__(self, swiece, m5, norm, maska, katalog, co_ile):
        super().__init__()
        self.swiece, self.m5, self.norm, self.maska = swiece, m5, norm, maska
        self.katalog, self.co_ile = Path(katalog), co_ile
        self.najlepszy, self.najlepszy_krok, self.oceny = -np.inf, None, []

    def ocen_teraz(self):
        transakcje, krzywa, _ = ocen_agenta(self.model, self.swiece, self.m5, self.norm, self.maska)
        sharpe = wskaznik_sharpea(zwroty_dzienne(krzywa))
        wynik = sharpe if np.isfinite(sharpe) else -np.inf
        self.oceny.append({"krok": self.num_timesteps, "Sharpe": sharpe,
                           "zwrot [%]": zwrot_calkowity(krzywa) * 100,
                           "transakcji": len(transakcje)})
        zapisz_model(self.model, self.katalog / "checkpointy" / f"krok_{self.num_timesteps}.zip",
                     self.norm, nagroda="prosta", maska=self.maska,
                     kryterium="checkpoint przed selekcją; ocena na walidacji 2025")
        if self.najlepszy_krok is None or wynik > self.najlepszy:
            self.najlepszy, self.najlepszy_krok = wynik, self.num_timesteps
            self.model.save(self.katalog / "best_model.zip")

    def _on_step(self):
        if self.num_timesteps % self.co_ile == 0:
            self.ocen_teraz()
        return True

    def _on_training_end(self):
        if not self.oceny or self.oceny[-1]["krok"] != self.num_timesteps:
            self.ocen_teraz()
        pd.DataFrame(self.oceny).to_csv(self.katalog / "oceny.csv", index=False)


def trenuj(zadanie):
    spec, katalog_bazowy = zadanie
    katalog = Path(katalog_bazowy) / spec["id"]
    koniec = katalog / "zakonczone.json"
    if koniec.exists():
        gotowe = json.loads(koniec.read_text(encoding="utf-8"))
        if gotowe["spec"] != spec:
            raise RuntimeError("Inna specyfikacja w katalogu " + str(katalog))
        return {"id": spec["id"], "status": "wznowione"}
    katalog.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    uczace, m5 = wczytaj_okres(*OKRESY["rozwoj"])
    walid, m5_walid = wczytaj_okres(*OKRESY["walidacja"])
    norm = normalizacja(uczace, m5)
    srodowisko = SrodowiskoKoncepcji(
        uczace, m5, normalizacja=norm, mnoznik_stopu=STOP_H1,
        dlugosc_epizodu=min(DLUGOSC_EPIZODU, len(uczace) - DLUGOSC_OKNA),
        ziarno=spec["ziarno"], nagroda="prosta", maska=spec["maska"])
    kontrola = WyborPunktuKontrolnego(walid, m5_walid, norm, spec["maska"], katalog, spec["co_ile"])
    model = PPO("MlpPolicy", srodowisko, seed=spec["ziarno"], verbose=0, device="cpu")
    model.learn(total_timesteps=spec["kroki"], callback=kontrola)
    zapisz_model(model, katalog / "last_model.zip", norm, **spec, kryterium="ostatni krok")
    najlepszy = PPO.load(katalog / "best_model.zip", device="cpu")
    zapisz_model(najlepszy, katalog / "best_model.zip", norm, **spec,
                 wybrany_krok=kontrola.najlepszy_krok, kryterium="Sharpe dzienny equity, 2025",
                 od_uczenia=str(uczace.index[0]), do_uczenia=str(uczace.index[-1]))
    czas = time.monotonic() - start
    pliki = {str(p.relative_to(katalog)): hash_pliku(p) for p in katalog.rglob("*")
             if p.is_file() and p.name != "zakonczone.json"}
    zapisz_json(koniec, {"spec": spec, "czas_s": czas, "pliki_sha256": pliki})
    return {"id": spec["id"], "status": "gotowe", "czas_s": round(czas)}


def plan_treningu(profil):
    szybki = profil == "szybki"
    return [dict(id="%s_%d" % (rodzina.replace("+", "plus").replace(" ", "_"), ziarno),
                 rodzina=rodzina, maska=maska, ziarno=ziarno, nagroda="prosta",
                 kroki=4096 if szybki else KROKI, co_ile=2048 if szybki else CO_ILE)
            for rodzina, maska in RODZINY.items()
            for ziarno in (ZIARNA[:1] if szybki else ZIARNA)]


# --- etapy ------------------------------------------------------------------

def zapisz_wynik(katalog, nazwa, transakcje, krzywa):
    katalog.mkdir(parents=True, exist_ok=True)
    plik = nazwa.replace(" ", "_").replace("+", "plus").replace(",", "")
    transakcje.to_csv(katalog / f"{plik}_transakcje.csv", index=False)
    krzywa.rename("equity").to_csv(katalog / f"{plik}_equity.csv", index_label="data")


def etap_rozwoj(katalog):
    """Algorytmy na części rozwojowej. Agentów tu nie oceniamy (to ich zbiór uczący)."""
    wyjscie = katalog / "rozwoj"
    od, do = OKRESY["rozwoj"]
    wiersze, liczby = [], []
    for nazwa in list(ALGORYTMY) + list(ALGORYTMY_ROZWOJOWE):
        transakcje, krzywa, swiece, sygnaly = ocen_algorytm(nazwa, od, do)
        metryki = policz_metryki(krzywa, transakcje, interwal_algorytmu(nazwa), nazwa=nazwa)
        wiersze.append(metryki)
        zapisz_wynik(wyjscie, nazwa, transakcje, krzywa)
        w_sesji = czy_w_sesji(swiece.index).shift(-1, fill_value=False)
        liczby.append({"algorytm": nazwa, "sygnałów": int((sygnaly != 0).sum()),
                       "sygnałów wykonalnych w sesji": int(((sygnaly != 0) & w_sesji).sum()),
                       "długich": int((sygnaly > 0).sum()), "krótkich": int((sygnaly < 0).sum()),
                       "transakcji": len(transakcje)})
        print("%-20s %5d transakcji" % (nazwa, len(transakcje)), flush=True)
    swiece, _ = wczytaj_okres(od, do)
    bh = krzywa_dzienna(kup_i_trzymaj(swiece), swiece.index[0], swiece.index[-1])
    wiersze.append(policz_metryki(bh, nazwa="kup i trzymaj"))
    pd.DataFrame(wiersze).to_csv(wyjscie / "algorytmy.csv")
    pd.DataFrame(liczby).to_csv(wyjscie / "liczby_sygnalow.csv", index=False)
    roczne = []
    for rok in range(2012, 2025):
        for nazwa in ALGORYTMY:
            transakcje, krzywa, _, _ = ocen_algorytm(nazwa, f"{rok}-01-01", f"{rok + 1}-01-01")
            m = policz_metryki(krzywa, transakcje, interwal_algorytmu(nazwa))
            roczne.append({"rok": rok, "algorytm": nazwa, **m.to_dict()})
    pd.DataFrame(roczne).to_csv(wyjscie / "roczne.csv", index=False)
    print(pd.DataFrame(wiersze)[["zwrot całkowity [%]", "Sharpe", "maks. obsunięcie [%]",
                                 "liczba transakcji"]].to_string(), flush=True)


def etap_trening(katalog, profil, procesy):
    lista = plan_treningu(profil)
    baza = katalog / ("kontrola" if profil == "szybki" else "badania")
    baza.mkdir(parents=True, exist_ok=True)
    zapisz_json(baza / "plan.json", {"plan": lista, "srodowisko": pochodzenie()})
    print("Trening: %d agentów, %d procesów" % (len(lista), procesy), flush=True)
    bledy = []
    with ProcessPoolExecutor(max_workers=procesy) as pula:
        przyszle = {pula.submit(trenuj, (s, str(baza))): s for s in lista}
        for licznik, przyszly in enumerate(as_completed(przyszle), 1):
            try:
                print("[%d/%d] %s" % (licznik, len(lista), przyszly.result()), flush=True)
            except Exception as blad:
                bledy.append({"id": przyszle[przyszly]["id"], "blad": repr(blad)})
                print("BŁĄD", bledy[-1], flush=True)
    if bledy:
        raise SystemExit("Nieukończone treningi: %s" % bledy)


# Moduły, od których zależą liczby w raporcie. Moduły rysujące wykresy
# i dokumentacja mogą się zmieniać - nie zmieniają wyników.
KOD_OBLICZEN = ["badanie_koncepcji.py", "koncepcje.py", "interwaly.py", "dane_koncepcji.py",
                "srodowisko_koncepcji.py", "srodowisko.py", "silnik.py", "symulacja.py",
                "data.py", "indicators.py", "system.py", "metryki.py", "trening.py",
                "artefakty.py", "testy_srodowiska.py", "config.py", "pobierz_nowe.py",
                "badania.py", "download.py"]


def podkatalog(profil):
    return "kontrola" if profil == "szybki" else "badania"


def stan_do_zamrozenia(katalog, profil="pelny"):
    kod = {nazwa: hash_pliku(ROOT / "src" / "gold" / nazwa) for nazwa in KOD_OBLICZEN}
    dane = {p.name: hash_pliku(p) for p in sorted(KATALOG_DANYCH.glob("*.parquet"))}
    surowe = {p.name: hash_pliku(p) for p in sorted(KATALOG_NOWYCH.glob("*.parquet"))}
    modele = {}
    for spec in plan_treningu(profil):
        plik = katalog / podkatalog(profil) / spec["id"] / "best_model.zip"
        if not plik.exists():
            raise RuntimeError("Brak modelu " + str(plik))
        modele[spec["id"]] = hash_pliku(plik)
    stare = {f"finalny_prosta_{z}": hash_pliku(STARE_MODELE / f"finalny_prosta_{z}" / "best_model.zip")
             for z in ZIARNA}
    return {"kod_sha256": kod, "dane_sha256": dane, "surowe_nowe_sha256": surowe,
            "modele_sha256": modele, "stare_modele_sha256": stare}


def etap_zamrozenie(katalog, profil="pelny"):
    plik = katalog / "protokol_zamrozenia.json"
    stan = stan_do_zamrozenia(katalog, profil)
    if plik.exists():
        zapisany = json.loads(plik.read_text(encoding="utf-8"))
        if {k: zapisany[k] for k in stan} != stan:
            raise RuntimeError("Protokół już istnieje i różni się od obecnego stanu")
        print("Protokół istnieje i jest zgodny", flush=True)
        return
    zapisz_json(plik, {
        "utworzono": dt.datetime.now(dt.timezone.utc).isoformat(),
        "ramiona_glowne": RAMIONA_GLOWNE,
        "ramiona_dodatkowe": [a for a in ALGORYTMY if a != "A-H1"]
        + ["N+A kierunek", "N z maską tylko w ocenie", "N+A na sygnałach K-H1",
           "PPO bez nakarmienia (stare modele)"],
        "okresy": OKRESY, "scenariusze_kosztow": SCENARIUSZE,
        "miary": ["zwrot całkowity [%]", "Sharpe", "maks. obsunięcie [%]", "liczba transakcji"],
        "agregacja": "mediana każdej miary osobno po 10 ziarnach",
        "przedzialy": "kołowy bootstrap blokowy różnicy dziennych zwrotów, blok 10 dni, 20000 losowań",
        "kontrola_losowa": f"{LOSOWAN_KONTROLI} losowych filtrów sygnałów A-H1; prawdopodobieństwo zachowania sygnału kalibrowane bisekcją do średniej liczby transakcji agenta; scenariusz bazowy",
        "zasada": "okres 'nowe' oceniany jednorazowo; po ocenie żadnych zmian kodu ani parametrów",
        **stan, "srodowisko": pochodzenie()})
    print("Zapisano protokół zamrożenia: " + str(plik), flush=True)


def sprawdz_zamrozenie(katalog, profil="pelny"):
    plik = katalog / "protokol_zamrozenia.json"
    if not plik.exists():
        raise RuntimeError("Najpierw uruchom --etap zamrozenie")
    zapisany = json.loads(plik.read_text(encoding="utf-8"))
    stan = stan_do_zamrozenia(katalog, profil)
    rozne = [k for k in stan if zapisany[k] != stan[k]]
    if rozne:
        raise RuntimeError("Stan różni się od protokołu zamrożenia: %s" % rozne)
    return zapisany


def kontrola_losowa(swiece, m5, czestosc, losowan, ziarno):
    """Zwroty i liczby transakcji losowych filtrów sygnałów A-H1.

    Każdy sygnał algorytmu zostaje zachowany z prawdopodobieństwem `czestosc`.
    """
    losowe = np.random.default_rng(ziarno)
    sygnaly = swiece["sygnal_A_H1"].fillna(0.0)
    sesja = czy_w_sesji(swiece.index)
    zwroty, liczby = [], []
    for _ in range(losowan):
        maska = losowe.random(len(sygnaly)) < czestosc
        transakcje, kapital = uruchom_symulacje(swiece, sygnaly.where(maska, 0.0), m5, sesja,
                                                mnoznik_stopu=STOP_H1)
        zwroty.append(zwrot_calkowity(krzywa_dzienna(kapital, swiece.index[0], swiece.index[-1])))
        liczby.append(len(transakcje))
    return np.array(zwroty), np.array(liczby)


def kalibruj_czestosc(swiece, m5, liczba_agenta, ziarno, krokow=8, proba=40):
    """Prawdopodobieństwo zachowania sygnału, przy którym losowy filtr zawiera
    średnio tyle transakcji co agent.

    Proste "transakcje agenta / transakcje algorytmu" nie wystarcza: filtr,
    który odrzuci sygnał, może przyjąć późniejszy, pominięty przez algorytm
    z powodu otwartej pozycji, więc zawiera więcej transakcji, niż wynika
    z prostego ilorazu. Liczba transakcji rośnie z prawdopodobieństwem,
    więc wystarcza bisekcja.
    """
    dol, gora = 0.0, 1.0
    for krok in range(krokow):
        srodek = (dol + gora) / 2
        _, liczby = kontrola_losowa(swiece, m5, srodek, proba, ziarno * 100 + krok)
        if liczby.mean() < liczba_agenta:
            dol = srodek
        else:
            gora = srodek
    return (dol + gora) / 2


def ocen_wszystko_w_okresie(katalog, okres, scenariusz, profil="pelny"):
    """Wszystkie ramiona w jednym okresie i scenariuszu kosztów."""
    od, do = OKRESY[okres]
    koszty = SCENARIUSZE[scenariusz]
    wyjscie = katalog / "raport" / okres / scenariusz
    wiersze, krzywe = [], {}

    def dodaj(ramie, ziarno, transakcje, krzywa, interwal, **dodatki):
        m = policz_metryki(krzywa, transakcje, interwal).to_dict()
        wiersze.append({"ramię": ramie, "ziarno": ziarno, **m, **dodatki})
        krzywe[(ramie, ziarno)] = krzywa
        zapisz_wynik(wyjscie, f"{ramie}_{ziarno}" if ziarno is not None else ramie,
                     transakcje, krzywa)

    for nazwa in ALGORYTMY:
        transakcje, krzywa, _, _ = ocen_algorytm(nazwa, od, do, **koszty)
        dodaj(nazwa, None, transakcje, krzywa, interwal_algorytmu(nazwa))
    swiece, m5 = wczytaj_okres(od, do)
    bh = krzywa_dzienna(kup_i_trzymaj(swiece), swiece.index[0], swiece.index[-1])
    wiersze.append({"ramię": "kup i trzymaj", "ziarno": None,
                    **policz_metryki(bh).to_dict()})
    krzywe[("kup i trzymaj", None)] = bh

    godzina = pd.Timedelta("1h")
    for spec in plan_treningu(profil):
        model, norm, _ = wczytaj_model(katalog / podkatalog(profil) / spec["id"] / "best_model.zip")
        z = spec["ziarno"]
        transakcje, krzywa, odrzucone = ocen_agenta(model, swiece, m5, norm, spec["maska"], **koszty)
        dodaj(spec["rodzina"], z, transakcje, krzywa, godzina, odrzucone_przez_maske=odrzucone)
        if spec["rodzina"] == "N":
            transakcje, krzywa, odrzucone = ocen_agenta(model, swiece, m5, norm, "sygnal", **koszty)
            dodaj("N z maską tylko w ocenie", z, transakcje, krzywa, godzina,
                  odrzucone_przez_maske=odrzucone)
        if spec["rodzina"] == "N+A":
            transakcje, krzywa, odrzucone = ocen_agenta(model, swiece, m5, norm, "sygnal_K", **koszty)
            dodaj("N+A na sygnałach K-H1", z, transakcje, krzywa, godzina,
                  odrzucone_przez_maske=odrzucone)
    for z in ZIARNA:
        model, norm, meta = wczytaj_model(STARE_MODELE / f"finalny_prosta_{z}" / "best_model.zip")
        transakcje, krzywa = trening.oceń(model, swiece, m5, norm, nagroda="prosta", **koszty)
        dodaj("PPO bez nakarmienia", z, transakcje, krzywa, godzina)

    tabela = pd.DataFrame(wiersze)
    tabela.insert(0, "okres", okres)
    tabela.insert(1, "scenariusz", scenariusz)
    return tabela, krzywe, swiece, m5


def mediany(tabela):
    miary = ["zwrot całkowity [%]", "Sharpe", "Sortino", "maks. obsunięcie [%]", "Calmar",
             "liczba transakcji", "oczekiwana wartość [R]", "czas w rynku [%]"]
    miary = [m for m in miary if m in tabela]
    grupy = tabela.groupby(["okres", "scenariusz", "ramię"], sort=False)
    wynik = grupy[miary].median()
    wynik["ziaren"] = grupy.size()
    wynik["zwrot min [%]"] = grupy["zwrot całkowity [%]"].min()
    wynik["zwrot max [%]"] = grupy["zwrot całkowity [%]"].max()
    wynik["ziaren z zyskiem"] = grupy["zwrot całkowity [%]"].apply(lambda x: int((x > 0).sum()))
    return wynik.reset_index()


def porownania_sparowane(krzywe, okres):
    """Przedziały 95% dla różnic dziennych zwrotów, sparowane po dniu i ziarnie."""
    wiersze = []
    pary = [("N+A", "A-H1"), ("N", "A-H1"), ("N+A", "N"), ("N", "PPO bez nakarmienia"),
            ("N+A", "kup i trzymaj"), ("N", "kup i trzymaj"),
            ("N+A na sygnałach K-H1", "K-H1"), ("N+A kierunek", "trend D1")]
    for a, b in pary:
        for z in ZIARNA:
            ka = krzywe.get((a, z))
            kb = krzywe.get((b, z), krzywe.get((b, None)))
            if ka is None or kb is None:
                continue
            wynik = porownanie_sparowane(ka, kb, dlugosc_bloku=10)
            wiersze.append({"okres": okres, "porównanie": f"{a} - {b}", "ziarno": z, **wynik})
    for a, b in [("A-H1", "kup i trzymaj"), ("K-H1", "A-H1"), ("A-D1", "A-H1")]:
        wynik = porownanie_sparowane(krzywe[(a, None)], krzywe[(b, None)], dlugosc_bloku=10)
        wiersze.append({"okres": okres, "porównanie": f"{a} - {b}", "ziarno": None, **wynik})
    return pd.DataFrame(wiersze)


def zadanie_okresu(argument):
    """Jedna para (okres, scenariusz) w osobnym procesie."""
    katalog, okres, scenariusz, profil = argument
    tabela, krzywe, _, _ = ocen_wszystko_w_okresie(Path(katalog), okres, scenariusz, profil)
    porownania = porownania_sparowane(krzywe, okres) if scenariusz == "bazowy" else None
    return okres, scenariusz, tabela, porownania


def zadanie_kontroli(argument):
    """Kontrola losowa dla jednego modelu N+A w jednym okresie."""
    okres, ziarno, liczba_agenta, liczba_algorytmu, zwrot = argument
    swiece, m5 = wczytaj_okres(*OKRESY[okres])
    czestosc = kalibruj_czestosc(swiece, m5, liczba_agenta, ziarno)
    losowe, liczby = kontrola_losowa(swiece, m5, czestosc, LOSOWAN_KONTROLI, ziarno)
    return {"okres": okres, "ziarno": ziarno, "transakcji agenta": liczba_agenta,
            "transakcji algorytmu": liczba_algorytmu,
            "częstość akceptacji": czestosc,
            "transakcji losowych (średnio)": float(liczby.mean()),
            "zwrot agenta [%]": zwrot * 100,
            "mediana losowych [%]": float(np.median(losowe) * 100),
            "kwantyl agenta wśród losowych": float((losowe < zwrot).mean()),
            "losowań": LOSOWAN_KONTROLI}


def etap_ocena(katalog, procesy=6, profil="pelny", okresy=("walidacja", "rekonstrukcja", "nowe")):
    protokol = sprawdz_zamrozenie(katalog, profil)
    raport = katalog / "raport"
    raport.mkdir(parents=True, exist_ok=True)
    tabele, porownania, kontrole = [], [], []
    zadania = [(str(katalog), okres, scenariusz, profil)
               for okres in okresy for scenariusz in SCENARIUSZE]
    with ProcessPoolExecutor(max_workers=procesy) as pula:
        for okres, scenariusz, tabela, porownanie in pula.map(zadanie_okresu, zadania):
            print("ocena gotowa: %s / %s" % (okres, scenariusz), flush=True)
            tabele.append(tabela)
            if porownanie is not None:
                porownania.append(porownanie)
        # Kontrola losowa: czy agent wybiera sygnały lepiej niż rzut monetą
        # o tej samej częstości akceptacji?
        do_kontroli = []
        for tabela in tabele:
            if tabela["scenariusz"].iloc[0] != "bazowy":
                continue
            okres = tabela["okres"].iloc[0]
            liczba_a = int(tabela.loc[tabela["ramię"] == "A-H1", "liczba transakcji"].iloc[0])
            for _, w in tabela[tabela["ramię"] == "N+A"].iterrows():
                do_kontroli.append((okres, int(w["ziarno"]), int(w["liczba transakcji"]),
                                    liczba_a, w["zwrot całkowity [%]"] / 100))
        kontrole = list(pula.map(zadanie_kontroli, do_kontroli))
    print("kontrola losowa gotowa", flush=True)
    wszystko = pd.concat(tabele, ignore_index=True)
    wszystko.to_csv(raport / "wszystkie_przebiegi.csv", index=False)
    mediany(wszystko).to_csv(raport / "mediany.csv", index=False)
    pd.concat(porownania, ignore_index=True).to_csv(raport / "porownania_sparowane.csv", index=False)
    pd.DataFrame(kontrole).to_csv(raport / "kontrola_losowa.csv", index=False)
    etap_roczny(katalog, okresy)
    pliki = {str(p.relative_to(raport)): hash_pliku(p) for p in sorted(raport.rglob("*"))
             if p.is_file() and p.name != "manifest.json"}
    zapisz_json(raport / "manifest.json", {"protokol_utworzono": protokol["utworzono"],
                                           "oceniono": dt.datetime.now(dt.timezone.utc).isoformat(),
                                           "pliki_sha256": pliki})
    print(mediany(wszystko)[["okres", "scenariusz", "ramię", "zwrot całkowity [%]", "Sharpe",
                             "maks. obsunięcie [%]", "liczba transakcji"]].to_string(), flush=True)


def etap_roczny(katalog, okresy=("walidacja", "rekonstrukcja", "nowe")):
    """Wyniki algorytmów rok po roku 2019-2026, jak dotychczasowa analiza krocząca.

    Algorytmy nie mają parametrów uczonych na danych, więc "krocząca" ocena
    sprowadza się do policzenia każdego roku osobno.
    """
    wiersze = []
    lata = [(str(r), f"{r}-01-01", f"{r + 1}-01-01") for r in range(2019, 2026)]
    lata += [("2026 (01-08)", *OKRESY["rekonstrukcja"])]
    if "nowe" in okresy:
        lata += [("2026 (09-11)", *OKRESY["nowe"])]
    for etykieta, od, do in lata:
        for nazwa in ALGORYTMY:
            transakcje, krzywa, _, _ = ocen_algorytm(nazwa, od, do)
            m = policz_metryki(krzywa, transakcje, interwal_algorytmu(nazwa))
            wiersze.append({"okres": etykieta, "algorytm": nazwa, **m.to_dict()})
        swiece, _ = wczytaj_okres(od, do)
        bh = krzywa_dzienna(kup_i_trzymaj(swiece), swiece.index[0], swiece.index[-1])
        wiersze.append({"okres": etykieta, "algorytm": "kup i trzymaj",
                        **policz_metryki(bh).to_dict()})
    pd.DataFrame(wiersze).to_csv(katalog / "raport" / "algorytmy_rok_po_roku.csv", index=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--etap", required=True,
                        choices=["rozwoj", "trening", "zamrozenie", "ocena"])
    parser.add_argument("--profil", choices=["szybki", "pelny"], default="pelny")
    parser.add_argument("--procesy", type=int, default=4)
    parser.add_argument("--katalog-wynikow", type=Path, default=KATALOG_DOMYSLNY)
    parser.add_argument("--okresy", nargs="+", default=["walidacja", "rekonstrukcja", "nowe"],
                        choices=["walidacja", "rekonstrukcja", "nowe"],
                        help="Tylko do sprawdzenia przepływu; pełna ocena obejmuje wszystkie trzy")
    args = parser.parse_args()
    if not 1 <= args.procesy <= 8:
        parser.error("Liczba procesów musi wynosić 1-8")
    katalog = args.katalog_wynikow
    if args.etap == "rozwoj":
        etap_rozwoj(katalog)
    elif args.etap == "trening":
        etap_trening(katalog, args.profil, args.procesy)
    elif args.etap == "zamrozenie":
        etap_zamrozenie(katalog, args.profil)
    else:
        etap_ocena(katalog, args.procesy, args.profil, tuple(args.okresy))


if __name__ == "__main__":
    main()
