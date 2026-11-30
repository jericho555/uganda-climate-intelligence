"""Pre-submission release gate: verify the bundle, not just the code.

Usage::

    python src/verify_release.py [--skip-dashboard]

Exit status is non-zero if any check fails, and ``run_all.py`` runs this as its
last stage so a broken bundle aborts the pipeline instead of printing a
``[done ...]`` line.

Every check here is a claim the manuscript or the README makes about its own
artefacts -- that the figures are mirrored and 300 dpi, that no reference is
orphaned, that the local-attribution matrix agrees with the rows it explains,
that the district arithmetic on the maps adds up. Each one is asserted rather
than printed as a warning, because a warning in a log is exactly how a stale
figure or a broken cross-reference reaches a submission.

The paper goes to three journals from one source tree, so the gate checks three
packages: ``manuscript/`` itself (Climate Risk Management) and the two bundles
``src/build_venues.py`` generates from it. A check raised about one of them is
prefixed with that journal's name, because the same claim has to hold of all three
and a report that says twice "the letter's base rate is the measured one" without
saying which package got it wrong is a report nobody can act on.
"""
from __future__ import annotations

import json
import re
import struct
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C                                     # noqa: E402

FAILS: list[str] = []
N = 0
LABEL: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    global N
    N += 1
    if LABEL:
        name = f"{LABEL[-1]}: {name}"
    print(("PASS  " if ok else "FAIL  ") + name
          + (f"   [{detail}]" if detail else ""))
    if not ok:
        FAILS.append(name)


class labelled:
    """Prefix every check raised inside the block with a scope.

    The three venue packages have to satisfy the same assertions, and a report that
    prints "the letter's base rate is the measured one" three times over tells a
    reader nothing about which package failed. Re-scoping at the point of the call
    keeps one copy of each pin instead of three that can drift apart.
    """

    def __init__(self, name: str):
        self.name = name

    def __enter__(self):
        LABEL.append(self.name)
        return self

    def __exit__(self, *exc):
        LABEL.pop()
        return False


def venue_registry() -> dict:
    """The venue limits, overlays and document paths, or {} when ``venues/`` is absent."""
    p = C.ROOT / "venues" / "venues.json"
    return json.loads(read_text(p)) if p.exists() else {}


def plain_title(tex: str) -> str:
    """A document's own ``\\title{}`` as normalised plain text, for phrase matching.

    Each package carries a different title by design, and the cover letter beside it has
    to quote the one the bundle actually bears. That is only checkable if the title can
    be read out of the source, braces counted rather than assumed balanced.
    """
    cmd = "\\title{"
    i = tex.find(cmd[:-1])
    if i < 0:
        return ""
    depth, j = 0, i + len(cmd) - 1
    while j < len(tex):
        if tex[j] == "{":
            depth += 1
        elif tex[j] == "}":
            depth -= 1
            if depth == 0:
                return re.sub(r"\s+", " ", tex[i + len(cmd):j]).strip()
        j += 1
    return ""


