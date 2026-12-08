#!/usr/bin/env python3
"""migrate_bookkeeping.py — the one-time switch from a hand-written catalogue to a rebuilt one.

Today the router and shelves are edited by hand, so proposals clash. Once a wiki has
design/bookkeeping.json its catalogue rows are rebuilt from page details. This tool moves a wiki
over without changing which page is listed where: it wraps today's rows in generated markers,
writes `shelf` fields for pages that sit off their default shelf, strips hand-kept counts, writes
the config and rebuilds. Region markers and rows come from bookkeeping.py.

  python3 tools/migrate_bookkeeping.py --report [--config DRAFT] [--out PATH]   # write the report outside the wiki
  python3 tools/migrate_bookkeeping.py --apply  [--config DRAFT]   # migrate; does not commit

The config is design/bookkeeping.json if present, otherwise the DRAFT file. An already-marked
region is left alone and its rows are the inner text of the existing markers, so --apply twice is safe.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import NamedTuple

from bookkeeping import (CONFIG_PATH, REGION, Page, broken_markers, load_config, placement, read_pages,
                         regions)
from rebuild_bookkeeping import rebuild

REPORT_FIRST_LINE = "Contains private page titles and descriptions. Do not paste it into a proposal or its description."
ROW = re.compile(r"^- \[\[([^\]|]+)(?:\|[^\]]*)?\]\]\s*(?:—|:|-)\s*(.*)$")
HEADING_COUNT = re.compile(r"^(## .*?)\s*\(\d+\)\s*$")  # only ## headings, as the brief says
# also `- **[[Title]]**` and `- [Title](page.md)`, which ROW cannot read: left unread, their pages would get shelf: none
LISTISH = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+[*_]{0,3}\[(?:\[|[^\]]+\]\()")
POINTER_COUNT = re.compile(r" · \d+ pages?\b")
COUNT_LINE = re.compile(r"\b\d+ (pages|source summaries|summaries|entities|concepts)\b")
LONG = 200


class Analysis(NamedTuple):
    problems: list[str]
    today: dict[str, str]            # title -> region it is listed in now
    rows: dict[str, list[tuple]]     # region -> [(title, row text)]
    empty: list[str]                 # regions with no rows today
    shelf: dict[str, str]            # page path -> shelf value to write
    count_lines: list[str]
    headings: list[tuple]            # (file, old, new) for each heading whose count is stripped
    new_pages: dict[str, str]        # page path -> text with its shelf field set
    new_texts: dict[str, str]        # catalogue file -> text wrapped and stripped


def _norm(s: str) -> str:
    return " ".join(s.split())


def _span(lines: list[str], heading: str | None) -> tuple[int, int] | None:
    """Line range holding a region's rows: the section under `heading`, or the whole file."""
    if heading is None:
        return 0, len(lines)
    want = heading.strip()
    level = len(want) - len(want.lstrip("#"))
    for i, line in enumerate(lines):
        if line.startswith("#") and re.sub(r"\s*\(\d+\)\s*$", "", line).strip() == want:
            end = next((j for j in range(i + 1, len(lines)) if re.match(rf"#{{1,{level}}} ", lines[j])), len(lines))
            return i + 1, end
    return None


def _row_lines(lines: list[str], lo: int, hi: int) -> list[int]:
    return [i for i in range(lo, hi) if ROW.match(lines[i])]


def wrap(text: str, region: dict) -> str:
    """The text with the region's rows wrapped in markers; empty markers if it has none."""
    name = region["name"]
    if name in regions(text):
        return text
    lines = text.split("\n")
    lo, hi = _span(lines, region.get("heading"))
    idx = _row_lines(lines, lo, hi)
    opening, closing = f"<!-- generated:{name} -->", f"<!-- /generated:{name} -->"
    if idx:
        lines.insert(idx[-1] + 1, closing)
        lines.insert(idx[0], opening)
    elif region.get("heading"):
        lines[lo:lo] = ["", opening, closing] + ([""] if lo < len(lines) and lines[lo].strip() else [])
    else:
        return text.rstrip("\n") + f"\n\n{opening}\n{closing}\n"
    return "\n".join(lines)


