# Uganda Climate Intelligence Framework (UCIF)

Reproducible research package behind the manuscript:

> **A National Climate Anomaly Intelligence System for Uganda: Ground-Truth
> Validation, Risk Nowcasting, and Long-Term Climate Change Assessment**
> Jeremiah Masaba — Department of Computer Science, Makerere University, Kampala, Uganda
> ([ORCID 0009-0004-5620-996X](https://orcid.org/0009-0004-5620-996X))

This package converts a single-source algorithm comparison into a validated
detection + spatial-risk + century-climatology + drought-index + impact +
severity + nowcasting + forward-looking operational layers system with an
interactive decision-support dashboard. The manuscript documents dedicated
methods and results for four operational layers: threshold-based drought early
warning, national cereal-yield forecasting, SEAS5 seasonal outlook integration,
and an automated climate risk bulletin.

**Core, deliberately uncomfortable finding:** against real disaster ground-truth,
*no cross-sectional* unsupervised anomaly detector ranks above chance (26-detector
benchmark; non-sequence held-out ROC-AUC 0.491–0.538; the best of those 24 by F1
is SARIMAX at 0.086; PR-AUC 0.117–0.137 against a base rate of 0.1256).
Scored against a measured size-matched random alert budget (F1 = 0.0716 [0.064, 0.080],
`results/random_null.json`), three of the 24 non-sequence detectors remain above it
after Benjamini–Hochberg control but by at most 1.20×
(SARIMAX, Structural TS, TemporalIF)
while only two deep **sequence** autoencoders (LSTM-AE, Transformer-AE — torch,
vendored CPU build) lift it by roughly two-thirds (F1 0.118–0.119, precision
0.208–0.209, yet ROC-AUC still 0.527–0.558 and under 9% of disaster days captured).
The two detectors added
at revision — LoOP (local density) and a 14-day lag-window Temporal Isolation Forest
— join the chance-level group rather than escaping it (LoOP ROC 0.501, q = 1.00;
TemporalIF ROC 0.538, q = 0.019). The apparent 68.4%
event coverage comes from the transductive operational surface and is reproduced by a
size-matched random null at 100%.
Physically-interpreted derived indices (SPI/SPEI), by contrast, *do* corroborate
documented droughts. Every number in the paper is computed by this pipeline —
**nothing is fabricated**.

---

## Data (openly licensed, reproducible)

| Source | What | Licence |
|---|---|---|
| **ERA5** via the Open-Meteo Archive API | daily 13-variable reanalysis for 19 Ugandan district centroids, 2008–2025 (107,393 district-days) | CC-BY 4.0 |
| **Meteostat** bulk | century-scale in-situ daily record, 12 stations, 1926–2026 (151,369 station-days) + ERA5 cross-validation | CC-BY 4.0 |
| **NASA POWER** (MERRA-2) | independent gap-fill of the 1990–2007 in-situ reporting collapse: daily T2M / RH / shortwave for 19 districts, 1988–2007 (138,795 district-days) | open (no-key JSON) |
| **World Bank Open Data API** (FAOSTAT-derived) | 64-year cereal production / area / yield (1961–2024) impact layer, plus the climate indicator series (`EN.CLC.SPEI.XD`, `AG.LND.PRCP.MM`, exposure/coverage indicators) used for the external cross-check in `results/wb_climate_check.json`. The cross-check is **negative** (r = 0.076, p = 0.78) and reported as such; the API returns indicator ids with empty topic/source metadata, and the portal web pages themselves answer 403 | CC BY 4.0 |
| **Our World in Data** (FAOSTAT-derived) | green-coffee production, 1961–2024 — the second, export-crop impact layer | CC BY 4.0 |
| **Curated disaster register** | 38 documented hydro-meteorological disasters (20 flood, 13 landslide, 5 drought; UNMA, OCHA/ReliefWeb, EM-DAT, FAO/GIEWS, FEWS NET) with onset windows + affected regions | editorial records, cited |
| **OCHA Uganda COD-AB** via HDX (`cod-ab-uga`) | 135 district polygons (simplified to a 217 KB subset in `data/`) that turn every map into a choropleth; `data/district_lookup.csv` joins the 19 sites to their districts | CC BY-IGO |

> **Note on Meteoblue:** the original data source was Meteoblue, whose bulk
> export for non-European locations is a paid `history+` product and is
> bot-gated; we rebuild the same variables from ERA5 so every figure is
> re-downloadable by a reviewer.

---

## Layout

```
uganda-climate-intelligence/
  src/        pipeline modules (see run_all.py for order)
  data/       fetched + intermediate CSVs (large files gitignored)
  results/    metrics, statistical tests, UCASI tables, JSON summaries (committed)
  figures/    publication figures (PNG)
  manuscript/ Elsevier elsarticle LaTeX built around the real results: main.tex
              plus the supplementary.tex that carries the relocated work, and the
              Climate Risk Management cover letter, highlights and checklist
              (untracked until publication). That directory is the CRM submission
              itself; the other two packages are composed from it, not maintained
              beside it
  venues/     per-journal front matter, class hooks, availability statements and
              submission prose, plus venues.json, the registry of what each journal
              demands. crm/ holds only a checklist, since its paper is manuscript/
  build/venues/
              the composed Environmental Modelling & Software and IJDRR roots;
              regenerated by src/build_venues.py and refused by the gate if they
              were edited by hand
  uganda_{crm,ems,ijdrr}_overleaf.zip
              the three archives a submission desk receives, rebuilt by the run
  dashboard/  Streamlit interactive view of the persisted artefacts
  run_all.py  one-command reproduction
  requirements.txt
  CITATION.cff / .zenodo.json / LICENSE / CHANGELOG.md
```

## Figures

Every figure is written by exactly one function, `config.save_figure()`, which
fixes 300 dpi and drops an identical copy in both `figures/` (repository view)
and `manuscript/figures/` (what LaTeX includes). No script sets its own dpi or
writes to a single folder, so the compiled paper and the browsable figure set
cannot disagree.

## Release checks

The pipeline ends by auditing its own deliverables:

```bash
python src/verify_release.py            # add --skip-dashboard if Streamlit is absent
```

The gate runs 377 assertions, and that number is asserted too: its final check
compares the sentence you are reading with what the run actually counted, so the
count cannot go stale quietly. The assertions cover the figure mirror (same PNG
set, byte-identical, ≥300 dpi read
from the file header), the LaTeX source (the manuscript and its supplement are the
only two compilable roots, environments balanced inside each file,
cross-references resolved inside the document that makes them, present
`\includegraphics` targets, a .bib entry for every
citation, no stray unicode dashes, and the target journal's own front-matter
limits (the abstract inside the 250-word cap that journal states, six keywords
where the guide allows one to seven), **the numbers quoted in the
text against the
artefacts that produced them** (detector count, ROC/PR-AUC spans, the Friedman
statistic and its test-year count, every conformal width, coverage and per-band
coverage, the World Bank correlation and its dry-year claim, the register
composition, the drought-index saturation counts, the cereal and coffee
coefficients and the in-situ station and trend tallies), the **disaster register's
own provenance** (the released CSV is the `EVENTS` list in `disaster_register.py`
row for row, no row ships without a source attribution, every resolved row carries
a URL, publisher, date and verbatim quote that restate that exact row, each of those
records also reaches the printed reference list and is cited by a sentence in the
text, and the rows
wider than their source are named in the text, the letter and the data files
instead of being quietly narrowed), **what narrowing those rows would cost**
(`register_scope_check.py` re-scores each alternative through the published
definitions after proving it can reproduce the released labels, event-recall table,
base rate and drought corroboration, and every figure the threats section quotes of
that sensitivity is matched back to `results/register_scope_sensitivity.json`),
the same re-derivation for the **cover letter and highlights** beside the
manuscript, which also refuses self-awarding virtue labels and the "What X is Y"
sentence opening across every submitted prose surface, the **relocation into the
supplementary** (no label
declared in both documents, the supplement's contents list matching the sections it
really numbers, every `Section~S3`-style pointer naming a section or panel that exists
there, the article's research text staying inside the word budget set when the material
moved, and the cover letter naming the supplementary file it ships), **what each figure caption promises against what the artwork and its
artefact show** (the hotspot partition and its largest Gi* z-score, the nowcast
month stamped on the map, how many observed districts sit in the Extreme band and
how many the map labels, the marker shapes panel (a) actually draws, and the ERA5
site count behind the World Bank panel — read back out of the figure scripts, so a
legend cannot keep asserting a count the panel has outgrown), the headline numbers
in **both READMEs** re-derived from `benchmark.csv` and `random_null.json` with the
superseded null reference refused outright, the artefact
arithmetic behind the paper's
claims (SHAP additivity residual, attribution rows vs the stored sample, the
nowcast carry envelope, and the 19 scored + 0 site-without-score + 116 unobserved
district partition), the **forward-looking early-warning artefacts** (drought EW
+ yield forecast + seasonal outlook tables, summaries and figures, plus the
automated risk bulletin), and an in-process render of all fourteen dashboard
tabs — including a check that the dashboard carries no hand-typed count the
artefacts have superseded.
One section audits not sentences but *relations between surfaces*, which is where
the last contradictions lived: the bootstrapped ROC points must reproduce the
benchmark they are printed against and the shipped summary must reproduce that
table, every row of the hazard-stratified table must be the released grid's
best-ROC cell (with the caption's `n` and base rates read from the same file), any
superlative the prose claims over that grid is recomputed over all 240 cells, the
README's stage chain must be `run_all.py`'s chain, the availability section may name
only scripts that exist and that the pipeline runs or imports, and the method
vocabulary is held to the senses the methods section defines — wordings the artefacts
refuted are refused outright. The abstract's own span claim (19 districts, 13 fetched
daily variables, 18 ERA5 years against 91 in-situ years, the 5.1x ratio), its autoencoder
finding (the null's F1 multiples, the benchmark's ROC band) and the study area's areal
scope (19 of 135 districts, 13.7% of the national district area, the ERA5 sub-panel at the
same share, recomputed from the km-squared fields rather than matched to the printed
number) are rebuilt
from `meteostat_summary.json`, `wb_climate_check.json`, `random_null.json`,
`district_coverage.json` and `config.py` rather than taken on trust. The gap-fill
validation is held the same way: the overlap span, station, correlation and bias
that the methods section and the data table both date are read back from
`power_summary.json` — which now writes the measured overlap rather than a remembered
one — and the event audit is bound to `event_recall.csv` end to end: the coverage
tally and per-hazard tiers in the results section, the same tally as the sensitivity
paragraph restates it, the lead median, its 33-event denominator, and the
conclusion's repeat of the headline.
The three submission packages are audited as three deliverables rather than as one
manuscript seen three ways. For each journal the gate re-composes the bundle the way
`src/build_venues.py` does and then reads it back. `venues/venues.json` states that
journal's abstract limit, keyword range, citation style and required documents, and the
audit refuses a package whose abstract runs over (250 words for Climate Risk Management,
150 for Environmental Modelling & Software, 250 for Int. J. Disaster Risk Reduction),
whose author-date macros did not survive the numbered-style mapping, whose availability
section answers a required field as "contact the author", whose composed root differs
from what the overlay files under `venues/` would regenerate, or whose cover letter or
highlights quote a number the bundle they accompany never prints. The software venue is
held to the extras its guide asks for: a graphical abstract whose recorded pixels match
what the checklist claims and what the figure scripts drew, and an availability statement
whose module and line counts are recounted from the tree on every run. Because the limits
live in the registry and not in the checks, retargeting a journal changes what gets
refused without any gate code being edited.
A failure exits non-zero, so `run_all.py` stops rather than reporting a broken bundle
as done.

## Reproduce

```bash
pip install -r requirements.txt
python run_all.py
```

## Interactive dashboard

A read-only Streamlit view, in **fourteen panels**, of the benchmark, daily anomaly
stream, district choropleths, UCASI severity, trends, the drought/agriculture
impact layer, the risk nowcast, the global *and* local detection attributions,
**drought early warning**, **yield impact forecast** and **seasonal climate
outlook** — bound entirely to the artefacts under `results/` and `data/`
(nothing is re-fitted on the page).

```bash
# one-time vendored install (works when system site-packages is not writable):
python -m pip install --target=._webpkgs --no-cache-dir streamlit
python dashboard/run_dashboard.py      # -> http://localhost:8501
```

See [`dashboard/README.md`](dashboard/README.md) for the tab-by-tab mapping to
artefacts. The dashboard is optional; it is not needed to reproduce the paper.

Stages run in the order declared in `run_all.py`: `fetch_era5` →
`fetch_meteostat` → `fetch_agriculture` → `fetch_coffee` → `fetch_power` →
`fetch_wb_climate` → `fetch_boundaries` → `fetch_physical` → `fetch_mjo` →
`fetch_instability` → `fetch_radar` → `disaster_register` → `preprocess` →
`detect` → `region_label_check` → `_recover` → `random_null` →
`spatial` → `temporal` → `meteostat_instrumental` → `power_climate` →
`drought_indices` → `preprocess_enriched` → `detect_stratified` →
`wb_climate_check` → `ag_linkage` → `coffee_linkage` → `ucasi` →
`early_warning` → `_typematch` → `explain` → `figures` → `figures_power` →
`figures_maps` → `figures_coffee` → `figures_early_warning` → `figures_wb` →
`fetch_seasonal` → `drought_early_warning` → `yield_forecast` →
`seasonal_outlook` → `figures_drought_ew` → `figures_yield` →
`figures_seasonal` → `bulletin` →
`collect_results` → `register_scope_check` → `check_ref_index` →
`figure_graphical_abstract` → `build_venues` → `verify_release`.
Each stage caches to disk and is idempotent; re-running skips cached fetches.
`fetch_boundaries`
rebuilds `data/district_boundaries.geojson` from the public HDX endpoint (a
37 MB archive; only the 217 KB simplified subset is committed) and
`check_ref_index` re-runs the reference searches against Crossref, OpenAlex
and arXiv; both refuse to report success on a partial answer rather than
writing a convenient negative result.

## What the pipeline computes

* **RQ1** held-out benchmark of 26 detectors vs disaster ground-truth (P/R/F1/
  ROC-AUC/PR-AUC/MCC) with bootstrap CIs and a size-matched random null.
* **RQ1b** hazard-stratified re-run (`fetch_physical.py`, `fetch_mjo.py`,
  `fetch_instability.py`, `fetch_radar.py` → `preprocess_enriched.py` →
  `detect_stratified.py`): 3 hazards × 5 nested feature sets × 2 temporal scales
  × 8 detectors = 240 cells on soil moisture, runoff, discharge, the OLR-based MJO
  index, CAPE, total column water vapour and Sentinel-1 sigma-0. The grid is what
  shows the weather-only failure is not uniform across hazards
  (`results/benchmark_stratified.csv`).
* **RQ2** district anomaly-rate hotspots via Global Moran's I and Getis–Ord Gi*.
* **RQ3** SHAP + permutation importance driving the detection signal, plus the
  persisted per-district-day attributions (`results/shap_values.npy`,
  `results/shap_expected_value.json`) whose additivity error is reported.
* **RQ4** Friedman + per-year F1 ranking, seed stability, STL / Mann–Kendall /
  Sen / change-point climatology.
* **Century in-situ** (`meteostat_instrumental.py`): 91-year trends + ERA5↔station
  cross-validation (r = 0.95–0.999 co-located).
* **Independent gap-fill** (`fetch_power.py`, `power_climate.py`): NASA POWER
  closes 1990–2007; 19/19 districts warm and 15/19 dry significantly.
* **Drought indices** (`drought_indices.py`): SPI/SPEI independently confirm 4 of 5
  register droughts (UG-003/013/015/036, window minima down to SPEI₃ = −1.71)
  where raw daily detectors fail. The reduced-probability transform is clipped at
  Pₑ = 10⁻⁶, so ±4.75 is a saturation bound and not a severity: ~1.2% of ERA5
  SPEI cells sit on it and are never quoted as records.
* **Impact linkage** (`ag_linkage.py`): the worst detrended yield years are
  register drought years (2018 −34.7%, 2020 −17.9%), yet the long-rains season
  index is above normal in both, and the national-annual linear link is
  insignificant on either substrate (regional droughts masked by aggregation).
* **Coffee linkage** (`coffee_linkage.py`): detrended production, not yield, so the
  weaker of the two series; the century in-situ and modern ERA5 substrates give
  coefficients of *opposite sign*, which is reported as a null rather than
  reconciled (`results/coffee_linkage.json`).
* **UCASI** severity index ranks documented disasters; **RQ5** event recall.
* **RQ6 nowcast** (`early_warning.py`): district-month risk persistence + a ridge
  carry model, with **split-conformal prediction intervals** (`prediction_intervals`
  in `results/early_warning_summary.json`, `results/tables/nowcast_interval.csv`).
  Coverage is reported as measured, overall and per starting severity band, and the
  released verdict says explicitly that the better-fitting model's band covers less
  than the persistence band.
* **External index cross-check** (`fetch_wb_climate.py`, `wb_climate_check.py`):
  the World Bank's national SPEI and precipitation-normal series compared with ours —
  uncorrelated (r = 0.076, p = 0.78), wet in every register drought year it covers, and on a
  different precipitation baseline (1,551.8 mm ERA5 district mean vs a constant
  1,180 mm Bank normal). The Bank's record ends in 2023, so the register's 2024
  drought cannot be scored against it. Reported as a provenance check that does **not** corroborate
  the index (`results/wb_climate_check.json`).
* **Drought Early Warning** (`drought_early_warning.py`): threshold-based district
  status (Normal / Watch / Warning / Alert) from SPI-6 severity, trajectory and
  consecutive-decline runs. Validated against the disaster register: 34 hits,
  0 misses, 100% hit rate across 3,072 district-months.
* **Yield Impact Forecast** (`yield_forecast.py`): national cereal-yield anomaly
  regressed against growing-season SPI-3. Honest skill check: R² = 0.076,
  climatology beats the model (ratio = 1.308). The negative result is reported
  transparently.
* **Seasonal Climate Outlook** (`fetch_seasonal.py`, `seasonal_outlook.py`):
  downscaled ECMWF SEAS5 precipitation forecast via Open-Meteo. Graceful
  degradation when the API is unreachable.
* **Automated Risk Bulletin** (`bulletin.py`): narrative Markdown report
  synthesising all forward-looking layers. Every number read from summary JSONs.
  Output: `reports/climate_risk_bulletin_YYYY_MM.md`.
* **Geography** (`fetch_boundaries.py`, `region_label_check.py`): the 19 sites join
  to 19 of 135 OCHA districts (13.7% of national district area), and the one
  region label that disagrees with the boundary register is bounded rather than
  hidden (`results/region_label_sensitivity.json`).
* **Register scope** (`register_scope_check.py`): two of the six URL-resolved
  register rows are wider than what their sources document — UG-033 carries an
  index-derived *Northern* label, UG-036 brackets the whole of 2024 where its bulletin
  documents March–May. Both stay as published, because `label_event` is the benchmark's
  target and an edit here would silently re-derive every held-out score; what the edit
  would have cost is measured instead (`results/register_scope_sensitivity.json`): no
  event-window figure moves, but UG-036's UCASI falls 65.8 → 43.9 and 1,096 of 12,967
  labelled district-days leave with the window.

---

## Data and licensing

The **source code** is released under the **MIT License** (see `LICENSE`).
Third-party **data remain under their own terms** (ERA5/Open-Meteo CC-BY 4.0;
Meteostat CC-BY 4.0; NASA POWER open; World Bank/FAOSTAT CC BY 4.0; administrative
boundaries OCHA COD CC BY-IGO, attribution recorded in
`data/boundaries_provenance.json`). Large raw
and derived data files are gitignored because they are regenerated by
`run_all.py`; the small curated register and all result tables/JSONs (the paper's
actual numbers) are committed so a reviewer can inspect them without running
anything. Please do not redistribute raw third-party data beyond what their
licences permit.

---

## Citing & archiving (GitHub + Zenodo)

The code is public at
<https://github.com/jericho555/uganda-climate-intelligence> and archived on Zenodo
at <https://doi.org/10.5281/zenodo.24683478> (record 24683478: `v1.3.0`, resource
type *software*, open access, 9.4 MB, published 2026-11-30 under the concept DOI
<https://doi.org/10.5281/zenodo.24595669>). `v1.1.0` was the first version
published, on 2026-11-27; the tag `v1.0.0` was pushed with the others but has no
GitHub release and no Zenodo record, so it names no version of the deposit.
`CITATION.cff` plus `.zenodo.json` carry the metadata Zenodo ingests. The
manuscript cites the
*version* DOI of the release whose tree the gate verified, not the concept DOI,
because a version DOI names the exact archive the reported numbers came from and
the concept DOI follows whatever is newest.

**Before each submission**, cut a release whose tree is the one the gate verified:

```bash
git status --short              # commit the working tree that passed the checks
git add -A && git commit -m "docs: release metadata vX.Y.Z"
git tag -a vX.Y.Z -F <release note>
git push origin main --tags
```

then publish the matching GitHub Release. Zenodo drafts a new version from
`.zenodo.json` and mints a version DOI under the same concept DOI. Update
`version` and `date-released` in `CITATION.cff` and `.zenodo.json`, then read the
minted DOI and the archive size back off the Zenodo record and write both into
`CITATION.cff`, the availability section and this file: the release tree cannot
carry the DOI its own release causes, so that one edit necessarily lands after the
tag.

`manuscript/` is gitignored until publication, so the deposit carries the pipeline,
its configuration, the committed result tables and the figure generators, but not
the paper. Every future release produces a new version DOI under the same concept
DOI.
