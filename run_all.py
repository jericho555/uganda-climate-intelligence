"""One-command reproduction of the Uganda Climate Intelligence pipeline.

Usage:  python run_all.py [--skip-optional] [--no-fetch]
Order:  see STAGES below -- fetch (incl. the RQ1b physical layers) -> preprocess
        -> detect -> random-null
        reference -> spatial/temporal -> climate layers -> enriched panel ->
        hazard-stratified re-run (RQ1b) -> impact layers ->
        UCASI -> early warning -> explainability -> figures ->
        drought EW -> yield forecast -> seasonal outlook -> bulletin ->
        digest -> register scope sensitivity ->
        (OPTIONAL_STAGES: event-level / statistical verification) ->
        graphical abstract -> venue packages -> release gate.

``--skip-optional`` omits the additive methodology-verification stages
(``verify_events``/``verify_cv``/``verify_stats``/``probe_predictors``) that are
slow or network-dependent; they write new artefacts only, so the release gate is
unaffected either way.

``--no-fetch`` is the offline reproduction mode: it skips every network stage
(all ``fetch_*`` stages plus the online citation check ``check_ref_index`` and,
in the optional block, the ``probe_predictors`` reachability probe) and reruns
only the analysis, figures, CPU verifications and the release gate from the
data already on disk. Use it when the upstream APIs are rate-limiting (HTTP 429)
or unavailable -- a partial re-fetch can rewrite an input and silently corrupt a
verified artefact, whereas ``--no-fetch`` never touches the network. It assumes
``data/`` and the persisted ``results/`` already exist (as in a released bundle).

The final stage (``verify_release``) re-checks the deliverables themselves --
figure mirrors and resolution, cross-references, artefact arithmetic, dashboard
rendering -- and raises SystemExit if any check fails, so a broken bundle stops
the run instead of being reported as ``[done ...]``.
"""
import sys
import time
import traceback
import runpy
from pathlib import Path

SRC = Path(__file__).resolve().parent / "src"
sys.path.insert(0, str(SRC))

STAGES = [
    ("fetch_era5", "ERA5 (Open-Meteo) daily data"),
    ("fetch_meteostat", "Meteostat century-scale in-situ daily record (range extension)"),
    ("fetch_agriculture", "World Bank cereal production/area/yield (impact layer)"),
    ("fetch_coffee", "OWID/FAOSTAT Ugandan green-coffee production (signature export impact layer)"),
    ("fetch_power", "NASA POWER daily T2M/RH/solar 1988-2007 (independent gap-fill)"),
    ("fetch_wb_climate", "World Bank climate indicators (SPEI, precipitation normal, exposure) via api.worldbank.org"),
    ("fetch_boundaries", "OCHA Uganda COD district polygons + site->district join"),
    ("fetch_physical", "ERA5 hourly soil moisture + runoff, GloFAS discharge (RQ1b layer)"),
    ("fetch_mjo", "NOAA PSL OLR-based MJO index, daily (RQ1b intraseasonal layer)"),
    ("fetch_instability", "Copernicus CDS CAPE + total column water vapour (RQ1b thermodynamic layer)"),
    ("fetch_radar", "Sentinel-1 SAR sigma0 (VV) monthly composites (RQ1b surface-observing layer)"),
    ("disaster_register", "Disaster ground-truth register"),
    ("preprocess", "Seasonal anomalies + labels"),
    ("detect", "Detector benchmark + evaluation"),
    ("region_label_check", "Sensitivity of event labels to the boundary register's regions"),
    ("_recover", "Friedman + full-period ensemble map (idempotent fallback)"),
    ("random_null", "Size-matched random-flag null + BH-controlled Monte-Carlo tests"),
    ("spatial", "Moran's I / Getis-Ord hotspots"),
    ("temporal", "STL / Mann-Kendall / change points"),
    ("meteostat_instrumental", "Century in-situ trends + ERA5 cross-validation"),
    ("power_climate", "POWER reliability + continuous temp/RH trends across dark period"),
    ("drought_indices", "SPI / SPEI derived drought indices + register validation"),
    ("preprocess_enriched", "Physical-layer-enriched panel for the stratified re-run (RQ1b)"),
    ("detect_stratified", "Hazard-stratified benchmark: 3 hazards x 5 feature sets x 2 scales x 8 detectors"),
    ("wb_climate_check", "Our SPEI/precipitation against the World Bank indicator series"),
    ("ag_linkage", "Growing-season drought vs detrended cereal yield (impact novel finding)"),
    ("coffee_linkage", "Coffee production anomaly vs moisture across substrates (confounding demo)"),
    ("ucasi", "Uganda Climate Anomaly Severity Index"),
    ("early_warning", "UCASI forward risk nowcast + honest skill (RQ6)"),
    ("_typematch", "Type-matched early-warning + size-matched random null"),
    ("explain", "SHAP / feature importance (deterministic held-out surrogate)"),
    ("figures", "Publication figures"),
    ("figures_power", "Gap-fill + drought/yield figures"),
    ("figures_maps", "Study-area, risk, gap-fill and null-comparison maps"),
    ("figures_coffee", "Coffee production + sign-flip correlation figure"),
    ("figures_early_warning", "EWS architecture + risk-nowcast + conformal-interval figures"),
    ("figures_wb", "World Bank SPEI and precipitation cross-check figure"),
    ("fetch_seasonal", "ECMWF SEAS5 seasonal forecast via Open-Meteo"),
    ("drought_early_warning", "Threshold SPI drought early warning"),
    ("yield_forecast", "National growing-season SPI -> cereal-yield forecast"),
    ("seasonal_outlook", "Seasonal outlook downscale + drought EW integration"),
    ("figures_drought_ew", "Drought early-warning district map"),
    ("figures_yield", "Yield-impact forecast figure"),
    ("figures_seasonal", "Seasonal outlook figure"),
    ("bulletin", "Automated climate risk bulletin (Markdown)"),
    ("collect_results", "Results digest + event-recall/lead-time (RQ5)"),
    ("register_scope_check", "Cost of narrowing the register rows wider than their sources"),
    ("check_ref_index", "Crossref/OpenAlex/arXiv check on the refuted baseline draft"),
    # The last two core stages are the submission artefacts themselves. The graphical
    # abstract is drawn from the released result tables, so it has to run after every
    # stage that writes one; the venue packages copy those figures into three bundles,
    # so they run after it. The gate then refuses a package whose contents no longer
    # match the tree it was cut from, which is only meaningful if the packages are
    # rebuilt in the same run -- otherwise a clean clone would fail on a stale zip.
    ("figure_graphical_abstract", "Graphical abstract for the software-venue package"),
    ("build_venues", "Compose and pack the per-journal submission packages"),
]

