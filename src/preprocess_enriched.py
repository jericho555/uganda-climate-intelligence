"""Enrich the processed panel with the physical layers the base pipeline lacks:

  * ERA5 soil moisture (surface 0-1 cm and root-zone 10-40 cm) + total runoff
    + GloFAS daily discharge, from ``data/physical_layers.csv``.
  * SPI-3 / SPI-6 / SPEI-3 / SPEI-6 monthly indices per district, joined from
    ``results/tables/spei_era5.csv`` onto the (location, year-month) key.
  * District population + log-density, from ``data/district_population.csv``
    (UBOS PHC 2014 counts and 2024 projections; static per district).

Antecedent features (SM_z_30d, discharge_z_5d) are rolling means of the
seasonal z-score, matching how the base ``config.DERIVED`` features are built.
The output is written to ``data/processed_enriched.csv`` and consumed by
``src/detect_stratified.py``. The base ``processed.csv`` is left untouched so
the RQ1 benchmark reported elsewhere stays identical.
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C
from preprocess import seasonal_z


PHYS = C.DATA / "physical_layers.csv"
POP = C.DATA / "district_population.csv"
SPI = C.RESULTS / "tables" / "spei_era5.csv"


def _zscore_by_location(df, cols):
    """Seasonal z per location, added as ``<col>_z``; reuses the base pipeline's
    ``seasonal_z`` so the enriched panel is directly comparable to the original."""
    width = C.CLIMATOLOGY_WINDOW * 2 + 1
    out = []
    for loc, g in df.groupby("location", sort=False):
        g = g.sort_values("date").reset_index(drop=True).copy()
        doy = g.date.dt.dayofyear.values - 1
        for f in cols:
            if f in g.columns:
                g[f"{f}_z"] = seasonal_z(g[f].astype(float), doy, width)
        out.append(g)
    return pd.concat(out, ignore_index=True)


def _add_rolling_z(df, base, window, name, sign=1.0):
    s = sign * df.groupby("location")[f"{base}_z"].transform(
        lambda x: x.rolling(window, min_periods=max(2, window // 3)).mean())
    s = (s - s.mean()) / (s.std(ddof=1) + 1e-9)
    df[name] = s.replace([np.inf, -np.inf], np.nan).clip(-8, 8)
    return df


def main():
    base = pd.read_csv(C.DATA / "processed.csv", parse_dates=["date"])
    print(f"base rows={len(base)}, cols={base.shape[1]}")

    # ---- physical layers --------------------------------------------------
    phys_ok = False
    if PHYS.exists():
        phys = pd.read_csv(PHYS, parse_dates=["date"])
        # Only join once coverage is meaningful: a partial fetch (one site or a
        # handful of years) would fill the other districts with NaN and destroy
        # the enrichment signal. We require the file to reach at least half the
        # panel locations before merging.
        loc_cover = phys.location.nunique() / max(1, len(C.LOCATIONS))
        if loc_cover >= 0.5:
            want = [c for c in ("sm_surface", "sm_rootzone", "runoff", "discharge")
                    if c in phys.columns]
            base = base.merge(phys[["location", "date"] + want],
                              on=["location", "date"], how="left")
            phys_ok = True
            print(f"joined physical_layers: {phys.location.nunique()} locations, "
                  f"{len(phys)} rows, cols={want}, "
                  f"coverage={base[want[0]].notna().mean():.2%}")
        else:
            print(f"!! physical_layers only covers {phys.location.nunique()}/"
                  f"{len(C.LOCATIONS)} locations -- skipping merge")
    if not phys_ok:
        print("!! no physical-layer merge; enriched set = weather + SPI/SPEI + pop")

    # ---- SPI / SPEI -------------------------------------------------------
    if SPI.exists():
        spi = pd.read_csv(SPI, parse_dates=["month"])
        spi["year"] = spi.month.dt.year
        spi["month"] = spi.month.dt.month
        cols = ["location", "year", "month", "SPI3", "SPI6", "SPEI3", "SPEI6"]
        have = [c for c in cols if c in spi.columns]
        base = base.merge(spi[have].rename(columns={
            "SPI3": "spi_3", "SPI6": "spi_6",
            "SPEI3": "spei_3", "SPEI6": "spei_6"}),
            on=["location", "year", "month"], how="left")
        print(f"joined spi_era5: {base.spi_6.notna().mean():.2%} rows have SPI-6")

    # ---- population -------------------------------------------------------
    if POP.exists():
        pop = pd.read_csv(POP)
        keep = ["location", "pop_2014_census", "pop_2024_projection",
                "density_2024"]
        pop = pop[[c for c in keep if c in pop.columns]].copy()
        pop["log_pop"] = np.log1p(pop.get("pop_2024_projection",
                                          pop.get("pop_2014_census")))
        pop["log_density"] = np.log1p(pop["density_2024"])
        base = base.merge(pop[["location", "log_pop", "log_density"]],
                          on="location", how="left")
        print(f"joined district_population: {base.log_pop.notna().mean():.2%} rows")

    # ---- MJO / intraseasonal ----------------------------------------------
    # A single global daily index, joined on date only: it carries the sub-seasonal
    # (30-90 day) convective envelope that a calendar-month climatology cannot, so
    # it is the honest test of whether the landslide "skill" is real or seasonal.
    MJO = C.DATA / "mjo_index.csv"
    if MJO.exists():
        mj = pd.read_csv(MJO, parse_dates=["date"])
        want = [c for c in ("date", "mjo_pc1", "mjo_pc2", "mjo_amp",
                            "mjo_phase", "ea_active") if c in mj.columns]
        base = base.merge(mj[want], on="date", how="left")
        for c in ("mjo_pc1", "mjo_pc2", "mjo_amp", "ea_active"):
            if c in base.columns:
                base[c] = base[c].fillna(0.0)
        if "mjo_phase" in base.columns:
            base["mjo_phase"] = base["mjo_phase"].fillna(0).astype(int)
        cov = (base.mjo_amp != 0).mean()
        print(f"joined mjo_index: mean amp={base.mjo_amp.mean():.2f}, "
              f"non-zero amp on {cov:.1%} of site-days")
    else:
        print("!! mjo_index.csv absent -- run src/fetch_mjo.py; skipping intraseasonal")

    # ---- convective instability (ERA5 CAPE + total column water vapour) -----
    # Pulled straight from CDS because the Open-Meteo daily archive returns
    # all-NaN CAPE over Uganda. These are the thermodynamic pre-conditioning
    # layers: how primed the atmosphere is for deep convection (cape) and how
    # much moisture is available to rain out (tcwv), independent of the physical
    # surface layers already merged above. Joined on (location, date).
    INST = C.DATA / "instability_layers.csv"
    inst_ok = False
    if INST.exists():
        inst = pd.read_csv(INST, parse_dates=["date"])
        loc_cover = inst.location.nunique() / max(1, len(C.LOCATIONS))
        if loc_cover >= 0.5:
            want = [c for c in ("cape", "cape_max", "tcwv") if c in inst.columns]
            base = base.merge(inst[["location", "date"] + want],
                              on=["location", "date"], how="left")
            inst_ok = True
            print(f"joined instability_layers: {inst.location.nunique()} locations, "
                  f"{len(inst)} rows, cols={want}, "
                  f"coverage={base[want[0]].notna().mean():.2%}")
        else:
            print(f"!! instability_layers only covers {inst.location.nunique()}/"
                  f"{len(C.LOCATIONS)} locations -- skipping merge")
    if not inst_ok:
        print("!! no instability merge -- run src/fetch_instability.py (needs CDS key)")

    # ---- Sentinel-1 backscatter (radar) -----------------------------------
    # Monthly mean calibrated sigma0 (VV, dB) over each centroid, fetched through
    # the Copernicus SH Statistics API. This is a land-surface state (cm-scale
    # roughness + dielectric/moisture), the closest free all-weather proxy to the
    # wetness a landslide or flood leaves on the ground -- a channel none of the
    # atmospheric layers above carry. Joined on (location, year, month); the raw
    # value is held flat within a month and a month-over-month change captures the
    # wetting/drying trajectory. Pre-2015 (before Sentinel-1) is left NaN and
    # filled neutral below. VV only: VH is missing from single-pol tiles and would
    # otherwise give a feature present only in the test years.
    RADAR = C.DATA / "radar_layers.csv"
    radar_ok = False
    if RADAR.exists():
        rd = pd.read_csv(RADAR)
        loc_cover = rd.location.nunique() / max(1, len(C.LOCATIONS))
        if loc_cover >= 0.5 and "sigma0_vv_db" in rd.columns:
            rd = rd.sort_values(["location", "year", "month"]).copy()
            rd["sig0_chg_db"] = rd.groupby("location")["sigma0_vv_db"].diff()
            rd = rd.rename(columns={"sigma0_vv_db": "sig0_vv_db"})
            base = base.merge(rd[["location", "year", "month", "sig0_vv_db", "sig0_chg_db"]],
                              on=["location", "year", "month"], how="left")
            radar_ok = True
            print(f"joined radar_layers: {rd.location.nunique()} locations, {len(rd)} rows, "
                  f"coverage={base.sig0_vv_db.notna().mean():.2%}")
        else:
            print(f"!! radar_layers cover {rd.location.nunique()}/{len(C.LOCATIONS)} "
                  f"locations -- skipping merge")
    if not radar_ok:
        print("!! no radar merge -- run src/fetch_radar.py")

    # ---- seasonal z for the new time-varying variables --------------------
    z_targets = [c for c in ("sm_surface", "sm_rootzone", "runoff", "discharge",
                             "cape", "cape_max", "tcwv", "sig0_vv_db", "sig0_chg_db")
                 if c in base.columns]

    if z_targets:
        base = _zscore_by_location(base, z_targets)

    # ---- antecedent windows ----------------------------------------------
    if "sm_surface_z" in base.columns:
        base = _add_rolling_z(base, "sm_surface", 30, "sm_surface_z_30d")
    if "sm_rootzone_z" in base.columns:
        base = _add_rolling_z(base, "sm_rootzone", 30, "sm_rootzone_z_30d")
        base = _add_rolling_z(base, "sm_rootzone", 90, "sm_rootzone_z_90d")
    if "discharge_z" in base.columns:
        base = _add_rolling_z(base, "discharge", 5, "discharge_z_5d")
        base = _add_rolling_z(base, "discharge", 30, "discharge_z_30d")
    if "runoff_z" in base.columns:
        base = _add_rolling_z(base, "runoff", 5, "runoff_z_5d")
    if "tcwv_z" in base.columns:
        # 5-day moisture persistence: a column that stays anomalously wet is the
        # pre-conditioning a convective event draws on, distinct from a single
        # humid afternoon.
        base = _add_rolling_z(base, "tcwv", 5, "tcwv_z_5d")
    # 5-day persistence of SPI-6 (drought trajectory) -- already a monthly index,
    # so we just lag-repeat it onto daily rows; a 5-day smoothed daily copy is
    # equivalent to holding the month value steady (no additional info).

    # Fill remaining NaN in the new z / antecedent columns
    new_cols = [c for c in base.columns
                if c.startswith(("sm_", "runoff", "discharge", "spi_", "spei_",
                                 "log_pop", "log_density", "mjo_", "ea_active",
                                 "cape", "tcwv", "sig0_"))]
    base[new_cols] = base[new_cols].fillna(0.0)
    print(f"enriched columns added: {len(new_cols)} -> {new_cols}")

    out = C.DATA / "processed_enriched.csv"
    base.to_csv(out, index=False)
    print(f"wrote {out.name}: rows={len(base)} cols={base.shape[1]}")


if __name__ == "__main__":
    main()
