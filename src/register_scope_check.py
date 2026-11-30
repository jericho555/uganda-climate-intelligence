"""What would change if the disaster register followed its own sources?

``data/register_provenance.json`` discloses that two of the six 2024--2025 rows are
wider than the records that cite them:

* UG-033 carries a ``Northern`` label that no retrieved report names among the
  April--May 2024 flood districts (it is derived from the index surface);
* UG-036 brackets the whole calendar year 2024, while the cited FEWS NET bulletin
  documents a March--May meteorological drought over West Nile, Lango and Acholi.

Both rows were left exactly as published, because every figure, table and headline
in the manuscript was computed with them. That is a defensible choice only if the
rows are not load-bearing, so this module MEASURES the alternative instead of
arguing about it: it rebuilds the register with each disclosure applied and reports
what happens to the numbers the paper quotes.

It changes nothing else. No committed result, table or figure is re-derived here --
the published values stay the values the released register produced, and this
artefact bounds the cost of a change that was not made. Before any variant is
scored, the baseline is required to REPRODUCE the persisted artefacts (the label
column, ``results/tables/event_recall.csv``, ``results/random_null.json`` base rate
and the ``results/drought_summary.json`` corroboration set); if it cannot, the
module aborts rather than describe a pipeline that no longer exists.

Inputs (all persisted):
  data/full_ensemble.csv        location, region, date, is_anomaly, label_event,
                                ens_score and the per-feature z columns
  data/disaster_register.csv    the released 38 rows
  data/register_provenance.json which rows are wider, and the machine-readable
                                alternative for each
  results/tables/spei_era5.csv  district-month SPEI3/SPI6 for the drought criterion

Run:  python src/register_scope_check.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C
from config import RESULTS
from collect_results import event_recall_leadtime
from ucasi import event_ucasi

ZCOLS = [f"{f}_z" for f in C.FEATURES]

# The three alternatives worth measuring: each disclosure on its own, then both.
VARIANTS = {
    "drop_UG-033_Northern": {"regions": True, "window": False},
    "narrow_UG-036_to_documented_MAM": {"regions": False, "window": True},
    "both_narrowed": {"regions": True, "window": True},
}


def alternates(prov):
    """Read the machine-readable narrowing implied by each provenance disclosure.

    A row flagged as wider without an alternative is a disclosure no one can act
    on, so it raises rather than being skipped.
    """
    out = {}
    for eid, rec in (prov.get("events") or {}).items():
        d = rec.get("index_derived") or {}
        a = {}
        if d.get("regions"):
            a["drop_regions"] = sorted(str(r) for r in d["regions"])
        w = (rec.get("supports") or {}).get("documented_window") or {}
        if d.get("window"):
            if not (w.get("start") and w.get("end")):
                raise SystemExit(
                    "%s: provenance says the window is wider than its source but "
                    "gives no supports.documented_window to narrow it to" % eid)
            a["window"] = [str(w["start"]), str(w["end"])]
        elif w.get("start"):
            a["window"] = [str(w["start"]), str(w["end"])]
        if a:
            out[eid] = a
    if not out:
        raise SystemExit("no register row is flagged as wider than its source: "
                         "this module has nothing to measure")
    return out


def variant_register(reg, alts, do_regions, do_window):
    """Apply the named alternates and return (register, per-row changes)."""
    out = reg.copy()
    changed = []
    for eid, a in sorted(alts.items()):
        hit = out.index[out.event_id == eid]
        if not len(hit):
            raise SystemExit("provenance names %s, the register has no such row" % eid)
        i = hit[0]
        before = {"regions": out.at[i, "regions"],
                  "start": str(out.at[i, "start"].date()),
                  "end": str(out.at[i, "end"].date())}
        if do_regions and a.get("drop_regions"):
            keep = [r.strip() for r in str(out.at[i, "regions"]).split(";")
                    if r.strip() and r.strip() not in a["drop_regions"]]
            if not keep:
                raise SystemExit("%s: dropping %s empties the region list"
                                 % (eid, a["drop_regions"]))
            out.at[i, "regions"] = ";".join(keep)
        if do_window and a.get("window"):
            out.at[i, "start"] = pd.Timestamp(a["window"][0])
            out.at[i, "end"] = pd.Timestamp(a["window"][1])
        after = {"regions": out.at[i, "regions"],
                 "start": str(out.at[i, "start"].date()),
                 "end": str(out.at[i, "end"].date())}
        if after != before:
            changed.append({"event_id": eid, "before": before, "after": after})
    return out, changed


def exposure_labels(df, reg):
    """Replicate preprocess.add_labels(): 1 where (date, region) is in a window."""
    lab = np.zeros(len(df), dtype=int)
    for _, e in reg.iterrows():
        regs = set(str(e.regions).split(";"))
        lab[((df.date >= e.start) & (df.date <= e.end)
             & df.region.isin(regs)).values] = 1
    return lab


def drought_check(es, reg):
    """Replicate drought_indices' register-drought criterion on a given register.

    Rounded to two decimals before the comparison, exactly as drought_indices
    stores it: the published 4-of-5 count is a count of rounded minima.
    """
    dr = reg[reg["type"].str.lower().str.contains("drought", na=False)]
    m = es.copy()
    m["month"] = pd.to_datetime(m["month"])
    rows = []
    for _, e in dr.iterrows():
        regs = [r.strip() for r in str(e.regions).split(";") if r.strip()]
        win = m[(m.month >= e.start.to_period("M").to_timestamp())
                & (m.month <= e.end.to_period("M").to_timestamp())
                & (m.region.isin(regs))]
        if not len(win):
            rows.append(dict(event=e.event_id, regions=";".join(regs),
                             n_district_months=0, min_SPEI3=None, min_SPI6=None,
                             matched=False))
            continue
        s3 = pd.to_numeric(win["SPEI3"], errors="coerce")
        s6 = pd.to_numeric(win["SPI6"], errors="coerce")
        mn3 = round(float(np.nanmin(s3)), 2) if s3.notna().any() else None
        mn6 = round(float(np.nanmin(s6)), 2) if s6.notna().any() else None
        rows.append(dict(event=e.event_id, regions=";".join(regs),
                         n_district_months=int(len(win)),
                         min_SPEI3=mn3, min_SPI6=mn6,
                         matched=bool((mn3 is not None and mn3 <= -1.0)
                                      or (mn6 is not None and mn6 <= -1.0))))
    matched = [r["event"] for r in rows if r["matched"]]
    return {"n_checked": len(rows), "n_matched": len(matched),
            "matched": matched,
            "missed": [r["event"] for r in rows if not r["matched"]],
            "rows": rows}


def metrics(df, reg, es):
    """Every published quantity that a register row can touch, recomputed."""
    lab = exposure_labels(df, reg)
    ev, st = event_recall_leadtime(df, reg)
    u, _ = event_ucasi(df, reg)
    dc = drought_check(es, reg)
    test = ((df.date.dt.year >= C.EVAL_TEST_YEARS[0])
            & (df.date.dt.year <= C.EVAL_TEST_YEARS[1])).values
    ev_det = ev.set_index("event_id").detected.astype(bool)
    u = u.sort_values("UCASI", ascending=False).reset_index(drop=True)
    u["rank"] = np.arange(1, len(u) + 1)
    return {
        "panel_rows": int(len(df)),
        "labelled_positive_district_days": int(lab.sum()),
        "labelled_positive_share": round(float(lab.mean()), 6),
        "test_partition_rows": int(test.sum()),
        "test_partition_positive_rate": round(float(lab[test].mean()), 6),
        "window_coverage_of_register": round(float(st["event_recall"]), 6),
        "events_detected": int(ev_det.sum()),
        "events_total": int(len(ev)),
        "events_missed": sorted(ev.loc[~ev.detected.astype(bool), "event_id"]),
        "detection_by_type": {k: round(float(v), 4)
                              for k, v in st["event_recall_by_type"].items()},
        "median_lead_time_days": st["median_lead_time_days"],
        "pct_early_warning_ge3d": st["pct_early_warning_ge3d"],
        "drought_corroboration": "%d of %d" % (dc["n_matched"], dc["n_checked"]),
        "drought": dc,
        "ucasi_top3": [{"event_id": r.event_id, "UCASI": float(r.UCASI),
                        "severity": str(r.severity)} for _, r in u.head(3).iterrows()],
        "ucasi": {r.event_id: {"UCASI": float(r.UCASI), "rank": int(r["rank"]),
                               "severity": str(r.severity),
                               "anomaly_days": int(r.anomaly_days),
                               "districts_affected": int(r.districts_affected)}
                  for _, r in u.iterrows()},
    }


def main(verbose=True):
    alts = alternates(json.loads((C.DATA / "register_provenance.json")
                                 .read_text(encoding="utf-8")))
    need = {"date", "region", "location", "is_anomaly", "label_event", "ens_score"}
    cols = pd.read_csv(C.DATA / "full_ensemble.csv", nrows=0).columns.tolist()
    missing = sorted((need | set(ZCOLS)) - set(cols))
    if missing:
        raise SystemExit("full_ensemble.csv lacks %s" % missing)
    df = pd.read_csv(C.DATA / "full_ensemble.csv", parse_dates=["date"],
                     usecols=["location", "region", "date", "is_anomaly",
                              "label_event", "ens_score"] + ZCOLS,
                     low_memory=False)
    reg = pd.read_csv(C.DATA / "disaster_register.csv", parse_dates=["start", "end"])
    reg["regions"] = reg["regions"].fillna("").astype(str)
    es = pd.read_csv(RESULTS / "tables" / "spei_era5.csv")

    base = metrics(df, reg, es)

    # ---- replication guards: the variant analysis must sit on the released run ----
    agree = float((exposure_labels(df, reg) == df.label_event.values).mean())
    if agree < 0.99:
        raise SystemExit("recomputed labels disagree with the persisted label_event "
                         "on %.2f%% of rows: this check no longer describes the "
                         "pipeline" % (100 * (1 - agree)))
    persisted = pd.read_csv(RESULTS / "tables" / "event_recall.csv",
                            parse_dates=["start"])
    if persisted.event_id.tolist() != reg.event_id.tolist():
        raise SystemExit("event_recall.csv is not keyed to the released register")
    ev_base, _ = event_recall_leadtime(df, reg)
    flips = (ev_base.set_index("event_id").detected.astype(bool).values
             != persisted.set_index("event_id").loc[
                 ev_base.event_id, "detected"].astype(bool).values)
    if flips.any():
        raise SystemExit("recomputed detection disagrees with event_recall.csv on "
                         "%d rows" % int(flips.sum()))
    rn = json.loads((RESULTS / "random_null.json").read_text(encoding="utf-8"))
    if abs(base["test_partition_positive_rate"] - rn["base_rate"]) > 5e-5:
        raise SystemExit("recomputed test base rate %.6f is not the released %.6f"
                         % (base["test_partition_positive_rate"], rn["base_rate"]))
    ds = json.loads((RESULTS / "drought_summary.json").read_text(encoding="utf-8"))
    if sorted(base["drought"]["matched"]) != sorted(ds["register_droughts_matched"]):
        raise SystemExit("recomputed drought corroboration %s is not the released %s"
                         % (base["drought"]["matched"], ds["register_droughts_matched"]))

    variants, deltas = {}, {}
    for name, do in VARIANTS.items():
        vreg, changed = variant_register(reg, alts, do["regions"], do["window"])
        if not changed:
            raise SystemExit("variant %s applied no change" % name)
        v = metrics(df, vreg, es)
        variants[name] = {"rows_changed": changed, "metrics": v}
        moved = []
        for eid in v["ucasi"]:
            b = base["ucasi"].get(eid)
            if b is None:
                continue
            n = v["ucasi"][eid]
            if (round(b["UCASI"], 1) != round(n["UCASI"], 1)
                    or b["rank"] != n["rank"] or b["severity"] != n["severity"]):
                moved.append({"event_id": eid,
                              "ucasi": [b["UCASI"], n["UCASI"]],
                              "rank": [b["rank"], n["rank"]],
                              "severity": [b["severity"], n["severity"]]})
        for eid in base["ucasi"]:
            if eid not in v["ucasi"]:
                moved.append({"event_id": eid, "ucasi": [base["ucasi"][eid]["UCASI"], None],
                              "rank": [base["ucasi"][eid]["rank"], None],
                              "severity": [base["ucasi"][eid]["severity"], None]})
        deltas[name] = {
            "window_coverage_delta": round(v["window_coverage_of_register"]
                                           - base["window_coverage_of_register"], 6),
            "events_detected_delta": v["events_detected"] - base["events_detected"],
            "events_newly_missed": sorted(set(base["events_missed"])
                                          ^ set(v["events_missed"])),
            "test_positive_rate_delta": round(v["test_partition_positive_rate"]
                                              - base["test_partition_positive_rate"], 6),
            "labelled_positive_delta": v["labelled_positive_district_days"]
                                       - base["labelled_positive_district_days"],
            "drought_corroboration_changed":
                v["drought_corroboration"] != base["drought_corroboration"],
            "median_lead_time_days": [base["median_lead_time_days"],
                                      v["median_lead_time_days"]],
            "top3_order_changed": [r["event_id"] for r in v["ucasi_top3"]] != \
                                  [r["event_id"] for r in base["ucasi_top3"]],
            "max_abs_ucasi_shift": max((abs(m["ucasi"][1] - m["ucasi"][0])
                                        for m in moved if m["ucasi"][1] is not None),
                                       default=0.0),
            "events_whose_ucasi_or_rank_or_band_moved": moved,
        }

    flagged = sorted(alts)
    out = {
        "question": ("what the published numbers would become if the register were "
                     "narrowed to what its sources document"),
        "rows_flagged_wider_than_source": flagged,
        "alternates": alts,
        "baseline_replication": {
            "label_agreement_with_persisted": round(agree, 6),
            "event_recall_rows_reproduced": True,
            "test_base_rate_matches_random_null": True,
            "drought_corroboration_matches_summary": True,
        },
        "baseline": base,
        "variants": variants,
        "deltas_vs_baseline": deltas,
        "headline_values_at_stake": {
            "window_coverage_of_register": base["window_coverage_of_register"],
            "test_partition_positive_rate": base["test_partition_positive_rate"],
            "drought_corroboration": base["drought_corroboration"],
            "ucasi_of_flagged_rows": {e: base["ucasi"].get(e) for e in flagged},
        },
        "decision": ("the register is released as published; the narrowing was "
                     "measured, not applied"),
        "note": ("Measured on persisted artefacts only. No committed result, table "
                 "or figure was re-derived: the published numbers were produced "
                 "with the register as released."),
    }
    p = RESULTS / "register_scope_sensitivity.json"
    p.write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")
    if verbose:
        print("wrote %s" % p.relative_to(C.ROOT))
        print("  baseline: coverage %.4f (%d/%d events), test base rate %.6f, "
              "droughts %s" % (base["window_coverage_of_register"],
                               base["events_detected"], base["events_total"],
                               base["test_partition_positive_rate"],
                               base["drought_corroboration"]))
        for name in VARIANTS:
            d = deltas[name]
            print("  %-32s coverage %+.4f, detected %+d, base rate %+.6f, "
                  "droughts %s, top3 reordered: %s, max UCASI shift %.1f"
                  % (name, d["window_coverage_delta"], d["events_detected_delta"],
                     d["test_positive_rate_delta"],
                     "changed" if d["drought_corroboration_changed"] else "4 of 5",
                     d["top3_order_changed"], d["max_abs_ucasi_shift"]))
    return out


if __name__ == "__main__":
    main()
