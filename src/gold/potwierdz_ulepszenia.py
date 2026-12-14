"""Siedem nowych ziaren wybranego wariantu i kontroli; bez nowego strojenia."""
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import tarfile

import pandas as pd

from .artefakty import (pochodzenie, hash_pliku, zapisz_json, wczytaj_model,
                        nagroda_z_metadanych)
from .badania import zapisz_ocene
from .config import ROOT, DATA_PROCESSED
from .metryki import porownanie_sparowane
from .trening import wczytaj
from .ulepszenia import plan, wykonaj, zbierz, KOSZTY


def sprawdz_dane_rodzica(parent, katalog_danych):
    """Przed wznowieniem porównaj aktualne dane z protokołem selekcji.

    Sam skrót zapisanego protokołu nie dowodzi, że pliki na dysku są nadal
    te same. Kontrola musi nastąpić przed zapisem i uruchomieniem procesów.
    """
    protokol = json.loads((parent / 'protokol.json').read_text())
    oczekiwane = protokol.get('dane', {})
    aktualne = {p.name: hash_pliku(p)
                for p in sorted(katalog_danych.glob('xauusd*.parquet'))}
    if not oczekiwane or aktualne != oczekiwane:
        raise RuntimeError('Dane złota niezgodne z protokołem rodzica; przerwano potwierdzenie')
    return aktualne


def main():
    parent = ROOT / 'results' / 'ulepszenia_20260918' / 'pelne'
    baza = parent.parent / 'potwierdzenie'
    dane = sprawdz_dane_rodzica(parent, DATA_PROCESSED)
    wybor = json.loads((parent / 'wybor_przed_2025.json').read_text())['wybrany']
    if wybor is None or wybor == 'kontrola':
        raise RuntimeError('Nie wybrano nowego kandydata do potwierdzenia')
    wzorce = [s for s in plan() if s['ziarno'] == 0 and s['wariant'] in ('kontrola', wybor)]
    lista = [{**s, 'ziarno': z, 'id': f"{s['wariant']}_{z}"} for s in wzorce for z in range(3, 10)]
    protokol = dict(plan=lista, pochodzenie=pochodzenie(), dane=dane,
                    protokol_rodzica=json.loads((parent/'protokol.json').read_text())['sygnatura'],
                    wybor_sha256=hash_pliku(parent/'wybor_przed_2025.json'),
                    zasada='Bez ponownego wyboru wariantu. Ziarna 3–9; 2025 znany historycznie, nie nowy holdout.')
    sygnatura=hashlib.sha256(json.dumps(protokol, sort_keys=True).encode()).hexdigest()
    if (baza/'protokol.json').exists() and json.loads((baza/'protokol.json').read_text())['sygnatura'] != sygnatura:
        raise RuntimeError('Niezgodny protokół potwierdzenia')
    zapisz_json(baza/'protokol.json', {**protokol, 'sygnatura':sygnatura})
    if not (baza/'kod_wykonany.tar.gz').exists():
        with tarfile.open(baza/'kod_wykonany.tar.gz','w:gz') as arch:
            arch.add(ROOT/'src'/'gold', arcname='src/gold', filter=lambda x: None if '__pycache__' in x.name else x)
    wyniki=[]
    with ProcessPoolExecutor(max_workers=4) as pool:
        futures=[pool.submit(wykonaj,(s,str(baza),sygnatura)) for s in lista]
        for f in as_completed(futures):
            wyniki.append(f.result()); zapisz_json(baza/'postep.json',wyniki)
            print(f'{len(wyniki)}/{len(lista)} {wyniki[-1]}',flush=True)
    swiece,m5=wczytaj('2025-01-01','2026-01-01')
    for s in lista:
        model,norm,meta=wczytaj_model(baza/s['id']/'model.zip')
        zapisz_ocene(model,swiece,m5,norm,baza/s['id'],'2025',
                    nagroda=nagroda_z_metadanych(meta, s['nagroda']),**KOSZTY)
    stare=pd.read_csv(parent/'wszystkie_wyniki.csv')
    stare=stare[stare.wariant.isin(['kontrola',wybor])]
    nowe=zbierz(baza,lista,(2023,2024,2025))
    razem=pd.concat([stare,nowe],ignore_index=True)
    razem.to_csv(baza/'wszystkie_10_ziaren.csv',index=False)
    miary=['zwrot całkowity [%]','Sharpe','maks. obsunięcie [%]','liczba transakcji']
    mediany=razem.groupby(['wariant','rok'])[miary].median()
    mediany.to_csv(baza/'mediany_10_ziaren.csv')
    pary=[]
    for z in range(10):
        folder=parent if z<3 else baza
        ks=[]
        for nazwa in (wybor,'kontrola'):
            k=pd.read_csv(folder/f'{nazwa}_{z}'/'2025_equity.csv',index_col=0,parse_dates=True).iloc[:,0]
            k.attrs['kapital_poczatkowy']=10000
            ks.append(k)
        pary.append({'ziarno':z,**porownanie_sparowane(*ks,dlugosc_bloku=10)})
    pd.DataFrame(pary).to_csv(baza/'sparowane_2025.csv',index=False)
    zapisz_json(baza/'manifest.json',{'pliki':{str(f.relative_to(baza)):hash_pliku(f) for f in baza.rglob('*') if f.is_file() and f.name!='manifest.json'}})
    print(mediany.to_string(),flush=True)


if __name__=='__main__':
    main()
