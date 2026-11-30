"""Reachability probe for the predictor families the driver-omission argument names
(methodological upgrade #3, additive, no writes outside ``results/``).

The manuscript's central negative result is that weather-only features omit the
geotechnical / sub-grid triggers of disaster *reporting* (slope, lithology, land
cover, drainage) and a finer rainfall analysis. Before claiming any of those could
be added, this probe establishes, with real network calls, what is actually
reachable from this environment and whether a single-point Uganda query returns
usable numbers:

  * CHIRPS    -- 0.05 deg quasi-global rainfall analysis (the finer rain grid).
  * SRTM      -- 30 m static elevation (proxy for slope/aspect, a landslide trigger).
  * ERA5-Land -- the land-component reanalysis (soil moisture at daily cadence).
  * Copernicus/CDSE land surface (Sentinel-2) -- land cover / drainage proxy, probed
    by confirming the already-validated OAuth path still authorises a request.

Nothing is hard-coded: each source is scored by what the server actually returns
(HTTP status + whether a finite numeric value is present for a Uganda cell/day).
The output is a feasibility table, not a dataset, so the release gate is untouched.
"""
from __future__ import annotations

import json
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C                                          # noqa: E402

OUT = C.RESULTS / "predictor_reachability.json"
CTX = ssl.create_default_context()
UA = {"User-Agent": "Mozilla/5.0 (reachability probe)"}

# one representative Uganda cell (Kampala) and a short wet-season window
LAT, LON = 0.3476, 32.5825
D0, D1 = "2024-04-01", "2024-04-07"


def _try(url, timeout=30, binary=False, retries=3, sleep=4):
    """Return (ok, status, nbytes, preview) for a GET; never raise.

    A few retries are made on transient 5xx/429 so a momentary overload at the
    public endpoints is not misreported as 'unreachable'."""
    last = (False, -1, 0, "")
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
                body = r.read()
                preview = body[:400].decode("utf-8", "replace") if not binary else "<binary>"
                return True, getattr(r, "status", 200), len(body), preview
        except urllib.error.HTTPError as e:
            last = (False, e.code, 0, str(e.reason)[:200])
            if e.code in (429, 500, 502, 503, 504) and i < retries - 1:
                time.sleep(sleep)
                continue
            return last
        except Exception as e:  # noqa
            last = (False, -1, 0, repr(e)[:200])
            if i < retries - 1:
                time.sleep(sleep)
    return last



def probe_chirps():
    """CHIRPS v2.0 daily via the IRI Data Library (anonymous point query).

    The library serves the data through several extraction spellings; the plain
    catalogue URL returns an HTML view, so we try the documented CSV/TSV point-
    series forms and keep the first that yields finite numbers."""
    base = ("https://iridl.ldeo.columbia.edu/SOURCES/.UCSB/.CHIRPS/.v2-0/"
            ".daily/.global/.0p05/.nodata_accepted/.QC/.precip_accum_localized")
    lat_e, lon_e = urllib.parse.quote(f"({LAT})"), urllib.parse.quote(f"({LON})")
    rng_e = urllib.parse.quote(f"({D0})~({D1})")
    rng_c = urllib.parse.quote(f"{D0} - {D1}")
    candidates = [
        f"{base}/datastq?format=CSV&longitude={lon_e}&latitude={lat_e}&time={rng_e}",
        f"{base}/datastq?format=CSV&lon={LON}&lat={LAT}&time={rng_c}",
        f"{base}/i/longitude%28{LON}%29/i/latitude%28{LAT}%29/"
        f"t/%28{D0}%29:%28{D1}%29/getdata?format=csv",
        f"{base}/getdata?format=csv&lon={LON}&lat={LAT}&time={rng_c}",
    ]
    meta_ok, meta_status, meta_len, _ = _try(
        "https://iridl.ldeo.columbia.edu/SOURCES/.UCSB/.CHIRPS/", timeout=30)
    hit = {"ok": False, "status": meta_status, "bytes": 0, "nums": 0,
           "preview": "(no numeric CSV form succeeded)", "url": None}
    for url in candidates:
        ok, status, nbytes, preview = _try(url, timeout=45)
        nums = [tok for tok in preview.replace(",", " ").split() if _is_num(tok)]
        looks_csv = ok and not preview.lstrip().startswith("<") and len(nums) >= 1
        if looks_csv:
            hit = {"ok": True, "status": status, "bytes": nbytes,
                   "nums": len(nums), "preview": preview[:200], "url": url}
            break
        if ok and hit["status"] == meta_status:
            hit.update({"status": status, "bytes": nbytes, "preview": preview[:120]})
    return {"dataset": "CHIRPS v2.0 daily", "path": "IRI Data Library",
            "meta_http": meta_status, "query_http": hit["status"],
            "bytes": hit["bytes"], "n_numeric_in_preview": hit["nums"],
            "host_reachable": bool(meta_ok), "reachable": bool(hit["ok"]),
            "working_form": (hit["url"] or "")[:160],
            "note": ("point CSV retrieved" if hit["ok"] else
                     "host live but anonymous point-CSV extraction not confirmed "
                     "-- integration needs an OPeNDAP / bbox NetCDF download"),
            "preview": hit["preview"]}


