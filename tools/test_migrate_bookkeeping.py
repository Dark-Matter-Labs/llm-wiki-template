#!/usr/bin/env python3
"""test_migrate_bookkeeping.py — the one-time migration of tools/migrate_bookkeeping.py.

  python3 tools/test_migrate_bookkeeping.py
"""

import contextlib
import io
import json
import pathlib
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from migrate_bookkeeping import main  # noqa: E402

FAILED = []
TMP = tempfile.TemporaryDirectory()
COUNTER = [0]

DRAFT = {"regions": [
    {"name": "entities", "file": "wiki/index.md", "heading": "## Entities", "types": ["entity"]},
    {"name": "concepts", "file": "wiki/index/concepts.md", "types": ["concept"]},
    {"name": "overview-synthesis", "file": "wiki/index/overview-synthesis.md", "types": ["synthesis"]},
    {"name": "summaries", "file": "wiki/index/summaries.md", "types": ["summary"]}],
    "exclude_paths": ["wiki/crm/"]}

ROUTER = """# Wiki Index

Covers 3 concepts and 2 entities.

## Entities (2)

- [[Ent One]] — Entity one.
- [[Ent Two]] — Entity two.

## Concepts (3)

→ **[Concepts](index/concepts.md)** · 3 pages
"""
CONCEPTS = """# Concepts — full catalogue

Header prose.

- [[Con One]] — Concept one.
- [[Con Two]] — Hand written text that differs.
- [[Con Three]]: Concept three.
"""
OVERVIEW = "# Overview\n\n- [[Odd Concept]] — Odd.\n- [[Syn One]] — Synthesis one.\n"
SUMMARIES = "# Summaries\n\n- [[Sum One]] — Summary one.\n"


def check(label, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}" + (f"  — {detail}" if not cond and detail else ""))
    if not cond:
        FAILED.append(label)


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                          cwd=cwd, capture_output=True, text=True, check=True).stdout


def put(root, rel, text):
    f = root / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)


def page(root, rel, title, typ, desc, extra=""):
    put(root, rel, f'---\ntype: {typ}\ntitle: {title}\ndescription: {desc}\nstatus: draft\n{extra}---\n\nBody.\n')


def commit(root):
    git(root, "add", "-A")
    git(root, "commit", "-m", "work")


def fixture(interleave=False):
    COUNTER[0] += 1
    root = pathlib.Path(TMP.name) / f"w{COUNTER[0]}"
    root.mkdir()
    git(root, "init", "-b", "main")
    put(root, "draft.json", json.dumps(DRAFT))
    put(root, "wiki/index.md", ROUTER)
    put(root, "wiki/index/concepts.md",
        CONCEPTS.replace("- [[Con Two]]", "Prose between rows.\n- [[Con Two]]") if interleave else CONCEPTS)
    put(root, "wiki/index/overview-synthesis.md", OVERVIEW)
    put(root, "wiki/index/summaries.md", SUMMARIES)
    for n, t in (("ent-one", "Ent One"), ("ent-two", "Ent Two")):
        page(root, f"wiki/{n}.md", t, "entity", t.replace("Ent", "Entity") + ".")
    for n, t in (("con-one", "Con One"), ("con-two", "Con Two"), ("con-three", "Con Three")):
        page(root, f"wiki/{n}.md", t, "concept", f"{t} is described.")
    page(root, "wiki/odd-concept.md", "Odd Concept", "concept", "Odd.")
    page(root, "wiki/syn-one.md", "Syn One", "synthesis", "Synthesis one.")
    page(root, "wiki/sum-one.md", "Sum One", "summary", "Summary one.")
    page(root, "wiki/unlisted.md", "Unlisted", "summary", "Nobody lists me.")
    page(root, "wiki/crm/contacts/x.md", "Contact X", "entity", "A contact.")
    commit(root)
    return root


def migrate(root, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = main(list(args), root)
    return code, out.getvalue()


def report_to(root, *extra):
    """Run --report into a file outside the wiki; return (exit code, output, report text)."""
    COUNTER[0] += 1
    out = pathlib.Path(TMP.name) / f"report{COUNTER[0]}.md"
    code, text = migrate(root, "--report", "--config", "draft.json", "--out", str(out), *extra)
    return code, text, out.read_text() if out.is_file() else ""


def status(root):
    return git(root, "status", "--porcelain", "-uall")


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_text() for p in sorted(root.rglob("*"))
            if p.is_file() and ".git" not in p.relative_to(root).parts}


