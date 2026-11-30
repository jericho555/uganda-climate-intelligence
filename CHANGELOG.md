# Changelog

All notable changes to the Uganda Climate Intelligence Framework (UCIF).

## [Unreleased]

## [1.2.0] - 2026-11-30

Cut for the submission of one article to three journals. Its tree is the one
`src/verify_release.py` verified at 367/367, and the Zenodo archive of this tag is
the deposit the manuscript's availability section names. One note on the boundary:
`v1.1.0` was tagged on 2026-11-27 without a section being cut here, so the entries
below also carry the long-form descriptions of that release's four forward-looking
layers. `git diff v1.1.0 --stat` is the authoritative list of what moved since:
fifteen modules added under `src/` and one removed, three verification stages,
eleven new result artefacts, the gate grown from the 74 assertions the README
recorded at that tag to 367, two new pipeline stages, and the release metadata.

### Added
- **Three submission packages composed from one manuscript
  (`src/build_venues.py`, `venues/`, `src/figure_graphical_abstract.py`):** the
  repository now produces what three journals receive instead of what one journal
  receives plus two copies of it. `manuscript/` is the *Climate Risk Management*
  package, unchanged and canonical; *Environmental Modelling & Software* and *Int.
  J. Disaster Risk Reduction* are composed into `build/venues/<key>/` from an
  overlay directory each. `venues/venues.json` is the only place a journal's rules
  are written, and every limit in it was read off that journal's own guide for
  authors on 2026-11-29: abstract caps of 250, 150 and 250 words, one to seven
  keywords (this paper carries six), `elsarticle-harv` for the two author-date
  journals and `elsarticle-num` for IJDRR with the author-date macros remapped to
  numbered citations, highlights and a graphical abstract required only by EMS
  (1328 px on the longest side, still legible when the canvas is scaled to 13 cm),
  and the software/data availability field run required only by EMS, where
  "Contact the author" is not an acceptable answer. Each venue carries its own
  title, running title, abstract, keywords, cover letter, highlights file and
  pre-submission checklist, so the three front pages argue for the paper in three
  registers rather than repeating one paragraph three times.
  - **Composer (`src/build_venues.py`):** substitutes the journal and the venue
    title, splices `hook.tex` and `availability.tex` immediately before a named
    anchor, applies the citation mapping, writes both roots and packs all three
    archives under a single member rule, so one bundle cannot quietly carry a file
    the others omit. `compose_all()` is importable, and the gate re-composes every
    bundle and compares it against the file on disk, which turns "do not edit a
    composed file" from a comment in the registry into an enforced statement.
  - **Graphical abstract (`src/figure_graphical_abstract.py`):** drawn from the
    released result tables rather than typed out, delivered at 1950x810 px and
    300 dpi, and mirrored into `manuscript/figures/` by the same
    `config.save_figure()` every other figure uses.
  - **Two new core stages (`run_all.py`, 49 to 51):**
    `figure_graphical_abstract` runs after every stage that writes a table it
    reads, and `build_venues` after it, so a clean clone rebuilds all three
    archives before the gate is allowed to audit them.
  - **Gate (`src/verify_release.py`):** the venue, letter, highlights, checklist,
    graphical-abstract and availability audits run once per package under a
    per-venue label, so the report names the bundle that failed while each pin
    still exists in exactly one copy. The tally moved from 202 to 367 assertions.
    55 deliberate corruptions were probed and each was refused by the pin meant to
    catch it: a registry field deleted, an abstract grown past its cap, an eighth
    keyword, a number the bundle never prints written into a cover letter, "contact
    the author", a program-size count edited without editing the tree, a stale
    archive member, a hand edit of a composed root, a funding or AI declaration
    removed. Every probe first proves that its needle is present in the file it
    edits, because a needle that fails to match silently turns a probe into a no-op
    that reports a refusal.
- **Forward-looking climate risk layers (4 phases):**
  - **Drought Early Warning (`src/drought_early_warning.py`):**
    threshold-based district status (Normal / Watch / Warning / Alert) from
    SPI-6 severity, trajectory (improving / stable / deteriorating) and
    consecutive-decline runs (≥3 months). Validated against the disaster
    register: 42 flagged district-months fall inside a documented drought window,
    0 of the 5 register droughts is missed, and 925 flagged months lie outside
    any window, across 3,528 scored district-months (2008-01 to 2025-12).
    Artefacts: `results/tables/drought_early_warning.csv`,
    `results/drought_ew_summary.json`, `figures/fig_drought_ew.png`.
  - **Yield Impact Forecast (`src/yield_forecast.py`):** national cereal-yield
    anomaly regressed against growing-season SPI-3 (Mar–May + Sep–Nov, 17 shared
    years 2008–2024). Honest skill check: R² = 0.076, Pearson r = 0.275
    (p = 0.285), slope 95% CI [−8.2, +26.0]; the fitted model does beat the
    climatology null on held-out RMSE (ratio 0.667) but explains under 8% of the
    variance. 2025 projection: −2.96% anomaly, 95% PI [−32.1, +26.2]%,
    P(below the −17.05% threshold) = 17.2%. The weak-skill result is
    reported transparently, not hidden.
    Artefacts: `results/tables/yield_forecast.csv`,
    `results/yield_forecast_summary.json`, `figures/fig_yield_forecast.png`.
  - **Seasonal Climate Outlook (`src/fetch_seasonal.py`,
    `src/seasonal_outlook.py`):** downscaled ECMWF SEAS5 precipitation forecast
    via the Open-Meteo Seasonal Forecast API (free, no auth, CC-BY 4.0).
    Graceful degradation: if the API is unreachable, downstream modules report
    "outlook unavailable" rather than crashing. When available, classifies each
    district-month as below / near / above normal and integrates with the
    drought EW tiers (escalation rule).
    Artefacts: `results/tables/seasonal_outlook.csv`,
    `results/seasonal_outlook_summary.json`, `figures/fig_seasonal_outlook.png`.
  - **Automated Risk Bulletin (`src/bulletin.py`):** narrative Markdown report
    synthesising all forward-looking layers. Every number is read from the
    summary JSONs — nothing is hard-coded, so the bulletin cannot drift from
    the pipeline. Output: `reports/climate_risk_bulletin_YYYY_MM.md`.
- **Dashboard: 3 new tabs (10 → 13):** Drought Early Warning (choropleth +
  status metrics + validation), Yield Forecast (model skill + projection +
  scatter figure), Seasonal Outlook (choropleth + escalated status or
  graceful "unavailable" message).
- **Release gate: 13 new checks (61 → 74):** drought EW / yield / seasonal
  tables, summaries and figures; results digest exports all three new
  summaries; bulletin existence; dashboard tab count updated to 13.
- **Manuscript: dedicated methods + results for forward-looking layers.**
  Four new Methods subsections (\S\ref{sec:dew}--\S\ref{sec:bulletin}):
  drought early warning (SPI-6 threshold tiers, trajectory, decline run),
  yield impact forecast (national SPI-3 regression with chronological skill
  check), seasonal climate outlook (SEAS5 downscale + EW integration), and
  automated risk bulletin. One new Results subsection (\S\ref{sec:forward}):
  honest numbers for all four layers including the negative yield skill.
  Three new figures (fig_drought_ew, fig_yield_forecast, fig_seasonal_outlook).
  Abstract and contributions list updated. Cross-refs 45 → 53, figures 19 → 22.
- **Two missing detectors (`src/deep_models.py`, `src/detect.py`):** the benchmark
  promised a local-density member and a window-aware isolation forest and had
  neither. `LoOP` is implemented from Kriegel et al. (2008) — mean kNN distance,
  maximum local reachability distance, POD and the probabilistic deviation with
  β = 0.02 — and ranked on ROD itself, because the published 2Φ(ROD/λ)−1 map
  saturates and collapses inliers into one tied block at the 5% alert cut-off; the
  threshold-quantile ranking is identical on either. `TemporalIF` is an Isolation
  Forest fitted on flattened 14-day lag-window embeddings of the three series the
  sequence models see, trained on the training years only. Both run at 26 detectors
  (`χ² = 88.45`, `p = 6.4e-17` over the seven test years 2019–2025,
  `results/friedman.json`); both join the chance-level group and are reported that
  way (LoOP ROC 0.501, F1 0.84× the null, q = 1.0; TemporalIF ROC 0.538, 1.16×,
  q = 0.019). Consequence for the prose: raising the screen to 26 comparisons
  leaves three of the 24 non-sequence methods above the size-matched null after
  Benjamini–Hochberg control (SARIMAX 1.20×, Structural TS 1.17×, TemporalIF 1.16×),
  seven nominally above it, and the rank-averaged ensemble below it.
