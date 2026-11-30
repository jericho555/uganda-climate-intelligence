"""Fetch the convective-instability layers the daily ERA5 archive lacks.

The Open-Meteo ERA5 archive returns all-NaN for CAPE over Uganda (verified by
probe), so the instability dimension of the panel was previously missing. This
script pulls it straight from the Copernicus Climate Data Store (CDS) instead:

  * ERA5 ``cape``  -- convective available potential energy (J/kg), the amount of
    energy available to updrafts, i.e. how primed the atmosphere is for deep,
    heavy convection on a given day.
  * ERA5 ``tcwv``  -- total column water vapour (kg/m^2), the moisture reservoir
    available to rain out.

Both are hourly instantaneous fields on the 0.25 deg regular grid. We request one
full year at a time over a box that comfortably covers every district centroid,
cache the raw NetCDF under data/raw/, then for each district take the nearest
grid point and aggregate the hours to a daily mean (and, for CAPE, a daily max --
the peak that actually matters for a convective event). The result is written to
``data/instability_layers.csv`` as (location, date, cape, cape_max, tcwv) and is
joined onto the panel by ``src/preprocess_enriched.py`` exactly like the physical
and MJO layers.

Requires ``cdsapi`` and a valid ~/.cdsapirc (or %USERPROFILE%/.cdsapirc on Windows)
with the ERA5 CC-BY licence accepted on the account.
"""
import sys
import time
import pathlib
import numpy as np
import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config as C

OUT = C.DATA / "instability_layers.csv"
RAW = C.DATA / "raw"
RAW.mkdir(parents=True, exist_ok=True)

# Box that spans every Uganda district centroid (Arua N, Kabale S, Kasese W,
# Mbale/Tororo E) with a small margin, on the default 0.25 deg ERA5 grid.
AREA = "3.6/29.4/-1.5/34.6"          # North/West/South/East
DATASET = "reanalysis-era5-single-levels"
VARS = ["convective_available_potential_energy", "total_column_water_vapour"]
YEARS = range(2008, 2026)
MONTHS = [f"{m:02d}" for m in range(1, 13)]


def _retrieve_month(client, yr, mm, nc_path, tries=6):
    """Submit one monthly hourly request; retry on transient 429/5xx/errors.

    One full-year request was throttled to >13 min in the CDS queue (verified),
    while a monthly slice returns in seconds, so we fetch month by month and
    cache each NetCDF -- resumable and resilient to the queue.
    """
    req = {
        "product_type": "reanalysis",
        "variable": VARS,
        "year": str(yr),
        "month": mm,
        "day": [f"{d:02d}" for d in range(1, 32)],
        # Six synoptic hours instead of 24: over Uganda (UTC+3) CAPE peaks in the
        # 12-18z afternoon, which 12/15/18z bracket, while 00/06/21z anchor the
        # daily minimum -- a faithful daily mean/peak at ~1/4 the payload.
        "time": ["00:00", "06:00", "12:00", "15:00", "18:00", "21:00"],
        "format": "netcdf",
        "area": AREA,
    }
    last = None
    for i in range(tries):
        try:
            client.retrieve(DATASET, req, str(nc_path))
            return
        except Exception as e:                       # noqa: BLE001
            last = e
            wait = min(20 * (i + 1), 180)
            print(f"    [{yr}-{mm}] attempt {i+1} failed: {e!r}; retry in {wait}s", flush=True)
            time.sleep(wait)
    raise RuntimeError(f"retrieve failed for {yr}-{mm}: {last!r}")



def _extract_nc(nc_path):
    """Nearest-grid-point daily aggregation for every configured location."""
    import xarray as xr
    ds = xr.open_dataset(nc_path)
    da_cape = ds["cape"] if "cape" in ds else ds["convective_available_potential_energy"]
    da_tcw = ds["tcwv"] if "tcwv" in ds else ds["total_column_water_vapour"]
    rows = []
    for _, name, lat, lon, _elev in C.LOCATIONS:
        sc = da_cape.sel(latitude=lat, longitude=lon, method="nearest")
        st = da_tcw.sel(latitude=lat, longitude=lon, method="nearest")
        df = pd.DataFrame({
            "time": np.asarray(sc["valid_time"], dtype="datetime64[ns]"),
            "cape": np.asarray(sc).astype(float),
            "tcwv": np.asarray(st).astype(float),
        })
        df["date"] = df["time"].dt.floor("D")
        agg = df.groupby("date").agg(
            cape=("cape", "mean"),
            cape_max=("cape", "max"),
            tcwv=("tcwv", "mean"),
        ).reset_index()
        agg.insert(0, "location", name)
        rows.append(agg)
    ds.close()
    return pd.concat(rows, ignore_index=True)


def _thread_client():
    """One cdsapi client per worker thread (client reads ~/.cdsapirc)."""
    import cdsapi
    return cdsapi.Client(quiet=True, verify=True)


def main():
    from concurrent.futures import ThreadPoolExecutor, as_completed
    existing = pd.read_csv(OUT, parse_dates=["date"]) if OUT.exists() else None
    frames = [existing] if existing is not None else []
    tasks = [(yr, mm) for yr in YEARS for mm in MONTHS]

    def work(task):
        yr, mm = task
        nc = RAW / f"era5_instab_{yr}{mm}.nc"
        if not nc.exists() or nc.stat().st_size < 1024:
            _retrieve_month(_thread_client(), yr, mm, nc)
        return task, _extract_nc(nc)

    done = 0
    with ThreadPoolExecutor(max_workers=12) as ex:
        futs = {ex.submit(work, t): t for t in tasks}
        for fut in as_completed(futs):
            yr, mm = futs[fut]
            try:
                _, mo_df = fut.result()
            except Exception as e:                    # noqa: BLE001
                print(f"[{yr}-{mm}] !! FAILED: {e!r}", flush=True)
                continue
            frames.append(mo_df)
            done += 1
            if done % 12 == 0:                        # checkpoint every ~12 months
                (pd.concat(frames, ignore_index=True)
                 .drop_duplicates(["location", "date"], keep="last")
                 .sort_values(["location", "date"]).reset_index(drop=True)
                 .to_csv(OUT, index=False))
                print(f"[progress] {done}/{len(tasks)} months cached", flush=True)

    if frames:
        full = (pd.concat(frames, ignore_index=True)
                .drop_duplicates(["location", "date"], keep="last")
                .sort_values(["location", "date"]).reset_index(drop=True))
        full.to_csv(OUT, index=False)
        print(f"\nWrote {OUT.name}: {len(full)} rows, {full.location.nunique()} locations, "
              f"{full.date.min().date()} to {full.date.max().date()}")
        print("cape    mean %.1f  p95 %.1f  max %.1f (J/kg)"
              % (full.cape.mean(), full.cape.quantile(.95), full.cape.max()))
        print("cape_max mean %.1f  p95 %.1f  max %.1f (J/kg)"
              % (full.cape_max.mean(), full.cape_max.quantile(.95), full.cape_max.max()))
        print("tcwv    mean %.2f  p95 %.2f  max %.2f (kg/m^2)"
              % (full.tcwv.mean(), full.tcwv.quantile(.95), full.tcwv.max()))
        print("fetch-complete", flush=True)


if __name__ == "__main__":
    main()

