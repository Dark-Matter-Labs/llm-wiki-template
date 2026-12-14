#!/usr/bin/env python3
"""retired_names.py — names and wordings that were retired, checked in every wiki.

house-rules: ignore-file
name-check: ignore-file

    python3 tools/retired_names.py                    # every use in wiki/, new ones marked
    python3 tools/retired_names.py --check            # warn on the draft about new uses; never fails
    python3 tools/retired_names.py --update-baseline  # record today's uses, so only new ones are flagged
    python3 tools/retired_names.py --json

## Why this exists

Robyn's wiki kept its retired names in `design/names.json`, and Prateek's and Ocean Studio's kept replaced
wording in `design/definitions-replaced.json`. A name retired in one wiki was unknown in the others. Robyn and
Prateek agreed one format on 9 December 2026. The rows every wiki should check live in
`design/retired-names.json`, which the shared layer copies to every wiki. A wiki's own rows live in
`design/retired-names.local.json`, which is never copied.

## A row

    {"old": "\\\\bCooling Cities\\\\b", "new": "Heat Cohort", "kind": "name", "scope": "federation",
     "since": "2026-09-28", "by": "Robyn Bennett", "source": "raw/...", "fix": false, "why": "...",
     "code": "xCO-15", "term": "...", "only_with": "...", "note": "...", "contested": "..."}

- `old` is a regular expression, matched case-sensitively. Plain words work as written; start it with `(?i)`
  to ignore case. `new` is the current name or wording, or what to do instead.
- `kind`: `wrong` (an error wherever it appears), `name` (right once, since changed), or `definition` (wording
  a decision replaced).
- `fix`: whether a tool may correct it without asking. This tool never corrects anything, whatever it says.
- `only_with`: a regular expression the same line must also match, for wording that is only wrong in context.
- `contested`: set when two owners disagree. Whoever owns the named thing decides; until then both keep theirs.

## What it leaves alone

`raw/` and the log (a source said what it said, and a log entry recording a rename has to quote it).
Blockquotes and text in quotation marks (someone else's words). URLs, `(raw/...)` citations, `[[links]]` and
`code`. The page details that hold slugs and paths. A line that says the name changed ("renamed", "formerly",
"replaced", "until") is a dated record, not a use. A page can opt out with `name-check: ignore-file`.

## What it never does

It never fails a check and never changes a page. Today's uses go in `tools/names-baseline.json`, which
`debt_registers.py` lists with the other known problems. A use not in it is flagged on the draft as a warning.
A wiki that wants a name to block, as Robyn's does for its `wrong` rows, keeps its own check for that.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHARED = pathlib.Path("design") / "retired-names.json"
LOCAL = pathlib.Path("design") / "retired-names.local.json"
BASELINE = pathlib.Path("tools") / "names-baseline.json"
KINDS = {"wrong", "name", "definition"}
SKIP_DIRS = {"log"}

URL = re.compile(r"https?://\S+|\b[\w.-]+@[\w.-]+\.\w+")
RAW_CITATION = re.compile(r"\(raw/(?:[^()\n]|\([^()\n]*\))*\)?")
LINK_OR_CODE = re.compile(r"\[\[[^\]]*\]\]|\]\([^)]*\)|`[^`]*`")
QUOTED = re.compile(r"\"[^\"\n]*\"|“[^”\n]*”")
DATA_LINE = re.compile(r"^\s*(tags|sources|same_as|decides|origin|slug|file|path|aliases)\s*:", re.I)
HISTORY = re.compile(r"renam|formerly|previously|replac|supersed|was called|used to be|no longer|until \d|"
                     r"\bold name|earlier name", re.I)


def load_rows(root: pathlib.Path = ROOT) -> list[dict]:
    """The shared rows, then this wiki's own. A malformed file stops the tool: a silent skip would hide a name."""
    rows = []
    for rel in (SHARED, LOCAL):
        path = root / rel
        if not path.exists():
            continue
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as e:
            raise SystemExit(f"{rel} is not valid JSON: {e}")
        for i, r in enumerate(doc.get("rows", [])):
            where = f"{rel} row {i + 1}"
            if not isinstance(r, dict) or not r.get("old") or not r.get("new"):
                raise SystemExit(f"{where} needs both 'old' and 'new'.")
            if r.get("kind") not in KINDS:
                raise SystemExit(f"{where}: kind must be one of {sorted(KINDS)}, not {r.get('kind')!r}.")
            try:
                rx = re.compile(r["old"])
                near = re.compile(r["only_with"], re.I) if r.get("only_with") else None
            except re.error as e:
                raise SystemExit(f"{where}: not a valid pattern ({e}).")
            rows.append({**r, "rx": rx, "near": near, "file": str(rel)})
    return rows


