"""Miary skuteczności systemu transakcyjnego.

Bez tego modułu nie da się niczego porównać - każde "wyszło lepiej" byłoby
gołosłowne. Wszystkie podejścia w pracy (system wskaźnikowy, agent uczenia ze
wzmocnieniem, "kup i trzymaj", agenci kontrolni) przechodzą przez te same
funkcje, więc ich wyniki są policzone dokładnie tak samo.

Najważniejsza uwaga metodyczna: okres 2021-2026 był na złocie bardzo silnym
rynkiem wzrostowym, co z natury faworyzuje pasywne "kup i trzymaj". Porównanie
po samym zwrocie byłoby więc nieuczciwe - stąd nacisk na miary skorygowane
o ryzyko (Sharpe, Sortino, Calmar) i na maksymalne obsunięcie.

Wersja v2 korzysta z equity, czyli również wyceny otwartej pozycji.
Raportowane obsunięcie jest dzienne: może pomijać głębsze spadki intraday.
"""

import numpy as np
import pandas as pd
from statistics import NormalDist

from .config import KAPITAL_POCZATKOWY

# Uwzględniamy również dni bez kwotowań na wspólnej siatce kalendarzowej.
DNI_HANDLOWYCH_W_ROKU = 365.25  # wspólna siatka dni KALENDARZOWYCH

# Stopę wolną od ryzyka przyjmujemy zerową. Jest to założenie powszechne
# w literaturze o handlu algorytmicznym i upraszcza porównania, ale trzeba
# je w pracy wymienić wprost.
STOPA_WOLNA_OD_RYZYKA = 0.0

# Poniżej tego progu uznajemy odchylenie za zerowe. Nie porównujemy z zerem
# wprost, bo liczby zmiennoprzecinkowe rzadko wychodzą równo - seria zwrotów
# "co do grosza takich samych" daje odchylenie rzędu 1e-17, a nie 0. Dzielenie
# przez taką wartość dawało wskaźnik Sharpe'a rzędu 10^14 zamiast informacji,
# że miara jest w tym przypadku nieokreślona.
PROG_ZEROWEJ_ZMIENNOSCI = 1e-12


def bez_strefy(co):
    """Zdejmuje strefę czasową ze znacznika albo z indeksu.

    Dane rynkowe trzymamy w UTC, ale krzywa dzienna operuje już na samych datach.
    Wystarczy, że jeden z porównywanych indeksów zachowa strefę, a drugi nie,
    i dopasowanie po datach cicho daje same puste wartości - krzywa wychodzi
    wtedy płaska i wszystkie metryki są zerowe. Stąd ta funkcja w jednym miejscu.
    """
    if getattr(co, "tz", None) is not None:
        return co.tz_convert("UTC").tz_localize(None)
    return co


def krzywa_dzienna(kapital, poczatek, koniec, kapital_poczatkowy=KAPITAL_POCZATKOWY):
    """Zamienia nieregularny przebieg kapitału na krzywą z jedną wartością na dzień.

    Wybiera ostatnią wycenę equity każdego dnia. Dzień bez nowej wyceny
    dziedziczy poprzednią wartość; brak transakcji nie oznacza braku zmian
    equity, gdy otwarta pozycja podlega wycenie rynkowej.
    """
    poczatek = bez_strefy(pd.Timestamp(poczatek)).normalize()
    koniec = bez_strefy(pd.Timestamp(koniec)).normalize()

    wszystkie_dni = pd.date_range(poczatek, koniec, freq="D")
    if len(wszystkie_dni) == 0:
        raise ValueError("Pusty lub odwrócony okres krzywej")

    if len(kapital) == 0:
        wynik = pd.Series(float(kapital_poczatkowy), index=wszystkie_dni)
        wynik.attrs["kapital_poczatkowy"] = kapital_poczatkowy
        return wynik

    # Z każdego dnia bierzemy ostatnią znaną wartość kapitału.
    kopia = kapital.copy()
    kopia.index = bez_strefy(kopia.index)
    dzienne = kopia.sort_index().resample("D").last()

    krzywa = dzienne.reindex(wszystkie_dni).ffill()

    # Dni przed pierwszą transakcją to jeszcze nietknięty kapitał startowy.
    wynik = krzywa.fillna(float(kapital_poczatkowy))
    wynik.attrs["kapital_poczatkowy"] = kapital.attrs.get("kapital_poczatkowy", kapital_poczatkowy)
    return wynik


