"""Regresje: momenty Sharpe'a, selekcja i niezmienność archiwum badań."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.gold import badania, raport_koncowy
from src.gold.artefakty import (KONTRAKT_OCENY, hash_pliku,
                               nagroda_z_metadanych, zapisz_json)
from src.gold.srodowisko import SrodowiskoHandlu
from src.gold.trening import WyborModelu, oceń
from test_srodowisko_rl import pusty_m5, zrob_rynek


class PolitykaRejestrujaca:
    """Stałe akcje pozwalają porównać informację dostępną przy tej samej ścieżce."""

    def __init__(self):
        self.obserwacje = []
        self.num_timesteps = 128

    def predict(self, obserwacja, deterministic=True):
        self.obserwacje.append(obserwacja.copy())
        return 1, None

    def save(self, plik):
        plik = Path(plik)
        plik.parent.mkdir(parents=True, exist_ok=True)
        plik.write_bytes(f"testowy model kroku {self.num_timesteps}".encode())


@pytest.mark.parametrize("nagroda", ["prosta", "sharpe"])
def test_ocena_przekazuje_ten_sam_stan_momentow_co_srodowisko_uczenia(nagroda):
    swiece, m5 = zrob_rynek(180, ziarno=9), pusty_m5()
    wzorzec = SrodowiskoHandlu(swiece, m5, mnoznik_stopu=4, nagroda=nagroda)
    obs, _ = wzorzec.reset()
    oczekiwane = []
    koniec = False
    while not koniec:
        oczekiwane.append(obs.copy())
        obs, _, koniec, _, _ = wzorzec.step(1)
    model = PolitykaRejestrujaca()
    transakcje, _ = oceń(model, swiece, m5, wzorzec.normalizacja, nagroda=nagroda)
    np.testing.assert_array_equal(model.obserwacje, oczekiwane)
    pd.testing.assert_frame_equal(transakcje, wzorzec.rejestr_transakcji())
    momenty = np.asarray(model.obserwacje)[:, 30:32]
    if nagroda == "sharpe":
        assert np.any(momenty != 0), "Ocena nie może zerować wejść wyuczonych z momentami"
    else:
        np.testing.assert_array_equal(momenty, np.zeros_like(momenty))


def test_ocena_wymaga_jawnego_kontraktu_zamiast_cichej_nagrody_prostej():
    with pytest.raises(TypeError, match="nagroda"):
        oceń(None, None, None, None)


def test_callback_ocenia_z_momentami_i_zachowuje_kazdy_checkpoint(tmp_path):
    swiece, m5 = zrob_rynek(180, ziarno=9), pusty_m5()
    norm = SrodowiskoHandlu(swiece, m5).normalizacja
    model = PolitykaRejestrujaca()
    callback = WyborModelu(swiece, m5, norm, tmp_path, 128, nagroda="sharpe")
    callback.model = model
    for krok in (128, 256):
        model.num_timesteps = callback.num_timesteps = krok
        callback.ocen_teraz()
    assert np.any(np.asarray(model.obserwacje)[:, 30:32] != 0)
    assert [x["krok"] for x in callback.oceny] == [128, 256]
    for krok in (128, 256):
        model_plik = tmp_path / "checkpointy" / f"krok_{krok}.zip"
        meta = json.loads(model_plik.with_suffix(".json").read_text())
        assert meta["nagroda"] == "sharpe"
        assert meta["kontrakt_oceny"] == KONTRAKT_OCENY
        assert meta["model_sha256"] == hash_pliku(model_plik)
    assert (tmp_path / "best_model.zip").exists()


def test_nagroda_w_metadanych_nie_moze_przeczyc_protokolowi():
    assert nagroda_z_metadanych({"nagroda": "sharpe"}, "sharpe") == "sharpe"
    assert nagroda_z_metadanych({}, "prosta") == "prosta"  # jawny stary protokół ulepszeń
    with pytest.raises(ValueError, match="nie określają"):
        nagroda_z_metadanych({})
    with pytest.raises(ValueError, match="niezgodny"):
        nagroda_z_metadanych({"nagroda": "sharpe"}, "prosta")


def snapshot(katalog):
    return {str(p.relative_to(katalog)): p.read_bytes()
            for p in Path(katalog).rglob("*") if p.is_file()}


def test_niezgodny_protokol_przerywa_przed_zmiana_jakiegokolwiek_pliku(tmp_path):
    stary = {"sygnatura": "archiwum", "plan": [{"id": "wynik"}]}
    zapisz_json(tmp_path / "protokol.json", stary)
    (tmp_path / "model.zip").write_bytes(b"wazne wagi")
    przed = snapshot(tmp_path)
    with pytest.raises(RuntimeError, match="Niezgodny protokół"):
        badania.przygotuj_protokol(tmp_path, {**stary, "sygnatura": "nowy kod"})
    assert snapshot(tmp_path) == przed


def test_niepusty_katalog_bez_protokolu_nie_jest_traktowany_jak_nowy(tmp_path):
    (tmp_path / "model.zip").write_bytes(b"wagi bez protokolu")
    przed = snapshot(tmp_path)
    with pytest.raises(RuntimeError, match="Niepusty katalog"):
        badania.przygotuj_protokol(tmp_path, {"sygnatura": "nowa"})
    assert snapshot(tmp_path) == przed


def test_nowy_protokol_mozna_zapisac_i_wznowic_bez_nadpisania(tmp_path):
    katalog = tmp_path / "nowa_seria" / "badania"
    spec = {"sygnatura": "nowa", "plan": [{"id": "finalny_sharpe_0"}]}
    badania.przygotuj_protokol(katalog, spec)
    przed = snapshot(tmp_path)
    badania.przygotuj_protokol(katalog, spec)
    assert snapshot(tmp_path) == przed


def test_wznowienie_sprawdza_zawartosc_archiwum_kodu(tmp_path, monkeypatch):
    projekt = tmp_path / "projekt"
    zrodla = projekt / "src" / "gold"
    zrodla.mkdir(parents=True)
    zrodlo = zrodla / "silnik.py"
    zrodlo.write_text("wersja = 1\n")
    (projekt / "requirements.txt").write_text("numpy==2.5.2\n")
    wynik = tmp_path / "wynik"
    wynik.mkdir()
    monkeypatch.setattr(badania, "ROOT", projekt)
    badania.archiwizuj_kod(wynik)
    przed = snapshot(wynik)
    badania.archiwizuj_kod(wynik)
    assert snapshot(wynik) == przed
    zrodlo.write_text("wersja = 2\n")
    with pytest.raises(RuntimeError, match="Niezgodna zawartość archiwum"):
        badania.archiwizuj_kod(wynik)
    assert snapshot(wynik) == przed


@pytest.mark.parametrize("zmiana", ["brak", "protokol", "spec", "plik", "usuniecie"])
def test_ukonczony_przebieg_nie_jest_nadpisywany_nawet_po_uszkodzeniu(tmp_path, zmiana):
    spec = {"id": "finalny_sharpe_0", "nagroda": "sharpe"}
    folder = tmp_path / spec["id"]
    folder.mkdir()
    model = folder / "model.zip"
    model.write_bytes(b"wagi")
    marker = {"spec": spec, "sygnatura": "oryginal",
              "pliki_sha256": {model.name: hash_pliku(model)}}
    if zmiana == "protokol":
        marker["sygnatura"] = "inny"
    elif zmiana == "spec":
        marker["spec"] = {**spec, "nagroda": "prosta"}
    elif zmiana == "plik":
        model.write_bytes(b"zmienione")
    elif zmiana == "usuniecie":
        model.unlink()
    zapisz_json(folder / "zakonczone.json", marker)
    przed = snapshot(tmp_path)
    if zmiana == "brak":
        assert badania.wykonaj((spec, tmp_path, "oryginal"))["status"] == "wznowione"
    else:
        with pytest.raises(RuntimeError):
            badania.wykonaj((spec, tmp_path, "oryginal"))
    assert snapshot(tmp_path) == przed


def test_galaz_naprawy_zawiera_dokladnie_dziesiec_sharpe():
    lista = badania.wybierz_plan("pelny", "finalny", "sharpe")
    assert {s["id"] for s in lista} == {f"finalny_sharpe_{i}" for i in range(10)}
    assert all(s["kroki"] == 1_000_000 for s in lista)
    with pytest.raises(ValueError, match="żadnego przebiegu"):
        badania.wybierz_plan("pelny", "historia", "sharpe")


def zapisz_testowa_serie(baza, lista, poprawiona):
    protokol = {"plan": lista, "sygnatura": "nowy" if poprawiona else "archiwum",
                "dane": {}, "system": "V3", "koszty_bazowe": "bid/ask",
                "wrazliwosc_walidacja_2025": {}}
    if poprawiona:
        protokol["kontrakt_oceny"] = KONTRAKT_OCENY
    zapisz_json(baza / "protokol.json", protokol)
    for spec in lista:
        folder = baza / spec["id"]
        folder.mkdir()
        plik = folder / "model.zip"
        plik.write_bytes(spec["id"].encode())
        zapisz_json(folder / "zakonczone.json", {
            "spec": spec, "sygnatura": protokol["sygnatura"],
            "pliki_sha256": {plik.name: hash_pliku(plik)}})
    return protokol


def test_kolekcja_laczy_57_starych_i_10_nowych_bez_zmiany_zrodel(tmp_path):
    stare, nowe = tmp_path / "v2", tmp_path / "poprawka"
    zapisz_testowa_serie(stare, badania.plan("pelny"), False)
    zapisz_testowa_serie(nowe, badania.wybierz_plan("pelny", "finalny", "sharpe"), True)
    przed = snapshot(tmp_path)
    _, katalogi, opis = raport_koncowy.utworz_kolekcje(nowe, stare)
    assert len(katalogi) == 67
    assert sum(p.parent == stare for p in katalogi.values()) == 57
    assert all(katalogi[f"finalny_sharpe_{i}"].parent == nowe for i in range(10))
    assert opis["przebiegi"]["finalny_prosta_0"]["protokol"] == "archiwum"
    assert opis["przebiegi"]["finalny_sharpe_0"]["protokol"] == "nowy"
    assert snapshot(tmp_path) == przed


def test_archiwum_mozna_zweryfikowac_ale_nie_nadpisac_nowym_raportem(tmp_path):
    stare = tmp_path / "v2"
    zapisz_testowa_serie(stare, badania.plan("pelny"), False)
    przed = snapshot(tmp_path)
    assert len(raport_koncowy.sprawdz_artefakty_badan(stare)["plan"]) == 67
    with pytest.raises(RuntimeError, match="Archiwalny kontrakt"):
        raport_koncowy.utworz_kolekcje(stare)
    assert snapshot(tmp_path) == przed


def test_mieszana_kolekcja_odrzuca_inne_dane(tmp_path):
    stare, nowe = tmp_path / "v2", tmp_path / "poprawka"
    zapisz_testowa_serie(stare, badania.plan("pelny"), False)
    p = zapisz_testowa_serie(nowe, badania.wybierz_plan("pelny", "finalny", "sharpe"), True)
    p["system"] = "inny system"
    zapisz_json(nowe / "protokol.json", p)
    with pytest.raises(RuntimeError, match="Niezgodne źródła"):
        raport_koncowy.utworz_kolekcje(nowe, stare)


def test_zebranie_nie_przypisuje_gotowych_ocen_innym_zrodlom(tmp_path):
    zapis = {"kontrakt_oceny": KONTRAKT_OCENY, "przebiegi": {
        "finalny_sharpe_0": {"katalog": "/pierwsza-seria", "protokol": "pierwszy"}},
        "pochodzenie_raportu": {"kod": "pierwotny"}}
    zapisz_json(tmp_path / "kolekcja_zrodlowa.json", zapis)
    przed = snapshot(tmp_path)
    assert raport_koncowy.sprawdz_tozsamosc_kolekcji(tmp_path, zapis) == zapis
    inna = {**zapis, "przebiegi": {
        "finalny_sharpe_0": {"katalog": "/druga-seria", "protokol": "drugi"}}}
    with pytest.raises(RuntimeError, match="innej kolekcji"):
        raport_koncowy.sprawdz_tozsamosc_kolekcji(tmp_path, inna)
    assert snapshot(tmp_path) == przed


def test_scenariusze_kosztow_zachowuja_nagrode_kazdego_modelu(tmp_path, monkeypatch):
    protokol = {"wrazliwosc_walidacja_2025": {
        "spread_mnoznik": [0, 1, 1.5, 2],
        "prowizja_jednostronna": [0, .0001, .0005, .001, .0025],
        "poslizg_usd_jednostronny": [0, .1, .5],
        "swap_dzienny": [0, .00005, .0001, .00015, .0002, .0003]}}
    zapisz_json(tmp_path / "protokol.json", protokol)
    monkeypatch.setattr(raport_koncowy, "BADANIA", tmp_path)
    monkeypatch.setattr(raport_koncowy, "PRZEBIEGI", {
        f"finalny_{n}_{z}": tmp_path / f"finalny_{n}_{z}"
        for n in ("prosta", "sharpe") for z in range(10)})
    monkeypatch.setattr(raport_koncowy, "wczytaj", lambda *args: (None, None))

    def wczytaj_model(plik):
        nagroda = Path(plik).parent.name.split("_")[1]
        return nagroda, {}, {"nagroda": nagroda}

    wywolania = []

    def ocena(model, *args, nagroda, **koszty):
        assert model == nagroda
        wywolania.append((nagroda, koszty))
        return None, None

    monkeypatch.setattr(raport_koncowy, "wczytaj_model", wczytaj_model)
    monkeypatch.setattr(raport_koncowy, "oceń", ocena)
    monkeypatch.setattr(raport_koncowy, "reguly", lambda *args, **kw: (None, None))
    monkeypatch.setattr(raport_koncowy, "zapisz_wynik",
                        lambda *args: {m: 0 for m in raport_koncowy.MIARY})
    monkeypatch.setattr(raport_koncowy, "tabela", lambda *args: None)
    raport_koncowy.koszty()
    assert len(wywolania) == 360
    assert sum(n == "sharpe" for n, _ in wywolania) == 180
