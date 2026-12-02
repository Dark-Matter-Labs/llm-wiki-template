#!/usr/bin/env python3
"""team_contacts.py — the list of contacts this wiki's owner has chosen to share with the team.

    python3 tools/team_contacts.py --out DIR     writes DIR/team-contacts.json

A card is shared only when its frontmatter says `share_with_team: true` (or yes). Each entry is
built field by field from an allowlist (kind, name, org, ask, note), never by copying a card and
removing fields, so nothing else on a card can leak. A commons, or a wiki with no owner, publishes
nothing.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import crm  # noqa: E402

NOTE_MAX = 200


def _federation(root: pathlib.Path) -> dict:
    try:
        return json.loads((root / "design" / "federation.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def owner(root: pathlib.Path) -> str | None:
    fed = _federation(root)
    if fed.get("role") == "commons":
        return None
    return str(fed.get("owner") or "").strip() or None


def strip_links(text: str) -> str:
    """One line, with every [[link]] removed, and any unclosed [[ with all text after it."""
    text = re.sub(r"\[\[.*?\]\]", "", text or "", flags=re.S)   # a link may name a private page
    return " ".join(text.split("[[")[0].split())


def clean_note(text: str) -> str:
    return strip_links(text)[:NOTE_MAX].strip()


def _field(fm: str, name: str) -> str:
    """A card field, with the CRM's placeholder "unset" read as empty."""
    v = crm.field(fm, name)
    return "" if v.strip("'").strip().lower() == "unset" else v


def entries(root: pathlib.Path) -> list[dict]:
    ask = owner(root)
    out = []
    for folder, kind in (("contacts", "contact"), ("accounts", "account")):
        for p in sorted((root / "wiki" / "crm" / folder).glob("*.md")):
            fm, _ = crm.frontmatter(p.read_text(encoding="utf-8"))
            if crm.field(fm, "share_with_team").strip("'").lower() not in ("true", "yes"):
                continue
            e = {"kind": kind, "name": strip_links(crm.field(fm, "title")) or p.stem}
            if kind == "contact":
                e["org"] = strip_links(_field(fm, "crm_org"))
            e["ask"] = ask
            note = clean_note(_field(fm, "team_note"))
            if note:
                e["note"] = note
            out.append(e)
    return sorted(out, key=lambda e: e["name"])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=str(pathlib.Path(__file__).resolve().parent.parent))
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    root = pathlib.Path(a.root)
    who = owner(root)
    if not who:
        print("team contacts: not published (no owner in design/federation.json)")
        return 0
    found = entries(root)
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "team-contacts.json").write_text(
        json.dumps({"wiki": root.resolve().name, "ask": who, "entries": found}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")
    print(f"team contacts: {len(found)} shared")
    return 0


if __name__ == "__main__":
    sys.exit(main())