def kapital_startowy(krzywa):
    return float(krzywa.attrs.get("kapital_poczatkowy", krzywa.iloc[0]))


def zwrot_calkowity(krzywa):
    return float(krzywa.iloc[-1] / kapital_startowy(krzywa) - 1)


def zwroty_dzienne(krzywa):
    """Zachowuje również wynik pierwszego dnia, jeżeli znamy kapitał wejściowy."""
    wynik = krzywa.pct_change(fill_method=None)
    if "kapital_poczatkowy" in krzywa.attrs:
        wynik.iloc[0] = krzywa.iloc[0] / kapital_startowy(krzywa) - 1
    return wynik.dropna()


def maksymalne_obsuniecie(krzywa):
    """Największy spadek kapitału od szczytu i najdłuższy czas pod wodą.

    Zwraca (głębokość w procentach, liczba dni pod wodą).

    "Pod wodą" znaczy: poniżej poprzedniego szczytu. Czas trwania obsunięcia
    bywa dla inwestora dotkliwszy niż jego głębokość - system, który odrabia
    stratę przez półtora roku, jest w praktyce nie do wytrzymania, nawet jeśli
    ostatecznie wychodzi na plus.
    """
    szczyt = krzywa.cummax().clip(lower=kapital_startowy(krzywa))
    obsuniecie = krzywa / szczyt - 1

    glebokosc = float(obsuniecie.min()) * 100

    # Najdłuższa nieprzerwana seria dni poniżej szczytu.
    pod_woda = obsuniecie < 0
    numer_serii = (~pod_woda).cumsum()
    dlugosci = pod_woda.groupby(numer_serii).sum()
    najdluzsza = int(dlugosci.max()) if len(dlugosci) else 0

    return glebokosc, najdluzsza


def wskaznik_sharpea(zwroty_dzienne):
    """Zwrot na jednostkę zmienności, w skali rocznej.

    Mierzy, ile zysku system wyciska z ponoszonego ryzyka. Sam zwrot nic nie mówi,
    dopóki nie wiadomo, jakim kosztem został osiągnięty.
    """
    if len(zwroty_dzienne) < 2:
        return np.nan

    odchylenie = zwroty_dzienne.std()
    if not np.isfinite(odchylenie) or odchylenie < PROG_ZEROWEJ_ZMIENNOSCI:
        return np.nan

    nadwyzka = zwroty_dzienne.mean() - STOPA_WOLNA_OD_RYZYKA / DNI_HANDLOWYCH_W_ROKU
    return float(nadwyzka / odchylenie * np.sqrt(DNI_HANDLOWYCH_W_ROKU))


def wskaznik_sortino(zwroty_dzienne):
    """Jak Sharpe, ale w mianowniku tylko zmienność w dół.

    Sharpe karze za każde wahanie, również za gwałtowne wzrosty - a nikt nie
    narzeka na to, że zarobił za dużo naraz. Sortino patrzy wyłącznie na straty,
    więc bliżej mu do tego, co inwestor odczuwa jako ryzyko.
    """
    if len(zwroty_dzienne) < 2:
        return np.nan

    cel = STOPA_WOLNA_OD_RYZYKA / DNI_HANDLOWYCH_W_ROKU
    # Dolny moment drugiego rzędu względem celu, dzielony przez WSZYSTKIE n.
    odchylenie_strat = float(np.sqrt(np.mean(np.minimum(zwroty_dzienne - cel, 0) ** 2)))
    if not np.isfinite(odchylenie_strat) or odchylenie_strat < PROG_ZEROWEJ_ZMIENNOSCI:
        return np.nan

    nadwyzka = zwroty_dzienne.mean() - STOPA_WOLNA_OD_RYZYKA / DNI_HANDLOWYCH_W_ROKU
    return float(nadwyzka / odchylenie_strat * np.sqrt(DNI_HANDLOWYCH_W_ROKU))


