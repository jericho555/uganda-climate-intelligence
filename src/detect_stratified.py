"""Stratified benchmark: three hazard label sets x two feature sets.

The paper's RQ1 negative result collapses Floods, Landslides and Droughts into
one binary label. That union has no consistent weather fingerprint: a Karamoja
drought and a Bududa landslide look nothing alike on a 13-variable ERA5 daily
panel. This script re-runs the same detectors on three hazard-specific label
sets, using three feature sets:

  weather   -- the nine z-scored ERA5 variables + five derived persistence
               indices currently used in RQ1 (config.DETECT_FEATURES).
  enriched  -- weather plus surface and root-zone soil moisture, total runoff,
               GloFAS daily river discharge, SPI-3/6, SPEI-3/6, log district
               population and log population density.
  intraseasonal -- enriched plus the NOAA PSL MJO index (PC1/PC2/amplitude) and
               an East-Africa-active flag: a within-season convective precursor.
  instability -- intraseasonal plus ERA5 convective available potential energy
               (seasonal anomaly and daily peak) and total-column-water-vapour
               anomaly from the Copernicus CDS: the thermodynamic pre-conditioning
               the Open-Meteo daily archive could not provide over Uganda.
  radar      -- instability plus Sentinel-1 GRD calibrated backscatter (sigma0 VV,
               dB): a seasonally de-trended land-surface wetness/roughness state and
               its month-over-month change, the one surface-observing channel in the
               benchmark (all-weather radar, independent of the atmospheric layers).

Each hazard x feature-set pair is scored at two temporal resolutions: the raw
daily flag, and a 5-day persistence-smoothed flag (matching the ensemble
construction in RQ1). Output: ``results/benchmark_stratified.csv``.
"""
import sys
import warnings
import json
from pathlib import Path
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from sklearn.decomposition import PCA as SkPCA
from sklearn.metrics import (precision_score, recall_score, f1_score,
                             roc_auc_score, average_precision_score,
                             matthews_corrcoef)
from pyod.models.hbos import HBOS
from pyod.models.ecod import ECOD
from pyod.models.copod import COPOD
from pyod.models.knn import KNN
from pyod.models.loda import LODA
from pyod.models.cblof import CBLOF


OUT = C.RESULTS / "benchmark_stratified.csv"
HAZARDS = ("Flood", "Landslide", "Drought")

# Detector family representative of the 26-model RQ1 benchmark, chosen to keep
# the stratified re-run tractable across 3 hazards x 2 feature sets x 2 scales.
def _mk(name):
    if name == "IsolationForest":
        return IsolationForest(n_estimators=300, random_state=C.SEED, contamination=C.CONTAMINATION)
    if name == "LOF":
        return LocalOutlierFactor(n_neighbors=35, contamination=C.CONTAMINATION, novelty=True)
    if name == "KNN":
        return KNN(n_neighbors=35, method="median", contamination=C.CONTAMINATION)
    if name == "HBOS":
        return HBOS(contamination=C.CONTAMINATION)
    if name == "ECOD":
        return ECOD(contamination=C.CONTAMINATION)
    if name == "COPOD":
        return COPOD(contamination=C.CONTAMINATION)
    if name == "LODA":
        return LODA(contamination=C.CONTAMINATION)
    if name == "CBLOF":
        return CBLOF(random_state=C.SEED, contamination=C.CONTAMINATION)
    if name == "PCA":
        return SkPCA(n_components=0.9)
    raise ValueError(name)

DETECTORS = ("IsolationForest", "LOF", "KNN", "HBOS", "ECOD", "COPOD", "LODA", "CBLOF")

ENRICH_EXTRA = [
    "sm_surface_z", "sm_rootzone_z", "sm_surface_z_30d", "sm_rootzone_z_30d",
    "sm_rootzone_z_90d", "runoff_z", "runoff_z_5d",
    "discharge_z", "discharge_z_5d", "discharge_z_30d",
    "spi_3", "spi_6", "spei_3", "spei_6",
    "log_pop", "log_density",
]

# Intraseasonal layer added on top of the enriched grid: the NOAA PSL MJO index
# (a global sub-seasonal convective signal) plus a binary East-Africa-active flag.
# Tests whether a within-season precursor rescues detection that the physical
# layers alone did not, rather than re-encoding "is it the rainy season".
INTRA_EXTRA = ["mjo_pc1", "mjo_pc2", "mjo_amp", "ea_active"]

