"""Fetch Sentinel-1 calibrated radar backscatter (sigma0, VV) over the study
sites from the Copernicus Data Space Ecosystem, for the "radar" feature set.

Why Sentinel-1: it is the only openly-available source of a *within-season,
all-weather land-surface* state (cm-scale roughness + dielectric/moisture
response) that neither the Open-Meteo ERA5 daily panel nor the CDS CAPE/TCW
instability layer carries. Where those describe the *atmosphere*, sigma0 VV
describes what the radar sees on the ground -- the physically closest free-data
proxy to the wetness signature a landslide or flood leaves on the surface.

Retrieval path (settled empirically in this session):
  * Auth: OAuth2 password grant from ``~/.cdserc`` (``cdse-public`` client). The
    token authorises the Sentinel-Hub APIs directly -- no separate SH keys.
  * The Sentinel-Hub **Process** API was rejected: over this endpoint the request
    ``input.time`` is ignored (identical composites for 2010, 2016, 2023 and 2030
    for a fixed bbox, while bbox/grid *do* change the output). The **Statistics**
    API (``/statistics/v1``) *does* honour the time window: a single yearly call
    with monthly aggregation returns 12 genuinely-varying monthly means.
  * Polarisation: VV only. VH is present in some S1A IW tiles and absent in
    others (``...1SSV...`` products); a dual-pol request aborts the whole tile.
    Restricting to VV keeps a complete, gap-free 2015-2025 series and avoids a
    feature that would exist only in the test years (train/test leakage).
  * Per site a small lat/lon box (EPSG:4326) is used so each 19-centroid series
    is sampled over a real ~35x33 km footprint, not a single pixel.

Output: ``data/radar_layers.csv`` with location, year, month, sigma0_vv (linear)
and sigma0_vv_db (decibel). Sentinel-1 launched Oct 2014, so coverage starts
2015-01; rows before that simply have no radar layer and ``preprocess_enriched``
fills them neutral. Per-(site,year) JSON cache makes the run resumable.
"""
from __future__ import annotations

import json
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C                                          # noqa: E402

OUT = C.DATA / "radar_layers.csv"
CACHE = C.DATA / "raw" / "s1_stats"
CACHE.mkdir(parents=True, exist_ok=True)

STATS_URL = "https://sh.dataspace.copernicus.eu/statistics/v1"
CRS = "http://www.opengis.net/def/crs/EPSG/0/4326"
COLLECTION = "sentinel-1-grd"
HALF_LON = 0.18
HALF_LAT = 0.15
YEAR0, YEAR1 = 2015, 2025

ES_VV = """//VERSION=3
function setup() {
  return { input: [{ bands: ["VV", "dataMask"] }],
           output: [ {id: "vv", bands: 1, sampleType: "FLOAT32"},
                     {id: "dataMask", bands: 1} ] };
}
function evaluatePixel(s) { return { vv: [s.VV], dataMask: [s.dataMask] }; }"""


def _load_cfg() -> dict:
    cfg = {}
    for line in (Path.home() / ".cdserc").read_text(encoding="utf-8").splitlines():
        k, _, v = line.partition(":")
        if k.strip():
            cfg[k.strip()] = v.strip()
    return cfg


CFG = _load_cfg()


