import pandas as pd

from src.gold.ulepszenia import plan, kryterium, KOSZTY


def test_plan_uczy_przed_latami_selekcji_i_nie_dotyka_2026():
    p = plan()
    assert len(p) == len({s['id'] for s in p}) == 12
    assert {s['do'] for s in p} == {'2023-01-01'}
    assert {s['kroki'] for s in p} == {300_000}
    assert len(plan(True)) == 4
    assert all(s['koszty_uczenia'] == KOSZTY for s in p if s['wariant'] != 'kontrola')


def test_ranking_karze_slaby_rok_i_brak_aktywnosci():
    t = pd.DataFrame([dict(wariant=v, rok=r, Sharpe=s, **{'liczba transakcji':n})
                      for v, vals, n in [('stabilny',[.5,.6],20),('szczyt',[4,-1],20),('brak',[8,8],0)]
                      for r,s in zip([2023,2024],vals)])
    wynik=kryterium(t)
    assert wynik.iloc[0].wariant == 'stabilny'
    assert not wynik[wynik.wariant == 'brak'].iloc[0].dopuszczony