# Convective-instability layer added on top of the intraseasonal grid: ERA5 CAPE
# (seasonal anomaly + its daily peak) and total-column-water-vapour anomaly from
# the Copernicus CDS -- the thermodynamic pre-conditioning the Open-Meteo daily
# archive could not serve over Uganda. Only appended when the columns exist, so
# the published weather/enriched/intraseasonal results are unchanged.
INST_EXTRA = ["cape_z", "cape_max_z", "tcwv_z", "tcwv_z_5d"]

# Radar layer added on top of the instability grid: Sentinel-1 GRD calibrated
# backscatter (sigma0 VV, dB) per centroid, seasonally de-trended, plus its
# month-over-month change -- a land-surface wetness/roughness state the purely
# atmospheric layers above never observe. Appended only when the columns exist, so
# the published weather/enriched/intraseasonal/instability results are unchanged.
RADAR_EXTRA = ["sig0_vv_db_z", "sig0_chg_db_z"]


def build_hazard_labels(df, reg):
    """Return dict hazard -> binary label column aligned to df index."""
    out = {}
    for hz in HAZARDS:
        lab = np.zeros(len(df), dtype=int)
        sub = reg[reg.type == hz]
        for _, e in sub.iterrows():
            regs = set(e.regions.split(";"))
            mask = ((df.date >= e.start) & (df.date <= e.end)
                    & df.region.isin(regs)).values
            lab[mask] = 1
        out[hz] = lab
    return out


def _fit_predict(name, tr, te):
    """Return (score_higher_is_anomalous, test_labels) for one detector.

    Three branches: sklearn novelty estimators (LOF, IsolationForest), PCA
    reconstruction error, and pyod estimators (which expose ``decision_function``
    on unseen data alongside ``decision_scores_`` on the training set).
    """
    if name == "LOF":
        est = _mk(name).fit(tr)
        s = est.decision_function(te)   # higher = more anomalous (novelty mode)
        return s, None
    if name == "IsolationForest":
        est = _mk(name).fit(tr)
        s = -est.score_samples(te)      # sklearn returns neg-anomaly
        return s, None
    if name == "PCA":
        est = _mk(name).fit(tr)
        rec = est.inverse_transform(est.transform(te))
        err = ((te - rec) ** 2).mean(axis=1)
        return err, None
    est = _mk(name)
    est.fit(tr)
    if hasattr(est, "decision_function"):
        s = est.decision_function(te)   # pyod: higher = more anomalous
    elif hasattr(est, "score_samples"):
        s = -est.score_samples(te)
    else:
        s = est.predict(te).astype(float)
    return s, None


def _smooth(scores, dates, locs, window=5):
    df = pd.DataFrame({"s": scores, "d": dates, "l": locs})
    df = df.sort_values(["l", "d"])
    df["s"] = df.groupby("l")["s"].transform(
        lambda x: x.rolling(window, min_periods=1).mean())
    return df.sort_index()["s"].values


def _metrics(y, pred, score):
    return {
        "precision": precision_score(y, pred, zero_division=0),
        "recall": recall_score(y, pred, zero_division=0),
        "f1": f1_score(y, pred),
        "roc_auc": roc_auc_score(y, score) if 0 < y.sum() < len(y) else np.nan,
        "pr_auc": average_precision_score(y, score) if y.sum() > 0 else np.nan,
        "mcc": matthews_corrcoef(y, pred),
    }


def run_one(feature_cols, df, labels, tr_mask, te_mask, scale):
    X = df[feature_cols].astype(float).values
    Xtr, Xte = X[tr_mask], X[te_mask]
    mu, sd = Xtr.mean(0), Xtr.std(0, ddof=1) + 1e-9
    Xtr, Xte = (Xtr - mu) / sd, (Xte - mu) / sd
    te_dates = df.date.values[te_mask]
    te_locs = df.location.values[te_mask]
    # Only hazards with held-out positives are scored.
    haz = {hz: y_all[te_mask] for hz, y_all in labels.items()
           if y_all[te_mask].sum() > 0}
    rows = []
    for name in DETECTORS:
        # These are unsupervised detectors: the anomaly score, the smoothing and
        # the contamination threshold do not depend on the hazard label, so fit
        # each detector once per (feature set, scale) and reuse it across the
        # three hazards. Produces identical numbers to a per-hazard refit at a
        # third of the cost.
        try:
            s, _ = _fit_predict(name, Xtr, Xte)
            if scale == "smooth5":
                s = _smooth(s, te_dates, te_locs, window=C.PERSISTENCE_WINDOW)
            thr = np.quantile(s, 1 - C.CONTAMINATION)
            pred = (s >= thr).astype(int)
        except Exception as e:
            print(f"[skip-fit] {name}/{scale}: {e!r}")
            continue
        for hz, y in haz.items():
            try:
                m = _metrics(y, pred, s)
                rows.append({"hazard": hz, "detector": name, "scale": scale,
                             "n_pos": int(y.sum()), "n_test": len(y),
                             "base_rate": float(y.mean()), **m})
            except Exception as e:
                print(f"[skip] {hz}/{name}/{scale}: {e!r}")
    return rows