def metryki_transakcji(transakcje, interwal):
    """Miary liczone z rejestru transakcji, a nie z krzywej kapitału."""
    if transakcje is None or len(transakcje) == 0:
        return {"liczba transakcji": 0}

    zyskowne = transakcje[transakcje["zysk"] > 0]
    stratne = transakcje[transakcje["zysk"] < 0]

    suma_zyskow = float(zyskowne["zysk"].sum())
    suma_strat = float(abs(stratne["zysk"].sum()))

    wyniki = {
        "liczba transakcji": len(transakcje),
        "transakcji zyskownych [%]": round(len(zyskowne) / len(transakcje) * 100, 2),
        # Ile dolarów zysku przypada na dolara straty. Poniżej 1 system traci.
        "profit factor": round(suma_zyskow / suma_strat, 3) if suma_strat > 0 else np.inf,
        # Ile średnio zarabiamy na transakcji w jednostkach ryzyka. To jest
        # najuczciwsza pojedyncza liczba opisująca system.
        "oczekiwana wartość [R]": round(float(transakcje["zysk_w_R"].mean()), 4),
        "najlepsza transakcja [R]": round(float(transakcje["zysk_w_R"].max()), 2),
        "najgorsza transakcja [R]": round(float(transakcje["zysk_w_R"].min()), 2),
    }

    if "powod" in transakcje.columns:
        wyniki["zamkniętych na celu [%]"] = round(
            (transakcje["powod"] == "cel").mean() * 100, 2
        )

    # Znaczniki wykonania wyznaczają czas trzymania; nie dodajemy świecy.
    if interwal is not None:
        trzymanie = transakcje["wyjscie"] - transakcje["wejscie"]
        wyniki["średni czas trzymania [h]"] = round(
            float(trzymanie.mean().total_seconds() / 3600), 2
        )

    # Udział kosztów: ile spread zabrał z zysku przed kosztami.
    if "koszt_spreadu" in transakcje.columns:
        koszty = float(transakcje["koszt_spreadu"].sum())
        for kolumna in ("koszt_swapu", "koszt_prowizji", "koszt_poslizgu"):
            if kolumna in transakcje:
                wyniki[kolumna + " [USD]"] = round(float(transakcje[kolumna].sum()), 2)
        wyniki["koszty spreadu [USD]"] = round(koszty, 2)
        koszty += sum(float(transakcje[k].sum()) for k in
                      ("koszt_swapu", "koszt_prowizji", "koszt_poslizgu") if k in transakcje)
        zysk_netto = float(transakcje["zysk"].sum())
        zysk_brutto = zysk_netto + koszty

        if zysk_brutto > 0:
            wyniki["koszty jako % zysku brutto"] = round(koszty / zysk_brutto * 100, 2)

    return wyniki


