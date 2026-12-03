#!/usr/bin/env python3
"""test_search_eval.py — the search scorer counts ranks correctly and fails only when it should.

Built on a fixture wiki, so it does not depend on any wiki's own question set.

Usage:  python3 tools/test_search_eval.py
"""
import json
import os
import pathlib
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import search  # noqa: E402
import search_eval as E  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}" + (f"  — {detail}" if not ok else ""))
    if not ok:
        FAILED.append(name)


def main():
    check("rank of the first expected page is 1-based", E.rank_of(["a", "b", "c"], ["b"]) == 2)
    check("any expected page counts", E.rank_of(["a", "b", "c"], ["c", "a"]) == 1)
    check("no expected page is None", E.rank_of(["a", "b"], ["z"]) is None)

    with tempfile.TemporaryDirectory() as t:
        root = pathlib.Path(t)
        wiki = root / "wiki"
        (wiki / "crm").mkdir(parents=True)
        def page(name, title, body, tier="internal"):
            (wiki / name).write_text(f"---\ntitle: {title}\nvisibility: {tier}\n---\n\n{body}\n",
                                     encoding="utf-8")
        page("salmon.md", "Salmon and river licences", "salmon rivers licence water")
        page("soil.md", "Soil moisture", "soil moisture farms water")
        page("finance.md", "Transition finance facility", "finance facility capital water")
        page("crm/person.md", "A person", "salmon salmon salmon", tier="private")

        saved = (search.WIKI_DIR, E.ROOT)
        try:
            search.WIKI_DIR, E.ROOT = wiki, root
            pages = search.read_pages()
            qs = [{"q": "which licence covers salmon rivers", "expect": ["wiki/salmon.md"]},
                  {"q": "soil moisture on farms", "expect": ["wiki/soil.md"]},
                  {"q": "capital facility", "expect": ["wiki/finance.md"]},
                  {"q": "zzqq nothing", "expect": ["wiki/soil.md"]},
                  {"q": "", "expect": ["wiki/soil.md"]},
                  {"q": "no answer named", "expect": []}]
            r = E.evaluate(qs, pages)
            check("questions without text or an expected page are skipped", r["n"] == 4, str(r["n"]))
            check("Hit@5 counts the three found", abs(r["hit5"] - 0.75) < 1e-9, str(r["hit5"]))
            check("Hit@1 counts the three ranked first", abs(r["hit1"] - 0.75) < 1e-9, str(r["hit1"]))
            check("MRR is the mean of 1/rank, with misses as 0", abs(r["mrr"] - 0.75) < 1e-9, str(r["mrr"]))
            check("the CRM never answers a question",
                  all("crm" not in p for row in r["rows"] for p in row["top"]))
            check("an empty set scores nothing and does not divide by zero",
                  E.evaluate([], pages)["n"] == 0)
            check("a renamed page is reported",
                  E.missing_pages([{"q": "x", "expect": ["wiki/gone.md", "wiki/soil.md"]}]) == ["wiki/gone.md"])

            log = wiki / "log"
            log.mkdir()
            (log / "2026-12-01.md").write_text(
                "## [2026-12-01] query | What licences cover salmon?\n"
                "## [2026-12-01] ingest | A report\n"
                "## [2026-12-02] query  | Where does soil moisture sit?\n", encoding="utf-8")
            d = E.draft(5)
            check("--draft lists only query entries, newest first",
                  d == [("2026-12-02", "Where does soil moisture sit?"),
                        ("2026-12-01", "What licences cover salmon?")], str(d))

            # --check: a baseline above today's score fails, at or below passes.
            qfile = root / "q.json"
            def run_check(base):
                qfile.write_text(json.dumps({"baseline_hit5": base, "questions": qs}), encoding="utf-8")
                sys.argv = ["search_eval.py", "--questions", str(qfile), "--check"]
                return E.main()
            check("--check passes at the baseline", run_check(0.75) == 0)
            check("--check fails below the baseline", run_check(0.80) == 1)
            check("--check passes with no baseline saved",
                  (qfile.write_text(json.dumps({"questions": qs}), encoding="utf-8"),
                   setattr(sys, "argv", ["x", "--questions", str(qfile), "--check"]), E.main())[2] == 0)

            # MUTATION: if the scorer ignored rank, a miss would count as a hit.
            saved_rank = E.rank_of
            try:
                E.rank_of = lambda ranked, expect: 1
                check("MUTATION — a scorer that ignores rank scores every question a hit",
                      E.evaluate(qs, pages)["hit5"] == 1.0)
            finally:
                E.rank_of = saved_rank
        finally:
            search.WIKI_DIR, E.ROOT = saved

    print()
    if FAILED:
        print(f"{len(FAILED)} check(s) failed: {', '.join(FAILED)}")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
