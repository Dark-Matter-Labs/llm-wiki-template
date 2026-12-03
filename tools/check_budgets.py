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
- **`files`**, optional: a byte budget for any one file every session must read, such as `wiki/status.md`.

The budgets live in `design/budgets.json`, one per wiki, because each wiki's CLAUDE.md is its own. A budget is
raised on purpose, by editing that file in a proposed change that says why, never by the tool.
"""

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


def description_bytes(skill_md: str) -> int:
    """Bytes of a skill's description: line(s), the part every session loads."""
    m = DESC.match(skill_md)
    if not m:
        return 0
    d = re.search(r"^description:\s*(.*?)(?=^\w[\w-]*:|\Z)", m.group(1), re.M | re.S)
    return len(d.group(1).strip().encode("utf-8")) if d else 0


def measure(root: pathlib.Path = ROOT) -> dict:
    size = lambda p: len(p.read_bytes()) if p.exists() else 0
    rules = sorted((root / ".claude" / "rules").glob("*.md"))
    skills = sorted((root / ".claude" / "skills").glob("*/SKILL.md"))
    texts = {s: s.read_text(encoding="utf-8", errors="replace") for s in skills}
    biggest = max(skills, key=lambda s: len(texts[s].encode("utf-8")), default=None)
    return {
        "claude_md": size(root / "CLAUDE.md"),
        "rules": sum(size(r) for r in rules),
        "skill_descriptions": sum(description_bytes(t) for t in texts.values()),
        "always_loaded": size(root / "CLAUDE.md") + sum(size(r) for r in rules)
                         + sum(description_bytes(t) for t in texts.values()),
        "largest_skill": len(texts[biggest].encode("utf-8")) if biggest else 0,
        "largest_skill_name": biggest.parent.name if biggest else "",
        "index_router": size(root / "wiki" / "index.md"),
    }


def changed_files(root: pathlib.Path = ROOT, base: str | None = None) -> list:
    """Paths a proposal adds or changes against its base: BASE, else origin/<GITHUB_BASE_REF>, else origin/main.

    On main itself the merge base is HEAD, so nothing is listed: the guards judge proposals, not history."""
    base = base or os.environ.get("BASE") or ("origin/" + os.environ["GITHUB_BASE_REF"]
                                              if os.environ.get("GITHUB_BASE_REF") else "origin/main")
    run = lambda *a: subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True)
    mb = run("merge-base", base, "HEAD")
    if mb.returncode != 0:
        return []
    names = run("diff", "--name-only", "--diff-filter=AM", mb.stdout.strip()).stdout.splitlines()
    names += run("ls-files", "--others", "--exclude-standard").stdout.splitlines()  # new, not yet committed
    return sorted(set(n for n in names if (root / n).is_file()))


def file_problems(root: pathlib.Path, names: list, b: dict) -> list:
    out, limit = [], int(b.get("file_max", FILE_MAX))
    allowed = set(b.get("large_files_allowed", []))
    for n in names:
        if n in allowed:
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
    for n, cap in b.get("files", {}).items():
        p = root / n
        if p.exists() and p.stat().st_size > cap:
            out.append(f"{n} is {p.stat().st_size:,} bytes, over its budget of {cap:,}. Every session reads it, "
                       "so move older material to its own page")
    return out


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
                   f"(CLAUDE.md {m['claude_md']:,}, rules {m['rules']:,}, skill descriptions {m['skill_descriptions']:,})")
    if m["largest_skill"] > b["skill_body_max"]:
        out.append(f"the {m['largest_skill_name']} skill is {m['largest_skill']:,} bytes, over the {b['skill_body_max']:,} budget for one skill")
    # Opt-in: CLAUDE.md has every session read wiki/index.md first, so a wiki may budget it too (11 Nov 2026).
    if "index_router" in b and m.get("index_router", 0) > b["index_router"]:
        out.append(f"wiki/index.md is {m['index_router']:,} bytes, over its budget of {b['index_router']:,}; "
                   "move a long section onto a shelf under wiki/index/")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--init", action="store_true")
    a = ap.parse_args(argv)
    m, path = measure(), ROOT / BUDGETS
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
    b = json.loads(path.read_text(encoding="utf-8"))
    found = problems(m, b) + file_problems(ROOT, changed_files(), b)
    print(f"budgets — always loaded {m['always_loaded']:,} of {b['always_loaded']:,} bytes; "
          f"largest skill {m['largest_skill_name']} {m['largest_skill']:,} of {b['skill_body_max']:,}"
          + (f"; index {m['index_router']:,} of {b['index_router']:,}" if "index_router" in b else ""))
    for p in found:
        print(f"  OVER  {p}")
    if found:
        print("  Move detail into .claude/reference/ or a skill's own references, or raise the budget on purpose.")
    return 1 if found and a.check else 0


if __name__ == "__main__":
    sys.exit(main())