def policz_metryki(krzywa, transakcje=None, interwal=None, nazwa=None):
    """Komplet miar dla jednego podejścia. Zwraca serię gotową do tabeli.

    krzywa    - dzienna krzywa kapitału (z funkcji krzywa_dzienna)
    transakcje- rejestr transakcji; None dla podejść bez transakcji, np. "kup i trzymaj"
    interwal  - długość świecy jako pd.Timedelta, do liczenia czasu trzymania
    nazwa     - nazwa podejścia, trafia do nazwy serii
    """
    if krzywa.empty or not np.isfinite(krzywa).all():
        raise ValueError("Metryki wymagają niepustej, skończonej krzywej")
    kapital_start = kapital_startowy(krzywa)
    if kapital_start <= 0:
        raise ValueError("Kapitał początkowy musi być dodatni")
    kapital_koniec = float(krzywa.iloc[-1])

    dni = (krzywa.index[-1] - krzywa.index[0]).days
    if "kapital_poczatkowy" in krzywa.attrs:
        dni += 1
    lat = dni / 365.25

    wyniki = {
        "kapitał początkowy [USD]": round(kapital_start, 2),
        "kapitał końcowy [USD]": round(kapital_koniec, 2),
        "zwrot całkowity [%]": round((kapital_koniec / kapital_start - 1) * 100, 2),
    }

    # Średnioroczna stopa zwrotu. Nie ma sensu, gdy kapitał spadł do zera -
    # z zera nie da się policzyć pierwiastka stopy wzrostu.
    if lat > 0 and kapital_koniec > 0:
        wyniki["CAGR [%]"] = round(
            ((kapital_koniec / kapital_start) ** (1 / lat) - 1) * 100, 2
        )
    else:
        wyniki["CAGR [%]"] = np.nan

    zwroty = zwroty_dzienne(krzywa)

    wyniki["Sharpe"] = round(wskaznik_sharpea(zwroty), 3)
    wyniki["Sortino"] = round(wskaznik_sortino(zwroty), 3)

    glebokosc, dni_pod_woda = maksymalne_obsuniecie(krzywa)
    wyniki["maks. obsunięcie [%]"] = round(glebokosc, 2)
    wyniki["najdłuższe obsunięcie [dni]"] = dni_pod_woda

    # Calmar: ile średniorocznego zysku przypada na jednostkę największego bólu.
    if glebokosc < 0 and not pd.isna(wyniki["CAGR [%]"]):
        wyniki["Calmar"] = round(wyniki["CAGR [%]"] / abs(glebokosc), 3)
    else:
        wyniki["Calmar"] = np.nan

    wyniki.update(metryki_transakcji(transakcje, interwal))
    if transakcje is not None and len(transakcje) and dni > 0:
        ekspozycja = (transakcje.wyjscie - transakcje.wejscie).dt.total_seconds().sum()
        wyniki["czas w rynku [%]"] = round(float(ekspozycja / (dni * 86400) * 100), 2)
        if {"wielkosc", "cena_wejscia", "cena_wyjscia"}.issubset(transakcje.columns):
            obrot = (transakcje.wielkosc * (transakcje.cena_wejscia + transakcje.cena_wyjscia)).sum()
            wyniki["zwrot na obrót [bp]"] = float(transakcje.zysk.sum() / obrot * 10000)

    return pd.Series(wyniki, name=nazwa or "wynik")


def porownaj(**podejscia):
    """Zestawia metryki kilku podejść w jedną tabelę do pracy.

    Wywołanie: porownaj(system=metryki_systemu, agent=metryki_agenta, ...)
    """
    return pd.DataFrame(podejscia)


# --- ocena istotności statystycznej --------------------------------------
#
# Ta część jest potrzebna, bo sama różnica w tabeli nic nie znaczy, dopóki nie
# wiadomo, czy da się ją odróżnić od przypadku. Przy kilkuset transakcjach
# i odchyleniu wyniku rzędu 1,2 R to wcale nie jest oczywiste - i zwykle
# okazuje się, że nie da się.

def przedzial_ufnosci(wyniki_w_R, poziom=0.95, powtorzen=20000, ziarno=0,
                     dlugosc_bloku=None):
    """Przedział ufności dla średniego wyniku transakcji, metodą bootstrap.

    Losujemy ze zwracaniem tyle transakcji, ile mamy, i liczymy średnią.
    Powtórzone dwadzieścia tysięcy razy daje rozkład tego, jak bardzo średnia
    mogłaby się różnić przy innym losowym przebiegu tych samych transakcji.

    Bootstrap zamiast testu t, bo rozkład wyników pojedynczej transakcji jest
    silnie dwumodalny (albo −1 R na stopie, albo +1,5 R na celu) i daleko mu
    do normalnego.

    Zwraca (dolna granica, górna granica).
    """
    wyniki = np.asarray(wyniki_w_R, dtype=float)
    if not 0 < poziom < 1 or powtorzen < 1 or not np.isfinite(wyniki).all():
        raise ValueError("Niepoprawne dane lub parametry bootstrapu")
    if len(wyniki) < 2:
        return (np.nan, np.nan)

    losowe = np.random.default_rng(ziarno)
    # Kołowy bootstrap blokowy zachowuje lokalną zależność kolejnych transakcji.
    # Blok 1 odtwarza IID. Partie ograniczają RAM niezależnie od liczby powtórzeń.
    n = len(wyniki)
    blok = max(1, int(np.ceil(n ** (1 / 3)))) if dlugosc_bloku is None else dlugosc_bloku
    if not isinstance(blok, int) or not 1 <= blok <= n:
        raise ValueError("Długość bloku musi należeć do [1, n]")
    srednie = np.empty(powtorzen)
    for od in range(0, powtorzen, 256):
        ile = min(256, powtorzen - od)
        starty = losowe.integers(0, n, size=(ile, int(np.ceil(n / blok))))
        indeksy = (starty[:, :, None] + np.arange(blok)) % n
        proby = wyniki[indeksy.reshape(ile, -1)[:, :n]]
        srednie[od:od + ile] = proby.mean(axis=1)

    margines = (1 - poziom) / 2 * 100
    return (float(np.percentile(srednie, margines)),
            float(np.percentile(srednie, 100 - margines)))