def set_shelf(text: str, value: str) -> str:
    """The page with `shelf: value` set in its frontmatter; every other byte unchanged."""
    lines = text.split("\n")
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip() == "---"), None)
    if not lines[0].startswith("---") or end is None:
        raise ValueError("page has no frontmatter block")
    for i in range(1, end):
        if lines[i].startswith("shelf:"):
            lines[i] = f"shelf: {value}"
            return "\n".join(lines)
    lines.insert(end, f"shelf: {value}")
    return "\n".join(lines)


def _is_index(rel: str) -> bool:
    return rel == "wiki/index.md" or (rel.startswith("wiki/index/") and rel.endswith(".md"))


def strip_counts(text: str) -> str:
    out = []
    for line in text.split("\n"):
        if not ROW.match(line):
            line = POINTER_COUNT.sub("", HEADING_COUNT.sub(r"\1", line))
        out.append(line)
    return "\n".join(out)


def analyze(config: dict, texts: dict[str, str], pages: list[Page], page_texts: dict[str, str]) -> Analysis:
    problems, rows, empty, today = [], {}, [], {}
    for rel in dict.fromkeys(r["file"] for r in config["regions"]):
        if rel not in texts:
            problems.append(f"{rel}: configured file does not exist")
        elif broken := broken_markers(texts[rel]):
            problems.append(f"{rel}: broken markers for {', '.join(broken)}")
    for r in config["regions"]:
        name, text = r["name"], texts.get(r["file"])
        if text is None or broken_markers(text):
            continue
        lines = text.split("\n")
        m = next((m for m in REGION.finditer(text) if m.group(2) == name), None)
        if m:  # already marked: the rows are the inner text of the existing region
            lo = text.count("\n", 0, m.start(3))
            span = (lo, lo + m.group(3).count("\n"))
        else:
            span = _span(lines, r.get("heading"))
        if span is None:
            problems.append(f"{r['file']}: heading {r['heading']!r} not found (region {name})")
            continue
        idx = _row_lines(lines, *span)
        problems += [f"{r['file']}:{i + 1}: list line not in row form (outdent it or write `- [[Title]] — text`): "
                     f"{lines[i].strip()}" for i in range(*span) if LISTISH.match(lines[i]) and not ROW.match(lines[i])]
        problems += [f"{r['file']}:{i + 1}: row continues on the next line (join it onto one line): "
                     f"{lines[i].strip()}" for i in range(span[0] + 1, span[1])
                     if lines[i].strip() and ROW.match(lines[i - 1]) and not ROW.match(lines[i])
                     and not LISTISH.match(lines[i])]
        if idx and idx[-1] - idx[0] + 1 != len(idx):
            problems.append(f"{r['file']}: region {name} is interleaved with other lines")
        rows[name] = [(ROW.match(lines[i]).group(1), ROW.match(lines[i]).group(2).strip()) for i in idx]
        if not idx:
            empty.append(name)
        for title, _ in rows[name]:
            if today.setdefault(title, name) != name:
                problems.append(f"{title!r} is listed in two regions ({today[title]}, {name})")
    by_title: dict[str, list[Page]] = {}
    for p in pages:
        by_title.setdefault(p.title, []).append(p)
    excluded = lambda p: p.path.startswith(tuple(config["exclude_paths"]))  # noqa: E731
    for title in today:
        if title not in by_title:
            problems.append(f"row names no page: {title!r} (region {today[title]})")
        elif all(excluded(p) for p in by_title[title]):
            problems.append(f"row names a page under an excluded path: {title!r}")
    # A rebuilt row links by title, so two pages with one title cannot both be listed correctly.
    problems += [f"{title!r}: two pages have that title (rename one first)" for title, ps in by_title.items()
                 if sum(not excluded(p) for p in ps) > 1]
    shelf = {}
    for p in pages:
        if excluded(p):
            continue
        want = today.get(p.title) or "none"
        if placement(p, config) != today.get(p.title) or (want == "none" and p.shelf != "none"):
            shelf[p.path] = want
    count_lines = [f"{rel}: {line.strip()}" for rel, t in texts.items() if rel.startswith("wiki/index")
                   for line in strip_counts(t).split("\n")
                   if not line.startswith("#") and not ROW.match(line) and COUNT_LINE.search(line)]
    new_pages = {}
    for path, value in shelf.items():
        try:
            new_pages[path] = set_shelf(page_texts[path], value)
        except ValueError as e:
            problems.append(f"{path}: cannot write the shelf field ({e})")
    new_texts = {}
    if not problems:
        for rel, t in texts.items():
            for r in config["regions"]:
                if r["file"] == rel:
                    t = wrap(t, r)
            new_texts[rel] = strip_counts(t) if _is_index(rel) else t
    headings = [(rel, line, HEADING_COUNT.sub(r"\1", line)) for rel, t in texts.items() if _is_index(rel)
                for line in t.split("\n") if HEADING_COUNT.match(line)]
    return Analysis(sorted(set(problems)), today, rows, empty, shelf, count_lines, headings, new_pages, new_texts)


