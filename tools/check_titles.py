#!/usr/bin/env python3
"""Check titles, headings and labels against .claude/rules/ux-copy.md (Prateek, 24 November 2026).

Literal and direct: no narrative or question headings ("What it is", "How the model works", "Who does what"), no
question marks, sentence case, no full stop. Reads the headings, toggles, buttons, table and list labels in a page,
and the labels the page's scripts pass to its label helpers. Run it on every page before showing it to anyone.

    python3 tools/check_titles.py wiki/some-page.md                      # a wiki page: its # headings
    python3 tools/check_titles.py docs/banos/cascade-model.html          # report
    python3 tools/check_titles.py docs/banos/cascade-model.html --check  # exit 1 on any breach
    python3 tools/check_titles.py --changed --check   # every page a proposal adds or changes (see below)

--changed compares each docs/ page the proposal adds or changes with the base (env BASE, else origin/main). It fails when
a new page has any breach, or a changed page has more breaches than before. Older pages are not blocked for headings
they already had (Prateek kept some on the project status page on 24 November); a change may never add one.
    --max=N allows N known breaches while older copy is rewritten; lower N as they are fixed, never raise it
"""
import html as H, re, sys

NARR = re.compile(r"^(what|how|who|why|when|where|which|whose)\b", re.I)
TAGS = r"h[1-6]|summary|button|th|dt|legend|label"
HELPERS = r"(?:sec|card|pRows|pChips|pMore|frow|pHead|pTiles)"


def md_labels(src):
    """Headings in a wiki page, outside its details block and code."""
    out, fence = [], False
    body = re.sub(r"\A---\n.*?\n---\n", lambda m: "\n" * m.group(0).count("\n"), src, flags=re.S)
    for i, ln in enumerate(body.split("\n"), 1):
        if ln.startswith("```"): fence = not fence
        m = None if fence else re.match(r"(#{1,6})\s+(.+?)\s*#*\s*$", ln)
        if m: out.append((i, f"h{len(m.group(1))}", m.group(2)))
    return out


def labels(src, md=False):
    if md: return md_labels(src)
    s = re.sub(r"<script type=\"application/json\".*?</script>", " ", src, flags=re.S)
    out = []
    for m in re.finditer(r"<(%s)\b[^>]*>(.*?)</\1>" % TAGS, s, re.S | re.I):
        t = H.unescape(re.sub(r"<[^>]+>|\$\{[^}]*\}", " ", m.group(2))).strip()
        t = re.sub(r"\s+", " ", t)
        if t: out.append((s.count("\n", 0, m.start()) + 1, m.group(1).lower(), t))
    for m in re.finditer(HELPERS + r"\(\s*'([^'$]{2,80})'", s):
        out.append((s.count("\n", 0, m.start()) + 1, "label", m.group(1)))
    for m in re.finditer(r"class=\\?\"(?:rc-l|ph|pk2|k)\\?\"[^>]*>([^<$]{2,60})<", s):
        out.append((s.count("\n", 0, m.start()) + 1, "label", m.group(1).strip()))
    return out


def breaches(src, md=False):
    bad = []
    for line, tag, t in labels(src, md):
        why = []
        if NARR.match(t): why.append("narrative or question heading")
        if t.endswith("?"): why.append("question mark")
        if tag.startswith("h") and t.endswith(".") and not t.endswith("..."): why.append("full stop on a heading")
        if len(t) > 3 and t.isupper() and tag != "button": why.append("all capitals")
        if why: bad.append((line, tag, t, ", ".join(why)))
    return bad


def changed(base):
    import os, subprocess
    base = base or os.environ.get("BASE") or "origin/main"
    try:
        mb = subprocess.run(["git", "merge-base", base, "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        print(f"titles: cannot find the base {base}; nothing compared"); return 0
    names = subprocess.run(["git", "diff", "--name-only", "--diff-filter=AM", mb, "--", "docs/"],
                           capture_output=True, text=True).stdout.split()
    bad = 0
    for f in sorted(n for n in names if n.endswith(".html") and os.path.exists(n)):
        now = breaches(open(f, encoding="utf-8").read())
        old = subprocess.run(["git", "show", f"{mb}:{f}"], capture_output=True, text=True)
        before = len(breaches(old.stdout)) if old.returncode == 0 else 0
        if len(now) > before:
            bad += 1
            print(f"{f}: {len(now)} title breaches, {before} before this change")
            for line, tag, t, why in now: print(f"  {f}:{line} <{tag}> \"{t[:70]}\": {why}")
    print(f"titles: {len(names)} changed docs file(s) compared, {bad} with new breaches (rule: .claude/rules/ux-copy.md)")
    return bad


if __name__ == "__main__":
    if "--changed" in sys.argv:
        n = changed(next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--base=")), None))
        sys.exit(1 if n and "--check" in sys.argv else 0)
    files = [a for a in sys.argv[1:] if not a.startswith("--")]
    total = 0
    for f in files:
        for line, tag, t, why in breaches(open(f, encoding="utf-8").read(), f.endswith(".md")):
            total += 1; print(f"{f}:{line} <{tag}> \"{t[:70]}\": {why}")
    print(f"{total} title breaches in {len(files)} file(s) (rule: .claude/rules/ux-copy.md)")
    cap = next((int(a.split("=")[1]) for a in sys.argv if a.startswith("--max=")), 0)
    if "--check" in sys.argv and total > cap:
        print(f"more breaches than the {cap} allowed: fix the new ones (the allowance only goes down)"); sys.exit(1)
