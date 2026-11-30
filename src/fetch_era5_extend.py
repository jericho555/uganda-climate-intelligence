"""Targeted fetch: appends 2024-2025 ERA5 data to existing era5_daily.csv.
Only fetches the missing years to avoid re-downloading 2008-2023.
"""
import sys
import time
import json
import urllib.parse
import urllib.request
import ssl
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C

CTX = ssl.create_default_context()
BASE = "https://archive-api.open-meteo.com/v1/era5"

def _get(url, tries=10, sleep=8):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (research pipeline)"})
            with urllib.request.urlopen(req, timeout=180, context=CTX) as r:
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


def fetch_location(name, lat, lon, region, elev, start, end):
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": start,
        "end_date": end,
        "daily": ",".join(C.DAILY_VARS),
        "timezone": C.TIMEZONE,
    }
    url = BASE + "?" + urllib.parse.urlencode(params)
    data = _get(url)
    daily = data["daily"]
    df = pd.DataFrame(daily)
    df = df.rename(columns={"time": "date"})
    df["date"] = pd.to_datetime(df["date"])
    for c in C.DAILY_VARS:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    df.insert(0, "location", name)
    df.insert(1, "region", region)
    df["lat"] = lat
    df["lon"] = lon
    df["elevation_m"] = elev
    return df


def main():
    # Load existing data
    existing = pd.read_csv(C.DATA / "era5_daily.csv", parse_dates=["date"])
    max_date = existing["date"].max()
    print(f"Existing data ends at: {max_date.date()}")
    print(f"Existing rows: {len(existing)}")

    if max_date >= pd.Timestamp("2025-12-31"):
        print("Data already covers through 2025. Nothing to fetch.")
        return

    # Fetch 2024-01-01 to 2025-12-31
    start = "2024-01-01"
    end = "2025-12-31"
    print(f"\nFetching {start} to {end} for all 19 locations...")

    new_frames = []
    for i, (region, name, lat, lon, elev) in enumerate(C.LOCATIONS):
        print(f"  [{i+1}/19] {name} ({region})...", end=" ")
        try:
            df = fetch_location(name, lat, lon, region, elev, start, end)
            print(f"{len(df)} rows")
            new_frames.append(df)
        except Exception as e:
            print(f"FAILED: {e!r}")
        time.sleep(5)  # polite delay between locations

    if new_frames:
        new_data = pd.concat(new_frames, ignore_index=True)
        combined = pd.concat([existing, new_data], ignore_index=True)
        combined = combined.sort_values(["location", "date"]).reset_index(drop=True)
        combined.to_csv(C.DATA / "era5_daily.csv", index=False)
        print(f"\nCombined: {len(combined)} rows, {combined.date.min().date()} to {combined.date.max().date()}")
        print(f"New rows added: {len(new_data)}")
    else:
        print("\nNo new data fetched.")


if __name__ == "__main__":
    main()
