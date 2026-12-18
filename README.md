# Analiza i predikcija telemetrije bolida Formule 1

Projekat iz predmeta NANS (SV8-2025). Predlog projekta je u fajlu
`Analiza i predikcija telemetrije bolida Formule 1 – SV8-2025.pdf`.

## Podaci

Podaci dolaze sa [OpenF1 API-ja](https://openf1.org) i **nisu u repozitorijumu** (oko 170 MB).
Preuzimaju se skriptom (koristi samo standardnu Python biblioteku):

```bash
python scripts/download_data.py --years 2024 --races Bahrain Monaco Francorchamps Monza --telemetry
```

Već preuzeti fajlovi se preskaču, pa se skripta može prekinuti i ponovo pokrenuti.

Struktura:

```
data/
  sessions.csv                       spisak preuzetih trka
  2024/<RR>_<Staza>/
    laps.csv  stints.csv  race_control.csv  drivers.csv
    car_data/<broj_vozaca>.csv       telemetrija
```

## Podešavanje okruženja

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Struktura repozitorijuma

```
scripts/download_data.py   preuzimanje podataka
data/                      podaci (lokalno, nisu u git-u)
```
