"""Event-level, lead-time warning verification (methodological upgrade #1).

The published RQ1 benchmark scores *per-day* metrics (ROC-AUC, PR-AUC, F1 at a
5% budget). That framing structurally punishes a correct-but-early or
correct-but-narrow detection, because a registered window spans weeks while the
weather that mattered spans days -- the paper's own "label granularity" caveat.
Warning practice measures something else: **at what lead time, if ever, does the
system raise at least one alarm before/inside an event?**  That is the
probability-of-detection / false-alarm-ratio / critical-success-index family
used by operational early-warning verification (e.g. the LEWS review cited as
guzzetti2020), and it is scored here against a size-matched random null exactly
as the rest of the paper does.

This module is a *pure re-scoring* of the already-persisted, leakage-free held-
out scores (``results/test_scores.npz``) against ``data/disaster_register.csv``.
It refits nothing and touches no published artefact, so the 26-row benchmark, the
240-cell stratified grid and the 74/74 release gate are all unchanged.

Outputs
-------
``results/tables/event_verification.csv``
    detector x scale x hazard x lead_days  ->  event PoD, day-level FAR/CSI/bias,
    the size-matched random-null PoD band, and the detection-minus-null skill.
``results/event_verification.json``
    headline numbers for the manuscript and dashboard.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C                                          # noqa: E402

RESULTS = C.RESULTS
OUT_CSV = RESULTS / "tables" / "event_verification.csv"
OUT_JSON = RESULTS / "event_verification.json"

LEADS = (0, 3, 7, 14, 30)          # days of allowed advance warning
HAZARDS = ("Flood", "Landslide", "Drought")
N_NULL = 200                        # random-null replicates


def _persist(scores, locs, window):
    out = np.empty(len(scores))
    for L in np.unique(locs):
        m = locs == L
        idx = np.where(m)[0]
        out[idx] = pd.Series(scores[m]).rolling(window, center=True,
                                                min_periods=1).mean().values
    return out


def _load():
    npz = np.load(RESULTS / "test_scores.npz", allow_pickle=True)
    df = pd.read_csv(C.DATA / "processed.csv", parse_dates=["date"])
    te = df[df.split == "test"].reset_index(drop=True)
    if len(te) != len(npz["y"]):
        raise SystemExit(f"alignment error: test rows {len(te)} != npz {len(npz['y'])}")
    reg = pd.read_csv(C.DATA / "disaster_register.csv", parse_dates=["start", "end"])
    lo, hi = te.date.min(), te.date.max()
    ev = reg[(reg.end >= lo) & (reg.start <= hi)].reset_index(drop=True)
    return npz, te, ev


def _event_masks(te, ev, lead):
    """Row-index sets: for each event, the test rows in its regions whose date
    falls in [start - lead, end] (the target window a warning must hit)."""
    dates = te.date.values
    regions = te.region.values
    masks = []
    for _, e in ev.iterrows():
        regs = set(str(e.regions).split(";"))
        w0 = np.datetime64(pd.Timestamp(e.start) - pd.Timedelta(days=lead))
        w1 = np.datetime64(e.end)
        inwin = (dates >= w0) & (dates <= w1) & np.isin(regions, list(regs))
        masks.append(np.where(inwin)[0])
    return masks


def _pod_from_alarm(alarm, masks, ev_types):
    """Event-based PoD: fraction of events with >=1 alarm in their window, for
    all events and per hazard."""
    detected = np.array([bool(alarm[m].any()) if len(m) else False
                         for m in masks])
    types = np.array(ev_types)
    out = {"All": float(detected.mean())}
    for hz in HAZARDS:
        sel = types == hz
        if sel.any():
            out[hz] = float(detected[sel].mean())
        else:
            out[hz] = float("nan")
    return out, detected


def _day_contingency(alarm, observed):
    """Day-level contingency over the union of event target windows."""
    hits = int((alarm & observed).sum())
    misses = int((~alarm & observed).sum())
    false = int((alarm & ~observed).sum())
    pod = hits / (hits + misses) if (hits + misses) else float("nan")
    far = false / (hits + false) if (hits + false) else float("nan")
    csi = hits / (hits + misses + false) if (hits + misses + false) else float("nan")
    bias = (hits + false) / (hits + misses) if (hits + misses) else float("nan")
    return dict(pod_day=pod, far=far, csi=csi, bias=bias, hits=hits,
                misses=misses, false=false)


def main():
    npz, te, ev = _load()
    locs = te.location.values
    ev_types = ev.type.tolist()
    n_alarm_canon = int(round((1 - C.CONTAMINATION) * 0 + C.CONTAMINATION * len(te)))
    n_alarm_canon = int(round(C.CONTAMINATION * len(te)))

    # Precompute masks / observed-union per lead once.
    masks_by_lead, observed_by_lead = {}, {}
    for lead in LEADS:
        masks = _event_masks(te, ev, lead)
        masks_by_lead[lead] = masks
        obs = np.zeros(len(te), dtype=bool)
        for m in masks:
            obs[m] = True
        observed_by_lead[lead] = obs

    # ---- single size-matched random null (same alarm budget) ----
    rng = np.random.default_rng(C.SEED)
    null = {lead: {"pod": {k: [] for k in ("All",) + HAZARDS}, "csi": []}
            for lead in LEADS}
    for lead in LEADS:
        for _ in range(N_NULL):
            alarm = np.zeros(len(te), dtype=bool)
            alarm[rng.choice(len(te), size=n_alarm_canon, replace=False)] = True
            pod, _ = _pod_from_alarm(alarm, masks_by_lead[lead], ev_types)
            for k in pod:
                null[lead]["pod"][k].append(pod[k])
            null[lead]["csi"].append(_day_contingency(alarm, observed_by_lead[lead])["csi"])

    score_keys = [k for k in npz.files if k not in
                  ("y", "year") and not k.startswith("pred__")]
    rows = []
    for name in score_keys:
        s = npz[name]
        s = np.nan_to_num(np.asarray(s, dtype=float), nan=0.0,
                          posinf=np.max(s[np.isfinite(s)]) if np.isfinite(s).any() else 0.0,
                          neginf=0.0)
        for scale in ("daily", "persist"):
            ss = _persist(s, locs, C.PERSISTENCE_WINDOW) if scale == "persist" else s
            thr = np.quantile(ss, 1 - C.CONTAMINATION)
            alarm = ss >= thr
            for lead in LEADS:
                pod, _ = _pod_from_alarm(alarm, masks_by_lead[lead], ev_types)
                day = _day_contingency(alarm, observed_by_lead[lead])
                for hz in ("All",) + HAZARDS:
                    nd = sum(1 for t in ev_types if hz == "All" or t == hz)
                    if hz not in ("All",) and nd == 0:
                        continue
                    nband = np.array(null[lead]["pod"][hz])
                    rows.append({
                        "detector": name, "scale": scale, "hazard": hz,
                        "lead_days": lead, "n_events": nd,
                        "pod_event": pod[hz],
                        "pod_null_mean": float(np.mean(nband)),
                        "pod_null_lo": float(np.percentile(nband, 2.5)),
                        "pod_null_hi": float(np.percentile(nband, 97.5)),
                        "pod_skill": pod[hz] - float(np.mean(nband)),
                        "far": day["far"], "csi": day["csi"], "bias": day["bias"],
                        "alarm_rate": float(alarm.mean()),
                    })

    out = pd.DataFrame(rows)
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT_CSV, index=False)
    print(f"wrote {OUT_CSV.name}: {len(out)} rows "
          f"({len(score_keys)} detectors x 2 scales x 4 hazard x {len(LEADS)} leads)")

    # ---- headline: best event PoD per hazard vs null, and whether it beats null ----
    summary = {"leads": list(LEADS), "n_events_by_hazard":
               {hz: sum(1 for t in ev_types if t == hz) for hz in HAZARDS},
               "n_null_replicates": N_NULL, "alarm_budget": C.CONTAMINATION,
               "cells": {}}
    for hz in ("All",) + HAZARDS:
        sub = out[out.hazard == hz]
        best = (sub.sort_values("pod_event", ascending=False)
                    .drop_duplicates("lead_days").sort_values("lead_days"))
        recs = best[["lead_days", "detector", "scale", "pod_event",
                     "pod_null_mean", "pod_null_lo", "pod_null_hi", "pod_skill",
                     "far", "csi"]].to_dict("records")
        sig = sub[sub["pod_event"] > sub["pod_null_hi"]]
        summary["cells"][hz] = {
            "records": recs,
            "n_events": int(sum(1 for t in ev_types if hz == "All" or t == hz)),
            "beats_null_any_lead": bool(len(sig)),
            "max_pod_event": float(sub["pod_event"].max()),
            "max_pod_skill": float(sub["pod_skill"].max()),
        }

    OUT_JSON.write_text(json.dumps(summary, indent=2))
    print(f"wrote {OUT_JSON.name}")

    print("\n=== BEST EVENT PoD BY HAZARD AND LEAD (detector vs size-matched null) ===")
    for hz in ("All",) + HAZARDS:
        c = summary["cells"][hz]
        print(f"\n[{hz}]  n_events={c['n_events']}  "
              f"beats_null_any_lead={c['beats_null_any_lead']}")
        for r in c["records"]:
            star = "  (beats null)" if r["pod_event"] > r["pod_null_hi"] else ""
            print(f"  lead{r['lead_days']:>3}d  {r['detector']:20s} {r['scale']:7s} "
                  f"PoD={r['pod_event']:.2f}  null={r['pod_null_mean']:.2f}"
                  f"[{r['pod_null_lo']:.2f}-{r['pod_null_hi']:.2f}]  "
                  f"skill={r['pod_skill']:+.2f}  FAR={r['far']:.2f} CSI={r['csi']:.3f}{star}")
    print("\nBeats the 95% null band at any lead?  "
          + ", ".join(f"{hz}={summary['cells'][hz]['beats_null_any_lead']}"
                      for hz in ("All",) + HAZARDS))


if __name__ == "__main__":
    main()