- **Split-conformal prediction intervals (`src/early_warning.py`):** the nowcast
  carried an empirical spread but no interval. A chronological split
  (3,056 district-month transitions, 2,096 calibration with destination year ≤ 2018,
  960 test) yields a conformal band for both the persistence carry and a ridge carry
  model: ±39.3 risk points at 90% nominal for persistence (test RMSE 23.09, measured
  coverage 0.886) and ±29.0 for ridge (test RMSE 19.12, coverage 0.829). Coverage is
  also reported per starting severity band. Written to
  `results/early_warning_summary.json` (`prediction_intervals`) and
  `results/tables/nowcast_interval.csv`, and drawn as `figures/fig_intervals.png`.
- **World Bank climate cross-check (`src/fetch_wb_climate.py`,
  `src/wb_climate_check.py`, `src/figures_wb.py`):** national climate indicator
  series (`EN.CLC.SPEI.XD`, `AG.LND.PRCP.MM`, exposure/coverage) fetched from
  api.worldbank.org with retry discipline; the portal's own web pages answer 403 and
  the API returns indicator ids with empty topic/source metadata, which is recorded
  as a limitation rather than worked around. The result is **negative and released as
  such**: r = 0.057 (p = 0.83) against our district-mean SPEI6, the Bank's index wet
  in all four register drought years, its three severe-drought years (1993, 2000,
  2005) outside our panel, and ERA5 district means at 134.6% of the Bank's constant
  1,180 mm normal. Artefacts: `data/wb_climate.csv`, `data/wb_climate_meta.json`,
  `results/wb_climate_check.json`, `results/tables/wb_{spei,precip}_compare.csv`,
  `figures/fig_wb_check.png`, and a new `sec:wbcheck` subsection in the manuscript.
- **Numbers-vs-artefact gate (`src/verify_release.py`):** `check_numbers()` re-derives
  every headline figure quoted in `manuscript/main.tex` from the file that produced it
  — detector count, non-sequence count, ROC/PR-AUC spans, the Friedman statistic, all
  four conformal widths and coverages, per-band coverage, the verdict wording, the
  World Bank correlation, dry-year claim and precipitation scale, and the presence of
  both new figures. `check_dashboard()` additionally refuses any hand-typed count left
  in `dashboard/app.py` and requires the new artefacts to be rendered, and the
  abstract's rounded correlation is checked against the same artefact. That pass took
  the gate from 22 to 61 checks; the gate now runs 95 (see the stale-transcription
  sweep below).
- **Persisted local attributions (`src/_explain_fast.py`, `src/explain.py`):** the
  explainability stage previously left only the aggregated `shap_values.npy` on
  disk, so a per-district-day explanation could not be audited. Both entry points
  now write the rows behind that matrix (`results/tables/shap_sample.csv`), the
  surrogate's own output for those rows (`results/shap_row_outputs.npy`) and
  `results/shap_expected_value.json` with the base value and a checked additivity
  residual. The committed set comes from the held-out path: 1,200 test
  district-days, base value 0.4996, surrogate held-out AUC 0.917, and
  max |base + ΣSHAP − predict_proba| = 4.44e-14, which is why the paper can call
  the local decomposition exact for the surrogate. A `_positive_class()` helper
  replaces the pinned `sv[1]` indexing so the same three artefacts survive a SHAP
  release that changes the binary return shape.
- **Measured carry uncertainty (`src/early_warning.py`):** the persistence nowcast
  carries the current district-month score forward, which needs an interval rather
  than a bare point. `carry_uncertainty` now differs the score inside the
  persisted district-month table and reports the empirical spread — 3,056
  transitions, median |Δ| 8.2, p80 32.3, p95 44.8, signed q10/q90 −33.0/+31.6 —
  and the same statistics restricted to the 900 transitions beginning in a High or
  Extreme cell (median 23.7, q10/q90 −42.9/+7.8). No model is fitted and none is
  claimed: the artefact states it is the width of the nowcast. Surfaced in
  `results/early_warning_summary.json` and, via `collect_results.py`, in
  `results/results_digest.json`.
- **Dashboard impacts panel (`dashboard/app.py`):** a tenth panel, *Impacts &
  Agriculture*, renders the drought/agriculture layer that the paper describes and
  the dashboard did not previously show — century in-situ SPI coverage, the
  decade-drought frequency table, index validation, register-drought
  corroboration (3 of 4, with the missed event named), the ERA5 district index
  explorer, detrended cereal-yield anomalies against documented drought years,
  both linkage blocks with their coefficients and p-values, and the coffee
  sign-reversal between substrates. Every value is read from
  `results/drought_summary.json`, `results/ag_linkage.json`,
  `results/coffee_linkage.json` and their tables.
- **Release gate (`src/verify_release.py`, final `run_all.py` stage):** the package
  now asserts its own deliverables instead of describing them — the two figure
  folders hold the same PNGs byte-identically at ≥300 dpi (read from the PNG
  `pHYs` header, no imaging library needed), the LaTeX source has balanced
  environments, no orphaned cross-reference, no missing `\includegraphics` or
  `.bib` target and no stray unicode dash, the SHAP additivity residual and the
  attribution row count agree with the artefacts the figure cites, the nowcast
  carries its uncertainty block, the map's three district classes partition the
  135 polygons (19 scored + 0 site-only + 116 never observed, as the reanalysis
  panel grew), and every dashboard tab renders in-process without
  an exception. It exits non-zero on failure, so a bundle whose artefacts
  disagree with the text stops the pipeline rather than printing `[done ...]`.
  All 22 checks passed when the gate was introduced.
- **District geometry (`src/fetch_boundaries.py`):** the study area is now
  resolved into real polygons from the OCHA Uganda Common Operational Dataset
  (`cod-ab-uga`, 135 admin-2 districts, licence CC BY-IGO, archive pinned by
  sha256). Committed artefacts: `data/district_boundaries.geojson` (217 KB
  topology-preserving subset, 434,427 → 10,869 vertices),
  `data/region_boundaries.geojson`, `data/district_lookup.csv` (all 19 sites fall
  inside exactly one district; Luweero→Luwero, FortPortal→Kabarole) and
  `data/boundaries_provenance.json`. `results/district_coverage.json` quantifies
  what the panel represents: 19 of 135 districts, 13.7% of national district area
  (ERA5 sub-panel 16 districts, 11.0%).
- **Region-label sensitivity (`src/region_label_check.py`):** the boundary
  register places Masindi in the Western region while `src/config.py` registers
  it as Northern. Because event exposure is defined by region
  (`preprocess.add_labels`), the effect is measured on persisted artefacts rather
  than argued: 1,036 of 93,504 district-days would change label (6.16% of the
  current positives), 21 of 32 events change exposure, and the count of districts
  affected by any one event shifts by at most one. Committed as
  `results/region_label_sensitivity.json`. No published number was re-derived.
- **Reference-index check (`src/check_ref_index.py`):** the refuted baseline
  draft is now cited as what it is — an author-held unpublished technical draft.
  Nine answered queries to Crossref, OpenAlex and arXiv (plus one rate-limited
  Semantic Scholar attempt, recorded as unanswered) find no record of it;
  `results/masaba2023_index_check.json` also lists the closest indexed Ugandan
  weather records and their authors as a positive control. The script exits
  rather than emit a negative verdict when a required index does not answer.
- **Torch sequence detectors (RQ1, benchmark now 24):** a CPU-only `torch 2.4.1`
  distribution is now vendored into the workspace (`pip --target=._torchpkgs`),
  enabling a genuine LSTM encoder–decoder autoencoder and a Transformer encoder
  autoencoder over 14-day windows. These are the first detectors to roughly
  double the size-matched random null (F1 0.13–0.14, precision ≈2× base rate),
  though global ranking stays near chance (ROC-AUC 0.51–0.53): an honest
  refinement of the central claim.
- **Measured random null (`src/random_null.py`):** the size-matched random-flag
  baseline is now computed from `results/test_scores.npz` (20,000 Monte-Carlo
  draws at the 5% alert budget, plus per-year nulls, a PR-AUC null and
  Benjamini–Hochberg-controlled one-sided tests) and released as
  `results/random_null.json`. Wired into `run_all.py` after `detect`.
- **Map figures (`src/figures_maps.py`):** study-area reference map, district
  risk map panel (anomaly rate with Gi* hotspot, precipitation trend, UCASI
  nowcast), gap-fill trend maps and a null-comparison panel. All are drawn from
  persisted artefacts.
- **Interactive dashboard:** a Streamlit app (`dashboard/`) exposing the
  benchmark, daily anomaly stream, spatial hotspots, UCASI severity, trends and
  risk nowcast, bound to the persisted artefacts. Launched via
  `python dashboard/run_dashboard.py` with a vendored `._webpkgs` install.

### Changed
- **Removed all references to the faulty Meteoblue evaluation:** the earlier
  draft's claim of 100% precision/recall/ROC-AUC was based on an evaluation
  with no independent ground truth. All citations to `masaba2023` have been
  removed from `manuscript/main.tex` (introduction, related work, results
  comparison, and discussion), `references.bib` (entry deleted), `README.md`,
  and `COVER_LETTER.md`. The `check_ref_index.py` script and its output remain
  in the repository for provenance but are no longer referenced in the paper.
