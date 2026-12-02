#!/usr/bin/env python3
"""test_check_bookkeeping.py — the proposal check of tools/check_bookkeeping.py, on temporary git repos.

  python3 tools/test_check_bookkeeping.py
"""

import contextlib
import io
import json
import pathlib
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from check_bookkeeping import main as check_main  # noqa: E402
from wiki_context import END, START  # noqa: E402

FAILED = []
CFG = {"regions": [{"name": "concepts", "file": "wiki/index/concepts.md", "types": ["concept"], "statuses": []}],
       "exclude_paths": []}
SHELF = "# Concepts\n\nIntro.\n\n<!-- generated:concepts -->\n- [[Old]] — Old page.\n<!-- /generated:concepts -->\n"
CONTEXT = f"# Rules\n\n{START}\nblock one\n{END}\n"
MONTH = "# 2026-11\n\n- one\n"


def check(label, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}" + (f"  — {detail}" if not cond and detail else ""))
    if not cond:
        FAILED.append(label)


def page(title="Old", type="concept", description="Old page.") -> str:
    return f"---\ntype: {type}\ntitle: {title}\ndescription: {description}\n---\n\n" + "A line of body text.\n" * 30


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                          cwd=cwd, capture_output=True, text=True, check=True).stdout


def write(root, rel, text):
    f = root / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))


def run_check(base_config=True, edit_region=False, edit_file=None, edit_context_block=False,
              edit_shelf_intro=False, add_page=None, change_page=None, rename_page=None,
              break_marker=False, main_moves_on=False, files=None, delete_shelf=False,
              rename_markers=False, edit_both=False, base="main", output=None, cfg=CFG, base_shelf=SHELF,
              unrelated_base=False, base_files=None, remove=None) -> int:
    """Build a base commit, then a proposal commit on top; return the check's exit code."""
    with tempfile.TemporaryDirectory() as d:
        root = pathlib.Path(d)
        git(root, "init", "-q", "-b", "main")
        if base_config:
            write(root, "design/bookkeeping.json", json.dumps(cfg))
        write(root, "wiki/index/concepts.md", base_shelf)
        write(root, "CLAUDE.md", CONTEXT)
        write(root, "wiki/log/2026-11.md", MONTH)
        write(root, "wiki/old.md", page())
        for rel, text in (base_files or {}).items():
            write(root, rel, text)
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "base")
        git(root, "checkout", "-q", "-b", "proposal")
        if edit_region:
            write(root, "wiki/index/concepts.md", SHELF.replace("Old page.", "Edited by hand."))
        if edit_file:
            write(root, edit_file, MONTH + "- edited\n")
        if edit_context_block:
            write(root, "CLAUDE.md", CONTEXT.replace("block one", "block two"))
        if edit_shelf_intro:
            write(root, "wiki/index/concepts.md", SHELF.replace("Intro.", "A new intro."))
        if break_marker:
            write(root, "wiki/index/concepts.md", SHELF.replace("<!-- /generated:concepts -->\n", ""))
        for rel, text in (files or {}).items():
            write(root, rel, text)
        for rel in remove or []:
            (root / rel).unlink()
        if delete_shelf:
            (root / "wiki/index/concepts.md").unlink()
        if rename_markers:
            write(root, "wiki/index/concepts.md", SHELF.replace("generated:concepts", "generated:concepts2")
                  .replace("Old page.", "New row."))
        if edit_both:
            write(root, "wiki/index/concepts.md", SHELF.replace("Old page.", "New row.").replace("Intro.", "Other."))
        if add_page is not None:
            write(root, "wiki/new.md", page(**{"title": "New", **add_page}))
        if change_page:
            write(root, "wiki/old.md", page(**change_page))
        if rename_page:
            git(root, "mv", "wiki/old.md", "wiki/renamed.md")
            write(root, "wiki/renamed.md", page(**rename_page))
        git(root, "add", "-A")
        git(root, "commit", "-q", "--allow-empty", "-m", "proposal")
        if main_moves_on:
            git(root, "checkout", "-q", "main")
            write(root, "wiki/index/concepts.md", SHELF.replace("Old page.", "Saved by the job."))
            git(root, "commit", "-q", "-am", "chore: rebuild")
            git(root, "checkout", "-q", "proposal")
        if unrelated_base:
            git(root, "checkout", "-q", "--orphan", "other")
            git(root, "rm", "-rfq", ".")
            git(root, "commit", "-q", "--allow-empty", "-m", "unrelated")
            git(root, "checkout", "-q", "proposal")
        cwd = pathlib.Path.cwd()
        import os
        os.chdir(root)
        try:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = check_main(["--base", base])
            if output is not None:
                output.append(buf.getvalue())
            return code
        finally:
            os.chdir(cwd)