def titles(text):
    return re.findall(r"^- \[\[([^\]|]+)", text, re.M)


def listed(root):
    """{(title, region)} read straight from today's catalogue files."""
    router = (root / "wiki/index.md").read_text()
    section = router.split("## Entities", 1)[1].split("\n## ", 1)[0]
    found = {(t, "entities") for t in titles(section)}
    for name in ("concepts", "overview-synthesis", "summaries"):
        found |= {(t, name) for t in titles((root / f"wiki/index/{name}.md").read_text())}
    return found


def field(root, rel, name):
    m = re.search(rf"^{name}:[ \t]*(.*)$", (root / rel).read_text().split("\n---", 1)[0], re.M)
    return m.group(1) if m else ""


def test_apply_keeps_membership_and_placement():
    root = fixture()
    before = listed(root)
    code, _ = migrate(root, "--apply", "--config", "draft.json")
    check("apply exits 0", code == 0)
    check("membership and placement unchanged", listed(root) == before, f"{sorted(before ^ listed(root))}")
    check("rows rebuilt from descriptions", "- [[Con Two]] — Con Two is described." in
          (root / "wiki/index/concepts.md").read_text())
    check("config written", (root / "design/bookkeeping.json").is_file())
    check("regions marked", "<!-- generated:entities -->" in (root / "wiki/index.md").read_text())


def test_apply_writes_shelf_fields():
    root = fixture()
    migrate(root, "--apply", "--config", "draft.json")
    check("odd concept shelved", field(root, "wiki/odd-concept.md", "shelf") == "overview-synthesis")
    check("unlisted summary is none", field(root, "wiki/unlisted.md", "shelf") == "none")
    check("excluded page left alone", field(root, "wiki/crm/contacts/x.md", "shelf") == "")
    check("default page needs no field", field(root, "wiki/con-one.md", "shelf") == "")
    check("page body untouched", (root / "wiki/odd-concept.md").read_text().endswith("---\n\nBody.\n"))


def test_apply_strips_counts():
    root = fixture()
    migrate(root, "--apply", "--config", "draft.json")
    router = (root / "wiki/index.md").read_text()
    check("heading count stripped", "## Entities\n" in router and "## Concepts\n" in router)
    check("pointer count stripped", "· 3 pages" not in router and "index/concepts.md)**\n" in router)
    check("prose count line not edited", "Covers 3 concepts and 2 entities." in router)


def test_interleaved_region_stops_apply():
    root = fixture(interleave=True)
    code, out = migrate(root, "--apply", "--config", "draft.json")
    check("interleaved stops with 1", code == 1 and "interleaved" in out, out)
    check("nothing changed", status(root) == "", status(root))


def test_report_writes_file_and_changes_nothing_else():
    root = fixture()
    code, out = migrate(root, "--report", "--config", "draft.json")
    path = pathlib.Path(out.split("full report: ", 1)[1].strip())
    report = path.read_text()
    path.unlink()
    check("report exits 0", code == 0)
    check("report is outside the wiki and says it is private", not path.resolve().is_relative_to(root.resolve())
          and report.startswith("Contains private page titles and descriptions."), str(path))
    check("report lists differing row", "Hand written text that differs." in report and "Con Two" in report)
    check("report lists the count line", "Covers 3 concepts and 2 entities." in report)
    check("report lists shelf fields", "overview-synthesis" in report and "none" in report)
    check("the wiki has no new file", status(root) == "", status(root))
    check("stdout summarises", "differ" in out, out)


def test_report_backslash_section_is_empty_now_that_escapes_decode():
    root = fixture()
    page(root, "wiki/quoted.md", "Quoted", "concept", r'"He said \"hi\"."')
    put(root, "wiki/index/concepts.md", CONCEPTS + "- [[Quoted]] — x\n")
    commit(root)
    report = report_to(root)[2]
    check("decoded description has no backslash to list",
          "before a quote (0)" in report and "Quoted" not in report.split("before a quote", 1)[-1].split("##", 2)[1], report)