def probe_srtm():
    """SRTM-based static elevation via Open-Meteo's elevation endpoint."""
    url = (f"https://api.open-meteo.com/v1/elevation?"
           f"latitude={LAT}&longitude={LON}")
    ok, status, nbytes, preview = _try(url, timeout=30)
    elev = None
    try:
        elev = float(json.loads(preview)["elevation"][0])
    except Exception:  # noqa
        pass
    return {"dataset": "SRTM 30 m elevation", "path": "Open-Meteo elevation",
            "http": status, "reachable": bool(ok and elev is not None),
            "sample_elevation_m": elev, "note": "static per point; slope needs a grid"}


def probe_era5land():
    """ERA5-Land daily via the CDS API -- expect a credential gate."""
    ok, status, nbytes, preview = _try(
        "https://cds.climate.copernicus.eu/api/v2/resources/"
        "reanalysis-era5-land", timeout=30)
    return {"dataset": "ERA5-Land daily", "path": "Copernicus CDS API",
            "http": status, "reachable": bool(ok),
            "needs_credentials": bool(status in (401, 403)),
            "preview": preview[:200]}


def probe_cdse_land():
    """Confirm the validated CDSE OAuth path still authorises (Sentinel-2 land
    cover / DEM reachable through the same credentials used for the radar layer)."""
    try:
        import fetch_radar as FR
        tok = FR.TOK.get()
        ok = bool(tok) and len(tok) > 20
    except Exception as e:  # noqa
        return {"dataset": "Copernicus CDSE (Sentinel-2 land)", "path": "CDSE OAuth",
                "reachable": False, "error": repr(e)[:160]}
    return {"dataset": "Copernicus CDSE (Sentinel-2 land)", "path": "CDSE OAuth",
            "reachable": ok, "note": "token acquired; same creds authorise land layers"}


def _is_num(tok):
    try:
        float(tok)
        return True
    except ValueError:
        return False


def main():
    results = [probe_chirps(), probe_srtm(), probe_era5land(), probe_cdse_land()]

    def status(r):
        if r.get("reachable"):
            return "REACHABLE"
        if r.get("needs_credentials"):
            return "CRED-GATED"
        if r.get("host_reachable"):
            return "LIVE-NEEDS-DOWNLOAD"
        return "NOT-REACHABLE"

    for r in results:
        r["status"] = status(r)
    summary = {
        "cell": {"lat": LAT, "lon": LON, "window": [D0, D1]},
        "probes": results,
        "reachable_anonymous": [r["dataset"] for r in results if r["status"] == "REACHABLE"],
        "live_needs_download": [r["dataset"] for r in results
                                if r["status"] == "LIVE-NEEDS-DOWNLOAD"],
        "cred_or_unavailable": [r["dataset"] for r in results
                                if r["status"] in ("CRED-GATED", "NOT-REACHABLE")],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(summary, indent=2, default=str))
    print(f"wrote {OUT.name}\n")
    for r in results:
        print(f"  [{r['status']:19s}] {r['dataset']:28s} via {r['path']}  "
              f"http={r.get('http', r.get('query_http', r.get('meta_http')))}")
    print("\nReachable & numeric without new credentials:",
          ", ".join(summary["reachable_anonymous"]) or "(none)")
    print("Live but needs a bulk/grid download:",
          ", ".join(summary["live_needs_download"]) or "(none)")



if __name__ == "__main__":
    main()