def test_not_live_passes():                   check("not live passes", run_check(base_config=False, edit_region=True) == 0)
def test_region_edit_fails():                 check("region edit fails", run_check(edit_region=True) == 1)
def test_month_index_edit_fails():            check("month index edit fails", run_check(edit_file="wiki/log/2026-11.md") == 1)
def test_context_block_edit_fails():          check("context block edit fails", run_check(edit_context_block=True) == 1)
def test_prose_around_region_passes():        check("prose around a region passes", run_check(edit_shelf_intro=True) == 0)
def test_new_page_unknown_type_fails():       check("new page, unknown type, fails", run_check(add_page={"type": "question"}) == 1)
def test_new_page_bad_title_fails():          check("new page, bad title, fails", run_check(add_page={"title": "A ]] B"}) == 1)
def test_new_page_long_description_reminds():
    out = []
    code = run_check(add_page={"description": "x" * 201}, output=out)
    text = "".join(out)
    check("new page, long description, passes with a reminder",
          code == 0 and "reminder:" in text and "wiki/new.md" in text and "bookkeeping check: clean" in text, repr(out))


def test_contributed_page_reminds():
    out = []
    code = run_check(add_page={"description": "x" * 300}, output=out)
    check("contributed-style page passes with a reminder", code == 0 and "reminder:" in "".join(out), repr(out))
def test_changed_page_long_description_passes(): check("changed page, long description, passes", run_check(change_page={"description": "x" * 201}) == 0)
def test_unclosed_marker_fails():             check("unclosed marker fails", run_check(break_marker=True) == 1)
def test_renamed_long_description_passes():   check("renamed page, long description, passes", run_check(rename_page={"description": "x" * 300}) == 0)
def test_new_page_empty_description_fails():  check("new page, no description, fails", run_check(add_page={"description": ""}) == 1)
def test_new_page_duplicate_title_fails():    check("new page, duplicate title, fails", run_check(add_page={"title": "Old"}) == 1)
def test_clean_new_page_passes():             check("clean new page passes", run_check(add_page={}) == 0)
def test_main_moved_on_passes():              check("main moved on: not the proposal's change", run_check(main_moves_on=True) == 0)


def test_prose_marker_outside_wiki_passes():
    doc = "Write <!-- generated:x --> to start a region.\n"
    check("inline marker in a doc outside wiki/ passes", run_check(files={"docs/guide.md": doc}) == 0)
    check("unclosed marker on its own line in a doc outside wiki/ is not checked",
          run_check(files={"docs/guide.md": "<!-- generated:x -->\n"}) == 0)


def test_delete_shelf_fails():                check("deleting a shelf with a region fails", run_check(delete_shelf=True) == 1)
def test_rename_markers_fails():              check("renaming a region's markers fails", run_check(rename_markers=True) == 1)


def test_edit_rows_and_prose_fails():
    out = []
    check("rows and prose in one file fail", run_check(edit_both=True, output=out) == 1)
    check("the finding names the file", "wiki/index/concepts.md:" in "".join(out), repr(out))


EXTRA = {"name": "extra", "file": "wiki/index/concepts.md", "types": ["goal"], "statuses": []}
TWO = {**CFG, "regions": CFG["regions"] + [EXTRA]}
EMPTY_EXTRA = "<!-- generated:extra -->\n<!-- /generated:extra -->\n"
FULL_EXTRA = "<!-- generated:extra -->\n- [[Goal]] — A goal.\n<!-- /generated:extra -->\n"
CFG_FILE = "design/bookkeeping.json"