def png_dpi(path: Path):
    """Return (x_dpi, y_dpi) from a PNG pHYs chunk, or None if absent.

    Read straight out of the file header so the check needs no imaging library:
    matplotlib writes pHYs before IDAT, so scanning stops there.
    """
    b = path.read_bytes()
    if b[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    i = 8
    while i + 8 <= len(b):
        ln = struct.unpack(">I", b[i:i + 4])[0]
        typ = b[i + 4:i + 8].decode("latin1")
        if typ == "pHYs":
            x, y, unit = struct.unpack(">IIB", b[i + 8:i + 17])
            return (round(x / 39.3701), round(y / 39.3701)) if unit == 1 else None
        if typ == "IDAT":
            return None
        i += 12 + ln
    return None


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def column_values(path: Path, col: str):
    """One column of a small CSV, without pulling in pandas."""
    import csv
    with open(path, newline="", encoding="utf-8") as fh:
        return [r[col] for r in csv.DictReader(fh)]


NUM_WORDS = ("zero one two three four five six seven eight nine ten eleven twelve "
             "thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty"
             ).split()
TENS_WORDS = "twenty thirty forty fifty sixty seventy eighty ninety".split()


def num_word(n: int) -> str:
    """English numeral, because the manuscript counts findings in prose.

    Compound forms up to ninety-nine are spelled as well as the first twenty. The
    submission prose writes "seven of the twenty-four non-sequence methods": a helper
    that answered "24" there would pin a sentence no letter actually contains, and the
    tempting fix would then be to soften the pin instead of the helper.
    """
    if 0 <= n < len(NUM_WORDS):
        return NUM_WORDS[n]
    if 20 <= n < 100:
        tens, ones = divmod(n, 10)
        return TENS_WORDS[tens - 2] + (f"-{NUM_WORDS[ones]}" if ones else "")
    return str(n)


# --------------------------------------------------------------------------- #
# Prose surfaces. ``main.tex`` is the manuscript; ``supplementary.tex`` holds the
# work relocated at revision. Phrase pins are matched against BOTH files, because
# a number that moved into the supplement still has to be backed by the artefact
# that produced it -- relocating a paragraph must not exempt it from the gate.
# Structural pins (environments, cross-references, unicode) are matched PER FILE,
# since each compiles on its own and a label left in one document cannot resolve
# a reference made from the other.
SUPP_NAME = "supplementary.tex"

# Ceiling on the article's research text after the 2026-11 relocation of the
# forward-layer methods, RQ1b, the external cross-checks and seven figure panels
# into supplementary.tex. Measured 16,367 words against the Climate Risk Management
# guideline for Original Research: "Articles up to 8,000 words (including main body
# text, table and figure captions but not including references), although longer
# articles will be accepted on an occasional basis if the topic demands this length
# of treatment." The margin over the measured value is for ordinary editing, not for
# putting the relocated material back, and the article's true length is printed with
# the result so a rise is visible instead of silent. The author decided on 2026-11-29
# to submit at this length rather than cut a second time. Note what the guide does
# and does not permit: it relaxes reference formatting at submission ("This journal
# does not set strict requirements on reference formatting at submission"), and it
# says nothing that waives the length guideline, so this pin records a deliberate,
# documented overshoot rather than compliance. Compressing further is a re-framing,
# not an edit: the remaining body carries every number the abstract quotes, so this
# number only comes down by a deliberate decision.
BODY_WORD_BUDGET = 16_500


def manuscript_paths() -> list[Path]:
    paths = [C.MANUSCRIPT / "main.tex"]
    supp = C.MANUSCRIPT / SUPP_NAME
    if supp.exists():
        paths.append(supp)
    return paths


def read_manuscript() -> str:
    """Manuscript plus supplementary source, as one string for phrase pins."""
    return "\n".join(read_text(p) for p in manuscript_paths())


def read_main() -> str:
    """The manuscript alone, for pins scoped to a region that runs to the end of
    its file (``split(header)[-1]``). Concatenating the supplement first would
    silently widen those regions into a different document."""
    return read_text(C.MANUSCRIPT / "main.tex")


def prose_words(chunk: str) -> int:
    """Words an editor would count in a LaTeX chunk.

    Macros are stripped before counting, because raw source would charge a
    ``\citep{...}`` key as prose and an ``\emph{...}`` as one word more than it
    says. Module level so ``check_manuscript`` and ``check_venues`` count the same
    text the same way: two tokenizers measuring one abstract is how a limit gets
    passed on the wrong count.
    """
    chunk = re.sub(r"\\(?:label|ref|cite[a-zA-Z]*|eqref|Cref|cref|autoref)\{[^}]*\}",
                   " ", chunk)
    chunk = re.sub(r"\\[a-zA-Z@]+\*?(\[[^\]]*\])?", " ", chunk)
    chunk = re.sub(r"[{}&\\%]", " ", chunk)
    return len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'\u2019.,/%=()=-]*", chunk))


# --------------------------------------------------------------------------- #
def check_figures() -> None:
    a = {p.name: p for p in C.FIGURES.glob("*.png")}
    b = {p.name: p for p in (C.MANUSCRIPT / "figures").glob("*.png")}
    check("figure folders hold the same set of PNGs",
          set(a) == set(b), f"{len(a)} vs {len(b)}")
    same = [k for k in set(a) & set(b)
            if a[k].read_bytes() != b[k].read_bytes()]
    check("mirrored figures are byte-identical", not same,
          "drifted: " + ", ".join(sorted(same)) if same else f"{len(a)} files")
    low = []
    for k, p in sorted(b.items()):
        d = png_dpi(p)
        if d is None or min(d) < C.FIG_DPI:
            low.append(f"{k}={d}")
    check(f"every manuscript figure is >= {C.FIG_DPI} dpi", not low,
          ", ".join(low) if low else f"{len(b)} files")


def _caption(flat: str, label: str) -> str:
    """The caption block belonging to a figure label, whitespace-collapsed."""
    i = flat.find("\\label{" + label + "}")
    j = flat.rfind("\\caption{", 0, i) if i >= 0 else -1
    return flat[j + len("\\caption{"):i] if j >= 0 else ""


def check_figure_claims() -> None:
    """Captions are prose sitting next to artwork a script drew, and they were the
    last surface the 16-to-19-district panel change reached: the numbers inside a
    PNG are regenerated with the figure, the numbers in the \\caption{} are not.
    Every count or value a caption attributes to a figure is re-derived here from
    the artefact that artefact-script reads, so a caption cannot quietly describe
    an older drawing.
    """
    import csv
    tex = re.sub(r"\s+", " ", read_manuscript())
    cov = json.loads(read_text(C.RESULTS / "district_coverage.json"))
    unobserved = cov["districts_total"] - cov["districts_analysed"]

    # ---- the Getis-Ord choropleth -----------------------------------------
    with open(C.RESULTS / "tables" / "district_anomaly.csv",
              newline="", encoding="utf-8") as fh:
        da = list(csv.DictReader(fh))
    n_hot = sum(1 for r in da if r["cluster"] == "hotspot")
    n_ns = sum(1 for r in da if r["cluster"] == "ns")
    zmax = max(float(r["Gi_star_z"]) for r in da if r["Gi_star_z"].strip())
    hot_name = next(r["location"] for r in da if r["cluster"] == "hotspot")
    cap = _caption(tex, "fig:map")
    check("the hotspot caption's partition is the artefact's",
          f"{num_word(n_hot)} significant hotspot" in cap
          and f"{n_ns} districts tested and not significant" in cap
          and f"{unobserved} districts the ERA5 panel does not observe" in cap,
          f"{n_hot} hotspot / {n_ns} ns / {unobserved} unobserved")
    check("the hotspot caption quotes the artefact's G_i* z-score",
          f"$z={zmax:.2f}$" in cap and "3.50" not in cap,
          f"{hot_name}: z={zmax:.2f} (the retired 3.50 is refused)")

    # ---- the district-month nowcast ---------------------------------------
    with open(C.RESULTS / "tables" / "risk_district_month.csv",
              newline="", encoding="utf-8") as fh:
        rm = list(csv.DictReader(fh))
    stamp = max((int(r["year"]), int(r["month"])) for r in rm)
    last = [r for r in rm if (int(r["year"]), int(r["month"])) == stamp]
    n_ext = sum(1 for r in last if r["band"] == "Extreme")
    top = max(last, key=lambda r: float(r["risk"]))
    ew = read_text(C.ROOT / "src" / "figures_early_warning.py")
    cap = _caption(tex, "fig:nowcast")
    check("the nowcast caption names the month the figure titles itself",
          f"{stamp[0]}-{stamp[1]:02d}" in cap, f"last stamp {stamp[0]}-{stamp[1]:02d}")
    check("the nowcast caption's Extreme-band count is the artefact's",
          f"{num_word(n_ext)} of the {len(last)} observed districts sit in the "
          "Extreme band" in cap, f"{n_ext} of {len(last)} Extreme at that stamp")
    check("the nowcast caption's leading district is the top score",
          f"{top['location']} ({round(float(top['risk']))})" in cap,
          f"{top['location']} {top['risk']}")
    # The sentence that introduces the nowcast quotes four district scores beside
    # the caption's own. The figure labels every district with ``:.0f``, and the
    # sentence carried Lira and Luweero at 91 while the map next to it printed 92
    # for the same 91.5: a rounding disagreement inside a single sentence.
    score = {r["location"]: f"{float(r['risk']):.0f}" for r in last}
    quoted = [f"Soroti ({score['Soroti']}, Extreme)",
              f"Lira and Luweero {score['Lira']}",
              f"Tororo and Kumi {score['Tororo']}"]
    check("the district scores the body quotes are the artefact's, rounded as the figure rounds",
          all(q in tex for q in quoted) and score["Lira"] == score["Luweero"]
          and score["Kumi"] == score["Tororo"],
          ", ".join(f"{k} {score[k]}" for k in
                    ("Soroti", "Lira", "Luweero", "Kumi", "Tororo")))
    labelled = re.search(r'nlargest\((\d+),\s*"risk"\)', ew)
    check("the number of labelled districts in the caption is the figure's",
          labelled is not None
          and f"{num_word(int(labelled.group(1)))} highest-scoring" in cap,
          f"the script labels the top {labelled.group(1) if labelled else '?'}")
    check("the nowcast title's district total is the coverage artefact's",
          f"of {cov['districts_total']} districts observed" in ew,
          f"districts_total {cov['districts_total']}")

    # ---- the World Bank cross-check ---------------------------------------
    wb = read_text(C.ROOT / "src" / "figures_wb.py")
    pc = json.loads(read_text(C.RESULTS / "wb_climate_check.json"))["precip_normal_check"]
    days: Counter = Counter()
    with open(C.DATA / "era5_daily.csv", newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            days[(r["location"], int(r["date"][:4]))] += 1
    complete = [k for k, n in days.items() if n >= 360]
    y0 = min(y for _, y in complete)
    sites = len({l for l, _ in complete})
    full_sites = len({l for l, y in complete if y == y0})
    check("the WB artefact's site counts are the daily file's",
          pc.get("era5_sites") == sites and pc.get("era5_sites_full_record") == full_sites,
          f"{sites} sites, {full_sites} with a complete {y0}")
    typed = re.findall(r'"[^"]*\b\d+\s+(?:districts|sites)\b', wb)
    check("the WB figure derives its district count instead of typing it",
          "era5_sites" in wb and not typed,
          "; ".join(t.strip()[:48] for t in typed) if typed else "label reads pc[era5_sites]")
    cap = _caption(tex, "fig:wbcheck")
    a_seg = cap[cap.find("(a)"):cap.find("(b)")] if "(a)" in cap and "(b)" in cap else ""
    shapes = {"o": "circle", "s": "square", "^": "triangle", "d": "diamond",
              "+": "plus", "x": "cross"}
    marks = re.findall(r'ax\.plot\([^,]+,[^,]+,\s*"([^"]+)"', wb)
    unnamed = [shapes[m[-1]] + "s" for m in marks
               if m and m[-1] in shapes and shapes[m[-1]] + "s" not in a_seg]
    check("panel (a)'s caption names the markers panel (a) draws",
          bool(marks) and not unnamed and "bar" not in a_seg,
          f"series markers {''.join(m[-1] for m in marks)}; "
          + ("no bars in panel (a)" if "bar" not in a_seg else "caption still says bars")
          + (" | missing: " + ", ".join(unnamed) if unnamed else ""))
    check("the WB caption states the site counts the figure shows",
          f"{pc['era5_complete_year_loc_rows']} complete district-years drawn from "
          f"{sites} sites, {full_sites} of them with the full record" in cap
          and "district-weighted" not in cap,
          f"{pc['era5_complete_year_loc_rows']} district-years, {sites}/{full_sites} sites")

    # ---- what a caption is allowed to talk about ---------------------------
    # A caption describes the artwork. The intervals caption used to close with
    # "figures_early_warning.py reads the widths straight from the published
    # summary, so the figure cannot drift from the text" -- a claim about the
    # repository, not about the plot. The reader cannot check it, it spends words
    # against the venue limit, and it is the same genre of statement that let the
    # architecture caption go stale: an assurance about tooling ages, a result
    # does not. The enforceable version of that assurance lives in this file
    # (every conformal width and coverage figure is re-derived from the summary),
    # and the explanatory version lives in the script's own docstring.
    chatter = re.compile(r"cannot drift|hard-?coded|straight from the published"
                         r"|reads the widths|so the figure cannot"
                         r"|\bpinned by the gate\b|our release gate", re.I)
    bodies, q = [], 0
    while True:
        q = tex.find("\\caption{", q)
        if q < 0:
            break
        depth, end = 1, q + len("\\caption{")
        while end < len(tex) and depth:
            depth += {"{": 1, "}": -1}.get(tex[end], 0)
            end += 1
        bodies.append(tex[q + len("\\caption{"):end - 1])
        q = end
    offenders = [b[max(0, m.start() - 45):m.start() + 55]
                 for b in bodies for m in chatter.finditer(b)]
    check("no figure caption argues about the repository instead of the plot",
          len(bodies) >= 10 and not offenders,
          f"{len(bodies)} captions scanned"
          + (" | offender: " + " // ".join(offenders[:2]) if offenders else ""))


def check_manuscript() -> None:
    tex_path = C.MANUSCRIPT / "main.tex"
    supp_path = C.MANUSCRIPT / SUPP_NAME
    roots_dir = manuscript_paths()
    tex = "\n".join(read_text(p) for p in roots_dir)

    # A second compilable root document is a real failure mode here, not a
    # tidiness question: a pre-revision copy of main.tex sat at the repository
    # root quoting numbers the pipeline had already corrected, and anything that
    # globs for *.tex -- an editor, a build script, a human assembling an upload
    # -- could compile or send it instead of the manuscript the gate just
    # verified. Exactly two roots are allowed and they must be the declared pair:
    # the manuscript, and (when it exists) the supplementary beside it.
    skip = {"build", "dist", "__pycache__", "node_modules"}
    def _tracked(rel):
        return not any(p.startswith((".", "_")) or p in skip for p in rel)
    roots = [p for p in C.ROOT.rglob("*.tex")
             if _tracked(p.relative_to(C.ROOT).parts[:-1])
             and "\\documentclass" in p.read_text(encoding="utf-8", errors="ignore")]
    allowed = {tex_path, supp_path}
    check("no compilable LaTeX root exists beyond the declared pair",
          tex_path in roots and all(p in allowed for p in roots),
          ", ".join(str(p.relative_to(C.ROOT)) for p in roots))
    if supp_path.exists():
        # An orphan supplement is a file no reviewer opens. If it exists, the
        # manuscript has to send readers to it, and it has to say what is in it.
        main_src = read_text(tex_path)
        check("the manuscript points readers at the supplementary",
              "supplementary" in main_src.lower()
              and ("Supplementary" in main_src or "SUPPLEMENTARY" in main_src),
              f"{SUPP_NAME} present and referenced from main.tex")

    unbalanced = {}
    for p in roots_dir:
        src = read_text(p)
        begins = Counter(re.findall(r"\\begin\{(\w+\*?)\}", src))
        ends = Counter(re.findall(r"\\end\{(\w+\*?)\}", src))
        for k in set(begins) | set(ends):
            if begins[k] != ends[k]:
                unbalanced[f"{p.name}:{k}"] = (begins[k], ends[k])
    check("LaTeX environments balanced", not unbalanced, str(unbalanced))

    orphan = []
    for p in roots_dir:
        src = read_text(p)
        labels = set(re.findall(r"\\label\{([^}]+)\}", src))
        refs = set(re.findall(r"\\(?:ref|eqref|Cref|cref|autoref)\{([^}]+)\}", src))
        orphan += [f"{p.name}:{r}" for r in sorted(refs) if r not in labels]
    check("every cross-reference resolves inside its own document", not orphan,
          "missing: " + ", ".join(orphan) if orphan else f"{len(roots_dir)} documents")

    figs = re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", tex)
    absent = [f for f in figs if not (C.MANUSCRIPT / f).exists()]
    check("every \\includegraphics target is in the bundle", not absent,
          "absent: " + ", ".join(absent) if absent else f"{len(figs)} figures")

    declared_bib = set()
    for p in roots_dir:
        bib = re.search(r"\\bibliography\{([^}]*)\}", read_text(p))
        if bib:
            declared_bib |= {b.strip() + ".bib" for b in bib.group(1).split(",")}
    check("every declared .bib file is present",
          all((C.MANUSCRIPT / b).exists() for b in declared_bib),
          ", ".join(sorted(declared_bib)))

    entries = read_text(C.MANUSCRIPT / "references.bib")
    keys = set(re.findall(r"@\w+\{([^,\s]+),", entries))
    cited = set(re.findall(r"\\cite[a-zA-Z]*(?:\[[^\]]*\])?\{([^}]+)\}", tex))
    cited = {c.strip() for grp in cited for c in grp.split(",")}
    check("no citation points at a missing bib entry",
          not (cited - keys), "unknown: " + ", ".join(sorted(cited - keys)))

    bad = [f"{p.name}:{i + 1}" for p in roots_dir
           for i, l in enumerate(read_text(p).splitlines())
           if any(ch in l for ch in ("\u2014", "\u2013", "\u2212", "\u00a0"))]
    check("no unicode dashes/nbsp left in the source", not bad,
          f"line(s) {bad[:6]}" if bad else "")

    # BibTeX copies a field's text into the .bbl verbatim, so a character that is
    # an alignment tab, a superscript or a parameter in the source is not caught in
    # the .bib at all. It surfaces pages later inside output.bbl as "Missing $"
    # inserted, and the math mode then opened swallows the next \bibitem, so the
    # reference that follows the broken one is reported as invalid instead. The
    # entry that does this here names committed result files inside a note. Text
    # inside $...$ (a greek letter in a title) and inside \url{} (an address with
    # underscores) is legal, so those regions are blanked before the scan.
    def _blank(text: str, pattern: str) -> str:
        return re.sub(pattern, lambda mt: " " * len(mt.group(0)), text)

    broken = []
    for i, line in enumerate(entries.splitlines(), 1):
        if line.lstrip().startswith("%"):
            continue
        probe = _blank(_blank(line, r"\$[^$]*\$"), r"\\url\{[^}]*\}")
        for esc in ("\\_", "\\&", "\\#", "\\$", "\\%", "\\^"):
            probe = probe.replace(esc, "  ")
        if any(ch in probe for ch in "_#$%^&"):
            broken.append(i)
    check("no bibliography field carries a character that breaks text mode",
          not broken, f"references.bib line(s) {broken[:6]}" if broken
          else f"{len(entries.splitlines())} lines scanned")

    # An address typed straight into a field arrives in the reference list as one
    # unbreakable box, which is how a reliefweb bulletin link sets an overfull line
    # an editor sees in the log. \url{} is the same text with breakpoints.
    naked = [i for i, line in enumerate(entries.splitlines(), 1)
             if "http" in line and "\\url{" not in line]
    check("every address in the bibliography is wrapped in \\url{}", not naked,
          f"references.bib line(s) {naked[:6]}" if naked
          else f"{entries.count('http')} addresses wrapped")

    # LaTeX answers a bare [h] with "`h' float specifier changed to `ht'": the
    # source asked for something the formatter refuses to promise, so the source is
    # what needs correcting. The venue overlays are scanned too, because they are
    # inserted into the same float-filling machinery.
    float_src = list(roots_dir)
    float_src += sorted((C.ROOT / "venues").glob("*/*.tex"))
    lazy = [f"{p.name}:{i + 1}" for p in float_src
            for i, l in enumerate(read_text(p).splitlines())
            if re.search(r"\\begin\{(figure|table)\}\[h\]", l)]
    check("no float asks for a placement LaTeX will rewrite", not lazy,
          ", ".join(lazy[:6]) if lazy else f"{len(float_src)} source files")

    # Front-matter limits, quoted from the journals' own guide for authors. Climate
    # Risk Management: "You are required to provide a concise and factual abstract
    # that does not exceed 250 words" and "1 to 7 keywords". Environmental Modelling
    # & Software allows 150 words, the Int. J. Disaster Risk Reduction 250; those two
    # venue copies are checked against their own limits in check_venues(). The
    # keyword cap asserted here is six, which is stricter than any of the three
    # journals ask for, and it is kept because six terms describe the work and a
    # shorter list cannot be wrong. The tokenizer strips macros first: counting raw
    # source would charge \citep{} entries as prose.
    m = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", tex, re.S)
    n_ab = prose_words(m.group(1)) if m else -1
    check("the abstract is within the journal's 250-word limit", 0 < n_ab <= 250,
          f"{n_ab} words")

    kw = re.search(r"\\begin\{keyword\}(.*?)\\end\{keyword\}", tex, re.S)
    terms = [t.strip() for t in re.split(r"\\sep", kw.group(1)) if t.strip()] if kw else []
    check("no more than six keywords are declared", 0 < len(terms) <= 6,
          f"{len(terms)}: " + ", ".join(terms))

    # -- relocation plumbing -------------------------------------------------
    # Moving work into a supplement creates three ways to publish a silently
    # broken pair of documents: a label declared twice (the reference then
    # resolves, but not to what the prose says), a pointer to an S-number that
    # does not exist because a section was reordered or dropped, and a Contents
    # list left describing the supplement as it was last week. Each is checked
    # against the two files as LaTeX sees them.
    if supp_path.exists():
        main_src = read_text(tex_path)
        supp_src = read_text(supp_path)
        lab_main = set(re.findall(r"\\label\{([^}]+)\}", main_src))
        lab_supp = set(re.findall(r"\\label\{([^}]+)\}", supp_src))
        shared = sorted(lab_main & lab_supp)
        check("no label is declared in both documents", not shared,
              ", ".join(shared) if shared else f"{len(lab_main)} + {len(lab_supp)}")

        n_sec = len(re.findall(r"^\\section\{", supp_src, re.M))
        n_fig = len(re.findall(r"\\begin\{figure\}", supp_src))
        head = supp_src[:supp_src.find("\n\\section{")] if "\n\\section{" in supp_src else ""
        listed = [int(x) for x in re.findall(r"\\textbf\{S(\d+)\}", head)]
        check("the supplement's contents list matches its numbered sections",
              listed == list(range(1, n_sec + 1)),
              f"lists {listed}, renders {n_sec} sections")

        PHRASE = re.compile(r"(Sec(?:tion|tions)|Fig(?:ure|ures))~S(\d+)"
                            r"((?:\s+(?:and|to|through|,)\s*~?S?\d+)*)")
        stray = []
        for kind, first, rest in PHRASE.findall(main_src):
            limit = n_sec if kind.startswith("Sec") else n_fig
            for n in [int(first)] + [int(x) for x in re.findall(r"(\d+)", rest)]:
                if not 1 <= n <= limit:
                    stray.append(f"{kind}~S{n}")
        check("every pointer to the supplementary names something it renders",
              not stray, "dangling: " + ", ".join(stray) if stray
              else f"{n_sec} sections, {n_fig} figures")

        # Climate Risk Management asks for up to 8,000 words of research text and
        # allows longer work where the topic demands it. This paper deliberately
        # exceeds the guideline because the negative detection result, the
        # climatological result and the delivered system are one argument, and the
        # supplement already carries what could be cut without breaking it. The
        # budget below is therefore a ratchet against re-inflation, not a claim
        # that the guideline is met: it counts everything an editor's word count
        # would see in the research text, and raising it has to be a deliberate
        # edit here rather than a side effect of the next revision.
        body = main_src.split(r"\linenumbers", 1)[-1].split(r"\bibliographystyle", 1)[0]
        n_body = prose_words(body)
        check("the article's research text stays inside its relocation budget",
              0 < n_body <= BODY_WORD_BUDGET,
              f"{n_body} words (budget {BODY_WORD_BUDGET}; CRM guideline 8,000)")


def check_numbers() -> None:
    """Assertions that the numbers quoted in the text are the released ones.

    The manuscript promises no value is hard-coded. That is only true if the
    headline figures still match the artefacts they came from, so the counts,
    spans, test statistics, conformal widths and correlations quoted in the text
    are re-derived here. This is the check that catches a re-run that moved a
    number without anyone editing the prose.
    """
    tex = read_manuscript()
    # Phrase-level pins are matched on whitespace-collapsed text: the source is
    # hard-wrapped at ~80 columns, so a quoted finding routinely straddles a
    # newline that no reader sees but a literal substring match would trip on.
    flat = re.sub(r"\s+", " ", tex)

    def latex_int(v: int) -> str:
        return f"{v:,}".replace(",", "{,}")

    # ---- benchmark size and the ranking test built on it -----------------
    bench = C.RESULTS / "benchmark.csv"
    check("benchmark table artefact exists", bench.exists())
    if not bench.exists():
        return
    rows = column_values(bench, "detector")
    n = len(rows)
    fr = json.loads(read_text(C.RESULTS / "friedman.json"))
    check("friedman detector count matches the benchmark rows",
          fr["n_detectors"] == n, f"csv {n} vs json {fr['n_detectors']}")
    check("the text states the benchmarked detector count",
          f"benchmark of {n} detectors" in tex
          and f"over {n} detectors" in tex
          and f"All {n} methods" in tex,
          f"expected '{n} detectors' / 'All {n} methods'")
    added = {"LoOP", "TemporalIF"}
    check("the two detectors added at revision are benchmarked and named",
          added <= set(rows) and all(d in tex for d in added),
          "missing from csv: " + ", ".join(sorted(added - set(rows))))
    roc = dict(zip(rows, column_values(bench, "roc_auc")))
    pr = dict(zip(rows, column_values(bench, "pr_auc")))
    nonseq = [r for r in rows if r not in ("LSTMAE", "TransformerAE")]
    check("non-sequence detector count implied by the text is right",
          f"the {len(nonseq)}\nnon-sequence methods" in tex
          or f"the {len(nonseq)} cross-sectional methods" in tex,
          f"{len(nonseq)} non-sequence of {n}")
    lo, hi = min(float(roc[r]) for r in nonseq), max(float(roc[r]) for r in nonseq)
    check("the ROC-AUC span quoted in the text is the table's",
          f"{lo:.3f}--{hi:.3f}" in tex, f"{lo:.3f}-{hi:.3f}")
    plo, phi = min(float(pr[r]) for r in nonseq), max(float(pr[r]) for r in nonseq)
    check("the PR-AUC span quoted in the text is the table's",
          f"{plo:.3f}--{phi:.3f}" in tex, f"{plo:.3f}-{phi:.3f}")
    chi2, p = fr["friedman_chi2"], fr["friedman_p"]
    check("the Friedman chi-square in the text is the artefact's",
          f"$\\chi^2={chi2:.2f}$" in tex, f"{chi2:.2f}")
    pm, _, pe = f"{p:.1e}".partition("e")
    check("the Friedman p-value in the text is the artefact's",
          f"p={pm}\\times10^{{{int(pe)}}}" in tex, f"{p:.1e}")
    # The Friedman block is the test-year count itself, and the methods used to
    # announce a different number of years than the results tested, which an
    # exact-match gate cannot see because both strings were present somewhere.
    n_years = len(fr.get("years") or [])
    word = {4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight",
            9: "nine", 10: "ten"}.get(n_years, str(n_years))
    wrong = [w for w in ("four", "five", "six", "eight", "nine", "ten")
             if w != word and f"{w} test years" in flat]
    check("the test-year count quoted in the text is the artefact's",
          f"{word} test years" in flat and not wrong,
          f"friedman.json spans {n_years} years "
          f"({min(fr['years'])}-{max(fr['years'])})"
          + (f"; conflicting: {', '.join(wrong)}" if wrong else ""))

    # ---- split-conformal prediction intervals ---------------------------
    ews = json.loads(read_text(C.RESULTS / "early_warning_summary.json"))
    pi = ews.get("prediction_intervals") or {}
    mdl = pi.get("models") or {}
    check("the nowcast summary publishes fitted prediction intervals",
          {"persistence", "ridge"} <= set(mdl),
          "keys: " + ", ".join(sorted(mdl)))
    if {"persistence", "ridge"} <= set(mdl):
        check("the transition counts quoted in the text are the conformal ones",
              all(latex_int(pi[k]) in tex for k in
                  ("n_transitions", "n_calibration", "n_test")),
              f"{pi['n_transitions']}/{pi['n_calibration']}/{pi['n_test']}")
        per, rid = mdl["persistence"], mdl["ridge"]
        check("both conformal RMSE values appear in the text",
              f"RMSE {per['rmse_test']}" in tex and f"{rid['rmse_test']}" in tex,
              f"{per['rmse_test']} / {rid['rmse_test']}")
        widths = [f"$\\pm{mdl[m][lvl]['conformal_quantile']}$"
                  for m in mdl for lvl in ("level_90", "level_80")]
        check("every conformal width quoted in the text is the fitted one",
              all(w in tex for w in widths), ", ".join(widths))
        covs = [f"{100 * mdl[m][lvl]['coverage_test']:.1f}\\%"
                for m in mdl for lvl in ("level_90", "level_80")]
        check("every measured conformal coverage figure is in the text",
              all(c in tex for c in covs), ", ".join(covs))
        band = per["level_90"]["coverage_by_starting_band"]
        check("per-band persistence coverage quoted in the text is the artefact's",
              all(f"{100 * band[b]['coverage']:.1f}\\%" in tex for b in band),
              ", ".join(f"{b}={band[b]['coverage']}" for b in band))
        check("the verdict does not oversell the better-fitting model's band",
              "conservative" in (pi.get("verdict") or "").lower(),
              (pi.get("verdict") or "")[:60])

    # ---- World Bank climate-portal cross-check --------------------------
    for rel in ["wb_climate.csv", "wb_climate_meta.json"]:
        check(f"World Bank input present: data/{rel}", (C.DATA / rel).exists())
    wb_p = C.RESULTS / "wb_climate_check.json"
    check("World Bank cross-check artefact exists", wb_p.exists())
    if wb_p.exists():
        wb = json.loads(read_text(wb_p))
        ag = wb["agreement_vs_ours_spei6_mean"]
        check("the World Bank SPEI correlation quoted in the text is the measured one",
              f"$r={ag['pearson_r']:.3f}$" in tex, f"r={ag['pearson_r']}")
        check("its significance is quoted as measured",
              f"$p={ag['pearson_p']:.2f}$" in tex, f"p={ag['pearson_p']:.2f}")
        check("the abstract rounds the same correlation",
              f"$r={ag['pearson_r']:.2f}$" in tex, f"r={ag['pearson_r']:.2f}")
        dry = wb["dry_year_check"]
        check("the Bank's severe-drought years named in the text are the artefact's",
              all(str(y) in tex for y in dry["wb_years_le_minus_1"]),
              str(dry["wb_years_le_minus_1"]))
        spei = (json.loads(read_text(C.DATA / "wb_climate_meta.json"))
                .get("EN.CLC.SPEI.XD", {}).get("values", {}))
        check("no register drought year is dry on the Bank's national index",
              spei and all(spei.get(str(y)) is not None and spei[str(y)] > 0
                           for y in dry["register_drought_years"]),
              str(dry["register_drought_years"]))
        pc = wb["precip_normal_check"]
        check("the precipitation scale check quoted in the text is the measured one",
              latex_int(int(round(pc["era5_mean_annual_mm"]))) in tex
              or latex_int(pc["era5_mean_annual_mm"]) in tex,
              f"{pc['era5_mean_annual_mm']} mm vs normal {pc['wb_normal_mm']}")
    for rel in ["wb_spei_compare.csv", "wb_precip_compare.csv"]:
        check(f"World Bank comparison table present: results/tables/{rel}",
              (C.RESULTS / "tables" / rel).exists())
    check("the World Bank figure is drawn",
          (C.FIGURES / "fig_wb_check.png").exists()
          and "figures/fig_wb_check.png" in tex)
    check("the conformal-interval figure is drawn",
          (C.FIGURES / "fig_intervals.png").exists()
          and "figures/fig_intervals.png" in tex)

    # ---- drought indices, impact linkage, century in-situ ----------------
    # These are the numbers the exact-match protocol cannot protect on its own:
    # each is a claim in the prose that a re-run can move silently.
    dp = C.RESULTS / "drought_summary.json"
    check("drought index artefact exists", dp.exists())
    if dp.exists():
        dr = json.loads(read_text(dp))
        check("the register-drought corroboration is quoted as counted",
              f"{dr['register_droughts_with_spei_le_minus1']} of "
              f"{dr['register_droughts_checked']} documented droughts" in flat,
              f"{dr['register_droughts_with_spei_le_minus1']}/"
              f"{dr['register_droughts_checked']}")
        named = list(dr.get("register_droughts_matched", [])) + \
            list(dr.get("register_droughts_missed", []))
        check("every register drought the code scored is named in the text",
              named and all(ev in tex for ev in named), ", ".join(named))
        sat = dr.get("index_saturation") or {}
        bound = sat.get("bound")
        check("the index saturation bound is disclosed in the methods",
              bound is not None and f"bounded at $\\pm{bound:.2f}$" in flat,
              f"bound {bound}")
        e5 = sat.get("era5") or {}
        if e5:
            check("the saturated-cell counts quoted in the text are the measured ones",
                  f"{e5['SPEI3']['at_bound']} ERA5 SPEI$_3$ and "
                  f"{e5['SPEI6']['at_bound']} SPEI$_6$" in flat,
                  f"SPEI3 {e5['SPEI3']['at_bound']}/{e5['SPEI3']['n']}, "
                  f"SPEI6 {e5['SPEI6']['at_bound']}/{e5['SPEI6']['n']}")
        spei_sd = [v["sd"] for k, v in dr["index_validation"].items()
                   if k.startswith("era5_SPEI")]
        check("the ERA5 SPEI standard deviations quoted in the text are the measured ones",
              f"SPEI ${min(spei_sd):.2f}$--${max(spei_sd):.2f}$" in flat,
              ", ".join(f"{s}" for s in spei_sd))
        check("no saturated index value is quoted as a drought minimum",
              "SPEI$_3=-4.75" not in flat
              and "SPI$_{12}\\approx-4.8" not in flat,
              "the +-4.75 bound is transform saturation, not severity")

    for rel, crop in (("ag_linkage.json", "cereal"), ("coffee_linkage.json", "coffee")):
        p = C.RESULTS / rel
        check(f"{crop} linkage artefact exists", p.exists())
        if not p.exists():
            continue
        lk = json.loads(read_text(p))
        cen = lk["meteostat_century_linkage"]["long_rains:SPI3"]
        mod = lk["era5_modern_linkage"]["long_rains:SPI3"]
        check(f"the {crop} century correlation quoted in the text is the measured one",
              f"$r={cen['pearson_r']:.2f}$" in flat and f"n={cen['n']}" in flat,
              f"r={cen['pearson_r']}, p={cen['pearson_p']}, n={cen['n']} ({cen['years']})")
        lo, hi = mod["years"].split("-")
        check(f"the {crop} modern window and correlation in the text are the artefact's",
              f"{lo}--{int(hi) % 100}" in flat and f"$r={mod['pearson_r']:.2f}$" in flat
              and f"n={mod['n']}" in flat,
              f"{mod['years']}: r={mod['pearson_r']}, p={mod['pearson_p']}, n={mod['n']}")
        if crop == "coffee":
            m = lk["era5_modern_linkage"]
            trio = [m["bimodal:SPI3"], m["annual:SPI3"], m["annual:SPEI3"]]
            check("the coffee coefficients quoted to three decimals are the measured ones",
                  all(f"$r={t['pearson_r']:.3f}$" in flat for t in trio),
                  ", ".join(f"{t['pearson_r']:.3f} (p={t['pearson_p']:.3f})" for t in trio))

    mp = C.RESULTS / "meteostat_summary.json"
    if mp.exists():
        ms = json.loads(read_text(mp))
        check("the in-situ station count in the data table is the artefact's",
              f"In-situ stations (Meteostat) & {ms['n_stations_daily']}" in flat,
              f"{ms['n_stations_daily']} stations, {ms['n_daily_rows']} station-days, "
              f"{ms['record_start']}..{ms['record_end']}")
        check("the in-situ trend-test tally quoted in the text is the measured one",
              f"{ms['n_significant']} of {ms['n_trend_tests']} testable" in flat,
              f"{ms['n_significant']} of {ms['n_trend_tests']} "
              f"(temp {ms['temp_warming_sig']}/{ms['temp_tests']}, "
              f"precip {ms['precip_sig']}/{ms['precip_tests']})")
    else:
        check("century in-situ summary exists", False, "run src/meteostat_instrumental.py")

    ew_p = C.RESULTS / "drought_ew_summary.json"
    check("drought early-warning summary exists", ew_p.exists())
    if ew_p.exists():
        val = json.loads(read_text(ew_p))["validation_vs_register"]
        check("the drought early-warning validation counts quoted in the text are the artefact's",
              f"{val['hits']} hits" in flat
              and f"{val['false_alarms']} false alarms" in flat
              and f"{val['misses']} misses" in flat,
              f"{val['hits']} hits, {val['false_alarms']} false alarms, "
              f"{val['misses']} misses over {val['n_drought_events']} events")

    reg_p = C.DATA / "disaster_register.csv"
    check("disaster register present", reg_p.exists())
    if reg_p.exists():
        kinds = Counter(t.strip().lower() for t in column_values(reg_p, "type"))
        n_d = sum(v for k, v in kinds.items() if "drought" in k)
        n_f = sum(v for k, v in kinds.items() if "flood" in k)
        n_l = sum(v for k, v in kinds.items() if "landslide" in k)
        n_all = sum(kinds.values())
        check("the register composition in the data table is the file's",
              f"{n_all} ({n_f} flood, {n_l} landslide, {n_d} drought)" in flat,
              f"{n_all} events: " + ", ".join(f"{v} {k}" for k, v in sorted(kinds.items())))


def check_consistency() -> None:
    """What one surface of this package claims about another surface of it.

    ``check_numbers()`` matches a sentence to the artefact it quotes. The
    contradictions that a sentence-by-sentence audit let through were
    *relations*: a verification table regenerated five minutes after the score
    matrix it bootstraps, a grid superlative no released cell supports, an
    availability section naming a script no pipeline stage ever runs, a README
    stage chain that had drifted from ``run_all.py`` behind it. Relations need
    relational assertions, so they live here rather than beside the sentence
    they happened to catch.
    """
    import csv
    tex = read_manuscript()
    flat = re.sub(r"\s+", " ", tex)
    src = Path(__file__).resolve().parent

    def lint(v) -> str:
        """Integer in the manuscript's thousands style: 107393 -> 107{,}393."""
        return f"{int(v):,}".replace(",", "{,}")

    # The alert budget every random comparison in the paper is run at, taken from
    # the null artefact itself rather than restated here.
    null_p = C.RESULTS / "random_null.json"
    rn = json.loads(read_text(null_p)) if null_p.exists() else {}
    gamma = float(rn.get("gamma", C.CONTAMINATION))

    # -- the statistical-verification artefacts describe the published run ----
    # results/tables/roc_bootstrap.csv once predated results/benchmark.csv while
    # test_scores.npz already reproduced every published ROC: the prose was
    # right and the table had gone stale. The bootstrapped point estimates must
    # reproduce the benchmark they are printed against, and the summary must
    # reproduce the table it ships beside.
    bench_p = C.RESULTS / "benchmark.csv"
    rb_p = C.RESULTS / "tables" / "roc_bootstrap.csv"
    sv_p = C.RESULTS / "stats_verification.json"
    check("bootstrap ROC table present", rb_p.exists())
    svj = json.loads(read_text(sv_p)) if sv_p.exists() else {}
    if rb_p.exists() and bench_p.exists():
        with open(rb_p, newline="", encoding="utf-8") as fh:
            boot = list(csv.DictReader(fh))
        with open(bench_p, newline="", encoding="utf-8") as fh:
            pub = {r["detector"]: float(r["roc_auc"]) for r in csv.DictReader(fh)}
        shared = [r for r in boot if r["detector"] in pub]
        drift = max(abs(float(r["roc_auc"]) - pub[r["detector"]]) for r in shared)
        check("the bootstrapped ROC points are the published benchmark points",
              drift < 1e-9,
              f"{len(shared)} of {len(boot)} rows are benchmarked, max |diff| {drift:.1e}")
        excl = sum(1 for r in boot if r["excludes_chance"] == "True")
        top = max(boot, key=lambda r: float(r["roc_auc"]))
        check("the bootstrap CI paragraph is the released table",
              f"${len(boot)}$ of them, spanning ${len(shared)}$ of the ${len(pub)}$ "
              f"benchmarked rows" in flat
              and f"${excl}$ of the ${len(boot)}$ exclude the chance line at all, "
              f"and the largest (${float(top['roc_auc']):.3f}$, CI "
              f"${float(top['ci_lo']):.3f}$--${float(top['ci_hi']):.3f}$)" in flat,
              f"{excl}/{len(boot)} exclude 0.5; best {top['detector']} "
              f"{float(top['roc_auc']):.3f}")
        roc_s = (svj.get("roc_bootstrap") or {})
        check("the verification summary is the bootstrap table it ships with",
              roc_s.get("n_detectors") == len(boot)
              and roc_s.get("n_roc_ci_excludes_0.5") == excl
              and abs(roc_s.get("max_roc", -1) - float(top["roc_auc"])) < 1e-12
              and [round(v, 6) for v in roc_s.get("best_ci", [])]
              == [round(float(top["ci_lo"]), 6), round(float(top["ci_hi"]), 6)]
              and abs(roc_s.get("min_roc", -1)
                      - min(float(r["roc_auc"]) for r in boot)) < 1e-12,
              json.dumps(roc_s)[:120])
        mk = (svj.get("mann_kendall_tfpw") or {}) if svj else {}
        if mk:
            t = mk["temperature_2m_max"]
            e = mk["et0_fao_evapotranspiration"]
            q = mk["precipitation_sum"]
            check("the pre-whitening tallies quoted in the text are the re-tested ones",
                  f"rise from ${t['n_sig_orig']}$ to ${t['n_sig_tfpw']}$ of ${t['n']}$" in flat
                  and f"ET$_0$ from ${e['n_sig_orig']}$ to ${e['n_sig_tfpw']}$" in flat
                  and f"precipitation unchanged at ${q['n_sig_orig']}$" in flat,
                  f"tmax {t['n_sig_orig']}->{t['n_sig_tfpw']}, "
                  f"et0 {e['n_sig_orig']}->{e['n_sig_tfpw']}, "
                  f"prcp {q['n_sig_orig']}->{q['n_sig_tfpw']}")

    # -- the null the F1 margins are measured against is the quoted one -------
    if rn and bench_p.exists():
        det, pooled = rn["detectors"], rn["pooled"]
        rows = column_values(bench_p, "detector")
        nonseq = [r for r in rows if r not in ("LSTMAE", "TransformerAE")]
        surv = sorted((d for d, v in det.items()
                       if d not in ("LSTMAE", "TransformerAE")
                       and float(v.get("bh_q", 1.0)) < 0.05),
                      key=lambda d: float(det[d]["f1"]) - pooled["mean"])
        exc = [float(det[d]["f1"]) - pooled["mean"] for d in surv]
        lo_w = num_word(int(round(1000 * exc[0])))
        hi_w = num_word(int(round(1000 * exc[-1])))
        head = (f"{num_word(len(surv))} of the {len(nonseq)} remain above the null "
                "after Benjamini--Hochberg control")
        check("the BH survivors and their F1 margins are the null's",
              (head in flat or head[0].upper() + head[1:] in flat)
              and f"an F1 excess of {lo_w} to {hi_w} thousandths" in flat
              and f"gains are {lo_w} to {hi_w} thousandths of F1" in flat,
              ", ".join(f"{d} +{e:.5f}" for d, e in zip(surv, exc)))

    # -- the stratified grid: prose superlatives against 240 released cells ---
    sp = C.RESULTS / "benchmark_stratified.csv"
    check("the hazard-stratified grid artefact exists", sp.exists())
    if sp.exists():
        with open(sp, newline="", encoding="utf-8") as fh:
            grid = list(csv.DictReader(fh))
        haz = sorted({r["hazard"] for r in grid})
        fsets = sorted({r["features"] for r in grid})
        scales = sorted({r["scale"] for r in grid})
        dets = sorted({r["detector"] for r in grid})
        check("the stratified grid is the design the methods section states",
              len(grid) == len(haz) * len(fsets) * len(scales) * len(dets)
              and f"${len(haz)}\\times{len(fsets)}\\times{len(scales)}\\times{len(dets)}$" in flat
              and f"(${len(grid)}$ cells)" in flat,
              f"{len(haz)}x{len(fsets)}x{len(scales)}x{len(dets)} = {len(grid)}")

        def squash(s: str) -> str:
            return re.sub(r"[^a-z0-9]", "", s.lower())

        m = re.search(r"\(([^()]+): the family representatives", flat)
        named = [x.strip() for x in m.group(1).split(",")] if m else []
        check("the detectors the methods section names are exactly the grid's",
              len(named) == len(dets)
              and all(squash(n) in {squash(d) for d in dets} for n in named),
              "named: " + ", ".join(named) if named else "no detector list found")

        order = ["weather", "enriched", "intraseasonal", "instability", "radar"]

        def best_roc(hz, fs, sc):
            return max(float(r["roc_auc"]) for r in grid
                       if r["hazard"] == hz and r["features"] == fs and r["scale"] == sc)

        w5, e5 = best_roc("Drought", "weather", "smooth5"), best_roc("Drought", "enriched", "smooth5")
        wd, ed = best_roc("Drought", "weather", "daily"), best_roc("Drought", "enriched", "daily")
        check("the drought weather-only and enriched rankings are the grid's",
              f"from ROC ${w5:.3f}$ to ${e5:.3f}$ on the $5$-day scale "
              f"(${wd:.3f}$ to ${ed:.3f}$ on the daily flag)" in flat,
              f"weather {wd:.4f}/{w5:.4f}, enriched {ed:.4f}/{e5:.4f} (daily/smooth5)")
        # A nesting step is measured at whichever of the two temporal scales
        # takes it furthest, which is how the text states the comparison.
        steps = {}
        for hz in haz:
            for sc in scales:
                lad = [best_roc(hz, f, sc) for f in order]
                for i in range(len(order) - 1):
                    k = (hz, order[i], order[i + 1])
                    steps[k] = max(steps.get(k, -9.0), 100 * (lad[i + 1] - lad[i]))
        ranked = sorted(steps.items(), key=lambda kv: -kv[1])
        (hz1, a1, b1), s1 = ranked[0]
        (hz2, a2, b2), s2 = ranked[1]
        def signed(v: float) -> str:
            return f"{v:+.1f}"
        check("the enrichment step the text calls the largest is the largest",
              (hz1, a1, b1) == ("Drought", "weather", "enriched")
              and f"grid: ${signed(s1)}$ points, against a largest competing gain of "
              f"${signed(s2)}$ points at the {hz2.lower()} {b2} layer" in flat,
              "; ".join(f"{k[0]} {k[1]}->{k[2]} {v:+.2f}" for k, v in ranked[:3]))
        maxima = {hz: max((best_roc(hz, f, sc), f)
                          for f in fsets for sc in scales) for hz in haz}
        intra = [hz for hz, (v, f) in maxima.items() if f == "intraseasonal"]
        check("the intraseasonal panel sets a hazard's overall maximum for drought alone",
              intra == ["Drought"]
              and f"carries it to ${maxima['Drought'][0]:.3f}$" in flat
              and "an\nintraseasonal panel sets the overall maximum" in tex,
              ", ".join(f"{hz}={v:.4f} via {f}" for hz, (v, f) in maxima.items()))
        strong = [r for r in grid
                  if float(r["f1"]) >= 0.075 and float(r["mcc"]) >= 0.06]
        top = max(strong, key=lambda r: float(r["f1"]))
        # The random-alert F1 at a 5% budget is 2pq/(p+q) for base rate p, so the
        # multiplier the text quotes is arithmetic on the grid's own columns.
        pr = float(top["n_pos"]) / float(top["n_test"])
        ratio = float(top["f1"]) / (2 * pr * gamma / (pr + gamma))
        check("every cell clearing the usable-threshold bar is a landslide cell",
              bool(strong) and all(r["hazard"] == "Landslide" for r in strong)
              and f"clears $F_1\\ge0.075$ with $\\mathrm{{MCC}}\\ge0.06$ is a "
              f"landslide cell" in flat,
              f"{len(strong)} cells: " + ", ".join(sorted({r['detector'] for r in strong})))
        check("the strongest thresholded cell and its margin are the grid's",
              f"their best weather-only cell reaches ROC "
              f"${best_roc('Landslide', 'weather', 'smooth5'):.3f}$ on the $5$-day panel"
              f" " in flat
              and f"strongest being {top['detector']} on the {top['features']} $5$-day "
              f"panel, F1 ${float(top['f1']):.3f}$ and MCC ${float(top['mcc']):.3f}$, "
              f"roughly ${ratio:.1f}\\times$" in flat,
              f"{top['detector']}/{top['features']}: F1 {float(top['f1']):.4f}, "
              f"random-alert {2 * pr * gamma / (pr + gamma):.5f}, x{ratio:.3f}")

        # -- the printed grid is the released grid, row by row ----------------
        # The caption promises "best detector per cell chosen by ROC-AUC", so
        # every printed row is derivable from the CSV. One row had been typed
        # from a superseded run and named a detector that is not the cell's
        # maximum; a prose pin cannot catch that, a table pin can.
        blk = tex.split(r"\label{tab:stratified}", 1)[-1].split(r"\end{tabular}", 1)[0]
        cells = {}
        for r in grid:
            k = (r["hazard"], r["features"], r["scale"])
            if k not in cells or float(r["roc_auc"]) > float(cells[k]["roc_auc"]):
                cells[k] = r
        bad, printed = [], 0
        for line in blk.splitlines():
            f = [x.strip() for x in line.strip().replace("\\\\", "").split("&")]
            if len(f) != 8 or f[0] not in haz or f[1] not in order or f[2] not in scales:
                continue
            printed += 1
            c = cells[(f[0], f[1], f[2])]
            got_mcc = abs(float(f[6].replace("$-$", "").replace("$", "")))
            want = [f"{float(c[x]):.3f}" for x in ("roc_auc", "pr_auc", "f1")]
            want += [f"{abs(float(c['mcc'])):.3f}", c["detector"]]
            got = [f[3], f[4], f[5], f"{got_mcc:.3f}", f[7]]
            if want != got or ("$-$" in f[6]) != (float(c["mcc"]) < 0):
                bad.append(f"{f[0]}/{f[1]}/{f[2]}: table {got}, grid {want}")
        check("the printed stratified table is the released grid, row by row",
              printed == len(cells) and not bad,
              f"{printed} of {len(cells)} rows found; " + ("; ".join(bad) if bad else "all agree"))
        caps = [f"{hz} ${float(next(r for r in grid if r['hazard'] == hz)['base_rate']):.3f}$"
                for hz in haz]
        n_test = int(float(grid[0]["n_test"]))
        check("the stratified caption's base rates and n are the grid's",
              f"$n={lint(n_test)}$" in flat and all(s in flat for s in caps),
              f"n {n_test}, " + ", ".join(caps))

    # -- what the artwork and the prose call the remaining gap --------------
    # The architecture figure's gap box, its caption and the RQ6 answer all
    # described soil moisture, exposure and impact data as still missing, two
    # sections after the stratified grid had joined and scored them. The enriched
    # panel header is the record of what the pipeline carries, so a gap box that
    # names one of its columns is provably stale, and a gap box that names an
    # absent trigger must find it absent.
    with open(C.DATA / "processed_enriched.csv", encoding="utf-8") as fh:
        panel = {c.strip() for c in fh.readline().split(",")}
    coupled = {"soil moisture": "sm_surface", "discharge": "discharge",
               "river": "discharge", "exposure": "log_pop", "population": "log_pop",
               "vapour": "tcwv", "instability": "cape", "radar": "sig0_vv_db",
               "backscatter": "sig0_vv_db", "mjo": "mjo_pc1"}
    triggers = ("slope", "lithology", "land cover", "drainage")
    art = read_text(C.ROOT / "src" / "figures_early_warning.py")
    gi = art.find("_box(ax, gx")
    gseg = art[gi:art.find("_arrow", gi)] if gi >= 0 else ""
    boxtext = " ".join(s for s in re.findall(r'"([^"]*)"', gseg)
                       if not s.startswith("#")).replace("\\n", " ").lower()
    stale = [t for t, col in coupled.items() if t in boxtext and col in panel]
    check("the architecture gap box names nothing the enriched panel already carries",
          bool(boxtext) and not stale,
          f"{len(panel)} panel columns; box reads: {boxtext[:150]}"
          + (f"; still called missing: {stale}" if stale else ""))
    named = [t for t in triggers if t in boxtext]
    check("the triggers the gap box names are absent from the panel it is drawn against",
          len(named) >= 2 and not [t for t in named if t.replace(" ", "_") in panel],
          f"named {named}; none of them is a column of processed_enriched.csv")
    gcap = _caption(flat, "fig:architecture")
    check("the architecture caption states the coupling as scored, not as promised",
          "stratified re-run" in gcap and "raised no hazard" in gcap
          and len([t for t in triggers if t in gcap]) >= 2
          and "absent from a weather-only" not in gcap,
          gcap[:160] if gcap else "no fig:architecture caption found")
    restated = flat.count("raised no hazard into a usable alert")
    check("no surface still promises to add what the stratified grid already scored",
          restated >= 3
          and "a feature space that is currently weather-only" not in flat
          and "exposure, soil-moisture and impact data" not in flat,
          f"{restated} restatements (RQ6, architecture, discussion), no stale promise")

    # -- the regional-label sensitivity the threats section bounds -----------
    rl_p = C.RESULTS / "region_label_sensitivity.json"
    check("regional-label sensitivity artefact exists", rl_p.exists())
    if rl_p.exists():
        rl = json.loads(read_text(rl_p))
        n_events = len(column_values(C.DATA / "disaster_register.csv", "event_id"))
        check("the cost of the one disagreeing regional label is the measured one",
              f"{lint(rl['rows_whose_label_would_change'])} of "
              f"{lint(rl['rows_total'])} district-days" in flat
              and f"(${rl['positives_lost']}$ of the "
              f"${lint(rl['labelled_positive_config'])}$ labelled positives lost and "
              f"${rl['positives_gained']}$ gained, i.e. $"
              f"{100 * rl['share_of_current_positives_lost']:.1f}\\%$ of the current "
              f"positives)" in flat
              and f"change exposure for {len(rl['events_with_changed_exposure'])} of "
              f"the {n_events} events" in flat
              and f"affected by any one event by at most "
              f"{num_word(rl['max_shift_in_districts_affected'])}" in flat,
              f"{rl['rows_whose_label_would_change']}/{rl['rows_total']} rows, "
              f"-{rl['positives_lost']}/+{rl['positives_gained']}, "
              f"{len(rl['events_with_changed_exposure'])} of {n_events} events")
        check("the label re-derivation agrees with the persisted labels",
              rl["agreement_with_persisted_label_event"] == 1.0,
              f"agreement {rl['agreement_with_persisted_label_event']}")

    # -- in-situ cross-validation: the pairs the text counts -----------------
    cv_p = C.RESULTS / "crossval.json"
    check("in-situ cross-validation artefact exists", cv_p.exists())
    if cv_p.exists():
        cv = json.loads(read_text(cv_p))
        tm = sorted(v["tmean~tavg"] for v in cv.values() if "tmean~tavg" in v)
        hi_n = sum(1 for v in tm if v >= 0.95)
        # The prose splits the pairs into a high group and one outlier, so the
        # quoted floor is the tightest two-decimal bound the artefact's second
        # lowest correlation still clears, and the quoted collapse is its lowest.
        thr = int(min(tm[len(tm) - hi_n:]) * 100) / 100
        check("the in-situ agreement the text counts is the measured one",
              len(tm) > hi_n >= 1 and thr > tm[0]
              and f"{num_word(hi_n)} of the {num_word(len(tm))} usable pairs" in flat
              and f"the correlation is {thr:.2f} or higher" in flat
              and f"it falls to {tm[0]:.2f}" in flat,
              f"{len(tm)} station->cell pairs, tmean r {tm[0]:.3f}..{tm[-1]:.3f}, "
              f"{hi_n} at or above {thr:.2f}")

    # -- the record span the abstract and the contributions both quote -------
    # "19 districts, 13 daily variables and 18 years" and "a 91-year record
    # roughly 5.1x longer" are the same three numbers in two places, and all
    # three come from artefacts; typed, they drift from tab:data unnoticed.
    ms_p = C.RESULTS / "meteostat_summary.json"
    wb_p = C.RESULTS / "wb_climate_check.json"
    if ms_p.exists() and wb_p.exists():
        ms = json.loads(read_text(ms_p))
        ey = json.loads(read_text(wb_p))["precip_normal_check"]["era5_years"]
        n_era5 = int(ey[1]) - int(ey[0]) + 1
        yc, cov = ms["years_covered"], C.RESULTS / "district_coverage.json"
        n_dist = json.loads(read_text(cov))["districts_analysed"] if cov.exists() else None
        check("the span the abstract and contributions claim is the artefacts'",
              (f"{n_dist} districts, {len(C.DAILY_VARS)} daily variables and {n_era5} years" in flat
               and f"{n_era5} years of ERA5 daily reanalysis" in flat
               and f"{ms['record_start']} to {ms['record_end']} ({yc} yr)" in flat
               and f"a {yc}-year record roughly ${yc / n_era5:.1f}\\times$ longer"
               in flat),
              f"{n_dist} districts, {len(C.DAILY_VARS)} variables, ERA5 {ey[0]}-{ey[1]} "
              f"= {n_era5} yr, in-situ {yc} yr = {yc / n_era5:.2f}x")

    # -- the one positive the abstract leads with is the null's own ratio -----
    if rn:
        det = rn["detectors"]
        ae = sorted((float(det[d]["ratio_vs_null"]) for d in ("LSTMAE", "TransformerAE")
                     if d in det), reverse=True)
        bench_roc = column_values(bench_p, "roc_auc") if bench_p.exists() else []
        bnames = column_values(bench_p, "detector") if bench_p.exists() else []
        span = sorted(float(bench_roc[i]) for i, d in enumerate(bnames)
                      if d in ("LSTMAE", "TransformerAE"))
        check("the abstract's autoencoder finding is the null's and the benchmark's",
              len(ae) == 2 == len(span)
              and f"reach roughly ${ae[0]:.1f}\\times$ the random-null F1" in flat
              and f"${ae[0]:.2f}\\times$ and ${ae[1]:.2f}\\times$ the null mean" in flat
              and flat.count(f"{span[0]:.3f}--{span[1]:.3f}") == 2,
              f"ratios {ae[0]:.4f}/{ae[1]:.4f}, ROC {span[0]:.4f}-{span[1]:.4f}")

    # -- the areal scope the study-area section states is the geometry's ------
    # "19 of 135 districts and 13.7% of the national district area" is how the
    # paper quantifies what it does NOT observe, and the sentence immediately
    # adds that the ERA5 sub-panel covers the same districts at the same share.
    # Neither figure was read back out of `district_coverage.json`, and the
    # share is not the stored constant either: it is recomputed here from the
    # km-squared fields the shapefile join wrote.
    cov_p = C.RESULTS / "district_coverage.json"
    if cov_p.exists():
        cv = json.loads(read_text(cov_p))
        sh_a = float(cv["analysed_area_sqkm"]) / float(cv["national_area_sqkm_from_adm2"]) * 100
        sh_e = float(cv["era5_area_share"]) * 100
        pct = f"{sh_a:.1f}"
        check("the areal scope the study area states is the geometry's",
              abs(sh_a - float(cv["analysed_area_share"]) * 100) < 0.05
              and abs(sh_a - sh_e) < 0.05
              and cv["districts_analysed"] == 19 and cv["districts_total"] == 135
              and f"{cv['districts_analysed']} of {cv['districts_total']} districts "
                  f"and {pct}\\% of the national" in flat
              and f"{cv['districts_analysed']} districts at {pct}\\%" in flat
              and f"{cv['districts_analysed']} of {cv['districts_total']} ({pct}\\% "
                  "of district area" in flat,
              f"{cv['analysed_area_sqkm']}/{cv['national_area_sqkm_from_adm2']} km2 "
              f"= {sh_a:.4f}, era5 {sh_e:.4f}, quoted {pct} three times "
              f"[{flat.count(pct + chr(92) + '%')}]")

    # -- the gap-fill validation the text dates is the artefact's -------------
    # The methods section and the data table both date the POWER/Meteostat
    # overlap. It was dated "1988-89" for as long as anyone could remember, while
    # the join that produced the bias never touched those years: POWER starts in
    # 1988, but the only station with a record that reaches back into the window
    # starts contributing monthly values in 1994-08. The span is now written into
    # power_summary.json by the script that computes it, and asserted from there.
    pw_p = C.RESULTS / "power_summary.json"
    if pw_p.exists():
        pws = json.loads(read_text(pw_p))
        rel = pws.get("reliability") or {}
        if len(rel) == 1:
            (pname, prv), = rel.items()
            station = pname.split("~")[0]
            lo, hi = prv["span"].split("..")
            p0, p1 = pws["power_span"].split("..")
            tilde = station.replace(" ", "~")
            seg = pws["temp_power_segment"]
            check("the gap-fill validation the text dates is the artefact's",
                  f"{pws['power_span'].replace('..', ' to ')} "
                  f"({lint(pws['power_daily_rows'])} district-days, 0 missing)" in flat
                  and f"{tilde} against its co-located district, over the "
                  f"{prv['n_months']} months the two series share "
                  f"({lo[:4]}-{lo[5:7]} to {hi[:4]}-{hi[5:7]}): mean bias "
                  f"${prv['bias']}$\\,$^\\circ$C, $r={prv['r']}$" in flat
                  and f"bias ${prv['bias']}$\\,$^\\circ$C, $r={prv['r']}$ vs Meteostat "
                  f"({station}, {prv['n_months']} shared months {lo[:4]}--{hi[:4]})" in flat,
                  f"{pname}: {prv['n_months']} months {lo}..{hi}, "
                  f"r={prv['r']}, bias={prv['bias']}")
            check("the gap-fill trends the conclusion restates are the artefact's",
                  f"all {seg['n_tested']} districts warm significantly "
                  f"(mean $\\tau={seg['mean_tau']:+.2f}$" in flat
                  and f"{pws['districts_humidity_drying_sig']} of "
                  f"{pws['districts_humidity_tested']} districts dry significantly "
                  f"(mean $\\tau={pws['rh_mean_tau']:+.2f}$" in flat
                  and f"decline in {pws['districts_humidity_drying_sig']} of the "
                  f"{pws['districts_humidity_tested']} districts" in flat
                  and f"no systematic trend (mean $\\tau={pws['sw_mean_tau']:+.2f}$" in flat
                  and f"($\\tau={pws['national_temp_tau']:.2f}$, "
                  f"$p={pws['national_temp_p']:.2f}$)" in flat
                  and f"spanning {p0[:4]}--{p1[:4]} to close the 1990--{p1[:4]} "
                  "reporting collapse" in flat,
                  f"warm {seg['n_warm_sig']}/{seg['n_tested']} tau {seg['mean_tau']}, "
                  f"dry {pws['districts_humidity_drying_sig']}/"
                  f"{pws['districts_humidity_tested']} tau {pws['rh_mean_tau']}, "
                  f"sw {pws['sw_mean_tau']}, pooled {pws['national_temp_tau']}")

    # -- the conclusion repeats the abstract's numbers, not a second set ------
    ab = flat.split(r"\begin{abstract}")[-1].split(r"\end{abstract}")[0]
    concl = flat.split(r"\section{Conclusion}")[-1]
    concl = concl.split(r"\section*{Data and code availability}")[0]
    if bench_p.exists() and rn and ab and concl:
        with open(bench_p, newline="", encoding="utf-8") as fh:
            brows = list(csv.DictReader(fh))
        seq = ("LSTMAE", "TransformerAE")
        ns = [float(r["roc_auc"]) for r in brows if r["detector"] not in seq]
        aef1 = sorted(float(r["f1"]) for r in brows if r["detector"] in seq)
        aerec = [float(r["recall"]) for r in brows if r["detector"] in seq]
        rat = sorted(float(rn["detectors"][d]["ratio_vs_null"]) for d in seq)
        surv = [float(rn["detectors"][d]["ratio_vs_null"])
                for d, v in rn["detectors"].items()
                if d not in seq and float(v.get("bh_q", 1.0)) < 0.05]
        miss = int(100 * (1 - max(aerec)))
        cap = 10 * (int(100 * max(aerec)) // 10 + 1)
        check("the conclusion restates the abstract's numbers, not a second set",
              f"{min(ns):.3f}--{max(ns):.3f}" in ab and f"{min(ns):.3f}--{max(ns):.3f}" in concl
              and f"capture under {cap}\\% of disaster days" in ab
              and f"stays within ${max(surv):.2f}\\times$ of a null of "
                  f"${rn['pooled']['mean']:.3f}$" in concl
              and f"reach ${rat[0]:.2f}$--${rat[1]:.2f}\\times$ that reference "
                  f"(F1 {aef1[0]:.3f}--{aef1[1]:.3f} while flagging "
                  f"${gamma * 100:.0f}\\%$ of district-days)" in concl
              and f"still missing more than ${miss}\\%$ of disaster days" in concl
              and f"misses more than {miss}\\% of disaster days" in flat,
              f"nonseq ROC {min(ns):.3f}-{max(ns):.3f}, null {rn['pooled']['mean']:.4f}, "
              f"max ratio {max(surv):.4f}, AE f1 {aef1}, recall {aerec} -> miss {miss}%")

    # -- the event-window audit the conclusion repeats is the released one ----
    # Coverage is over all 38 registered events; the two lead statistics are not:
    # an event the ensemble never flagged has no lead to average, so those are
    # computed over the events carrying a flag from three weeks before onset
    # through the window. The prose now says so, and the tally is derived here.
    er_p = C.RESULTS / "tables" / "event_recall.csv"
    sc_p = C.RESULTS / "register_scope_sensitivity.json"
    if er_p.exists() and sc_p.exists():
        with open(er_p, newline="", encoding="utf-8") as fh:
            ev = list(csv.DictReader(fh))
        leads = [float(r["lead_time_days"]) for r in ev if r["lead_time_days"].strip()]
        hits = sum(1 for r in ev if r["detected"] == "True")
        early = sum(1 for v in leads if v >= 3)
        base = json.loads(read_text(sc_p)).get("baseline") or {}
        med = sorted(leads)[len(leads) // 2] if len(leads) % 2 else \
            (sorted(leads)[len(leads) // 2 - 1] + sorted(leads)[len(leads) // 2]) / 2
        pct = f"{100 * hits / len(ev):.1f}"
        per = {}
        for r in ev:
            hit, tot = per.get(r["type"], (0, 0))
            per[r["type"]] = (hit + (r["detected"] == "True"), tot + 1)
        check("the event-window audit the conclusion repeats is the released one",
              f"at least one day inside {pct}\\% of documented "
              f"disaster windows ({hits} of {len(ev)};" in flat
              and all(f"{t.lower()} {100 * h / n:.0f}\\%" in flat
                      for t, (h, n) in per.items())
              and abs(base.get("window_coverage_of_register", -1) - hits / len(ev)) < 1e-6
              and f"stays at {hits} of {len(ev)} events ({pct}\\%), the "
                  f"{num_word(len(ev) - hits)} undetected events and the "
                  f"{int(med)}-day median" in flat
              and f"median lead time of {int(med)} days" in flat
              and f"{round(100 * early / len(leads))}\\% of events touched "
                  r"$\geq$3 days" in flat
              and f"taken over the {len(leads)} events the ensemble flagged" in flat
              and f"not over all {len(ev)}; the {len(ev) - len(leads)} events with "
                  "no flag at all carry no lead" in flat
              and f"The reassuring ${pct}\\%$ event coverage" in flat,
              f"{hits}/{len(ev)} = {100 * hits / len(ev):.3f}%, leads n={len(leads)} "
              f"median {med}, >=3d {early} = {100 * early / len(leads):.1f}%, "
              + " ".join(f"{t} {h}/{n}" for t, (h, n) in sorted(per.items())))

    # -- the explainability design the released artefacts embed --------------
    es_p = C.RESULTS / "explain_summary.json"
    if es_p.exists():
        es = json.loads(read_text(es_p))
        n_sub = round(es["n_train"] / 0.75)
        check("the surrogate design quoted in the text is the artefact's",
              f"fitted on {lint(es['n_train'])} training district-days and "
              f"reproduces the ensemble flag at held-out ROC-AUC "
              f"${es['surrogate_holdout_auc']:.3f}$ on the {lint(n_sub - es['n_train'])}"
              f"-row block" in flat,
              f"n_train {es['n_train']}, holdout {n_sub - es['n_train']}, "
              f"AUC {es['surrogate_holdout_auc']:.5f}")

    # -- reproduction chain: README, run_all, availability section -----------
    ra_p = C.ROOT / "run_all.py"
    readme_p = C.ROOT / "README.md"
    if ra_p.exists() and readme_p.exists():
        ra = read_text(ra_p)
        declared = []
        for key in ("STAGES = [", "OPTIONAL_STAGES = ["):
            if key in ra:
                declared += re.findall(r'^\s*\("([a-z_0-9]+)",',
                                       ra.split(key, 1)[1].split("\n]", 1)[0], re.M)
        declared += re.findall(r'FINAL_STAGE = \("([a-z_0-9]+)"', ra)
        check("every declared stage is a module in src/",
              all((src / f"{m}.py").exists() for m in declared),
              ", ".join(m for m in declared if not (src / f"{m}.py").exists()))
        chain = re.findall(r"`([a-z_0-9]+)`",
                           re.search(r"Stages run in the order declared in "
                                     r"`run_all\.py`:(.*?)Each stage caches",
                                     read_text(readme_p), re.S).group(1))
        core = re.findall(r'^\s*\("([a-z_0-9]+)",',
                          ra.split("STAGES = [", 1)[1].split("\n]", 1)[0], re.M)
        check("the README's stage chain is run_all.py's core chain",
              chain == core + ["verify_release"],
              f"README {len(chain)} vs run_all {len(core) + 1}: "
              + ", ".join(set(chain) ^ set(core + ["verify_release"])))
        # The availability section is the paper's own list of what a reader
        # should be able to run. Two of the RQ1b scripts were named nowhere and
        # one named script was not the stage that wrote the artefacts.
        avail = read_main().split(r"\section*{Data and code availability}", 1)[-1]
        named = sorted({m.replace("\\", "")
                        for m in re.findall(r"\\texttt\{([A-Za-z0-9_\\]+\.py)\}", avail)})
        absent = [s for s in named if s not in {p.name for p in src.glob("*.py")}]
        check("every script the availability section names exists in src/",
              not absent, ", ".join(absent) if absent else f"{len(named)} scripts")
        others = "\n".join(read_text(p) for p in src.glob("*.py"))
        orphan = [s for s in named
                  if s[:-3] not in declared
                  and not re.search(rf"^\s*(from|import)\s+{s[:-3]}\b", others, re.M)]
        check("every script the availability names is a pipeline stage or a stage's module",
              named and not orphan, ", ".join(orphan))

    # -- terminology contract -------------------------------------------------
    # "cross-sectional" means point-scoring (21 members). "the 24" excludes the
    # two torch sequence autoencoders only, so it also counts SARIMAX,
    # StructuralTS and TemporalIF, which score windows: those sentences must say
    # non-sequence. The two surviving uses are the genuine point-scoring senses.
    allowed = ("cross-sectional scorers", "cross-sectional detectors fitted")
    xs = [flat[i - 12:i + 44] for i in (m.start() for m in re.finditer("cross-sectional", flat))
          if not any(flat[i:].startswith(a) for a in allowed)]
    check("the method vocabulary is used in its stated senses",
          not xs, " | ".join(xs) if xs else f"{len(allowed)} sanctioned uses")

    # -- wording the artefacts refuted, refused outright ---------------------
    retired = ("the 24 cross-sectional", "cross-sectional methods cluster",
               "cross-sectional result is uniform", "eight\nrepresentative detectors",
               "one of the three pre-registered", "only cell in the entire",
               "roughly $1.8\\times$", "ten of twelve pairs", "0.76 or below",
               "1{,}036 of 107{,}393", "6.16", "all ten dashboard panels",
               "1988--89 overlap", "1988--2007 reporting collapse",
               "drying concentrated on Mbale", "their 1988--89",
               "ERA5 panel 11.0", "_explain_fast",
               "reproduces the ensemble flag at held-out ROC-AUC 0.898 on")
    hits = [f"tex: {s}" for s in retired if s in tex or s in flat]
    hits += [f"{p.name}: {s}" for s in ("_explain_fast",)
             for p in [C.ROOT / "README.md", src / "figures.py",
                       C.ROOT / "dashboard" / "app.py"] if s in read_text(p)]
    check("no refuted wording survives anywhere it was corrected", not hits,
          "; ".join(hits))


def check_artefacts() -> None:
    """Claims the paper makes that are cheap to falsify against the JSON."""
    ev_p = C.RESULTS / "shap_expected_value.json"
    if ev_p.exists():
        ev = json.loads(read_text(ev_p))
        check("persisted local attributions are additive for the surrogate",
              ev["additivity_max_abs_error"] < 1e-9,
              f"max error {ev['additivity_max_abs_error']:.1e}")
        import numpy as np
        sv = np.load(C.RESULTS / "shap_values.npy")
        check("attribution matrix covers the persisted rows",
              sv.shape[0] == ev["n_rows"],
              f"{sv.shape[0]} rows vs n_rows {ev['n_rows']}")
        out = C.RESULTS / "shap_row_outputs.npy"
        check("surrogate outputs stored alongside the attributions",
              out.exists() and np.load(out).shape[0] == ev["n_rows"])
    else:
        check("local-attribution artefact exists", False,
              "run src/explain.py")

    ews_p = C.RESULTS / "early_warning_summary.json"
    ews = json.loads(read_text(ews_p)) if ews_p.exists() else {}
    cu = ews.get("carry_uncertainty") or {}
    check("nowcast carries a measured uncertainty envelope",
          bool(cu.get("all_district_months")) and bool(cu.get("from_high_or_extreme")))
    # The note is a literal in the code that is copied into a shipped artefact, so
    # editing one without re-running the other leaves the release self-contradictory.
    src_ew = read_text(C.ROOT / "src" / "early_warning.py")
    ni = src_ew.find("note=(")
    nseg = src_ew[ni:src_ew.find("),", ni)] if ni >= 0 else ""
    written = "".join(re.findall(r'"([^"]*)"', nseg))
    check("the shipped nowcast note is the note the code writes",
          bool(written) and written == (ews.get("note") or "").strip(),
          f"source {len(written)} chars, artefact {len(ews.get('note') or '')} chars")

    digest = json.loads(read_text(C.RESULTS / "results_digest.json"))
    check("results digest exports the nowcast summary",
          digest.get("early_warning_summary") is not None)
    check("results digest exports the drought EW summary",
          digest.get("drought_ew_summary") is not None)
    check("results digest exports the yield forecast summary",
          digest.get("yield_forecast_summary") is not None)
    check("results digest exports the seasonal outlook summary",
          digest.get("seasonal_outlook_summary") is not None)

    # ---- forward-looking early-warning artefacts -------------------------
    for tbl in ["drought_early_warning.csv", "yield_forecast.csv",
                "seasonal_outlook.csv"]:
        check(f"early-warning table present: results/tables/{tbl}",
              (C.RESULTS / "tables" / tbl).exists())
    for js in ["drought_ew_summary.json", "yield_forecast_summary.json",
               "seasonal_outlook_summary.json"]:
        check(f"early-warning summary present: results/{js}",
              (C.RESULTS / js).exists())
    for fig in ["fig_drought_ew.png", "fig_yield_forecast.png",
                "fig_seasonal_outlook.png"]:
        check(f"early-warning figure present: figures/{fig}",
              (C.FIGURES / fig).exists())
    # Bulletin
    bulletins = list(C.REPORTS.glob("climate_risk_bulletin_*.md"))
    check("automated climate risk bulletin exists in reports/",
          len(bulletins) >= 1,
          f"{len(bulletins)} bulletin(s)")

    geo = json.loads(read_text(C.DATA / "district_boundaries.geojson"))
    cov = json.loads(read_text(C.RESULTS / "district_coverage.json"))
    feats = len(geo["features"])
    total = cov["districts_total"]
    panel = cov["districts_era5_panel"]
    sites = cov["districts_analysed"]
    check("geometry count matches the coverage artefact", feats == total,
          f"{feats} polygons vs districts_total {total}")
    # The choropleth legend promises three classes -- scored, site-without-score,
    # never observed. Recompute them the way the map does and make sure they
    # partition the districts, so "no score" can never be painted as "no data".
    lookup = dict(zip(column_values(C.DATA / "district_lookup.csv", "location"),
                      column_values(C.DATA / "district_lookup.csv", "adm2_name")))
    scored = {lookup[s] for s in
              column_values(C.RESULTS / "tables" / "district_anomaly.csv",
                            "location") if s in lookup}
    site_names = set(lookup.values())
    gap = site_names - scored
    check("map class: scored districts", len(scored) == panel,
          f"{len(scored)} shaded vs districts_era5_panel {panel}")
    check("map class: site districts", len(site_names) == sites,
          f"{len(site_names)} sites vs districts_analysed {sites}")
    check("map class: site without a panel score", len(gap) == sites - panel,
          f"{len(gap)}: " + ", ".join(sorted(gap)))
    check("map classes partition the districts",
          panel + len(gap) + (total - len(site_names | scored)) == total,
          f"{panel} + {len(gap)} + {total - len(site_names | scored)} = {total}")


def check_register_provenance() -> None:
    """Every register row must be defensible, and the CSV must be the EVENTS list.

    Two failure modes this section exists to close. (1) The register is a curated
    CSV but it is GENERATED by ``disaster_register.build()``, which run_all
    executes; an edit applied to one side only has silently rewritten the ground
    truth of RQ1/RQ5 in the middle of a pipeline run. (2) Six rows were released
    with the literal placeholder ``[reconstructed - confirm source]`` in the
    source column, which the exact-match gate could not see because it only ever
    compared the register's event COUNT and TYPE composition to the text.
    """
    reg_p = C.DATA / "disaster_register.csv"
    if not reg_p.exists():
        check("disaster register present", False, str(reg_p))
        return
    import csv as _csv
    with open(reg_p, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
    placeholder = [r["event_id"] for r in rows
                   if "reconstructed" in (r["source"] or "").lower()
                   or "confirm" in (r["source"] or "").lower()
                   or not (r["source"] or "").strip()]
    check("no register row is released without a source attribution",
          not placeholder, ", ".join(placeholder))

    import disaster_register as DR
    bad = []
    for ev, row in zip(DR.EVENTS, rows):
        want = (str(ev[0]), str(ev[2]), ";".join(ev[3]), str(ev[5]))
        got = (row["start"], row["type"], row["regions"], row["source"])
        if want != got:
            bad.append(f"{row['event_id']}: EVENTS {want} vs CSV {got}")
    check("the released register CSV is the EVENTS list in the source",
          len(DR.EVENTS) == len(rows) and not bad,
          f"{len(DR.EVENTS)} vs {len(rows)} rows; " + "; ".join(bad[:3]))

    prov_p = C.DATA / "register_provenance.json"
    check("register provenance file is shipped", prov_p.exists(), str(prov_p))
    if not prov_p.exists():
        return
    prov = json.loads(read_text(prov_p))
    ids = {r["event_id"] for r in rows}
    events = prov.get("events") or {}
    check("every provenance record names a real register row",
          not set(events) - ids, ", ".join(sorted(set(events) - ids)))
    declared = set((prov.get("coverage") or {}).get("resolved_to_url") or [])
    check("the provenance file claims to resolve exactly the rows it holds",
          declared == set(events), f"declares {len(declared)}, holds {len(events)}")
    thin = []
    for eid, rec in sorted(events.items()):
        recs = rec.get("records") or []
        if not recs or not all(
                str(r.get("url", "")).startswith("https://")
                and len(str(r.get("quote", ""))) > 80
                and r.get("publisher") and r.get("published") for r in recs):
            thin.append(eid)
        if not (rec.get("supports") or {}).get("regions_documented"):
            thin.append(eid + "?scope")
    check("each resolved row carries a URL, a publisher, a date and a verbatim quote",
          not thin, ", ".join(thin))
    # A register row can only be wider than its source in two ways: a region label
    # that no retrieved report names, or a reporting window that runs past what the
    # cited record documents. Rows whose block merely explains a typing choice are
    # not scope gaps, so the count is asserted exactly rather than as a subset --
    # every one of the six rows carries a block, and a truthiness test on that
    # block would pass while telling the reader nothing.
    def _wider(rec: dict) -> bool:
        d = rec.get("index_derived") or {}
        return bool(d.get("regions")) or bool(d.get("window"))
    flagged = [eid for eid, rec in events.items() if _wider(rec)]
    check("the provenance file states where a row is wider than its source",
          {"UG-033", "UG-036"} == set(flagged), ", ".join(sorted(flagged)))

    # The provenance file paraphrases the row it documents. If the register is
    # later re-edited and only one side changes, the citation points at an event
    # the released CSV does not describe, which is worse than having no citation.
    by_id = {r["event_id"]: r for r in rows}
    drift = []
    for eid, rec in sorted(events.items()):
        row = by_id.get(eid) or {}
        if str(rec.get("source_tag", "")).strip() != (row.get("source") or "").strip():
            drift.append(f"{eid} tag {rec.get('source_tag')!r} vs "
                         f"{row.get('source')!r}")
        want = (f"{row.get('type')}, {row.get('start')}..{row.get('end')}, "
                f"{row.get('regions')}")
        if str(rec.get("row", "")).strip() != want:
            drift.append(f"{eid} row {rec.get('row')!r} vs {want!r}")
    check("each provenance record restates its register row exactly", not drift,
          "; ".join(drift[:3]))

    # A reviewer reads the PDF before the data folder, so every row the data file
    # resolves to a URL has to be reachable from the reference list as well. The
    # two lists of links are checked against each other rather than kept apart.
    bib_p = C.MANUSCRIPT / "references.bib"
    bib = read_text(bib_p) if bib_p.exists() else ""
    uncited = sorted(events)
    if bib:
        uncited = [eid for eid, rec in sorted(events.items())
                   if not any(str(r.get("url")) in bib
                              for r in (rec.get("records") or []))]
    check("every resolved register row is also cited in the reference list",
          not uncited, ", ".join(uncited))

    tex = read_manuscript()
    check("the manuscript points readers at the provenance file",
          "register\\_provenance.json" in tex or "register_provenance.json" in tex)
    check("the 2024 drought row is not labelled with a district it cannot cite",
          "2024 Karamoja" not in re.sub(r"\s+", " ", tex))
    # "with per-event citations" was the claim this work replaced: a reviewer who
    # opened the CSV found publisher-year tags, not citations. The prose may now
    # describe only the span the file actually resolves.
    flat_tex = re.sub(r"\s+", " ", tex)
    span = sorted(events)
    word = {4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight",
            9: "nine", 10: "ten"}.get(len(span), str(len(span)))
    check("the manuscript scopes URL-level provenance to the rows it covers",
          f"{word} 2024--2025 rows" in flat_tex and span[0] in flat_tex
          and span[-1] in flat_tex and "with per-event citations" not in flat_tex,
          f"{len(span)} resolved rows: {span[0]}..{span[-1]}")
    # The letter now quantifies the residual gap instead of promising to close it,
    # so the quantity has to be the one the provenance file actually flags.
    cl_p = C.MANUSCRIPT / "COVER_LETTER.md"
    if cl_p.exists():
        cl = re.sub(r"\s+", " ", read_text(cl_p))
        n_wide = len(flagged)
        wide_word = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five",
                     6: "six"}.get(n_wide, str(n_wide))
        check("the letter's count of over-wide rows is the provenance file's",
              f"{wide_word} of those rows are still wider than their source"
              in cl.lower(),
              f"{n_wide} rows carry index_derived claims")

    # Both halves of the citation have to be live: a bib entry no sentence cites is
    # a link a reviewer never reaches, and a provenance URL missing from the bib is
    # a claim only the data folder can check. The key set is derived from the URLs
    # the provenance file actually relies on, so it cannot drift into a hard-coded
    # list of names that outlives the records it named.
    prov_urls = {str(r.get("url")) for rec in events.values()
                 for r in (rec.get("records") or [])}
    cited = {c.strip() for grp in re.findall(
        r"\\cite[a-zA-Z]*(?:\[[^\]]*\])?\{([^}]+)\}", tex) for c in grp.split(",")}
    used = [m.group(1) for m in re.finditer(r"@\w+\{([^,\s]+),(.*?)\n\}", bib, re.S)
            if any(u in prov_urls for u in re.findall(r"https?://[^\s,}]+", m.group(2)))]
    orphans = [k for k in used if k not in cited]
    bib_urls = {u for m in re.finditer(r"@\w+\{[^,\s]+,(.*?)\n\}", bib, re.S)
                for u in re.findall(r"https?://[^\s,}]+", m.group(1))}
    unlinked = sorted(u for u in prov_urls if u not in bib_urls)
    check("every register reference the provenance file relies on is cited in the text",
          bool(used) and not orphans,
          f"{len(used)} register keys in the bib, {len(prov_urls)} distinct "
          f"provenance URLs, {len(unlinked)} of them with no bib entry; "
          "uncited: " + ", ".join(orphans))


def check_register_scope() -> None:
    """The over-wide register rows are disclosed, MEASURED, and still published.

    Leaving a curated row wider than its source is defensible only while the row is
    not load-bearing, and that is a claim about the numbers rather than about the
    prose. ``register_scope_check.py`` re-scores each narrowing through the published
    definitions; this section requires that the measurement sat on the released
    artefacts, that it varied exactly the rows the provenance file flags, that the
    released CSV is still the row it started from, and that every figure the threats
    section quotes is the artefact's. An unquoted sensitivity analysis is a file
    nobody reads, and a quoted one whose numbers have moved is worse.
    """
    p = C.RESULTS / "register_scope_sensitivity.json"
    check("register scope sensitivity artefact exists", p.exists(),
          "run src/register_scope_check.py")
    if not p.exists():
        return
    sc = json.loads(read_text(p))
    rep = sc.get("baseline_replication") or {}
    check("the scope analysis restates the released artefacts before varying them",
          rep.get("label_agreement_with_persisted") == 1.0
          and rep.get("event_recall_rows_reproduced") is True
          and rep.get("test_base_rate_matches_random_null") is True
          and rep.get("drought_corroboration_matches_summary") is True,
          json.dumps(rep, sort_keys=True))

    # Which rows are over-wide is the provenance file's business, not this one's. If
    # the two lists ever disagree, the disclosure and the sensitivity are arguing
    # about different rows and neither sentence means anything.
    prov_p = C.DATA / "register_provenance.json"
    prov = json.loads(read_text(prov_p)) if prov_p.exists() else {}
    events = prov.get("events") or {}

    def _wider(rec: dict) -> bool:
        d = rec.get("index_derived") or {}
        return bool(d.get("regions")) or bool(d.get("window"))

    flagged = {eid for eid, rec in events.items() if _wider(rec)}
    measured = set(sc.get("rows_flagged_wider_than_source") or [])
    check("the rows measured for scope are the rows provenance flags as over-wide",
          bool(flagged) and flagged == measured,
          "provenance: " + ", ".join(sorted(flagged))
          + " | measured: " + ", ".join(sorted(measured)))
    # A narrowing the reader could not reproduce from the disclosure is not an
    # alternative, it is an unrecorded edit.
    gap = []
    for eid, alt in sorted((sc.get("alternates") or {}).items()):
        win = ((events.get(eid) or {}).get("supports") or {}).get("documented_window") or {}
        if alt.get("window") and [str(win.get("start")), str(win.get("end"))] != list(alt["window"]):
            gap.append(f"{eid}: measured {alt['window']} vs documented "
                       f"{win.get('start')}..{win.get('end')}")
    check("each measured narrowing is the window the provenance file documents",
          not gap, "; ".join(gap))

    b = sc.get("baseline") or {}
    dv = sc.get("deltas_vs_baseline") or {}
    var = sc.get("variants") or {}
    if not b or not dv or set(dv) != set(var):
        check("the scope artefact is complete", False,
              f"baseline {bool(b)}, {len(dv)} deltas, {len(var)} variants")
        return

    # The entire justification for publishing the register as curated: no narrowing
    # of either row changes the event audit reported in Section RQ5.
    moved = sorted(name for name, d in dv.items()
                   if d["window_coverage_delta"] or d["events_detected_delta"]
                   or d["events_newly_missed"] or d["drought_corroboration_changed"]
                   or list(d["median_lead_time_days"])[0] != list(d["median_lead_time_days"])[1])
    check("no measured narrowing moves event detection, lead time or drought corroboration",
          not moved,
          "changed the audit: " + ", ".join(moved) if moved else
          f"{len(dv)} variants held at {b['events_detected']} of {b['events_total']} "
          f"events, droughts {b['drought_corroboration']}")

    # The artefact varied the register in memory. If the CSV now holds a different
    # row than the one it started from, either the narrowing was applied after the
    # measurement or the measurement describes a register that no longer exists.
    import csv as _csv
    with open(C.DATA / "disaster_register.csv", newline="", encoding="utf-8") as fh:
        rows = {r["event_id"]: r for r in _csv.DictReader(fh)}
    stale = []
    for name, v in sorted(var.items()):
        for ch in v.get("rows_changed") or []:
            r = rows.get(ch["event_id"]) or {}
            got = (r.get("regions"), r.get("start"), r.get("end"))
            if ch["before"]["regions"] != got[0] or (ch["before"]["start"],
                                                     ch["before"]["end"]) != got[1:]:
                stale.append(f"{name}/{ch['event_id']}: measured from "
                             f"{ch['before']['start']}..{ch['before']['end']} "
                             f"[{ch['before']['regions']}] but the CSV holds "
                             f"{got[1]}..{got[2]} [{got[0]}]")
    check("the released register is still the row the sensitivity varied",
          not stale, "; ".join(stale))

    tex = re.sub(r"\s+", " ", read_manuscript())
    check("the manuscript points at the scope artefact and the script that made it",
          "register\\_scope\\_sensitivity.json" in tex
          and "register\\_scope\\_check.py" in tex)

    narrow = (var.get("narrow_UG-036_to_documented_MAM") or {}).get("metrics") or {}
    if not narrow:
        check("the artefact holds the UG-036 narrowing variant", False,
              ", ".join(sorted(var)))
        return
    lab_lost = b["labelled_positive_district_days"] - narrow["labelled_positive_district_days"]
    d36b = next((r for r in b["drought"]["rows"] if r["event"] == "UG-036"), {})
    d36v = next((r for r in narrow["drought"]["rows"] if r["event"] == "UG-036"), {})
    audit = [
        f"{b['events_detected']} of {b['events_total']} events",
        f"{round(100 * b['window_coverage_of_register'], 1)}\\%",
        f"{num_word(len(b['events_missed']))} undetected events",
        f"{int(b['median_lead_time_days'])}-day median",
        f"{num_word(int(b['drought']['n_matched']))} documented droughts",
        "agreement on " + f"{b['panel_rows']:,}".replace(",", "{,}"),
        f"{lab_lost:,} of the panel's {b['labelled_positive_district_days']:,}"
        .replace(",", "{,}"),
        f"{b['test_partition_positive_rate']:.4f} to "
        f"{narrow['test_partition_positive_rate']:.4f}",
        f"SPEI$_3={d36v.get('min_SPEI3')}$ over its {d36v.get('n_district_months')} documented",
        f"rather than ${d36b.get('min_SPEI3')}$ over {d36b.get('n_district_months')}",
    ]
    missing = [s for s in audit if s not in tex]
    check("the event-audit figures quoted for the narrowing are the artefact's",
          not missing, "not in the text: " + " | ".join(missing) if missing
          else f"{len(audit)} figures matched; audit unchanged in {len(dv)} variants")

    u33, u36 = b["ucasi"].get("UG-033") or {}, b["ucasi"].get("UG-036") or {}
    v33 = ((var.get("drop_UG-033_Northern") or {}).get("metrics") or {}
           ).get("ucasi", {}).get("UG-033") or {}
    v36 = narrow.get("ucasi", {}).get("UG-036") or {}
    if not (u33 and u36 and v33 and v36):
        check("the artefact scores UCASI for both flagged rows", False,
              f"UG-033 {bool(v33)}, UG-036 {bool(v36)}")
        return
    drops = dv["drop_UG-033_Northern"]["events_whose_ucasi_or_rank_or_band_moved"]
    narrows = dv["narrow_UG-036_to_documented_MAM"]["events_whose_ucasi_or_rank_or_band_moved"]
    swap = [m["event_id"] for m in drops if m["event_id"] != "UG-033"]
    promoted = [m for m in narrows if m["rank"][1] is not None and m["rank"][1] < m["rank"][0]]
    rebanded = [m for m in narrows if m["severity"][0] != m["severity"][1]
                and m["event_id"] != "UG-036"]
    sev = [
        f"{u33['UCASI']:.1f} to {v33['UCASI']:.1f}, rank {u33['rank']} to {v33['rank']}",
        f"{u36['UCASI']:.1f} to {v36['UCASI']:.1f}, rank {u36['rank']} to {v36['rank']}, "
        f"{u36['severity']} to {v36['severity']}",
        f"{abs(round(u33['UCASI'] - v33['UCASI'], 1)):.1f} points",
        f"{abs(round(u36['UCASI'] - v36['UCASI'], 1)):.1f} points",
        "promoting " + num_word(len(promoted)) + " events",
        "swapping places with " + ", ".join(swap),
    ] + [f"{m['event_id']} from {m['severity'][0]} to {m['severity'][1]}" for m in rebanded]
    absent = [s for s in sev if s not in tex]
    check("the severity figures quoted for the narrowing are the artefact's",
          not absent, "not in the text: " + " | ".join(absent) if absent
          else f"UG-033 {u33['UCASI']}->{v33['UCASI']}, UG-036 {u36['UCASI']}->{v36['UCASI']}, "
               f"{len(promoted)} promoted, {len(rebanded)} re-banded")

    # The letter compresses the same decision into one sentence, and an editor reads
    # that sentence first. A disclosure whose numbers have drifted from its artefact is
    # a disclosure an editor can disprove, so the compression is bound to the source.
    cl_p = C.MANUSCRIPT / "COVER_LETTER.md"
    if cl_p.exists():
        cl = re.sub(r"\s+", " ", read_text(cl_p))
        d33 = abs(round(u33["UCASI"] - v33["UCASI"], 1))
        d36 = abs(round(u36["UCASI"] - v36["UCASI"], 1))
        say = [f"{b['events_detected']} of {b['events_total']} events",
               f"by {d33:.1f} and {d36:.1f} points",
               "register_scope_sensitivity.json"]
        miss = [s for s in say if s not in cl]
        check("the letter's account of the narrowing is the artefact's", not miss,
              "not in the letter: " + " | ".join(miss) if miss
              else f"{len(say)} figures matched against the sensitivity artefact")


# Values that were once true of this manuscript and are true of no released artefact
# now. They are refused wherever submission prose can carry them, rather than left for a
# reviewer to notice: a stale number in a cover letter reaches an editor before it
# reaches a reader of the paper.
SUPERSEDED = ("16 districts", "32 documented", "68.8", "1.22",
              "six of the twenty-four", "3.50", "r = 0.06", "0.1115",
              "tau = 0.42", "142 days", "one to fifteen thousandths")

# Scanned with a boundary rather than as a substring: ``16 districts`` was retired because
# the study area grew, but ``116 districts carry no observation`` is a current fact, and a
# plain substring test would refuse that sentence for the wrong reason. The entry
# "24 non-sequence" is gone from the tuple for the opposite reason: benchmark.csv holds 26
# detectors of which 24 are non-sequence, so refusing that phrase today would refuse a
# correct statement. The stale claim it existed to catch, "six of the twenty-four", is
# still listed, and the live count is pinned to the CSV by the letter and README checks.


def _has_literal(text: str, lit: str) -> bool:
    """Is a superseded literal present, rather than a longer number that ends with it?"""
    return re.search(rf"(?<![\d.,-]){re.escape(lit)}", text) is not None


# The prose was de-AI'd: self-congratulatory virtue labels are model-shaped tells that
# assert a quality instead of showing it, so they are retired from every submitted
# surface. The evidence still demonstrates the property; the phrase work is removed.
BANNED_TICS = ("ground-truth-honest", "honest verdict", "honest evaluation",
               "honest finding", "honestly:", "publishable *because* it is honest",
               "publishable because it is honest")


def check_submission_docs() -> bool:
    """Every submitted surface outside the manuscript must say what the artefacts say.

    ``main.tex`` has been gate-checked for a while; the documents beside it never were,
    and they drifted exactly the way the manuscript did. Three packages now carry a
    letter, a highlights file and a checklist each, so the pins run once per venue under
    that venue's label: the same claim has to be true in all three, and a failure has to
    say which package got it wrong.
    """
    reg = venue_registry()
    venues = list(reg["venues"].items()) if reg else [("crm", {
        "journal_plain": "Climate Risk Management",
        "docs": {"letter": "manuscript/COVER_LETTER.md",
                 "highlights": "manuscript/HIGHLIGHTS.md"}})]
    surfaces: dict[str, str] = {}
    prose: dict[str, str] = {}
    ran = False
    lf = _letter_facts()
    if lf is None:
        check("the letters' shared statistics are derivable from the artefacts", False,
              "a benchmark, null, register or cross-check artefact is absent")
    for key, spec in venues:
        docs = spec.get("docs", {})
        letter = C.ROOT / docs["letter"] if docs.get("letter") else None
        hl_p = C.ROOT / docs["highlights"] if docs.get("highlights") else None
        if not (letter and letter.exists() and hl_p and hl_p.exists()):
            # The canonical pair lives in the gitignored manuscript folder, so an absent
            # document is the expected state of a fresh clone and not a release failure.
            print(f"SKIP    {key} submission prose (letter or highlights absent)")
            continue
        ran = True
        plain = spec.get("journal_plain", key)
        with labelled(plain):
            hl = read_text(hl_p)
            bullets = [l[2:].strip() for l in hl.splitlines() if l.startswith("- ")]
            check("highlights carry between three and five bullets",
                  3 <= len(bullets) <= 5, f"{len(bullets)} bullets")
            over = [b for b in bullets if len(b) > 85]
            check("every highlight bullet is within the 85-character limit", not over,
                  ", ".join(f"{len(b)} chars: {b[:30]}" for b in over))
            cl = re.sub(r"\s+", " ", read_text(letter))
            to = re.search(r"\*\*To:\*\*\s*(.+)", read_text(letter))
            check("the letter is addressed to this journal",
                  plain in cl and "The Editors" in cl
                  and bool(to) and plain in to.group(1),
                  (to.group(1)[:58] if to else "no **To:** addressee line"))
            rivals = [v["journal_plain"] for k2, v in venues
                      if k2 != key and v.get("journal_plain")]
            foreign = [r for r in rivals if r in cl]
            check("the letter names no other venue's journal", not foreign,
                  ", ".join(foreign))
            title = venue_title(key, spec)
            check("the letter quotes the title this bundle carries",
                  bool(title) and title in cl, title[:48])
            # Elsevier asks the same three declarations of every submission, and each
            # journal's wording is reproduced inside the article. A letter that leaves one
            # out makes an editor discover the AI use in the PDF or guess at the funding
            # position, so all three packages are held to the same sentence.
            check("the letter states the competing interest, funding and AI positions",
                  "declares no competing interest" in cl
                  and "no specific grant from funding agencies in the public, commercial "
                  "or not-for-profit sectors" in cl
                  and "Generative AI was used in the manuscript preparation process" in cl,
                  "three declarations present")
            if lf:
                _letter_checks(cl, lf)
        for p in docs.values():
            dp = C.ROOT / p
            if dp.exists():
                surfaces[f"{key}/{dp.name}"] = re.sub(r"\s+", " ", read_text(dp))
    for p in manuscript_paths():
        prose[p.name] = re.sub(r"\s+", " ", read_text(p))
    if not surfaces:
        print("SKIP    submission prose (no venue document present)")
        return False
    # The retired literals are refused in the letters, highlights and checklists, not in
    # the article. main.tex legitimately publishes numbers that substring-match them (an
    # SPI of -1.22, 116 unobserved districts), and every figure in the article is already
    # pinned to its artefact by exact phrase elsewhere in this gate. A blanket substring
    # ban would train a reader to ignore the check.
    stale = [f"{name}: {s}" for name, text in surfaces.items()
             for s in SUPERSEDED if _has_literal(text, s)]
    check("no superseded submission-prose literal survives", not stale,
          ", ".join(stale) if stale else f"{len(SUPERSEDED)} retired literals x "
          f"{len(surfaces)} documents")
    # A gate check count written into a submission document goes stale the moment a
    # check is added, and no reader can tell. The prose is allowed to claim the property
    # (every number re-derived, non-zero exit) but never the number itself, which only
    # this script knows at run time.
    counts = [f"{name}: {c}" for name, text in {**surfaces, **prose}.items()
              for c in re.findall(r"\b\d+\s+(?:checks|assertions)\b", text)]
    check("the submission prose quotes no gate check count", not counts,
          ", ".join(counts))
    tic = [f"{name}: {p}" for name, text in {**surfaces, **prose}.items()
           for p in BANNED_TICS if p.lower() in text.lower()]
    check("no virtue-label AI tic survives in the submitted prose", not tic,
          ", ".join(tic) if tic else f"{len(surfaces) + len(prose)} surfaces scanned")
    # The "What X is Y" cleft front-loads a claim for effect, and it recurred eight times
    # over the article and letters until this revision removed it by hand. A paragraph
    # heading that merely contains the word states no claim, so the pattern has to reach a
    # copula inside its own sentence before it counts; lowercase "what" is ordinary speech.
    def sentences(t: str):
        return re.split(r"(?<=[.!?:])\s+", t)
    cleft = [f"{name}: {s.strip()[:58]}" for name, text in {**surfaces, **prose}.items()
             for s in sentences(text)
             if re.match(r"What [^.]{0,58}?\s(?:is|are)\s", s.strip())]
    check("no wh-cleft opening survives in the submitted prose", not cleft,
          " | ".join(cleft) if cleft else f"{len(surfaces) + len(prose)} surfaces split "
          f"into sentences")
    return ran


def venue_title(key: str, spec: dict) -> str:
    """The title the package actually bears: the overlay's, or the canonical one."""
    if spec.get("overlay"):
        front = C.ROOT / spec["dir"] / "front.tex"
        return plain_title(read_text(front)) if front.exists() else ""
    root = C.MANUSCRIPT / "main.tex"
    return plain_title(read_text(root)) if root.exists() else ""


def _day(s: str) -> date:
    """A register date, so event windows are measured instead of asserted."""
    y, m, d = (int(x) for x in s.strip().split("-"))
    return date(y, m, d)


def _letter_facts() -> dict | None:
    """Every statistic the three cover letters share, re-derived from the artefacts.

    Computed once per run and handed to each venue's matching pass. Three letters
    describing one release have to be measured against one derivation: three independent
    readings of the same CSV is exactly how a letter ends up quoting a number the
    article no longer publishes, which is what happened to "one to fifteen thousandths"
    while the manuscript said eleven to fourteen. ``None`` when a source artefact is
    absent, so a missing file reports one failure rather than raising.
    """
    need = [C.RESULTS / "benchmark.csv", C.RESULTS / "random_null.json",
            C.DATA / "disaster_register.csv", C.RESULTS / "friedman.json",
            C.RESULTS / "tables" / "event_recall.csv",
            C.RESULTS / "drought_summary.json",
            C.RESULTS / "wb_climate_check.json",
            C.RESULTS / "spatial_stats.json",
            C.RESULTS / "tables" / "district_anomaly.csv"]
    if not all(p.exists() for p in need):
        return None
    bench = need[0]
    rows = column_values(bench, "detector")
    roc = dict(zip(rows, column_values(bench, "roc_auc")))
    pr = dict(zip(rows, column_values(bench, "pr_auc")))
    rec = dict(zip(rows, column_values(bench, "recall")))
    ae = ("LSTMAE", "TransformerAE")
    nonseq = [r for r in rows if r not in ae]

    rn = json.loads(read_text(need[1]))
    pooled, det = rn["pooled"], rn["detectors"]
    ratio = {d: float(det[d]["ratio_vs_null"]) for d in det if d in nonseq}
    above = [d for d, v in ratio.items() if v > 1.0]
    surv = sorted((d for d in above if float(det[d].get("bh_q", 1.0)) < 0.05),
                  key=lambda d: float(det[d]["f1"]) - pooled["mean"])
    exc = [float(det[d]["f1"]) - pooled["mean"] for d in surv]
    aer = sorted(float(det[d]["ratio_vs_null"]) for d in ae if d in det)

    reg = need[2]
    types = [t.strip().lower() for t in column_values(reg, "type")]
    win = [(_day(b) - _day(a)).days + 1 for a, b in
           zip(column_values(reg, "start"), column_values(reg, "end"))]
    drwin = [w for w, t in zip(win, types) if t == "drought"]
    unconfirmed = [l for l in read_text(reg).splitlines() if "reconstructed" in l]

    fr = json.loads(read_text(need[3]))
    er = column_values(need[4], "detected")
    hits = sum(1 for v in er if v in ("True", "1", "true"))
    dr = json.loads(read_text(need[5]))
    agwb = json.loads(read_text(need[6]))["agreement_vs_ours_spei6_mean"]
    sp = json.loads(read_text(need[7]))
    hot = (sp.get("hotspots") or [None])[0]
    gi = None
    for line in read_text(need[8]).splitlines()[1:]:
        cols = line.split(",")
        if cols[0] == hot:
            gi = float(cols[-2])
    best = max(float(rec[r]) for r in rows)
    return {
        "n_det": len(rows), "n_nonseq": len(nonseq),
        "roc": (min(float(roc[r]) for r in nonseq), max(float(roc[r]) for r in nonseq)),
        "pr": (min(float(pr[r]) for r in nonseq), max(float(pr[r]) for r in nonseq)),
        "base_rate": float(rn["base_rate"]), "pooled": pooled,
        "n_above": len(above), "ceiling": max(ratio.values()),
        "n_bh": len(surv), "exc": (exc[0], exc[-1]) if exc else None,
        "ae_ratio": (aer[0], aer[1]) if len(aer) == 2 else None,
        "miss": 100.0 * (1.0 - best), "cover": 100.0 * hits / len(er),
        "window": (int(median(win)), int(median(drwin))),
        "n_events": len(types), "types": Counter(types), "n_recon": len(unconfirmed),
        "friedman": (float(fr["friedman_chi2"]), fr["years"]),
        "drought": (int(dr["register_droughts_with_spei_le_minus1"]),
                    int(dr["register_droughts_checked"])),
        "bound": (dr.get("index_saturation") or {}).get("bound"),
        "wb": (float(agwb["pearson_r"]), float(agwb["pearson_p"])),
        "moran": (float(sp["moran_global_I"]), float(sp["moran_z"]),
                  float(sp["moran_p"])),
        "hotspot": (hot, gi),
    }


def _letter_checks(cl: str, lf: dict) -> None:
    """The artefact-derived claims a cover letter for this manuscript has to make.

    Run once per venue inside a ``labelled`` block against the facts of one release: all
    three letters describe the same results, so one copy of each pin binds all three, and
    a claim that is true of the artefacts is thereby required of every package.
    """
    lo, hi = lf["roc"]
    check("the letter's ROC-AUC span is the benchmark's",
          f"{lo:.3f}-{hi:.3f}" in cl, f"{lo:.3f}-{hi:.3f}")
    plo, phi = lf["pr"]
    check("the letter's PR-AUC span is the benchmark's",
          f"{plo:.3f}-{phi:.3f}" in cl, f"{plo:.3f}-{phi:.3f}")
    check("the letter quotes the current detector count",
          f"{lf['n_det']}-detector" in cl and f"the {lf['n_det']} comparisons" in cl,
          f"benchmark.csv holds {lf['n_det']} rows")
    pooled = lf["pooled"]
    # The precision quoted is the article's. main.tex prints the pooled null as 0.072
    # [0.064, 0.080]; a letter carrying four decimals is quoting a figure the reader
    # cannot find anywhere in the bundle it accompanies, so the pin binds the rounded
    # value and names the measured one in the detail line.
    check("the letter's random-null F1 and interval are the ones the article prints",
          f"{pooled['mean']:.3f}" in cl
          and f"{pooled['lo']:.3f}-{pooled['hi']:.3f}" in cl,
          f"{pooled['mean']:.4f} measured, printed as {pooled['mean']:.3f} "
          f"[{pooled['lo']:.3f}, {pooled['hi']:.3f}]")
    check("the letter's base rate is the measured one",
          f"{lf['base_rate']:.4f}" in cl, f"{lf['base_rate']:.4f}")

    # The negative result is the paper's main claim, so the letter has to state it in
    # the same measured terms as the article: how many clear the null, by how much at
    # most, how many survive multiplicity control, and to what order of magnitude.
    check("the letter's non-sequence excess count and ceiling are the null's",
          f"{num_word(lf['n_above'])} of the {num_word(lf['n_nonseq'])}" in cl
          and f"at most {lf['ceiling']:.2f}x" in cl,
          f"{lf['n_above']}/{lf['n_nonseq']} above 1.0, max {lf['ceiling']:.4f}x")
    check("the letter's BH survivor count is the null's",
          f"only {num_word(lf['n_bh'])} survive" in cl, f"{lf['n_bh']} of "
          f"{lf['n_nonseq']} non-sequence detectors at q < 0.05")
    if lf["exc"]:
        e0, e1 = lf["exc"]
        check("the letter's F1 excess range is the null's",
              f"{num_word(int(round(1000 * e0)))} to "
              f"{num_word(int(round(1000 * e1)))} thousandths" in cl,
              f"+{e0:.5f} to +{e1:.5f} over the null mean")
    if lf["ae_ratio"]:
        a0, a1 = lf["ae_ratio"]
        check("the letter's autoencoder lift is the null's ratio span",
              f"{a0:.2f}-{a1:.2f}x the null" in cl, f"{a0:.4f}-{a1:.4f}x")
    check("the letter's missed-day figure is the benchmark's best recall",
          f"missing more than {int(lf['miss'])}% of disaster days" in cl,
          f"best recall {100 - lf['miss']:.2f}%, so {lf['miss']:.2f}% missed")
    check("the letter's window-coverage percentage is the event table's",
          f"{lf['cover']:.1f}% of documented disaster windows touched at least once" in cl,
          f"{lf['cover']:.1f}% at the released event_recall.csv")
    med, dmed = lf["window"]
    check("the letter's registered window lengths are the register's",
          f"window spans {med} days" in cl and f"drought rows {dmed}" in cl,
          f"median {med} d, droughts {dmed} d over {lf['n_events']} events")

    chi2, years = lf["friedman"]
    check("the letter's Friedman statistic is the artefact's",
          f"{chi2:.2f}" in cl, f"{chi2:.2f}")
    check("the letter quotes the same number of test years as the artefact",
          f"{num_word(len(years))} years {years[0]}-{years[-1]}" in cl,
          f"friedman.json spans {len(years)} years")
    cnt = lf["types"]
    check("the letter's register size and composition are the file's",
          f"{lf['n_events']} documented climate disasters" in cl
          and f"({cnt['flood']} floods, {cnt['landslide']} landslides, "
          f"{cnt['drought']} droughts)" in cl,
          f"{lf['n_events']} events: "
          + ", ".join(f"{v} {k}" for k, v in sorted(cnt.items())))
    nu = lf["n_recon"]
    if nu:
        # Prose may carry the count as a digit or as a word, so both spellings pin it.
        check("the letter discloses the register rows still lacking a citation",
              any(f"{n} of its {lf['n_events']} rows" in cl
                  for n in (str(nu), num_word(nu))),
              f"{nu} reconstructed rows")
    else:
        # The disclosure had to change with the fact it described. The letter may
        # not keep advertising a citation gap that no longer exists, and it may
        # not swap that claim for an unverifiable "fully referenced" one either:
        # it has to name the file a reviewer would open.
        check("the letter no longer claims uncited register rows",
              "reconstructed" not in cl and "citable source" not in cl,
              "the placeholder disclosure is stale")
        check("the letter names where the register citations resolve",
              "register_provenance.json" in cl)

    d0, d1 = lf["drought"]
    check("the letter's drought corroboration count is the artefact's",
          f"{d0} of the {d1} documented" in cl, f"{d0}/{d1}")
    bound = lf["bound"]
    check("the letter discloses the index saturation bound",
          bound is not None and f"+-{bound:.2f}" in cl, f"bound {bound}")

    rwb, pwb = lf["wb"]
    check("the letter's World Bank cross-check is the artefact's",
          f"r = {rwb:.3f}, p = {pwb:.2f}" in cl, f"r={rwb}, p={pwb}")

    mi, mz, mp = lf["moran"]
    check("the letter's Moran's I and permutation p are the artefact's",
          f"I = {mi:.3f}" in cl and f"p = {mp:.3f}" in cl,
          f"I={mi:.3f}, z={mz:.2f}, p={mp}")
    hot, gi = lf["hotspot"]
    check("the letter's Getis-Ord hotspot z-score is the artefact's",
          hot is not None and gi is not None
          and f"{hot} (z = {gi:.2f}" in cl,
          f"{hot}: z={gi:.4f}" if gi is not None else "no hotspot district")
    supp_p = C.MANUSCRIPT / SUPP_NAME
    if supp_p.exists():
        # A supplement the submission never mentions is a supplement nobody is sent
        # to open: the letter has to name the file the editor is asked to upload.
        check("the letter names the supplementary that ships with the paper",
              SUPP_NAME in cl and "supplementary" in cl.lower(),
              f"{SUPP_NAME} declared in COVER_LETTER.md")


# --------------------------------------------------------------------------- #
# The three venue packages. ``manuscript/`` is the only manuscript anyone edits: the
# EMS and IJDRR bundles are generated from it, so what has to be verified is the
# generation. Three things can go wrong there and each has its own pin -- a bundle that
# lost or gained prose on the way through the composer, a bundle that ignores a limit its
# journal states, and an archive a submission would upload that no longer matches the
# tree it was packed from.

REG_FIELDS = ("journal", "journal_plain", "running_title", "dir", "zip", "bib_style",
              "cite_mode", "abstract_max", "keywords_max", "highlights",
              "graphical_abstract", "length_guideline", "data_policy")

# EMS asks for "as much of the following information as possible: name of software or
# dataset, developer and contact information, year first available, hardware required,
# software required, availability and cost"; plus, for software, program language and
# program size, and for data, form of repository, size of archive and access form. The
# section has to answer all eleven, and "'Contact the author' is not acceptable".
AVAIL_FIELDS = ("name", "developer", "year first available", "hardware required",
                "software required", "availability and cost", "program language",
                "program size", "form of repository", "size of archive", "access form")


def _braced(text: str, cmd: str) -> str:
    """The literal ``\\cmd{...}`` region of a source string, braces counted, "" if absent.

    Used to name the lines the composer may replace wholesale. A substring search for a
    closing brace would stop at ``\\and`` inside a title, so the braces are counted.
    """
    i = text.find(cmd + "{")
    if i < 0:
        return ""
    depth, j = 0, i + len(cmd)
    while j < len(text):
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                return text[i:j + 1]
        j += 1
    return ""


def _env(text: str, name: str) -> str:
    """The literal ``\\begin{name}...\\end{name}`` region of a source string."""
    m = re.search(rf"\\begin\{{{name}\}}.*?\\end\{{{name}\}}", text, re.S)
    return m.group(0) if m else ""


def _doc_lines(text: str) -> set[str]:
    """Substantive source lines: long enough to be content, and not a comment.

    The composer rewrites the leading ``%%`` block and the short front-matter lines, so
    both are out of scope here. What is left is the prose and display math a generated
    bundle has no licence to alter, which is what the insertion audit compares.
    """
    return {l for l in text.splitlines()
            if len(l.strip()) > 40 and not l.lstrip().startswith("%%")}


def _png_size(path: Path) -> tuple[int, int]:
    """(width, height) in pixels from a PNG's IHDR, without an imaging library."""
    b = path.read_bytes()[:24]
    return struct.unpack(">II", b[16:24]) if b[:8] == b"\x89PNG\r\n\x1a\n" else (0, 0)


def _release_inventory() -> dict | None:
    """What the release contains, measured from the tree rather than from prose.

    The EMS availability section states module counts, line counts, a pinned-package
    count and the size of the bulk data a full run fetches. Every one of those is
    re-measured here so the section cannot drift away from the repository it describes.
    """
    src = sorted((C.ROOT / "src").glob("*.py"))
    dash = sorted((C.ROOT / "dashboard").glob("*.py"))
    drv, req = C.ROOT / "run_all.py", C.ROOT / "requirements.txt"
    if not (src and dash and drv.exists() and req.exists()):
        return None

    def lines(paths: list[Path]) -> int:
        return sum(len(read_text(p).splitlines()) for p in paths)

    pkgs = [l for l in read_text(req).splitlines()
            if l.strip() and not l.lstrip().startswith("#")]
    inv = {"src_modules": len(src), "src_lines": lines(src),
           "dash_modules": len(dash), "dash_lines": lines(dash),
           "drv_lines": lines([drv]), "pkgs": len(pkgs),
           "all_modules": len(src) + len(dash) + 1,
           "all_lines": lines(src) + lines(dash) + lines([drv])}
    if C.DATA.exists():
        data = [p for p in C.DATA.rglob("*") if p.is_file()]
        inv["data_files"] = len(data)
        inv["data_mb"] = sum(p.stat().st_size for p in data) / 1e6
    return inv


def _bundle_members(B, key: str, spec: dict) -> list[tuple[Path, str]]:
    """The archive contents the registry implies, derived as the packer derives them."""
    root = B.BUILD / key if spec.get("overlay") else C.MANUSCRIPT
    roots = [p for p in (root / "main.tex", root / "supplementary.tex") if p.exists()]
    tex = "\n".join(read_text(p) for p in roots)
    pairs = [(p, p.name) for p in roots]
    for bib in re.findall(r"\\bibliography\{([^}]*)\}", tex):
        for name in [b.strip() for b in bib.split(",") if b.strip()]:
            pairs.append((C.MANUSCRIPT / f"{name}.bib", f"{name}.bib"))
    for rel in sorted(set(re.findall(
            r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", tex))):
        rel = rel.replace("\\", "/")
        pairs.append((C.MANUSCRIPT / rel, rel))
    for rel in spec.get("extra_files", []):
        pairs.append((C.ROOT / rel, Path(rel).name))
    seen: dict[str, Path] = {}
    for p, arc in pairs:
        seen.setdefault(arc, p)
    return list({arc: (p, arc) for arc, p in seen.items()}.values())


def _archive_checks(B, key: str, spec: dict) -> None:
    """The zip a submission would upload is the bundle as it now stands."""
    import zipfile
    import zlib
    zp = C.ROOT / spec["zip"]
    if not zp.exists():
        check("the submission archive exists", False, f"{spec['zip']} not built")
        return
    with zipfile.ZipFile(zp) as z:
        check("the archive opens without a corrupt member", z.testzip() is None, zp.name)
        info = {i.filename: i for i in z.infolist()}
    pairs = _bundle_members(B, key, spec)
    absent = sorted(arc for _, arc in pairs if arc not in info)
    stale, unread = [], []
    for p, arc in pairs:
        if arc not in info or not p.exists():
            continue
        try:
            if info[arc].CRC != zlib.crc32(p.read_bytes()):
                stale.append(arc)
        except OSError as e:
            unread.append(f"{arc}: {e}")
    extra = sorted(set(info) - {arc for _, arc in pairs})
    check("the archive holds exactly the files this bundle declares",
          not absent and not extra, f"{len(info)} members"
          + (f"; absent: {', '.join(absent)}" if absent else "")
          + (f"; not declared: {', '.join(extra)}" if extra else ""))
    check("no member of the archive is stale against its source",
          not stale and not unread, "; ".join(stale + unread)
          if (stale or unread) else f"{len(pairs)} CRCs recomputed")


def _graphical_abstract(spec: dict) -> None:
    """EMS requires a graphical abstract at submission, with stated pixel and legibility
    rules; the generator enforces its own layout, so this verifies the delivered file."""
    minpx = int(spec.get("graphical_abstract_min_px", 1328))
    p1, p2 = (C.FIGURES / "graphical_abstract.png",
              C.MANUSCRIPT / "figures" / "graphical_abstract.png")
    if not (p1.exists() and p2.exists()):
        check("the required graphical abstract exists in both figure folders", False,
              f"{p1.exists()}, {p2.exists()}")
        return
    w, h = _png_size(p1)
    dpi = png_dpi(p1) or (0, 0)
    check("the graphical abstract is at least "
          f"{minpx} px wide with the longest side horizontal",
          w >= minpx and w > h, f"{w}x{h} px")
    check("the graphical abstract is delivered at the submission dpi",
          min(dpi) >= C.FIG_DPI, f"{dpi} dpi")
    check("the graphical abstract the pipeline drew is the one bundled",
          p1.read_bytes() == p2.read_bytes(), f"{p1.stat().st_size:,} bytes")
    # "readable at a width of 13 cm": an editor shrinks the canvas to 13 cm, so every
    # type size on it loses the same factor. Below three quarters of the drawn size the
    # 9 pt panel text drops under 7 pt, which is the point the generator's own layout
    # check refuses to write past, so the delivered file has to agree with it.
    shrink = 13.0 / (w / min(dpi) * 2.54) if min(dpi) else 0.0
    check("the graphical abstract stays legible when scaled to 13 cm",
          0.75 <= shrink <= 1.0, f"scale {shrink:.3f}, "
          f"{w / min(dpi) * 2.54:.1f} cm wide as drawn")


def _availability_checks(block: str, region: str) -> None:
    """The EMS software/data field run, against the guide's list and the tree."""
    # Comments are stripped first. The hook's own header quotes the guide's word list,
    # so a field label searched for in the raw source would be answered by the sentence
    # that merely names the requirement. Only what the editor reads can satisfy a field.
    rendered = re.sub(r"(?<!\\)%[^\n]*", "", block)
    flat = " ".join(rendered.split())
    low = flat.lower()
    check("the availability heading this journal asks for replaced the canonical one",
          region in flat and "Data and code availability" not in low, region)
    missing = [f for f in AVAIL_FIELDS if f not in low]
    check("the availability section answers every field the guide lists",
          not missing, ", ".join(missing) or f"{len(AVAIL_FIELDS)} fields present")
    check("no availability field is answered as 'contact the author'",
          "contact the author" not in low, "the guide forbids it for software and data")
    inv = _release_inventory()
    if not inv:
        check("the release inventory is measurable", False, "src/, dashboard/ or "
              "requirements.txt absent")
        return
    want = [
        f"{inv['all_modules']} modules and about "
        f"{round(inv['all_lines'], -2):,.0f} lines",
        # "the analysis pipeline" was the original wording, and it went stale in sense as
        # well as in number: src/ now also holds the release gate and the venue composer,
        # so the field has to describe what a reviewer finds there.
        f"of which {inv['src_modules']} modules and {inv['src_lines']:,} lines "
        f"form the pipeline and its release gate",
        f"{num_word(inv['dash_modules'])} modules and {inv['dash_lines']:,} lines "
        f"are the dashboard",
        f"and {inv['drv_lines']} lines are the",
        f"the {inv['pkgs']} packages pinned in",
    ]
    gone = [w for w in want if w not in flat]
    check("the program size the availability states is the repository's",
          not gone, " | ".join(gone) if gone else
          f"{inv['all_modules']} modules, {inv['all_lines']:,} lines, "
          f"{inv['pkgs']} pinned packages")
    if "data_files" in inv:
        check("the bulk-data size the availability states is the tree's",
              f"about {round(inv['data_mb'], -1):.0f} MB across "
              f"{inv['data_files']} files" in flat,
              f"{inv['data_files']} files, {inv['data_mb']:.1f} MB under data/")
    stated = re.search(r"deposited release is ([\d.]+) MB", flat)
    readme = C.ROOT / "README.md"
    rec = (re.search(r"open access, ([\d.]+) MB", read_text(readme))
           if readme.exists() else None)
    check("the archive size quoted for the deposit is the size the README records",
          bool(stated) and bool(rec) and stated.group(1) == rec.group(1),
          f"availability {stated.group(1) if stated else None}, "
          f"README {rec.group(1) if rec else None}")
    # The section tells a reviewer that no GPU is needed. That is a claim about the code,
    # and a torch.device line added later would make it false in print.
    code = "\n".join(read_text(p) for p in
                     sorted((C.ROOT / "src").glob("*.py"))
                     + sorted((C.ROOT / "dashboard").glob("*.py"))
                     + [C.ROOT / "run_all.py"])
    hits = sorted({m.group(0) for m in re.finditer(
        r"torch\.cuda|cuda[:]|set_device\(|\bdevice\s*=(?!=)", code)})
    # The character class in the pattern above is deliberate: this file is part of the code
    # being scanned, and a pattern that matched its own definition would report a device
    # call that exists only in the gate.
    check("the released code contains no CUDA or device-selection call, "
          "as the availability states", not hits, ", ".join(hits) or "CPU-only confirmed")


class VenueContract(Exception):
    """Raised when a registry entry is incomplete.

    Every venue pin reads its rule from ``venues/venues.json`` rather than hardcoding a
    number, so that a journal that changes its limit can be corrected in one place. The
    cost is that a missing key is not a wrong answer but no answer: the downstream pins
    would raise on the way to checking something they can no longer check. Truncating the
    audit is therefore reported as its own failure, so a shortened run can never be read
    as a clean one.
    """


def _numbers(text: str) -> set:
    """Every numeric claim in a string, thousands separators folded away.

    ``151,369`` and ``151{,}369`` have to compare equal, so the separator is removed from
    both sides before the sets meet.
    """
    return {m.group(0).replace(",", "").rstrip(".")
            for m in re.finditer(r"\d[\d,]*(?:\.\d+)?", text)}


def _prose_coherence(spec: dict, main: str, supp: str) -> None:
    """Every number the letter or the highlights quote is a number this bundle prints.

    ``_letter_checks`` binds the headline statistics to the artefacts, which is not the
    same claim: a letter can quote a value that is measured and still absent from the
    manuscript it introduces. That is exactly how all three letters came to print the
    pooled null as 0.0716 while the article rounds it to 0.072, and an editor who
    compares the two sees a different result in each. The bundle is rendered before it is
    mined, so a figure that survives only inside a LaTeX comment does not count as
    published.
    """
    body = re.sub(r"(?<!\\)%[^\n]*", " ", main + "\n" + supp)
    published = _numbers(body.replace("{,}", "").replace("\\,", ""))
    for kind in ("letter", "highlights"):
        rel = spec.get("docs", {}).get(kind)
        p = C.ROOT / rel if rel else None
        if not (p and p.exists()):
            continue
        txt = read_text(p)
        if kind == "highlights":
            # The note under the bullets states the journal's own character limit, which
            # is a rule about the file rather than a finding the article has to print.
            txt = "\n".join(l for l in txt.splitlines() if l.startswith("- "))
        quoted = _numbers(txt)
        orphan = sorted((q for q in quoted if q not in published), key=float)
        check(f"no {kind}{' file' if kind != 'letter' else ''} quotes a number "
              f"this bundle does not print", bool(quoted) and not orphan,
              f"{len(quoted)} numeric claims traced into {rel}"
              + (f"; absent: {', '.join(orphan)}" if orphan else ""))


def _checklist_checks(spec: dict) -> None:
    """The pre-submission checklist restates measured numbers in prose an author works
    from. Those numbers were true when the file was written; this binds them to the tree
    at the moment of submission, which is the only moment that matters."""
    p = C.ROOT / spec["docs"]["checklist"]
    if not p.exists():
        check("the pre-submission checklist exists", False,
              str(p.relative_to(C.ROOT)))
        return
    txt = re.sub(r"\s+", " ", read_text(p))
    check("the checklist names the archive this venue actually builds",
          spec["zip"] in txt, spec["zip"])
    check("the checklist names the bibliography style the bundle carries",
          f"\\bibliographystyle{{{spec['bib_style']}}}" in read_text(p)
          or spec["bib_style"] in txt, spec["bib_style"])
    hl = C.ROOT / spec["docs"]["highlights"]
    if hl.exists():
        nb = len([l for l in read_text(hl).splitlines() if l.startswith("- ")])
        # Only the table's own phrasing is bound: the guide-quote lines say "3 to 5
        # bullets", which is a rule rather than a claim about this file.
        said = [int(a) for a in re.findall(r"(\d) bullets, each within \d+ characters", txt)]
        wrong = [f"{a} stated" for a in said if a != nb]
        check("the bullet count the checklist states is the highlights file's",
              bool(said) and not wrong, f"{nb} actual"
              + ("; " + ", ".join(wrong) if wrong else ""))
    # Two of the three checklists tell the author what the gate's ratchet is. That number
    # lives in this file, so the checklist has to agree with this file rather than with the
    # day the checklist was written. A package whose guide states no length ceiling may
    # leave the budget out entirely, which is recorded as a pass so that all three
    # packages report the same number of checks.
    caps = [next(g for g in m.groups() if g) for m in re.finditer(
        r"(?i)word budget(?: pin in the gate)? at (\d[\d,]{3,})"
        r"|(\d[\d,]{3,})[- ]word budget", txt)]
    wrong = [c for c in caps if int(c.replace(",", "")) != BODY_WORD_BUDGET]
    check("the word budget the checklist states is the gate's", not wrong,
          (f"states {', '.join(caps)}" if caps else "no budget stated in this checklist")
          + f", gate {BODY_WORD_BUDGET:,}")

    ga = C.FIGURES / "graphical_abstract.png"
    if spec.get("graphical_abstract") and ga.exists():
        w, h = _png_size(ga)
        dpi = min(png_dpi(ga) or (0, 0))
        said = re.findall(r"(\d{3,5}) x (\d{3,5}) px at (\d{3}) dpi", txt)
        wrong = [f"{a}x{b} at {d}" for a, b, d in said
                 if (int(a), int(b)) != (w, h) or int(d) != dpi]
        check("the graphical abstract size the checklist states is the file's",
              bool(said) and not wrong, f"{w} x {h} px at {dpi} dpi"
              + (f"; stated {', '.join(wrong)}" if wrong else ""))


def _venue_checks(B, key: str, spec: dict, composed: dict, can: dict) -> None:
    """One package, against the source it was cut from and the rules it claims."""
    overlay = bool(spec.get("overlay"))
    docs = composed[key] if overlay else can
    main, supp = docs["main"], docs["supplementary"]

    lack = [f for f in REG_FIELDS if f not in spec]
    lack += [f"docs/{d}" for d in ("letter", "highlights", "checklist")
             if d not in spec.get("docs", {})]
    check("the registry states this venue's limits, documents and policy", not lack,
          ", ".join(lack) or f"{len(REG_FIELDS) + 3} fields present")
    if [f for f in REG_FIELDS if f not in spec]:
        raise VenueContract(", ".join(sorted(set(f for f in REG_FIELDS if f not in spec))))
    gone = [f"{d}: {v}" for d, v in spec.get("docs", {}).items()
            if not (C.ROOT / v).exists()]
    check("the submission documents this venue names are on disk", not gone,
          "; ".join(gone) or ", ".join(sorted(spec.get("docs", {}))))

    jm = re.search(r"\\journal\{([^{}]*)\}", main)
    sj = re.findall(r"\\journal\{([^{}]*)\}", supp)
    check("both roots name this journal, and neither line is blank",
          bool(jm) and jm.group(1).strip() == spec["journal"]
          and sj == [spec["journal"]],
          f"main {jm.group(1) if jm else '<none>'!r}, supp {sj}")
    if overlay:
        front_p = C.ROOT / spec["dir"] / "front.tex"
        want = plain_title(read_text(front_p)) if front_p.exists() else ""
        check("the venue's own title replaced the canonical one in both roots",
              bool(want) and plain_title(main) == want
              and plain_title(can["main"]) != want
              and plain_title(supp).startswith("Supplementary Material for"),
              plain_title(main)[:56])
    else:
        check("the canonical bundle is the manuscript, title included",
              plain_title(main) == plain_title(can["main"]), plain_title(main)[:56])

    st = B.front_stats(main, spec)
    check("the abstract is inside this journal's word limit",
          0 < st["abstract_words"] <= st["abstract_max"],
          f"{st['abstract_words']} words, {st['abstract_max']} allowed")
    check("the keyword list is inside this journal's range",
          1 <= st["keywords"] <= st["keywords_max"],
          f"{st['keywords']} keywords, {st['keywords_max']} allowed")

    # The abstract is the only part most readers of the table of contents will see, so
    # every figure in it has to be a figure the article itself prints.
    ab = _env(main, "abstract")
    body = main + "\n" + supp
    tokens = sorted({t for t in re.findall(r"\d+(?:\.\d+)?", ab)}, key=float)
    unpublished = [t for t in tokens
                   if not re.search(rf"(?<![\d.]){re.escape(t)}(?![\d.])", body)]
    check("the abstract quotes no number the article does not publish",
          bool(tokens) and not unpublished,
          f"{len(tokens)} numeric claims traced into the text"
          + (f"; absent: {', '.join(unpublished)}" if unpublished else ""))

    style = re.search(r"\\bibliographystyle\{([^{}]*)\}", main)
    ncite = len(re.findall(r"\\cite[a-z]*\{", main))
    check("citations are present and the style is the one the registry declares",
          ncite > 0 and bool(style) and style.group(1) == spec["bib_style"],
          f"{ncite} citations, {style.group(1) if style else '<none>'}")
    if spec["cite_mode"] == "num":
        left = sorted({m.group(0) for m in re.finditer(r"\\cite[a-zA-Z]+\{", main)})
        check("no author-date macro survived the numbered citation mapping",
              not left, ", ".join(left) or "only \\cite{} remains")
    else:
        bare = len(re.findall(r"\\cite\{", main))
        check("every citation in the author-date bundle carries its macro",
              bare == 0, f"{bare} bare \\cite")

    bad = [f"{n}:{i + 1}" for n, src in (("main", main), ("supp", supp))
           for i, l in enumerate(src.splitlines())
           if any(ch in l for ch in ("\u2014", "\u2013", "\u2212", "\u00a0"))]
    check("no unicode dash or nbsp reached the composed roots", not bad,
          ", ".join(bad[:6]))

    dang = []
    for n, src in (("main", main), ("supplementary", supp)):
        labels = set(re.findall(r"\\label\{([^}]+)\}", src))
        refs = set(re.findall(r"\\(?:ref|eqref|Cref|cref|autoref)\{([^}]+)\}", src))
        dang += [f"{n}:{r}" for r in sorted(refs - labels)]
    check("every cross-reference resolves inside its own composed root", not dang,
          ", ".join(dang) or "two independent roots")

    bib_p = C.MANUSCRIPT / "references.bib"
    keys = set(re.findall(r"@\w+\{([^,\s]+),", read_text(bib_p))) if bib_p.exists() else set()
    cited = {c.strip() for grp in re.findall(
        r"\\cite[a-zA-Z]*(?:\[[^\]]*\])?\{([^}]+)\}", main + supp) for c in grp.split(",")}
    check("every citation this bundle makes resolves in the .bib that ships with it",
          bool(cited) and cited <= keys,
          f"{len(cited)} keys cited, {len(keys)} in the bib"
          + (f"; unknown: {', '.join(sorted(cited - keys))}" if cited - keys else ""))

    # The checklist is a deliverable of all three packages, canonical included, so it is
    # bound here rather than inside the overlay-only part of this function.
    _checklist_checks(spec)
    _prose_coherence(spec, main, supp)

    if not overlay:
        _archive_checks(B, key, spec)
        if spec.get("graphical_abstract") == "required":
            _graphical_abstract(spec)
        return

    def norm(text: str, doc: str) -> str:
        """The registry's declared transforms, applied to a whole document.

        The audit compares the bundle with the source *after* the substitution the
        composer is allowed to make, so a line the venue owns cannot be reported as
        unauthorised simply because the citation macro or a section heading changed.
        """
        for old, new in spec.get("renames", {}).items():
            text = text.replace(old, new, 1)
        text = B.cite_map(text, spec["cite_mode"], f"gate:{key}/{doc}")
        return re.sub(r"\\bibliographystyle\{[^}]*\}",
                      r"\\bibliographystyle{" + spec["bib_style"] + "}", text)

    allow: set[str] = set()
    for p in sorted((C.ROOT / spec["dir"]).glob("*.tex")):
        allow |= _doc_lines(norm(read_text(p), "overlay"))
    supp_title = plain_title(read_text(C.ROOT / spec["dir"] / "front.tex"))
    for doc, base in (("main", can["main"]), ("supplementary", can["supplementary"])):
        if doc == "supplementary":
            # The composer builds the supplement's title from the venue title, so this one
            # added line is registry-owned rather than file-owned. It is spelled out here,
            # and asserted verbatim by the title pin above.
            allow.add(r"\title{Supplementary Material for ``"
                      + supp_title + r"''}")
        got = norm(base, doc)
        drop = set(_braced(base, r"\journal").splitlines())
        drop |= set(_braced(base, r"\title").splitlines())
        drop |= set(_braced(got, r"\title").splitlines())
        if doc == "main":
            for env in ("abstract", "keyword"):
                drop |= set(_env(base, env).splitlines())
                drop |= set(_env(got, env).splitlines())
        kept = _doc_lines(got) - drop
        comp = _doc_lines(docs[doc])
        lost, added = sorted(kept - comp), sorted(comp - kept - allow)
        check(f"{doc}.tex lost nothing on the way into the bundle", not lost,
              " | ".join(l[:90] for l in lost[:3]) if lost else f"{len(kept)} lines")
        check(f"{doc}.tex gained nothing that venues/{key} does not own", not added,
              " | ".join(l[:90] for l in added[:3]) if added
              else f"{len(allow)} overlay lines")

    for hook in spec.get("insert_before", []):
        body = norm(read_text(C.ROOT / hook["file"]).rstrip(), "hook")
        doc = hook.get("in", "main")
        target = docs[doc]
        i, j = target.find(body), target.find(hook["anchor"])
        begin, bib = target.find(r"\begin{document}"), target.find(r"\bibliography{")
        check(f"{Path(hook['file']).name} is inserted once, ahead of its anchor and "
              f"inside the document body",
              i >= 0 and target.count(body) == 1 and j > i
              and 0 <= begin < i and (bib < 0 or i < bib),
              f"{doc}.tex: section at {i}, anchor at {j}, body {begin}-{bib}")

    urls = set(re.findall(r"\\url\{([^}]+)\}", can["main"]))
    lost_urls = sorted(u for u in urls if u not in main)
    check("every repository link the availability section carries survived the bundle",
          bool(urls) and not lost_urls, ", ".join(lost_urls) if lost_urls
          else f"{len(urls)} links")

    d = B.BUILD / key
    for name, doc in (("main.tex", "main"), ("supplementary.tex", "supplementary")):
        p = d / name
        check(f"build/venues/{key}/{name} is the composed text, not a hand edit",
              p.exists() and read_text(p) == docs[doc],
              f"{p.stat().st_size:,} bytes on disk" if p.exists() else "absent")

    region = spec.get("availability_section")
    if region:
        i = main.find(f"\\section*{{{region}}}")
        # The next heading at a line start, not the next occurrence of the string: the
        # venue hook's own leading comments quote ``\section*{Supplementary Material}``,
        # and a plain search there truncates the section before its field run.
        nxt = re.search(r"^\\section", main[i + 10:], re.M) if i >= 0 else None
        block = main[i:i + nxt.start() + 10] if (i >= 0 and nxt) else main[i:]
        _availability_checks(block, region)

    if spec.get("graphical_abstract") == "required":
        _graphical_abstract(spec)
    _archive_checks(B, key, spec)


def check_venues() -> bool:
    """Verify all three submission packages, in memory and on disk."""
    reg = venue_registry()
    if not reg:
        print("SKIP    venue packages (venues/venues.json absent)")
        return False
    try:
        import build_venues as B
    except ImportError as e:
        check("the venue composer is importable", False, repr(e))
        return False
    if not (C.MANUSCRIPT / "main.tex").exists():
        print("SKIP    venue packages (manuscript/ absent)")
        return False
    can = {d: read_text(C.MANUSCRIPT / f"{d}.tex")
           for d in ("main", "supplementary") if (C.MANUSCRIPT / f"{d}.tex").exists()}
    try:
        composed = B.compose_all(reg)
    except SystemExit as e:
        check("every overlay venue composes from the canonical source", False, str(e))
        return False
    check("every overlay venue composes from the canonical source",
          all(k in composed for k, v in reg["venues"].items() if v.get("overlay")),
          ", ".join(sorted(composed)))
    for key, spec in reg["venues"].items():
        with labelled(spec.get("journal_plain") or key):
            try:
                _venue_checks(B, key, spec, composed, can)
            except VenueContract as e:
                check("the audit of this package ran to completion", False,
                      f"truncated, registry lacks: {e}")
    return True


def check_readme_claims() -> None:
    """The two README files are the first prose a reader meets, and they were the
    last surface still quoting the pre-rebenchmark null: F1 = 0.069 [0.059, 0.079]
    at a 0.1115 base rate, "six of the 24" BH survivors under a 1.22x ceiling, a
    0.491-0.532 ROC span and 68.8% coverage. The manuscript and the cover letter
    had all been re-derived; the front pages had not. Everything here is recomputed
    from ``benchmark.csv`` and ``random_null.json`` on each run.
    """
    bench = C.RESULTS / "benchmark.csv"
    null_p = C.RESULTS / "random_null.json"
    if not (bench.exists() and null_p.exists()):
        check("the README benchmark claims are checkable", False,
              "results/benchmark.csv or results/random_null.json absent")
        return

    def canon(s: str) -> str:
        return re.sub(r"\s+", " ", s.replace("\u2013", "-").replace("\u2014", "-")
                      .replace("\u00d7", "x").replace("\u2264", "<="))

    rows = column_values(bench, "detector")
    roc = dict(zip(rows, column_values(bench, "roc_auc")))
    pr = dict(zip(rows, column_values(bench, "pr_auc")))
    f1 = dict(zip(rows, column_values(bench, "f1")))
    nonseq = [r for r in rows if r not in ("LSTMAE", "TransformerAE")]
    lo = min(float(roc[r]) for r in nonseq)
    hi = max(float(roc[r]) for r in nonseq)
    plo = min(float(pr[r]) for r in nonseq)
    phi = max(float(pr[r]) for r in nonseq)
    best = max(nonseq, key=lambda r: float(f1[r]))
    rn = json.loads(read_text(null_p))
    pooled, br, det = rn["pooled"], rn["base_rate"], rn["detectors"]
    surv = [d for d, v in det.items()
            if d not in ("LSTMAE", "TransformerAE") and float(v.get("bh_q", 1.0)) < 0.05]
    mx = max(float(det[d]["ratio_vs_null"]) for d in surv)
    seq_roc = sorted(round(float(roc[d]), 3) for d in ("LSTMAE", "TransformerAE")
                     if d in roc)
    er = column_values(C.RESULTS / "tables" / "event_recall.csv", "detected")
    cover = 100.0 * sum(1 for v in er if v in ("True", "1", "true")) / max(len(er), 1)

    files = {"README.md": C.ROOT / "README.md",
             "dashboard/README.md": C.ROOT / "dashboard" / "README.md"}
    texts = {n: canon(read_text(p)) for n, p in files.items() if p.exists()}
    check("both README files are present to be checked",
          len(texts) == len(files), ", ".join(sorted(set(files) - set(texts))))

    common = (f"{pooled['mean']:.4f}", f"{pooled['lo']:.3f}", f"{pooled['hi']:.3f}",
              f"{br:.4f}", f"{num_word(len(surv))} of the {len(nonseq)}",
              f"at most {mx:.2f}x")
    for name, txt in sorted(texts.items()):
        gone = [s for s in common if s not in txt]
        check(f"{name} states the measured null reference and BH tally", not gone,
              "missing: " + " | ".join(gone) if gone
              else f"{len(common)} values matched against the artefacts")

    front = texts.get("README.md", "")
    headline = (f"{len(rows)}-detector", f"{lo:.3f}-{hi:.3f}", f"{plo:.3f}-{phi:.3f}",
                f"{float(f1[best]):.3f}", f"{seq_roc[0]:.3f}-{seq_roc[1]:.3f}",
                f"{cover:.1f}%")
    absent = [s for s in headline if s not in front]
    check("the front README's benchmark spans are the artefact's", not absent,
          "missing: " + " | ".join(absent) if absent
          else f"best of {len(nonseq)} non-sequence = {best} at {float(f1[best]):.3f}")

    def squash(s: str) -> str:
        return re.sub(r"[^a-z0-9]", "", s.lower())
    unnamed = [d for d in surv if squash(d) not in squash(front)]
    check("the front README names the survivors the null artefact leaves",
          bool(surv) and not unnamed,
          ", ".join(surv) + (" | unnamed: " + ", ".join(unnamed) if unnamed else ""))

    retired = ("0.1115", "0.069", "0.059", "1.22", "six of the 24",
               "six of the twenty-four", "68.8", "0.532", "0.519", "q = 0.57")
    found = [f"{n}: {s}" for n, txt in sorted(texts.items()) for s in retired
             if s in txt]
    check("no retired benchmark literal survives in the READMEs", not found,
          "; ".join(found))


def check_dashboard() -> bool:
    """Render every tab in-process and require a clean run. Returns False if
    the optional web stack is not installed."""
    for vend in (C.ROOT / "._webpkgs",):
        if vend.exists() and str(vend) not in sys.path:
            sys.path.insert(0, str(vend))
    # An ambient ~/.streamlit/config.toml with logger.level="debug" otherwise
    # buries this report in cache traces, so DEBUG records are suppressed for the
    # duration of the render and restored immediately afterwards.
    try:
        from streamlit.testing.v1 import AppTest
    except Exception:
        print("SKIP    dashboard (streamlit not importable)")
        return False
    import logging
    logging.disable(logging.DEBUG)
    try:
        at = AppTest.from_file(str(C.ROOT / "dashboard" / "app.py"),
                               default_timeout=300)
        at.run()
    finally:
        logging.disable(logging.NOTSET)
    check("dashboard renders every tab without an exception",
          not at.exception and not at.error,
          "; ".join(str(e.value)[:200] for e in at.exception) if at.exception else
          f"{len(at.tabs)} tabs, {len(at.metric)} metrics")
    labels = [getattr(t, "label", "") for t in at.tabs]
    check("dashboard exposes the fourteen panels the paper describes",
          len(labels) == 14, ", ".join(labels))
    texts = "\n".join(str(getattr(m, "value", "")) for m in at.info)
    texts += "\n".join(str(getattr(c, "value", "")) for c in at.caption)
    texts += "\n".join(str(getattr(w, "value", "")) for w in at.warning)
    check("no tab reports a missing artefact",
          "missing. Run" not in texts and "not built yet" not in texts)

    # The rendered page must say what the artefacts say.  ``app.py`` used to
    # carry hand-typed counts ("24 detectors", "chi2(23)", "five ... 1.22x")
    # that a re-run silently invalidated, so the numbers on screen are compared
    # with the files, and the stale literals are refused outright.
    src = read_text(C.ROOT / "dashboard" / "app.py")
    body = "\n".join(l for l in src.splitlines()
                     if not l.lstrip().startswith("#"))
    bench_n = len(column_values(C.RESULTS / "benchmark.csv", "detector"))
    stale = [s for s in (f"{bench_n} detectors", f"{bench_n}-detector",
                         "\u03c7\u00b2(23)", "Full 24-row", "five cross-sectional",
                         "1.22")
             if s in body]
    check("no stale hand-typed count survives in the dashboard prose",
          not stale, ", ".join(stale))
    check("dashboard takes the detector count from the artefact",
          "N_DET = len(_BENCH0)" in body and "{N_DET} detectors" in body
          and "{len(bench)} detectors" in body,
          f"benchmark.csv holds {bench_n} rows")
    # The impacts tab used to print -4.75 as "the deepest century month", which
    # is the clip bound of the SPEI/SPI transform rather than a severity.  The
    # bound and the at-bound counts now come from the summary, and the tab has to
    # say so, otherwise a saturated value reads as a physical record on screen.
    dr_sat = json.loads((C.RESULTS / "drought_summary.json").read_text(
        encoding="utf-8")).get("index_saturation") or {}
    check("dashboard reads the saturation bound from the drought summary",
          '"index_saturation"' in body and "clip bound of" in body,
          f"bound {dr_sat.get('bound')}, "
          f"{(dr_sat.get('meteostat') or {}).get('SPI12', {}).get('at_bound')} "
          "century SPI12 cells at bound")
    for need in ("wb_climate_check.json", "wb_spei_compare.csv",
                 "wb_precip_compare.csv", "nowcast_interval.csv",
                 "prediction_intervals", "fig_wb_check.png",
                 "fig_intervals.png"):
        check(f"dashboard renders the {need} artefact", need in body)
    check("dashboard renders the conformal verdict and the World Bank finding",
          "Verdict as written by the pipeline" in texts
          and "does not validate the index" in texts)
    return True


def check_readme_count(full_run: bool) -> None:
    """The README's stated gate size must be the size of the run making the claim.

    Gate counts rot in prose faster than any other number here: this repository
    has carried "22/22", "61/61" and "95 checks" in three documents at once, each
    correct when written. Asserting the figure against the tally of this very run
    turns the README into a claim that fails the build when it goes stale, rather
    than a sentence nobody re-reads.
    """
    if not full_run:
        # A partial run -- no Streamlit, --skip-dashboard, or a clone without the
        # untracked submission documents -- is not the release state the README
        # describes, so its tally proves nothing about the stated count.
        print("SKIP    README assertion-count self-check (not a full run)")
        return
    readme = C.ROOT / "README.md"
    if not readme.exists():
        print("SKIP    README.md absent")
        return
    stated = [int(m) for m in
              re.findall(r"\b(\d+) assertions\b", read_text(readme))]
    # +1: this check has not been counted yet when the comparison is made.
    check("the README's stated assertion count is this run's",
          stated == [N + 1], f"README says {stated}, this run reaches {N + 1}")


def main() -> None:
    print("== figures ==")
    check_figures()
    check_figure_claims()
    print("== manuscript ==")
    check_manuscript()
    print("== numbers in the text vs the artefacts ==")
    check_numbers()
    print("== claims one surface makes about another ==")
    check_consistency()
    print("== register provenance ==")
    check_register_provenance()
    print("== register scope sensitivity ==")
    check_register_scope()
    print("== submission prose outside the manuscript ==")
    sub_ran = check_submission_docs()
    check_readme_claims()
    print("== venue packages ==")
    ven_ran = check_venues()
    print("== artefacts ==")
    check_artefacts()
    dash_ran = False
    if "--skip-dashboard" not in sys.argv:
        print("== dashboard ==")
        dash_ran = check_dashboard()
    print("== this report itself ==")
    check_readme_count(dash_ran and sub_ran and ven_ran)
    print(f"\n{N - len(FAILS)}/{N} checks passed")
    if FAILS:
        # Raises SystemExit, so run_all.py stops loudly rather than reporting a
        # broken bundle as a completed stage.
        raise SystemExit("RELEASE CHECKS FAILED: " + "; ".join(FAILS))


if __name__ == "__main__":
    main()