def stops(label, mutate, needle):
    root = fixture()
    mutate(root)
    commit(root)
    code, out = migrate(root, "--apply", "--config", "draft.json")
    check(f"{label}: exit 1", code == 1 and needle in out, out)
    check(f"{label}: nothing changed", status(root) == "", status(root))


def test_apply_stop_conditions():
    stops("page listed twice", lambda r: put(r, "wiki/index/summaries.md", SUMMARIES + "- [[Con One]] — again\n"),
          "two regions")
    stops("row names no page", lambda r: put(r, "wiki/index/summaries.md", SUMMARIES + "- [[Ghost]] — none\n"),
          "Ghost")
    stops("broken markers", lambda r: put(r, "wiki/index/summaries.md", SUMMARIES + "<!-- generated:summaries -->\n"),
          "markers")
    stops("missing file", lambda r: (r / "wiki/index/summaries.md").unlink(), "does not exist")
    stops("missing heading", lambda r: put(r, "wiki/index.md", ROUTER.replace("## Entities", "## Other")),
          "heading")


def test_apply_twice_is_safe():
    root = fixture()
    migrate(root, "--apply", "--config", "draft.json")
    check("second apply on unsaved changes refuses", migrate(root, "--apply")[0] == 1)
    commit(root)
    first = snapshot(root)
    code, _ = migrate(root, "--apply")
    check("second apply exits 0", code == 0)
    check("second apply changes nothing more", snapshot(root) == first)


def test_list_lines_not_in_row_form_stop():
    stops("indented child rows after the block",
          lambda r: put(r, "wiki/index/summaries.md", SUMMARIES + "  - [[Sum One]] — child\n"),
          "summaries.md:4: list line not in row form")
    stops("indented row before the block",
          lambda r: put(r, "wiki/index/concepts.md", CONCEPTS.replace("Header prose.", "  - [[Con One]] — x")),
          "concepts.md:3: list line not in row form")
    stops("bare row with no separator", lambda r: put(r, "wiki/index/summaries.md", SUMMARIES + "- [[Sum One]]\n"),
          "not in row form")


def test_row_that_runs_over_lines_stops():
    stops("row continues on the next line",
          lambda r: put(r, "wiki/index/summaries.md", SUMMARIES + "- [[Sum One]] — Summary one\n  and more text.\n"),
          "summaries.md:5: row continues on the next line")


def test_list_forms_at_a_block_edge_stop():
    for label, line in (("two spaces", "-  [[Sum One]] — x"), ("tab", "-\t[[Sum One]] — x"),
                        ("numbered", "1. [[Sum One]] — x"), ("bold", "- **[[Sum One]]** — x"),
                        ("italic", "- _[[Sum One]]_ — x"),
                        ("markdown link", "- [Sum One](sum-one-summary.md) — x"),
                        ("bold markdown link", "- **[Sum One](sum-one-summary.md)** — x")):
        stops(f"{label} after the block", lambda r, line=line: put(r, "wiki/index/summaries.md", SUMMARIES + line + "\n"),
              "list line not in row form")


def test_listed_title_shared_by_two_pages_stops():
    stops("title shared by two real pages", lambda r: page(r, "wiki/con-one-b.md", "Con One", "concept", "Again."),
          "two pages have that title")


def test_unlisted_title_shared_by_two_pages_stops():
    stops("unlisted title shared by two pages",
          lambda r: page(r, "wiki/unlisted-b.md", "Unlisted", "summary", "Me too."),
          "'Unlisted': two pages have that title")


def test_excluded_page_does_not_count_as_shared():
    root = fixture()
    page(root, "wiki/crm/contacts/y.md", "Con One", "entity", "A contact.")
    commit(root)
    code, out, report = report_to(root)
    section = report.split("## Titles shared", 1)[1].split("##", 1)[0]
    check("a CRM page with a listed title is not shared", code == 0 and "Con One" not in section, section)
    code, out = migrate(root, "--apply", "--config", "draft.json")
    check("and does not stop the migration", code == 0, out)


