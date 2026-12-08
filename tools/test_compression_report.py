#!/usr/bin/env python3
"""test_compression_report.py — the report counts what it says, and leaves out what it says.

    python3 tools/test_compression_report.py

The properties that matter: contributed pages (`origin:`) are counted apart and kept out of the ratio; the CRM,
the log and the index are never counted; pages per source and uncited sources come from `sources:`; a concept
page with one raw/ source or none is listed; a very short page is listed; an unreadable file is reported, not
counted as empty; images are left out; the tool never fails a run.
"""
from __future__ import annotations

import os
import pathlib
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compression_report as C  # noqa: E402

FAILED = []


def check(label, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}" + (f"  — {detail}" if not cond and detail else ""))
    if not cond:
        FAILED.append(label)


def page(typ, sources, body, extra=""):
    return f"---\ntype: {typ}\ntitle: T\n{extra}sources: [{', '.join(sources)}]\n---\n\n{body}\n"


LONG = " ".join(["word"] * 120)


def build(root: pathlib.Path):
    tools = root / "tools"
    tools.mkdir()
    real = pathlib.Path(__file__).resolve().parent
    (tools / "quote_check.py").write_text((real / "quote_check.py").read_text(encoding="utf-8"), encoding="utf-8")
    (root / "raw").mkdir()
    (root / "raw" / "a.md").write_text(" ".join(["src"] * 600), encoding="utf-8")
    (root / "raw" / "b.md").write_text(" ".join(["src"] * 400), encoding="utf-8")
    (root / "raw" / "unused.md").write_text("never cited at all", encoding="utf-8")
    (root / "raw" / "picture.png").write_bytes(b"\x89PNG not text")
    (root / "raw" / "tool.xyz").write_text("odd format", encoding="utf-8")
    w = root / "wiki"
    (w / "crm").mkdir(parents=True)
    (w / "log").mkdir()
    (w / "summary.md").write_text(page("summary", ["raw/a.md", "raw/b.md"], LONG), encoding="utf-8")
    (w / "thin-concept.md").write_text(page("concept", ["raw/a.md"], LONG), encoding="utf-8")
    (w / "solid-concept.md").write_text(page("concept", ["raw/a.md", "raw/b.md"], LONG), encoding="utf-8")
    (w / "stub.md").write_text(page("entity", ["raw/a.md"], "Too short."), encoding="utf-8")
    (w / "given.md").write_text(page("concept", [], LONG, "origin: someone-llm-wiki\n"), encoding="utf-8")
    (w / "crm" / "person.md").write_text(page("entity", [], "x"), encoding="utf-8")
    (w / "log" / "2026-12-08.md").write_text("# Log\n" + LONG, encoding="utf-8")
    (w / "index.md").write_text("# Index\n" + LONG, encoding="utf-8")


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        root = pathlib.Path(d)
        build(root)
        m = C.gather(root)
        names = {p["page"] for p in m["short"]} | {p["page"] for p in m["concept_thin"]}

        check("CRM, log and index are never counted", m["pages"] == 5, f"pages={m['pages']}")
        check("a contributed page is counted apart", m["pages_contributed"] == 1)
        check("contributed words stay out of the ratio", m["wiki_words_contributed"] == 120
              and m["wiki_words"] == 120 * 3 + 2, f"{m['wiki_words']}")
        check("raw words are counted from readable files", m["raw_words"] == 600 + 400 + 4, f"{m['raw_words']}")
        check("an unreadable file is reported, not counted as empty", m["raw_unread"] == 1)
        check("images are left out", m["raw_read"] + m["raw_unread"] == 4)
        check("the ratio is wiki words over raw words", m["ratio"] == round(362 / 1004, 2), f"{m['ratio']}")
        check("an uncited source is counted", m["raw_uncited"] == 2, f"{m['raw_uncited']}")  # unused, xyz (the png is left out)
        check("most cited comes first", m["most_cited"][0] == {"source": "raw/a.md", "pages": 4})
        check("a concept on one source is listed", "wiki/thin-concept.md" in names)
        check("a concept on two sources is not", "wiki/solid-concept.md" not in names)
        check("a contributed concept is not listed", "wiki/given.md" not in names)
        check("a very short page is listed", [p["page"] for p in m["short"]] == ["wiki/stub.md"])
        check("--no-raw skips raw/", "raw_words" not in C.gather(root, with_raw=False))
        check("the report never fails a run", C.main(["--root", str(root)]) == 0)
        check("the report says it is not a fault list", "not a fault list" in C.report(m))

    print(f"\n{'all passed' if not FAILED else f'{len(FAILED)} failed'}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
