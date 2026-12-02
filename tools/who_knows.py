#!/usr/bin/env python3
"""who_knows.py — does anyone on the team know X?

Answers one name or organisation at a time from the team's combined shared-contacts list.
No list mode, and never a count per person.

  python3 tools/who_knows.py "<name or organisation>"
"""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys
import unicodedata

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

LIST_REF = "repos/Dark-Matter-Labs/xco-team-wiki/contents/team-contacts.json?ref=team-contacts"
MAX_NAMES = 5
# NFKD leaves these unchanged, so fold them by hand.
_EXTRA = str.maketrans({"ø": "o", "Ø": "O", "đ": "d", "Đ": "D", "ł": "l", "Ł": "L", "ß": "ss", "æ": "ae", "Æ": "AE"})


def fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", (s or "").translate(_EXTRA))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"[-\u2013\u2014/_]", " ", s)    # separators become spaces; apostrophes and full stops vanish
    s = re.sub(r"[^\w\s]", "", s)
    return " ".join(s.split())


def matches(entries: list[dict], query: str) -> list[dict]:
    q = fold(query)
    return [e for e in entries if q in fold(e.get("name", "")) or q in fold(e.get("org", ""))]


def _sentence(e: dict) -> str:
    who = e.get("ask_name") or e.get("ask", "")
    note = f" ({e['note']})" if e.get("note") else ""
    return f"{who} has a connection to {e.get('name', '')}{note}. Ask {who}."


def _unchecked(n: int) -> str:
    return f" {n} team wiki could not be checked." if n == 1 else f" {n} team wikis could not be checked." if n > 1 else ""


def answer(query: str, entries: list[dict] | None, own: list[dict], skipped: int = 0) -> str:
    query = query.strip()
    if len(fold(query)) < 3:
        return "Give at least three letters of a name or organisation."
    mine = [c for c in own if fold(query) in fold(c.get("title", ""))]
    head = f"You already have a card for {mine[0]['title']}. " if mine else ""
    if entries is None:
        body = f"I could not check the team's shared contacts just now, so I can't say whether anyone knows {query}."
    else:
        found = sorted(matches(entries, query), key=lambda e: (fold(e.get("name", "")), fold(e.get("ask_name") or e.get("ask", ""))))
        if not found:
            body = f"Nobody on the team has shared a connection to {query}. That does not mean nobody knows them."
            body += _unchecked(skipped)
        elif len(found) > MAX_NAMES:
            body = f"More than five shared contacts match {query}. Try a fuller name."
        else:
            body = " ".join(_sentence(e) for e in found)
    return head + body


def fetch_combined() -> dict | None:
    """The combined list as {"collected", "skipped", "entries"}, or None when it cannot be read."""
    try:
        r = subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github.raw", LIST_REF],
                           capture_output=True, text=True, timeout=30)
        data = json.loads(r.stdout) if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        return None
    skipped = data.get("skipped")
    return {"collected": data.get("collected") if isinstance(data.get("collected"), str) else "",
            "skipped": [r for r in skipped if isinstance(r, str)] if isinstance(skipped, list) else [],
            "entries": [e for e in data["entries"] if isinstance(e, dict)]}


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print('usage: who_knows.py "<name or organisation>"')
        return 2
    try:
        import crm
        own = crm.cards(pathlib.Path.cwd())
    except (ImportError, OSError):
        own = []    # no wiki here: skip the own-card check
    data = fetch_combined()
    print(answer(argv[0], data["entries"] if data else None, own, len(data["skipped"]) if data else 0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
