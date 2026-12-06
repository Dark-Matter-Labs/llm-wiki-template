#!/usr/bin/env python3
"""cite_counts.py — which pages answers actually cite, and which nobody has cited or linked for a long time.

    python3 tools/cite_counts.py                   # the most cited pages, and when counting began
    python3 tools/cite_counts.py --dormancy        # pages for a person to consider retiring (90 days)
    python3 tools/cite_counts.py --dormancy 120    # a longer window
    python3 tools/cite_counts.py --json

## Why this exists

Dormancy here was judged from edits alone: `lint` proposed pages whose body had not changed, with low confidence and
one inbound link or fewer. An edit says a page was worked on. It does not say anyone used it. Harbor's essay on team
LLM wikis ("Karpathy's LLM wiki: how it works and what teams add", gethrbr.com, read 6 December 2026) argues that a
shared wiki needs a count of the pages agents actually use, "without a count, nobody knows which pages matter, or
which to delete", and warns in the same breath that "a read count is not a truth signal". Gurden asked for it the
same day.

## How the count is made

The `query` skill ends each answer's log entry with one line naming the pages the answer cited:

    ## [2026-12-06] query | What does the wiki say about bioregional finance?
    cited: bioregional-cognition, abundanxe-bond, crm/never-counted

A page is named by its path under `wiki/` without `.md`, or by its exact title. This tool reads only those lines.

**It counts pages, never people.** In a commons the log heading may say who asked, and this tool never reads the
heading's text. Nothing it prints or writes joins a page to a person (CLAUDE.md, "Knowledge, not surveillance").

## What a dormancy candidate is

All three: no answer has cited it in the window, no page links to it, and its body has not changed in the window.
It is a proposal for a person. **Only a human sets `status: dormant`.** A count says what is used, not what is
true, so a cited page is not thereby right and an uncited one is not thereby wrong.

Counting began when the first `cited:` line was written. Until the window has passed since then, "never cited" means
"counted for too short a time", so the tool says so and proposes nothing.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import export  # noqa: E402

DAY_FILE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.md$")
HEADING = re.compile(r"^## \[(\d{4}-\d{2}-\d{2})\]\s*([a-z-]+)\s*\|")
CITED = re.compile(r"^cited:\s*(.*)$", re.I)
#: Pages that are never candidates: the navigation, the log, the contacts and the overview.
SKIP_TOP = {"log", "crm", "index"}
SKIP_SLUGS = {"index", "log", "overview"}


def _clean(name: str) -> str:
    name = name.strip().strip("`").strip()
    name = re.sub(r"^\[\[|\]\]$", "", name).split("|")[0].strip()
    if name.startswith("wiki/"):
        name = name[5:]
    return name[:-3] if name.endswith(".md") else name


def read_cites(root: pathlib.Path) -> list[tuple[str, str]]:
    """[(date, name)] for every page named on a `cited:` line under a query entry, oldest day first."""
    out = []
    logdir = root / "wiki" / "log"
    for f in sorted(logdir.glob("*.md")) if logdir.is_dir() else []:
        if not DAY_FILE.match(f.name):
            continue
        op, day = None, None
        for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
            h = HEADING.match(line)
            if h:
                day, op = h.group(1), h.group(2)
                continue
            if line.startswith("## "):
                op = None
                continue
            c = CITED.match(line.strip())
            if c and op == "query" and day:
                out += [(day, n) for n in (_clean(x) for x in c.group(1).split(",")) if n and n.lower() != "none"]
    return out


def tally(cites, nodes: dict) -> tuple[dict, list[str]]:
    """({slug: {"count", "first", "last"}}, names that match no page). A title is mapped to its page's slug."""
    by_title = {str(n.get("title")): s for s, n in nodes.items()}
    counts, unknown = {}, []
    for day, name in cites:
        slug = name if name in nodes else by_title.get(name)
        if not slug:
            unknown.append(name)
            continue
        c = counts.setdefault(slug, {"count": 0, "first": day, "last": day})
        c["count"] += 1
        c["first"], c["last"] = min(c["first"], day), max(c["last"], day)
    return counts, unknown


