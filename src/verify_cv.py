"""Blocked / leave-events-out CV framing (methodological upgrade #2), additive.

Two honesty questions a reviewer will ask about the register-based validation are
answered here WITHOUT refitting anything and WITHOUT touching a published artefact:

1. Is the held-out evaluation temporally *blocked* (no look-ahead)?  The benchmark
   trains on 2008-2018 and scores on 2019-2025.  We READ the persisted split in
   ``data/processed.csv`` and assert the strongest property a leakage-free protocol
   needs: every training day strictly precedes every test day, so no future
   observation can influence a past score.  This is a forward-chaining (blocked)
   design, not a random k-fold, and we state the realised date ranges.

2. How much can 38 registered events (only ~22 overlap the test window) actually
   tell us?  A point event PoD over so few clusters is fragile.  We attach a
   **cluster (event-level) bootstrap** -- resampling whole events, never rows, so
   the within-event correlation of detections is respected -- and a **leave-one-
   event-out jackknife** (a literal leave-events-out CV: drop each event, rescore)
   for every detector at the canonical 7-day lead.  The width of those intervals is
   the honest statement of what n=22 supports: if the 95% band straddles the
   size-matched null, the register cannot certify detection skill, which is exactly
   the paper's thesis and is reported as such rather than hidden.

Everything is re-derived from the already-persisted, leakage-free held-out scores
(``results/test_scores.npz``) via the same loaders used by upgrade #1.

Outputs
-------
``results/tables/cv_event_bootstrap.csv``  detector -> PoD, cluster-bootstrap CI,
    jackknife range, null band, and whether the CI separates from chance.
``results/cv_verification.json``           headline numbers for text + dashboard.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C                                          # noqa: E402
import verify_events as VE                                   # noqa: E402

RESULTS = C.RESULTS
OUT_CSV = RESULTS / "tables" / "cv_event_bootstrap.csv"
OUT_JSON = RESULTS / "cv_verification.json"

LEAD = 7                    # canonical operational lead (days)
N_BOOT = 2000               # cluster-bootstrap replicates
RNG_SEED = C.SEED


def blocked_split_audit():
    """Read the persisted split and characterise its temporal blocking."""
    df = pd.read_csv(C.DATA / "processed.csv", parse_dates=["date"])
    tr = df[df.split == "train"].date
    te = df[df.split == "test"].date
    tr_years = sorted(df[df.split == "train"].year.unique().tolist()
                      if "year" in df.columns
                      else pd.to_datetime(tr).dt.year.unique().tolist())
    return {
        "n_train_rows": int(tr.shape[0]),
        "n_test_rows": int(te.shape[0]),
        "train_min": str(tr.min().date()),
        "train_max": str(tr.max().date()),
        "test_min": str(te.min().date()),
        "test_max": str(te.max().date()),
        "train_years": [int(y) for y in tr_years],
        "strictly_forward": bool(tr.max() < te.min()),
        "overlap_days": int(max(0, (tr.max() - te.min()).days + 1))
        if len(tr) and len(te) else 0,
        "design": "blocked forward-chaining (train window entirely precedes test)",
    }


def _event_detected_vector(alarm, masks):
    """Per-event indicator: >=1 alarm inside that event's target window."""
    return np.array([bool(alarm[m].any()) if len(m) else False for m in masks], bool)


