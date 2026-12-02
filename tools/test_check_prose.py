#!/usr/bin/env python3
"""
test_check_prose.py — prove the detector fires, and prove it leaves ordinary prose alone.

The second half is the one that decides whether this survives. A style check that flags normal
English gets switched off inside a fortnight, and the repo then believes its prose is watched.
Most of the cases below are therefore negatives.

Usage:  python3 tools/test_check_prose.py
"""
import json
import os
import pathlib
import subprocess
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_prose as C  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

#: Probe words for the "what is prose" tests. The banned-words check is gone (2 Dec 2026), but
#: prose() still decides what the X-not-Y rule reads, so these words show what it kept.
PROBE = re.compile(r"\b(robust|landscape|leverage|comprehensive|tapestry|synergy|leveraging"
                   r"|ecosystem)\b", re.I)


def words(text, router=False):
    return len(PROBE.findall(C.prose(text, router)))


def offenders(out: str) -> str:
    """The lines of a --check run that say which file rose and by what, joined onto one line."""
    lines = [ln.strip() for ln in out.splitlines()]
    named = [ln for ln in lines
             if ln.startswith(("ROSE ", "NEW ")) or re.fullmatch(r"\w+: \d+ -> \d+", ln)]
    return "; ".join(named) or next((ln for ln in reversed(lines) if ln), "")


