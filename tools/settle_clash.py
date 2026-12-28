#!/usr/bin/env python3
"""
settle_clash.py — settle the clashes on a waiting draft that need no judgement.

Run it inside a copy of the draft, after `git merge origin/main` has stopped on clashes.
It settles four kinds, keeps both sides' work in each, and lists what is left for a person
or for Claude to read:

  1. generated files: the month log list (wiki/log/YYYY-MM.md). The saved side is taken;
     rebuild it afterwards, as the fix-clash skill says. The CLAUDE.md context block counts
     too, but only when every clash sits inside it.
  2. version histories: entries such as "**2.45 · 15 December 2026 · ...". Every entry from
     both sides is kept, newest first. A draft entry whose number the saved side already
     used is renumbered above the top, with a line saying its old number. A number the saved
     side left free keeps its place. The page's `version:` follows the top entry.
  3. lists: clashes where both sides are only list items, table rows or CSV rows. The saved
     rows come first, then the draft's new rows. A draft row is dropped only when it is
     already there word for word, or, in a catalogue, when the page it links is already
     listed. Two table rows for the same thing with different text are left for a person.
  4. whole sections: clashes where each side is only complete sections, each opening with a
     heading (or one side is empty). Every section from both sides is kept, once. Sections
     with a date in their heading follow the date order the page already uses.
  5. page details: a clash in `sources:` keeps every source from both sides, and
     `timestamp:` takes the later date. Any other field that differs is left for a person.

Everything else is left as it is and listed. It never chooses between two facts.

Learned on 23 December 2026, settling fifteen drafts in seven wikis: ten of Robyn's, whose
call notes each bumped the overview's version, and one each for Sofia, Calvin, Eunsoo,
Georgia and Oliver.

Usage:  python3 tools/settle_clash.py            settle what it can, list the rest
        python3 tools/settle_clash.py --dry-run  list only
Exit code 1 while anything is left.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

HUNK = re.compile(r"<<<<<<< [^\n]*\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n", re.S)
ENTRY = re.compile(r"^\*\*(\d+)\.(\d+) · ", re.M)
LINK = re.compile(r"\[\[([^\]|#]+)")
CONTEXT = ("<!-- wiki-context:start -->", "<!-- wiki-context:end -->")
MONTH_LOG = re.compile(r"wiki/log/\d{4}-\d\d\.md$")


def _num(e):
    m = ENTRY.match(e)
    return int(m.group(1)), int(m.group(2))


def _entries(text):
    starts = [m.start() for m in ENTRY.finditer(text)]
    return [text[a:b].rstrip("\n") for a, b in zip(starts, starts[1:] + [len(text)])]


def is_history(draft, saved):
    """Both sides are made only of version entries."""
    return all(ENTRY.match(s.lstrip("\n")) for s in (draft, saved))


def settle_history(draft, saved, used, top, day):
    """Every entry from both sides, newest first. Returns (text, new top)."""
    s_entries = _entries(saved.lstrip("\n"))
    kept = []
    for e in _entries(draft.lstrip("\n")):
        if e in s_entries:
            continue
        n = "%d.%02d" % _num(e)
        if n in used:
            top = (top[0], top[1] + 1)
            new = "%d.%02d" % top
            e = ENTRY.sub(f"**{new} · ", e, count=1)
            e += f"\n- *Numbering.* Numbered {n} in its draft; renumbered when saved on {day}, after later versions."
        used.add("%d.%02d" % _num(e))
        kept.append(e)
    allv = sorted(s_entries + kept, key=_num, reverse=True)
    return "\n\n".join(allv) + "\n", top


def _rows(text):
    return [line for line in text.splitlines(True) if line.strip()]


def is_list(draft, saved, path):
    rowlike = (lambda l: l.lstrip().startswith(("- ", "* ", "| "))) if not path.endswith((".csv", ".gitignore")) else (lambda l: True)
    return all(rowlike(line) for line in _rows(draft) + _rows(saved))


def settle_list(draft, saved, whole_saved):
    """Saved rows, then the draft's new ones. None when two rows disagree about one thing."""
    s_rows = _rows(saved)
    s_keys = {line.split("|")[1].strip(): line for line in s_rows if line.lstrip().startswith("|") and line.count("|") > 2}
    out = list(s_rows)
    for line in _rows(draft):
        if line in s_rows:
            continue
        if line.lstrip().startswith("|") and line.count("|") > 2:
            key = line.split("|")[1].strip()
            if key in s_keys:
                return None  # the same row, said two ways: a person decides
        link = LINK.search(line)
        if link and line.lstrip().startswith("- ") and f"[[{link.group(1).strip()}" in whole_saved:
            continue  # the catalogue already lists that page
        out.append(line)
    return "".join(l if l.endswith("\n") else l + "\n" for l in out)


MONTHS = "January February March April May June July August September October November December".split()
DATED = re.compile(r"(\d{1,2}) (%s) (\d{4})|(\d{4})-(\d\d)-(\d\d)" % "|".join(MONTHS))
HEADING = re.compile(r"^(#{1,6}) ", re.M)


def _date(line):
    m = DATED.search(line)
    if not m:
        return None
    if m.group(1):
        return (int(m.group(3)), MONTHS.index(m.group(2)) + 1, int(m.group(1)))
    return (int(m.group(4)), int(m.group(5)), int(m.group(6)))


def _sections(text):
    body = text.strip("\n")
    if not body:
        return []
    if not HEADING.match(body):
        return None
    starts = [m.start() for m in HEADING.finditer(body)]
    return [body[a:b].strip("\n") for a, b in zip(starts, starts[1:] + [len(body)])]


