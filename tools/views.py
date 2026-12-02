#!/usr/bin/env python3
"""views.py — saved views: a filter on page details, kept as a list inside a marked region.

A view is one file, design/views/<id>.json. This module parses a view, picks the pages it lists
and renders its rows. The rebuild fills each view's region, and the proposal check guards the views.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Callable, NamedTuple

from bookkeeping import Page, broken_markers, regions, row

VIEWS_DIR = "design/views"
KEYS = {"name", "page", "filter", "sort", "show", "limit"}
TESTS = ("is", "is_not", "one_of", "missing", "has_tag")
TIERS = {"private": {"private", "internal", "unlisted", "public"}, "internal": {"internal", "public"},
         "unlisted": {"unlisted", "public"}, "public": {"public"}}


class View(NamedTuple):
    id: str
    name: str
    page: str
    filter: tuple
    sort_field: str
    sort_order: str
    show: tuple
    limit: int


def _str(v) -> bool:
    return isinstance(v, str)


def _condition(rel: str, i: int, c) -> dict:
    at = f"{rel}: filter condition {i + 1}"
    if not isinstance(c, dict) or not _str(c.get("field")) or not c["field"]:
        raise ValueError(f"{at} needs a text 'field'")
    unknown = set(c) - {"field", *TESTS}
    if unknown:
        raise ValueError(f"{at} has an unknown key: {sorted(unknown)[0]}")
    given = [t for t in TESTS if t in c]
    if len(given) != 1:
        raise ValueError(f"{at} needs exactly one of {', '.join(TESTS)}")
    t, v = given[0], c[given[0]]
    ok = {"one_of": isinstance(v, list) and all(map(_str, v)), "missing": v is True}.get(t, _str(v))
    if not ok:
        raise ValueError(f"{at} has a wrong value for '{t}'")
    return dict(c)


def parse_view(rel: str, text: str) -> View:
    """The view in file `rel` (repo-relative); ValueError, starting with `<rel>:`, when it is wrong."""
    vid = Path(rel).stem
    if not re.fullmatch(r"[a-z0-9-]+", vid):
        raise ValueError(f"{rel}: the file name must use only a-z, 0-9 and hyphens")
    try:
        d = json.loads(text)
    except ValueError as e:
        raise ValueError(f"{rel}: this is not valid JSON ({e})") from None
    if not isinstance(d, dict):
        raise ValueError(f"{rel}: the file must hold one JSON object")
    unknown = set(d) - KEYS
    if unknown:
        raise ValueError(f"{rel}: unknown key '{sorted(unknown)[0]}'")
    if not _str(d.get("name")) or not d["name"].strip():
        raise ValueError(f"{rel}: 'name' must be a non-empty text")
    page = d.get("page", "wiki/views.md")
    if not _str(page) or not page.startswith("wiki/") or not page.endswith(".md") or ".." in page.split("/"):
        raise ValueError(f"{rel}: 'page' must be a path under wiki/ ending in .md, with no '..'")
    if not isinstance(d.get("filter"), list):
        raise ValueError(f"{rel}: 'filter' must be a list of conditions")
    conds = tuple(_condition(rel, i, c) for i, c in enumerate(d["filter"]))
    sort = d.get("sort", {"field": "title", "order": "ascending"})
    if (not isinstance(sort, dict) or set(sort) != {"field", "order"} or not _str(sort["field"]) or not sort["field"]
            or sort["order"] not in ("ascending", "descending")):
        raise ValueError(f"{rel}: 'sort' must be {{field, order}} with order ascending or descending")
    show = d.get("show", [])
    if not isinstance(show, list) or not all(map(_str, show)):
        raise ValueError(f"{rel}: 'show' must be a list of field names")
    limit = d.get("limit", 50)
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
        raise ValueError(f"{rel}: 'limit' must be a whole number from 1 to 500")
    return View(vid, d["name"], page, conds, sort["field"], sort["order"], tuple(show), limit)


def load_views(root: Path) -> list[View]:
    folder = Path(root) / VIEWS_DIR
    if not folder.is_dir():
        return []
    return [parse_view(f"{VIEWS_DIR}/{f.name}", f.read_text(encoding="utf-8", errors="replace"))
            for f in sorted(folder.glob("*.json"), key=lambda f: f.stem)]


def _tags(raw: str) -> list[str]:
    inner = raw.strip()
    inner = inner[1:-1] if inner.startswith("[") and inner.endswith("]") else inner
    out = []
    for t in inner.split(","):
        t = t.strip()
        out.append(t[1:-1] if len(t) > 1 and t[0] == t[-1] and t[0] in "'\"" else t)
    return [t for t in out if t]


def _plain(v: str) -> str:
    """Cut a trailing ' # comment' and surrounding space, as export.py does (it does not lowercase, nor do we)."""
    m = re.search(r"\s+#", v)
    return (v[:m.start()] if m else v).strip()


def _holds(c: dict, page: Page) -> bool:
    v = page.fields.get(c["field"])
    v = None if v is None else _plain(v)
    if "missing" in c:
        return v is None or not v.strip()
    if "is_not" in c:
        return v != c["is_not"]
    if v is None:
        return False
    if "is" in c:
        return v == c["is"]
    if "one_of" in c:
        return v in c["one_of"]
    return c["has_tag"] in _tags(v)  # shortcut: flow form `[a, b]` only, as every page uses it


def matches(view: View, page: Page) -> bool:
    return all(_holds(c, page) for c in view.filter)


def may_list(view_tier: str, page_tier: str) -> bool:
    """An unknown page tier counts as private and an unknown view tier as public: the closed reading."""
    view_tier, page_tier = _plain(view_tier), _plain(page_tier)
    page_tier = page_tier if page_tier in TIERS else "private"
    return page_tier in TIERS.get(view_tier, TIERS["public"])


def _sorted(view: View, pages: list[Page]) -> list[Page]:
    by_title = sorted(pages, key=lambda p: p.title.casefold())
    have = [p for p in by_title if (p.fields.get(view.sort_field) or "") != ""]
    rest = [p for p in by_title if p not in have]  # shortcut: list scan, fine for hundreds of pages
    have.sort(key=lambda p: p.fields[view.sort_field].casefold(), reverse=view.sort_order == "descending")  # stable: ties keep title order
    return have + rest


def may_name(view_tier: str, p: Page, exclude_paths: list[str]) -> bool:
    """The one privacy filter: the view's page may list or name `p` only if it is not excluded and its tier allows."""
    return not p.path.startswith(tuple(exclude_paths)) and may_list(view_tier, p.fields.get("visibility") or "private")


