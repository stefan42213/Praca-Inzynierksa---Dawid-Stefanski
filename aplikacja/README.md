# Symulator modeli na złocie

Statyczna strona: `index.html` czyta `dane.json` leżący obok. Nie potrzebuje
serwera aplikacji ani bazy danych, więc wystarczy wrzucić cały folder na
dowolny hosting plików.

## Odświeżenie danych

```bash
.venv/bin/python -m src.gold.aplikacja_modeli                 # dociąga świeże świece z Dukascopy
.venv/bin/python -m src.gold.aplikacja_modeli --bez-dociagania
```

Skrypt nadpisuje `aplikacja/dane.json` i przerywa, jeśli transakcje któregoś
modelu nie dają tego samego wyniku co `raport/wszystkie_przebiegi.csv`.

## Podgląd na komputerze

Przeglądarka nie wczyta `dane.json` z `file://`, więc trzeba lokalnego serwera:

```bash
cd aplikacja && python3 -m http.server 8000
# http://localhost:8000
```

## Hosting

Wystarczą dwa pliki: `index.html` i `dane.json`.

- **Netlify Drop**: przeciągnij folder `aplikacja` na https://app.netlify.com/drop.
- **Cloudflare Pages**: Workers & Pages → Create → Pages → Upload assets → folder `aplikacja`.
- **GitHub Pages**: wrzuć oba pliki do repozytorium (np. do katalogu `docs/`)
  i włącz Pages w ustawieniach repozytorium.

Serwery tych usług same kompresują `dane.json` (3,6 MB → ok. 1,2 MB w gzip).
Biblioteka wykresów (lightweight-charts 4.1.3) ładuje się z unpkg.com.
