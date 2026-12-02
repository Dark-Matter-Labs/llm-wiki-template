#!/usr/bin/env python3
"""bookkeeping.py — the shared core for derived bookkeeping files.

Catalogue shelves, the router, month log indexes and the CLAUDE.md context block used to be
edited by hand in every proposal, so proposals clashed. They are now rebuilt from the pages.
This module holds what the rebuild tool, the proposal check and the migration share: reading
pages, deciding which shelf a page sits on, rendering rows, and reading or replacing the
generated regions of a file.

A generated region is `<!-- generated:NAME -->` ... `<!-- /generated:NAME -->`. A row is
`- [[title]] — description`. Standard library only.
"""

from __future__ import annotations

import json
import re
import types
from pathlib import Path
from typing import Mapping, NamedTuple

from check_frontmatter import TOP_LEVEL, frontmatter

CONFIG_PATH = "design/bookkeeping.json"
MONTH_INDEX = re.compile(r"^wiki/log/\d{4}-\d{2}\.md$")
REGION = re.compile(r"^(<!-- generated:([a-z0-9-]+) -->\n)(.*?)(?=^<!-- /generated:\2 -->)", re.S | re.M)
SKIPPED = ("wiki/index.md", "wiki/log.md")
SKIPPED_DIRS = ("wiki/index/", "wiki/log/")


class Page(NamedTuple):
    path: str
    title: str
    type: str
    status: str
    description: str
    shelf: str
    fields: Mapping[str, str] = types.MappingProxyType({})  # every top-level detail, unquoted


def load_config(root: Path) -> dict | None:
    """The wiki's bookkeeping config with defaults filled in, or None when the wiki is not live."""
    f = Path(root) / CONFIG_PATH
    if not f.is_file():
        return None
    try:
        config = json.loads(f.read_text(encoding="utf-8"))
    except ValueError as e:
        raise ValueError(f"{CONFIG_PATH}: not valid JSON ({e})") from None
    regs = config.get("regions") if isinstance(config, dict) else None
    if not isinstance(regs, list):
        raise ValueError(f"{CONFIG_PATH}: 'regions' must be a list")
    for i, r in enumerate(regs):
        name = r.get("name") if isinstance(r, dict) else None
        if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9-]+", name):
            raise ValueError(f"{CONFIG_PATH}: region {i} needs a 'name' of lowercase letters, digits and hyphens")
        if not isinstance(r.get("file"), str):
            raise ValueError(f"{CONFIG_PATH}: region {name!r} needs a 'file'")
        if r["file"].startswith("/") or ".." in r["file"].split("/"):
            raise ValueError(f"{CONFIG_PATH}: region {name!r} file must stay inside the wiki")
        for key in ("types", "statuses"):
            _strings(r.get(key, []), f"region {name!r} {key}")
    names = [r["name"] for r in regs]
    if dupes := sorted({n for n in names if names.count(n) > 1}):
        raise ValueError(f"{CONFIG_PATH}: region name {dupes[0]!r} is used twice")
    _strings(config.get("exclude_paths", []), "exclude_paths")
    return {**config, "regions": [{**r, "types": r.get("types", []), "statuses": r.get("statuses", [])}
                                  for r in regs],
            "exclude_paths": config.get("exclude_paths", [])}


def _strings(value, what: str) -> None:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(f"{CONFIG_PATH}: {what} must be a list of strings")


def _unquote(v: str) -> str:
    v = v.strip()
    if len(v) < 2 or v[0] != v[-1] or v[0] not in "'\"":
        return v
    if v[0] == "'":
        return v[1:-1].replace("''", "'")
    try:
        return json.loads(v)  # shortcut: only the escapes YAML shares with JSON; YAML-only ones fall through
    except ValueError:
        return v[1:-1].replace('\\"', '"').replace("\\\\", "\\")


def read_page(rel: str, text: str) -> Page | None:
    """The page at repo-relative path `rel`, or None when it is skipped or has no title."""
    if not rel.startswith("wiki/") or not rel.endswith(".md") or rel in SKIPPED or rel.startswith(SKIPPED_DIRS):
        return None
    block = frontmatter(text)
    fields = {m.group(1): _unquote(m.group(2))
              for m in map(TOP_LEVEL.match, (block or "").splitlines()) if m}
    if not fields.get("title"):
        return None
    return Page(rel, fields["title"], fields.get("type", ""), fields.get("status", ""),
                fields.get("description", ""), fields.get("shelf", ""), types.MappingProxyType(fields))


def read_pages(root: Path, config: dict) -> list[Page]:
    root = Path(root)
    pages = (read_page(f.relative_to(root).as_posix(), f.read_text(encoding="utf-8", errors="replace"))
             for f in sorted((root / "wiki").rglob("*.md")))
    return [p for p in pages if p]


