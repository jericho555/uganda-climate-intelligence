"""Fetch the missing physical layers used by the stratified benchmark:

  * ERA5 hourly soil moisture (0-1 cm and 10-40 cm) aggregated to daily means,
    plus ERA5 hourly total runoff aggregated to daily sums.
  * GloFAS river discharge (daily) from the Open-Meteo Flood API.

Both are joined onto data/era5_daily.csv on (location, date). ERA5-Land is not
used because its daily endpoint does not expose soil moisture; ERA5 hourly is
chunked by year to stay within the free-tier request payload limits.
"""
import sys
import time
import json
import ssl
import urllib.parse
import urllib.request
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C

CTX = ssl.create_default_context()
ERA5 = "https://archive-api.open-meteo.com/v1/era5"
FLOOD = "https://flood-api.open-meteo.com/v1/flood"

# Only 0-1 cm soil moisture is served by the ERA5 archive over Uganda; the 10-40 cm
# and deeper layers plus the runoff variable return all-NaN there (verified by probe),
# so we drop them and rely on surface SM + GloFAS discharge as the physical signal.
SM_VARS = ["soil_moisture_0_to_1cm"]
OUT = C.DATA / "physical_layers.csv"
CHUNK_YEARS = 2   # hourly payloads for 2 years per request


def _get(url, tries=10, sleep=8):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "Mozilla/5.0 (research pipeline)"})
            with urllib.request.urlopen(req, timeout=240, context=CTX) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 429 or 500 <= e.code < 600:
                wait = min(sleep * (i + 1), 60)
                print(f"    [{e.code}] backing off {wait}s ...")
                time.sleep(wait)
                continue
            raise
        except Exception as e:
            last = e
            time.sleep(min(sleep * (i + 1), 30))
    raise RuntimeError(f"fetch failed after {tries} tries: {last!r}")


def fetch_era5_hourly(name, lat, lon, start, end):
    params = {
        "latitude": lat, "longitude": lon,
        "start_date": start, "end_date": end,
        "hourly": ",".join(SM_VARS),
        "timezone": C.TIMEZONE,
    }
    data = _get(ERA5 + "?" + urllib.parse.urlencode(params))
    h = pd.DataFrame(data["hourly"])
    h["time"] = pd.to_datetime(h["time"])
    h = h.rename(columns={"soil_moisture_0_to_1cm": "sm_surface"})
    for c in ("sm_surface",):
        if c in h.columns:
            h[c] = pd.to_numeric(h[c], errors="coerce")
    h["date"] = h["time"].dt.date
    agg = h.groupby("date").agg(
        sm_surface=("sm_surface", "mean"),
    ).reset_index()
    agg["date"] = pd.to_datetime(agg["date"])
    agg.insert(0, "location", name)
    return agg


def fetch_glofas(name, lat, lon, start, end):
    params = {
        "latitude": lat, "longitude": lon,
        "start_date": start, "end_date": end,
        "daily": "river_discharge",
        "timezone": C.TIMEZONE,
    }
    data = _get(FLOOD + "?" + urllib.parse.urlencode(params))
    d = pd.DataFrame(data["daily"]).rename(columns={"time": "date"})
    d["date"] = pd.to_datetime(d["date"])
    d["river_discharge"] = pd.to_numeric(d["river_discharge"], errors="coerce")
    d = d.rename(columns={"river_discharge": "discharge"})
    d.insert(0, "location", name)
    return d


def main():
    existing = pd.read_csv(OUT, parse_dates=["date"]) if OUT.exists() else None
    have = set()
    if existing is not None:
        have = {(r.location, r.date.year) for r in existing.itertuples()}

    frames = [existing] if existing is not None else []
    for i, (region, name, lat, lon, elev) in enumerate(C.LOCATIONS):
        for yr in range(2008, 2026):
            if (name, yr) in have:
                continue
            start = f"{yr}-01-01"
            end = f"{yr}-12-31"
            print(f"[{i+1}/19] {name} {yr}: ERA5 hourly SM+runoff ...", flush=True)
            try:
                a = fetch_era5_hourly(name, lat, lon, start, end)
                print(f"   -> {len(a)} ERA5 daily rows")
            except Exception as e:
                print(f"   !! ERA5 failed: {e!r}")
                a = None
            time.sleep(3)
            print(f"[{i+1}/19] {name} {yr}: GloFAS discharge ...", flush=True)
            try:
                b = fetch_glofas(name, lat, lon, start, end)
                print(f"   -> {len(b)} GloFAS daily rows")
            except Exception as e:
                print(f"   !! GloFAS failed: {e!r}")
                b = None
            time.sleep(3)
            if a is not None and b is not None:
                merged = a.merge(b, on=["location", "date"], how="outer")
            else:
                merged = a if a is not None else b
            if merged is not None:
                frames.append(merged)
                if len(frames) % 3 == 0:
                    pd.concat(frames, ignore_index=True).sort_values(
                        ["location", "date"]).to_csv(OUT, index=False)
                    print(f"   [checkpointed]")

    if frames:
        full = pd.concat(frames, ignore_index=True).drop_duplicates(
            ["location", "date"]).sort_values(["location", "date"]).reset_index(drop=True)
        full.to_csv(OUT, index=False)
        print(f"\nWrote {OUT.name}: {len(full)} rows, "
              f"{full.location.nunique()} locations, "
              f"{full.date.min().date()} to {full.date.max().date()}")


if __name__ == "__main__":
    main()
