#!/usr/bin/env python3
"""debt_registers.py — the known problems the checks let through, oldest first, and their totals over time.

    python3 tools/debt_registers.py                  # totals now and four weeks ago, and the five oldest to decide
    python3 tools/debt_registers.py --oldest 10      # more of them
    python3 tools/debt_registers.py --json           # for waiting.py and system_snapshot.py

## Why this exists

Several checks keep a register of problems they let through on purpose, so a save is not blocked by old debt:
`tools/sources-baseline.json` (sources a page cites that are not in raw/), `tools/links-baseline.json` (links to
pages that do not exist), `tools/drift-baseline.json` (shared files whose copies disagree) and
`tools/prose-baseline.json` (house-style findings in older pages) and `tools/notes-only-baseline.json` (pages that
rest only on a meeting tool's notes, from `notes_only.py`, added 7 December 2026). Each one says it "must only ever shrink".

Nothing ever asked a person to shrink them. On 6 December 2026, indy's sources register had listed the same 30
missing sources since 12 October, and its drift register had grown from 33 to 35. xco-team-wiki listed 498
missing sources. The same pattern is in Michael Tuszynski's "The Lint Ran Every Week. The Dead-Link Count Never
Went Down." (mpt.solutions, read 6 December 2026): ten weeks of weekly detection, and no repair, because each
repair is a decision a script cannot make and nothing put the decision in front of a person. Gurden asked for
this the same day: every Monday, the oldest entries become decisions, and the totals are shown over time.

## What it does, and what it never does

It reads the registers and their history in git. It never edits a register, a page or raw/, and it never
decides. The Monday "What's waiting" issue (`waiting.py`) shows the five oldest open entries with the choices for
each. A person answers, and Claude does the fix or records the answer.

An entry a person decides to keep goes in `design/registers-kept.json`, with the reason, who and when, so it is
not asked again:

    {"kept": [{"register": "sources", "entry": "raw/x.pdf", "reason": "Lives only on Indy's computer",
               "by": "Indy", "date": "2026-12-08"}]}

A drift entry whose reason starts "CORRECT AND PERMANENT", or that carries `per_repo` or `permanent`, is kept
already. The prose register is counted, never listed: its entries are style findings in older pages, fixed when
a page is next edited, and there is no decision in them.

## How "oldest" is dated

From the register's own history in git: the first commit that added the entry. These wikis' histories were
rewritten on 30 November 2026, so an entry present in the first commit is dated "before" that day. The register's
`recorded` field is when the register started, not when an entry joined it, so it is never used as an entry's age.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
KEPT = pathlib.Path("design") / "registers-kept.json"

#: The registers this tool knows, in the order their entries are listed when two share a date. Anything else
#: matching tools/*-baseline.json is counted under its file name and never listed.
KNOWN = {
    "sources": {
        "file": "tools/sources-baseline.json",
        "what": "A page cites a source that is not in raw/",
        "choices": ["add the file to raw/", "point the citation at the right file", "remove the citation",
                    "keep it: the file lives somewhere else (say where)"],
    },
    "links": {
        "file": "tools/links-baseline.json",
        "what": "A link points at a page that does not exist",
        "choices": ["point it at an existing page", "write the page", "make it plain text"],
    },
    "drift": {
        "file": "tools/drift-baseline.json",
        "what": "A file several wikis share has copies that disagree",
        "choices": ["bring the copies into line", "keep them different (say why)"],
        # The shared layer is the steward's, so its drift is decided once, in the wiki the layer is copied from.
        # Every other wiki counts it and never asks its owner.
        "source_only": True,
    },
    "notes": {
        "file": "tools/notes-only-baseline.json",
        "what": "A page rests only on a meeting tool's notes and does not say so",
        "choices": ["find the transcript, save it in raw/ and check the page against it",
                    "add the line \"Notes only: not checked against a transcript.\"",
                    "keep it as it is (say why)"],
    },
    "names": {
        "file": "tools/names-baseline.json",
        "what": "A page uses a retired name or wording",
        "choices": ["use the current name", "keep it: the line is history or a quotation (say so on the line)"],
    },
    "prose": {
        "file": "tools/prose-baseline.json",
        "what": "House-style findings in older pages",
        "choices": [],
        "count_only": True,
    },
}


def _git(root: pathlib.Path, *args: str) -> str | None:
    try:
        p = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return None
    return p.stdout if p.returncode == 0 else None


def _key(item) -> str:
    """One register entry as the text that names it."""
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        for k in ("path", "target", "link", "page", "source", "entry"):
            if isinstance(item.get(k), str):
                return item[k]
    return json.dumps(item, sort_keys=True, ensure_ascii=False)


def _permanent(item) -> bool:
    if not isinstance(item, dict):
        return False
    return bool(item.get("per_repo") or item.get("permanent")
                or str(item.get("reason", "")).upper().startswith("CORRECT AND PERMANENT"))


def entries_of(doc: dict, count_only: bool = False) -> list[tuple[str, bool]]:
    """[(entry, already kept)] from a register's JSON, whatever its shape.

    A register holds its entries in one list (sources, links, drift), or as a {file: {finding: count}} map (prose),
    where a file with every count at zero is not an entry."""
    for v in doc.values():
        if isinstance(v, list):
            return [(_key(x), _permanent(x)) for x in v]
    files = doc.get("files")
    if isinstance(files, dict):
        return [(f, False) for f, c in files.items()
                if not isinstance(c, dict) or any(isinstance(n, int) and n > 0 for n in c.values())]
    return []


def _total(doc: dict) -> int:
    return sum(1 for _, perm in entries_of(doc) if not perm)


def repo_name(root: pathlib.Path) -> str:
    url = (_git(root, "remote", "get-url", "origin") or "").strip().rstrip("/")
    name = url.rsplit("/", 1)[-1] if url else root.resolve().name
    return name[:-4] if name.endswith(".git") else name


def is_layer_source(root: pathlib.Path) -> bool:
    """Whether this wiki is the one the shared layer is copied from (design/shared-layer.json `source`)."""
    try:
        doc = json.loads((root / "design" / "shared-layer.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return doc.get("source") == repo_name(root)


def discover(root: pathlib.Path) -> dict[str, dict]:
    """{register name: spec} for every register this wiki has."""
    found = {}
    source = is_layer_source(root)
    for name, spec in KNOWN.items():
        if (root / spec["file"]).is_file():
            found[name] = (dict(spec, count_only=True, what=spec["what"] + " (decided in the shared layer's source)")
                           if spec.get("source_only") and not source else spec)
    known_files = {s["file"] for s in KNOWN.values()}
    for p in sorted((root / "tools").glob("*-baseline.json")):
        rel = str(p.relative_to(root))
        if rel not in known_files:
            found[p.name[: -len("-baseline.json")]] = {"file": rel, "what": f"Entries in {rel}",
                                                      "choices": [], "count_only": True}
    return found


def load_kept(root: pathlib.Path) -> set[tuple[str, str]]:
    try:
        doc = json.loads((root / KEPT).read_text(encoding="utf-8"))
        return {(k.get("register"), k.get("entry")) for k in doc.get("kept") or [] if isinstance(k, dict)}
    except (OSError, ValueError, AttributeError):
        return set()


def _boundary(root: pathlib.Path) -> set[str]:
    """Commits whose parents this checkout cannot see: the root, and the edge of a shallow clone."""
    out = set((_git(root, "rev-list", "--max-parents=0", "HEAD") or "").split())
    shallow = (_git(root, "rev-parse", "--git-path", "shallow") or "").strip()
    if shallow:
        path = pathlib.Path(shallow) if pathlib.Path(shallow).is_absolute() else root / shallow
        try:
            out |= set(path.read_text().split())
        except OSError:
            pass
    return out


def first_seen_edge(root: pathlib.Path, rel: str) -> str | None:
    """The date of the register's first visible version when that version sits at the edge of the visible history.

    An entry already in it was added on that day or earlier, which the history cannot tell apart. These wikis'
    histories were rewritten on 30 November 2026, and a cloud checkout is often shallow, so this is the usual case."""
    out = _git(root, "log", "--format=%H %ad", "--date=short", "--", rel)
    if not out:
        return None
    sha, _, day = out.strip().splitlines()[-1].partition(" ")
    return day if sha in _boundary(root) else None


def added_dates(root: pathlib.Path, rel: str) -> dict[str, str]:
    """{line text: date of the first commit that added a line containing it}, from one pass over the file's history."""
    out = _git(root, "log", "--reverse", "--format=@@DATE %ad", "--date=short", "-p", "-U0", "--", rel)
    seen: dict[str, str] = {}
    date = None
    for line in (out or "").splitlines():
        if line.startswith("@@DATE "):
            date = line[7:].strip()
        elif date and line.startswith("+") and not line.startswith("+++"):
            seen.setdefault(line[1:], date)
    return seen


