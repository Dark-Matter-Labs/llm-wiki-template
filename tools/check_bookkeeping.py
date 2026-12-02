#!/usr/bin/env python3
"""check_bookkeeping.py — refuse a proposal that edits the rebuilt bookkeeping by hand.

The catalogue, month log indexes and CLAUDE.md context block rebuild themselves after each save
(tools/rebuild_bookkeeping.py), so a hand edit only causes clashes. This check also refuses a new
page the catalogue cannot place. It compares HEAD with the merge base, so bookkeeping the job saved
on main after the proposal branched never counts as the proposal's change. A wiki is live when
design/bookkeeping.json exists at the merge base; otherwise it passes.
A new page with a description over 200 characters only prints a reminder.

  python3 tools/check_bookkeeping.py --base origin/main
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from bookkeeping import (CONFIG_PATH, MONTH_INDEX, bookkeeping_changed, broken_markers, catalogue_problems,
                         load_config, read_page, read_pages, regions, replace_regions, unplaceable)
from views import VIEWS_DIR, listable, parse_view, view_problems

HAND_EDIT = ("edits the rebuilt bookkeeping. Remove this change. "
             "The catalogue, log index and context rebuild themselves after the save.")


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def show(rev: str, path: str) -> str | None:
    r = subprocess.run(["git", "show", f"{rev}:{path}"], capture_output=True)
    return r.stdout.decode("utf-8", errors="replace").replace("\r\n", "\n") if r.returncode == 0 else None


def changes(base: str) -> list[tuple[str, str, str]]:
    """(status, old path, new path) for each path changed since `base`; renames count as modified."""
    parts = git("diff", "--name-status", "-z", "-M", base, "HEAD").split("\0")
    out, i = [], 0
    while i < len(parts) and parts[i]:
        status = parts[i][0]
        if status in "RC":
            out.append(("M", parts[i + 1], parts[i + 2]))
            i += 3
        else:
            out.append((status, parts[i + 1], parts[i + 1]))
            i += 2
    return out


def read_head(path: str) -> str | None:
    f = Path(path)
    return f.read_bytes().decode("utf-8", errors="replace").replace("\r\n", "\n") if f.is_file() else None


def generated_files(base: str, config: dict) -> set[str]:
    """Files that can hold generated parts: the configured region files, at HEAD or at the base."""
    files = {r["file"] for r in config["regions"]}
    try:
        files |= {r["file"] for r in json.loads(show(base, CONFIG_PATH))["regions"]}
    except (ValueError, KeyError, TypeError):
        pass  # an unreadable base config adds nothing: HEAD's config still counts
    for v in head_views()[0] + base_views(base):
        files.add(v.page)
    return files


def is_view_file(path: str) -> bool:
    return path.startswith(f"{VIEWS_DIR}/") and path.endswith(".json") and path.count("/") == 2


def head_views() -> tuple[list, list[str]]:
    """The view files at HEAD that parse, and an error for each that does not."""
    views, errors = [], []
    for f in sorted(Path(VIEWS_DIR).glob("*.json")):
        rel = f"{VIEWS_DIR}/{f.name}"
        try:
            views.append(parse_view(rel, read_head(rel) or ""))
        except ValueError as e:
            errors.append(str(e))
    return views, errors


def base_views(base: str, only: str | None = None) -> list:
    """Views at the base that parse; a broken one adds nothing."""
    names = git("ls-tree", "-r", "--name-only", base, "--", f"{VIEWS_DIR}/").split("\n")
    out = []
    for rel in filter(is_view_file, names):
        if only and rel != only:
            continue
        try:
            out.append(parse_view(rel, show(base, rel) or ""))
        except ValueError:
            pass
    return out


def match_count(view, config: dict) -> int:
    """Rows the view would list before its limit, after exclusion and privacy."""
    text = read_head(view.page)
    page = read_page(view.page, text) if text is not None else None
    tier = page.fields.get("visibility", "") if page else ""
    return len(listable(view, read_pages(Path("."), config), tier, config["exclude_paths"]))


def stray_regions(rel: str, text: str | None, view_ids: set[str], view_page: dict[str, str]) -> list[str]:
    """A finding for each view region on page `rel` whose view file is gone or names another page."""
    out = []
    for n in regions(text or ""):
        if n.startswith("view-") and n[5:] not in view_ids:
            out.append(f'{rel}: region "{n}" has no view file')
        elif n.startswith("view-") and view_page.get(n[5:], rel) != rel:
            out.append(f'{rel}: region "{n}" has no view file that names this page')
    return out


def findings(base: str) -> list[str]:
    if show(base, CONFIG_PATH) is None:
        return []
    out = []
    try:
        config = load_config(Path("."))
    except ValueError as e:
        return [f"{CONFIG_PATH}: {e}"]
    if config is None:
        return [f"{CONFIG_PATH}: removed. A wiki cannot leave the rebuilt bookkeeping in a proposal."]
    out += catalogue_problems(config, read_head)
    excluded = lambda path: path.startswith(tuple(config["exclude_paths"]))  # noqa: E731
    titles: dict[str, list[str]] = {}
    for p in read_pages(Path("."), config):
        if not excluded(p.path):
            titles.setdefault(p.title, []).append(p.path)
    holders = generated_files(base, config)
    can_hold = lambda path: path in holders or path == "CLAUDE.md" or bool(MONTH_INDEX.match(path))  # noqa: E731
    views, view_errors = head_views()
    out += view_errors + view_problems(views, read_head)
    for page in sorted({v.page for v in views}):
        try:
            Path(page).read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            out.append(f"{page}: not valid UTF-8, so the views on it cannot be rebuilt")
        except OSError:
            pass  # a missing page is already reported by view_problems
    view_ids = {f.stem for f in Path(VIEWS_DIR).glob("*.json")}
    view_page = {v.id: v.page for v in views}
    all_changes = changes(base)
    # a view that was deleted, renamed or moved off its page leaves that page to be checked for markers
    orphan_pages = {v.page for _, old, _ in all_changes if is_view_file(old)
                    for v in base_views(base, old) if view_page.get(v.id) != v.page}
    for status, old, new in all_changes:
        if not any(p.endswith((".md", ".json")) for p in (old, new)):
            continue  # binaries and other files hold nothing this check looks at
        head = read_head(new) if status != "D" else None
        if status != "D" and is_view_file(new):
            try:
                v = parse_view(new, head or "")
                print(f"view: {v.id} matches {match_count(v, config)} pages")
            except ValueError as e:
                out.append(str(e))
        if head is not None and new.startswith("wiki/") and new.endswith(".md"):
            out += stray_regions(new, head, view_ids, view_page)
        if can_hold(new) or can_hold(old):
            before = show(base, old)
            if before is not None:  # a view retired, renamed or moved off this page may take its filled region with it
                gone = {n: "" for n in regions(before) if n.startswith("view-") and view_page.get(n[5:]) != new
                        and n not in regions(head or "")}
                before = replace_regions(before, gone)
            if bookkeeping_changed(new, before, head):
                out.append(f"{new}: {HAND_EDIT}")
        if can_hold(new):
            out += [f'{new}: region marker "{name}" has no matching pair' for name in broken_markers(head or "")]
        orphan_pages.discard(new)
        p = read_page(new, head) if head is not None else None
        if not p:
            continue
        if reason := unplaceable(p, config):
            out.append(f"{new}: {reason}")
        if not p.description.strip():
            out.append(f"{new}: has no description")
        elif status == "A" and len(p.description) > 200:
            print(f"reminder: {new}: description is {len(p.description)} characters. "
                  "A catalogue line reads best at 200 or fewer.")
        if not excluded(new):
            out += [f"{new}: has the same title as {o}" for o in titles.get(p.title, []) if o != new]
    for rel in sorted(orphan_pages):  # the page was not itself changed
        text = read_head(rel)
        out += stray_regions(rel, text, view_ids, view_page)
    return list(dict.fromkeys(out))


def run(base_ref: str) -> int:
    if show(base_ref, CONFIG_PATH) is None and subprocess.run(
            ["git", "rev-parse", "--verify", "-q", base_ref], capture_output=True).returncode == 0:
        print("not live here: nothing to check")  # before the merge base: a shallow checkout may lack one
        return 0
    base = git("merge-base", base_ref, "HEAD").strip()
    if show(base, CONFIG_PATH) is None:
        print("not live here: nothing to check")
        return 0
    found = findings(base)
    print("\n".join(found) if found else "bookkeeping check: clean")
    return 1 if found else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", required=True, help="the branch the proposal is measured against")
    ref = ap.parse_args(argv).base
    try:
        return run(ref)
    except subprocess.CalledProcessError as e:
        why = (e.stderr or "").strip() or "is the history fetched? the checks need fetch-depth: 0"
        print(f"check_bookkeeping: git {' '.join(e.cmd[1:3])} failed: {why}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
