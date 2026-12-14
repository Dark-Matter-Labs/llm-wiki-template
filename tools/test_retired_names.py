#!/usr/bin/env python3
"""test_retired_names.py — a retired name in prose is found, and history, quotations and data are not.

house-rules: ignore-file
name-check: ignore-file

    python3 tools/test_retired_names.py

The properties that matter: the shared rows and the wiki's own both load; a malformed row stops the tool; a use
in prose is found; blockquotes, quotation marks, links, URLs, raw/ citations, page details, the log and a line
that records the rename are left alone; only_with limits a row to its context; the baseline lets today's uses
through and flags a new one; --check never fails; debt_registers.py counts the baseline.
"""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import debt_registers as D  # noqa: E402
import retired_names as R  # noqa: E402

FAILS = []


def check(label, cond):
    print(("ok    " if cond else "FAIL  ") + label)
    if not cond:
        FAILS.append(label)


def build(root: pathlib.Path, shared: list, local: list | None, pages: dict):
    (root / "design").mkdir(parents=True)
    (root / "tools").mkdir()
    (root / "design" / "retired-names.json").write_text(json.dumps({"rows": shared}))
    if local is not None:
        (root / "design" / "retired-names.local.json").write_text(json.dumps({"rows": local}))
    for rel, text in pages.items():
        p = root / "wiki" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)


ROW = {"old": r"\bCooling Cities\b", "new": "Heat Cohort", "kind": "name"}
PAGE = "\n".join([
    "---", "title: Heat", "tags: [Cooling Cities]", "---",
    "We run Cooling Cities in Madrid.",                       # 5: a use
    "> Cooling Cities was the plan.",                         # blockquote
    'She said "Cooling Cities" twice.',                       # quotation
    "See [[Cooling Cities]] and https://x.org/Cooling Cities",  # link and URL
    "Renamed from Cooling Cities in 2026.",                   # history
    "Cooling Cities again.",                                  # 10: a use
])


def main() -> int:
    with tempfile.TemporaryDirectory() as t:
        root = pathlib.Path(t)
        build(root, [ROW], [{"old": "(?i)backbone", "new": "orchestration", "kind": "definition",
                             "only_with": "governed"}],
              {"a.md": PAGE, "log/2026-12-09.md": "Cooling Cities renamed.\nCooling Cities.",
               "b.md": "The backbone is independently governed.\nA backbone alone."})
        rows = R.load_rows(root)
        check("shared and local rows both load", len(rows) == 2)
        found = R.gather(root, rows)
        a = [h["line"] for h in found if h["page"] == "wiki/a.md"]
        check("prose uses found, everything else left alone", a == [5, 10])
        check("the log is never scanned", not any("log" in h["page"] for h in found))
        b = [h["line"] for h in found if h["page"] == "wiki/b.md"]
        check("only_with limits a row to its context, and (?i) ignores case", b == [1])

        check("no baseline: every use is new", len(R.new_uses(found, R.load_baseline(root))) == 3)
        R.main(["--root", t, "--update-baseline"])
        check("after the baseline, nothing is new", R.new_uses(found, R.load_baseline(root)) == [])
        (root / "wiki" / "a.md").write_text(PAGE + "\nCooling Cities a third time.")
        new = R.new_uses(R.gather(root, rows), R.load_baseline(root))
        check("a further use on the same page is new", [h["line"] for h in new] == [11])
        check("--check never fails", R.main(["--root", t, "--check"]) == 0)
        doc = json.loads((root / "tools" / "names-baseline.json").read_text())
        check("debt_registers.py counts the baseline", len(D.entries_of(doc)) == 2)

    with tempfile.TemporaryDirectory() as t:
        build(pathlib.Path(t), [{"old": "(", "new": "x", "kind": "name"}], None, {})
        try:
            R.load_rows(pathlib.Path(t))
            check("a malformed pattern stops the tool", False)
        except SystemExit as e:
            check("a malformed pattern stops the tool", "not a valid pattern" in str(e))

    print(f"\n{len(FAILS)} failure(s)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
