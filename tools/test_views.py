#!/usr/bin/env python3
"""test_views.py — reading, filtering and rendering of tools/views.py.

  python3 tools/test_views.py
"""

import json
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from bookkeeping import read_page  # noqa: E402
from views import View, listable, load_views, matches, may_list, parse_view, render_view, view_problems  # noqa: E402

FAILED = []
REL = "design/views/x.json"


def check(label, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}" + (f"  — {detail}" if not cond and detail else ""))
    if not cond:
        FAILED.append(label)


def raises(fn, prefix):
    try:
        fn()
    except ValueError as e:
        return str(e).startswith(prefix)
    return False


def page(title="P", path=None, vis="public", **fields):
    lines = [f"title: {title}", "description: d"]
    if vis is not None:
        lines.append(f"visibility: {vis}")
    lines += [f"{k}: {v}" for k, v in fields.items() if v is not None]
    return read_page(path or f"wiki/{title}.md", "---\n" + "\n".join(lines) + "\n---\nbody\n")


def view(filter=(), sort_field="title", sort_order="ascending", show=(), limit=50):
    return View("x", "X", "wiki/views.md", tuple(filter), sort_field, sort_order, tuple(show), limit)


def body(**kw):
    d = {"name": "x", "page": "wiki/v.md", "filter": []}
    d.update(kw)
    return json.dumps(d)


def test_parse_rejects():
    bad = ['{', '[]', '{"name":"x","page":"wiki/v.md","filter":[],"colour":1}',
           '{"name":"x","page":"wiki/v.md","filter":[{"field":"t","is":"a","missing":true}]}',
           '{"name":"x","page":"wiki/v.md","filter":[],"limit":0}',
           '{"name":"x","page":"../v.md","filter":[]}',
           body(page="wiki/../v.md"), body(page="/wiki/v.md"), body(page="wiki/v.txt"), body(name=""),
           body(limit=True), body(limit=501), body(show="a"), body(sort={"field": "a", "order": "up"}),
           body(filter=[{"field": "t"}]), body(filter=[{"field": "t", "is": 1}]),
           body(filter=[{"field": "t", "missing": False}]), body(filter=[{"field": "t", "one_of": "a"}]),
           body(filter=[{"field": "t", "is": "a", "extra": 1}])]
    for i, b in enumerate(bad):
        check(f"bad view {i} is refused, naming the file", raises(lambda: parse_view(REL, b), REL + ":"), b)
    check("bad id is refused", raises(lambda: parse_view("design/views/Bad_1.json", body()), "design/views/Bad_1.json:"))


def test_parse_ok():
    v = parse_view(REL, body(filter=[{"field": "t", "has_tag": "a"}], sort={"field": "until", "order": "descending"},
                             show=["until"], limit=2))
    check("fields read", (v.id, v.name, v.page, v.sort_field, v.sort_order, v.show, v.limit)
          == ("x", "x", "wiki/v.md", "until", "descending", ("until",), 2))
    d = parse_view(REL, body())
    check("defaults", (d.limit, d.show, d.sort_field, d.sort_order) == (50, (), "title", "ascending"))


def test_missing_detail():
    v = view(filter=[{"field": "state", "is": "held"}])
    check("absent key does not match is", not matches(v, page(state=None)))
    check("absent key matches missing", matches(view(filter=[{"field": "state", "missing": True}]), page(state=None)))
    check("present key does not match missing", not matches(view(filter=[{"field": "state", "missing": True}]), page(state="a")))
    check("is_not matches an absent key", matches(view(filter=[{"field": "state", "is_not": "held"}]), page(state=None)))
    check("is_not refuses the value", not matches(view(filter=[{"field": "state", "is_not": "held"}]), page(state="held")))
    check("is matches", matches(v, page(state="held")))


def test_one_of_and_has_tag():
    one = view(filter=[{"field": "state", "one_of": ["a", "b"]}])
    check("one_of hits", matches(one, page(state="b")))
    check("one_of misses", not matches(one, page(state="c")) and not matches(one, page(state=None)))
    tag = view(filter=[{"field": "tags", "has_tag": "a"}])
    check("has_tag hits in flow form", matches(tag, page(tags="[a, b]")))
    check("has_tag misses", not matches(tag, page(tags="[ab, c]")) and not matches(tag, page(tags=None)))
    check("has_tag unquotes items", matches(tag, page(tags="['a', \"b c\"]")) and matches(
        view(filter=[{"field": "tags", "has_tag": "b c"}]), page(tags="['a', \"b c\"]")))
    check("every condition must hold", not matches(view(filter=[{"field": "state", "is": "a"}, {"field": "tags", "has_tag": "z"}]),
                                                   page(state="a", tags="[a]")))


