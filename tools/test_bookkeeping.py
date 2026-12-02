#!/usr/bin/env python3
"""test_bookkeeping.py — placement, rows, regions and change kinds of tools/bookkeeping.py.

  python3 tools/test_bookkeeping.py
"""

import json
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from bookkeeping import (Page, bookkeeping_changed, broken_markers, catalogue_problems, load_config, other_changed, placement,  # noqa: E402
                         read_page, read_pages, regions, render_rows, row, replace_regions, strip_generated,
                         unplaceable)
from wiki_context import END, START  # noqa: E402

FAILED = []

CFG = {"regions": [{"name": "concepts", "file": "wiki/index/concepts.md", "types": ["concept"], "statuses": []},
                   {"name": "dormant", "file": "wiki/index/dormant.md", "types": [], "statuses": ["dormant"]},
                   {"name": "empty", "file": "wiki/index/empty.md", "types": ["goal"], "statuses": []}],
       "exclude_paths": ["wiki/crm/"]}


def check(label, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}" + (f"  — {detail}" if not cond and detail else ""))
    if not cond:
        FAILED.append(label)


def test_placement_order():
    c = Page("wiki/a.md", "A", "concept", "draft", "d", "")
    check("type places the page", placement(c, CFG) == "concepts")
    check("status beats type", placement(c._replace(status="dormant"), CFG) == "dormant")
    check("shelf beats status", placement(c._replace(status="dormant", shelf="concepts"), CFG) == "concepts")
    check("shelf none is not listed", placement(c._replace(shelf="none"), CFG) is None)
    check("excluded path is not listed", placement(c._replace(path="wiki/crm/contacts/x.md"), CFG) is None)


def test_unplaceable():
    r = unplaceable(Page("wiki/q.md", "Q", "question", "", "d", ""), CFG)
    check("no region for the type", r is not None and "type" in r, str(r))
    r = unplaceable(Page("wiki/b.md", "A | B", "concept", "", "d", ""), CFG)
    check("bad title, without the title itself", r is not None and "title" in r and "A | B" not in r, str(r))
    check("shelf none is fine", unplaceable(Page("wiki/n.md", "N", "concept", "", "d", "none"), CFG) is None)
    r = unplaceable(Page("wiki/s.md", "S", "concept", "", "d", "nowhere"), CFG)
    check("shelf names no region", r is not None and "shelf" in r, str(r))
    check("excluded page is fine", unplaceable(Page("wiki/crm/x.md", "A|B", "question", "", "d", ""), CFG) is None)


def test_rows_sorted_and_formatted():
    rows = render_rows([Page("wiki/b.md", "beta", "concept", "", "Two\n  lines.", ""),
                        Page("wiki/a.md", "Alpha", "concept", "", "One.", "")], CFG)
    check("rows sorted and formatted", rows["concepts"] == "- [[Alpha]] — One.\n- [[beta]] — Two lines.\n",
          repr(rows["concepts"]))
    check("every region present", rows["dormant"] == "" and rows["empty"] == "", repr(rows))


def test_regions_round_trip():
    text = "# Shelf\nIntro.\n<!-- generated:concepts -->\nold\n<!-- /generated:concepts -->\nOutro.\n"
    check("regions read", regions(text) == {"concepts": "old\n"}, repr(regions(text)))
    check("replace_regions", replace_regions(text, {"concepts": "new\n"}) == text.replace("old\n", "new\n"))
    check("unnamed region left alone", replace_regions(text, {"other": "x\n"}) == text)
    empty = "<!-- generated:c -->\n<!-- /generated:c -->\n"
    check("empty region", regions(empty) == {"c": ""} and replace_regions(empty, {"c": "r\n"}) ==
          "<!-- generated:c -->\nr\n<!-- /generated:c -->\n")


def test_change_kinds():
    base = "Intro.\n<!-- generated:c -->\nx\n<!-- /generated:c -->\n"
    check("region edit is bookkeeping", bookkeeping_changed("wiki/index/c.md", base, base.replace("x", "y")))
    check("region edit is not other", not other_changed("wiki/index/c.md", base, base.replace("x", "y")))
    check("outside edit is other", other_changed("wiki/index/c.md", base, base.replace("Intro", "Hello")))
    check("month index is bookkeeping", bookkeeping_changed("wiki/log/2026-11.md", "a", "b"))
    check("month index is not other", not other_changed("wiki/log/2026-11.md", "a", "b"))
    check("new page is other", other_changed("wiki/new-page.md", None, "---\ntitle: N\n---\n"))
    check("strip_generated of month index is None", strip_generated("wiki/log/2026-11.md", "a") is None)


