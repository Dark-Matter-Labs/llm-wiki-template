#!/usr/bin/env python3
"""rebuild_bookkeeping.py — rebuild the derived bookkeeping after a save, and save it back.

The catalogue shelves, month log indexes and CLAUDE.md context block are derived from the pages.
After each save to main an automatic job runs this tool. It rewrites those parts, then (with
--save) commits only them and pushes to main, retrying if main moved. It never commits a change
outside the bookkeeping: if one exists it stops with exit code 2.

  python3 tools/rebuild_bookkeeping.py                       # rebuild, print changed paths
  python3 tools/rebuild_bookkeeping.py --save --remote URL   # rebuild, commit, push (exit 0, 1 or 2)

Exit 0: saved or nothing to do. Exit 1: out of tries, not detached, or main could not be fetched.
Exit 2: a change outside the bookkeeping, or HEAD is not on main. It never saves commits main lacks.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

from bookkeeping import (catalogue_problems, load_config, other_changed, read_page, read_pages, render_rows,
                         replace_regions)
from views import load_views, render_view, view_problems

MESSAGE = "chore: rebuild the catalogue, log index and context [skip ci]"
AUTHOR = ("-c", "user.name=dino-bookkeeper", "-c", "user.email=dino-bookkeeper@users.noreply.github.com")
TOOLS = ("sync_log_index.py", "wiki_context.py")


def _git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=check)


def _changed(root: Path) -> list[str]:
    """Paths that differ from HEAD: tracked changes plus new files (a new month index is untracked)."""
    tracked = _git(root, "diff", "--name-only", "-z", "HEAD").stdout
    new = _git(root, "ls-files", "--others", "--exclude-standard", "-z").stdout
    return sorted(p for p in (tracked + new).split("\0") if p)


def _redact(text: str, remote: str) -> str:
    """The text with the remote URL's credentials removed, safe for a CI log."""
    safe = re.sub(r"://[^/@\s]+@", "://***@", remote)
    return re.sub(r"://[^/@\s]+@", "://***@", text.replace(remote, safe)).strip()


# Clears a token the checkout persisted, so the one in the remote URL is the one used.
MAIN = "refs/heads/main"
NO_EXTRAHEADER = ("-c", "http.https://github.com/.extraheader=")


def _say(text: str) -> None:
    print(text, file=sys.stderr)


def _read_utf8(f: Path, rel: str) -> str:
    try:
        return f.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise ValueError(f"{rel}: not valid UTF-8") from None


def rebuild(root: Path) -> list[str]:
    """Rewrite every derived part; return the tracked paths that now differ from HEAD."""
    root = Path(root)
    config = load_config(root)
    if config is None:
        return []
    def read(rel: str) -> str | None:
        f = root / rel
        return _read_utf8(f, rel) if f.is_file() else None
    if problems := catalogue_problems(config, read):
        raise ValueError(problems[0])
    views = load_views(root)
    if problems := list(dict.fromkeys(view_problems(views, read))):
        raise ValueError(problems[0])
    pages = read_pages(root, config)
    rows = render_rows(pages, config)
    by_file: dict[str, dict[str, str]] = {}
    for r in config["regions"]:
        by_file.setdefault(r["file"], {})[r["name"]] = rows[r["name"]]
    for v in views:
        page = read_page(v.page, read(v.page))
        tier = page.fields.get("visibility", "") if page else ""  # no readable page: "" counts as public
        by_file.setdefault(v.page, {})[f"view-{v.id}"] = render_view(v, pages, tier, config["exclude_paths"])
    for rel, inner in by_file.items():
        f = root / rel
        old = _read_utf8(f, rel)
        new = replace_regions(old, inner)
        if new != old:
            f.write_text(new, encoding="utf-8")
    for tool in TOOLS:
        path = root / "tools" / tool
        if path.is_file():
            run = subprocess.run([sys.executable, str(path), "--rebuild"], cwd=root, capture_output=True, text=True)
            if run.returncode:
                raise RuntimeError(f"{tool} failed: {(run.stderr or run.stdout).strip()}")
    return _changed(root)


def outside(root: Path) -> list[str]:
    """Changed paths that differ from HEAD in more than the bookkeeping."""
    root = Path(root)
    found = []
    for rel in _changed(root):
        base = _git(root, "show", f"HEAD:{rel}", check=False)
        f = root / rel
        head = f.read_text(encoding="utf-8") if f.is_file() else None
        if other_changed(rel, base.stdout if base.returncode == 0 else None, head):
            found.append(rel)
    return found


def save(root: Path, remote: str, tries: int = 3) -> int:
    """0 saved or nothing to do, 1 out of tries, not detached or no main, 2 outside change or HEAD not on main."""
    root = Path(root)
    if _git(root, "symbolic-ref", "-q", "HEAD", check=False).returncode == 0:
        _say("not saved: a branch is checked out, and a retry would move it. Run it on a detached HEAD, as the rebuild workflow does.")
        return 1
    # The key can push to main past review, so only ever save on top of commits main already has.
    # refs/heads/main, never plain "main": git would pick a tag of that name first.
    fetched = _git(root, *NO_EXTRAHEADER, "fetch", remote, MAIN, check=False)
    if fetched.returncode != 0:
        _say(f"not saved: could not fetch main: {_redact(fetched.stderr, remote)}")
        return 1
    for attempt in range(1, tries + 1):
        if _git(root, "merge-base", "--is-ancestor", "HEAD", "FETCH_HEAD", check=False).returncode != 0:
            _say("HEAD is not on main. Refusing to save unreviewed commits.")
            return 2
        changed = rebuild(root)
        if not changed:
            return 0
        blocked = outside(root)
        if blocked:
            _say("not saved: changes outside the bookkeeping:")
            for rel in blocked:
                _say(rel)
            return 2
        _git(root, "add", "--", *changed)
        _git(root, *AUTHOR, "commit", "-m", MESSAGE)
        pushed = _git(root, *NO_EXTRAHEADER, "push", remote, f"HEAD:{MAIN}", check=False)
        if pushed.returncode == 0:
            return 0
        _say(f"push refused (try {attempt} of {tries}): {_redact(pushed.stderr, remote)}")
        # Refused: main moved. Drop our own commit and redo it on the new main.
        if _git(root, *NO_EXTRAHEADER, "fetch", remote, MAIN, check=False).returncode == 0:
            _git(root, "reset", "--hard", "FETCH_HEAD")
        else:
            _git(root, "reset", "--hard", "HEAD~1")
    _say(f"not saved: gave up after {tries} tries")
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--save", action="store_true", help="commit and push the rebuilt files")
    ap.add_argument("--remote", help="push URL (required with --save)")
    args = ap.parse_args()
    if args.save and not args.remote:
        ap.error("--save needs --remote")
    root = Path(__file__).resolve().parent.parent
    try:
        if load_config(root) is None:
            print("not live here: nothing to rebuild")
            return 0
        if args.save:
            return save(root, args.remote)
        print("\n".join(rebuild(root)))
        return 0
    except (ValueError, RuntimeError) as e:
        print(e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
