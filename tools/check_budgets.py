#!/usr/bin/env python3
"""
check_budgets.py — keep the instructions every session loads from quietly growing back.

    python3 tools/check_budgets.py            # report sizes against the budget
    python3 tools/check_budgets.py --check    # fail when a budget is exceeded (CI)
    python3 tools/check_budgets.py --init     # write design/budgets.json from today's sizes, with headroom

Adapted on 23 October 2026 from nvk/llm-wiki, which checks byte ceilings on its instruction files on every
push. This wiki moved most of CLAUDE.md into `.claude/reference/` on 13 October to save tokens on every turn;
nothing stopped it growing back. Two numbers matter:

- **always loaded**: CLAUDE.md, every file in `.claude/rules/`, and every skill's `description:` line, which
  the agent reads at the start of each session whether or not the skill is used;
- **one skill's body**: the largest SKILL.md, read in full whenever that skill runs.

Two more guards, added 3 December 2026 after one wiki stored 1.43 GB of history from a single page:

- **a file a proposal adds or changes** may be at most `file_max` bytes (default 5 MB), unless it is listed in
  `large_files_allowed`. Git keeps every version of a file for ever, so a big file that changes often grows the
  wiki by its full size each time. Files already in the wiki are not checked until a proposal changes them.
- **an encrypted page** (one that decrypts in the browser) may not be added or changed under `docs/`. Encrypted
  text does not compress, so each saved version costs its full size. Build it when the site deploys instead.
- **a saved-again bundle**: a zip or Office file (`.zip`, `.xlsx`, `.docx`, `.pptx` and the like) of
  `bundle_min` bytes or more (default 500 KB) that is already in the wiki may not be changed. These files are
  compressed already, so git stores each new version whole. In one wiki a 2.6 MB model-data zip and a 0.6 MB
  spreadsheet, saved about 100 times in November 2026, came to about 61 MB. Adding one the first time is fine.
  Build it when the site deploys instead, keep it outside the wiki, or list it in `large_files_allowed`.
- **a lens page**: nothing may be added or changed under a `lens/` or `my-lens/` folder in `docs/`. Lenses no
  longer live inside a wiki; the Dino nest is the lens space (Gurden, 3 December 2026). A wiki that still uses
  its own lens sets `"lens_pages_allowed": true` in design/budgets.json (Robyn's, at Gurden's word the same day).
- **`files`**, optional: a byte budget for any one file every session must read, such as `wiki/status.md`.
- **`startup_reads`**, optional (8 December 2026): files CLAUDE.md sends every session to read before working, such
  as `instructions/wiki-rules.md`. They count toward **always loaded**, because that is what they are. Found that
  day: one wiki's always-loaded figure was 22 KB while a session read about 74 KB before its first answer. The
  report also names the other files CLAUDE.md mentions and does not count, so an owner can decide which belong in
  the list. The tool never adds one itself: a file read only for one kind of work is not a startup read.
- **`startup_max`** (11 December 2026): everything a session reads before its first answer, in one figure:
  always loaded (with the startup reads) plus `wiki/index.md`. The default is 60,000 bytes, about 15,000 tokens. A
  wiki over it fails its checks only once it sets its own `startup_max`, so a new tool turns no wiki red; until
  then the report says OVER and gives the line to add (`--record-startup` writes it at today's size). Found that
  day: one person ran out of tokens again with 72 to 108 KB read at every start, and one wiki read 151 KB.

Two more, added 11 December 2026 from icm-architect (RinDig), whose rule is that a step reads its contract and
its inputs, never the whole workspace:

- **`skill_run_max`**, optional: one skill's body plus the files its `## Reads` section lists on the Read line.
  That is what a run loads before it touches the task, so the check names the largest.
- **`reads_required_over`**, optional: a skill whose body is over this many bytes must have a `## Reads` section,
  saying what it reads, what it reads only when needed, and what it must not read. Without the setting the
  report names such skills and fails nothing.

The budgets live in `design/budgets.json`, one per wiki, because each wiki's CLAUDE.md is its own. A budget is
raised on purpose, by editing that file in a proposed change that says why, never by the tool.
"""

from __future__ import annotations  # Python 3.9 reads "str | None" in signatures (Fang, 14 Dec 2026)