def _needles(entry: str) -> tuple[str, str]:
    return json.dumps(entry, ensure_ascii=False), json.dumps(entry)


def date_entries(root: pathlib.Path, rel: str, names: list[str]) -> dict[str, str]:
    """{entry: first date seen} for the entries named. An entry the history never shows is left out."""
    lines = added_dates(root, rel)
    out = {}
    for name in names:
        a, b = _needles(name)
        hits = [d for text, d in lines.items() if a in text or b in text]
        if hits:
            out[name] = min(hits)
    return out


def totals_over_time(root: pathlib.Path, rel: str, since: str) -> list[tuple[str, int]]:
    """[(date, open entries)] at every commit that changed the register since `since`, oldest first, plus the value
    the register held on `since` if an older commit is reachable."""
    out = _git(root, "log", "--format=%H %ad", "--date=short", "--", rel)
    if out is None:
        return []
    series = []
    for row in out.splitlines():
        sha, _, day = row.partition(" ")
        try:
            doc = json.loads(_git(root, "show", f"{sha}:{rel}") or "")
        except ValueError:
            continue
        series.append((day, _total(doc)))
        if day < since:
            break
    return sorted(series)


def value_on(series: list[tuple[str, int]], day: str) -> int | None:
    """The total the register held on `day`: the newest point at or before it, or None when history is too short."""
    before = [n for d, n in series if d <= day]
    return before[-1] if before else None