def test_configured_region_without_markers_fails():
    out = []
    code = run_check(files={CFG_FILE: json.dumps(TWO)}, output=out)
    check("a region added to the config only fails, naming file and region", code == 1 and
          'wiki/index/concepts.md: region "extra" is configured but its markers are missing' in "".join(out), repr(out))
    out = []
    code = run_check(break_marker=True, output=out)
    check("broken markers at HEAD are named", 'region marker "concepts" has no matching pair' in "".join(out), repr(out))


def test_custom_section_is_structure():
    check("adding a region plus empty markers passes",
          run_check(files={CFG_FILE: json.dumps(TWO), "wiki/index/concepts.md": SHELF + EMPTY_EXTRA}) == 0)
    check("removing an empty region passes",
          run_check(cfg=TWO, base_shelf=SHELF + EMPTY_EXTRA,
                    files={CFG_FILE: json.dumps(CFG), "wiki/index/concepts.md": SHELF}) == 0)
    check("adding a region with rows already inside is refused",
          run_check(files={CFG_FILE: json.dumps(TWO), "wiki/index/concepts.md": SHELF + FULL_EXTRA}) == 1)
    check("removing a region that has rows is refused",
          run_check(cfg=TWO, base_shelf=SHELF + FULL_EXTRA,
                    files={CFG_FILE: json.dumps(CFG), "wiki/index/concepts.md": SHELF}) == 1)


def test_example_markers_in_a_page_can_be_edited():
    body = page().replace("A line of body text.\n", "```\n<!-- generated:x -->\nrow\n<!-- /generated:x -->\n```\n", 1)
    check("a page that shows a marker pair in a code block passes",
          run_check(files={"wiki/example.md": body.replace("title: Old", "title: Example")}) == 0)


def test_not_live_without_a_merge_base_passes():
    out = []
    check("not live and no merge base: not live, exit 0",
          run_check(base_config=False, unrelated_base=True, base="other", output=out) == 0 and "not live" in "".join(out),
          repr(out))


def test_excluded_page_may_share_a_title():
    cfg = {**CFG, "exclude_paths": ["wiki/crm/"]}
    check("a CRM page with an entity's title passes", run_check(cfg=cfg, files={"wiki/crm/old.md": page()}) == 0)
    check("two real pages with one title still fail", run_check(cfg=cfg, add_page={"title": "Old"}) == 1)


def test_messages_are_plain():
    out = []
    run_check(edit_region=True, output=out)
    check("hand-edit message has no semicolon", ";" not in "".join(out) and "Remove this change." in "".join(out), repr(out))
    out = []
    run_check(add_page={"description": "x" * 201}, output=out)
    check("long-description reminder has no semicolon", ";" not in "".join(out) and "201 characters." in "".join(out), repr(out))


PNG = b"\x89PNG\r\n\x1a\n\x00\xff"


def test_binary_files_are_skipped():
    out = []
    check("added binaries pass and the check is clean",
          run_check(files={"raw/x.png": PNG, "raw/doc.pdf": b"%PDF-1.4\n\xff\xfe\x00"}, output=out) == 0
          and "bookkeeping check: clean" in "".join(out), repr(out))
    check("a modified binary passes",
          run_check(base_files={"raw/x.png": PNG}, files={"raw/x.png": PNG + b"\xc3\x28"}) == 0)


def test_bad_byte_in_a_page_does_not_crash():
    bad = page().replace("title: Old", "title: Bad").encode().replace(b"body", b"b\xffdy")
    check("a page with a stray bad byte passes", run_check(files={"wiki/bad.md": bad}) == 0)
    check("its usual findings still apply",
          run_check(files={"wiki/bad.md": bad.replace(b"Old page.", b"")}) == 1)


def test_crlf_shelf_reads_as_before():
    crlf = lambda text: text.replace("\n", "\r\n")  # noqa: E731
    out = []
    check("a CRLF shelf with a prose edit passes",
          run_check(base_shelf=crlf(SHELF), files={"wiki/index/concepts.md": crlf(SHELF.replace("Intro.", "New."))},
                    output=out) == 0 and "hand" not in "".join(out), repr(out))
    check("a CRLF shelf with a region edit still fails",
          run_check(base_shelf=crlf(SHELF),
                    files={"wiki/index/concepts.md": crlf(SHELF.replace("Old page.", "By hand."))}) == 1)


