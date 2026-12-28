#!/usr/bin/env python3
"""
test_settle_clash.py — prove settle_clash keeps both sides and leaves judgement alone.

The cases are the ones met on 23 December 2026: Robyn's overview version histories, a number
her portfolio overview had left free, shelf rows, evidence rows, a status table where both
sides described the same project, and page details with new sources on each side.

Usage:  python3 tools/test_settle_clash.py
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import settle_clash as S  # noqa: E402

DAY = "23 December 2026"


def clash(draft, saved):
    return f"<<<<<<< HEAD\n{draft}=======\n{saved}>>>>>>> origin/main\n"


def test_history_renumbers_only_a_used_number():
    text = ("---\n" + clash("timestamp: 2026-12-14\nversion: 2.45\n", "timestamp: 2026-12-22\nversion: 2.47\n") + "---\n\n"
            + clash("**2.45 · 15 December 2026 · Claude**\n- *Content.* Two calls.\n",
                    "**2.47 · 22 December 2026 · Claude**\n- *Content.* Atlas.\n\n**2.46 · 21 December 2026 · Claude**\n- *Content.* X0.\n")
            + "\n**2.45 · 14 December 2026 · Claude**\n- *Content.* Older.\n")
    out, left = S.settle_text("wiki/overview.md", text, DAY)
    assert left == 0, out
    assert "**2.48 · 15 December 2026" in out and "Numbered 2.45 in its draft" in out, out
    assert "version: 2.48" in out and "timestamp: 2026-12-22" in out, out
    assert out.index("**2.48") < out.index("**2.47") < out.index("**2.46") < out.index("**2.45 · 14"), out
    assert "<<<<<<<" not in out


def test_history_keeps_a_number_left_free():
    text = clash("**2.34 · 15 December 2026 · Claude**\n- *Content:* a note.\n",
                 "**2.38 · 22 December 2026 · Claude**\n- *Content:* figures.\n\n**2.37 · 17 December 2026 · Claude**\n- *Content:* slide.\n") \
        + "\n**2.33 · 13 December 2026 · Claude**\n- old\n"
    out, left = S.settle_text("wiki/xco-portfolio-overview.md", text, DAY)
    assert left == 0 and "**2.34 · 15 December" in out and "Numbering" not in out, out
    assert out.index("**2.37") < out.index("**2.34") < out.index("**2.33"), out


def test_list_union_and_catalogue_duplicate():
    text = "# Index\n\n- [[Santiago Q1 Planning]] — saved row\n" + clash(
        "- [[Tayside Check-in]] — new\n- [[Santiago Q1 Planning]] — the draft's row\n",
        "- [[EEA Kick-off]] — saved\n")
    out, left = S.settle_text("wiki/index.md", text, DAY)
    assert left == 0, out
    assert "[[Tayside Check-in]]" in out and "[[EEA Kick-off]]" in out
    assert "the draft's row" not in out, "a page the catalogue already lists is not listed twice"


def test_csv_rows_from_both():
    text = "date,option\n" + clash("2026-12-18,xCO-12,new row\n2026-12-16,xCO-01,shared\n", "2026-12-16,xCO-01,shared\n")
    out, left = S.settle_text("data/impact/evidence-ledger.csv", text, DAY)
    assert left == 0 and out.count("2026-12-16,xCO-01,shared") == 1 and "new row" in out, out


def test_same_table_row_two_ways_is_left():
    text = clash("| Tayside | [[T]] | Workshops now serve the observatory (17 Dec) |\n",
                 "| Tayside | [[T]] | Invitations in January (10 Dec) |\n")
    out, left = S.settle_text("wiki/overview.md", text, DAY)
    assert left == 1 and out == text, "two statuses for one project are a person's call"


def test_details_sources_union_but_other_fields_left():
    text = "---\n" + clash("timestamp: 2026-12-17\nsources: [raw/a.md, raw/b.md]\n",
                           "timestamp: 2026-12-22\nsources: [raw/c.md, raw/a.md]\n") + "---\n"
    out, left = S.settle_text("wiki/madrid.md", text, DAY)
    assert left == 0 and "sources: [raw/c.md, raw/a.md, raw/b.md]" in out and "timestamp: 2026-12-22" in out, out
    text2 = "---\n" + clash('description: "draft words"\ntags: [a]\n', "description: saved words\ntags: [b]\n") + "---\n"
    _, left2 = S.settle_text("wiki/page.md", text2, DAY)
    assert left2 == 1, "a description that differs is left for a person"


def test_dated_sections_follow_the_page_order():
    text = ("## Calls, 19 December 2026\n\n- one\n\n" + clash("### Calls, 18 December 2026\n\n- [[B]]\n",
            "### Calls, 17 December 2026\n\n- [[A]]\n") + "## Calls, 11 December 2026\n\n- old\n")
    out, left = S.settle_text("wiki/index/summaries.md", text, DAY)
    assert left == 0 and out.index("18 December") < out.index("17 December") < out.index("11 December"), out
    up = ("## From the calls, 10 December 2026\n\nx\n\n" + clash("## From the calls, 18 December 2026\n\nDraft.\n",
          "## From the calls, 17 December 2026\n\nSaved.\n"))
    out2, left2 = S.settle_text("wiki/budget.md", up, DAY)
    assert left2 == 0 and out2.index("17 December") < out2.index("18 December"), out2
    out3, left3 = S.settle_text("wiki/x.md", clash("", "### Calls, 15 December 2026\n\n- [[M]]\n"), DAY)
    assert left3 == 0 and "[[M]]" in out3, out3


def test_a_section_that_runs_on_past_the_clash_is_left():
    text = clash("## Facility starts (16 December 2026)\n\n- draft\n\n## Visit week (26 November 2026)\n",
                 "## After the visit (16 December 2026)\n") + "\nSaved body that belongs to its heading.\n"
    out, left = S.settle_text("wiki/santiago.md", text, DAY)
    assert left == 1 and out == text, "the saved heading's text runs on past the clash"


def test_prose_is_left():
    text = clash("A paragraph the draft wrote.\n", "A paragraph the saved side wrote.\n")
    out, left = S.settle_text("wiki/page.md", text, DAY)
    assert left == 1 and out == text


def test_end_to_end_in_a_repository():
    with tempfile.TemporaryDirectory() as d:
        run = lambda *a: subprocess.run(a, cwd=d, capture_output=True, text=True, check=False)
        run("git", "init", "-q", "-b", "main"); run("git", "config", "user.email", "t@example.org"); run("git", "config", "user.name", "t")
        p = Path(d)
        (p / "wiki/log").mkdir(parents=True)
        (p / "wiki/log/2026-12.md").write_text("# December\n")
        (p / "wiki/index.md").write_text("# Index\n\n- [[A]]\n")
        (p / "wiki/page.md").write_text("Base text.\n")
        run("git", "add", "-A"); run("git", "commit", "-qm", "base")
        run("git", "checkout", "-qb", "draft")
        (p / "wiki/log/2026-12.md").write_text("# December\n- draft day\n")
        (p / "wiki/index.md").write_text("# Index\n\n- [[A]]\n- [[Draft page]]\n")
        (p / "wiki/page.md").write_text("Draft text.\n")
        run("git", "commit", "-qam", "draft")
        run("git", "checkout", "-q", "main")
        (p / "wiki/log/2026-12.md").write_text("# December\n- saved day\n")
        (p / "wiki/index.md").write_text("# Index\n\n- [[A]]\n- [[Saved page]]\n")
        (p / "wiki/page.md").write_text("Saved text.\n")
        run("git", "commit", "-qam", "saved")
        run("git", "checkout", "-q", "draft"); run("git", "merge", "-q", "main")
        r = subprocess.run([sys.executable, os.path.abspath(S.__file__), "--day", DAY], cwd=d, capture_output=True, text=True)
        assert r.returncode == 1, r.stdout + r.stderr
        assert "LEFT" in r.stdout and "wiki/page.md" in r.stdout, r.stdout
        assert (p / "wiki/log/2026-12.md").read_text() == "# December\n- saved day\n"
        idx = (p / "wiki/index.md").read_text()
        assert "[[Draft page]]" in idx and "[[Saved page]]" in idx and "<<<<<<<" not in idx, idx
        assert "<<<<<<<" in (p / "wiki/page.md").read_text(), "prose stays for a person"
        left = run("git", "diff", "--name-only", "--diff-filter=U").stdout.split()
        assert left == ["wiki/page.md"], left


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("ok  ", t.__name__)
    print(f"all {len(tests)} pass")
