"""Inwentaryzacja danych i zapis parametrów potrzebnych do opisu badań."""

import json

import pandas as pd

from .artefakty import hash_pliku, zapisz_json, wczytaj_model
from .config import DATA_RAW, DATA_PROCESSED, RESULTS
from .data import raport_jakosci, wytnij_okres


def main():
    katalog = RESULTS / "raport" / "dane"
    katalog.mkdir(parents=True, exist_ok=True)
    zestawienie = []
    for instrument in ("xauusd", "xagusd", "brent"):
        m5 = pd.read_parquet(DATA_PROCESSED / f"{instrument}_m5.parquet")
        raport_jakosci(m5).to_csv(katalog / f"jakosc_{instrument}.csv")
        for okres, od, do in [("calosc", None, None),
                              ("podstawowy", "2021-07-01", "2026-09-01"),
                              ("uczenie", None, "2025-01-01"),
                              ("walidacja", "2025-01-01", "2026-01-01"),
                              ("rekonstrukcja", "2026-01-01", "2026-09-01")]:
            df = wytnij_okres(m5, od, do)
            spread_bp = (df.ask_close - df.bid_close) / df.close * 10000
            zestawienie.append({"instrument": instrument, "okres": okres, "M5": len(df),
                "od_UTC": df.index[0], "do_UTC_wlacznie": df.index[-1],
                "spread_USD_mediana": df.spread.median(), "spread_USD_q95": df.spread.quantile(.95),
                "spread_bp_mediana": spread_bp.median(), "spread_bp_q95": spread_bp.quantile(.95),
                "close_od": df.close.iloc[0], "close_do": df.close.iloc[-1]})
        h1 = pd.read_parquet(DATA_PROCESSED / f"{instrument}_h1.parquet")
        zapisz_json(katalog / f"agregacja_{instrument}.json", {
            "H1": len(h1), "niepelne_H1": int((h1.liczba_m5 < 12).sum()),
            "brak_nominalnego_open_H1": int((~h1.otwarcie_dostepne).sum()),
            "wykluczone_M5": m5.attrs.get("wykluczone_ujemny_spread", [])})
    pd.DataFrame(zestawienie).to_csv(katalog / "zakresy_i_spready.csv", index=False)
    zapisz_json(katalog / "pliki_danych_sha256.json", {
        "surowe": {str(p.relative_to(DATA_RAW)): hash_pliku(p) for p in sorted(DATA_RAW.rglob("*.parquet"))},
        "przetworzone": {p.name: hash_pliku(p) for p in sorted(DATA_PROCESSED.glob("*.parquet"))}})
    model, _, _ = wczytaj_model(RESULTS / "badania" / "finalny_prosta_0" / "last_model.zip")
    parametry = {k: getattr(model, k) for k in ("learning_rate", "n_steps", "batch_size", "n_epochs",
        "gamma", "gae_lambda", "ent_coef", "vf_coef", "max_grad_norm", "normalize_advantage", "target_kl")}
    parametry.update({"clip_range": model.clip_range(1), "policy": str(model.policy),
                      "device": str(model.device), "observation_space": str(model.observation_space),
                      "action_space": str(model.action_space)})
    zapisz_json(katalog / "hiperparametry_ppo.json", parametry)
    print(pd.DataFrame(zestawienie).to_string(index=False))


if __name__ == "__main__":
    main()