def test_report_inside_the_wiki_is_refused():
    root = fixture()
    code, out = migrate(root, "--report", "--config", "draft.json", "--out", str(root / "design" / "r.md"))
    check("a report path inside the wiki is refused", code == 1 and "inside the wiki" in out and status(root) == "", out)


def test_dirty_tree_refuses():
    root = fixture()
    (root / "wiki/sum-one.md").write_text((root / "wiki/sum-one.md").read_text() + "edit\n")
    before = snapshot(root)
    code, out = migrate(root, "--apply", "--config", "draft.json")
    check("dirty tree refuses with 1", code == 1 and "unsaved changes" in out, out)
    check("nothing changed", snapshot(root) == before)


def test_unusable_frontmatter_is_a_stop():
    def bad(r):
        put(r, "wiki/badfm.md", "---\ntype: summary\ntitle: Bad Fm\ndescription: d\nstatus: draft\n---x\n\nBody\n")
    stops("unusable frontmatter", bad, "wiki/badfm.md: cannot write the shelf field")


def test_failure_in_rebuild_exits_3_with_undo_line():
    root = fixture()
    put(root, "tools/wiki_context.py", "import sys\nsys.exit(1)\n")
    commit(root)
    code, out = migrate(root, "--apply", "--config", "draft.json")
    check("exit 3", code == 3, out)
    check("undo line", "the wiki was partly changed:" in out and
          "Undo with: git checkout -- wiki design && rm -f design/bookkeeping.json" in out, out)
    check("no traceback", "Traceback" not in out, out)


def test_undo_line_removes_the_config_only_when_this_run_wrote_it():
    root = fixture()
    put(root, "tools/wiki_context.py", "import sys\nsys.exit(1)\n")
    put(root, "design/bookkeeping.json", json.dumps(DRAFT))
    commit(root)
    code, out = migrate(root, "--apply")
    check("committed config: exit 3", code == 3, out)
    check("committed config: undo line has no rm -f", "Undo with: git checkout -- wiki design" in out
          and "rm -f" not in out, out)
    root = fixture()
    put(root, "tools/wiki_context.py", "import sys\nsys.exit(1)\n")
    commit(root)
    code, out = migrate(root, "--apply", "--config", "draft.json")
    check("draft config: undo line has rm -f", code == 3 and "&& rm -f design/bookkeeping.json" in out, out)


def test_only_index_level_two_counts_are_stripped():
    root = fixture()
    draft = {**DRAFT, "regions": DRAFT["regions"] + [{"name": "extra", "file": "wiki/catalog.md", "types": ["goal"]}]}
    put(root, "draft.json", json.dumps(draft))
    other = "# Catalog\n\n### Reports (2025)\n\n## Phase (2)\n\nText\n"
    put(root, "wiki/catalog.md", other)
    put(root, "wiki/index.md", ROUTER + "\n### Sub (4)\n")
    commit(root)
    check("report lists headings changed", "`## Entities (2)` -> `## Entities`" in report_to(root)[2])
    code, out = migrate(root, "--apply", "--config", "draft.json")
    check("apply exits 0", code == 0, out)
    text = (root / "wiki/catalog.md").read_text()
    check("non-index headings untouched", "### Reports (2025)\n" in text and "## Phase (2)\n" in text, text)
    router = (root / "wiki/index.md").read_text()
    check("### in index untouched", "### Sub (4)" in router and "## Entities\n" in router)


def test_no_config_is_a_plain_error():
    root = fixture()
    for flag in ("--report", "--apply"):
        code, out = migrate(root, flag)
        check(f"{flag} without a config exits 1", code == 1 and "--config" in out and "Traceback" not in out, out)
    check("nothing changed", status(root) == "", status(root))


def test_bad_draft_is_a_plain_error():
    root = fixture()
    put(root, "bad.json", "{nope")
    code, out = migrate(root, "--report", "--config", "bad.json")
    check("bad draft exits 1 naming the file", code == 1 and "bad.json" in out, out)


def main_():
    print("migrate_bookkeeping — report and apply\n")
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    TMP.cleanup()
    if FAILED:
        print(f"\n{len(FAILED)} failed")
        sys.exit(1)
    print("\nall passed")


if __name__ == "__main__":
    main_()
