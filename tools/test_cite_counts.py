#!/usr/bin/env python3
"""test_cite_counts.py — pages are counted from cited lines only, and dormancy waits for enough history.

    python3 tools/test_cite_counts.py

Properties: a `cited:` line counts only under a query entry; a title maps to its page; nothing from the heading (where
a commons writes who asked) reaches the output; a page cited, linked or edited in the window is not a candidate; a
dormant page is never proposed again; and before the window has passed since counting began, nothing is proposed.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cite_counts as C  # noqa: E402

FAILED = []


def check(label, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}" + (f"  — {detail}" if not cond and detail else ""))
    if not cond:
        FAILED.append(label)


def git(root, *args, date=None):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@t")
    if date:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = f"{date}T12:00:00"
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, env=env)


def page(root, slug, title, body="Text.", status=None):
    p = root / "wiki" / f"{slug}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    extra = f"status: {status}\n" if status else ""
    p.write_text(f"---\ntype: concept\ntitle: {title}\nvisibility: internal\n{extra}---\n\n{body}\n", encoding="utf-8")


def make():
    root = pathlib.Path(tempfile.mkdtemp())
    git(root, "init", "-q")
    page(root, "used", "Used Page")
    page(root, "linked", "Linked Page")
    page(root, "linker", "Linker", body="See [[Linked Page]].")
    page(root, "forgotten", "Forgotten Page")
    page(root, "edited", "Edited Page")
    page(root, "retired", "Retired Page", status="dormant")
    page(root, "crm/someone", "Someone")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "pages", date="2026-01-05")
    page(root, "edited", "Edited Page", body="New text.")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "edit", date="2026-04-01")
    page(root, "forgotten", "Forgotten Page II".replace(" II", ""))   # frontmatter-only rewrite: not a body change
    (root / "wiki" / "forgotten.md").write_text((root / "wiki" / "forgotten.md").read_text().replace(
        "visibility: internal", "visibility: internal\nconfidence: low"), encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "frontmatter only", date="2026-04-02")
    log = root / "wiki" / "log"
    log.mkdir(parents=True)
    (log / "2026-01-10.md").write_text(
        "# Log — 2026-01-10\n\n## [2026-01-10] query | Where is X? — asked by Alba Example\n"
        "cited: used, [[Linker]]\n\n## [2026-01-10] ingest | A source\ncited: forgotten\n", encoding="utf-8")
    (log / "2026-03-20.md").write_text(
        "# Log — 2026-03-20\n\n## [2026-03-20] query | And Y?\ncited: wiki/used.md, Nowhere Page\n", encoding="utf-8")
    (log / "2026-03.md").write_text("# March\n\ncited: forgotten\n", encoding="utf-8")
    return root


def main() -> int:
    root = make()
    m = C.gather(root, dormancy=90, today=dt.date(2026, 4, 20))
    top = {r["slug"]: r["count"] for r in m["top"]}
    check("cites under a query count, by slug, path or title", top == {"used": 2, "linker": 1}, top)
    check("a cited line under another kind of entry, or in a month index, does not count", "forgotten" not in top)
    check("a name that matches no page is reported", m["unknown"] == ["Nowhere Page"], m["unknown"])
    check("counting began on the first cited line", m["counting_began"] == "2026-01-10")
    check("nothing from the heading reaches the output", "Alba" not in json.dumps(m))
    cands = [c["slug"] for c in m["dormancy"]["candidates"]]
    check("candidates are uncited in the window, unlinked and unchanged; a page cited before the window counts",
          cands == ["forgotten", "linker"], cands)
    by = {c["slug"]: c for c in m["dormancy"]["candidates"]}
    check("a frontmatter-only change does not save a page", by.get("forgotten", {}).get("body_changed") == "2026-01-05")
    check("an old cite is shown, not hidden", by.get("linker", {}).get("last_cited") == "2026-01-10")
    early = C.gather(root, dormancy=90, today=dt.date(2026, 3, 1))
    check("before the window has passed, nothing is proposed",
          early["dormancy"]["informative"] is False and early["dormancy"]["candidates"] == []
          and early["dormancy"]["from"] == "2026-04-10", early["dormancy"])
    check("render says not informative yet", "not informative yet" in C.render(early))
    empty = C.gather(pathlib.Path(tempfile.mkdtemp()), dormancy=90)
    check("a wiki with no log proposes nothing", empty["dormancy"]["candidates"] == [] and not empty["counting_began"])
    print("\nall checks passed" if not FAILED else f"\n{len(FAILED)} check(s) failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
