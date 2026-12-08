#!/usr/bin/env python3
"""test_notes_only.py — a page that rests only on a meeting tool's notes is found, and nothing else is.

    python3 tools/test_notes_only.py

The properties that matter: notes are known by their tool's name in the file name or near the top, not by a later
mention; a transcript in the same file or beside it (same day) settles the notes; a page that also cites anything
else, or cites a missing file, is left out; the line on the page settles it; confidence high always fails; the
baseline lets today's pages through and fails a new one; the CRM is never listed; debt_registers.py reads it.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import debt_registers as D  # noqa: E402
import notes_only as N  # noqa: E402

FAILED = []


def check(label, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}" + (f"  — {detail}" if not cond and detail else ""))
    if not cond:
        FAILED.append(label)


NOTES = "Meeting notes\n\nNotes by Gemini\n\n## Summary\nAlex agreed to send the budget.\n"
TRANSCRIPT = "\n".join(f"**Alex Smith:** line {i}\n\n**Sam Lee:** reply {i}" for i in range(10))
OTTER = "Provenance: Otter.ai transcript\n\n" + "\n".join(f"Indy Johar {i}:0{i % 10}\nwords\n" for i in range(20))
DIGEST = "# Digest of the circle\n\n" + ("Plain text about the circle.\n" * 200) + "Some notes by Gemini were read.\n"


def page(sources, body="Text.", conf="medium"):
    return f"---\ntitle: T\nconfidence: {conf}\nsources: [{', '.join(sources)}]\n---\n\n{body}\n"


def build(root: pathlib.Path, pages: dict, raw: dict):
    for rel, text in raw.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    for rel, text in pages.items():
        (root / "wiki" / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / "wiki" / rel).write_text(text, encoding="utf-8")
    (root / "tools").mkdir(exist_ok=True)


def main() -> int:
    print("notes_only.py")
    with tempfile.TemporaryDirectory() as d:
        root = pathlib.Path(d)
        raw = {
            "raw/calls/2026-11-05-check-in-gemini-notes.md": NOTES,
            "raw/calls/2026-11-06-check-in.md": "Header\n" + NOTES,
            "raw/calls/2026-11-07-call-notes.md": NOTES,
            "raw/calls/2026-11-07-call-transcript.md": TRANSCRIPT,
            "raw/calls/2026-11-08-full-gemini.md": NOTES + TRANSCRIPT,
            "raw/calls/2026-07-otter.md": OTTER,
            "raw/digest-2026-10-15.md": DIGEST,
            "raw/report.md": "A report.\n",
        }
        pages = {
            "only-notes.md": page(["raw/calls/2026-11-05-check-in-gemini-notes.md"]),
            "head-marker.md": page(["raw/calls/2026-11-06-check-in.md"]),
            "says-so.md": page(["raw/calls/2026-11-05-check-in-gemini-notes.md"],
                               body="Notes only: not checked against a transcript."),
            "sibling.md": page(["raw/calls/2026-11-07-call-notes.md"]),
            "same-file.md": page(["raw/calls/2026-11-08-full-gemini.md"]),
            "otter.md": page(["raw/calls/2026-07-otter.md"]),
            "digest.md": page(["raw/digest-2026-10-15.md"]),
            "mixed.md": page(["raw/calls/2026-11-05-check-in-gemini-notes.md", "raw/report.md"]),
            "slack.md": page(["raw/calls/2026-11-05-check-in-gemini-notes.md", '"Slack: #circle (May 2026)"']),
            "missing.md": page(["raw/calls/2026-11-05-check-in-gemini-notes.md", "raw/transcripts/gone.md"]),
            "crm/contacts/someone.md": page(["raw/calls/2026-11-05-check-in-gemini-notes.md"]),
        }
        build(root, pages, raw)
        m = N.gather(root)
        found = {p["page"] for p in m["pages"]}
        check("notes named in the file name are found", "wiki/only-notes.md" in m["unlabelled"])
        check("notes named near the top are found", "wiki/head-marker.md" in m["unlabelled"])
        check("the line on the page settles it", "wiki/says-so.md" in found and "wiki/says-so.md" not in m["unlabelled"])
        check("a transcript of the same day beside the notes settles them", "wiki/sibling.md" not in found)
        check("a transcript in the same file settles it", "wiki/same-file.md" not in found)
        check("an Otter transcript is a transcript", "wiki/otter.md" not in found)
        check("a later mention of Gemini is not notes", "wiki/digest.md" not in found)
        check("a page that also cites another raw file is left out", "wiki/mixed.md" not in found)
        check("a page that also cites Slack is left out", "wiki/slack.md" not in found)
        check("a page citing a missing file is left out", "wiki/missing.md" not in found)
        check("the CRM is never listed", not any("crm" in p for p in found))

        rc = N.main(["--check", "--root", str(root)])
        check("no baseline: today's unlabelled pages fail --check", rc == 1)
        N.main(["--update-baseline", "--root", str(root)])
        rc = N.main(["--check", "--root", str(root)])
        check("after --update-baseline, --check passes", rc == 0)
        doc = json.loads((root / N.BASELINE).read_text())
        check("the baseline lists the two unlabelled pages", sorted(doc["pages"]) ==
              ["wiki/head-marker.md", "wiki/only-notes.md"], str(doc["pages"]))

        (root / "wiki" / "new.md").write_text(page(["raw/calls/2026-11-05-check-in-gemini-notes.md"]))
        check("a new unlabelled page fails --check", N.main(["--check", "--root", str(root)]) == 1)
        (root / "wiki" / "new.md").write_text(page(["raw/calls/2026-11-05-check-in-gemini-notes.md"],
                                                   body="Notes only: not checked against a transcript.", conf="high"))
        check("a page resting only on notes at confidence high fails --check",
              N.main(["--check", "--root", str(root)]) == 1)
        (root / "wiki" / "new.md").unlink()

        regs = D.discover(root)
        check("debt_registers.py reads the notes register", "notes" in regs and not regs["notes"].get("count_only"))
        ents = D.entries_of(doc)
        check("its entries are the pages", sorted(e for e, _ in ents) == sorted(doc["pages"]))

    if FAILED:
        print(f"\n{len(FAILED)} failed")
        return 1
    print("\nall passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