def wymagana_liczba_transakcji(efekt, odchylenie, poziom=0.95):
    """Ile transakcji trzeba, żeby przewagę tej wielkości dało się odróżnić od zera.

    Wzór wprost z definicji błędu standardowego: przedział ufności ma szerokość
    1,96 · odchylenie / √n, więc żeby nie obejmował zera, potrzeba

        n > (1,96 · odchylenie / efekt)²

    Liczba bywa otrzeźwiająca. Przy przewadze 0,05 R i odchyleniu 1,2 R wychodzi
    grubo ponad dwa tysiące transakcji - a system na interwale godzinowym zawiera
    ich kilkaset przez kilkanaście lat.
    """
    # Porównanie z dokładnym zerem nie wystarcza: przewaga rzędu 10^-9 nie jest
    # zerem, ale wzór daje z niej liczbę trzydziestocyfrową, która niczego nie
    # komunikuje. Poniżej jednej dziesięciotysięcznej R uznajemy, że przewagi
    # po prostu nie ma i żadna próba jej nie wykaże.
    if abs(efekt) < 1e-4:
        return np.inf

    if not 0 < poziom < 1 or odchylenie < 0:
        raise ValueError("Niepoprawny poziom ufności lub odchylenie")
    z = 1.96 if poziom == 0.95 else NormalDist().inv_cdf((1 + poziom) / 2)
    return float((z * odchylenie / abs(efekt)) ** 2)


def czy_przewaga_istotna(transakcje, poziom=0.95, ziarno=0):
    """Zwraca serię z oceną, czy przewaga systemu różni się istotnie od zera."""
    if transakcje is None or len(transakcje) < 2:
        return pd.Series({"liczba transakcji": 0 if transakcje is None else len(transakcje)})

    wyniki = transakcje["zysk_w_R"].to_numpy()
    srednia = float(wyniki.mean())
    odchylenie = float(wyniki.std(ddof=1))
    dol, gora = przedzial_ufnosci(wyniki, poziom, ziarno=ziarno)

    return pd.Series({
        "liczba transakcji": len(wyniki),
        "średni wynik [R]": round(srednia, 4),
        "odchylenie [R]": round(odchylenie, 4),
        "dolna granica [R]": round(dol, 4),
        "górna granica [R]": round(gora, 4),
        "istotna": bool(dol > 0 or gora < 0),
        "potrzeba transakcji": wymagana_liczba_transakcji(srednia, odchylenie, poziom),
        "długość bloku": max(1, int(np.ceil(len(wyniki) ** (1 / 3)))),
    })


