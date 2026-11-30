"""Operational (live) refresh of the Sentinel-1 backscatter feed.

Why this exists
---------------
The manuscript's 240-cell benchmark is built on the *frozen* research artefact
``data/radar_layers.csv``, whose window is capped by ``config.END_DATE``
(2025-12-31). That file must stay byte-stable so the published numbers and the
release gate (``verify_release``) never drift. But an operational service needs a
*current* all-weather land-surface radar view, not one frozen at the paper's
evaluation window.

This module therefore maintains a **separate live series** --
``data/radar_layers_live.csv`` plus a freshness manifest
``data/radar_live_status.json`` -- that extends to the most recent month for which
Sentinel-1 has scenes, WITHOUT touching the frozen artefact. It is the "scheduled
refresh" layer: run it monthly and the operational feed stays current while the
paper stays reproducible.

How it works
------------
  * Reuses ``fetch_radar``'s Statistics-API request, VV evalscript and OAuth token
    handling, so there is exactly one code path that talks to Copernicus.
  * Cache-first and resumable: completed site-years are read from
    ``data/raw/s1_stats/*.json``; only the in-progress year(s) in the refresh
    window are (optionally) force-refetched. A monthly scheduled job re-bills
    ~19 calls (one per site), not the full 209.
  * Deterministic output: the live CSV and the manifest are rebuilt from the whole
    cache set every run, so the artefact is idempotent.

Usage
-----
  python src/refresh_radar.py                 # refresh current + previous month
  python src/refresh_radar.py --months 3      # widen the refresh window
  python src/refresh_radar.py --no-force      # never re-bill (rebuild from cache)
  python src/refresh_radar.py --dry-run       # report staleness, no network

Scheduling
----------
Windows (the author's shell) -- run on the 5th of every month (5-day gap lets
Sentinel-1's ~12-day revisit fill the new month):

  schtasks /Create /SC MONTHLY /D 5 /TN "UCASI radar refresh" ^
    /TR "cmd /c cd /d <ROOT> && python src\refresh_radar.py > logs\radar_refresh.log 2>&1"

Linux / cron:

  0 6 5 * *  cd <ROOT> && python src/refresh_radar.py >> logs/radar_refresh.log 2>&1
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C                                          # noqa: E402
import fetch_radar as FR                                    # noqa: E402

LIVE = C.DATA / "radar_layers_live.csv"
STATUS = C.DATA / "radar_live_status.json"
# Sentinel-1's constellation revisit is ~12 days; a month is only reliably
# complete a couple of weeks after it ends, so "months available" is lagged.
S1_REPORT_LAG_DAYS = 21


def _sites() -> list[tuple[str, float, float]]:
    """(name, lat, lon) for every centroid, matching fetch_radar's ordering."""
    return [(name, lat, lon) for (_reg, name, lat, lon, *_x) in C.LOCATIONS]


def _cache_key(name: str, yr: int) -> Path:
    return FR.CACHE / f"{name.replace(' ', '_')}_{yr}.json"


def _months_window(n_back: int, today: pd.Timestamp) -> list[tuple[int, int]]:
    """[(year, month)] for the current month and the ``n_back``-1 months before it."""
    out, y, m = [], today.year, today.month
    for _ in range(max(1, n_back)):
        out.append((y, m))
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    return sorted(set(out))


def _read_all_cache(sites) -> list[dict]:
    """Assemble every cached site-month (no network)."""
    by_key = {n.replace(" ", "_"): n for (n, _la, _lo) in sites}
    rows = []
    for f in FR.CACHE.glob("*.json"):
        nm, _, ys = f.stem.rpartition("_")
        if not ys.isdigit():
            continue
        yr = int(ys)
        try:
            monthly = json.loads(f.read_text())
        except Exception:  # noqa
            continue
        name = by_key.get(nm, nm)
        for mk, v in monthly.items():
            try:
                val = float(v)
            except Exception:  # noqa
                continue
            rows.append({"location": name, "year": yr, "month": int(mk),
                         "sigma0_vv": round(val, 6),
                         "sigma0_vv_db": round(FR._db(val), 4)})
    return rows


def _build_frame(rows) -> pd.DataFrame:
    df = (pd.DataFrame(rows)
          .sort_values(["location", "year", "month"])
          .drop_duplicates(["location", "year", "month"], keep="last")
          .reset_index(drop=True))
    return df