def test_missing_base_explains():
    out = []
    check("a missing base ref exits 1", run_check(base="nope", output=out) == 1)
    check("one plain line naming the git command, no traceback",
          "".join(out).startswith("check_bookkeeping: git merge-base nope failed:") and "Traceback" not in "".join(out), repr(out))


VIEW = json.dumps({"name": "Held", "filter": [{"field": "title", "is": "Old"}]})
MARKED = "---\ntype: concept\ntitle: Views\ndescription: Views.\nvisibility: private\n---\n\n<!-- generated:view-x -->\n<!-- /generated:view-x -->\n"
VF = "design/views/x.json"


def test_view_added_with_markers_passes_and_counts():
    out = []
    code = run_check(files={VF: VIEW, "wiki/views.md": MARKED}, output=out)
    check("new view with empty markers passes and prints its count",
          code == 0 and "view: x matches 1 pages" in "".join(out) and "bookkeeping check: clean" in "".join(out), repr(out))


def test_view_matching_nothing_prints_zero_and_passes():
    out = []
    none = json.dumps({"name": "N", "filter": [{"field": "type", "is": "goal"}]})
    code = run_check(files={VF: none, "wiki/views.md": MARKED}, output=out)
    check("empty view prints 'matches 0 pages', exit 0", code == 0 and "view: x matches 0 pages" in "".join(out), repr(out))


def test_view_hand_edit_fails():
    base = {VF: VIEW, "wiki/views.md": MARKED}
    check("hand edit inside a view region fails",
          run_check(base_files=base, files={"wiki/views.md": MARKED.replace("-->\n<!-- /", "-->\n- [[Hand]] — x.\n<!-- /", 1)}) == 1)


def test_view_broken_file_is_a_finding():
    out = []
    code = run_check(files={VF: "{nope", "wiki/views.md": MARKED}, output=out)
    check("broken view file is a finding on that file", code == 1 and "design/views/x.json:" in "".join(out), repr(out))


def test_view_without_markers_is_a_finding():
    out = []
    code = run_check(files={VF: VIEW, "wiki/views.md": MARKED.split("<!--")[0]}, output=out)
    check("view whose page has no markers is a finding", code == 1 and "no markers for view-x" in "".join(out), repr(out))


def test_view_removed_with_markers_left_is_a_finding():
    out = []
    code = run_check(base_files={VF: VIEW, "wiki/views.md": MARKED}, remove=[VF], output=out)
    check("removed view file, markers left: finding", code == 1 and 'region "view-x" has no view file' in "".join(out), repr(out))


def test_view_unchanged_with_markers_is_clean():
    check("view and markers already on the base, unchanged: clean",
          run_check(base_files={VF: VIEW, "wiki/views.md": MARKED}, add_page={"title": "New"}) == 0)


FILLED = MARKED.replace("-->\n<!-- /", "-->\n*No pages match this view.*\n<!-- /", 1)
EMPTY = MARKED.split("<!--")[0]
VIEW_Y = json.dumps({"name": "Y", "filter": [{"field": "title", "is": "Old"}]})
FILLED_BASE = {VF: VIEW, "wiki/views.md": FILLED}


def test_filled_view_can_be_retired():
    check("delete the file and the markers: passes", run_check(base_files=FILLED_BASE, remove=[VF], files={"wiki/views.md": EMPTY}) == 0)
    out = []
    check("delete the file only: one finding naming the missing file",
          run_check(base_files=FILLED_BASE, remove=[VF], output=out) == 1 and 'has no view file' in "".join(out)
          and "Remove this change" not in "".join(out), repr(out))


def test_filled_view_can_be_renamed():
    check("rename x to y with new markers: passes",
          run_check(base_files=FILLED_BASE, remove=[VF],
                    files={"design/views/y.json": VIEW_Y, "wiki/views.md": MARKED.replace("view-x", "view-y")}) == 0)


