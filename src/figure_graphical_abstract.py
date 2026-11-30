"""Draw the graphical abstract submitted with the venue packages.

Every value printed on the figure is read from a released artefact in ``results/``
or ``data/``, the same way the article's own figures are drawn: a graphical
abstract that repeats a number the pipeline no longer produces is worse than none,
because it is the first thing an editor looks at and nothing in a caption forces
anybody to check it.

The layout is fixed at 6.5 x 2.7 in and saved without a tight bbox, so the PNG is
exactly 1950 x 810 px at config.FIG_DPI (300): Environmental Modelling & Software
requires a graphical abstract "at least 1328 pixels wide, with the longest side
horizontal, and is readable at a width of 13 cm", and the same specification is what
Climate Risk Management and the International Journal of Disaster Risk Reduction list
as encouraged. Readable at 13 cm is the binding constraint, so the script measures
every text artist against the panel it sits in and refuses to write a file whose text
overflows the canvas: at 16.51 cm wide the 9 pt body text lands at 7.1 pt and the 8 pt
source note at 6.3 pt when the journal reproduces the figure at 13 cm.

Run after the benchmark, null, event-audit and trend stages, i.e. anywhere in the
last third of ``python run_all.py``.
"""
import csv
import json
import statistics
import sys
import warnings
from datetime import date
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C                                          # noqa: E402

plt.rcParams.update({"font.size": 9, "font.family": "DejaVu Sans"})

INK = "#22303c"
PIPE = "#2c7fb8"
NULL = "#b2182b"
SUPPORT = "#238b45"
PAPER = "#f7f9fb"
EN = "\u2013"                                  # ranges, as the article sets them


def _d(s: str) -> date:
    y, m, dd = (int(x) for x in s.strip().split("-"))
    return date(y, m, dd)


