"""Kontrolowane ulepszenia PPO; osobne wyniki, bez nadpisywania badania v2.

Wariant wybieramy raz z wyników 2023–2024, nigdy z roku 2025 ani 2026.
Rok 2025 jest późniejszą oceną historyczną, nie nowym nietkniętym holdoutem.
Uruchomienie: python -m src.gold.ulepszenia [--szybki] [--procesy 4].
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

from .artefakty import (hash_pliku, nagroda_z_metadanych, pochodzenie,
                        zapisz_json, zapisz_model, wczytaj_model)
from .badania import liczby_json, zapisz_ocene
from .config import ROOT, DATA_PROCESSED
from .srodowisko import SrodowiskoHandlu
from .trening import wczytaj, normalizacja_ze_zbioru_uczacego

KOSZTY = dict(prowizja=0.0001, swap=0.0001, poslizg=0.1)


def plan(szybki=False):
    ostrozne = dict(learning_rate=0.0001, n_epochs=5, clip_range=0.1, target_kl=0.02)
    warianty = [
        ("kontrola", "2011-07-01", {}, {}),
        ("koszty", "2011-07-01", KOSZTY, {}),
        ("koszty_ostrozny", "2011-07-01", KOSZTY, ostrozne),
        ("koszty_ostrozny_nowsze", "2021-07-01", KOSZTY, ostrozne),
    ]
    return [dict(id=f"{nazwa}_{seed}", wariant=nazwa, ziarno=seed, nagroda="prosta",
                 od=od, do="2023-01-01", koszty_uczenia=dict(koszty),
                 ppo=dict(ppo), kroki=2048 if szybki else 300_000)
            for nazwa, od, koszty, ppo in warianty for seed in range(1 if szybki else 3)]


def kryterium(tabela):
    """Najgorszy roczny medianowy Sharpe; zero aktywności nie wygrywa selekcji."""
    roczne = tabela.groupby(["wariant", "rok"])[["Sharpe", "liczba transakcji"]].median()
    wiersze = []
    for nazwa, grupa in roczne.groupby(level=0):
        pelne = set(grupa.index.get_level_values(1)) == {2023, 2024}
        aktywne = bool((grupa["liczba transakcji"] >= 10).all())
        finite = bool(np.isfinite(grupa.Sharpe).all())
        wiersze.append(dict(wariant=nazwa, dopuszczony=pelne and aktywne and finite,
                            najgorszy_Sharpe=float(grupa.Sharpe.min()) if finite else None))
    ranking = pd.DataFrame(wiersze).sort_values(
        ["dopuszczony", "najgorszy_Sharpe", "wariant"], ascending=[False, False, True])
    return ranking.reset_index(drop=True)


def wykonaj(argument):
    spec, baza, sygnatura = argument
    folder = Path(baza) / spec["id"]
    koniec = folder / "zakonczone.json"
    if koniec.exists():
        gotowe = json.loads(koniec.read_text())
        if gotowe["sygnatura"] != sygnatura:
            raise ValueError("Inny protokół w katalogu wyniku")
        if not all(hash_pliku(folder / p) == h for p, h in gotowe["pliki"].items()):
            raise ValueError("Naruszona integralność wyniku")
        return {"id": spec["id"], "status": "wznowione"}
    folder.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    swiece, m5 = wczytaj(spec["od"], spec["do"])
    norm = normalizacja_ze_zbioru_uczacego(swiece, m5)
    env = SrodowiskoHandlu(swiece, m5, normalizacja=norm, mnoznik_stopu=4,
                          dlugosc_epizodu=2000, ziarno=spec["ziarno"],
                          nagroda=spec["nagroda"], **spec["koszty_uczenia"])
    model = PPO("MlpPolicy", env, seed=spec["ziarno"], device="cpu", verbose=0, **spec["ppo"])
    model.learn(total_timesteps=spec["kroki"])
    zapisz_model(model, folder / "model.zip", norm, **spec, protokol=sygnatura,
                 kryterium="ostatni krok; bez wyboru checkpointu")
    for rok in (2023, 2024):
        s, m = wczytaj(f"{rok}-01-01", f"{rok+1}-01-01")
        zapisz_ocene(model, s, m, norm, folder, str(rok),
                     nagroda=spec["nagroda"], **KOSZTY)
    zapisz_json(koniec, {"sygnatura": sygnatura, "spec": spec,
                        "czas_s": time.monotonic()-start,
                        "pliki": {p.name: hash_pliku(p) for p in folder.iterdir() if p.is_file()}})
    return {"id": spec["id"], "status": "gotowe", "czas_s": round(time.monotonic()-start, 1)}


def zbierz(baza, lista, lata):
    wiersze = []
    for spec in lista:
        for rok in lata:
            metryki = json.loads((baza / spec["id"] / f"{rok}_metryki.json").read_text())
            wiersze.append(dict(wariant=spec["wariant"], ziarno=spec["ziarno"], rok=rok, **metryki))
    return pd.DataFrame(wiersze)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--szybki", action="store_true")
    parser.add_argument("--procesy", type=int, default=4, choices=range(1, 5))
    args = parser.parse_args()
    baza = ROOT / "results" / "ulepszenia_20260918" / ("kontrola" if args.szybki else "pelne")
    lista = plan(args.szybki)
    p = dict(plan=lista, koszty_oceny=KOSZTY, wybor="minimum median rocznych Sharpe 2023–2024; >=10 transakcji/rok",
             status="rozwój retrospektywny; żadnego strojenia na 2025/2026", pochodzenie=pochodzenie(),
             dane={f.name: hash_pliku(f) for f in DATA_PROCESSED.glob("xauusd*.parquet")})
    sygnatura = hashlib.sha256(json.dumps(p, sort_keys=True).encode()).hexdigest()
    plik = baza / "protokol.json"
    if plik.exists() and json.loads(plik.read_text())["sygnatura"] != sygnatura:
        raise RuntimeError("Kod lub dane zmienione: użyj nowego katalogu zamiast nadpisywać eksperyment")
    zapisz_json(plik, {**p, "sygnatura": sygnatura})
    if not (baza / "kod_wykonany.tar.gz").exists():
        with tarfile.open(baza / "kod_wykonany.tar.gz", "w:gz") as arch:
            arch.add(ROOT / "src" / "gold", arcname="src/gold", filter=lambda x: None if "__pycache__" in x.name else x)
            arch.add(ROOT / "requirements.txt", arcname="requirements.txt")
    wyniki = []
    print(f"Protokół {sygnatura[:16]}: {len(lista)} uczeń", flush=True)
    with ProcessPoolExecutor(max_workers=args.procesy) as pool:
        futures = [pool.submit(wykonaj, (s, str(baza), sygnatura)) for s in lista]
        for future in as_completed(futures):
            wyniki.append(future.result())
            zapisz_json(baza / "postep.json", wyniki)
            print(f"{len(wyniki)}/{len(lista)} {wyniki[-1]}", flush=True)
    tabela = zbierz(baza, lista, (2023, 2024))
    tabela.to_csv(baza / "walidacja.csv", index=False)
    ranking = kryterium(tabela)
    ranking.to_csv(baza / "ranking.csv", index=False)
    kandydaci = ranking[ranking.dopuszczony]
    zapisz_json(baza / "wybor_przed_2025.json", liczby_json({
        "wybrany": None if kandydaci.empty else kandydaci.iloc[0].wariant,
        "ranking": ranking.to_dict("records"), "sygnatura": sygnatura,
        "zasada": "wybór wariantu, nie najlepszego ziarna; kosztowy scenariusz wspólny"}))
    # Dopiero po trwałym zapisie wyboru wyliczamy późniejszy, znany już rok.
    s, m = wczytaj("2025-01-01", "2026-01-01")
    for spec in lista:
        folder = baza / spec["id"]
        model, norm, meta = wczytaj_model(folder / "model.zip")
        zapisz_ocene(model, s, m, norm, folder, "2025",
                     nagroda=nagroda_z_metadanych(meta, spec["nagroda"]), **KOSZTY)
    wszystkie = zbierz(baza, lista, (2023, 2024, 2025))
    wszystkie.to_csv(baza / "wszystkie_wyniki.csv", index=False)
    miary = ["zwrot całkowity [%]", "Sharpe", "maks. obsunięcie [%]", "liczba transakcji", "czas w rynku [%]"]
    mediany = wszystkie.groupby(["wariant", "rok"])[miary].median()
    mediany.to_csv(baza / "mediany.csv")
    zapisz_json(baza / "manifest.json", {"sygnatura": sygnatura, "pliki": {
        str(f.relative_to(baza)): hash_pliku(f) for f in baza.rglob("*") if f.is_file() and f.name != "manifest.json"}})
    print(mediany.to_string(), flush=True)


if __name__ == "__main__":
    main()
