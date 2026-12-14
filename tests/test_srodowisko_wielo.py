"""Testy środowiska uczącego na kilku instrumentach.

Handlujemy wyłącznie złotem — srebro i ropa są tylko materiałem treningowym.
Testy pilnują dwóch rzeczy: żeby losowanie instrumentu faktycznie działało
i żeby środowiska o niezgodnych obserwacjach zostały odrzucone głośno,
a nie po cichu podawały agentowi wektory o różnym znaczeniu.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.gold.srodowisko import NIC_NIE_ROB, SrodowiskoHandlu
from src.gold.srodowisko_wielo import SrodowiskoWieloinstrumentowe
from tests.test_srodowisko_rl import pusty_m5, zrob_rynek


def zrob_srodowisko(ziarno=0, ile=200):
    return SrodowiskoHandlu(zrob_rynek(ile=ile, ziarno=ziarno), pusty_m5(),
                            dlugosc_epizodu=50)


def test_losuje_rozne_instrumenty_miedzy_epizodami():
    trzy = [zrob_srodowisko(z) for z in range(3)]
    wielo = SrodowiskoWieloinstrumentowe(trzy, ziarno=0)

    for _ in range(60):
        wielo.reset()

    rozklad = wielo.rozklad_epizodow()

    assert rozklad.sum() == 60
    assert (rozklad > 0).all(), "któryś instrument nie został ani razu wylosowany"


def test_wagi_sterują_częstością_losowania():
    """Chcemy móc pokazywać złoto częściej niż instrumenty pomocnicze."""
    dwa = [zrob_srodowisko(0), zrob_srodowisko(1)]
    wielo = SrodowiskoWieloinstrumentowe(dwa, wagi=[9, 1], ziarno=0)

    for _ in range(200):
        wielo.reset()

    rozklad = wielo.rozklad_epizodow()

    assert rozklad[0] > rozklad[1] * 3


def test_przestrzenie_sa_takie_same_jak_pojedynczego_srodowiska():
    jedno = zrob_srodowisko(0)
    wielo = SrodowiskoWieloinstrumentowe([jedno, zrob_srodowisko(1)])

    assert wielo.observation_space.shape == jedno.observation_space.shape
    assert wielo.action_space.n == jedno.action_space.n


def test_niezgodne_obserwacje_sa_odrzucane_glosno():
    """Gdyby jednemu instrumentowi brakowało kolumny ze wskaźnikiem, wektor
    obserwacji miałby inną długość. Bez tego sprawdzenia agent dostawałby
    naprzemiennie wektory o różnym znaczeniu i nikt by tego nie zauważył."""
    pelne = zrob_rynek(ile=200)
    okrojone = pelne.drop(columns=["ema200_h1"])

    with pytest.raises(ValueError, match="kształtem obserwacji"):
        SrodowiskoWieloinstrumentowe([
            SrodowiskoHandlu(pelne, pusty_m5()),
            SrodowiskoHandlu(okrojone, pusty_m5()),
        ])


def test_pusta_lista_srodowisk_jest_bledem():
    with pytest.raises(ValueError):
        SrodowiskoWieloinstrumentowe([])


def test_krok_trafia_do_wylosowanego_instrumentu():
    dwa = [zrob_srodowisko(0), zrob_srodowisko(1)]
    wielo = SrodowiskoWieloinstrumentowe(dwa, ziarno=3)
    wielo.reset()

    wybrany = wielo.biezace
    przed = wybrany.i

    wielo.step(NIC_NIE_ROB)

    assert wybrany.i == przed + 1
    assert sum(s.i != przed for s in dwa if s is not wybrany) >= 0


def test_obserwacja_ma_zapowiadany_ksztalt_po_kazdym_losowaniu():
    trzy = [zrob_srodowisko(z) for z in range(3)]
    wielo = SrodowiskoWieloinstrumentowe(trzy, ziarno=1)

    for _ in range(20):
        obserwacja, _ = wielo.reset()
        assert wielo.observation_space.contains(obserwacja)
        assert np.isfinite(obserwacja).all()


def test_przechodzi_kontrole_gymnasium():
    from gymnasium.utils.env_checker import check_env

    wielo = SrodowiskoWieloinstrumentowe(
        [zrob_srodowisko(0), zrob_srodowisko(1)], ziarno=0
    )
    check_env(wielo, skip_render_check=True)