def _git(root, *args):
    p = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return p.stdout if p.returncode == 0 else ""


def _body(text: str) -> str:
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            return parts[2]
    return text


def body_changed_on(root: pathlib.Path, rel: str) -> str | None:
    """The date the page's body last changed; a frontmatter-only commit does not count (staleness.py's rule)."""
    revs = [r.split() for r in _git(root, "log", "--format=%H %ad", "--date=short", "--", rel).splitlines() if r]
    newest, prev = None, None
    for sha, day in revs:
        body = _body(_git(root, "show", f"{sha}:{rel}"))
        if prev is not None and body != prev:
            return newest
        prev, newest = body, day
    return newest


def candidates(root: pathlib.Path, nodes: dict, counts: dict, days: int, today: dt.date) -> list[dict]:
    cutoff = (today - dt.timedelta(days=days)).isoformat()
    out = []
    for slug, n in sorted(nodes.items()):
        if slug in SKIP_SLUGS or slug.split("/")[0] in SKIP_TOP or n.get("status") == "dormant":
            continue
        last = counts.get(slug, {}).get("last")
        if (last and last >= cutoff) or n.get("inbound_links"):
            continue
        changed = body_changed_on(root, f"wiki/{slug}.md")
        if changed and changed >= cutoff:
            continue
        out.append({"slug": slug, "title": n.get("title"), "last_cited": last, "body_changed": changed,
                    "visibility": n.get("visibility")})
    return out


def gather(root: pathlib.Path = ROOT, dormancy: int | None = None, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    nodes = export.build_nodes(str(root / "wiki"))[0] if (root / "wiki").is_dir() else {}
    cites = read_cites(root)
    counts, unknown = tally(cites, nodes)
    began = min((d for d, _ in cites), default=None)
    m = {"today": today.isoformat(), "counting_began": began, "cites": len(cites), "pages_cited": len(counts),
         "top": sorted(({"slug": s, **c} for s, c in counts.items()), key=lambda r: (-r["count"], r["slug"]))[:10],
         "unknown": sorted(set(unknown))}
    if dormancy is not None:
        ready = began and (today - dt.date.fromisoformat(began)).days >= dormancy
        m["dormancy"] = {"days": dormancy, "informative": bool(ready),
                         "from": ((dt.date.fromisoformat(began) + dt.timedelta(days=dormancy)).isoformat()
                                  if began else None),
                         "candidates": candidates(root, nodes, counts, dormancy, today) if ready else []}
    return m


def render(m: dict) -> str:
    if not m["counting_began"]:
        out = ["No answer has recorded its cited pages yet. The query skill adds a `cited:` line to each log entry."]
    else:
        out = [f"{m['cites']} citation(s) of {m['pages_cited']} page(s), counted since {m['counting_began']}.", ""]
        out += [f"  {r['count']:4d}  last {r['last']}  {r['slug']}" for r in m["top"]]
    if m["unknown"]:
        out += ["", f"Named on a cited line but matching no page: {', '.join(m['unknown'][:10])}"]
    d = m.get("dormancy")
    if d:
        out.append("")
        if not d["informative"]:
            out.append(f"Dormancy: not informative yet. Counting needs {d['days']} days of history"
                       + (f"; proposals start on {d['from']}." if d["from"] else ", and it has not started."))
        else:
            out.append(f"{len(d['candidates'])} page(s) not cited, not linked and not changed in {d['days']} days."
                       " For a person to consider; only a person sets status: dormant.")
            out += [f"  {c['slug']}  (body changed {c['body_changed'] or 'unknown'})" for c in d["candidates"]]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Pages answers cite, and pages nobody cites or links.")
    ap.add_argument("--dormancy", nargs="?", const=90, type=int, metavar="DAYS")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--root", default=str(ROOT), help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    m = gather(pathlib.Path(a.root), dormancy=a.dormancy)
    print(json.dumps(m, indent=2, ensure_ascii=False) if a.json else render(m))
    return 0


if __name__ == "__main__":
    sys.exit(main())