def listable(view: View, pages: list[Page], view_tier: str, exclude_paths: list[str]) -> list[Page]:
    """Every page the view lists, before its limit: not excluded, allowed by tier, matching, sorted."""
    return _sorted(view, [p for p in pages if may_name(view_tier, p, exclude_paths) and matches(view, p)])


def _named(value: str) -> list[str]:
    """The page titles a shown value may name: the whole value, each comma or list piece, and every [[link]] in it.
    A link counts with and without its '#section', since a title may itself hold ' #'."""
    bare = lambda t: t.strip().strip("\"'").removeprefix("[[").removesuffix("]]").strip().casefold()  # noqa: E731
    links = re.findall(r"\[\[\s*([^\[\]|]+)", value)
    return [bare(value), *map(bare, value.split(",")), *map(bare, _tags(value)),
            *(s.strip().casefold() for l in links for s in (l, l.split("#")[0]))]


def render_view(view: View, pages: list[Page], view_tier: str, exclude_paths: list[str]) -> str:
    """The inner text of the view's region."""
    kept = listable(view, pages, view_tier, exclude_paths)
    lines = []
    barred = {p.title.casefold() for p in pages if not may_name(view_tier, p, exclude_paths)}  # titles this page may not print

    def shown(p: Page, f: str) -> str:
        raw = p.fields.get(f, "")
        v = _plain(raw)
        return "" if barred.intersection(_named(raw) + _named(v)) else v  # raw too: a comment cut may split a title

    for p in kept[:view.limit]:
        extra = "".join(f" · {f} {v}" for f in view.show if (v := shown(p, f)))
        lines.append(row(p).rstrip("\n") + extra + "\n")
    more = len(kept) - view.limit
    if more > 0:
        lines.append("*1 more page matches this view.*\n" if more == 1 else f"*{more} more pages match this view.*\n")
    return "".join(lines) or "*No pages match this view.*\n"


def view_problems(views: list[View], read: Callable[[str], str | None]) -> list[str]:
    """Each view whose page is missing, lacks its markers, or has broken markers."""
    out = []
    for v in views:
        at = f"{VIEWS_DIR}/{v.id}.json:"
        text = read(v.page)
        if text is None:
            out.append(f"{at} the page {v.page} does not exist")
        elif broken_markers(text):
            out.append(f"{at} the page {v.page} has broken markers for: {', '.join(broken_markers(text))}")
        elif f"view-{v.id}" not in regions(text):
            out.append(f"{at} the page {v.page} has no markers for view-{v.id}")
    return out