def _closed(text, m):
    """The clash holds whole sections: what follows it is a new heading or the end."""
    after = text[m.end():].lstrip("\n")
    return not after or bool(HEADING.match(after)) or after.startswith("<<<<<<< ")


def settle_sections(draft, saved, whole_saved):
    """Every section from both sides, once, in the page's own date order. None if not sections."""
    d, s = _sections(draft), _sections(saved)
    if d is None or s is None or not (d or s):
        return None
    out = s + [x for x in d if x not in s]
    dates = [_date(x.splitlines()[0]) for x in out]
    if len(out) > 1 and all(dates):
        page = [x for x in (_date(l) for l in whole_saved.splitlines() if HEADING.match(l)) if x]
        newest_first = len(page) < 2 or page[0] >= page[-1]
        out = [x for _, x in sorted(zip(dates, out), key=lambda z: z[0], reverse=newest_first)]
    return "\n\n".join(out) + "\n\n"


FIELD = re.compile(r"^([A-Za-z_]+):", re.M)


def is_details(draft, saved):
    keys = lambda s: [m.group(1) for m in FIELD.finditer(s)]
    lines_ok = lambda s: all(FIELD.match(l) for l in _rows(s))
    return lines_ok(draft) and lines_ok(saved) and set(keys(draft)) == set(keys(saved)) and keys(saved)


def settle_details(draft, saved):
    """Sources from both, the later timestamp. None when another field differs."""
    d = {m.group(1): l for l in _rows(draft) for m in [FIELD.match(l)]}
    s = {m.group(1): l for l in _rows(saved) for m in [FIELD.match(l)]}
    out = []
    for key, line in s.items():
        if d[key] == line or key in ("version",):
            out.append(line)
        elif key == "timestamp":
            out.append(max(line, d[key]))
        elif key == "sources" and "[" in line and "[" in d[key]:
            items = lambda l: [x.strip() for x in l.split("[", 1)[1].rsplit("]", 1)[0].split(",") if x.strip()]
            si, di = items(line), items(d[key])
            out.append("sources: [" + ", ".join(si + [x for x in di if x not in si]) + "]\n")
        else:
            return None
    return "".join(l if l.endswith("\n") else l + "\n" for l in out)


def settle_text(path, text, day):
    """Settle what needs no judgement. Returns (new text, hunks left)."""
    hunks = list(HUNK.finditer(text))
    whole_saved = HUNK.sub(lambda m: m.group(2), text)
    used = {"%d.%02d" % (int(a), int(b)) for a, b in ENTRY.findall(whole_saved)}
    top = max([(int(a), int(b)) for a, b in ENTRY.findall(text)] or [(0, 0)])
    left, out, version_hunks = 0, text, []
    for m in hunks:
        d, s = m.group(1), m.group(2)
        new = None
        if is_history(d, s):
            new, top = settle_history(d, s, used, top, day)
        elif re.search(r"^version: ", s, re.M) and all(FIELD.match(l) for l in _rows(s) + _rows(d)):
            version_hunks.append(m)
            continue
        elif is_details(d, s):
            new = settle_details(d, s)
        elif is_list(d, s, path):
            new = settle_list(d, s, whole_saved)
        elif _sections(d) is not None and _sections(s) is not None and _closed(text, m):
            new = settle_sections(d, s, whole_saved)
        if new is None:
            left += 1
        else:
            out = out.replace(m.group(0), new, 1)
    for m in version_hunks:  # after the history, so the number follows the top entry
        if not ENTRY.search(out):
            left += 1
            continue
        s = re.sub(r"^version: .*$", "version: %d.%02d" % top, m.group(2), flags=re.M)
        s = re.sub(r"^timestamp: .*$", "timestamp: " + day_iso(day, m), s, flags=re.M)
        out = out.replace(m.group(0), s, 1)
    return out, left


def day_iso(day, m):
    stamps = re.findall(r"^timestamp: (\S+)", m.group(1) + m.group(2), re.M)
    return max(stamps) if stamps else day


def only_in_context(text):
    a, b = text.find(CONTEXT[0]), text.find(CONTEXT[1])
    return a >= 0 and all(a < h.start() < b for h in HUNK.finditer(text))


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--day", default=None, help="date for renumbering notes, e.g. '23 December 2026'")
    a = ap.parse_args(argv)
    import datetime
    day = a.day or datetime.date.today().strftime("%-d %B %Y")
    files = git("diff", "--name-only", "--diff-filter=U").stdout.split()
    if not files:
        print("No clashes here.")
        return 0
    left_files = []
    for f in files:
        text = Path(f).read_text(encoding="utf-8")
        if MONTH_LOG.search(f) or (f == "CLAUDE.md" and only_in_context(text)):
            print(f"generated, saved side taken (rebuild it): {f}")
            if not a.dry_run:
                git("checkout", "--theirs", "--", f)
                git("add", f)
            continue
        if f.startswith("raw/"):
            left_files.append((f, len(HUNK.findall(text))))
            continue
        new, left = settle_text(f, text, day)
        done = len(HUNK.findall(text)) - left
        if done:
            print(f"settled {done} of {done + left} clash(es), both sides kept: {f}")
        if not a.dry_run and new != text:
            Path(f).write_text(new, encoding="utf-8")
            if not left:
                git("add", f)
        if left:
            left_files.append((f, left))
    for f, n in left_files:
        print(f"LEFT for a person or for Claude to read: {f} ({n} clash(es))")
    return 1 if left_files else 0


if __name__ == "__main__":
    sys.exit(main())