def test_permutacyjny(wyniki_a, wyniki_b, powtorzen=20000, ziarno=0):
    """Czy dwa podejścia różnią się istotnie, czy tylko z przypadku.

    Mieszamy wyniki obu podejść do jednego worka, losowo dzielimy z powrotem
    na dwie grupy tej samej wielkości i patrzymy, jak często sama losowość daje
    różnicę tak dużą jak zaobserwowana. Jeśli często, to znaczy że różnica
    niczego nie dowodzi.

    Zwraca (zaobserwowana różnica średnich, poziom istotności p).
    """
    a = np.asarray(wyniki_a, dtype=float)
    b = np.asarray(wyniki_b, dtype=float)

    if len(a) < 2 or len(b) < 2:
        return (np.nan, np.nan)

    roznica = float(a.mean() - b.mean())

    razem = np.concatenate([a, b])
    losowe = np.random.default_rng(ziarno)

    ile_nie_gorzej = 0
    for _ in range(powtorzen):
        losowe.shuffle(razem)
        udawana = razem[:len(a)].mean() - razem[len(a):].mean()
        if abs(udawana) >= abs(roznica):
            ile_nie_gorzej += 1

    return roznica, (ile_nie_gorzej + 1) / (powtorzen + 1)


def zdeflowany_sharpe(zwroty, sharpe_prob, liczba_prob=None):
    """DSR wg Bailey/Lopez de Prado (2014), wzory 3 i 4.

    Wszystkie Sharpe'y muszą być NIEannualizowane, w tej samej częstotliwości.
    N to założona liczba niezależnych prób; skorelowane warianty nie pozwalają
    utożsamić tego przybliżenia z dowodem istotności. Raport podaje analizę
    wrażliwości N oraz dolną granicę liczby wykonanych prób.
    """
    r = np.asarray(zwroty, dtype=float)
    proby = np.asarray(sharpe_prob, dtype=float)
    n = len(proby) if liczba_prob is None else liczba_prob
    if (not isinstance(n, int) or n < 1 or not np.isfinite(r).all()
            or not np.isfinite(proby).all()):
        raise ValueError("Niepoprawne dane DSR")
    if len(r) < 3 or np.std(r, ddof=1) < PROG_ZEROWEJ_ZMIENNOSCI:
        return np.nan
    if n > 1 and len(proby) < 2:
        raise ValueError("Wariancja Sharpe'ów wymaga co najmniej dwóch prób")
    sr = float(r.mean() / r.std(ddof=1))
    sigma = r.std(ddof=0)
    stand = (r - r.mean()) / sigma
    skosnosc = float(np.mean(stand ** 3))
    kurtoza = float(np.mean(stand ** 4))  # Pearson (normalny = 3), nie excess
    normalny = NormalDist()
    prog = 0.0
    if n > 1:
        euler = 0.5772156649015329
        prog = float(np.std(proby, ddof=1)) * (
            (1 - euler) * normalny.inv_cdf(1 - 1 / n)
            + euler * normalny.inv_cdf(1 - 1 / (n * np.e)))
    wariancja = 1 - skosnosc * sr + (kurtoza - 1) * sr ** 2 / 4
    if wariancja <= 0:
        return np.nan
    return normalny.cdf((sr - prog) * np.sqrt(len(r) - 1) / np.sqrt(wariancja))


def porownanie_sparowane(krzywa_a, krzywa_b, powtorzen=20000, ziarno=0, dlugosc_bloku=10):
    """Blokowy przedział różnicy dziennych zwrotów na wspólnych datach.

    Strategie działają na tym samym rynku, więc ich niezależne transakcje
    nie spełniają założeń prostego testu permutacyjnego. Sparowanie po dniu
    zachowuje wspólne szoki, a bloki lokalną zależność czasową.
    """
    if not krzywa_a.index.equals(krzywa_b.index):
        raise ValueError("Porównywane krzywe muszą mieć te same daty")
    a, b = zwroty_dzienne(krzywa_a), zwroty_dzienne(krzywa_b)
    roznica = a - b
    if roznica.isna().any():
        raise ValueError("Nieporównywalne kapitały początkowe")
    dol, gora = przedzial_ufnosci(roznica, powtorzen=powtorzen, ziarno=ziarno,
                                dlugosc_bloku=min(dlugosc_bloku, len(roznica)))
    return {"średnia różnica dzienna [bp]": float(roznica.mean() * 10000),
            "dolna granica [bp]": dol * 10000, "górna granica [bp]": gora * 10000,
            "dni": len(roznica), "istotna": bool(dol > 0 or gora < 0)}
