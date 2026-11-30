"""Compose the per-venue submission bundles from the one verified manuscript tree.

Why this script exists: three journals need four different things from the same paper
(its name on the page, the length of its abstract, its citation style, and one
journal-mandated section), and every one of those needs used to be a reason to keep a
second copy of ``main.tex`` around. A second copy is how a stale number reaches an
editor. So ``manuscript/main.tex`` stays the single source -- it is also the Climate
Risk Management package, which is zipped here under the same member rule as the other
two -- and the overlay venues are *generated* into ``build/venues/<key>/`` from it plus a
small overlay directory. Nothing is edited downstream: wording that a venue needs lives in
``venues/<key>/``, and ``src/verify_release.py`` re-checks each composed bundle, its
zip included, on every run.

The venue rules implemented here were read off each journal's own guide for authors
page on 2026-11-29:

* Climate Risk Management -- abstract "does not exceed 250 words", "1 to 7 keywords",
  author-date references, Original Research "up to 8,000 words (including main body
  text, table and figure captions but not including references)". This is the canonical
  tree, so nothing is composed for it; it is zipped from ``manuscript/`` as it stands.
* Environmental Modelling & Software -- abstract "does not exceed 150 words", 1 to 7
  keywords, author-date references, article highlights and a graphical abstract
  "required at submission", and a software/data availability section naming developer,
  year first available, hardware required, software required, availability and cost,
  program language, program size, form of repository, size of archive and access form.
  No word limit stated for research articles.
* International Journal of Disaster Risk Reduction -- abstract "does not exceed 250
  words", 1 to 7 keywords, "Indicate references by adding a number within square
  brackets in the text", journal style applied "after acceptance, at proof stage", no
  stated word limit.

Every substitution is anchored on literal source text and aborts when the anchor is
gone: a bundle that silently lost its venue section is the failure mode this script
exists to prevent.

Usage::

    python src/build_venues.py                 # compose every overlay venue and zip it
    python src/build_venues.py --only ems      # one venue
    python src/build_venues.py --no-zip        # compose only, for inspection
"""
from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C                                       # noqa: E402

REG_PATH = ROOT / "venues" / "venues.json"
BUILD = ROOT / "build" / "venues"
FIGSRC = C.MANUSCRIPT           # holds figures/ and references.bib

BLOCKS = ("abstract", "keyword")


def wrap(text: str, width: int = 78) -> list[str]:
    words, line, out = text.split(), "", []
    for w in words:
        if line and len(line) + len(w) + 1 > width:
            out.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    if line:
        out.append(line)
    return out


def span_of(text: str, cmd: str, where: str) -> tuple[int, int]:
    """(start, end) offsets of ``\\cmd{...}``, braces counted."""
    i = text.find(cmd + "{")
    if i < 0:
        raise SystemExit(f"{where}: anchor {cmd}{{ not found")
    depth, j = 0, i + len(cmd)
    while j < len(text):
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                return i, j + 1
        j += 1
    raise SystemExit(f"{where}: unbalanced {cmd}{{")


def replace_block(text: str, cmd: str, new: str, where: str) -> str:
    a, b = span_of(text, cmd, where)
    return text[:a] + new.rstrip() + text[b:]


def replace_env(text: str, env: str, new: str, where: str) -> str:
    beg, end = rf"\begin{{{env}}}", rf"\end{{{env}}}"
    i, j = text.find(beg), text.find(end)
    if i < 0 or j < 0:
        raise SystemExit(f"{where}: no {beg} ... {end} region")
    return text[:i] + new.rstrip() + "\n" + text[j + len(end):]