def _report(df: pd.DataFrame, today: pd.Timestamp, note: str = "") -> dict:
    """Print a freshness summary and return the manifest dict."""
    if df.empty:
        print("no radar rows available in cache")
        return {"as_of": None, "rows": 0, "locations": 0}

    latest_year = int(df["year"].max())
    latest_month = int(df[df["year"] == latest_year]["month"].max())
    as_of = pd.Timestamp(year=latest_year, month=latest_month, day=1)
    as_of_end = as_of + pd.offsets.MonthEnd(0)
    stale_days = int((today.normalize() - as_of_end).days)
    stale_months = (today.year - latest_year) * 12 + (today.month - latest_month)

    per_site = {}
    for name, g in df.groupby("location"):
        ly = int(g["year"].max())
        lm = int(g[g["year"] == ly]["month"].max())
        v = g[(g["year"] == ly) & (g["month"] == lm)]
        per_site[name] = {"as_of": f"{ly:04d}-{lm:02d}",
                          "sigma0_vv_db": round(float(v["sigma0_vv_db"].iloc[0]), 3)
                          if len(v) else None}

    expected_lag = (today.normalize() - pd.Timedelta(days=S1_REPORT_LAG_DAYS))
    expected_year, expected_month = expected_lag.year, expected_lag.month
    is_behind = (latest_year, latest_month) < (expected_year, expected_month)

    manifest = {
        "generated_at": today.strftime("%Y-%m-%dT%H:%M:%S"),
        "as_of_year": latest_year,
        "as_of_month": latest_month,
        "as_of_label": f"{latest_year:04d}-{latest_month:02d}",
        "stale_days": stale_days,
        "stale_months": stale_months,
        "behind_expected": bool(is_behind),
        "expected_as_of_label": f"{expected_year:04d}-{expected_month:02d}",
        "locations": int(df["location"].nunique()),
        "rows": int(len(df)),
        "span": f"{int(df['year'].min())}-{int(df['year'].max())}",
        "distinct_sigma0_vv_db": int(df["sigma0_vv_db"].nunique()),
        "per_site_latest": per_site,
        "live_csv": str(LIVE.relative_to(C.ROOT)),
    }
    if note:
        manifest["note"] = note

    print("=" * 72)
    print("Sentinel-1 live radar feed -- status")
    print("=" * 72)
    if note:
        print(f"[{note}]")
    print(f"  as of       : {manifest['as_of_label']}  "
          f"({stale_days}d / {stale_months}mo old; expected {manifest['expected_as_of_label']}"
          f"{'  <-- BEHIND' if is_behind else '  <- current'})")
    print(f"  coverage    : {manifest['locations']} locations, {manifest['rows']} site-months, "
          f"span {manifest['span']}")
    print(f"  distinct dB : {manifest['distinct_sigma0_vv_db']}")
    print("  per-site latest month:")
    for name in sorted(per_site):
        d = per_site[name]
        print(f"    {name:<12s} {d['as_of']}   sigma0 VV = {d['sigma0_vv_db']} dB")
    return manifest


def refresh(months_back: int = 2, force: bool = True, dry: bool = False,
            today: pd.Timestamp | None = None) -> dict:
    """Refresh the live feed and write ``radar_layers_live.csv`` + manifest.

    Parameters
    ----------
    months_back : number of trailing months (incl. current) to (re)fetch.
    force       : if True, discard and re-fetch the in-window cached site-years
                  so new scenes acquired since the last run are picked up.
    dry         : if True, do not touch the network -- report from cache only.
    """
    today = today or pd.Timestamp(datetime.now())
    sites = _sites()
    win = _months_window(months_back, today)
    win_years = sorted({y for (y, _m) in win})

    if dry:
        df = _build_frame(_read_all_cache(sites))
        return _report(df, today, note="DRY RUN -- cache only, no network")

    if force:
        for (name, _la, _lo) in sites:
            for yr in win_years:
                _cache_key(name, yr).unlink(missing_ok=True)

    print(f"refresh window: {win}  (force-refetch={force})")
    failed = []
    for (name, lat, lon) in sites:
        for yr in win_years:
            try:
                FR._stats_site_year(name, lat, lon, yr)
            except Exception as e:  # noqa
                failed.append((name, yr))
                print(f"  !! {name} {yr}: {e}")

    df = _build_frame(_read_all_cache(sites))
    if not df.empty:
        df.to_csv(LIVE, index=False)
        print(f"wrote {LIVE.relative_to(C.ROOT)}: {len(df)} rows, "
              f"{df['location'].nunique()} locations, span "
              f"{df['year'].min()}-{df['year'].max()}")
    manifest = _report(df, today, note="LIVE REFRESH")
    if failed:
        manifest["failed_site_years"] = [[n, y] for (n, y) in failed]
        print(f"  failed site-years: {len(failed)} -> {failed[:8]}")
    STATUS.write_text(json.dumps(manifest, indent=2))
    print(f"wrote {STATUS.relative_to(C.ROOT)}")
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser(description="Refresh the live Sentinel-1 radar feed.")
    ap.add_argument("--months", type=int, default=2,
                    help="trailing months (incl. current) to (re)fetch [default 2]")
    ap.add_argument("--no-force", dest="force", action="store_false",
                    help="do not re-bill in-window site-years; rebuild from cache only")
    ap.add_argument("--dry-run", action="store_true",
                    help="report staleness from cache, no network calls")
    args = ap.parse_args()
    refresh(months_back=args.months, force=args.force, dry=args.dry_run)


if __name__ == "__main__":
    main()