import argparse
import json
import math
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
BUDGETS = "design/budgets.json"
HEADROOM = 1.15
SKILL_FLOOR = 30000
DESC = re.compile(r"\A---\n(.*?)\n---", re.S)
FILE_MAX = 5 * 1024 * 1024
ENCRYPTED = re.compile(rb"crypto\.subtle\.decrypt|staticrypt|CryptoJS\.AES\.decrypt")
ENCRYPTED_MIN = 200 * 1024   # a small locked page is cheap; the guard is for the big ones
BUNDLE_EXT = (".zip", ".xlsx", ".xlsm", ".xls", ".docx", ".pptx", ".odt", ".ods", ".odp", ".gz", ".tgz", ".7z")
BUNDLE_MIN = 500 * 1024
STARTUP_DEFAULT = 60000
LENS_PAGE = re.compile(r"^docs/(?:.+/)?(?:my-)?lens/")


def description_bytes(skill_md: str) -> int:
    """Bytes of a skill's description: line(s), the part every session loads."""
    m = DESC.match(skill_md)
    if not m:
        return 0
    d = re.search(r"^description:\s*(.*?)(?=^\w[\w-]*:|\Z)", m.group(1), re.M | re.S)
    return len(d.group(1).strip().encode("utf-8")) if d else 0


READS = re.compile(r"^## Reads[ \t]*\n(.*?)(?=^## |\Z)", re.M | re.S)
READ_LINE = re.compile(r"^- \*\*Read:\*\*(.*?)(?=^- \*\*|\Z)", re.M | re.S)
FILE_REF = re.compile(r"`([A-Za-z0-9_.][A-Za-z0-9_./-]*\.(?:md|txt|json))`")


def reads_files(skill_md: str, root: pathlib.Path, skill_dir: pathlib.Path | None = None) -> list:
    """Files on a skill's `- **Read:**` line under `## Reads` that exist, from the wiki root or the skill's folder."""
    s = READS.search(skill_md)
    line = READ_LINE.search(s.group(1)) if s else None
    out = []
    for n in FILE_REF.findall(line.group(1) if line else ""):
        for base in (root, skill_dir):
            if base is not None and (base / n).is_file() and (base / n) not in out:
                out.append(base / n)
                break
    return out


NAMED = re.compile(r"`([A-Za-z0-9_][A-Za-z0-9_./-]*\.md)`")
NOT_STARTUP = (".claude/rules/", ".claude/reference/", ".claude/skills/", "raw/")


def named_in_claude_md(root: pathlib.Path, declared=()) -> list:
    """Files CLAUDE.md names in backticks that exist and are counted nowhere: candidates for startup_reads."""
    p = root / "CLAUDE.md"
    if not p.exists():
        return []
    seen = []
    for n in NAMED.findall(p.read_text(encoding="utf-8", errors="replace")):
        if (n in seen or n in declared or n.startswith(NOT_STARTUP) or n in ("CLAUDE.md", "wiki/index.md")
                or not (root / n).is_file()):
            continue
        seen.append(n)
    return seen


def measure(root: pathlib.Path = ROOT, startup_reads=()) -> dict:
    size = lambda p: len(p.read_bytes()) if p.exists() else 0
    rules = sorted((root / ".claude" / "rules").glob("*.md"))
    skills = sorted((root / ".claude" / "skills").glob("*/SKILL.md"))
    texts = {s: s.read_text(encoding="utf-8", errors="replace") for s in skills}
    biggest = max(skills, key=lambda s: len(texts[s].encode("utf-8")), default=None)
    body = {s: len(texts[s].encode("utf-8")) for s in skills}
    run = {s: body[s] + sum(size(f) for f in reads_files(texts[s], root, s.parent)) for s in skills}
    longest = max(skills, key=lambda s: run[s], default=None)
    m = {
        "largest_run": run[longest] if longest else 0,
        "largest_run_name": longest.parent.name if longest else "",
        "skill_bodies": {s.parent.name: body[s] for s in skills},
        "without_reads": sorted(s.parent.name for s in skills if not READS.search(texts[s])),
        "claude_md": size(root / "CLAUDE.md"),
        "rules": sum(size(r) for r in rules),
        "skill_descriptions": sum(description_bytes(t) for t in texts.values()),
        "startup_reads": sum(size(root / f) for f in startup_reads),
        "always_loaded": size(root / "CLAUDE.md") + sum(size(r) for r in rules)
                         + sum(description_bytes(t) for t in texts.values())
                         + sum(size(root / f) for f in startup_reads),
        "largest_skill": len(texts[biggest].encode("utf-8")) if biggest else 0,
        "largest_skill_name": biggest.parent.name if biggest else "",
        "index_router": size(root / "wiki" / "index.md"),
    }
    m["startup_total"] = m["always_loaded"] + m["index_router"]
    return m


def _diff_names(root: pathlib.Path, base: str | None, kinds: str) -> list | None:
    base = base or os.environ.get("BASE") or ("origin/" + os.environ["GITHUB_BASE_REF"]
                                              if os.environ.get("GITHUB_BASE_REF") else "origin/main")
    run = lambda *a: subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True)
    mb = run("merge-base", base, "HEAD")
    if mb.returncode != 0:
        return None
    return run("diff", "--name-only", f"--diff-filter={kinds}", mb.stdout.strip()).stdout.splitlines()


