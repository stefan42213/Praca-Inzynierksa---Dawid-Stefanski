"""Model musi dać się odtworzyć razem z obserwacjami, nie tylko wagami."""

import numpy as np
import pandas as pd
import pytest
from stable_baselines3 import PPO
from stable_baselines3.common.env_checker import check_env

from src.gold.artefakty import wczytaj_model, zapisz_model
from src.gold.badania import plan
from src.gold.srodowisko import SrodowiskoHandlu
from test_srodowisko_rl import zrob_rynek
from test_symulacja import pusty_m5


def test_interfejs_gymnasium():
    check_env(SrodowiskoHandlu(zrob_rynek(120), pusty_m5(), dlugosc_epizodu=50))


@pytest.mark.parametrize("akcja", [0, 1, 2])
def test_flaga_konca_jest_bool_dla_kazdej_akcji(akcja):
    env = SrodowiskoHandlu(zrob_rynek(120), pusty_m5(), dlugosc_epizodu=50)
    env.reset(seed=7)
    for _ in range(50):
        _, _, terminated, truncated, _ = env.step(akcja)
        assert type(terminated) is bool
        assert type(truncated) is bool
        if terminated:
            break


def test_zapis_odtwarza_predykcje_normalizacje_i_wykrywa_zmiane_wag(tmp_path):
    env = SrodowiskoHandlu(zrob_rynek(120), pusty_m5(), dlugosc_epizodu=50)
    model = PPO("MlpPolicy", env, seed=4, n_steps=32, batch_size=32, n_epochs=1, device="cpu")
    model.learn(total_timesteps=64)
    sciezka = tmp_path / "model.zip"
    zapisz_model(model, sciezka, env.normalizacja, ziarno=4, nagroda="prosta")
    odtworzony, norm, metadane = wczytaj_model(sciezka)
    obserwacja, _ = env.reset(seed=8)
    np.testing.assert_array_equal(model.predict(obserwacja, deterministic=True)[0],
                                  odtworzony.predict(obserwacja, deterministic=True)[0])
    pd.testing.assert_series_equal(norm["srednie"], env.normalizacja["srednie"])
    assert norm["odchylenie_zwrotow"] == env.normalizacja["odchylenie_zwrotow"]
    assert metadane["krokow_faktycznie"] == 64
    # Zmieniony plik nie może zostać uznany za model z zatwierdzonego przebiegu.
    sciezka.write_bytes(sciezka.read_bytes() + b"zmiana")
    with pytest.raises(ValueError, match="sumą kontrolną"):
        wczytaj_model(sciezka)


def test_plan_pelny_ma_wszystkie_ziarna_i_rozne_identifikatory():
    p = plan("pelny")
    assert len(p) == 67
    assert len({s["id"] for s in p}) == len(p)
    for nagroda in ("prosta", "sharpe"):
        assert {s["ziarno"] for s in p if s["rodzaj"] == "finalny" and s["nagroda"] == nagroda} == set(range(10))
    assert {s["rok"] for s in p if s["rodzaj"] == "kroczace"} == set(range(2019, 2027))


def test_protokol_szybki_nie_udaje_budzetu_pelnego():
    assert len(plan("szybki")) == 7
    assert all(s.get("kroki", max(s.get("progi", [0]))) <= 12288 for s in plan("szybki"))