def test_sort_missing_last_and_ties_by_title():
    ps = [page("B", until="2027-01-01"), page("A", until="2027-01-01"), page("C", until=None), page("D", until="2026-01-01")]
    for order, want in (("ascending", ["D", "A", "B", "C"]), ("descending", ["A", "B", "D", "C"])):
        out = render_view(view(sort_field="until", sort_order=order), ps, "private", [])
        got = [line[4:5] for line in out.splitlines()]
        check(f"{order}: missing last, ties by title", got == want, str(got))


def test_privacy_on_internal_page():
    ps = [page("A", vis="private"), page("B", vis=None), page("C", vis="internal"), page("D", vis="public")]
    out = render_view(view(), ps, "internal", [])
    check("internal view lists two pages", out.count("- [[") == 2 and "[[C]]" in out and "[[D]]" in out, out)
    check("private view lists all", render_view(view(), ps, "private", []).count("- [[") == 4)
    check("view with no tier lists only public", render_view(view(), ps, "", []).count("- [[") == 1)
    ps2 = [page("A", vis="unlisted"), page("B", vis="internal"), page("C", vis="public")]
    out = render_view(view(), ps2, "unlisted", [])
    check("unlisted view lists unlisted and public", "[[A]]" in out and "[[C]]" in out and "[[B]]" not in out, out)
    check("may_list unknown page tier is private", may_list("private", "weird") and not may_list("internal", "weird"))
    check("may_list unknown view tier is public", may_list("weird", "public") and not may_list("weird", "internal"))


def test_excluded_never_listed():
    ps = [page("A", path="wiki/crm/a.md", type="concept"), page("B", type="concept")]
    out = render_view(view(filter=[{"field": "type", "is": "concept"}]), ps, "private", ["wiki/crm/"])
    check("excluded page is not listed", "[[A]]" not in out and "[[B]]" in out, out)


def test_limit_and_overflow_line():
    ps = [page("A"), page("B"), page("C")]
    out = render_view(view(limit=2), ps, "private", [])
    check("limit 2 of 3", out.count("- [[") == 2 and out.endswith("*1 more page matches this view.*\n"), out)
    out = render_view(view(limit=1), ps, "private", [])
    check("plural overflow", out.endswith("*2 more pages match this view.*\n"), out)
    check("no overflow line at the limit", "more" not in render_view(view(limit=3), ps, "private", []))


def test_listable_matches_render():
    ps = [page("A", vis="private"), page("C", vis="internal"), page("D", vis="public")]
    check("listable applies the tier and counts before the limit",
          [p.title for p in listable(view(limit=1), ps, "internal", [])] == ["C", "D"])


def test_empty_line():
    check("empty view", render_view(view(), [], "private", []) == "*No pages match this view.*\n")


def test_show_appends():
    ps = [page("A", until="2027-03-31"), page("B")]
    out = render_view(view(show=["until"]), ps, "private", [])
    check("shown detail appended", "- [[A]] — d · until 2027-03-31\n" in out, out)
    check("page lacking the key has no suffix", "- [[B]] — d\n" in out, out)


def test_view_problems():
    v = view()
    ok = "<!-- generated:view-x -->\nold\n<!-- /generated:view-x -->\n"
    texts = {"wiki/views.md": ok}
    check("sound view has no problems", view_problems([v], texts.get) == [])
    p = view_problems([v], {}.get)
    check("missing page", len(p) == 1 and p[0].startswith("design/views/x.json:") and "wiki/views.md" in p[0], str(p))
    p = view_problems([v], {"wiki/views.md": "nothing\n"}.get)
    check("missing markers", len(p) == 1 and p[0].startswith("design/views/x.json:") and "view-x" in p[0], str(p))
    p = view_problems([v], {"wiki/views.md": ok + "<!-- generated:view-y -->\n"}.get)
    check("broken markers", len(p) == 1 and p[0].startswith("design/views/x.json:") and "view-y" in p[0], str(p))