def test_filled_view_can_move_page():
    other = "---\ntype: concept\ntitle: Elsewhere\ndescription: E.\nvisibility: private\n---\n\n" + MARKED.split("\n\n", 1)[1]
    moved = json.dumps({"name": "Held", "page": "wiki/elsewhere.md", "filter": [{"field": "title", "is": "Old"}]})
    check("move the view to another page: passes",
          run_check(base_files=FILLED_BASE, files={VF: moved, "wiki/views.md": EMPTY, "wiki/elsewhere.md": other}) == 0)


def test_view_file_moved_aside_flags_old_markers():
    out = []
    code = run_check(base_files=FILLED_BASE, remove=[VF], files={"design/views/old/x.json": VIEW}, output=out)
    check("moved view file, markers left: finding", code == 1 and 'region "view-x" has no view file' in "".join(out), repr(out))


OTHER = ("---\ntype: concept\ntitle: Elsewhere\ndescription: E.\nvisibility: private\n---\n\n"
         + MARKED.split("\n\n", 1)[1])
MOVED = json.dumps({"name": "Held", "page": "wiki/elsewhere.md", "filter": [{"field": "title", "is": "Old"}]})


def test_moved_view_leaves_old_markers():
    out = []
    code = run_check(base_files=FILLED_BASE, files={VF: MOVED, "wiki/elsewhere.md": OTHER}, output=out)
    text = "".join(out)
    check("moved view, old filled markers on an untouched page: one finding, no hand-edit line",
          code == 1 and text.count("region") == 1 and "has no view file that names this page" in text
          and "Remove this change" not in text, repr(out))
    out = []
    code = run_check(base_files=FILLED_BASE, files={VF: MOVED, "wiki/elsewhere.md": OTHER,
                                                    "wiki/views.md": FILLED + "Edited.\n"}, output=out)
    text = "".join(out)
    check("moved view, old filled markers on an edited page: one finding, no hand-edit line",
          code == 1 and text.count("region") == 1 and "has no view file that names this page" in text
          and "Remove this change" not in text, repr(out))


def test_deleted_view_file_with_markers_on_edited_page():
    out = []
    code = run_check(base_files=FILLED_BASE, remove=[VF], files={"wiki/views.md": FILLED + "Edited.\n"}, output=out)
    text = "".join(out)
    check("deleted view file, filled markers kept, page text edited: one finding, no hand-edit line",
          code == 1 and text.count("region") == 1 and 'has no view file' in text and "Remove this change" not in text, repr(out))


def test_bad_bytes_in_a_view_page_are_refused():
    out = []
    code = run_check(files={VF: VIEW, "wiki/views.md": (MARKED + "\n\u00e9").encode("utf-8")[:-1] + b"\xff"}, output=out)
    check("a view page with bad bytes is refused and named",
          code == 1 and "wiki/views.md: not valid UTF-8" in "".join(out), repr(out))


def test_example_markers_in_other_files_are_not_orphans():
    check("example markers in a doc outside wiki/ pass", run_check(files={"docs/guide.md": MARKED}) == 0)


def test_one_broken_base_file_keeps_other_view_pages():
    base = {"design/views/z.json": "{nope", VF: VIEW, "wiki/views.md": FILLED}
    out = []
    code = run_check(base_files=base, remove=["design/views/z.json", VF], output=out)
    check("broken file beside a good one at the base: the good view's markers still found",
          code == 1 and 'region "view-x" has no view file' in "".join(out), repr(out))


def test_privacy_lowers_the_count():
    out = []
    page_x = MARKED.replace("visibility: private", "visibility: public")
    old_private = {"wiki/old.md": page(title="Old").replace("description: Old page.", "description: Old page.\nvisibility: private")}
    code = run_check(files={VF: VIEW, "wiki/views.md": page_x, **old_private}, output=out)
    check("public view page, private match: matches 0 pages", "view: x matches 0 pages" in "".join(out), repr(out))

def main():
    print("check_bookkeeping — proposals may not edit the rebuilt bookkeeping\n")
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    if FAILED:
        print(f"\n{len(FAILED)} failed")
        sys.exit(1)
    print("\nall passed")


if __name__ == "__main__":
    main()