- **Target journal retargeted to *Climate Risk Management* (Elsevier):**
  `manuscript/main.tex` (venue comment, `\journal{}`), `COVER_LETTER.md`,
  `HIGHLIGHTS.md` and `_build_overleaf.py` (zip name `uganda_crm_overleaf.zip`)
  now address CRM rather than EMS. The cover letter reframes the paper's fit
  around CRM's scope: climate risk assessment, early-warning system evaluation,
  adaptation decision support, and the practical consequences of inflated skill
  estimates for adaptation funding. The main.tex paragraph on reproducible
  software now cites "the climate-risk and environmental-modelling literature"
  rather than "this journal's own literature", since the two anchor citations
  (Janssen et al. 2020, Zulkafli et al. 2017) were published in EMS. Historical
  CHANGELOG entries that reference EMS as the venue at the time of writing are
  preserved as-is.
- **Abstract trimmed to CRM's 250-word limit (`manuscript/main.tex`):** reduced
  from 343 to 231 words by consolidating the data-description paragraph (removed
  the 16-district/13-variable/93,504-district-day detail and the four-layer list),
  trimming the detection-results paragraph (removed the LSTM-AE/Transformer-AE
  F1/precision/Monte-Carlo detail and the 68.8%/100% null-coverage sentence), and
  condensing the climatological paragraph (removed the specific Kendall-τ values
  for Kampala/Entebbe, the ERA5/NASA POWER r=0.95–0.999 match, the SPI/SPEI
  drought corroboration, and the 2018 cereal-yield detail). The core findings are
  preserved: the negative detection verdict (ROC-AUC 0.49–0.53, under 10% of
  disaster days captured), the refutation of the AUC=1.0 claim, the World Bank
  negative cross-check (r=0.06, p=0.83), and the verdict that weather-only
  detection is insufficient for operational early warning. The phrase "benchmark
  of 26 detectors" is retained (rather than "26-detector benchmark") to satisfy
  the gate's text-artefact agreement check.
- **Submission prose re-synced to the 26-detector release:** `README.md`,
  `manuscript/COVER_LETTER.md` and `manuscript/HIGHLIGHTS.md` now state the
  26-detector benchmark, the 0.491–0.532 non-sequence ROC span, six BH-surviving
  non-sequence methods rather than five, the conformal intervals and the negative
  World Bank cross-check. The README's World Bank row previously asserted that the
  Bank's climate portal "was **not** consulted"; that is now false, so the row
  describes what was fetched, what the API does and does not expose, and that the
  cross-check failed to corroborate. `run_all.py` gained the three WB stages and
  `collect_results.py` folds `wb_climate_check` into the digest.
- **One figure-output rule (`src/config.py`):** `FIG_DPI = 300`,
  `FIG_FOLDERS = (figures/, manuscript/figures/)` and a single `save_figure()`
  that writes the same Figure object at the same resolution into both folders and
  closes it. All five figure scripts (`figures`, `figures_power`, `figures_maps`,
  `figures_coffee`, `figures_early_warning`) call it instead of handling
  `savefig`/`close` per folder, so a stale artwork copy inside the manuscript
  bundle is no longer possible; the 17 committed PNGs are byte-identical in the two
  folders. Elsevier requests ≥300 dpi for halftone and combination artwork.
- **Two-panel SHAP figure (`src/figures.py`):** `fig_shap` now carries the global
  mean |SHAP| ranking and a local attribution bar for a persisted district-day,
  drawn from the matrices above rather than recomputed.
- **Manuscript disclosures (`manuscript/main.tex`):** the World Bank paragraph now
  states that only the Open Data API indicator pair is used and that the Bank's
  climate portal was not consulted, so no portal-hosted index is cross-checked
  against the register; the earlier claim that every surveyed detector family was
  reported is replaced by naming the two shortlist members still absent (the local
  outlier *probability* rescaling, and a lagged-window Isolation Forest — the
  benchmark's Isolation Forest is the standard method on engineered antecedent
  features, not a sequence-aware variant) together with why neither is expected to
  change the verdict. The dashboard subsection lists the ten panels as they exist,
  the RQ3 text carries the additivity result, the ews section carries the measured
  carry width, and the in-situ reporting-collapse window is corrected to
  1990–2019 to match the data.
- **Dashboard documentation (`dashboard/README.md`):** it claimed the app needs
  only `streamlit`, `pandas` and `numpy` and listed nine tabs. Corrected to ten
  panels, with the `pydeck` dependency, the fallback behaviour, the no-basemap /
  Python-side-classification map rules and the artefact list per tab.
- **Title:** now *A National Climate Anomaly Intelligence System for Uganda:*
  Ground-Truth Validation, Risk Nowcasting, and Long-Term Climate Change
  Assessment*, naming the three things the paper actually delivers and the
  system-level claim the evidence supports. The subtitle no longer enumerates
  method counts (24 detectors, three substrates), which read as a capability
  list; the title carries "Ground-Truth Validation" as a descriptive method
  label. Updated in `main.tex` (title and running title), `COVER_LETTER.md`,
  `README.md`, `references.bib`, `CITATION.cff` and `.zenodo.json`.
- **Every map is now a choropleth:** `fig_study_area`, `fig_hotspot_map`,
  `fig_risk_maps` and `fig_gapfill_maps` shade district polygons instead of
  plotting circles, with an explicit no-data class (116 districts the pipeline
  never observes are grey, never zero), hatching for non-significant districts
  and a thick outline for the one Gi* hotspot. `figures.py:fig_map` delegates to
  the shared geometry layer so no figure in the package implies a radius of
  influence. Figure footers carry the boundary attribution.
- **`masaba2023` reclassified in `references.bib`** from `@misc` with a
  "details to be supplied by the author" placeholder to `@unpublished`, and the
  Abstract, Introduction, Related work, Results and Discussion now identify it as
  our own unpublished draft instead of implying a citable prior benchmark. The
  cover letter's unverifiable "most cited such result for Uganda" claim was
  removed; the Highlights bullet now says whose baseline is being refuted.
- **Related work rebuilt around the threads that carried no evidence:** the
  section grew from 763 to about 1,490 words and gained four new paragraphs
  (operational warning practice and the missing verification standard, applied
  machine learning for hazard monitoring, disaster registers as data products,
  reproducible environmental software and decision support) plus an explicit
  "gap and position" close. Eleven verified sources were added (58 bib entries,
  30 from 2020+), including two from the target journal (Janssen et al. 2020 on
  code sharing; Zulkafli et al. 2017 on user-driven decision support), Guzzetti
  et al. 2020 on geographical landslide early warning, a companion Bududa
  assessment (Namwano et al. 2026), two applied hazard-ML studies (Hadi et al.
  2024; Alemu and Zimale 2025), EM-DAT methodology and geocoding critiques
  (Delforge et al. 2025; Teber et al. 2025), and the verification/value anchors
  (Gneiting et al. 2007; Thompson and Brier 1955; Reichstein et al. 2019).
  Every statement about a cited study is grounded in its Crossref record or
  published abstract; nothing was written from memory.
- **Unearned novelty claims scoped:** the Introduction no longer says "the first
  such national system", and the benchmark contribution is now qualified "to our
  knowledge". A Discussion paragraph adds the comparison the protocol invites but
  could not honestly run (a rainfall-threshold baseline), naming the missing
  inventory as the reason. The cover letter gained the same positioning, and
  "a novel composite severity index" lost the word "novel". No table was added:
  a new table before the data table would renumber Table 1, which is referenced
  inside a generated figure caption that cannot be regenerated here.