def test_context_block_counts_as_bookkeeping():
    base = f"Rules.\n{START}\nabout 900 pages\n{END}\n"
    head = base.replace("900", "910")
    check("context block is bookkeeping", bookkeeping_changed("CLAUDE.md", base, head))
    check("context block is not other", not other_changed("CLAUDE.md", base, head))


def test_read_pages():
    with tempfile.TemporaryDirectory() as t:
        root = pathlib.Path(t)
        for rel, body in {
            "wiki/a.md": '---\ntitle: "Alpha"\ntype: concept\ndescription: One.\n---\nbody\n',
            "wiki/notitle.md": "---\ntype: concept\n---\n",
            "wiki/index.md": "---\ntitle: Index\n---\n",
            "wiki/log.md": "---\ntitle: Log\n---\n",
            "wiki/index/c.md": "---\ntitle: Shelf\n---\n",
            "wiki/log/2026-11-16.md": "---\ntitle: Day\n---\n",
            "wiki/crm/contacts/x.md": "---\ntitle: X\ntype: entity\nshelf: none\n---\n",
        }.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(body)
        pages = read_pages(root, CFG)
        check("read_pages skips bookkeeping and untitled", sorted(p.path for p in pages) ==
              ["wiki/a.md", "wiki/crm/contacts/x.md"], str([p.path for p in pages]))
        a = next(p for p in pages if p.path == "wiki/a.md")
        check("fields parsed, quotes stripped", (a.title, a.type, a.description, a.shelf) ==
              ("Alpha", "concept", "One.", ""), str(a))
        check("not live without config", load_config(root) is None)
        (root / "design").mkdir()
        (root / "design" / "bookkeeping.json").write_text(json.dumps(CFG))
        check("load_config reads the config", load_config(root) == CFG)


def test_read_pages_survives_a_bad_byte():
    with tempfile.TemporaryDirectory() as t:
        root = pathlib.Path(t)
        (root / "wiki").mkdir()
        (root / "wiki/bad.md").write_bytes(b"---\ntitle: Bad\ntype: concept\n---\nb\xffdy\n")
        check("read_pages keeps a page with a stray bad byte", [p.title for p in read_pages(root, CFG)] == ["Bad"])


def test_load_config_validates():
    def attempt(text):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "design").mkdir()
            (root / "design" / "bookkeeping.json").write_text(text)
            try:
                return load_config(root)
            except ValueError as e:
                return str(e)
            except Exception as e:  # a bare error is the failure under test
                return f"BARE {type(e).__name__}"
    region = {"name": "a-1", "file": "wiki/index/a.md"}
    for label, text in (("invalid JSON", "{nope"), ("no regions", "{}"), ("regions not a list", '{"regions": 3}'),
                        ("bad name", json.dumps({"regions": [dict(region, name="Bad Name")]})),
                        ("name not a string", json.dumps({"regions": [dict(region, name=5)]})),
                        ("no file", json.dumps({"regions": [{"name": "a"}]}))):
        r = attempt(text)
        check(f"{label} raises ValueError", isinstance(r, str) and r.startswith("design/bookkeeping.json:"), repr(r))
    for label, cfg in (
            ("exclude_paths as a string", {"regions": [region], "exclude_paths": "wiki/crm/"}),
            ("exclude_paths with a number", {"regions": [region], "exclude_paths": [3]}),
            ("types as a string", {"regions": [dict(region, types="concept")]}),
            ("statuses with a number", {"regions": [dict(region, statuses=[1])]}),
            ("duplicate region names", {"regions": [region, dict(region, file="wiki/index/b.md")]}),
            ("absolute file", {"regions": [dict(region, file="/etc/x.md")]}),
            ("file with ..", {"regions": [dict(region, file="wiki/../x.md")]})):
        r = attempt(json.dumps(cfg))
        check(f"{label} raises ValueError", isinstance(r, str) and r.startswith("design/bookkeeping.json:"), repr(r))
    r = attempt(json.dumps({"regions": [region]}))
    check("optional keys default to []", r == {"regions": [dict(region, types=[], statuses=[])],
                                               "exclude_paths": []}, repr(r))


def test_region_structure_is_not_a_hand_edit():
    base = "Intro.\n<!-- generated:c -->\nx\n<!-- /generated:c -->\n"
    empty = "<!-- generated:d -->\n<!-- /generated:d -->\n"
    full = "<!-- generated:d -->\n- [[R]] — r.\n<!-- /generated:d -->\n"
    check("adding an empty region passes", not bookkeeping_changed("wiki/index/c.md", base, base + empty))
    check("removing an empty region passes", not bookkeeping_changed("wiki/index/c.md", base + empty, base))
    check("adding a region with rows is refused", bookkeeping_changed("wiki/index/c.md", base, base + full))
    check("removing a region with rows is refused", bookkeeping_changed("wiki/index/c.md", base + full, base))