def changed_files(root: pathlib.Path = ROOT, base: str | None = None) -> list:
    """Paths a proposal adds or changes against its base: BASE, else origin/<GITHUB_BASE_REF>, else origin/main.

    On main itself the merge base is HEAD, so nothing is listed: the guards judge proposals, not history."""
    names = _diff_names(root, base, "AM")
    if names is None:
        return []
    run = lambda *a: subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True)
    names += run("ls-files", "--others", "--exclude-standard").stdout.splitlines()  # new, not yet committed
    return sorted(set(n for n in names if (root / n).is_file()))


def modified_files(root: pathlib.Path = ROOT, base: str | None = None) -> set:
    """Paths the base already had and the proposal changes: a second or later save."""
    return set(_diff_names(root, base, "M") or [])


def file_problems(root: pathlib.Path, names: list, b: dict, modified: set | None = None) -> list:
    out, limit = [], int(b.get("file_max", FILE_MAX))
    bundle_min, modified = int(b.get("bundle_min", BUNDLE_MIN)), modified or set()
    allowed = set(b.get("large_files_allowed", []))
    for n in names:
        if n in allowed:
            continue
        if LENS_PAGE.match(n) and not b.get("lens_pages_allowed"):
            out.append(f"{n} is a lens page. Lenses no longer live inside a wiki: the Dino nest is the lens space "
                       "(3 December 2026). Leave it out of this proposal")
            continue
        size = (root / n).stat().st_size
        if size > limit:
            out.append(f"{n} is {size / 1048576:.1f} MB, over the {limit / 1048576:.0f} MB limit for one file. "
                       "Git keeps every version, so link large images or data as separate files, keep them outside "
                       "the wiki, or list the file in large_files_allowed with a reason")
        elif n.startswith("docs/") and n.endswith(".html") and size >= ENCRYPTED_MIN \
                and ENCRYPTED.search((root / n).read_bytes()):
            out.append(f"{n} is an encrypted page ({size / 1048576:.1f} MB). Encrypted text does not compress, so every "
                       "saved version costs its full size. Lock it when the site deploys instead of saving it here")
        elif n in modified and n.lower().endswith(BUNDLE_EXT) and size >= bundle_min:
            out.append(f"{n} ({size / 1048576:.1f} MB) is already in the wiki, and saving it again stores another "
                       "whole copy, because it is compressed already. Build it when the site deploys, keep it "
                       "outside the wiki, or list it in large_files_allowed with a reason")
    for n, cap in b.get("files", {}).items():
        p = root / n
        if p.exists() and p.stat().st_size > cap:
            out.append(f"{n} is {p.stat().st_size:,} bytes, over its budget of {cap:,}. Every session reads it, "
                       "so move older material to its own page")
    return out


def unlisted_reads(m: dict, over: int) -> list:
    """Skills over `over` bytes with no ## Reads section, largest first."""
    big = [n for n in m.get("without_reads", []) if m["skill_bodies"].get(n, 0) > over]
    return sorted(big, key=lambda n: -m["skill_bodies"][n])


def ceil_to(n: float, step: int = 1000) -> int:
    return int(math.ceil(n / step) * step)


def initial_budgets(m: dict) -> dict:
    return {"_comment": "Byte budgets for what every session loads (tools/check_budgets.py). Raise one on purpose, "
                        "in a proposed change that says why.",
            "always_loaded": ceil_to(m["always_loaded"] * HEADROOM),
            "skill_body_max": max(SKILL_FLOOR, ceil_to(m["largest_skill"] * 1.10))}