def gather(root: pathlib.Path = ROOT, oldest: int = 5, weeks: int = 4,
           today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    then = (today - dt.timedelta(weeks=weeks)).isoformat()
    kept = load_kept(root)
    regs, candidates = [], []
    for order, (name, spec) in enumerate(discover(root).items()):
        try:
            doc = json.loads((root / spec["file"]).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            regs.append({"register": name, "file": spec["file"], "unreadable": True})
            continue
        ents = entries_of(doc)
        open_ = [e for e, perm in ents if not perm and (name, e) not in kept]
        n_kept = sum(1 for e, perm in ents if perm or (name, e) in kept)
        series = totals_over_time(root, spec["file"], then)
        regs.append({"register": name, "file": spec["file"], "what": spec["what"],
                     "open": len(open_), "kept": n_kept, "listed": not spec.get("count_only"),
                     "weeks_ago": value_on(series, then), "series": series[-12:]})
        if spec.get("count_only") or not open_:
            continue
        dates = date_entries(root, spec["file"], open_)
        edge = first_seen_edge(root, spec["file"])
        for pos, e in enumerate(open_):
            d = dates.get(e) or edge
            candidates.append({"register": name, "entry": e, "what": spec["what"], "choices": spec["choices"],
                               "since": d, "before": bool(edge and d == edge),
                               "_order": (d or "9999", order, pos)})
    candidates.sort(key=lambda c: c["_order"])
    for c in candidates:
        c.pop("_order")
    decide = [r for r in regs if r.get("listed")]
    return {"today": today.isoformat(), "weeks": weeks,
            "open": sum(r["open"] for r in decide), "registers": regs,
            "weeks_ago": (None if not decide or any(r["weeks_ago"] is None for r in decide)
                          else sum(r["weeks_ago"] for r in decide)),
            "to_decide": sum(1 for _ in candidates), "oldest": candidates[:oldest]}


def since_text(c: dict) -> str:
    return f"before {c['since']}" if c.get("before") else (c.get("since") or "unknown")


def render(m: dict) -> str:
    out = [f"Known problems to decide: {m['open']} open"
           + (f", {m['weeks_ago']} {m['weeks']} weeks ago" if m.get("weeks_ago") is not None else
              " (too little history to compare)"), ""]
    for r in m["registers"]:
        if r.get("unreadable"):
            out.append(f"  {r['register']:<8} could not be read ({r['file']})")
            continue
        was = "" if r["weeks_ago"] is None else f"  ({r['weeks_ago']} {m['weeks']} weeks ago)"
        kept = f", {r['kept']} kept on purpose" if r["kept"] else ""
        tail = "" if r["listed"] else "  (counted only)"
        out.append(f"  {r['register']:<8} {r['open']:>4} open{kept}{was}  {r['what']}{tail}")
    if m["oldest"]:
        out += ["", f"The {len(m['oldest'])} oldest to decide, of {m['to_decide']}:"]
        for c in m["oldest"]:
            out.append(f"  {since_text(c):<18} {c['register']:<8} {c['entry'][:90]}")
            out.append(f"  {'':<18} choices: {'; '.join(c['choices'])}")
    out += ["", "This only reports. A person decides each one; a kept entry goes in design/registers-kept.json."]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Known problems the checks let through, oldest first.")
    ap.add_argument("--oldest", type=int, default=5, metavar="N")
    ap.add_argument("--weeks", type=int, default=4, help="compare the totals with this many weeks ago")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--root", default=str(ROOT), help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    m = gather(pathlib.Path(a.root), oldest=a.oldest, weeks=a.weeks)
    print(json.dumps(m, indent=2, ensure_ascii=False) if a.json else render(m))
    return 0


if __name__ == "__main__":
    sys.exit(main())
