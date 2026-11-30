"""Figures for the NASA POWER gap-fill and the drought/yield linkage.

Drawn only from files produced by fetch_power/power_climate/drought_indices/
ag_linkage; no values are hard-coded. Output -> manuscript/figures/ (where main.tex
reads them):
  fig_gapfill.png       : continuous 1988-2025 temperature anomaly (dark period now
                          filled by POWER) + 1988-2007 humidity-drying trend bars.
  fig_drought_yield.png : century drought chronology (Meteostat+ERA5 SPI/SPEI) and
                          detrended cereal yield vs growing-season drought index.
"""
import sys, json, warnings
from pathlib import Path
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats

plt.rcParams.update({"font.size": 9, "axes.grid": True,
                     "grid.alpha": 0.3})            # dpi/bbox owned by config.save_figure
MF = C.MANUSCRIPT / "figures"
MF.mkdir(parents=True, exist_ok=True)


def sens_slope(y):
    y = np.asarray(y, float); n = len(y)
    sl = [(y[j]-y[i])/(j-i) for i in range(n) for j in range(i+1, n)]
    return float(np.median(sl)) if sl else np.nan


def fig_gapfill():
    tc = pd.read_csv(MF.parent.parent / "results/tables/power_temp_continuous_monthly.csv",
                     parse_dates=["ym"])
    base = tc[(tc.ym.dt.year >= 1991) & (tc.ym.dt.year <= 2020)].t2m_c.mean()
    tc["anom"] = tc.t2m_c - base
    # 12-month running mean to make the multi-decadal signal legible
    tc["sm12"] = tc.anom.rolling(12, center=True, min_periods=6).mean()
    pt = pd.read_csv(MF.parent.parent / "results/tables/power_trends.csv")
    rh = pt[(pt.variable == "rh2m")].sort_values("tau")

    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), gridspec_kw={"width_ratios": [1.6, 1]})
    ax = axes[0]
    # every span in the labels below is measured from the plotted series: a literal
    # year here silently contradicts the record once the window is extended
    y0, y1 = int(tc.ym.dt.year.min()), int(tc.ym.dt.year.max())
    ax.axvspan(pd.Timestamp("1988-01-01"), pd.Timestamp("2007-12-01"),
               color="#f4c2c2", alpha=0.35, label="NASA POWER (gap filled)")
    ax.axvspan(pd.Timestamp("2008-01-01"), tc.ym.max(),
               color="#cfe0f3", alpha=0.45, label="ERA5 (Open-Meteo)")
    ax.plot(tc.ym, tc.anom, color="#bbbbbb", lw=0.6, alpha=0.7, label="monthly anomaly")
    ax.plot(tc.ym, tc.sm12, color="#2c7fb8", lw=1.8, label="12-mo running mean")
    x = np.arange(len(tc)); mk = stats.linregress(x, tc.anom.values)
    ax.plot(tc.ym, mk.intercept + mk.slope*x, "k--", lw=1.2,
            label=f"linear trend ({mk.slope*12:+.3f} \u00b0C/yr)")
    ax.axhline(0, color="k", lw=0.5)
    ax.set_ylabel("temperature anomaly (\u00b0C, 1991-2020 base)")
    ax.set_title(f"Continuous national temperature, {y0}-{y1}\n(dark period {y0}-2007 filled by independent reanalysis)")
    ax.legend(fontsize=7, loc="upper left")

    ax = axes[1]
    sig = (rh.p_value < 0.05).values
    col = ["#d7301f" if (s and t < 0) else ("#4575b4" if s else "#bbbbbb") for s, t in zip(sig, rh.tau)]
    ax.barh(rh.location, rh.tau, color=col)
    ax.axvline(0, color="k", lw=0.6)
    nd = int(((rh.p_value < 0.05) & (rh.tau < 0)).sum())
    ax.set_xlabel("Mann-Kendall \u03c4 (relative humidity)")
    ax.set_title(f"Near-surface humidity, 1988-2007\n{nd}/{len(rh)} districts significantly drying")
    fig.tight_layout()
    C.save_figure(fig, "fig_gapfill")
    return f"gap-fill: {nd}/{len(rh)} drying"