def parse_front(overlay: str, where: str) -> dict[str, str]:
    """The four substitutable blocks of a venue's ``front.tex``.

    LaTeX comments are stripped first. The overlay files document their own venue
    rules in ``%%`` lines, and those lines mention ``\journal{}`` as a macro name --
    read literally, the documentation becomes the value and the bundle reaches the
    editor with an empty journal line, which is what this function used to do.
    """
    body = "\n".join(l for l in overlay.splitlines()
                     if not l.lstrip().startswith("%"))
    journal = re.search(r"^\s*\\journal\{(.+)\}\s*$", body, re.M)
    if not journal:
        raise SystemExit(where + ": no '\\journal{}' line outside the comments")
    out = {"journal": journal.group(1).strip(),
           "title": body[slice(*span_of(body, r"\title", where))]}
    for env in BLOCKS:
        m = re.search(rf"\\begin\{{{env}\}}.*?\\end\{{{env}\}}", body, re.S)
        if not m:
            raise SystemExit(f"{where}: no {env} environment")
        out[env] = m.group(0)
    return out


def header(title: str, spec: dict, root: str) -> str:
    """Leading comment block of a composed root document."""
    plain = re.sub(r"\s+", " ", re.sub(r"\\[a-zA-Z]+|[{}$]", " ", title)).strip()
    lines = [f"%% {l}" for l in wrap(plain)]
    lines += [
        f"%% Target venue: {spec['journal_plain']} (Elsevier)",
        f"%% Running title: {spec['running_title']}",
        f"%% Class: elsarticle, {spec['bib_style']} bibliography.",
        f"%% Compile: pdflatex {root}; bibtex {root}; pdflatex x2",
        f"%% GENERATED by src/build_venues.py from manuscript/ plus venues/"
        f"{Path(spec['dir']).name}/ -- edit those, not this copy.",
    ]
    return "\n".join(lines)


def strip_header(text: str) -> str:
    """Drop the canonical leading ``%%`` comments; the composed file gets its own."""
    lines = text.splitlines()
    i = 0
    while i < len(lines) and (lines[i].startswith("%%") or not lines[i].strip()):
        i += 1
    return "\n".join(lines[i:])


def cite_map(text: str, mode: str, where: str) -> str:
    """Author-date <-> numbered macros. The source tree is author-date and every one
    of its citations is parenthetical, so the numbered mapping is a one-way rename.
    Checked after the rewrite rather than before it: one \citep left behind in a
    numbered bundle is a citation that silently stops rendering."""
    if mode == "num":
        if re.search(r"\\cite[tTaAoOe][a-zA-Z]*\{", text) or "\\citep[" in text:
            raise SystemExit(f"{where}: a textual \\citet or a \\citep with a note needs "
                             "prose rewriting to carry the author name, not just a "
                             "macro change")
        text = text.replace(r"\citep{", r"\cite{")
        left = sorted(set(re.findall(r"\\cite[a-zA-Z]+\{", text)))
        if left:
            raise SystemExit(f"{where}: {', '.join(left)} survived the numbered mapping")
        return text
    if mode == "harv":
        return re.sub(r"\\cite\{", r"\\citep{", text)
    raise SystemExit(f"{where}: unknown cite_mode {mode!r}")


def compose(spec: dict, key: str, main: str, supp: str, front: dict) -> tuple[str, str]:
    """Apply the registry's declared substitutions, renames and insertions.

    Order matters. The venue sections are inserted before the citation macros are
    mapped, so a hook written in the author-date house style of the source tree is
    converted like the rest of the document instead of arriving in a numbered
    bundle still carrying \citep."""
    where = f"venues/{key}"
    out = {"main": main, "supplementary": supp}
    for doc in out:
        out[doc] = replace_block(out[doc], r"\journal",
                                 f"\\journal{{{front['journal']}}}", f"{where}:{doc}")
    out["main"] = replace_block(out["main"], r"\title", front["title"], f"{where}:main")
    plain_title = re.sub(r"\s+", " ", re.sub(r"\\title\{|\}$", "", front["title"])).strip()
    out["supplementary"] = replace_block(
        out["supplementary"], r"\title",
        f"\\title{{Supplementary Material for ``{plain_title}''}}", f"{where}:supp")
    for env in BLOCKS:
        out["main"] = replace_env(out["main"], env, front[env], f"{where}:main")
    for old, new in spec.get("renames", {}).items():
        if old not in out["main"]:
            raise SystemExit(f"{where}: rename source {old!r} is not in main.tex, so "
                             "the venue section it names has moved")
        out["main"] = out["main"].replace(old, new, 1)
    for hook in spec.get("insert_before", []):
        body = (ROOT / hook["file"]).read_text(encoding="utf-8")
        doc = hook.get("in", "main")
        anchor = hook["anchor"]
        if anchor not in out[doc]:
            raise SystemExit(f"{where}: {hook['file']} anchors on {anchor!r}, which is "
                             f"not in {doc}.tex any more")
        out[doc] = out[doc].replace(anchor, body.rstrip() + "\n\n" + anchor, 1)
    for doc in out:
        out[doc] = cite_map(out[doc], spec["cite_mode"], f"{where}:{doc}")
        out[doc] = re.sub(r"\\bibliographystyle\{[^}]*\}",
                          r"\\bibliographystyle{" + spec["bib_style"] + "}", out[doc])
    for doc, root in (("main", "main"), ("supplementary", "supplementary")):
        out[doc] = header(front["title"], spec, root) + "\n" + strip_header(out[doc])
    return out["main"], out["supplementary"]


