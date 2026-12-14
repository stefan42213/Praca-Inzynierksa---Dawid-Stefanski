"""Odtwarzalny plan badań: protokół -> treningi -> zapis pełnych wyników.

Uruchomienie: python -m src.gold.badania --profil pelny --procesy 4
Krótka kontrola całego przepływu: --profil szybki. Wyniki mają osobne katalogi.
Wznowienie pomija wyłącznie przebiegi zakończone z identycznym kodem i danymi.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import tarfile
import time

import numpy as np
import pandas as pd
from stable_baselines3 import PPO

from .artefakty import (KONTRAKT_OCENY, hash_pliku, nagroda_z_metadanych,
                        pochodzenie, zapisz_json, zapisz_model, wczytaj_model)
from .config import DATA_PROCESSED, DATE_END, RESULTS, ROOT, SPLIT_TRAIN_END, SPLIT_VALID_END, WARIANTY_TRENINGU
from .metryki import policz_metryki
from .srodowisko import SrodowiskoHandlu
from .srodowisko_wielo import SrodowiskoWieloinstrumentowe
from .trening import (DLUGOSC_EPIZODU, MNOZNIK_STOPU, WyborModelu,
                      normalizacja_ze_zbioru_uczacego, oceń, wczytaj, wytrenuj,
                      wytrenuj_z_wyborem_modelu)
from .trening_wielo import zbuduj_srodowiska


def liczby_json(dane):
    if isinstance(dane, dict):
        return {k: liczby_json(v) for k, v in dane.items()}
    if isinstance(dane, (list, tuple)):
        return [liczby_json(v) for v in dane]
    if isinstance(dane, (float, np.floating)):
        return float(dane) if np.isfinite(dane) else None
    if isinstance(dane, np.integer):
        return int(dane)
    if isinstance(dane, np.bool_):
        return bool(dane)
    return dane


def plan(profil):
    szybki = profil == "szybki"
    przebiegi = []
    for nagroda in ("prosta", "sharpe"):
        for ziarno in range(1 if szybki else 10):
            przebiegi.append(dict(id=f"finalny_{nagroda}_{ziarno}", rodzaj="finalny",
                                 nagroda=nagroda, ziarno=ziarno, wariant="15lat",
                                 kroki=4096 if szybki else 1_000_000,
                                 co_ile=2048 if szybki else 50_000))
    for wariant in ("5lat", "15lat"):
        for ziarno in range(1 if szybki else 5):
            przebiegi.append(dict(id=f"historia_{wariant}_{ziarno}", rodzaj="historia",
                                 nagroda="prosta", ziarno=ziarno, wariant=wariant,
                                 kroki=4096 if szybki else 300_000))
    for ziarno in range(1 if szybki else 3):
        przebiegi.append(dict(id=f"dlugosc_{ziarno}", rodzaj="dlugosc", nagroda="prosta",
                             ziarno=ziarno, wariant="15lat",
                             progi=[4096, 8192, 12288] if szybki else [300_000, 1_000_000, 3_000_000]))
    for rok in ([2024] if szybki else range(2019, 2027)):
        for ziarno in range(1 if szybki else 3):
            przebiegi.append(dict(id=f"kroczace_{rok}_{ziarno}", rodzaj="kroczace",
                                 nagroda="prosta", ziarno=ziarno, wariant="15lat",
                                 rok=rok, kroki=4096 if szybki else 300_000))
    for mnoznik in ([1] if szybki else [1, 3]):
        for ziarno in range(1 if szybki else 5):
            przebiegi.append(dict(id=f"wielo_{mnoznik}m_{ziarno}", rodzaj="wielo",
                                 nagroda="prosta", ziarno=ziarno, wariant="15lat",
                                 kroki=4096 if szybki else mnoznik * 1_000_000,
                                 co_ile=2048 if szybki else mnoznik * 50_000))
    return przebiegi


def zapisz_ocene(model, swiece, m5, normalizacja, katalog, etykieta="walidacja",
                 *, nagroda, **koszty):
    transakcje, krzywa = oceń(model, swiece, m5, normalizacja,
                             nagroda=nagroda, **koszty)
    katalog = Path(katalog)
    katalog.mkdir(parents=True, exist_ok=True)
    transakcje.to_csv(katalog / f"{etykieta}_transakcje.csv", index=False)
    krzywa.rename("equity").to_csv(katalog / f"{etykieta}_equity.csv", index_label="data")
    metryki = policz_metryki(krzywa, transakcje, pd.Timedelta("1h")).to_dict()
    zapisz_json(katalog / f"{etykieta}_metryki.json", liczby_json(metryki))
    return metryki


def wykonaj(zadanie):
    """Jednostka wznawialna, zapisywana we własnym katalogu."""
    spec, katalog_bazowy, sygnatura = zadanie
    katalog = Path(katalog_bazowy) / spec["id"]
    koniec = katalog / "zakonczone.json"
    if koniec.exists():
        gotowe = json.loads(koniec.read_text(encoding="utf-8"))
        if gotowe.get("sygnatura") != sygnatura or gotowe.get("spec") != spec:
            raise RuntimeError("Niezgodny ukończony przebieg; użyj nowego katalogu: " + str(katalog))
        pliki = gotowe.get("pliki_sha256", {})
        if not pliki or not all((katalog / p).exists() and hash_pliku(katalog / p) == h
                                for p, h in pliki.items()):
            raise RuntimeError("Naruszona integralność ukończonego przebiegu: " + str(katalog))
        return {"id": spec["id"], "status": "wznowione", "czas_s": 0}
    poprzednia_spec = katalog / "spec.json"
    if poprzednia_spec.exists() and json.loads(poprzednia_spec.read_text()) != spec:
        raise RuntimeError("Niezgodna specyfikacja nieukończonego przebiegu: " + str(katalog))
    katalog.mkdir(parents=True, exist_ok=True)
    zapisz_json(katalog / "spec.json", spec)
    start = time.monotonic()
    rodzaj, ziarno, nagroda = spec["rodzaj"], spec["ziarno"], spec["nagroda"]
    od = WARIANTY_TRENINGU[spec["wariant"]]
    do = pd.Timestamp(f"{spec['rok']}-01-01") if rodzaj == "kroczace" else SPLIT_TRAIN_END
    uczace, m5 = wczytaj(od, do)
    norm = normalizacja_ze_zbioru_uczacego(uczace, m5)
    if rodzaj == "kroczace":
        ocena_do = min(pd.Timestamp(f"{spec['rok'] + 1}-01-01"), pd.Timestamp(DATE_END))
        swiece_wal, m5_wal = wczytaj(do, ocena_do)
    else:
        swiece_wal, m5_wal = wczytaj(SPLIT_TRAIN_END, SPLIT_VALID_END)
    przebiegi = []

    if rodzaj == "finalny":
        model, _, _ = wytrenuj_z_wyborem_modelu(
            uczace, m5, swiece_wal, m5_wal, norm, ziarno, spec["kroki"],
            nagroda=nagroda, co_ile=spec["co_ile"], katalog=katalog)
        przebiegi.append(("wybrany", model, katalog))
        ostatni, _, meta = wczytaj_model(katalog / "last_model.zip")
        zapisz_ocene(ostatni, swiece_wal, m5_wal, norm, katalog / "ostatni",
                     nagroda=nagroda_z_metadanych(meta, nagroda))
    elif rodzaj in ("historia", "kroczace"):
        model, _ = wytrenuj(uczace, m5, norm, ziarno, spec["kroki"], nagroda)
        zapisz_model(model, katalog / "model.zip", norm, **spec,
                     od_uczenia=str(uczace.index[0]), do_uczenia=str(uczace.index[-1]))
        przebiegi.append(("staly", model, katalog))
    elif rodzaj == "dlugosc":
        env = SrodowiskoHandlu(uczace, m5, normalizacja=norm, mnoznik_stopu=MNOZNIK_STOPU,
                               dlugosc_epizodu=DLUGOSC_EPIZODU, ziarno=ziarno,
                               nagroda=nagroda)
        model = PPO("MlpPolicy", env, seed=ziarno, verbose=0, device="cpu")
        for prog in spec["progi"]:
            model.learn(total_timesteps=max(1, prog - model.num_timesteps), reset_num_timesteps=False)
            miejsce = katalog / f"krok_{prog}"
            zapisz_model(model, miejsce / "model.zip", norm, **spec, prog=prog)
            metryki = zapisz_ocene(model, swiece_wal, m5_wal, norm, miejsce,
                                   nagroda=nagroda)
            przebiegi.append((str(prog), None, miejsce))
    elif rodzaj == "wielo":
        srodowiska, opisy = zbuduj_srodowiska(uczace, m5, ziarno, nagroda)
        if len(srodowiska) != 3:
            raise ValueError("Badanie wieloinstrumentowe wymaga złota, srebra i Brent")
        env = SrodowiskoWieloinstrumentowe(srodowiska, ziarno=ziarno)
        callback = WyborModelu(swiece_wal, m5_wal, norm, katalog, spec["co_ile"],
                               nagroda=nagroda)
        model = PPO("MlpPolicy", env, seed=ziarno, verbose=0, device="cpu")
        model.learn(total_timesteps=spec["kroki"], callback=callback)
        zapisz_model(model, katalog / "last_model.zip", norm, **spec, instrumenty=opisy)
        model = PPO.load(katalog / "best_model.zip", device="cpu")
        zapisz_model(model, katalog / "best_model.zip", norm, **spec,
                     instrumenty=opisy, epizody=env.rozklad_epizodow().tolist(),
                     wybrany_krok=callback.najlepszy_krok, kryterium="Sharpe dzienny equity")
        przebiegi.append(("wybrany", model, katalog))
    else:
        raise ValueError("Nieznany rodzaj przebiegu")

    for _, model, miejsce in przebiegi:
        if model is not None:
            zapisz_ocene(model, swiece_wal, m5_wal, norm, miejsce,
                         "test_okna" if rodzaj == "kroczace" else "walidacja",
                         nagroda=nagroda)
    czas = time.monotonic() - start
    pliki = {str(p.relative_to(katalog)): hash_pliku(p) for p in katalog.rglob("*")
             if p.is_file() and p.name != "zakonczone.json"}
    zapisz_json(koniec, {"spec": spec, "sygnatura": sygnatura, "czas_s": czas,
                        "pliki_sha256": pliki})
    return {"id": spec["id"], "status": "gotowe", "czas_s": round(czas, 1)}


def wybierz_plan(profil, rodzaj=None, nagroda=None):
    wybrane = [p for p in plan(profil)
               if (rodzaj is None or p["rodzaj"] == rodzaj)
               and (nagroda is None or p["nagroda"] == nagroda)]
    if not wybrane:
        raise ValueError("Wybrane filtry nie zawierają żadnego przebiegu")
    return wybrane


def protokol(profil, rodzaj=None, nagroda=None):
    kod = pochodzenie()
    # Tylko kod obliczeń, nie tekst raportu, decyduje o możliwości wznowienia.
    kod_istotny = {k: v for k, v in kod["kod_sha256"].items()
                  if Path(k).name in ("badania.py", "trening.py", "srodowisko.py", "silnik.py",
                                      "symulacja.py", "data.py", "indicators.py", "system.py",
                                      "metryki.py", "zbiory.py", "config.py", "srodowisko_wielo.py",
                                      "trening_wielo.py", "artefakty.py")}
    dane = {p.name: hash_pliku(p) for p in sorted(DATA_PROCESSED.glob("*.parquet"))}
    spec = {"profil": profil, "plan": wybierz_plan(profil, rodzaj, nagroda),
            "kontrakt_oceny": KONTRAKT_OCENY, "kod": kod_istotny, "dane": dane,
            "biblioteki": kod["biblioteki"], "system": "V3, H1, stop 4 ATR, RR 1.5",
            "ryzyko": "1% equity, maksymalna dźwignia 20",
            "koszty_bazowe": "obserwowany bid/ask; prowizja, poślizg, finansowanie = 0",
            "wrazliwosc_walidacja_2025": {
                "spread_mnoznik": [0, 1, 1.5, 2],
                "prowizja_jednostronna": [0, 0.0001, 0.0005, 0.001, 0.0025],
                "poslizg_usd_jednostronny": [0, 0.1, 0.5],
                "swap_dzienny": [0, 0.00005, 0.0001, 0.00015, 0.0002, 0.0003],
                "zasada": "jeden koszt zmieniany naraz; zamrożone modele, bez ponownego uczenia"},
            "walidacja": "2025; wybór checkpointu według Sharpe equity, nie wybór najlepszego ziarna",
            "status_2026": "rekonstrukcja po audycie; okres obejrzany przed poprawkami",
            "status_walk_forward": "retrospektywna walidacja parametrów wybranych z lat 2011–2024"}
    sygnatura = hashlib.sha256(json.dumps(spec, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return {**spec, "sygnatura": sygnatura, "srodowisko": kod}


def przygotuj_protokol(katalog, spec):
    """Odrzuca niezgodny katalog PRZED jakimkolwiek zapisem lub treningiem."""
    katalog = Path(katalog)
    plik = katalog / "protokol.json"
    if plik.exists():
        poprzedni = json.loads(plik.read_text(encoding="utf-8"))
        if poprzedni != spec:
            raise RuntimeError("Niezgodny protokół; użyj nowego --katalog-wynikow: " + str(katalog))
        return
    if katalog.exists() and any(katalog.iterdir()):
        raise RuntimeError("Niepusty katalog bez protokołu; użyj nowego --katalog-wynikow: " + str(katalog))
    zapisz_json(plik, spec)


def archiwizuj_kod(katalog):
    """Zapis źródeł; przy wznowieniu porównaj każdą zawartość, bez nadpisania."""
    plik = Path(katalog) / "kod_wykonany.tar.gz"
    pliki = {str(p.relative_to(ROOT)): p for p in sorted((ROOT / "src" / "gold").glob("*.py"))}
    pliki["requirements.txt"] = ROOT / "requirements.txt"
    if plik.exists():
        with tarfile.open(plik, "r:gz") as arch:
            zawartosc = {m.name: m for m in arch.getmembers() if m.isfile()}
            if set(zawartosc) != set(pliki):
                raise RuntimeError("Niezgodna lista plików archiwum kodu")
            for nazwa, zrodlo in pliki.items():
                if hashlib.sha256(arch.extractfile(zawartosc[nazwa]).read()).hexdigest() != hash_pliku(zrodlo):
                    raise RuntimeError("Niezgodna zawartość archiwum kodu: " + nazwa)
        return
    with tarfile.open(plik, "w:gz") as arch:
        for nazwa, zrodlo in pliki.items():
            arch.add(zrodlo, arcname=nazwa)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profil", choices=["szybki", "pelny"], default="pelny")
    parser.add_argument("--procesy", type=int, default=4)
    parser.add_argument("--rodzaj", choices=["finalny", "historia", "dlugosc", "wielo", "kroczace"])
    parser.add_argument("--nagroda", choices=["prosta", "sharpe"],
                        help="Wykonaj tylko wskazaną gałąź, zapisaną w osobnym protokole")
    parser.add_argument("--katalog-wynikow", type=Path, default=RESULTS,
                        help="Katalog główny nowej serii; protokół trafia do podkatalogu badania")
    args = parser.parse_args()
    if args.procesy < 1 or args.procesy > 4:
        parser.error("Liczba procesów musi wynosić 1–4")
    katalog = args.katalog_wynikow / ("kontrola" if args.profil == "szybki" else "badania")
    spec = protokol(args.profil, args.rodzaj, args.nagroda)
    przygotuj_protokol(katalog, spec)
    archiwizuj_kod(katalog)
    lista = spec["plan"]
    print(f"Zamrożony protokół {spec['sygnatura'][:16]}; {len(lista)} zadań; {args.procesy} procesy", flush=True)
    wyniki, bledy = [], []
    start = time.monotonic()
    with ProcessPoolExecutor(max_workers=args.procesy) as pula:
        przyszle = {pula.submit(wykonaj, (p, str(katalog), spec["sygnatura"])): p for p in lista}
        for przyszly in as_completed(przyszle):
            p = przyszle[przyszly]
            try:
                wynik = przyszly.result()
                wyniki.append(wynik)
                print(f"[{len(wyniki) + len(bledy)}/{len(lista)}] {wynik}", flush=True)
            except Exception as blad:
                bledy.append({"id": p["id"], "blad": repr(blad)})
                print(f"BŁĄD {p['id']}: {blad!r}", flush=True)
            zapisz_json(katalog / "postep.json", {"wyniki": wyniki, "bledy": bledy,
                                                  "czas_s": time.monotonic() - start})
    if bledy:
        raise SystemExit(f"Nieukończone zadania: {bledy}")
    print(f"Gotowe {len(lista)} zadań w {(time.monotonic() - start) / 60:.1f} min", flush=True)


if __name__ == "__main__":
    main()