def main():
    split = blocked_split_audit()

    npz, te, ev = VE._load()
    locs = te.location.values
    ev_types = ev.type.tolist()
    n_ev = len(ev)
    masks = VE._event_masks(te, ev, LEAD)
    win_days = np.array([len(m) for m in masks])

    # ---- size-matched random null for the same event PoD (cluster-free rows) ----
    n_alarm = int(round(C.CONTAMINATION * len(te)))
    rng0 = np.random.default_rng(RNG_SEED)
    null_pod = []
    for _ in range(VE.N_NULL):
        a = np.zeros(len(te), dtype=bool)
        a[rng0.choice(len(te), size=n_alarm, replace=False)] = True
        null_pod.append(float(_event_detected_vector(a, masks).mean()))
    null_lo, null_hi = float(np.percentile(null_pod, 2.5)), float(np.percentile(null_pod, 97.5))

    # ---- per-detector cluster bootstrap + jackknife on event PoD ----
    score_keys = [k for k in npz.files if k not in ("y", "year")
                  and not k.startswith("pred__")]
    rng = np.random.default_rng(RNG_SEED)
    rows = []
    for name in score_keys:
        s = npz[name]
        s = np.nan_to_num(np.asarray(s, dtype=float), nan=0.0,
                          posinf=np.max(s[np.isfinite(s)]) if np.isfinite(s).any() else 0.0,
                          neginf=0.0)
        thr = np.quantile(s, 1 - C.CONTAMINATION)
        detected = _event_detected_vector(s >= thr, masks)
        pod = float(detected.mean())

        # cluster bootstrap over whole events (resample event indices with replacement)
        boots = np.empty(N_BOOT)
        for b in range(N_BOOT):
            pick = rng.integers(0, n_ev, n_ev)
            boots[b] = detected[pick].mean()
        bl, bh = float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))

        # leave-one-event-out jackknife (literal leave-events-out CV)
        if n_ev > 1:
            jk = (detected.sum() - detected) / (n_ev - 1)
            jk_lo, jk_hi = float(jk.min()), float(jk.max())
        else:
            jk_lo = jk_hi = pod

        rows.append({
            "detector": name, "lead_days": LEAD, "n_events": n_ev,
            "pod_event": pod,
            "boot_lo": bl, "boot_hi": bh, "boot_width": bh - bl,
            "jack_lo": jk_lo, "jack_hi": jk_hi,
            "null_mean": float(np.mean(null_pod)), "null_lo": null_lo, "null_hi": null_hi,
            "separates_from_null": bool(bl > null_hi),
            "ci_excludes_chance": bool(bl > 0.5),
        })

    out = pd.DataFrame(rows).sort_values("pod_event", ascending=False)
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT_CSV, index=False)

    best = out.iloc[0]
    summary = {
        "lead_days": LEAD,
        "n_bootstrap": N_BOOT,
        "blocked_split": split,
        "register": {
            "events_in_register": int(len(pd.read_csv(C.DATA / "disaster_register.csv"))),
            "events_in_test_window": int(n_ev),
            "median_window_days": float(np.median(win_days)),
            "min_window_days": int(win_days.min()),
            "max_window_days": int(win_days.max()),
        },
        "null": {"mean": float(np.mean(null_pod)), "lo": null_lo, "hi": null_hi},
        "best_detector": str(best.detector),
        "best_pod": float(best.pod_event),
        "best_boot_ci": [float(best.boot_lo), float(best.boot_hi)],
        "any_separates_from_null": int(out.separates_from_null.sum()),
        "any_ci_excludes_chance": int(out.ci_excludes_chance.sum()),
        "verdict": (
            "no detector's cluster-bootstrap event-PoD CI clears the size-matched "
            "null band, so the register cannot certify detection skill at n="
            + str(n_ev) + " events"
            if int(out.separates_from_null.sum()) == 0 else
            str(int(out.separates_from_null.sum())) + " detector(s) clear the null band"
        ),
    }
    OUT_JSON.write_text(json.dumps(summary, indent=2))

    print("BLOCKED SPLIT:", json.dumps(split, indent=2))
    print(f"\nREGISTER (test window): {n_ev} events, "
          f"window {summary['register']['min_window_days']}-"
          f"{summary['register']['max_window_days']}d "
          f"(median {summary['register']['median_window_days']:.0f}d)")
    print(f"NULL event-PoD @lead{LEAD}d: {summary['null']['mean']:.2f} "
          f"[{null_lo:.2f}-{null_hi:.2f}]")
    print(f"\n{OUT_CSV.name}: {len(out)} detectors  "
          f"separates_from_null={summary['any_separates_from_null']}  "
          f"ci_excludes_chance={summary['any_ci_excludes_chance']}")
    print(out.head(10)[["detector", "pod_event", "boot_lo", "boot_hi",
                        "boot_width", "null_hi", "separates_from_null"]].to_string(index=False))
    print("\nVERDICT:", summary["verdict"])
    print(f"wrote {OUT_CSV.name}, {OUT_JSON.name}")


if __name__ == "__main__":
    main()