def _masked(line: str) -> str:
    """The line with everything that is not the writer's own prose blanked, same length."""
    for rx in (URL, RAW_CITATION, LINK_OR_CODE, QUOTED):
        line = rx.sub(lambda m: " " * len(m.group(0)), line)
    return line


def scan_text(text: str, rows: list[dict]) -> list[tuple[int, str, dict]]:
    """[(line number, text found, row)] for every use in prose."""
    if "name-check: ignore-file" in text:
        return []
    hits = []
    for n, line in enumerate(text.split("\n"), 1):
        if line.lstrip().startswith(">") or DATA_LINE.match(line) or HISTORY.search(line):
            continue
        probe = _masked(line)
        for r in rows:
            if r["near"] and not r["near"].search(probe):
                continue
            hits += [(n, m.group(0), r) for m in r["rx"].finditer(probe)]
    return hits


def gather(root: pathlib.Path, rows: list[dict]) -> list[dict]:
    found = []
    for path in sorted((root / "wiki").rglob("*.md")):
        rel = path.relative_to(root)
        if SKIP_DIRS & set(rel.parts[1:-1]):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        found += [{"page": str(rel), "line": n, "found": f, "old": r["old"], "new": r["new"], "kind": r["kind"]}
                  for n, f, r in scan_text(text, rows)]
    return found


def counts(found: list[dict]) -> dict[tuple[str, str], int]:
    c: dict[tuple[str, str], int] = {}
    for h in found:
        c[(h["page"], h["old"])] = c.get((h["page"], h["old"]), 0) + 1
    return c


def load_baseline(root: pathlib.Path) -> dict[tuple[str, str], int]:
    try:
        doc = json.loads((root / BASELINE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {(e["page"], e["old"]): e.get("count", 1) for e in doc.get("entries", [])}


def new_uses(found: list[dict], base: dict[tuple[str, str], int]) -> list[dict]:
    """Uses beyond what the baseline recorded for that page and name: the later ones on the page count as new."""
    seen: dict[tuple[str, str], int] = {}
    out = []
    for h in found:
        k = (h["page"], h["old"])
        seen[k] = seen.get(k, 0) + 1
        if seen[k] > base.get(k, 0):
            out.append(h)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Retired names and wordings, checked in every wiki.")
    ap.add_argument("--check", action="store_true", help="warn on the draft about new uses; never fails")
    ap.add_argument("--update-baseline", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--root", default=str(ROOT), help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    root = pathlib.Path(a.root)
    rows = load_rows(root)
    found = gather(root, rows)

    if a.json:
        print(json.dumps(found, indent=2, ensure_ascii=False))
        return 0
    if a.update_baseline:
        entries = [{"page": p, "old": o, "count": n} for (p, o), n in sorted(counts(found).items())]
        (root / BASELINE).write_text(json.dumps(
            {"_comment": "Uses of a retired name recorded when the check arrived. A debt register, not an "
                         "exemption: it must only ever shrink. retired_names.py flags a use not listed here. "
                         "house-rules: ignore-file (it quotes the patterns, which name the old spellings)",
             "recorded": dt.date.today().isoformat(), "entries": entries}, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8")
        print(f"baseline written: {len(found)} use(s) on {len({p for p, _ in counts(found)})} page(s)")
        return 0

    base = load_baseline(root)
    new = new_uses(found, base)
    new_ids = {id(h) for h in new}
    if not a.check:
        for h in found:
            mark = "NEW  " if id(h) in new_ids else "known"
            print(f"  {mark} {h['page']}:{h['line']}  “{h['found']}” ({h['kind']}) → {h['new']}")
    for h in new if a.check else []:
        print(f"::warning file={h['page']},line={h['line']}::“{h['found']}” is a retired name. Now: {h['new']}")
    print(f"\nretired names — {len(rows)} row(s); {len(found)} use(s), {len(new)} new since the baseline."
          + ("" if new else " Nothing new."))
    if new:
        print("A new use is a warning, never a failure. Use the current name, or, if the line is history or a "
              "quotation, say so on the line (for example 'renamed in 2026').")
    return 0


if __name__ == "__main__":
    sys.exit(main())