def test_catalogue_problems():
    cfg = {"regions": [{"name": "a", "file": "f.md"}, {"name": "b", "file": "f.md"}]}
    ok = "<!-- generated:a -->\n<!-- /generated:a -->\n<!-- generated:b -->\n<!-- /generated:b -->\n"
    check("all markers present is fine", catalogue_problems(cfg, lambda rel: ok) == [])
    r = catalogue_problems(cfg, lambda rel: "<!-- generated:a -->\n<!-- /generated:a -->\n")
    check("missing markers named", r == ['f.md: region "b" is configured but its markers are missing'], str(r))
    r = catalogue_problems(cfg, lambda rel: ok.replace("<!-- /generated:b -->\n", ""))
    check("broken markers named once", r == ['f.md: region marker "b" has no matching pair'], str(r))
    r = catalogue_problems(cfg, lambda rel: None)
    check("missing file named", len(r) == 1 and r[0].startswith("f.md:"), str(r))


def test_inline_opening_marker_is_not_a_region():
    text = "Write <!-- generated:a -->\nx\n<!-- /generated:a -->\n"
    check("an opening marker must start its line", regions(text) == {}, str(regions(text)))


def test_broken_markers():
    o, c = "<!-- generated:a -->\n", "<!-- /generated:a -->\n"
    check("paired is fine", broken_markers(o + "x\n" + c) == [])
    check("no markers is fine", broken_markers("plain\n") == [])
    check("unclosed opening", broken_markers(o + "x\n") == ["a"])
    check("close without opening", broken_markers("x\n" + c) == ["a"])
    check("close before opening", broken_markers(c + o) == ["a"])
    check("second opening before close", broken_markers(o + o + c) == ["a"])
    check("inline mention in prose is ignored", broken_markers("Write `<!-- generated:a -->` to start.\n") == [])
    check("a name opened twice in one file", broken_markers(o + c + o + c) == ["a"])
    check("only the broken name", broken_markers(o + c + "<!-- generated:b -->\n") == ["b"])


def test_unquote_decodes_yaml_escapes():
    from bookkeeping import _unquote
    check("escaped quote", _unquote(r'"A \"quoted\" word"') == 'A "quoted" word')
    check("escaped backslash", _unquote(r'"back\\slash"') == "back\\slash")
    check("doubled apostrophe", _unquote("'it''s'") == "it's")
    try:
        bad = _unquote(r'"bad \x escape"')
    except Exception as e:  # noqa: BLE001
        bad = f"raised {e!r}"
    check("YAML-only escape does not raise", bad.startswith("bad ") and "escape" in bad, bad)
    check("unquoted is unchanged", _unquote('plain "x" it\'s') == 'plain "x" it\'s')
    page = read_pages_one('title: "Title \\"with\\" quotes"\ndescription: "line\\none"')
    check("read_page decodes the title", page.title == 'Title "with" quotes', page.title)
    row = render_rows([page], CFG)["concepts"]
    check("row has no backslash", row == '- [[Title "with" quotes]] — line one\n', row)


def read_pages_one(fm):
    from bookkeeping import read_page
    return read_page("wiki/x.md", f"---\ntype: concept\nstatus: draft\n{fm}\n---\nbody\n")


def test_read_page_keeps_every_detail():
    p = read_page("wiki/c.md", '---\ntitle: C\ntype: commitment\nstate: held\nuntil: 2027-03-31\ntags: [a, b]\n---\n')
    check("page keeps every detail", p.fields["state"] == "held" and p.fields["until"] == "2027-03-31"
          and p.fields["tags"] == "[a, b]" and p.fields["type"] == "commitment")


def test_old_page_calls_still_work():
    check("six-argument Page has empty fields", Page("wiki/a.md", "A", "concept", "", "d", "").fields == {})


def test_row_matches_catalogue_format():
    check("row is the catalogue line",
          row(Page("wiki/a.md", "A", "concept", "", "One\n two.", "")) == "- [[A]] \u2014 One two.\n")


def main():
    print("bookkeeping — placement, rows, regions, change kinds\n")
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    if FAILED:
        print(f"\n{len(FAILED)} failed")
        sys.exit(1)
    print("\nall passed")


if __name__ == "__main__":
    main()