def _cell(s: str) -> str:
    return s.replace("|", "\\|")


def report(config: dict, a: Analysis, pages: list[Page]) -> str:
    listed = [p for p in pages if a.today.get(p.title) or p.path in a.shelf and a.shelf[p.path] != "none"]
    by_title = {p.title: p for p in pages}
    differ = [(t, row, by_title[t].description) for rows in a.rows.values() for t, row in rows
              if t in by_title and _norm(row) != _norm(by_title[t].description)]
    long_ = [p for p in listed if len(_norm(p.description)) > LONG]
    slashed = [p for p in listed if "\\\"" in p.description or "\\'" in p.description]
    empties = [p for p in listed if not p.description.strip()]
    shared = sorted(t for t, n in Counter(p.title for p in pages
                                          if not p.path.startswith(tuple(config["exclude_paths"]))).items() if n > 1)
    counts = Counter(a.shelf.values())
    bullets = lambda items: [f"- {i}" for i in items] or ["- none"]  # noqa: E731
    out = [REPORT_FIRST_LINE, "", "# Bookkeeping migration report", "", "## Stop conditions", *bullets(a.problems), "",
           f"## Rows that differ from their page's description ({len(differ)})", "",
           "| Title | Today's row | Description |", "|---|---|---|",
           *[f"| {_cell(t)} | {_cell(r)} | {_cell(d)} |" for t, r, d in differ], "",
           f"## Descriptions over {LONG} characters ({len(long_)})", *bullets(p.title for p in long_), "",
           f"## Shelf fields to write ({len(a.shelf)})", *bullets(f"{v}: {n}" for v, n in sorted(counts.items())),
           "", *bullets(f"{path} -> {v}" for path, v in sorted(a.shelf.items())), "",
           f"## Descriptions with a backslash before a quote ({len(slashed)})",
           "These would show the backslash in the catalogue.", *bullets(p.title for p in slashed), "",
           f"## Pages with an empty description ({len(empties)})",
           "These block the page's next edit once the wiki is live.", *bullets(p.title for p in empties), "",
           f"## Titles shared by two or more pages ({len(shared)})", *bullets(shared), "",
           "## Regions that will get empty markers", *bullets(a.empty), "",
           f"## Headings with a count removed ({len(a.headings)})",
           *bullets(f"{rel}: `{old}` -> `{new}`" for rel, old, new in a.headings), "",
           f"## Count lines left for a person to rewrite ({len(a.count_lines)})", *bullets(a.count_lines), ""]
    return "\n".join(out)


def summary(a: Analysis, text: str) -> str:
    n = lambda title: re.search(rf"## {title} \((\d+)\)", text).group(1)  # noqa: E731
    lines = [f"rows that differ from their description: {n('Rows that differ from their page.s description')}",
             f"descriptions over {LONG} characters: {n(f'Descriptions over {LONG} characters')}",
             f"shelf fields to write: {len(a.shelf)}", f"stop conditions: {len(a.problems)}",
             f"count lines left for a person: {len(a.count_lines)}"]
    return "\n".join(lines + [f"  STOP {p}" for p in a.problems])