- **Retitled around the evidence, not the capability list (EMS):**
  *A ground-truth-honest climate-anomaly detection system for Uganda: a
  24-detector held-out benchmark, district risk nowcasting, and century-scale
  climatology from three observation substrates*. The previous title advertised
  "Detection ... Impact Analysis and Explainability", which are the three
  components whose measured verdict is chance-level ranking, confounded impact
  linkage and detector-only attribution, and its four-noun subtitle carried no
  finding. Propagated to `manuscript/main.tex` (title, header comment and the
  abstract's opening claim), `COVER_LETTER.md`, `README.md` and the
  `references.bib` header. No metric, table or figure value changed.
- **Manuscript reframed as a national system (EMS positioning):** retitled to
  *A National Climate Anomaly Intelligence System for Uganda*; the six
  capabilities (anomaly detection, spatial intelligence, district risk nowcast,
  agricultural impact, explainability, interactive dashboard) are now stated
  explicitly, with a new subsection on the decision-support dashboard and an
  added contribution item. Framing verified to preserve the honest
  nowcast/impact results — no metric, table or figure value changed.
- **Extra work relocated into a supplementary document
  (`manuscript/supplementary.tex`).** The article carried 20,289 words of research
  text against *Climate Risk Management*'s 8,000-word guideline for Original
  Research. Five units that support the argument without carrying it moved into a
  self-contained elsarticle supplement with its own front matter, numbered S1-S5:
  the method spec of the four forward-looking layers (S1), the whole stratified
  re-run and physical-layer enrichment behind RQ1b with its 240-cell grid and
  `tab:stratified` (S2), the corroborating substrates and external cross-checks —
  NASA POWER gap-fill, World Bank SPEI series, coffee linkage (S3), the layer-by-layer
  operational reading of the forward layers (S4) and the seven figure panels those
  sections draw, moved with the prose that references them (S5). Each moved unit is
  replaced by a pointer that keeps its headline claim and measured value in the main
  text, and every subsection keeps its heading. The nowcast architecture, the
  conformal intervals, the cereal result, the dashboard and every table the abstract
  quotes stay in the article. Measured with the tokenizer the gate uses, the article
  is now 16,127 words and the supplement 5,471.
  The gate was made supplement-aware rather than loosened: phrase pins read the two
  files concatenated, so a number that moved is still re-derived from the artefact
  that produced it, while the structural pins (balanced environments, resolvable
  references, unicode dashes, declared `.bib` files) are checked per file, because
  LaTeX cannot resolve one document's `\ref` into another's — strictly stronger than
  the previous global check. Six pins were added: exactly two compilable roots and no
  undeclared one, no label declared in both documents, the supplement's contents list
  matching the sections it actually numbers, every `Section~S3`-style pointer naming a
  section or panel that exists there, the article's research text inside a
  16,500-word budget set at this revision, and the cover letter naming the file it
  ships. Each was exercised negatively — a duplicate `\label{sec:rq1}`, a contents
  entry renamed S7, a pointer to S9, an injected 216-word paragraph, an extra
  `\documentclass` file and the word "Supplementary" removed from the manuscript —
  and all six were refused, with 186/186 passing before and after the probe series.
  `_build_overleaf.py` now packs both roots and the figures each includes, and the
  README tally, asserted by the final check, reads 202. The article still exceeds the
  8,000-word guideline, and the decision taken was to submit at this length rather
  than cut again: what remains is what the abstract quotes, so a further reduction
  would re-frame the contribution rather than shorten it. The guideline allows longer
  work where the topic demands it, which is recorded in the budget comment so the gap
  reads as a decision and not as an oversight.
- **The README describes three packages instead of one.** The layout block now
  lists `venues/`, `build/venues/` and the three archives; the release-checks
  section gained the paragraph on what the venue audits refuse; the reproduction
  chain ends `check_ref_index` → `figure_graphical_abstract` → `build_venues` →
  `verify_release`, which is `run_all.py`'s stage list asserted against the
  sentence rather than a list the author keeps by memory; and the front-matter
  sentence no longer credits the guide with a six-keyword cap, since all three
  guides allow one to seven keywords and six is this paper's own choice. The
  tally the final check asserts reads 367.
- **One packer instead of two.** `_build_overleaf.py`, the ad-hoc script the
  entries above name as the thing that cut the single CRM archive, is removed.
  It packed by a member rule of its own, so running it after this revision would
  have written an archive the gate refuses. `src/build_venues.py` is now the only
  code that writes any `.zip` in this repository, and it writes all three.
- **Release metadata cut for v1.2.0.** `.zenodo.json` and `CITATION.cff` carry
  version 1.2.0 and the release date, and the Zenodo description gained a section
  on what the verification stages and the enriched panel added. Two claims in that
  metadata were wrong rather than stale. The `CITATION.cff` header called
  `10.5281/zenodo.24596921` the concept DOI and said it resolves to the newest
  published version: it is the version DOI of `v1.1.0` and resolves to that record
  alone, while the concept DOI is `10.5281/zenodo.24595669`. Its abstract also
  advertised a "reproducible pipeline and manuscript", which the deposit does not
  hold, since the article is withheld until publication. The header now names the
  two DOIs apart and the abstract states what the archive carries. A release
  cannot carry the DOI it causes, so the DOI in these files is the one the
  previous pass read back from Zenodo, which the header now says out loud.
- **The minted DOI and the real archive size were written back.** Zenodo published
  `v1.2.0` as record 24666736 under the same concept DOI, and the archived tree is
  9,425,532 bytes. The article's availability section, the software venue's size
  field, the CRM checklist, `CITATION.cff` and this file's archive paragraph all
  carried `24596921` and 8.8 MB, which describe `v1.1.0`. They now name the release
  whose tree the gate verified. The same pass removed a claim the repository could not
  support: the availability section told readers that "the release tags `v1.0.0` and
  `v1.1.0`" record the year first available, and `v1.0.0` is a local tag with no
  GitHub release and no Zenodo version. It names `v1.1.0` and `v1.2.0`, the two tags
  that do resolve to published records.
- **The public tree stayed under a megabyte.** Committing everything at this
  revision would have added 97 MB, because the enriched panel and the layers
  fetched for it are derived or re-downloadable yet were not named in the list
  that already excludes their predecessors: `data/processed_enriched.csv` at
  83 MB, `data/instability_layers.csv` at 7.4 MB, `data/physical_layers.csv` at
  5.1 MB, `data/mjo_index.csv` at 0.7 MB, and the live radar refresh beside them.
  All are ignored now. Kept, at 97 KB together, are the frozen
  `data/radar_layers.csv` the 240-cell benchmark reads, the static UBOS population
  file `preprocess_enriched.py` joins, and `data/register_provenance.json` the gate
  audits row by row.

### Fixed
- **The rule that withheld the manuscript had never worked.** `.gitignore` carried
  `manuscript/  # removed from repo until journal publication`, and git reads the
  whole line as the pattern: an ignore rule cannot carry a trailing comment. The
  rule therefore matched nothing, `git status` had listed `manuscript/` as untracked
  for weeks, and the next commit of everything would have published the article, the
  three cover letters and every highlights file alongside the code. `manuscript/` and
  `venues/` are now bare patterns under a heading that explains the decision, with
  the rationale above them rather than beside them, and `git check-ignore -v`
  reports both paths excluded. Nothing in the repository depended on the rule
  holding, which is how the drift survived: the release gate measures the tree on
  disk, and the tree on disk is meant to have the manuscript in it.
- **Eight rhetorical clefts came out of the article and the letters, and the
  pattern is now refused.** "What survives independent of any detector is the
  climatology", "What this interprets is the detector", "What we do not claim is
  equally deliberate" and five more front-loaded an assertion for effect, two of
  them in the same words in the discussion and the conclusion. Each became the
  plain claim it had been dressing up, and a sentence-level check now refuses any
  sentence-initial "What ... is/are" across the two roots, the three letters, the
  three highlights files and the three checklists. A heading survives it, because
  the pattern has to reach a copula inside its own sentence, and lowercase "what"
  is ordinary speech. Two probes write a cleft back into the article and into a
  cover letter, and both fail.
- **All three cover letters dated the reporting collapse against the wrong layer.**
  Each said the NASA POWER gap-fill ran across the "1990-2019 reporting collapse".
  1990-2019 is when the Ugandan stations stopped filing; POWER spans 1988-2007 and
  closes the 1990-2007 part of that gap, after which ERA5 takes over, which is what
  the README's data table and the article's own data section state. The letters now
  read 1990-2007. No numeric pin could have caught it, since both years are printed
  somewhere in every bundle: the coherence check compares values, not which pair of
  them belongs to which series.
- **All three cover letters quoted a number no bundle printed.** The pooled
  random-null F1 measures 0.0716 and the article prints it as 0.072
  [0.064, 0.080], so each letter carried four decimals a reader could not find in
  the paper it introduces. The letters now print 0.072, and the pin that had
  demanded four decimals was retargeted to three with the reason written beside
  it rather than deleted. A new check then traces every numeric claim in each
  letter and each highlights file into the composed root and supplement of the
  bundle that carries it, after LaTeX comments are stripped, so a figure that
  survives only in a `%` line does not count as published: 61, 57 and 57 claims in
  the three letters, 4, 5 and 6 in the three highlights files, none orphaned. The
  highlights are mined from their bullets alone, because the note beneath them
  states the journal's 85-character rule, which is a rule about the file and not a
  finding the article has to print.
- **The *Climate Risk Management* letter omitted two of the three declarations the
  other packages carried.** Competing interest, funding and generative AI: the
  letter stated only the first, so the same author disclosed two positions to one
  desk and three to another. Both sentences were added in that journal's wording,
  and one pin now requires all three positions in all three letters. Deleting the
  funding sentence from one letter and the AI sentence from another each fail.
- **Program size in the software venue's availability statement was stale:** 17,600
  to 17,700 lines overall and 14,657 to 14,695 under `src/`, recounted from the
  tree. The count is self-referential by design, since the release gate is one of
  the modules being counted, so any later edit to `src/verify_release.py` invalidates
  the sentence: it moved again during this revision when two prose checks were added,
  which is why the inventory is the last measurement taken before the bundles are
  cut. The pin refuses any package whose statement has drifted.
- **Model-shaped writing removed from the remaining submission surfaces.** The
  three letters and the two composed highlights files still carried the tells the
  manuscript had been cleared of: a spaced hyphen used as a parenthesis, emphasis
  used to steer the reader, cleft openers of the form "What matters here is not X.
  It is Y.", and the F1 excesses spelled out at a precision the article does not
  use. They were rewritten at sentence level, and the IJDRR abstract lost its cleft
  opening on the way (242 words to 241). No measured value, pinned substring or
  technical contrast changed.
- **Front matter now fits the target journal's desk checks.** *Climate Risk
  Management*'s guide for authors caps the abstract at 250 words and allows a
  maximum of six keywords; the manuscript carried 318 words and ten keywords,
  one of them (`UCASI`) a paper-internal abbreviation the guide rules out. The
  abstract was compressed to exactly 250 words with no claim or measured value
  dropped, and the keyword list cut to six (climate intelligence, anomaly
  detection, early warning, ERA5, Uganda, reproducible evaluation). Both limits
  are now gate-checked, and both pins were negative-probed.
- **Three claims this changelog made about the journals' rules were wrong, and
  the source was corrected against the guide pages.** (i) The entry above said
  the guide "allows a maximum of six keywords"; all three target journals say
  "You are required to provide 1 to 7 keywords". Six is now recorded as this
  paper's own stricter cap, not as a journal rule. (ii) The page-style audit said
  a numbered `elsarticle-num` bibliography was compliant: *Climate Risk
  Management*'s reference style is author-date ("Single author: the author's name
  ... and the year of publication", list "arranged alphabetically and then
  chronologically"), so `manuscript/main.tex` and `manuscript/supplementary.tex`
  were converted to `elsarticle-harv` and all 84 bare `\cite` commands to `\citep`
  after checking that every one of them sits in a parenthetical position and that
  all 67 cited keys carry an author and a year. (iii) The audit invoked Elsevier's
  "Your Paper Your Way" allowance; that phrase appears in none of the three guides.
  What they state instead is "This journal does not set strict requirements on
  reference formatting at submission ... Our journal reference style will be applied
  to your article after acceptance, at proof stage", which covers references and not
  layout or length. The same correction was applied to the budget comment in
  `src/verify_release.py`.
- **Release metadata described a deposit that already exists as one that does not.**
  `CITATION.cff` called its DOI a "PLACEHOLDER" and the README said a citable DOI was
  "one release away" with `none is hard-coded here on purpose`. The record is public
  (Zenodo 24596921, resource type *software*, open, 8.8 MB, first version published
  2026-11-27, tags `v1.0.0` and `v1.1.0`), so both files now state the actual
  identifiers and the README documents the release step that has to be run before
  each submission so the archived tree matches the manuscript being sent. The
  manuscript's availability statement cites the concept DOI, which resolves to the
  newest version, instead of pinning a version number that the next release makes
  stale. `CITATION.cff` and `.zenodo.json` also lost the "ground-truth-honest"
  wording the prose audit retired elsewhere; the published Zenodo description still
  carries it and will pick the change up on the next release.
- **Model-shaped writing removed from the submitted prose.** `main.tex`,
  `COVER_LETTER.md` and `HIGHLIGHTS.md` carried AI writing tells: self-awarding
  virtue labels ("ground-truth-honest", "an honest verdict", "publishable because
  it is honest"), em-dash aside pairs, ", not X" tail anaphora, sentence-initial
  "Notably/Critically/Taken together", and "(Novel …)" caption labels. These were
  rewritten at the sentence level without changing any measured value, pinned
  substring or technical contrast; the remaining "rather than" uses are genuine
  scientific distinctions (point-like vs clustered, no-data vs zero).
  `verify_release.py` now bans the virtue labels across all three surfaces and the
  pin was negative-probed (re-inserting "honest verdict" fails the gate).
- **Seasonal forecast API URL (`src/fetch_seasonal.py`, `src/config.py`):** the
  Open-Meteo seasonal endpoint was called with `models=ecmwf_seasonal` (invalid);
  corrected to `models=ecmwf_seas5` per the API documentation. All 19 districts
  now fetch 7-month SEAS5 forecasts successfully (133 district-months).
- **Hard-coded counts in the dashboard (`dashboard/app.py`):** the sidebar and the
  benchmark header still advertised "24 detectors", "Friedman χ²(23)", "the full
  24-row table" and "five cross-sectional methods … within 1.22×" after the benchmark
  had grown, and the family classifier knew only SARIMAX/Structural TS as temporal.
  Every count is now read from the artefacts (`len(benchmark.csv)`,
  `n_detectors - 1` from `friedman.json`, the BH-survivor count and maximum ratio from
  `random_null.json`), Temporal IF is drawn as its own `temporal (lag-window)` family,
  the benchmark table carries the per-detector null ratio and BH q, and the Risk
  Nowcast tab renders the conformal intervals with their measured coverage while the
  Impacts tab renders the World Bank cross-check as the negative result it is. The
  stale literals are now gate failures, so this class of drift cannot recur silently.
- **A one-sided interval verdict (`src/early_warning.py`):** `prediction_intervals`
  wrote a verdict that recommended the ridge carry model because its test RMSE was
  lower, while the same artefact measured that model's 90% band covering only 0.829 of
  held-out transitions against 0.886 for persistence. The verdict is now two
  statements — the better point forecast and the conservative band are different
  models — and names violated exchangeability under a chronological split as the reason
  the shortfall is reported instead of smoothed. `verify_release.py` asserts the
  wording, so a future re-run cannot quietly restore the promotional version.
- **Stale results digest:** `results/results_digest.json` still carried the
  14-detector Friedman result (χ² = 20.29, p = 4.4e-4) recorded before the two
  torch sequence autoencoders joined the benchmark, while `results/friedman.json`
  and the manuscript report χ² = 28.77, p = 8.7e-6 over 24 detectors. Re-running
  `collect_results.py` re-syncs the digest, and the same run now folds
  `early_warning_summary` into it, which it had never included. The digest is what
  the dashboard's reproducibility page enumerates, so the mismatch would have been
  visible to a reviewer as the paper disagreeing with its own artifact.
- **Districts silently rendered as "no data" (`dashboard/app.py`):** the
  choropleth shaded the 16 districts that carry an ERA5 detection-panel score,
  while `results/district_coverage.json` reports 19 site-districts. Hoima, Kabale
  and Kasese have a station but no panel score, and were being painted with the
  same grey as the 116 districts never observed. A fourth class, *site, no panel
  score*, is now styled, legended and captioned separately (16 + 3 + 116 = 135), so
  a user cannot read "no score" as "no data".
- **Packaging metadata out of sync:** `CITATION.cff` and `.zenodo.json` still
  quoted the original conference-paper title ("A Climate Intelligence Framework
  for Detecting, Validating and Assessing Weather Anomalies in Uganda") while
  shipping the retitled manuscript. Both now quote the current manuscript title;
  the Zenodo keyword list gains `early warning` and `risk nowcasting`.
- **Bibliography integrity (critical):** six cited works could not be verified
  against any indexed record and were removed — `rietsch2020`, `gunderson2022`,
  `boyd2022`, `wilkinson2023`, `khan2021` and the `white2023power` attribution.
  They are replaced by verified sources: Schmidl, Wenig & Papenbrock (2022)
  PVLDB 15(9):1779–1797; Mugagga, Kakembo & Buyinza (2012) Catena 90; Yue &
  Wang (2004) Water Resour. Manag. 18(3):201–218; and a landing-page dataset
  record for NASA POWER. Metadata errors corrected on the real entries
  (`zhao2019` author list, `chandola2009` title, `ord1995` → Getis & Ord 1992,
  `hirsch1984` dropped). Added the missing primary references for every method
  actually used (generalised ESD, Isolation Forest, LOF, one-class SVM,
  PELT, SHAP, scikit-learn, PyOD). The `masaba2023` entry is marked as pending
  author-supplied publication details.
- **Unsupported random-null value (critical):** the previously quoted
  size-matched random null of F1 ≈ 0.096 had no generating script anywhere in the
  repository. Recomputed from the held-out labels it is **0.069 [0.059, 0.079]**
  (analytic check 0.0690 at base rate 0.11155 and γ = 0.05; PR-AUC null 0.112
  [0.109, 0.116]). Consequence for the wording of the central claim, now applied
  consistently in `manuscript/main.tex`, `README.md`, `dashboard/` and the cover
  letter: five cross-sectional detectors remain nominally above the equal-budget
  null but by at most 1.22× (BH-significant: OneClassSVM, LOF, ECOD, COPOD, PCA),
  and only the two sequence autoencoders roughly double it. The dashboard reads
  the value from the artefact instead of hard-coding it, and the manuscript
  discloses that the 68.8% event coverage comes from the transductive
  operational surface and is therefore an upper bound.
- **Citation recency:** the reference list now favours current sources where the
  claim is not foundational (Blázquez-García 2021; Schmidl 2022; Gleixner 2020;
  Namwano 2024; WMO EW4All 2023; EM-DAT documentation; Venning 2025; Lam 2023),
  retaining older citations only for the methods themselves (STL, Sen, Mann–Kendall,
  LOF, PCA, SPI/SPEI, Getis–Ord, PELT, SHAP). All newly added entries were checked
  against the publisher record; unverifiable candidates were rejected rather than
  cited approximately.
- **Meteostat station ids double-counted (`src/meteostat_instrumental.py`):** the
  station column in `data/meteostat_daily.csv` is mixed-type, so pandas returned
  one numeric station both as an integer and as a string. Grouping on it counted
  13 "stations" instead of 12, split that station's record into two pseudo-station
  segments and added a spurious segment-wise Mann–Kendall test. Ids are now
  normalised to stripped strings before any grouping: `n_stations_daily` 12,
  `n_trend_tests` 11, Kabale's precipitation series rejoined to 22,526 rows
  (1926-01-01 onward, τ = −0.356). The cross-validation pairs are unaffected.
- **Index saturation reported as a limit, not a severity (`src/drought_indices.py`):**
  the reduced probability is clipped at Pₑ = 10⁻⁶ before the normal quantile, so
  every SPI/SPEI value is bounded at ±4.753. A −4.75 was therefore being quoted as
  a record drought minimum when it only marks saturation of the transform. The
  clip is now a named constant, `drought_summary.json` gains an
  `index_saturation` block (42 ERA5 SPEI₃ and 43 SPEI₆ district-months sit on the
  bound, ~1.2% of each panel; nine century in-situ cells; no ERA5 SPI cell comes
  close) and `register_droughts_matched` / `register_droughts_missed` name the
  events instead of only counting them. The manuscript states the bound in methods
  and quotes only unsaturated minima in results.
- **Impact windows silently truncated (`src/ag_linkage.py`, `src/coffee_linkage.py`):**
  the modern ERA5 linkage was capped at a literal 2023 while the panel runs to 2025
  and the FAOSTAT series to 2024, so the cereal and coffee blocks were fitted on
  fewer years than the rest of the paper. Both now take every panel year the outcome
  series covers (2008–2024; n = 17 cereal, 16–17 coffee) and the two crops share a
  common footing.
- **Figures could contradict their own captions (`src/figures_power.py`,
  `src/figures_coffee.py`):** the century-chronology panel plotted annual minima
  over all months while its title claimed a growing-season index, and its yield
  panel pooled the two observation substrates onto one regression line — the exact
  error the methods warn against. Panel A is retitled, panel B now fits each
  substrate separately from the released `ag_yield_climate.csv` join (0/2 fits
  significant, n = 26 and 17), and every year span in these legends is read back
  from the artefact instead of written as a literal.
- **Stale numeric transcription sweep:** the release gate only requires a correct
  string to appear somewhere, so superseded values could persist in prose that the
  gate never looked at. Every number in the in-situ, POWER, drought, World Bank,
  cereal, coffee, yield-forecast and seasonal subsections, their figure captions,
  `README.md` and the unreleased `CHANGELOG.md` entries was re-read against the
  current artefacts and corrected (register drought corroboration 4 of 5, WB
  cross-check r = 0.076 / p = 0.78, 1,551.8 mm, 3,528 scored district-months, 107,393
  district-days, 38 register events, 2025 projection, 127 bulletin lines). No value
  was adjusted to preserve a claim; where the artefacts contradicted the narrative
  (the 2018 yield year is a documented drought year but has an *above*-normal
  long-rains index) the narrative was rewritten.
- **Every re-sourced number is now an enforced assertion (`src/verify_release.py`):**
  the sweep's blind spot was structural, so the gate gained ~20 pins that re-derive
  the transcribed values from their artefact (saturated-cell counts, ERA5 SPEI
  standard deviations, the register event IDs and their unsaturated minima, the
  register composition, the cereal/coffee windows and coefficients, the in-situ
  station and trend tallies, the drought early-warning hit/false-alarm counts) and
  two negative pins that refuse a saturated index quoted as a minimum. The count
  went 94 → 95 → 113 → 116 → 131 → 141 → 158 across this revision (dashboard, then submission prose,
  then the manuscript-tree and self-referential pins, then the register provenance
  section, then the register scope sensitivity section, then the figure-caption and
  README sweeps); all pass.
- **Four figure captions described artwork that had moved (`manuscript/main.tex`,
  `src/figures_wb.py`, `src/wb_climate_check.py`):** a PNG is regenerated with its
  figure, its caption is not, and four of the 22 had drifted. The hotspot map quoted
  a Gi* of $z=3.50$ that no released artefact produces (`district_anomaly.csv`
  peaks at 2.98, which is what the artwork prints and what the body text and the
  letter already said), 15 non-significant districts where the table has 18, and 119
  unobserved districts where the 135 − 19 partition gives 116. The nowcast caption
  promised bubble size and colour encoding risk on a choropleth that labels its six
  highest-scoring districts, and eight Extreme districts at a stamp carrying
  thirteen of the 19. The World Bank caption called joined `"-o"` series "(bars)",
  called the unweighted district mean "district-weighted", and the panel's own
  legend asserted "the 16 districts": `era5_daily.csv` has 19 contributing sites,
  16 of them with a full record from 2008 (Hoima, Kabale and Kasese join only in
  2024), and 16 × 18 + 3 × 2 = 294 complete district-years. `wb_climate_check.py`
  now publishes the tally it measures as `era5_sites` / `era5_sites_full_record`,
  the legend reads those fields instead of a literal, and `fig_wb_check.png` was
  regenerated; every previously pinned value in the artefact (r = 0.076, p = 0.78,
  1,551.8 mm, 131.5% of normal) reproduced unchanged. Claims that were found to be
  *correct* — the 16 full-record sites in the study-area caption, the 0.491–0.558
  ROC span, the coffee +1.24%/yr slope, the 0.67 yield skill ratio — were verified
  and left alone.
- **Sixteen new pins bind the captions and both READMEs to the artefacts
  (`src/verify_release.py`):** ten read the caption back against the table it
  illustrates or against the script that drew it — the hotspot partition and its
  z-maximum, the nowcast stamp, band count and labelled-district count parsed out of
  `figures_early_warning.py`, the panel-(a) marker letters parsed out of its
  `ax.plot` calls (with "bar" refused in that segment), and the ERA5 site counts
  re-derived independently from `data/era5_daily.csv` rather than taken on the
  artefact's word — and six recompute the headline null from `benchmark.csv` and
  `random_null.json`. Both READMEs were still quoting an entire retired reference
  (base rate 0.1115, null F1 = 0.069 [0.059, 0.079], six BH survivors at up to
  1.22×, TemporalIF ROC 0.519 / q = 0.26, 68.8% coverage, ROC span to 0.532) that the
  manuscript had already left behind; they now carry the measured 26-detector spans
  (non-sequence ROC 0.491–0.538, PR-AUC 0.117–0.137 against a 0.1256 base rate, best
  cross-sectional F1 = 0.086 from SARIMAX, pooled null 0.0716 [0.064, 0.080], three
  survivors at ≤ 1.20×, 68.4% coverage) and the gate refuses the retired literals.
  All 16 were proven non-vacuous by single-site corruption (11 caption probes, 8
  README probes): each trips exactly its own check, and each restore returns a clean
  run. Pins match after whitespace, en/em-dash and multiplication-sign
  canonicalisation, because `main.tex` is hard-wrapped and the two READMEs use
  different dash conventions.
- **Six register rows carried the pipeline's ground truth without a source
  (`data/disaster_register.csv`, `src/disaster_register.py`,
  `data/register_provenance.json`):** UG-033 to UG-038 — the 2024–2025 events, which
  include the register drought whose corroboration is RQ5's headline — shipped with
  the literal `[reconstructed - confirm source]` in the source column, and the
  exact-match gate could not see it because it only compared the register's event
  count and type composition with the text. Each row is now attributed to a retrieved
  record: the ECHO Daily Flash of 15 May 2024 and the ReliefWeb Uganda-floods disaster
  page, the IFRC DREF Final Report MDRUG050, the FEWS NET Uganda Key Message Update of
  May 2024, the ECHO flash of 27 March 2025 and the ECHO flash of 22 August 2025.
  `data/register_provenance.json` holds, per row, the URL, the publisher, the
  publication date, the verbatim sentence relied on and which register fields that
  sentence actually supports. Windows, regions and hazard types were left exactly as
  published, so every figure in the paper still describes the register it was computed
  on; `disaster_register.csv` was regenerated from `EVENTS` and its composition
  (38 events: 20 floods, 13 landslides, 5 droughts) is unchanged.
- **Two rows are wider than the records that cite them, and now say so:** UG-033's
  `Northern` label is named by no retrieved report (it contributes 5 of the row's 53
  anomaly-days, and the event is detected on the indices with or without it), and
  UG-036 brackets the whole calendar year 2024 while the cited bulletin documents a
  March–May meteorological drought over West Nile, Lango and Acholi. Narrowing UG-036
  to the documented window still meets the corroboration criterion (min SPEI₃ −1.33 →
  −1.13, min SPI₆ −1.22 → −0.68) but drops its anomaly-days from 74 to 11 and its
  district-months from 48 to 12, so the register was left as published and the
  discrepancy recorded rather than quietly resolved in favour of the headline.
- **That decision is now measured rather than argued (`src/register_scope_check.py`,
  `results/register_scope_sensitivity.json`, run_all stage after `collect_results`):**
  "the rows are not load-bearing" is a claim about the numbers, so the new module rebuilds
  the register with each disclosure applied and re-scores it through the *published*
  definitions — `collect_results.event_recall_leadtime()` (generalised to take a variant
  register rather than copying its logic), `ucasi.event_ucasi()`, and
  `drought_indices`' rounded two-decimal criterion — after first proving it can reproduce
  what was released: 100% agreement with the persisted `label_event` column on all 107,393
  district-days, the row order and per-event detection of `results/tables/event_recall.csv`,
  the 0.125577 test-partition base rate in `results/random_null.json` and the matched-drought
  set in `results/drought_summary.json`. Any mismatch aborts the module instead of describing
  a pipeline that no longer exists. Result: **no narrowing changes the event audit** —
  detection holds at 26 of 38 events (68.4%), the twelve undetected events, the 13-day median
  lead and the 4-of-5 drought corroboration are identical in all three variants, and UG-036
  still qualifies inside its documented window (min SPEI₃ −1.13 over 12 district-months).
  **Severity and the label prior do move:** UG-033 loses 2.8 points (70.1 → 67.3) and its fifth
  rank to UG-010; UG-036 loses 21.9 points (65.8 → 43.9), falls from 7th to 18th and from High
  to Moderate, promotes eleven events by one rank and lifts UG-009 into the High band; and
  1,096 of 12,967 labelled district-days disappear, taking the test positive rate from 0.1256
  to 0.1002 — which is the decisive point, since `label_event` is what the held-out benchmark
  of RQ1 is scored against, so a narrower register means re-deriving every held-out score in
  the paper rather than editing a CSV. Published values are unchanged (nothing committed was
  re-derived), the threats section now quotes these figures, and
  `check_register_scope()` (10 checks) pins them: the replication guards must be true, the
  measured rows must be exactly the rows provenance flags, each narrowing must use the
  `documented_window` provenance records, the released CSV must still hold the row the
  sensitivity varied, and every event-audit and severity figure in the text is matched back to
  the JSON — 10 audit strings and 7 severity strings, all derived rather than typed, plus the
  cover letter's compressed version of the same finding. Every one of those
  figure-binding assertions was verified negatively: seven independent corruptions of the
  artefact trip exactly the seven checks that read it and nothing else, and drifting either
  compressed figure in the letter trips the letter's pin. Restoring both files returns the
  gate to green.
- **The 2024 drought row was labelled with a district it cannot cite
  (`manuscript/main.tex`):** the results text called UG-036 "the 2024 Karamoja crisis",
  a name inherited from an earlier draft. Karamoja is outside the 19-district ERA5
  panel and the cited bulletin reports ABOVE-average April–June 2024 rainfall there, so
  the sentence now names the 2024 Northern drought and the sub-regions the source names.
- **Register provenance is a gate section of its own (`src/verify_release.py`,
  `check_register_provenance()`, 14 checks):** the released CSV must equal the `EVENTS`
  list row for row, because `run_all.py` regenerates the file from that list and an
  edit applied to one side alone would rewrite the ground truth of RQ1 and RQ5
  mid-pipeline. No row may ship without an attribution; every resolved row must carry
  an https URL, a publisher, a date and a verbatim quote; each record must restate the
  type, window, regions and source tag of the row it documents (two of the six tags had
  already drifted from the CSV when this was written); the over-wide rows are asserted
  by identity rather than by subset, since a truthiness test on a block that every row
  carries would pass while saying nothing; and the manuscript and cover letter may
  describe only the scope the file supports, with the letter's count of over-wide rows
  derived from it. Each resolved row must also be reachable from the printed reference
  list — `references.bib` gains six `@misc` entries (the ECHO Daily Flash of 15 May 2024,
  the ReliefWeb Uganda-floods disaster page, the IFRC DREF Final Report MDRUG050, the
  FEWS NET key message update of May 2024, and the ECHO flashes of 27 March and
  22 August 2025), every key whose URL a provenance record relies on must be cited by a
  sentence in the text, and the check reports how many provenance URLs (5 of 11) remain
  secondary records with no bib entry of their own. The stale disclosure and the
  "with per-event citations" claim it
  replaced are refused outright, and the README's assertion count is pinned again —
  which is how the first run of this section caught the README still claiming 116.
- **Methods and results disagreed on the evaluation length (`manuscript/main.tex`):**
  the detector-comparison methods announced the Friedman statistic "over the five
  test years" while the results section reported it over the seven years the split
  actually holds (2019--2025, `results/friedman.json`). Both strings existed, so the
  exact-match gate passed. The methods sentence now says seven, and the gate pins
  the test-year count to the artefact so the two sections cannot diverge again.
- **Cover letter and highlights were the unchecked surface (`manuscript/`):** both
  files had drifted a full pipeline behind the release (16 districts, a 32-event
  register, event coverage 68.8%, "six of the twenty-four" BH survivors, a 1.22x
  null ratio, `G_i* = 3.50`, World Bank `r = 0.06, p = 0.83`, a Kampala `tau = 0.42`
  no artefact produces) and the release gate never read them. They are restored and
  re-sourced line by line against `benchmark.csv`, `random_null.json`,
  `friedman.json`, `spatial_stats.json`, `district_anomaly.csv`,
  `wb_climate_check.json`, `drought_summary.json` and `disaster_register.csv`, and now
  also carry the findings this revision established: the 4-of-5 drought
  corroboration with the +-4.75 saturation bound, the 2018 documented-drought-but
  -above-normal-index result, the six register rows that were awaiting a citation at
  the time (sourced two entries below), and
  the 13.7% figure as the land-area share it measures rather than a district share.
  A new `check_submission_docs()` gate section (19 checks) pins those claims and
  refuses the superseded literals; it skips on a fresh clone, where the two files
  are legitimately absent because `manuscript/` is untracked until publication.
- **Dashboard reported a saturated value as a record (`dashboard/app.py`):** the
  Impacts tab printed "−4.75 at Masindi" as the deepest century month and credited
  the indices with singling out 2018 as the worst yield year. Both are now derived:
  the tab reads `index_saturation` to state that −4.75 is the clip bound rather than
  a severity, names the window minima that sit on it, and takes the worst-yield-year
  claim from `ag_yield_climate.csv` — which shows that year's long-rains index is
  above normal, so the register event lands and the season index does not.
- **A second manuscript existed in the tree, invisible to the gate (`src/verify_release.py`):**
  a pre-revision copy of the manuscript sat at the repository root (1,950 lines) still
  carrying `SPEI = -4.75` as a drought minimum, "the record driest growing season", 16
  districts, 68.8% event coverage, the 1.22x null ratio and `G_i* = 3.50` — every claim
  this revision removed, one glob away from being compiled or uploaded instead of
  `manuscript/main.tex`. Nothing referenced it and it contained no section absent from the
  current manuscript, so it was parked as `manuscript_main_pre_revision.tex.bak` behind the
  gate's single-root rule. The park has since been cleared, and the clearance was audited
  before the file was removed: re-run claim by claim against the live manuscript, the draft
  still asserted every value this revision retired — `five test years` (1), `-4.75` (2),
  `record driest` (1), `16 districts` (2), `68.8` (3), `1.22` (8), `3.50` (1) and the
  `per-event citations` phrase (1), each of which appears zero times in `manuscript/main.tex`
  — while the only heading unique to it was a caption re-wrap artifact. A file whose every
  distinct claim is a refuted one is not a revision diff, it is a misreport one glob away, so
  it is deleted. `manuscript/` is untracked in this repository (the manuscript was removed
  from history until publication), which means the `.bak` was never part of that history
  either: the record of what changed is this changelog, which names each retired value
  where it was found and what replaced it (the fuller working log,
  `review/03_Major_Revision_Log.md`, is kept outside the release bundle). The gate's
  requirement of exactly one compilable LaTeX root in the tracked tree is unchanged and was
  verified negatively: a decoy `\documentclass` file at the root makes it fail and name the
  intruder.
- **Prose was quoting the gate's own size (`manuscript/COVER_LETTER.md`, `README.md`):** the
  cover letter had already gone stale the way the manuscript had, writing "the gate now runs
  95 such checks" two revisions after that number changed. It now states the property — every
  headline number re-derived from its artefact, stale values refused, non-zero exit — and a
  new pin rejects any check count in the submission documents. The README's tally is the one
  place the number belongs, so it is asserted against the run that reads it: adding a check
  without editing that sentence now fails the build — which is how the README's "114
  assertions" was caught by the run that had reached 116.
- **Explanation artefacts that did not reproduce themselves (`src/explain.py`):** the
  surrogate's local attributions were the only persisted outputs in the pipeline that a
  clean re-run could not reproduce byte for byte. The cause was not the seed: the
  explanation stage fits a `RandomForestRegressor` with `n_jobs=2`, and
  `predict_proba`/`predict` sum tree outputs into a shared buffer in job-completion
  order, so float non-associativity perturbs the last bits of every row output even with
  `random_state` fixed. Those bits decide which side of a printed rounding boundary a
  value falls on, so the SHAP tables were unstable across runs. `n_jobs=1` restores
  determinism; it was verified by running the full stage twice and hashing all seven
  artefacts it writes (`shap_values.npy`, `shap_row_outputs.npy`,
  `shap_expected_value.json`, `explain_summary.json`, `tables/shap_importance.csv`,
  `tables/permutation_importance.csv`, `tables/shap_sample.csv`) — identical, and the
  held-out surrogate AUC the text quotes (0.898) unchanged. The parallel copy of the
  stage, `src/_explain_fast.py`, wrote the same artefacts from an older single-split
  design and was deleted rather than left as a second, quieter definition of the paper's
  explanation section.
- **A printed table row that contradicted the grid it prints (`manuscript/main.tex`):**
  the hazard-stratified table listed Landslide / weather-only / daily as ECOD at ROC-AUC
  0.581, PR-AUC 0.030, MCC 0.008. In `results/benchmark_stratified.csv` the best-ROC
  detector in that cell is LODA at 0.590, PR-AUC 0.028, MCC 0.006; ECOD is not that cell's
  maximum. The row is corrected to the artefact. Re-deriving all thirty printed rows from
  the CSV found this one mismatch and no other, which is why the whole table is now
  asserted rather than spot-checked.
- **Consistency sweep of every surface against every other (`src/verify_release.py`):**
  the manuscript was audited claim by claim against its own tables, captions, README,
  dashboard, `run_all.py` and the released artefacts. Sentence-level gates had held for
  months while relations between surfaces drifted; every finding below was verified
  against the artefact that settles it, and each became a pin. Repaired: RQ1 quoted F1 excesses
  against the wrong null and called LoOP's sub-chance ROC a weakness of the family;
  RQ1b claimed "the only cell" for one of two, a 1.8x margin over the random-alert null
  where the grid gives 3.8x, and
  named seven of the grid's eight detectors; the
  in-situ paragraph let the single cross-catchment pair's $r=0.78$ stand as though it
  bounded the agreeing pairs and miscounted the usable pairs; the conclusion dated the
  reporting collapse as 1988–2007 where every other surface says 1990–2007 (1988–2007 is
  the POWER *retrieval* window) and credited the gap-fill with the ERA5 escarpment
  superlative, whereas the gap-fill's own significant drying is 15 of the 19 districts'
  relative humidity; the methods section and the data table both dated the
  POWER/Meteostat validation as "their 1988–89 overlap", a join that was never run — the
  only usable station pair shares 54 months, 1994-08 to 2007-12 (r = 0.516, bias
  −0.01 °C), and `src/power_climate.py` now writes that measured span into
  `power_summary.json` instead of leaving it to memory; and the RQ5 lead statistics were
  quoted without their denominator, since the median and the ≥3-day share are computed
  over the 33 events the ensemble flagged somewhere in the three-week look-ahead, not
  over all 38, which the text now states; the threats section quoted conformal
  coverages (0.869/0.841) that the fitted artefact had since superseded, thirteen
  dashboard tabs where there are fourteen, and an ERA5 area share that was never
  computed; the availability section named scripts that did not exist and omitted the
  enrichment chain, which is now wired into `run_all.py` (`fetch_physical`, `fetch_mjo`,
  `fetch_instability`, `fetch_radar`, `preprocess_enriched`, `detect_stratified`) with its
  stage list, README chain and the gate's own expectation agreeing. A new 35-check
  section, `check_consistency()`, asserts exactly these cross-surface relations: the
  bootstrapped ROC points reproduce the published benchmark row for row, the shipped
  verification summary reproduces that table, every row of the stratified table is the
  released grid's best-ROC cell with the caption's `n` and base rates read from the same
  file, every superlative the prose claims over the grid is recomputed over all 240
  cells, the methods section names exactly the grid's eight detectors, the abstract's
  span (19 districts, 13 fetched variables, 18 ERA5 years, 91 in-situ years, 5.1x) and its
  autoencoder finding (1.67x and 1.65x the null F1, ROC 0.527-0.558) come from
  `config.py`, `meteostat_summary.json`, `wb_climate_check.json` and `random_null.json`,
  the study area's areal scope (19 of 135 districts, 13.7% of the national district area,
  the ERA5 sub-panel at the same share) is recomputed from the km-squared fields of
  `district_coverage.json` rather than matched to the printed number,
  the gap-fill is validated by the artefact that measured it (the overlap span, station,
  correlation and bias the methods section and the data table print are both read from
  `power_summary.json`, as are the conclusion's warming and drying tallies), and the event
  audit is bound to `event_recall.csv` wherever it is restated — the results-section tally
  with its per-hazard tiers, the same tally inside the sensitivity paragraph, the lead
  median, its 33-event denominator, and the conclusion's repeat of the headline — where a
  bare substring would have passed on either copy alone,
  the README's stage chain is `run_all.py`'s chain, every script the availability section
  names exists in `src/` and is a stage or a stage's module, the method vocabulary is used
  only in the senses the methods section defines, and wordings the artefacts refuted are
  refused wherever they were corrected. Six of those pins were themselves wrong when
  first written — they compared a script name against a stage list, took the ninth of ten
  correlations as the group minimum, transposed a `$` in a LaTeX figure, required a
  math-mode delimiter the source does not use, dropped the closing `$` of the conclusion's
  coverage, and accepted a tally that only had to appear once anywhere in the manuscript — and
  each was corrected against the artefact rather than by relaxing the assertion. Two
  wordings disagreed with the artefact's own spelling of the value they quote, a data-table
  row naming the station "Entebbe" where the record says "Entebbe Airport" and prose
  spelling out a count the pin derives as a digit; both were moved to the artefact's form.
  The gate's own `lint()` helper was
  missing, which made the section crash instead of report. Every new pin was exercised
  negatively: forty-five targeted corruptions of the manuscript and the READMEs, each
  aimed at one pin, were refused by the pin that owns it, and so were five artefact drifts
  (a bootstrapped ROC point moved off its benchmark row, the coverage artefact's ERA5 area
  share moved off the panel's, and the POWER summary's overlap months, its bias and its
  significant-drying district tally each moved off the prose that quotes them). Every case
  restored the file it had corrupted and verified the restore against the original before
  the next case ran. The README
  tally, asserted by the final check, now reads 193.

## [1.0.0] - 2026-11-26

First public, citable release of the reproducible pipeline and manuscript.

### Added
- **Detection benchmark (RQ1):** held-out evaluation of unsupervised anomaly
  detectors against an external disaster register, with bootstrap CIs and a
  size-matched random null showing apparent coverage is a window-size artefact.
- **Spatial risk (RQ2):** Global Moran's I and Getis–Ord Gi* district hotspots.
- **Explainability (RQ3):** SHAP + permutation importance for the detection signal.
- **Climatology (RQ4):** STL seasonal strength, Mann–Kendall + Sen's slope,
  PELT change points, multi-seed F1 stability.
- **Century in-situ record:** Meteostat bulk daily series (12 stations, 1926–2026)
  driving long trends and an ERA5↔station cross-validation (r = 0.95–0.999).
- **Independent gap-fill (NASA POWER / MERRA-2):** daily T2M / RH / shortwave for
  19 districts over 1988–2007, closing the 1990–2007 in-situ reporting collapse;
  19/19 districts warm and 15/19 dry significantly.
- **Derived drought indices (SPI/SPEI):** gamma / Pearson-III indices that
  independently confirm 3 of 4 documented register droughts.
- **Agricultural impact linkage:** 64-year World Bank/FAOSTAT cereal yield vs
  growing-season drought, reported as an honest two-sided result.
- **UCASI** severity index and **RQ5** event-recall / lead-time analysis.
- Reproducibility scaffolding: `run_all.py`, `requirements.txt`, `LICENSE` (MIT),
  `CITATION.cff`, `.zenodo.json`, `.gitignore`, this changelog.

### Notes
- Every reported number is computed by the pipeline; no values are fabricated.
- Large raw/derived data files are gitignored and regenerated by `run_all.py`.
- A citable Zenodo DOI is minted by publishing a GitHub release with the Zenodo
  bridge enabled (see README "Citing & archiving").
