#!/usr/bin/env python3
"""test_debt_registers.py — the oldest known problem comes first, and nothing decided comes back.

    python3 tools/test_debt_registers.py

The properties that matter: an entry is dated by the commit that added it, not by the register's start; an entry
already in the first visible version is "before" that day; a kept or permanent entry is never listed; the prose
register is counted and never listed; drift is listed only in the wiki the shared layer is copied from; and the
total four weeks ago is read from history, or said to be unknown.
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
import debt_registers as D  # noqa: E402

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


def write(root, rel, doc):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def commit(root, msg, date):
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", msg, date=date)


def make(source=True):
    root = pathlib.Path(tempfile.mkdtemp()) / "alba-llm-wiki"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "remote", "add", "origin", "https://github.com/Org/alba-llm-wiki.git")
    write(root, "design/shared-layer.json", {"source": "alba-llm-wiki" if source else "other-wiki"})
    write(root, "tools/sources-baseline.json", {"recorded": "2026-01-01", "absent": ["raw/old.pdf"]})
    write(root, "tools/drift-baseline.json", {"drifted": [
        {"path": "design/federation.json", "per_repo": True, "reason": "CORRECT AND PERMANENT"},
        {"path": "tools/x.py", "versions": 2}]})
    write(root, "tools/prose-baseline.json", {"files": {"wiki/a.md": {"emdash": 3}, "wiki/b.md": {"emdash": 0}}})
    commit(root, "first", "2026-10-01")
    write(root, "tools/sources-baseline.json",
          {"recorded": "2026-01-01", "absent": ["raw/old.pdf", "raw/mid.pdf", "raw/kept.pdf", "raw/new.pdf"]})
    commit(root, "more", "2026-11-20")
    write(root, "tools/sources-baseline.json",
          {"recorded": "2026-01-01", "absent": ["raw/new.pdf", "raw/old.pdf", "raw/mid.pdf", "raw/kept.pdf"]})
    commit(root, "reorder only", "2026-12-01")
    write(root, "design/registers-kept.json", {"kept": [{"register": "sources", "entry": "raw/kept.pdf",
                                                         "reason": "Lives in another wiki", "by": "Alba",
                                                         "date": "2026-12-02"}]})
    commit(root, "kept", "2026-12-02")
    return root


def main() -> int:
    today = dt.date(2026, 12, 6)
    root = make()
    m = D.gather(root, oldest=10, today=today)
    order = [(c["register"], c["entry"]) for c in m["oldest"]]
    check("the entry in the first version comes first, marked as before that day",
          order[0] == ("sources", "raw/old.pdf") and m["oldest"][0]["before"]
          and m["oldest"][0]["since"] == "2026-10-01", order)
    check("drift ties with it and follows it", order[1] == ("drift", "tools/x.py"), order)
    check("an entry is dated by the commit that added it, not by a reorder",
          [c["since"] for c in m["oldest"] if c["entry"] in ("raw/mid.pdf", "raw/new.pdf")] == ["2026-11-20"] * 2
          and not any(c["before"] for c in m["oldest"][2:]), m["oldest"])
    check("a kept entry is never listed", ("sources", "raw/kept.pdf") not in order)
    check("a permanent drift entry is never listed", ("drift", "design/federation.json") not in order)
    check("prose is counted and never listed",
          not any(r == "prose" for r, _ in order)
          and next(r for r in m["registers"] if r["register"] == "prose")["open"] == 1)
    regs = {r["register"]: r for r in m["registers"]}
    check("kept counts include the kept and the permanent", regs["sources"]["kept"] == 1 and regs["drift"]["kept"] == 1)
    check("open counts only what can be decided", m["open"] == 4 and m["to_decide"] == 4, m["open"])
    check("four weeks ago is read from history (two sources then, one drift)",
          m["weeks_ago"] == 2 and regs["sources"]["weeks_ago"] == 1, (m["weeks_ago"], regs["sources"]["weeks_ago"]))
    early = D.gather(root, today=dt.date(2026, 10, 15))
    check("too little history says unknown, never zero", early["weeks_ago"] is None, early["weeks_ago"])

    other = make(source=False)
    m2 = D.gather(other, oldest=10, today=today)
    check("drift is counted, not listed, outside the shared layer's source",
          not any(c["register"] == "drift" for c in m2["oldest"])
          and next(r for r in m2["registers"] if r["register"] == "drift")["open"] == 1)

    bare = pathlib.Path(tempfile.mkdtemp())
    m3 = D.gather(bare, today=today)
    check("a wiki with no registers reports nothing to decide", m3["open"] == 0 and m3["oldest"] == [])

    check("render names the choices", "choices: add the file to raw/" in D.render(m))
    print("\nall checks passed" if not FAILED else f"\n{len(FAILED)} check(s) failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