def _load_texts(root: Path, config: dict) -> dict[str, str]:
    rels = {f.relative_to(root).as_posix() for f in [root / "wiki/index.md", *(root / "wiki/index").glob("*.md")]
            if f.is_file()} | {r["file"] for r in config["regions"]}
    return {rel: (root / rel).read_text(encoding="utf-8") for rel in sorted(rels) if (root / rel).is_file()}


def _config(root: Path, draft: str | None) -> tuple[dict, str | None]:
    """The live config and None, or the validated draft's config and its text to write."""
    if (root / CONFIG_PATH).is_file():
        return load_config(root), None
    if not draft:
        raise ValueError(f"no {CONFIG_PATH} here: give the draft with --config FILE")
    f = root / draft
    if not f.is_file():
        raise ValueError(f"{draft}: draft config not found")
    raw = f.read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "design").mkdir()
        (Path(tmp) / CONFIG_PATH).write_text(raw, encoding="utf-8")
        try:
            return load_config(Path(tmp)), raw
        except ValueError as e:
            raise ValueError(str(e).replace(CONFIG_PATH, draft)) from None


def _dirty(root: Path) -> list[str]:
    """Uncommitted changes under wiki/ and design/."""
    out = subprocess.run(["git", "status", "--porcelain", "-uall", "--", "wiki", "design"], cwd=root,
                         capture_output=True, text=True, check=True).stdout
    return out.splitlines()


def apply(root: Path, config: dict, raw: str | None, a: Analysis, texts: dict[str, str],
          written: list[str]) -> list[str]:
    """Write everything computed in analysis; every path written is added to `written`."""
    def put(rel: str, text: str) -> None:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
        written.append(rel)
    for rel, text in a.new_pages.items():
        put(rel, text)
    for rel, text in a.new_texts.items():
        if text != texts[rel]:
            put(rel, text)
    if raw is not None:
        put(CONFIG_PATH, raw)
    return rebuild(root)


def main(argv: list[str] | None = None, root: Path | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--report", action="store_true", help="write the report; change nothing else")
    mode.add_argument("--apply", action="store_true", help="migrate (does not commit)")
    ap.add_argument("--config", help="draft config, used when design/bookkeeping.json is absent")
    ap.add_argument("--out", help="where --report writes (default: the temp folder, outside the wiki)")
    args = ap.parse_args(argv)
    root = Path(root or Path(__file__).resolve().parent.parent)
    try:
        out_path = Path(args.out) if args.out else (
            Path(tempfile.gettempdir()) / f"{root.name}-bookkeeping-migration-report.md")
        if args.report and root.resolve() in (out_path.resolve(), *out_path.resolve().parents):
            print(f"{out_path}: the report holds private titles, so it cannot go inside the wiki. Choose another path.")
            return 1
        config, raw = _config(root, args.config)
        if args.apply and (dirty := _dirty(root)):
            print("not migrated: the wiki has unsaved changes, and a failed migration could not be undone cleanly. "
                  "Save or undo these first:\n" + "\n".join(f"  {d}" for d in dirty))
            return 1
        texts = _load_texts(root, config)
        pages = read_pages(root, config)
        a = analyze(config, texts, pages, {p.path: (root / p.path).read_text(encoding="utf-8") for p in pages})
        if args.report:
            text = report(config, a, pages)
            out_path.write_text(text, encoding="utf-8")
            print(summary(a, text) + f"\nfull report: {out_path}")
            return 0
        if a.problems:
            print("not migrated, nothing changed:\n" + "\n".join(f"  {p}" for p in a.problems))
            return 1
    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as e:
        print(e)
        return 1
    written: list[str] = []
    try:
        print("\n".join(apply(root, config, raw, a, texts, written)))
        return 0
    except Exception as e:  # noqa: BLE001 — whatever failed, say what state the wiki is in
        print(e, file=sys.stderr)
        if not written:
            return 1
        print(f"the wiki was partly changed: {len(written)} files. "
              f"Undo with: git checkout -- wiki design" + (f" && rm -f {CONFIG_PATH}" if raw is not None else ""),
              file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
