"""Statistical-credibility upgrades (methodological upgrade #5), additive.

Two standing reviewer objections are answered WITHOUT editing the published
artifacts (``temporal_trends.csv`` and ``benchmark.csv`` are left unchanged so
the 74/74 release gate holds):

1. Serial correlation in Mann-Kendall. The paper states plainly that no variance
   correction is applied (Threats section), which inflates trend significance.
   The same monthly series are re-tested with the **trend-free pre-whitening
   (TFPW)** Mann-Kendall modification (Yue & Pilon 2004; Hamed & Rao 1998), and
   we report how many trends survive the correction.

2. Point ROC-AUCs without confidence intervals. Every held-out detector score in
   ``results/test_scores.npz`` is given a **bootstrap 95% CI** on its ROC-AUC --
   the same interval method the benchmark already uses for F1 and PR-AUC -- and
   we report how many exclude the 0.5 chance line: the honest statement of what
   "beats chance" means on this record.

Outputs
-------
``results/tables/temporal_trends_pw.csv``  original vs TFPW p/tau per series
``results/tables/roc_bootstrap.csv``       per-detector ROC-AUC + bootstrap CI
``results/stats_verification.json``        headline counts for text + dashboard
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C                                          # noqa: E402
import pymannkendall as pkmk                                # noqa: E402

RESULTS = C.RESULTS
PW_CSV = RESULTS / "tables" / "temporal_trends_pw.csv"
ROC_CSV = RESULTS / "tables" / "roc_bootstrap.csv"
SUM_JSON = RESULTS / "stats_verification.json"

TREND_VARS = ("precipitation_sum", "temperature_2m_max",
              "et0_fao_evapotranspiration")
N_ROC_BOOT = C.N_BOOTSTRAP


# --------------------------------------------------------------------------- #
# 1. TFPW Mann-Kendall
# --------------------------------------------------------------------------- #
def trends_tfpw():
    df = pd.read_csv(C.DATA / "full_ensemble.csv", parse_dates=["date"])
    rows = []
    for loc, g in df.groupby("location"):
        g = g.sort_values("date")
        for var in TREND_VARS:
            if var not in g.columns:
                continue
            s = g[var].astype(float).copy()
            s.index = pd.to_datetime(g.date)
            s = s.resample("MS").mean().dropna()
            if len(s) < 36:
                continue
            x = s.values
            rec = {"location": loc, "variable": var, "n_months": int(len(x))}
            try:
                o = pkmk.original_test(x)
                rec["tau_orig"], rec["p_orig"] = float(o.Tau), float(o.p)
            except Exception as e:  # noqa
                rec["tau_orig"] = rec["p_orig"] = np.nan
            try:
                t = pkmk.trend_free_pre_whitening_modification_test(x)
                rec["tau_tfpw"], rec["p_tfpw"] = float(t.Tau), float(t.p)
            except Exception as e:  # noqa
                rec["tau_tfpw"] = rec["p_tfpw"] = np.nan
            rec["sig_orig"] = bool(rec["p_orig"] < 0.05) if rec["p_orig"] == rec["p_orig"] else False
            rec["sig_tfpw"] = bool(rec["p_tfpw"] < 0.05) if rec["p_tfpw"] == rec["p_tfpw"] else False
            rows.append(rec)
    out = pd.DataFrame(rows)
    out.to_csv(PW_CSV, index=False)

    summary = {"n_series": int(len(out)), "method": "pymannkendall TFPW"}
    for var in TREND_VARS:
        sub = out[out.variable == var]
        summary[var] = {
            "n": int(len(sub)),
            "n_sig_orig": int(sub.sig_orig.sum()),
            "n_sig_tfpw": int(sub.sig_tfpw.sum()),
            "n_warming_sig_orig": int(((sub.p_orig < 0.05) & (sub.tau_orig > 0)).sum()),
            "n_warming_sig_tfpw": int(((sub.p_tfpw < 0.05) & (sub.tau_tfpw > 0)).sum()),
            "median_p_orig": float(np.nanmedian(sub.p_orig.values)),
            "median_p_tfpw": float(np.nanmedian(sub.p_tfpw.values)),
        }
    return out, summary


# --------------------------------------------------------------------------- #
# 2. Bootstrap ROC-AUC CI on held-out scores
# --------------------------------------------------------------------------- #
def _roc_boot_ci(y, s, n=N_ROC_BOOT, rng=None):
    rng = rng or np.random.default_rng(C.SEED)
    m = len(y)
    vals = []
    for _ in range(n):
        idx = rng.integers(0, m, m)
        yy = y[idx]
        if yy.sum() == 0 or yy.sum() == m:
            continue
        try:
            vals.append(roc_auc_score(yy, s[idx]))
        except Exception:  # noqa
            pass
    if not vals:
        return (float("nan"), float("nan"), float("nan"))
    return (float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5)),
            float(np.std(vals)))


def roc_bootstrap():
    npz = np.load(RESULTS / "test_scores.npz", allow_pickle=True)
    y = npz["y"].astype(int)
    score_keys = [k for k in npz.files
                  if k not in ("y", "year") and not k.startswith("pred__")]
    rng = np.random.default_rng(C.SEED)
    rows = []
    for name in score_keys:
        s = npz[name]
        s = np.nan_to_num(np.asarray(s, dtype=float), nan=0.0,
                          posinf=np.max(s[np.isfinite(s)]) if np.isfinite(s).any() else 0.0,
                          neginf=0.0)
        auc = roc_auc_score(y, s)                       # exact point estimate
        lo, hi, se = _roc_boot_ci(y, s, rng=np.random.default_rng(C.SEED))
        rows.append({"detector": name, "roc_auc": float(auc), "boot_se": se,
                     "ci_lo": lo, "ci_hi": hi,
                     "excludes_chance": bool(lo > 0.5)})
    out = pd.DataFrame(rows).sort_values("roc_auc", ascending=False)
    out.to_csv(ROC_CSV, index=False)
    best = out.iloc[0]
    summary = {"n_detectors": int(len(out)),
               "n_roc_ci_excludes_0.5": int(out.excludes_chance.sum()),
               "max_roc": float(out.roc_auc.max()),
               "best_detector": best.detector,
               "best_ci": [float(best.ci_lo), float(best.ci_hi)],
               "min_roc": float(out.roc_auc.min()),
               "below_chance_ci": int((out.ci_hi < 0.5).sum()),
               "n_bootstrap": N_ROC_BOOT}
    return out, summary


def main():
    PW_CSV.parent.mkdir(parents=True, exist_ok=True)
    trend_out, trend_sum = trends_tfpw()
    print(f"TFPW trend re-test: {trend_sum['n_series']} monthly series")
    for var in TREND_VARS:
        t = trend_sum[var]
        print(f"  {var:32s} sig orig={t['n_sig_orig']}/{t['n']}  "
              f"sig TFPW={t['n_sig_tfpw']}/{t['n']}  "
              f"warming sig orig={t['n_warming_sig_orig']} TFPW={t['n_warming_sig_tfpw']}")
    roc_out, roc_sum = roc_bootstrap()
    print(f"\nBootstrap ROC CIs: {roc_sum['n_detectors']} detectors, "
          f"{roc_sum['n_roc_ci_excludes_0.5']} have a 95% CI excluding 0.5 "
          f"({roc_sum['below_chance_ci']} below 0.5)")
    print(f"  best {roc_sum['best_detector']} AUC={roc_sum['max_roc']:.3f} "
          f"CI {roc_sum['best_ci'][0]:.3f}-{roc_sum['best_ci'][1]:.3f}")

    combined = {"mann_kendall_tfpw": trend_sum, "roc_bootstrap": roc_sum}
    SUM_JSON.write_text(json.dumps(combined, indent=2))
    print(f"\nwrote {PW_CSV.name}, {ROC_CSV.name}, {SUM_JSON.name}")


if __name__ == "__main__":
    main()