def facts() -> dict:
    """Everything the figure prints, straight from the artefacts."""
    with open(C.RESULTS / "benchmark.csv", newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    ae = ("LSTMAE", "TransformerAE")
    nonseq = [r for r in rows if r["detector"] not in ae]
    roc = [float(r["roc_auc"]) for r in nonseq]
    pr = [float(r["pr_auc"]) for r in nonseq]
    best_recall = max(float(r["recall"]) for r in rows)

    rn = json.loads((C.RESULTS / "random_null.json").read_text(encoding="utf-8"))
    ratios = sorted(float(v["ratio_vs_null"]) for k, v in rn["detectors"].items()
                    if k in ae)

    with open(C.DATA / "disaster_register.csv", newline="", encoding="utf-8") as fh:
        reg = list(csv.DictReader(fh))
    spans = [(_d(r["end"]) - _d(r["start"])).days + 1 for r in reg]
    drought_spans = [(_d(r["end"]) - _d(r["start"])).days + 1 for r in reg
                     if r["type"].strip().lower() == "drought"]
    types = {}
    for r in reg:
        types[r["type"].strip().lower()] = types.get(r["type"].strip().lower(), 0) + 1

    with open(C.RESULTS / "tables" / "event_recall.csv",
              newline="", encoding="utf-8") as fh:
        recall = list(csv.DictReader(fh))
    hits = sum(1 for r in recall if r["detected"] == "True")

    fr = json.loads((C.RESULTS / "friedman.json").read_text(encoding="utf-8"))
    ms = json.loads((C.RESULTS / "meteostat_summary.json").read_text(encoding="utf-8"))
    ey = json.loads((C.RESULTS / "wb_climate_check.json").read_text(
        encoding="utf-8"))["precip_normal_check"]["era5_years"]
    cv = json.loads((C.RESULTS / "district_coverage.json").read_text(encoding="utf-8"))
    dr = json.loads((C.RESULTS / "drought_summary.json").read_text(encoding="utf-8"))
    bh = [k for k, v in rn["detectors"].items()
          if k not in ae and float(v["bh_q"]) < 0.05]
    return {
        "n_det": len(rows),
        "roc": (min(roc), max(roc)),
        "pr": (min(pr), max(pr)),
        "br": float(rn["base_rate"]),
        "null_f1": float(rn["pooled"]["mean"]),
        "ratio": (min(ratios), max(ratios)),
        "n_events": len(reg),
        "types": types,
        "med_window": int(statistics.median(spans)),
        "drought_window": int(statistics.median(drought_spans)),
        "n_bh": len(bh),
        "n_nonseq": len(nonseq),
        "miss": 100.0 * (1.0 - best_recall),
        "cov": 100.0 * hits / len(recall),
        "train_to": int(C.EVAL_TRAIN_YEARS[1]),
        "test_from": int(fr["years"][0]),
        "test_to": int(fr["years"][-1]),
        "n_era5": int(ey[1]) - int(ey[0]) + 1,
        "n_dist": int(cv["districts_analysed"]),
        "insitu_yr": int(ms["years_covered"]),
        "drought": (int(dr["register_droughts_with_spei_le_minus1"]),
                    int(dr["register_droughts_checked"])),
    }


def box(ax, x, w, head, lines, colour, placed):
    """Draw one panel and register every artist it owns, for the fit check."""
    ax.add_patch(FancyBboxPatch((x, 16), w, 64, boxstyle="round,pad=0.6,rounding_size=1.8",
                                linewidth=1.1, edgecolor=colour, facecolor=PAPER))
    placed.append((ax.text(x + w / 2, 75, head, ha="center", va="center", fontsize=11,
                           fontweight="bold", color=colour), x, x + w, 16, 80))
    for i, ln in enumerate(lines):
        placed.append((ax.text(x + 1.6, 66 - i * 6.6, ln, ha="left", va="center",
                               fontsize=9, color=INK), x, x + w, 16, 80))


def check_layout(fig, ax, placed):
    """Return every text artist that does not fit the space it was given.

    Matplotlib will happily draw overflowing text and, with a tight bbox, grow the
    canvas to hold it; the second failure is the one that matters here, because an
    over-wide canvas silently lowers the effective type size below the "readable at a
    width of 13 cm" the venue asks for. So the figure is measured, in pixels, against
    its own panels before it is written.
    """
    rend = fig.canvas.get_renderer()
    W, H = fig.canvas.get_width_height()
    bad = []
    for t, x0, x1, y0, y1 in placed:
        bb = t.get_window_extent(renderer=rend)
        if x0 is None:                                      # full-width line
            if bb.x0 < 0 or bb.x1 > W or bb.y0 < 0 or bb.y1 > H:
                bad.append(f"{t.get_text()[:34]!r}: runs outside the canvas")
            continue
        left, right = ax.transData.transform([[x0 + 1.6, 0], [x1 - 1.6, 0]])[:, 0]
        low, high = ax.transData.transform([[0, y0 + 0.6], [0, y1 - 0.6]])[:, 1]
        if bb.x0 < left - 0.5 or bb.x1 > right + 0.5:
            bad.append(f"{t.get_text()[:34]!r}: {bb.x1 - bb.x0:.0f} px wide, "
                       f"panel allows {right - left:.0f} px")
        if bb.y0 < low - 0.5 or bb.y1 > high + 0.5:
            bad.append(f"{t.get_text()[:34]!r}: sits outside its panel vertically "
                       f"({bb.y0:.0f}-{bb.y1:.0f} px, panel {low:.0f}-{high:.0f})")
    return bad


def main() -> None:
    f = facts()
    types = f["types"]
    fig, ax = plt.subplots(figsize=(6.5, 2.7))
    fig.subplots_adjust(left=0, right=1, bottom=0, top=1)    # the axes *are* the canvas
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")
    placed = []

    for dy, ln in enumerate([
            "A released national climate-anomaly system for Uganda,",
            "scored against its own disaster record"]):
        placed.append((ax.text(50, 94 - dy * 7, ln, ha="center", va="center",
                               fontsize=11.5, fontweight="bold", color=INK),
                       None, None, None, None))

    box(ax, 0.8, 31, "Built", [
        f"ERA5 daily, {f['n_era5']} yr,",
        f"{f['n_dist']} districts,",
        f"{f['n_det']} detectors,",
        f"fit to {f['train_to']},",
        f"scored {f['test_from']}{EN}{f['test_to']}",
        f"{f['n_events']} disasters held",
        "out:",
        f"({types.get('flood', 0)}F {types.get('landslide', 0)}L "
        f"{types.get('drought', 0)}D)",
    ], PIPE, placed)

    box(ax, 34.5, 31, "Measured skill", [
        "Cross-sectional:",
        f"ROC-AUC {f['roc'][0]:.3f}{EN}{f['roc'][1]:.3f}",
        "(chance = 0.5),",
        f"PR-AUC {f['pr'][0]:.3f}{EN}{f['pr'][1]:.3f}",
        f"base rate {f['br']:.4f}",
        f"{f['n_bh']} of {f['n_nonseq']} beat a 5%",
        "random null at q < 0.05",
        f"deep AE {f['ratio'][0]:.2f}{EN}{f['ratio'][1]:.2f}x null",
    ], NULL, placed)

    box(ax, 68.2, 31, "What holds up", [
        f"{f['cov']:.1f}% of registered",
        "windows touched, but",
        f"the median spans only",
        f"{f['med_window']} days (droughts",
        f"{f['drought_window']}), so the budget",
        "lands inside by design.",
        f"{f['insitu_yr']}-yr in-situ record",
        f"warms; SPI/SPEI back {f['drought'][0]}/{f['drought'][1]}",
    ], SUPPORT, placed)

    for x0 in (31.8, 65.5):
        ax.add_patch(FancyArrowPatch((x0 + 0.4, 48), (x0 + 2.3, 48), mutation_scale=13,
                                     linewidth=1.2, color="#5b6b78",
                                     arrowstyle="-|>", shrinkA=0, shrinkB=0))

    for i, (txt, size, col) in enumerate([
            (f"The best of {f['n_det']} detectors misses {f['miss']:.1f}% of "
             "disaster days:", 9, INK),
            ("weather-only daily anomaly detection is a prioritisation layer, "
             "not an event-level warning.", 9, INK),
            ("Pipeline, disaster register, indices and dashboard released under the "
             "MIT licence.", 8, "#5b6b78"),
    ]):
        placed.append((ax.text(50, 12.5 - i * 5.0, txt, ha="center", va="center",
                               fontsize=size, style="italic" if i == 0 else "normal",
                               color=col), None, None, None, None))

    bad = check_layout(fig, ax, placed)
    if bad:
        for b in bad:
            print(f"[ga] LAYOUT: {b}")
        raise SystemExit("[ga] the graphical abstract does not fit its own canvas; "
                         "shorten the lines above rather than widening the figure")

    written = C.save_figure(fig, "graphical_abstract", tight=False)
    for p in written:
        print(f"[fig] {p}")


if __name__ == "__main__":
    main()