def problems(m: dict, b: dict) -> list:
    out = []
    if m["always_loaded"] > b["always_loaded"]:
        out.append(f"always loaded is {m['always_loaded']:,} bytes, over its budget of {b['always_loaded']:,} "
                   f"(CLAUDE.md {m['claude_md']:,}, rules {m['rules']:,}, skill descriptions {m['skill_descriptions']:,}"
                   + (f", startup reads {m['startup_reads']:,}" if m.get("startup_reads") else "") + ")")
    if m["largest_skill"] > b["skill_body_max"]:
        out.append(f"the {m['largest_skill_name']} skill is {m['largest_skill']:,} bytes, over the {b['skill_body_max']:,} budget for one skill")
    if "skill_run_max" in b and m.get("largest_run", 0) > b["skill_run_max"]:
        out.append(f"a run of the {m['largest_run_name']} skill loads {m['largest_run']:,} bytes (its body and the files "
                   f"on its Read line), over the {b['skill_run_max']:,} budget for one run")
    if "reads_required_over" in b:
        for n in unlisted_reads(m, b["reads_required_over"]):
            out.append(f"the {n} skill is {m['skill_bodies'][n]:,} bytes and has no ## Reads section. Say what it reads, "
                       "what it reads only when needed, and what it must not read")
    # Opt-in: CLAUDE.md has every session read wiki/index.md first, so a wiki may budget it too (11 Nov 2026).
    if "startup_max" in b and m.get("startup_total", 0) > b["startup_max"]:
        out.append(f"a session reads {m['startup_total']:,} bytes before its first answer, over its budget of "
                   f"{b['startup_max']:,} (always loaded {m['always_loaded']:,}, index {m['index_router']:,})")
    if "index_router" in b and m.get("index_router", 0) > b["index_router"]:
        out.append(f"wiki/index.md is {m['index_router']:,} bytes, over its budget of {b['index_router']:,}; "
                   "move a long section onto a shelf under wiki/index/")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--init", action="store_true")
    ap.add_argument("--record-startup", action="store_true",
                    help="write startup_max into design/budgets.json: the default, or today's size if over it")
    a = ap.parse_args(argv)
    path = ROOT / BUDGETS
    b = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    startup = b.get("startup_reads", [])
    m = measure(ROOT, startup)
    if a.record_startup:
        if not path.exists():
            print(f"no {BUDGETS} yet; run with --init first.")
            return 1
        cap = max(STARTUP_DEFAULT, ceil_to(m["startup_total"] * 1.02))
        b["startup_max"] = cap
        if cap > STARTUP_DEFAULT:
            b["_why_startup_max"] = (f"Recorded at today's size, {m['startup_total']:,} bytes, so it cannot grow. "
                                     f"The default is {STARTUP_DEFAULT:,}. Lower it after a trim.")
        path.write_text(json.dumps(b, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"startup_max set to {cap:,} (reads {m['startup_total']:,} today)")
        return 0
    if a.init:
        if path.exists():
            print(f"{BUDGETS} already exists; edit it on purpose to change a budget.")
            return 0
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(initial_budgets(m), indent=2) + "\n", encoding="utf-8")
        print(f"wrote {BUDGETS}: {json.loads(path.read_text())}")
        return 0
    if not path.exists():
        print(f"no {BUDGETS} yet; run with --init to record today's sizes with headroom.")
        return 1 if a.check else 0
    found = problems(m, b) + file_problems(ROOT, changed_files(), b, modified_files())
    print(f"budgets — always loaded {m['always_loaded']:,} of {b['always_loaded']:,} bytes; "
          f"largest skill {m['largest_skill_name']} {m['largest_skill']:,} of {b['skill_body_max']:,}"
          + (f"; index {m['index_router']:,} of {b['index_router']:,}" if "index_router" in b else "")
          + f"; read before the first answer {m['startup_total']:,} of {b.get('startup_max', STARTUP_DEFAULT):,}")
    if "startup_max" not in b and m["startup_total"] > STARTUP_DEFAULT:
        print(f"  OVER  (not yet enforced) a session reads {m['startup_total']:,} bytes before its first answer, over "
              f"the default {STARTUP_DEFAULT:,}. Run `python3 tools/check_budgets.py --record-startup` to stop it "
              "growing, then trim.")
    print(f"  largest run: {m['largest_run_name']} loads {m['largest_run']:,} bytes"
          + (f" of {b['skill_run_max']:,}" if "skill_run_max" in b else ""))
    if "reads_required_over" not in b:
        big = unlisted_reads(m, 12000)
        if big:
            print(f"  note  skills over 12,000 bytes with no ## Reads section: {', '.join(big)}. "
                  "Set reads_required_over in design/budgets.json to require one.")
    missing = [f for f in startup if not (ROOT / f).is_file()]
    if missing:
        print(f"  note  startup_reads names files that do not exist: {', '.join(missing)}")
    if startup:
        print(f"  counted as startup reads: {', '.join(startup)} ({m['startup_reads']:,} bytes)")
    other = named_in_claude_md(ROOT, startup)
    if other:
        size = sum((ROOT / f).stat().st_size for f in other)
        print(f"  not counted: CLAUDE.md also names {', '.join(other)} ({size:,} bytes). "
              "If every session reads one before working, list it in startup_reads in design/budgets.json.")
    for p in found:
        print(f"  OVER  {p}")
    if found:
        print("  Move detail into .claude/reference/ or a skill's own references, or raise the budget on purpose.")
    return 1 if found and a.check else 0


if __name__ == "__main__":
    sys.exit(main())