def main():
    p = C.DATA / "processed_enriched.csv"
    if p.exists():
        df = pd.read_csv(p, parse_dates=["date"])
        print(f"loaded enriched panel: {df.shape}")
    else:
        df = pd.read_csv(C.DATA / "processed.csv", parse_dates=["date"])
        print(f"!! using base panel only (enriched missing): {df.shape}")
    reg = pd.read_csv(C.DATA / "disaster_register.csv", parse_dates=["start", "end"])
    tr_lo, tr_hi = C.EVAL_TRAIN_YEARS
    te_lo, te_hi = C.EVAL_TEST_YEARS
    tr_mask = ((df.year >= tr_lo) & (df.year <= tr_hi)).values
    te_mask = ((df.year >= te_lo) & (df.year <= te_hi)).values
    print(f"train rows={tr_mask.sum()}  test rows={te_mask.sum()}")

    labels = build_hazard_labels(df, reg)
    for hz, yv in labels.items():
        print(f"  {hz}: pos rows overall={yv.sum()}")
        test_y = yv[te_mask]
        print(f"  {hz}: pos rows test={test_y.sum()}, rate={test_y.mean():.4f}")

    weather = list(C.DETECT_FEATURES)
    enriched = weather + [c for c in ENRICH_EXTRA if c in df.columns]
    intra = enriched + [c for c in INTRA_EXTRA if c in df.columns]
    feature_sets = [("weather", weather), ("enriched", enriched),
                    ("intraseasonal", intra)]
    inst = intra + [c for c in INST_EXTRA if c in df.columns]
    if len(inst) > len(intra):
        feature_sets.append(("instability", inst))
    radar = inst + [c for c in RADAR_EXTRA if c in df.columns]
    if len(radar) > len(inst):
        feature_sets.append(("radar", radar))
    print(f"weather cols: {len(weather)};  enriched cols: {len(enriched)};  "
          f"intraseasonal cols: {len(intra)};  "
          f"instability cols: {len(inst) if len(inst) > len(intra) else 0};  "
          f"radar cols: {len(radar) if len(radar) > len(inst) else 0}")

    all_rows = []
    for scale in ("daily", "smooth5"):
        for feat_name, cols in feature_sets:
            print(f"\n== run scale={scale} featureset={feat_name} ({len(cols)} cols) ==")
            rows = run_one(cols, df, labels, tr_mask, te_mask, scale)
            for r in rows:
                r["features"] = feat_name
            all_rows.extend(rows)
            print(f"  -> {len(rows)} results")

    out = pd.DataFrame(all_rows)
    out = out[["hazard", "detector", "features", "scale", "base_rate",
               "precision", "recall", "f1", "roc_auc", "pr_auc", "mcc",
               "n_pos", "n_test"]]
    out.to_csv(OUT, index=False)
    print(f"\nwrote {OUT.name}: {len(out)} rows")

    # Best detector per hazard x feature set x scale, ranked by ROC then PR
    summary = (out.sort_values("roc_auc", ascending=False)
                  .groupby(["hazard", "features", "scale"], as_index=False)
                  .head(1))
    print("\n=== BEST PER CELL (by ROC-AUC) ===")
    print(summary[["hazard", "features", "scale", "detector",
                   "base_rate", "f1", "roc_auc", "pr_auc"]]
          .to_string(index=False))
    (C.RESULTS / "benchmark_stratified_best.json").write_text(
        json.dumps(summary.to_dict("records"), indent=2))


if __name__ == "__main__":
    main()
