"""
Preuzimanje F1 podataka sa OpenF1 API-ja (https://openf1.org) u CSV fajlove.

Koristi samo standardnu Python biblioteku (nema potrebe za pip install).

Pokreće se iz glavnog foldera projekta (podaci idu u data/ tog foldera).

Struktura izlaza:
    data/
      sessions.csv                      spisak svih preuzetih trka
      2024/14_Spa_Francorchamps/
        laps.csv  stints.csv  race_control.csv  drivers.csv
        car_data/1.csv  car_data/16.csv ...   (samo uz --telemetry)

Primeri:
    # podaci korišćeni u projektu: 4 staze iz 2024, telemetrija za sve vozače
    # (Francorchamps umesto Spa, jer "Spa" hvata i "Spain")
    python scripts/download_data.py --years 2024 --races Bahrain Monaco Francorchamps Monza --telemetry

    # telemetrija samo za izabrane vozače (broj vozača, npr. 1 = Verstappen)
    python scripts/download_data.py --years 2024 --races Monza --telemetry --drivers 1 16

Već preuzeti fajlovi se preskaču, pa se skripta može prekinuti i ponovo pokrenuti.
"""

import argparse
import csv
import io
import re
import unicodedata
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.openf1.org/v1"
BASIC_ENDPOINTS = ["laps", "stints", "race_control", "drivers"]
PAUSE = 0.6        # pauza između zahteva [s], da se ne pređe ograničenje API-ja
MAX_RETRIES = 6


def fetch_csv(endpoint, **params):
    """Vraća CSV tekst za dati endpoint ili None ako nema podataka."""
    params["csv"] = "true"
    url = f"{API}/{endpoint}?{urllib.parse.urlencode(params)}"
    for attempt in range(MAX_RETRIES):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                text = r.read().decode("utf-8")
            time.sleep(PAUSE)
            if not text.strip() or text.lstrip().startswith("{"):
                return None  # {"detail":"No results found."}
            return text
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code in (429, 500, 502, 503, 504):
                wait = 2 ** attempt * 2
                print(f"    HTTP {e.code}, ponovni pokušaj za {wait}s ...")
                time.sleep(wait)
                continue
            raise
        except (urllib.error.URLError, TimeoutError) as e:
            wait = 2 ** attempt * 2
            print(f"    greška mreže ({e}), ponovni pokušaj za {wait}s ...")
            time.sleep(wait)
    raise RuntimeError(f"Neuspešno preuzimanje: {url}")


def save(text, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)  # fajl se pojavi tek kad je ceo upisan


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")


def main():
    ap = argparse.ArgumentParser(description="Preuzimanje F1 podataka (OpenF1) u CSV.")
    ap.add_argument("--years", nargs="+", type=int, required=True, help="sezone, npr. 2023 2024")
    ap.add_argument("--races", nargs="*", default=None,
                    help="filtrira trke po nazivu zemlje/lokacije/staze (npr. Bahrain Monza)")
    ap.add_argument("--telemetry", action="store_true", help="preuzmi i car_data (telemetriju)")
    ap.add_argument("--drivers", nargs="*", type=int, default=None,
                    help="brojevi vozača za telemetriju (podrazumevano: svi)")
    ap.add_argument("--sprint", action="store_true", help="uključi i sprint trke")
    ap.add_argument("--out", default="data", help="izlazni folder (podrazumevano: data)")
    args = ap.parse_args()

    out = Path(args.out)
    index_rows = []

    for year in args.years:
        print(f"== Sezona {year}")
        sessions = list(csv.DictReader(io.StringIO(fetch_csv("sessions", year=year, session_type="Race") or "")))
        if not args.sprint:
            sessions = [s for s in sessions if s["session_name"] == "Race"]
        sessions = [s for s in sessions if s.get("is_cancelled", "False") != "True"]
        sessions.sort(key=lambda s: s["date_start"])

        # redni broj runde po vikendu (meeting), isti sa i bez sprint trka
        rounds = {m: i for i, m in enumerate(dict.fromkeys(s["meeting_key"] for s in sessions), start=1)}

        for s in sessions:
            rnd = rounds[s["meeting_key"]]
            name = f"{s['country_name']} {s['location']} {s['circuit_short_name']}"
            if args.races and not any(r.lower() in name.lower() for r in args.races):
                continue
            # ime foldera po gradu/stazi (zemlja nije jedinstvena: SAD ima 3 trke, Italija 2)
            label = s["location"].replace("Miami Gardens", "Miami")
            if s["session_name"] != "Race":
                label += "_Sprint"
            folder = out / str(year) / f"{rnd:02d}_{slug(label)}"
            key = s["session_key"]
            print(f"-- {year} #{rnd:02d} {label} (session_key={key})")

            for ep in BASIC_ENDPOINTS:
                path = folder / f"{ep}.csv"
                if path.exists():
                    continue
                text = fetch_csv(ep, session_key=key)
                if text:
                    save(text, path)
                    print(f"    {ep:13s} {text.count(chr(10)):>7d} redova")
                else:
                    print(f"    {ep:13s} nema podataka")

            if args.telemetry:
                drivers_file = folder / "drivers.csv"
                if args.drivers:
                    numbers = args.drivers
                elif drivers_file.exists():
                    with open(drivers_file, encoding="utf-8") as f:
                        numbers = sorted({int(r["driver_number"]) for r in csv.DictReader(f)})
                else:
                    numbers = []
                for d in numbers:
                    path = folder / "car_data" / f"{d}.csv"
                    if path.exists():
                        continue
                    text = fetch_csv("car_data", session_key=key, driver_number=d)
                    if text:
                        save(text, path)
                        print(f"    car_data #{d:<4d} {text.count(chr(10)):>7d} redova")
                    else:
                        print(f"    car_data #{d:<4d} nema podataka")

            index_rows.append({"year": year, "round": rnd, "folder": folder.as_posix(), **s})

    if index_rows:
        idx = out / "sessions.csv"
        old = []
        if idx.exists():
            with open(idx, encoding="utf-8") as f:
                old = [r for r in csv.DictReader(f)
                       if r["session_key"] not in {str(r2["session_key"]) for r2 in index_rows}]
        rows = old + index_rows
        fields = list(dict.fromkeys(k for r in rows for k in r))
        out.mkdir(parents=True, exist_ok=True)
        with open(idx, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)
        print(f"Gotovo. Spisak trka: {idx}")
    else:
        print("Nijedna trka nije pronađena za zadate filtere.", file=sys.stderr)


if __name__ == "__main__":
    main()