def _excluded(page: Page, config: dict) -> bool:
    return page.path.startswith(tuple(config.get("exclude_paths", [])))


def placement(page: Page, config: dict) -> str | None:
    """Region name for the page: shelf field, then statuses, then types."""
    if _excluded(page, config) or page.shelf == "none":
        return None
    regs = config["regions"]
    names = [r["name"] for r in regs]
    if page.shelf:
        return page.shelf if page.shelf in names else None
    for key, value in (("statuses", page.status), ("types", page.type)):
        for r in regs:
            if value and value in r[key]:
                return r["name"]
    return None


def unplaceable(page: Page, config: dict) -> str | None:
    """Why the page cannot be listed, or None."""
    if _excluded(page, config) or page.shelf == "none":
        return None
    if any(bad in page.title for bad in ("|", "[[", "]]")):
        return "title contains |, [[ or ]]"
    if page.shelf and page.shelf not in [r["name"] for r in config["regions"]]:
        return f"shelf {page.shelf!r} names no region"
    if placement(page, config) is None:
        return f"no region for type {page.type!r} or status {page.status!r}, and no shelf field"
    return None


def row(page: Page) -> str:
    """The catalogue line for a page, with its trailing newline."""
    return f"- [[{page.title}]] — {' '.join(page.description.split())}\n"


def render_rows(pages: list[Page], config: dict) -> dict[str, str]:
    """Region name to inner text; every region is present, empty if nothing lands in it."""
    by_region: dict[str, list[Page]] = {r["name"]: [] for r in config["regions"]}
    for p in pages:
        region = placement(p, config)
        if region:
            by_region[region].append(p)
    return {name: "".join(row(p) for p in sorted(ps, key=lambda p: p.title.casefold()))
            for name, ps in by_region.items()}


MARKER = re.compile(r"^<!-- (/?)generated:([a-z0-9-]+) -->$", re.M)  # alone on its line, as REGION reads it


def broken_markers(text: str) -> list[str]:
    """Names of regions whose opening and closing markers do not pair up, in order of first fault."""
    bad, opened, seen = [], set(), set()
    for m in MARKER.finditer(text):
        name = m.group(2)
        if m.group(1) == "" and name not in seen:  # a name that opens twice is a fault
            opened.add(name)
            seen.add(name)
        elif m.group(1) == "/" and name in opened:
            opened.discard(name)
        else:
            bad.append(name)
    bad += [n for n in sorted(opened)]
    return list(dict.fromkeys(bad))


def regions(text: str) -> dict[str, str]:
    return {m.group(2): m.group(3) for m in REGION.finditer(text)}


def replace_regions(text: str, inner: dict[str, str]) -> str:
    return REGION.sub(lambda m: m.group(1) + inner.get(m.group(2), m.group(3)), text)


def _context_re() -> re.Pattern:
    from wiki_context import END, START  # lazy: only the checks that read CLAUDE.md need wiki_context
    return re.compile(f"({re.escape(START)})(.*?)({re.escape(END)})", re.S)


def _context(text: str) -> list[str]:
    return [m.group(2) for m in _context_re().finditer(text)]


def strip_generated(path: str, text: str | None) -> str | None:
    """The text with generated parts blanked; None when absent or a whole generated file."""
    if text is None or MONTH_INDEX.match(path):
        return None
    text = REGION.sub(lambda m: m.group(1), text)
    return _context_re().sub(lambda m: m.group(1) + m.group(3), text)


def bookkeeping_changed(path: str, base: str | None, head: str | None) -> bool:
    if MONTH_INDEX.match(path):
        return base != head
    b, h = base or "", head or ""
    rb, rh = regions(b), regions(h)
    # A region on one side only, with nothing inside, is structure (a section added or removed).
    one_sided = {k: v for k, v in {**rb, **rh}.items() if (k in rb) != (k in rh)}
    return (any(rb[k] != rh[k] for k in rb.keys() & rh.keys()) or any(one_sided.values())
            or _context(b) != _context(h))


def catalogue_problems(config: dict, read) -> list[str]:
    """Plain findings for configured regions whose file or markers cannot be rebuilt.

    `read(rel)` returns a file's text or None."""
    out = []
    for rel in dict.fromkeys(r["file"] for r in config["regions"]):
        text = read(rel)
        if text is None:
            out.append(f"{rel}: configured catalogue file does not exist")
            continue
        broken = broken_markers(text)
        out += [f'{rel}: region marker "{n}" has no matching pair' for n in broken]
        have = regions(text)
        out += [f'{rel}: region "{r["name"]}" is configured but its markers are missing'
                for r in config["regions"] if r["file"] == rel and r["name"] not in have | dict.fromkeys(broken)]
    return out


def other_changed(path: str, base: str | None, head: str | None) -> bool:
    return strip_generated(path, base) != strip_generated(path, head)