def main():
    fails = []

    def check(name, ok, detail=""):
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}" + (f"  — {detail}" if not ok else ""))
        if not ok:
            fails.append(name)

    # --- the X-not-Y signature, which the source skill calls the dominant 2025-2026 tell ----
    catches = [
        "This isn't just a news story, it's a wake-up call.",
        "It's not about the technology, it's about the people.",
        "This is not just a rule, it is a paradigm.",
        "This wasn't just a press conference, it was a turning point.",
    ]
    for t in catches:
        check(f"catches: {t[:44]}", len(C.XNOTY_RE.findall(t)) > 0)

    leaves = [
        "The vote is not final but provisional.",
        "It is not raining.",
        "The page is not in the corpus, and nobody noticed.",
        "She is not the author, and the note says so.",
        "The facility is not viable without a named payer.",
    ]
    for t in leaves:
        check(f"leaves alone: {t[:42]}", len(C.XNOTY_RE.findall(t)) == 0)

    # The known gap, asserted so it stays known. If someone widens the pattern across a full
    # stop this test fails and they have to decide deliberately.
    check("the across-a-full-stop form is a KNOWN MISS, not silently handled",
          len(C.XNOTY_RE.findall("It's not a shortage of capital. It is a break in "
                                 "continuity.")) == 0)

    # --- what must never be counted ------------------------------------------------------
    check("a page title is a name, not prose",
          words("See [[Computational Landscape Adaptation Facility]] for that.") == 0)
    check("a fenced code block is not prose",
          words("text\n```\nleverage robust\n```\n") == 0)
    check("inline code is not prose", words("run `leverage --robust` now") == 0)
    check("a URL is not prose", words("see https://x.test/robust-landscape here") == 0)
    check("a quotation is somebody else's words",
          words("> This is a robust, comprehensive tapestry.\n") == 0)
    # Quoted words inside a sentence are somebody else's words too. Until 2026-10-06 only the
    # blockquote above was excluded, though the module said quotations were; a quoted document
    # title in a table cell failed georgia-llm-wiki's ratchet.
    check("a quoted title in a sentence is not prose",
          words('The pack is titled "Legal Risk vs Ecosystem Harm" in full.') == 0)
    check("...nor in curly quotes",
          words("The pack is titled \u201cLegal Risk vs Ecosystem Harm\u201d in full.") == 0)
    check("...nor in a table cell",
          words('| Trustee pack | framed as "Legal Risk vs Ecosystem Harm" (raw/x.md) | Draft |') == 0)
    check("...nor when the quote wraps onto the next line",
          words('The pack is titled "Legal Risk vs\nEcosystem Harm" in full.') == 0)
    check("a dash inside a quotation is the speaker's",
          C.sentences('He said "now \u2014 or later" and left.').count("\u2014") == 0)
    check("words just outside a quotation still count",
          words('A robust plan sits beside "a quoted line".') == 1)
    check("an apostrophe does not open a quotation",
          words("Indy's robust plan isn't finished.") == 1)
    check("a lone inch mark does not hide the rest of the line",
          words('A 12" screen is robust.') == 1)
    check("frontmatter is not prose",
          words("---\ntags: [robust, landscape]\n---\n\nplain text\n") == 0)
    # A catalogue row is navigation, and its em dash is a separator rather than a sentence.
    # Added 2026-09-15: filing six commitment pages raised the router's em dash count by six,
    # and the alternatives were baselining a debt nobody incurred or writing catalogue rows in
    # a format the rest of the corpus does not use. The file-level skip caught the shelves
    # under `wiki/index/` and missed `wiki/index.md`, which is the same object one level up.
    check("a catalogue row is not prose",
          C.sentences("- [[Some Page]] — one line about it\n").count("\u2014") == 0)
    check("...and neither is an indented one",
          C.sentences("  - [[Some Page]] — one line about it\n").count("\u2014") == 0)
    # The guard: an ordinary bulleted sentence is still prose, or this is a hole big enough
    # to hide a document in.
    check("an ordinary bullet is still prose",
          C.sentences("- This is a robust sentence — with an em dash.\n").count("\u2014") == 1)
    check("...and its banned words still count",
          words("- This is a robust sentence.\n") == 1)
    check("a link row that is not a page title is still prose",
          C.sentences("- [a thing](https://x.test) — robust and comprehensive\n").count("\u2014") == 1)

    # Added 2026-09-22. The same row written as a markdown link rather than a wiki-link was not
    # matched, so filing a page into an index that uses that form raised the ratchet on the act
    # of filing. It moved three times in one day in learning-system-wiki before this was fixed.
    check("a catalogue row written as a markdown link is not prose",
          C.sentences("- **[A Title](a-title.md)** — one line about it\n").count("\u2014") == 0)
    check("...bold or not",
          C.sentences("- [A Title](a-title.md) — one line about it\n").count("\u2014") == 0)
    check("...and indented",
          C.sentences("  - **[A Title](a-title.md)** — one line about it\n").count("\u2014") == 0)
    # The two guards. The target decides, not the syntax: a row naming a page in this wiki is a
    # name, a row citing something outside it is a sentence. And the separator has to be there,
    # or every bulleted sentence that happens to start with a link escapes the gate.
    check("a row pointing outside the wiki is still prose",
          C.sentences("- [a thing](https://x.test) — robust and comprehensive\n").count("\u2014") == 1)
    check("...including a bold one",
          C.sentences("- **[a thing](https://x.test)** — robust and comprehensive\n").count("\u2014") == 1)
    check("a bulleted sentence that merely begins with a link is still prose",
          C.sentences("- **[A Title](a-title.md)** is a robust thing — really\n").count("\u2014") == 1)
    check("...and its banned words still count",
          words("- [A Title](a-title.md) is robust and comprehensive.\n") == 2)

    # MUTATION. Put the old pattern back and the markdown-link row must be counted again. If it
    # still passes, the three checks above are decorative.
    _saved = C.CATALOGUE_ROW
    try:
        C.CATALOGUE_ROW = re.compile(r"\s*[-*]\s*\[\[")
        check("mutant (wiki-link form only) counts the markdown row again",
              C.sentences("- **[A Title](a-title.md)** — one line about it\n").count("\u2014") == 1)
        check("...while the wiki-link row is unaffected by the mutation",
              C.sentences("- [[Some Page]] — one line about it\n").count("\u2014") == 0)
    finally:
        C.CATALOGUE_ROW = _saved
    check("the real pattern is restored after the mutation",
          C.sentences("- **[A Title](a-title.md)** — one line about it\n").count("\u2014") == 0)

    # Added 2026-10-06. A row wrapped onto a second line was matched on its first line only, so
    # the continuation counted as prose. robyn-llm-wiki's router wraps most of its rows, and the
    # shared check would have counted 78 separators there; her copy skipped the whole file
    # instead, which also hid the router's real sentences. The row is the item, not the line.
    check("a catalogue row wrapped onto a second line is not prose",
          C.sentences("- **[A Title](a-title.md)** —\n  `concept` — the list — and more\n", router=True).count("\u2014") == 0)
    check("...nor one whose separator starts the next line",
          C.sentences("- **[A Long Title](a.md)**\n  — `summary` — what it is\n", router=True).count("\u2014") == 0)
    check("...nor a wrapped wiki-link row",
          C.sentences("- [[Some Page]] — one line\n  that wraps — onto two\n", router=True).count("\u2014") == 0)
    # The guards. A row ends where the item ends, and a wrapped sentence is still a sentence.
    check("a wrapped sentence that merely begins with a link is still prose",
          C.sentences("- **[A Title](a.md)** is a robust thing\n  — really\n", router=True).count("\u2014") == 1)
    check("...and its banned words still count",
          words("- **[A Title](a.md)** is a robust thing\n  — really\n", router=True) == 1)
    check("the next bullet after a wrapped row is read again",
          C.sentences("- [[P]] — row\n  continues\n- A robust sentence — here.\n", router=True).count("\u2014") == 1)
    check("...and so is the next unindented line",
          C.sentences("- [[P]] — row\n  continues\nA sentence — here.\n", router=True).count("\u2014") == 1)
    check("...and a nested bullet under a row",
          C.sentences("- [[P]] — row\n  - a nested sentence — here\n", router=True).count("\u2014") == 1)
    check("a wrapped bullet that opens with a page link but has no separator stays prose",
          C.sentences("- [[P]] is about\n  a robust landscape — here\n", router=True).count("\u2014") == 1)
    check("...and its banned words still count",
          words("- [[P]] is about\n  a robust landscape — here\n", router=True) == 2)
    check("a wrapped row pointing outside the wiki is still prose",
          C.sentences("- [a thing](https://x.test) —\n  robust — and more\n", router=True).count("\u2014") == 2)
    # Only in the router. Elsewhere a page-link bullet is usually a see-also list, and the lines
    # it wraps onto are sentences: applied everywhere, this rule hid 156 lines of prose.
    check("outside the router, a wrapped row's continuation is still prose",
          C.sentences("- [[Some Page]] — one line\n  that wraps — onto two\n").count("\u2014") == 1)

    # A heading is a label, not a sentence. The house log header is `# Log — 2026-09-16`, so
    # under the old counting EVERY new day file failed the ratchet on its own template, one
    # em dash, forever. A gate that fires on the act of starting a page teaches people to
    # baseline. Added 2026-09-16, the first day a new log file tripped it.
    check("a heading's em dash is not counted",
          C.sentences("# Log — 2026-09-16\n").count("\u2014") == 0)
    check("...at any depth", C.sentences("#### A Section — and its label\n").count("\u2014") == 0)
    check("...and an X-not-Y shape in a heading is not counted either",
          C.count("## This isn't just a rule, it's a paradigm\n")["xnoty"] == 0)
    # The guards. Headings are exempt from the SENTENCE rules only.
    check("a heading is still prose for prose()",
          words("## Leveraging Robust Synergy\n") == 3)
    check("an em dash in the body is still counted",
          C.sentences("# A heading\n\nA sentence — with a dash.\n").count("\u2014") == 1)
    check("a hash inside a line is not a heading",
          C.sentences("The tag #hashtag — in prose.\n").count("\u2014") == 1)
    # ...but the same words in the body ARE counted, or the exclusions above would be a hole.
    check("the same words in the body are counted",
          words("This is a robust and comprehensive tapestry.") == 3)
    check("an em dash in the body is counted",
          C.sentences("a sentence — with a dash").count("\u2014") == 1)

    # --- the ratchet ---------------------------------------------------------------------
    base = {"wiki/a.md": {"words": 3, "phrases": 0, "xnoty": 1, "emdash": 10}}
    same = {"wiki/a.md": {"words": 3, "phrases": 0, "xnoty": 1, "emdash": 10}}
    risen, appeared, fallen = C.compare(same, base)
    check("no change is not a failure", not risen and not appeared)

    worse = {"wiki/a.md": {"words": 3, "phrases": 0, "xnoty": 2, "emdash": 10}}
    risen, appeared, _ = C.compare(worse, base)
    check("a rise is caught", len(risen) == 1 and "xnoty" in risen[0][1])
    check("a rise in the old words count is ignored",
          not C.compare({"wiki/a.md": {"words": 9, "phrases": 0, "xnoty": 1}}, base)[0])

    better = {"wiki/a.md": {"words": 1, "phrases": 0, "xnoty": 0, "emdash": 4}}
    risen, appeared, fallen = C.compare(better, base)
    check("a fall is never a failure", not risen and not appeared and fallen == ["wiki/a.md"])

    fresh = dict(base, **{"wiki/new.md": {"xnoty": 1}})
    risen, appeared, _ = C.compare(fresh, base)
    check("a new file with findings is caught", [p for p, _ in appeared] == ["wiki/new.md"])

    clean = dict(base)
    risen, appeared, _ = C.compare(clean, base)
    check("a new CLEAN file is not reported at all", not appeared,
          "scan() never records a file with no findings")

    # --- the command ---------------------------------------------------------------------
    r = subprocess.run([sys.executable, str(HERE / "check_prose.py"), "--update-baseline"],
                       capture_output=True, text=True)
    check("--update-baseline without a reason is refused", r.returncode == 2)

    r = subprocess.run([sys.executable, str(HERE / "check_prose.py"), "--check"],
                       capture_output=True, text=True)
    check("--check passes on this repo as it stands", r.returncode == 0,
          offenders(r.stdout or ""))

    # The failure message must name the file. It used to print --check's last line, which is
    # the generic --update-baseline hint, so a draft log entry with one banned word in it read
    # as "the prose test fails on main". Added 2026-10-08, after that misreading in
    # bioregional-finance-wiki.
    sample = ("prose — 2 file(s) carry findings: words 1 · phrases 0 · xnoty 0 · emdash 3\n\n"
              "  ROSE  wiki/a.md\n          emdash: 2 -> 3\n"
              "  NEW   wiki/log/2026-10-08.md  words 1\n\n"
              "  New prose is meant to be clean. If this is recovered or imported work, record it\n"
              "  with `--update-baseline --reason '...'` so the debt is visible and attributed.\n")
    check("a failing --check names what rose, not the hint",
          offenders(sample) == "ROSE  wiki/a.md; emdash: 2 -> 3; "
                               "NEW   wiki/log/2026-10-08.md  words 1",
          repr(offenders(sample)))

    r = subprocess.run([sys.executable, str(HERE / "check_prose.py")],
                       capture_output=True, text=True)
    check("a plain run never fails the build", r.returncode == 0)

    # The baseline must be readable and must carry its reason, or it is an exemption list.
    d = json.loads((HERE / "prose-baseline.json").read_text(encoding="utf-8"))
    check("the baseline records why it was set", bool(d.get("reason")))
    # superset: baselines written before 20 Oct 2026 still carry an "emdash" total, which nothing reads
    check("the baseline carries totals", set(d.get("totals", {})) >= set(C.CATEGORIES))

    print()
    if fails:
        print(f"{len(fails)} check(s) failed: {', '.join(fails)}")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