def bundle(key: str, spec: dict, out_dir: Path) -> Path:
    r"""Zip the composed root documents with the .bib and every figure they include.

    Both roots declare the same \bibliography{}, and the graphical abstract is also
    mirrored under figures/, so the same file can reach this function twice. Duplicate
    archive members are legal to write and unpredictable to unpack, so names are
    deduplicated here and a genuine collision (two different files, one name) aborts.
    """
    pairs: list[tuple[Path, str]] = []
    seen: dict[str, Path] = {}

    def add(p: Path, arc: str) -> None:
        if arc in seen:
            if seen[arc] != p:
                raise SystemExit(f"{key}: two different files would be stored as "
                                 f"{arc}: {seen[arc]} and {p}")
            return
        seen[arc] = p
        pairs.append((p, arc))

    tex = ""
    for name in ("main.tex", "supplementary.tex"):
        p = out_dir / name
        if not p.exists():
            raise SystemExit(f"{key}: composed {name} is missing")
        add(p, name)
        tex += p.read_text(encoding="utf-8") + "\n"
    for bib in re.findall(r"\\bibliography\{([^}]*)\}", tex):
        for name in [b.strip() for b in bib.split(",") if b.strip()]:
            p = C.MANUSCRIPT / f"{name}.bib"
            if not p.exists():
                raise SystemExit(f"{key}: declared bibliography {name}.bib is absent")
            add(p, f"{name}.bib")
    for rel in sorted(set(re.findall(
            r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", tex))):
        rel = rel.replace("\\", "/")
        p = FIGSRC / rel
        if not p.exists():
            raise SystemExit(f"{key}: \\includegraphics target missing: {rel}")
        add(p, rel)
    for rel in spec.get("extra_files", []):
        p = ROOT / rel
        if not p.exists():
            raise SystemExit(f"{key}: required submission file missing: {rel} "
                             "(generate it before composing this venue)")
        add(p, Path(rel).name)

    zip_path = ROOT / spec["zip"]
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for src, arc in pairs:
            z.write(src, arc)
    with zipfile.ZipFile(zip_path) as z:                      # reopen and verify
        corrupt = z.testzip()
        stored = {i.filename: i.file_size for i in z.infolist()}
    if corrupt:
        raise SystemExit(f"{key}: corrupt member in {zip_path.name}: {corrupt}")
    lost = sorted({arc for _, arc in pairs} - set(stored))
    wrong = [arc for src, arc in pairs if stored.get(arc) != src.stat().st_size]
    if lost or wrong:
        raise SystemExit(f"{key}: archive does not match its sources: "
                         f"{', '.join(lost + wrong)}")
    return zip_path


def registry() -> dict:
    return json.loads(REG_PATH.read_text(encoding="utf-8"))


def front_stats(m: str, spec: dict) -> dict:
    """Abstract length and keyword count of a composed front matter, measured with
    the release gate's own tokenizer. It is imported, not copied: a second word
    counter is a second opinion, and the one that reaches an editor is the gate's."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from verify_release import prose_words
    ab = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", m, re.S)
    kw = re.search(r"\\begin\{keyword\}(.*?)\\end\{keyword\}", m, re.S)
    terms = [t.strip() for t in re.split(r"\\sep", kw.group(1)) if t.strip()] if kw else []
    n = prose_words(ab.group(1)) if ab else -1
    return {"abstract_words": n, "abstract_max": spec["abstract_max"],
            "over_limit": n > spec["abstract_max"],
            "keywords": len(terms), "keywords_max": spec["keywords_max"]}


def compose_all(reg: dict | None = None) -> dict[str, dict[str, str]]:
    """Compose every overlay venue in memory.

    ``verify_release.py`` calls this and diffs the result against ``build/venues/``
    on disk, so a composed bundle cannot drift from the manuscript it was cut from
    without the gate noticing.
    """
    reg = reg or registry()
    main_src = (C.MANUSCRIPT / "main.tex").read_text(encoding="utf-8")
    supp_src = (C.MANUSCRIPT / "supplementary.tex").read_text(encoding="utf-8")
    docs: dict[str, dict[str, str]] = {}
    for key, spec in reg["venues"].items():
        if not spec.get("overlay"):
            continue
        front = parse_front((ROOT / spec["dir"] / "front.tex").read_text(
            encoding="utf-8"), f"venues/{key}/front.tex")
        m, s = compose(spec, key, main_src, supp_src, front)
        docs[key] = {"main": m, "supplementary": s}
    return docs


def build(argv: list[str] | None = None) -> dict[str, dict]:
    """Compose every overlay venue, then pack all three bundles.

    The canonical venue is packed here too. It needs no composition, but one member rule
    and one packer is what lets ``src/verify_release.py`` hold all three archives to the
    same standard, and it keeps the release chain inside tracked files: the gate checks a
    zip that this script can rebuild on a clean clone.
    """
    argv = argv if argv is not None else sys.argv[1:]
    reg = registry()
    only = argv[argv.index("--only") + 1] if "--only" in argv else None
    zips = "--no-zip" not in argv
    docs = compose_all(reg)
    reports: dict[str, dict] = {}
    for key, spec in reg["venues"].items():
        if only and key != only:
            continue
        if spec.get("overlay"):
            m, s = docs[key]["main"], docs[key]["supplementary"]
            out_dir = BUILD / key
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "main.tex").write_text(m, encoding="utf-8")
            (out_dir / "supplementary.tex").write_text(s, encoding="utf-8")
            where = f"composed build/venues/{key}/"
        else:
            out_dir = C.MANUSCRIPT
            m = (out_dir / "main.tex").read_text(encoding="utf-8")
            s = (out_dir / "supplementary.tex").read_text(encoding="utf-8")
            where = "canonical manuscript/"
        zp = bundle(key, spec, out_dir) if zips else None
        st = front_stats(m, spec)
        reports[key] = {
            "main_lines": len(m.splitlines()),
            "supp_lines": len(s.splitlines()),
            "citations": len(re.findall(r"\\cite[a-z]*\{", m)),
            "journal": spec["journal"],
            "zip": zp.name if zp else None,
            "zip_bytes": zp.stat().st_size if zp else 0,
            **st,
        }
        print(f"{key:6s} {where}main.tex "
              f"({reports[key]['main_lines']} lines, {reports[key]['citations']} "
              f"citations) + supplementary.tex ({reports[key]['supp_lines']} lines)"
              + (f" -> {zp.name}" if zp else " (no zip)"))
        if st["over_limit"]:
            # Reported here and failed by src/verify_release.py: the composer packs
            # the bundle, the gate decides whether it may be sent.
            print(f"       WARNING  abstract is {st['abstract_words']} words, "
                  f"{spec['journal_plain']} allows {st['abstract_max']}")
        if st["keywords"] > st["keywords_max"]:
            print(f"       WARNING  {st['keywords']} keywords, "
                  f"{spec['journal_plain']} allows {st['keywords_max']}")
    return reports


if __name__ == "__main__":
    build()