# Additive methodology-verification stages (upgrades #1/#2/#5/#3). Each re-scores the
# already-persisted, leakage-free held-out outputs or probes external endpoints, and
# writes NEW artefacts only -- no published table or figure is edited -- so the release
# gate stays byte-identical whether or not these run. They are slower (bootstrap /
# resampling) or network-bound, so ``--skip-optional`` omits them.
OPTIONAL_STAGES = [
    ("verify_events", "Event-level lead-time verification: PoD/FAR/CSI vs size-matched null (#1)"),
    ("verify_cv", "Blocked-split audit + cluster bootstrap / leave-one-event-out CV (#2)"),
    ("verify_stats", "TFPW Mann-Kendall + bootstrap ROC-AUC CIs (#5; CPU-bound, slow)"),
    ("probe_predictors", "CHIRPS/SRTM/ERA5-Land/CDSE predictor reachability probe (#3; needs network)"),
]

FINAL_STAGE = ("verify_release",
               "Release gate: figure, manuscript, artefact and dashboard integrity")

# Network stages that are not named ``fetch_*``: the online citation-index lookup
# (core) and the predictor-reachability probe (optional). ``--no-fetch`` skips these
# along with every ``fetch_*`` stage, so the remaining chain reproduces fully offline.
NONFETCH_NETWORK = {"check_ref_index", "probe_predictors"}


def _needs_network(mod: str) -> bool:
    return mod.startswith("fetch_") or mod in NONFETCH_NETWORK


def _run(mod: str, desc: str) -> bool:
    print("\n" + "=" * 78)
    print(f"STAGE {mod}: {desc}")
    print("=" * 78)
    t0 = time.time()
    try:
        m = __import__(mod)
        if hasattr(m, "main"):
            m.main()
        else:
            # a few stages self-run through their own ``if __name__ == "__main__"``
            # block instead of a main() (disaster_register -> build, _recover ->
            # friedman+fullmap, figures_coffee -> fig_coffee); honour that contract
            runpy.run_module(mod, run_name="__main__")
        print(f"[done {mod} in {time.time()-t0:.1f}s]")
        return True
    except SystemExit:
        raise                                   # a failed gate must abort the run
    except Exception:
        print(f"[FAILED {mod}]")
        traceback.print_exc()
        return False


def main():
    skip_optional = "--skip-optional" in sys.argv
    no_fetch = "--no-fetch" in sys.argv
    if no_fetch:
        skipped = [m for m, _ in STAGES if _needs_network(m)]
        print("[--no-fetch] offline analysis mode: skipping network stages "
              + ", ".join(skipped) + " (using data/results already on disk).")
    for mod, desc in STAGES:
        if no_fetch and _needs_network(mod):
            print(f"[skip {mod} (--no-fetch): {desc}]")
            continue
        _run(mod, desc)
    if skip_optional:
        print("\n[skipping optional verification stages (--skip-optional): "
              + ", ".join(m for m, _ in OPTIONAL_STAGES) + "]")
    else:
        for mod, desc in OPTIONAL_STAGES:
            if no_fetch and _needs_network(mod):
                print(f"[skip {mod} (--no-fetch): {desc}]")
                continue
            _run(mod, desc)
    # the release gate always runs last so it sees every artefact this run produced
    _run(*FINAL_STAGE)


if __name__ == "__main__":
    main()