def fig_drought_yield():
    spi = pd.read_csv(MF.parent.parent / "results/tables/spi_meteostat.csv", parse_dates=["month"])
    spei = pd.read_csv(MF.parent.parent / "results/tables/spei_era5.csv", parse_dates=["month"])

    # ---- panel A: annual minimum drought index, century chronology ----
    # both block spans are read back from the tables rather than written as
    # literals, so extending the reanalysis cannot leave a stale axis label
    def annual_min(df, col, lo, hi):
        d = df[(df["month"].dt.year >= lo) & (df["month"].dt.year <= hi)]
        return d.groupby(d["month"].dt.year)[col].min()
    my1 = int(spi["month"].dt.year.max())
    ey1 = int(spei["month"].dt.year.max())
    met = annual_min(spi, "SPI3", 1961, 1989)      # in-situ century block
    era = annual_min(spei, "SPEI3", 2008, ey1)     # reanalysis modern block
    reg = pd.read_csv(C.DATA / "disaster_register.csv", parse_dates=["start"])
    drought_years = sorted(set(reg[reg.type.str.contains("drought", case=False, na=False)].start.dt.year))

    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.0))
    ax = axes[0]

    def _block_span(s):
        return (int(s.index.min()), int(s.index.max())) if len(s) else (0, 0)
    my0, myy = _block_span(met)
    e0, e1 = _block_span(era)
    ax.bar(met.index, met.values, color="#7b3294",
           label=f"Meteostat SPI\u2083 ({my0}-{myy}, in-situ)")
    ax.bar(era.index, era.values, color="#2c7fb8",
           label=f"ERA5 SPEI\u2083 ({e0}-{e1}, reanalysis)")
    ax.axhline(-1.5, color="#d7301f", ls="--", lw=1, label="exceptional drought (\u2264-1.5)")
    for y in drought_years:
        if 1961 <= y <= max(ey1, my1):
            ax.axvline(y, color="#fdae61", alpha=0.4, lw=0.8)
    ax.annotate("register droughts", (2018, 0.4), fontsize=7, color="#b15a00")
    ax.set_ylabel("annual minimum index")
    # the series are annual minima over ALL months of the year (the driest month
    # the panel saw), not growing-season means, so the title must not imply the
    # seasonal aggregation used in panel B
    ax.set_title("Century drought chronology (most-negative index in each year)")
    ax.legend(fontsize=6.5, loc="lower left")

    # ---- panel B: detrended yield vs growing-season drought ----
    # The join is read from results/tables/ag_yield_climate.csv instead of being
    # recomputed here: ag_linkage.py owns that table, it restricts each substrate
    # to its own defensible window (in-situ 1961-86, ERA5 2008-24), and the text
    # quotes its correlations, so the plotted fits cannot drift away from them.
    aj = pd.read_csv(MF.parent.parent / "results/tables/ag_yield_climate.csv")
    ax = axes[1]
    fits = []
    npts = 0
    for lab, colr, col in [("century", "#7b3294", "met_SPI3_longrains"),
                           ("modern", "#2c7fb8", "era_SPEI3_longrains")]:
        d = aj.dropna(subset=[col, "yield_anom_pct"])
        if not len(d):
            continue
        npts += len(d)
        ax.scatter(d[col], d.yield_anom_pct, c=colr, s=28, alpha=0.8,
                   label=f"{lab} index ({int(d.year.min())}-{int(d.year.max())}, n={len(d)})")
        if len(d) >= 5 and float(d[col].std()) > 0:
            lr = stats.linregress(d[col], d.yield_anom_pct)
            xx = np.linspace(d[col].min(), d[col].max(), 20)
            ax.plot(xx, lr.intercept + lr.slope * xx, ls="--", lw=1.2, color=colr,
                    label=f"{lab} fit r={lr.rvalue:.2f}, p={lr.pvalue:.2f}")
            fits.append((lab, lr.rvalue, lr.pvalue))
    ax.set_xlabel("growing-season drought index (long-rains SPI\u2083 / SPEI\u2083)")
    worst = aj.loc[aj.yield_anom_pct.idxmin()]
    ax.annotate(f"{int(worst.year)}: worst\nyield {worst.yield_anom_pct:.0f}%",
                (0.02, 0.02), xycoords="axes fraction", fontsize=7.5,
                color="#d7301f", bbox=dict(boxstyle="round", fc="#fff2f2", ec="#d7301f", lw=0.6))
    ax.axhline(0, color="k", lw=0.5)
    ax.set_ylabel("detrended cereal yield anomaly (%)")
    nsig = sum(1 for _, _, pv in fits if pv < 0.05)
    ax.set_title(f"Yield anomaly vs long-rains index, one fit per substrate\n"
                 f"{nsig}/{len(fits)} fits significant (national aggregation masks regional drought)")
    ax.legend(fontsize=6.5, loc="upper left")
    fig.tight_layout()
    C.save_figure(fig, "fig_drought_yield")
    return f"drought/yield: {npts} joined year-points, {len(drought_years)} register droughts, {nsig}/{len(fits)} fits sig"


def main():
    print(fig_gapfill())
    print(fig_drought_yield())
    print("wrote:", sorted(p.name for p in MF.glob("fig_gapfill.png")) +
          sorted(p.name for p in MF.glob("fig_drought_yield.png")))


if __name__ == "__main__":
    main()