def test_fix_round_1():
    ps = [page("A", vis="internal   # public | unlisted | private (default private)"), page("B", vis="private")]
    out = render_view(view(), ps, "internal   # public | unlisted | private (default private)", [])
    check("commented tiers on page and view are read", "[[A]]" in out and "[[B]]" not in out, out)
    out = render_view(view(), [page("zebra"), page("Apple"), page("xCO pilot"), page("Zed")], "private", [])
    check("default sort ignores case", [l[4:6] for l in out.splitlines()] == ["Ap", "xC", "ze", "Ze"], out)
    d = parse_view(REL, '{"name":"x","filter":[]}')
    check("page defaults to wiki/views.md", d.page == "wiki/views.md")
    check("a given page is still checked", raises(lambda: parse_view(REL, '{"name":"x","filter":[],"page":"v.md"}'), REL + ":"))
    check("filter as a dict is refused", raises(lambda: parse_view(REL, body(filter={"field": "t"})), REL + ":"))
    out = render_view(view(show=["until"]), [page("A", until="  ")], "private", [])
    check("empty shown value adds no suffix", out == "- [[A]] \u2014 d\n", out)
    ps = [page("A"), page("B", vis="private"), page("C", vis="private"), page("D", path="wiki/crm/d.md")]
    out = render_view(view(limit=1), ps, "internal", ["wiki/crm/"])
    check("hidden pages are not counted in overflow", out == "- [[A]] \u2014 d\n", out)


def test_load_views():
    with tempfile.TemporaryDirectory() as d:
        root = pathlib.Path(d)
        check("absent folder gives empty list", load_views(root) == [])
        (root / "design/views").mkdir(parents=True)
        (root / "design/views/b.json").write_text(body())
        (root / "design/views/a.json").write_text(body())
        check("sorted by id", [v.id for v in load_views(root)] == ["a", "b"])
        (root / "design/views/a-b.json").write_text(body())
        check("id order, not path order", [v.id for v in load_views(root)] == ["a", "a-b", "b"])
        (root / "design/views/a-b.json").unlink()
        (root / "design/views/c.json").write_text("{")
        check("first bad file raises", raises(lambda: load_views(root), "design/views/c.json:"))


def test_show_never_prints_a_title_the_page_may_not_name():
    hidden = page("Hidden", vis="private")
    old = page("Old", superseded_by="[[hidden]]")
    ok = page("Open", vis="public")
    new = page("New", superseded_by='"[[Open]]"')
    both = [hidden, old, ok, new]
    v = view(filter=[{"field": "superseded_by", "one_of": ["[[hidden]]", "[[Open]]"]}], show=["superseded_by"])
    out = render_view(v, both, "public", [])
    check("private title is absent from a public view", "idden" not in out and "[[Old]]" in out, out)
    check("public title is shown", "[[Open]]" in out.split("[[New]]")[1], out)
    check("a private view page still shows it", "[[hidden]]" in render_view(v, both, "private", []), "")
    check("an excluded page's title is dropped too",
          "idden" not in render_view(v, [page("Hidden", path="wiki/crm/h.md"), old], "private", ["wiki/crm/"]), "")


def test_show_drops_a_hidden_title_in_any_shape():
    hidden = page("Hidden", vis="private")
    hashed = page("X #2", vis="private")
    ok = page("Open", vis="public")
    shapes = ["[[Hidden|see this]]", '["[[Hidden]]", "[[Open]]"]', "[[[Hidden]], [[Open]]]", "[Hidden, Open]",
              "[Hidden]", "see [[Hidden]]", "[[Hidden#Section]]", "[[X #2]]"]
    for s in shapes:
        p = page("Row", parent=s)
        out = render_view(view(filter=[{"field": "parent", "is_not": ""}], show=["parent"]),
                          [hidden, hashed, ok, p], "public", [])
        check(f"hidden title dropped from {s!r}", "idden" not in out and "X #" not in out and "[[Row]]" in out, out)


def test_comments_in_values():
    p = page("C", confidence="high # checked")
    v = view(filter=[{"field": "confidence", "is": "high"}], show=["confidence"])
    out = render_view(v, [p], "public", [])
    check("a trailing comment does not stop a match", matches(v, p), "")
    check("a shown value drops its comment", out.rstrip().endswith("· confidence high"), out)


def main():
    print("views — read, filter, render\n")
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    if FAILED:
        print(f"\n{len(FAILED)} failed")
        sys.exit(1)
    print("\nall passed")


if __name__ == "__main__":
    main()
