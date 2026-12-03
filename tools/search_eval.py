#!/usr/bin/env python3
"""search_eval.py — how often does search put the right page in its top five?

## Why this exists

Agreed by Gurden on 3 December 2026, from "Above the harness" (oyayla.com). That article
measured its search on 42 fixed questions before changing anything, and found a slower
pipeline that scored lower. `test_search.py` guards a few known routings. It cannot say
how good search is on a real corpus, so nobody could tell whether search needs to change.

This scores `search.py` against a fixed question set kept in each wiki:
`design/search-questions.json`. Each question names the page or pages a good answer
starts from. The scores are:

  * Hit@1 and Hit@5: the share of questions with a right page first, or in the top five.
  * MRR: the mean of 1/rank of the first right page (0 when it is not in the top ten).

## Why it does not run in GitHub's checks

It measures, it does not gate a page. A page change can move the score for good reasons,
and every job costs GitHub minutes (`.claude/rules/pushing.md`). Run it here, before and
after a change to `search.py`, and compare. `--check` fails only when Hit@5 falls below the
`baseline_hit5` saved in the question set, for use before saving a change to search.

## Writing the question set

Questions are in the owner's words, as they would ask them. Do not copy a page's title or
description into its question: that measures string matching, not search. `--draft` lists
the questions the log records (`## [date] query | ...`) as a starting point. Someone still
has to name the right pages, and the owner should read the set once.

    python3 tools/search_eval.py                    # score, list the misses
    python3 tools/search_eval.py --check            # exit 1 if Hit@5 is below the baseline
    python3 tools/search_eval.py --save-baseline    # record today's Hit@5 as the baseline
    python3 tools/search_eval.py --draft 20         # candidate questions from the log
    python3 tools/search_eval.py --json             # the scores as JSON

The file's shape:

    {"baseline_hit5": 0.8,
     "questions": [{"q": "how do we price recovery margin?",
                    "expect": ["wiki/muga-recovery-margin.md"],
                    "by": "Claude, 2026-12-03"}]}
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import search  # noqa: E402

ROOT = HERE.parent
QUESTIONS = ROOT / "design" / "search-questions.json"
LOG_Q = re.compile(r"^##\s*\[(\d{4}-\d{2}-\d{2})\]\s*query[^|]*\|\s*(.+?)\s*$", re.MULTILINE)


def load(path: pathlib.Path) -> dict:
    if not path.exists():
        return {"questions": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data.get("questions"), list):
        raise SystemExit(f"error: {path.relative_to(ROOT)} has no 'questions' list")
    return data


def rank_of(ranked: list[str], expect: list[str]) -> int | None:
    """1-based rank of the first expected page in `ranked`, or None."""
    for i, path in enumerate(ranked, 1):
        if path in expect:
            return i
    return None


def evaluate(questions: list[dict], pages: list[dict]) -> dict:
    rows = []
    for item in questions:
        q, expect = item.get("q", ""), item.get("expect") or []
        if not q or not expect:
            continue
        ranked = [str(pg["path"].relative_to(ROOT)) for _, pg in search.score(pages, q)[:10]]
        rows.append({"q": q, "expect": expect, "rank": rank_of(ranked, expect), "top": ranked[:3]})
    n = len(rows)
    if not n:
        return {"n": 0, "hit1": 0.0, "hit5": 0.0, "mrr": 0.0, "rows": []}
    hit = lambda k: sum(1 for r in rows if r["rank"] and r["rank"] <= k) / n
    mrr = sum(1 / r["rank"] for r in rows if r["rank"]) / n
    return {"n": n, "hit1": hit(1), "hit5": hit(5), "mrr": mrr, "rows": rows}


def missing_pages(questions: list[dict]) -> list[str]:
    """Expected pages that do not exist: a renamed page makes its question unanswerable."""
    gone = []
    for item in questions:
        for p in item.get("expect") or []:
            if not (ROOT / p).exists():
                gone.append(p)
    return sorted(set(gone))


def draft(n: int) -> list[tuple[str, str]]:
    found = []
    for f in sorted((ROOT / "wiki" / "log").glob("*.md"), reverse=True):
        for m in LOG_Q.finditer(f.read_text(encoding="utf-8", errors="ignore")):
            found.append((m.group(1), m.group(2)))
    found.sort(reverse=True)
    return found[:n]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--questions", type=pathlib.Path, default=QUESTIONS)
    ap.add_argument("--check", action="store_true", help="exit 1 if Hit@5 is below the baseline")
    ap.add_argument("--save-baseline", action="store_true", help="record today's Hit@5 as the baseline")
    ap.add_argument("--draft", type=int, metavar="N", help="list N candidate questions from the log")
    ap.add_argument("--json", action="store_true", help="print the scores as JSON")
    args = ap.parse_args()

    if args.draft:
        for date, q in draft(args.draft):
            print(f"{date}  {q}")
        return 0

    data = load(args.questions)
    rel = args.questions.relative_to(ROOT) if args.questions.is_relative_to(ROOT) else args.questions
    if not data["questions"]:
        print(f"No question set yet at {rel}. Run --draft 20 for candidates, then name the right pages.")
        return 0

    gone = missing_pages(data["questions"])
    # The owner's own search: everything but the CRM, as search.py does by default.
    result = evaluate(data["questions"], search.read_pages())

    if args.json:
        print(json.dumps({k: v for k, v in result.items()}, indent=2))
    else:
        print(f"{result['n']} questions, from {rel}")
        print(f"  Hit@1  {result['hit1']:.0%}")
        print(f"  Hit@5  {result['hit5']:.0%}")
        print(f"  MRR    {result['mrr']:.2f}")
        misses = [r for r in result["rows"] if not r["rank"] or r["rank"] > 5]
        if misses:
            print(f"\nNot in the top five ({len(misses)}):")
            for r in misses:
                where = f"rank {r['rank']}" if r["rank"] else "not in the top ten"
                print(f"  - {r['q']}  ({where})")
                print(f"      expected {', '.join(r['expect'])}")
                print(f"      got      {', '.join(r['top']) or 'nothing'}")
        if gone:
            print(f"\nExpected pages that no longer exist ({len(gone)}): {', '.join(gone)}")

    if args.save_baseline:
        data["baseline_hit5"] = round(result["hit5"], 4)
        args.questions.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"\nbaseline_hit5 saved: {data['baseline_hit5']:.0%}")

    if args.check:
        base = data.get("baseline_hit5")
        if base is None:
            print("\nno baseline_hit5 saved yet: run --save-baseline once the set is reviewed")
            return 0
        if gone:
            print("\nFAIL: the question set names pages that no longer exist; fix the set first")
            return 1
        if result["hit5"] + 1e-9 < base:
            print(f"\nFAIL: Hit@5 {result['hit5']:.0%} is below the baseline {base:.0%}")
            return 1
        print(f"\nHit@5 {result['hit5']:.0%} is at or above the baseline {base:.0%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
