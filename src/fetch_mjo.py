"""Fetch the NOAA PSL OLR-based MJO Index (OMI) as a national intraseasonal layer.

The stratified RQ1b benchmark found landslides "most detectable" but only because
Ugandan landslide reports are locked to the long rains -- a seasonal artefact, not
skill. A genuine precursor must vary *within* the wet season. The Madden-Julian
Oscillation is exactly that: a 30-90 day eastward-moving envelope of convection
that modulates East African extreme rainfall on sub-seasonal time scales.

We use the PSL OMI (Kiladis/Matera OLR-based MJO index), a daily, all-year,
near-real-time series (1991-present) that spans the full train (2008-2018) and
held-out test (2019-2025) window. It is a single global index, so on join it is
common to every district on a given date -- which is the point: it carries an
intraseasonal phase signal the calendar-month climatology cannot.

Output: ``data/mjo_index.csv`` with
  date, mjo_pc1, mjo_pc2, mjo_amp, mjo_phase, ea_active
"""
import sys
import math
import ssl
import urllib.request
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C

URL = "https://psl.noaa.gov/mjo/mjoindex/omi.1x.txt"
OUT = C.DATA / "mjo_index.csv"
CTX = ssl.create_default_context()
UA = {"User-Agent": "Mozilla/5.0 (research pipeline)"}


def _download(text):
    req = urllib.request.Request(text and URL, headers=UA)
    with urllib.request.urlopen(req, timeout=120, context=CTX) as r:
        return r.read().decode("utf-8", "replace")


def parse(raw):
    rows = []
    for ln in raw.splitlines():
        toks = ln.split()
        # A data row starts with a 4-digit year, then month, day, then >=2 numbers.
        if len(toks) < 5 or not (len(toks[0]) == 4 and toks[0].isdigit()):
            continue
        try:
            y, m, d = int(toks[0]), int(toks[1]), int(toks[2])
            nums = [float(t) for t in toks[3:]]
        except ValueError:
            continue
        # Drop a leading sentinel/flag column if present (some PSL files carry a
        # "0" column between the date and the PCs). We want the last 3 numerics:
        # PC1, PC2, amplitude.
        if len(nums) >= 3:
            pc1, pc2, amp = nums[-3], nums[-2], nums[-1]
        elif len(nums) == 2:
            pc1, pc2 = nums
            amp = math.hypot(pc1, pc2)
        else:
            continue
        if pc1 <= -90 or pc2 <= -90:      # -99 missing sentinel
            continue
        try:
            date = pd.Timestamp(year=y, month=m, day=d)
        except ValueError:
            continue
        rows.append((date, pc1, pc2, amp))
    return rows


def main():
    raw = _download(True)
    rows = parse(raw)
    if len(rows) < 365 * 10:
        raise RuntimeError(f"MJO parse produced only {len(rows)} rows -- refusing to write")
    df = pd.DataFrame(rows, columns=["date", "mjo_pc1", "mjo_pc2", "mjo_amp"])
    df = df.drop_duplicates("date").sort_values("date").reset_index(drop=True)

    # Recompute amplitude from the PCs so it is self-consistent, and derive the
    # propagating phase (1-8). Phase 1-2 place the enhanced convection over the
    # Indian Ocean / East Africa, so we flag those as an East-Africa-active state.
    df["mjo_amp"] = np.hypot(df.mjo_pc1, df.mjo_pc2)
    ang = np.degrees(np.arctan2(df.mjo_pc2, df.mjo_pc1)) % 360.0
    df["mjo_phase"] = ((np.floor(ang / 45.0).astype(int) % 8) + 1)
    df["ea_active"] = ((df.mjo_phase.isin([1, 2])) & (df.mjo_amp >= 1.0)).astype(int)

    df.to_csv(OUT, index=False)
    span = f"{df.date.min().date()} to {df.date.max().date()}"
    print(f"wrote {OUT.name}: {len(df)} daily rows, {span}")
    print(f"  columns: {list(df.columns)}")
    print(f"  PC1 {df.mjo_pc1.min():.2f}..{df.mjo_pc1.max():.2f}  "
          f"PC2 {df.mjo_pc2.min():.2f}..{df.mjo_pc2.max():.2f}  "
          f"amp {df.mjo_amp.min():.2f}..{df.mjo_amp.max():.2f}")
    print(f"  active East-Africa (phase 1-2, amp>=1) days: {int(df.ea_active.sum())} "
          f"({df.ea_active.mean():.1%})")
    # coverage over the evaluation window
    ev = df[(df.date >= "2008-01-01") & (df.date <= "2025-12-31")]
    print(f"  eval-window (2008-2025) days present: {len(ev)}")


if __name__ == "__main__":
    main()
