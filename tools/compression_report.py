#!/usr/bin/env python3
"""compression_report.py — how much wiki this wiki has written for the sources it holds.

    python3 tools/compression_report.py           # the report, to read
    python3 tools/compression_report.py --json
    python3 tools/compression_report.py --no-raw  # skip reading raw/ (fast: no PDF text)

## Why this exists

Idea 4 of the awesome-llm-wiki review (6 December 2026). A wiki is meant to compress its sources: fewer,
denser pages that say what many documents say. Measured that day, the xCO team wiki held about 6 MB of pages
against 644 KB of raw sources. Some of that gap is structural: a commons receives contributed pages whose
sources stay in the contributor's own wiki. Some of it may be thin pages, one idea each, that a source never
needed. Nothing measured which.

## What it reports

1. **Words.** Words in wiki pages against words in the readable files of raw/. Pages contributed from another
   wiki (`origin:`) are counted apart and left out of the ratio, because their sources live elsewhere.
2. **Pages per source.** How many pages cite each raw/ file in `sources:`, the files cited most, and how many
   raw/ files no page cites.
3. **Concept pages on one source or none.** `type: concept` pages whose `sources:` name one raw/ file or fewer.
   The `ingest` skill's concept rule says when a new concept page is worth making.
4. **Very short pages.** Pages whose body is under 80 words.

Pages in `wiki/crm/`, `wiki/log/`, `wiki/index.md` and `wiki/log.md` are left out.

## What it never does

It never blocks a save and has no `--check`: a ratio is not a fault, and a short page can be exactly right.
It never edits a page and never decides. Merging a thin page into another is the owner's choice. It reads
raw/ through `quote_check.py`, so PDFs count when `pdftotext` is installed, and it says how many files it
could not read rather than counting them as empty.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import statistics
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHORT = 80
TOP = 5
IMAGES = {".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".heic", ".ico"}  # assets, not text sources
WORD = re.compile(r"[\w'’-]+")
ITEM = re.compile(r'"([^"]*)"|\'([^\']*)\'|([^,\s][^,]*)')


def _read(p: pathlib.Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def split(text: str) -> tuple[str, str]:
    m = re.match(r"^---\n(.*?)\n---\n?", text, re.S)
    return (m.group(1), text[m.end():]) if m else ("", text)


def field(head: str, name: str) -> str | None:
    m = re.search(rf"^{name}:\s*(.+?)\s*$", head, re.M)
    return m.group(1).strip().strip('"').strip("'") if m else None


def sources(head: str) -> list[str]:
    """Every entry in `sources:`, as a one-line list or a block list (the parse notes_only.py uses)."""
    inline = re.search(r"^sources:\s*\[(.*?)\]\s*$", head, re.M | re.S)
    if inline:
        items = [next(g for g in m.groups() if g is not None).strip() for m in ITEM.finditer(inline.group(1))]
    else:
        block = re.search(r"^sources:\s*\n((?:[ \t]*-[^\n]*\n?)+)", head, re.M)
        items = ([line.strip()[1:].strip().strip('"').strip("'") for line in block.group(1).splitlines()]
                 if block else [])
    return [i for i in items if i]


def words(text: str) -> int:
    return len(WORD.findall(text))


def _skip(rel: pathlib.Path) -> bool:
    parts = rel.parts
    return (parts[:1] in (("crm",), ("log",)) or rel.as_posix() in ("index.md", "log.md"))


def pages(root: pathlib.Path) -> list[dict]:
    out = []
    wiki = root / "wiki"
    for p in sorted(wiki.rglob("*.md")):
        rel = p.relative_to(wiki)
        if _skip(rel):
            continue
        head, body = split(_read(p))
        srcs = sources(head)
        out.append({
            "page": str(p.relative_to(root)),
            "type": field(head, "type"),
            "contributed": bool(field(head, "origin")),
            "words": words(body),
            "raw_sources": sorted({s.split("#")[0] for s in srcs if s.startswith("raw/")}),
        })
    return out


def raw_words(root: pathlib.Path) -> tuple[int, int, int, dict]:
    """(words, files read, files not read, reasons) for every file under raw/."""
    sys.path.insert(0, str(root / "tools"))
    try:
        import quote_check  # noqa: PLC0415  shared tool; reads PDFs, Office files and markup
    except ImportError:
        quote_check = None
    total = read = unread = 0
    why: Counter = Counter()
    names = quote_check.by_name(root) if quote_check else {}
    for p in sorted((root / "raw").rglob("*")):
        if not p.is_file() or p.name.startswith(".") or p.suffix.lower() in IMAGES:
            continue
        rel = str(p.relative_to(root))
        if quote_check:
            text, reason = quote_check.source_text(root, rel, names)
        else:
            text, reason = (_read(p), "") if p.suffix.lower() in (".md", ".txt") else (None, "no reader")
        if text is None:
            unread += 1
            why[reason] += 1
        else:
            read += 1
            total += words(text)
    return total, read, unread, dict(why.most_common())


def gather(root: pathlib.Path = ROOT, with_raw: bool = True) -> dict:
    ps = pages(root)
    own = [p for p in ps if not p["contributed"]]
    cited = Counter(s for p in ps for s in p["raw_sources"])
    raw_files = (sorted(str(p.relative_to(root)) for p in (root / "raw").rglob("*")
                       if p.is_file() and not p.name.startswith(".") and p.suffix.lower() not in IMAGES)
                 if (root / "raw").is_dir() else [])
    present = set(raw_files)
    per_source = [cited.get(f, 0) for f in raw_files]
    m = {
        "pages": len(ps),
        "pages_contributed": len(ps) - len(own),
        "wiki_words": sum(p["words"] for p in own),
        "wiki_words_contributed": sum(p["words"] for p in ps if p["contributed"]),
        "raw_files": len(raw_files),
        "raw_uncited": sum(1 for n in per_source if n == 0),
        "pages_per_source_median": statistics.median(per_source) if per_source else 0,
        "most_cited": [{"source": s, "pages": n}
                       for s, n in sorted(((s, n) for s, n in cited.items() if s in present),
                                          key=lambda x: (-x[1], x[0]))[:TOP]],
        "concept_thin": [{"page": p["page"], "raw_sources": len(p["raw_sources"])}
                         for p in own if p["type"] == "concept" and len(p["raw_sources"]) <= 1],
        "concepts": sum(1 for p in own if p["type"] == "concept"),
        "short": [{"page": p["page"], "words": p["words"]} for p in own if p["words"] < SHORT],
    }
    if with_raw:
        rw, read, unread, why = raw_words(root)
        m.update({"raw_words": rw, "raw_read": read, "raw_unread": unread, "raw_unread_why": why,
                  "ratio": round(m["wiki_words"] / rw, 2) if rw else None})
    return m


def report(m: dict) -> str:
    lines = ["# Compression report", ""]
    lines.append(f"Pages: {m['pages']} ({m['pages_contributed']} contributed from other wikis, counted apart).")
    if "raw_words" in m:
        lines.append(f"Words: {m['wiki_words']:,} in this wiki's own pages, {m['raw_words']:,} in "
                     f"{m['raw_read']} readable raw/ files (images left out).")
        lines.append(f"Ratio: {m['ratio']} wiki words per source word." if m["ratio"] is not None
                     else "Ratio: none, because no raw/ file could be read here.")
        if m["raw_unread"]:
            why = "; ".join(f"{n} {r}" for r, n in m["raw_unread_why"].items())
            lines.append(f"Not read here: {m['raw_unread']} raw/ file(s) ({why}). Not counted as empty.")
    else:
        lines.append(f"Words: {m['wiki_words']:,} in this wiki's own pages. raw/ was not read (--no-raw).")
    if m["pages_contributed"]:
        lines.append(f"Contributed pages hold {m['wiki_words_contributed']:,} more words. Their sources stay in "
                     "the contributor's wiki, so they are left out of the ratio.")
    lines += ["", f"Pages per source: median {m['pages_per_source_median']:g} across {m['raw_files']} raw/ files. "
              f"{m['raw_uncited']} are cited by no page."]
    for s in m["most_cited"]:
        lines.append(f"  {s['pages']:>3}  {s['source']}")
    lines += ["", f"Concept pages on one source or none: {len(m['concept_thin'])} of {m['concepts']}."]
    for c in m["concept_thin"][:10]:
        lines.append(f"  {c['raw_sources']}  {c['page']}")
    if len(m["concept_thin"]) > 10:
        lines.append(f"  … and {len(m['concept_thin']) - 10} more (--json lists all)")
    lines += ["", f"Very short pages (under {SHORT} words): {len(m['short'])}."]
    for s in sorted(m["short"], key=lambda x: x["words"])[:10]:
        lines.append(f"  {s['words']:>3}  {s['page']}")
    if len(m["short"]) > 10:
        lines.append(f"  … and {len(m['short']) - 10} more (--json lists all)")
    lines += ["", "A list to read, not a fault list. Whether a page merges into another is the owner's choice."]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="How much wiki this wiki has written for the sources it holds.")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-raw", action="store_true", help="skip reading raw/ (no PDF text)")
    ap.add_argument("--root", default=str(ROOT), help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    m = gather(pathlib.Path(a.root).resolve(), with_raw=not a.no_raw)
    print(json.dumps(m, indent=2, ensure_ascii=False) if a.json else report(m))
    return 0


if __name__ == "__main__":
    sys.exit(main())
