"""Odtwarzalny model = wagi + normalizacja + parametry + wersja silnika."""

import hashlib
import importlib.metadata
import json
import platform
from pathlib import Path

import pandas as pd

from .config import ROOT, WERSJA_BADANIA


KONTRAKT_OCENY = "nagroda_i_momenty_v1"


def nagroda_z_metadanych(metadane, oczekiwana=None):
    """Jawny kontrakt obserwacji zapisanej polityki.

    Starsze modele ulepszeń nie mają pola nagrody. Można je odczytać tylko
    z jawnie podanym rodzajem wynikającym z ich protokołu, nigdy z cichej
    wartości domyślnej funkcji oceny.
    """
    nagroda = metadane.get("nagroda", oczekiwana)
    if nagroda not in ("prosta", "sharpe"):
        raise ValueError("Metadane nie określają poprawnego rodzaju nagrody")
    if oczekiwana is not None and nagroda != oczekiwana:
        raise ValueError("Rodzaj nagrody modelu niezgodny z protokołem oceny")
    return nagroda


def hash_pliku(sciezka):
    skrot = hashlib.sha256()
    with Path(sciezka).open("rb") as plik:
        for fragment in iter(lambda: plik.read(1024 * 1024), b""):
            skrot.update(fragment)
    return skrot.hexdigest()


def pochodzenie():
    return {
        "wersja": WERSJA_BADANIA,
        "python": platform.python_version(),
        "platforma": platform.platform(),
        "biblioteki": {n: importlib.metadata.version(n) for n in
                       ("numpy", "pandas", "gymnasium", "stable-baselines3", "torch")},
        "kod_sha256": {str(p.relative_to(ROOT)): hash_pliku(p)
                       for p in sorted((ROOT / "src" / "gold").glob("*.py"))},
    }


def zapisz_json(sciezka, dane):
    sciezka = Path(sciezka)
    sciezka.parent.mkdir(parents=True, exist_ok=True)
    sciezka.write_text(json.dumps(dane, ensure_ascii=False, indent=2, allow_nan=False,
                                 default=str) + "\n", encoding="utf-8")


def zapisz_model(model, sciezka, normalizacja, **metadane):
    nagroda = nagroda_z_metadanych(metadane)
    sciezka = Path(sciezka).with_suffix(".zip")
    sciezka.parent.mkdir(parents=True, exist_ok=True)
    model.save(sciezka)
    dane = {
        **pochodzenie(), **metadane, "nagroda": nagroda,
        "kontrakt_oceny": KONTRAKT_OCENY, "krokow_faktycznie": model.num_timesteps,
        "model_sha256": hash_pliku(sciezka),
        "cechy": list(normalizacja["srednie"].index),
        "normalizacja": {"srednie": normalizacja["srednie"].tolist(),
                         "odchylenia": normalizacja["odchylenia"].tolist(),
                         "odchylenie_zwrotow": normalizacja["odchylenie_zwrotow"]},
    }
    zapisz_json(sciezka.with_suffix(".json"), dane)


def wczytaj_model(sciezka):
    from stable_baselines3 import PPO

    sciezka = Path(sciezka).with_suffix(".zip")
    dane = json.loads(sciezka.with_suffix(".json").read_text(encoding="utf-8"))
    if dane["wersja"] != WERSJA_BADANIA or dane["model_sha256"] != hash_pliku(sciezka):
        raise ValueError("Model niezgodny z wersją badania lub sumą kontrolną")
    norm = dane["normalizacja"]
    normalizacja = {"srednie": pd.Series(norm["srednie"], index=dane["cechy"]),
                   "odchylenia": pd.Series(norm["odchylenia"], index=dane["cechy"]),
                   "odchylenie_zwrotow": norm["odchylenie_zwrotow"]}
    return PPO.load(sciezka, device="cpu"), normalizacja, dane