class _Tok:
    """Cached OAuth token; refreshed before its 1800 s expiry or on demand."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tok = None
        self._t0 = 0.0

    def get(self, force: bool = False) -> str:
        with self._lock:
            if force or self._tok is None or (time.time() - self._t0) > 1500:
                data = urllib.parse.urlencode({
                    "grant_type": "password", "client_id": CFG["client_id"],
                    "username": CFG["username"], "password": CFG["password"]}).encode()
                req = urllib.request.Request(CFG["url"], data=data,
                                             headers={"Content-Type": "application/x-www-form-urlencoded"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    self._tok = json.load(r)["access_token"]
                self._t0 = time.time()
            return self._tok


TOK = _Tok()


def _stats_site_year(name: str, lat: float, lon: float, yr: int) -> dict:
    """Return {month:int -> mean sigma0 VV (linear)} for one site-year.

    Uses the Statistics API (which honours the time window) with monthly
    aggregation over one calendar year. Result is cached to JSON so the run is
    resumable and re-sampling never re-bills the API.
    """
    key = CACHE / f"{name.replace(' ', '_')}_{yr}.json"
    if key.exists():
        try:
            return {int(k): v for k, v in json.loads(key.read_text()).items()}
        except Exception:  # noqa
            pass
    bbox = [lon - HALF_LON, lat - HALF_LAT, lon + HALF_LON, lat + HALF_LAT]
    frm = f"{yr}-01-01T00:00:00Z"
    to = f"{yr + 1}-01-01T00:00:00Z"
    body = {
        "input": {"bounds": {"bbox": bbox, "properties": {"crs": CRS}},
                  "data": [{"type": COLLECTION, "dataFilter": {}}]},
        "aggregation": {"timeRange": {"from": frm, "to": to},
                        "aggregationInterval": {"of": "P1M"},
                        "evalscript": ES_VV, "resx": 0.01, "resy": 0.01},
    }
    payload = json.dumps(body).encode()
    last = None
    for attempt in range(5):
        try:
            req = urllib.request.Request(STATS_URL, data=payload,
                                         headers={"Content-Type": "application/json",
                                                  "Accept": "application/json",
                                                  "Authorization": "Bearer " + TOK.get()})
            with urllib.request.urlopen(req, timeout=180) as r:
                d = json.load(r)
            out = {}
            for it in d.get("data", []):
                mo = int(it["interval"]["from"][5:7])
                try:
                    out[mo] = float(it["outputs"]["vv"]["bands"]["B0"]["stats"]["mean"])
                except Exception:  # noqa
                    continue
            key.write_text(json.dumps({str(m): v for m, v in out.items()}))
            return out
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 401:
                TOK.get(force=True)
                continue
            time.sleep(3 * (attempt + 1))
        except Exception as e:  # noqa
            last = e
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"{name} {yr} failed after retries: {last!r}")


def _db(x: float) -> float:
    return float(10.0 * np.log10(max(x, 1e-10)))


def main() -> None:
    end_year = pd.Timestamp(C.END_DATE).year
    years = [y for y in range(YEAR0, min(YEAR1, end_year) + 1)]
    sites = [(name, lat, lon) for (_reg, name, lat, lon, *_x) in C.LOCATIONS]
    n_calls = len(sites) * len(years)
    print(f"fetching Sentinel-1 GRD sigma0 (VV) via Statistics API: {len(sites)} sites "
          f"x {len(years)} years = {n_calls} calls")

    rows, failed = [], []
    t0 = time.time()

    def work(job):
        name, lat, lon, yr = job
        monthly = _stats_site_year(name, lat, lon, yr)
        return [(name, yr, m, v) for m, v in monthly.items()]

    jobs = [(name, lat, lon, yr) for (name, lat, lon) in sites for yr in years]
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(work, j): j for j in jobs}
        done = 0
        for fut in as_completed(futs):
            j = futs[fut]
            try:
                for name, yr, m, v in fut.result():
                    rows.append({"location": name, "year": yr, "month": m,
                                 "sigma0_vv": round(v, 6), "sigma0_vv_db": round(_db(v), 4)})
            except Exception as e:  # noqa
                failed.append((j[0], j[3]))
                print(f"  !! {j[0]} {j[3]}: {e}")
            done += 1
            if done % 20 == 0:
                print(f"  {done}/{n_calls} site-years ({time.time()-t0:.0f}s)  rows={len(rows)}")

    if not rows:
        print("no data returned -- aborting write")
        return
    df = pd.DataFrame(rows).sort_values(["location", "year", "month"]).reset_index(drop=True)
    df.to_csv(OUT, index=False)
    print(f"\nwrote {OUT.name}: {len(df)} rows, {df.location.nunique()} locations, "
          f"span {df.year.min()}-{df.year.max()}  ({time.time()-t0:.0f}s)")
    print(f"failed site-years: {len(failed)}{'' if not failed else ' -> ' + str(failed[:8])}")
    for c in ("sigma0_vv", "sigma0_vv_db"):
        print(f"  {c}: mean %.3f  p5 %.3f  p95 %.3f  distinct %d"
              % (df[c].mean(), df[c].quantile(.05), df[c].quantile(.95), df[c].nunique()))
    # temporal-sanity: the same site across months must vary (not a frozen layer)
    kamp = df[df.location == "Kampala"]
    if len(kamp):
        print(f"  Kampala distinct monthly vv: {kamp.sigma0_vv.nunique()} over {len(kamp)} rows "
              f"(min {kamp.sigma0_vv.min():.3f}, max {kamp.sigma0_vv.max():.3f})")


if __name__ == "__main__":
    main()
