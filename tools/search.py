#!/usr/bin/env python3
"""
search.py — a tiny, dependency-free keyword search over the wiki.

At small scale (a few hundred pages), wiki/index.md is enough and you rarely need this.
As the wiki grows, this gives Claude a fast way to find candidate pages without reading
everything. It uses a simple TF-IDF ranking over the markdown files in wiki/.

Usage (Claude shells out to this; Indy never runs it directly):
    python tools/search.py "climate finance outcomes"
    python tools/search.py "permissioning" --top 5

Ask it questions, not keywords. "what does Dm think about property" and "property" route
to the same page, because the interrogatives and filler are stopped before ranking and a
term that sits on nearly every page in this particular wiki is weighted down rather than
counted as content. See the note above STOP for the measurement that forced both.

Output: ranked list of matching pages with their one-line description and score.
No external packages required — runs in a fresh cloud environment as-is.

## Who the answer is for (3 December 2026)

A page the reader may not see should never reach the model, rather than reach it with an
instruction to leave it out. That is the lesson Gurden took from "Above the harness"
(oyayla.com, read 3 December 2026): the same question may rightly get different evidence
for different readers. Two defaults follow.

  * `wiki/crm/` is never searched unless `--include-crm` is given. Relationship records are
    always private, and almost no question about knowledge needs them.
  * `--max-visibility` sets a ceiling: public < unlisted < internal < private. The default,
    private, searches everything, as before, because the owner may read their own pages.
    When the answer is for anyone else (a colleague, a contribution, a published page, a
    shared wiki's member who is not the owner), pass the tier of that audience, for example
    `--max-visibility internal`. A page with no readable tier counts as private.

This filters what the tool returns. It is not access control: the files are still on disk,
and the model still chooses the flag. It says how many pages it held back, never which, on stderr.

    python tools/search.py "capital stack" --max-visibility internal
"""

import argparse
import math
import re
import sys
from pathlib import Path
from collections import Counter, defaultdict

WIKI_DIR = Path(__file__).resolve().parent.parent / "wiki"
TOKEN_RE = re.compile(r"[a-z0-9]+")

# Two different problems, kept apart on purpose.
#
# STOP is about LANGUAGE: words that carry no topic in any corpus. The damping below is
# about THIS corpus: words that are perfectly good topics but happen to sit on nearly
# every page here. Conflating them is how a search stops working when it is copied to
# another wiki — "dm" is background noise in dm-llm-wiki and a real query term everywhere
# else, so it must never be stopped, only weighted down where it is in fact ubiquitous.
#
# Measured in dm-llm-wiki on 2026-09-22: of six conversationally-phrased questions, three
# returned the wrong page. "what does Dm think about property" ranked
# wiki/what-this-wiki-holds.md above the philosophies page, because "what", "does",
# "think" and "about" were scored as content and outvoted the single term ("property")
# that carried the question. The whole system is built for people who type plain English,
# and CLAUDE.md puts this tool first in the retrieval order, so a diluted first hop costs
# the entire query.
#
# The list below is deliberately in two tiers. Closed-class function words are safe
# anywhere. Open-class filler is not, so each one is here because it appeared in a
# measured failure, and words that look like filler but are load-bearing in this
# federation are excluded by name: care, value, values, beyond, option, options,
# optionality, work, state, power, right, rights, need, needs, want, wants, thinking,
# thought, making, means, meaning.
STOP = set("""
    a an the this that these those it its
    and or but nor if then than because while though although
    of to in for on at by with as into onto upon over under between through
    about across after before during against within without
    is are was were be been being am
    do does did doing done
    has have had having
    can could will would shall should may might must
    i me my mine we us our ours you your yours
    he him his she hers they them their theirs
    what when where which who whom whose why how
    no not all any some each every both other another same
    more most less least few many much several
    there here now so such very just also really actually quite simply

    think thinks say says said tell tells told
    make makes made get gets got know knows
""".split())


def tokenize(text, stop=None):
    # `stop=None` rather than `stop=STOP`: a default argument binds once, at definition
    # time, so the latter would quietly ignore any later reassignment of STOP — including
    # the one test_search.py makes to prove the old stop list reproduces the old bug. A
    # mutation test that cannot mutate is a test that always passes.
    stop = STOP if stop is None else stop
    return [t for t in TOKEN_RE.findall(text.lower()) if t not in stop and len(t) > 1]


# A term on more than half the pages is describing the corpus, not the question. Rather
# than stopping it — which would break the same query in a wiki where the term is rare —
# taper its weight from full at the threshold down to UBIQUITY_MIN when it is on every
# page. The floor is not zero: a one-word query for a ubiquitous term must still rank
# something, and since every page is damped identically it ranks them in the same order.
UBIQUITY_THRESHOLD = 0.5
UBIQUITY_MIN = 0.15


def ubiquity_damp(df, n):
    """Weight multiplier for a term appearing in `df` of `n` pages."""
    if n <= 0:
        return 1.0
    frac = df / n
    if frac <= UBIQUITY_THRESHOLD:
        return 1.0
    return max(UBIQUITY_MIN, (1.0 - frac) / (1.0 - UBIQUITY_THRESHOLD))


#: Tiers from most open to most closed. A page is searched when its tier is at or below the ceiling.
TIERS = ("public", "unlisted", "internal", "private")
VIS_RE = re.compile(r"^visibility:\s*([a-z]+)", re.MULTILINE)
FRONT_RE = re.compile(r"\A---\n(.*?)\n---", re.DOTALL)


def page_tier(text):
    """The page's visibility tier, read from its frontmatter. Unknown or missing counts as private."""
    m = FRONT_RE.match(text)
    v = VIS_RE.search(m.group(1)) if m else None
    tier = v.group(1) if v else "private"
    return tier if tier in TIERS else "private"


def is_crm(p):
    try:
        return p.relative_to(WIKI_DIR).parts[0] == "crm"
    except (ValueError, IndexError):
        return False


def read_pages(max_visibility="private", include_crm=False, held=None):
    """Pages to search. `held`, if a list, collects a count of what the filters left out, by reason."""
    ceiling = TIERS.index(max_visibility)
    pages = []
    for p in sorted(WIKI_DIR.rglob("*.md")):
        # Catalogues are navigation, not content. wiki/index/ joined this list on
        # 2026-08-23 when the index was tiered: those files list every description in
        # the corpus, so without this they outrank every real page on every query.
        if p.name in ("index.md", "log.md") or p.parent.name in ("log", "index"):
            continue
        if not include_crm and is_crm(p):
            if held is not None:
                held.append("crm")
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        if TIERS.index(page_tier(text)) > ceiling:
            if held is not None:
                held.append("tier")
            continue
        def field(name):
            m = re.search(rf"^{name}:\s*(.+)$", text, re.MULTILINE)
            return m.group(1).strip().strip('"') if m else ""
        pages.append({
            "path": p, "text": text,
            "desc": field("description"),
            "title": field("title"),
            "tags": field("tags"),
            "tokens": tokenize(text),
        })
    return pages


def score(pages, query):
    q_tokens = tokenize(query)
    if not q_tokens:
        return []
    N = len(pages) or 1
    df = defaultdict(int)
    for pg in pages:
        for t in set(pg["tokens"]):
            df[t] += 1
    idf = {t: (math.log((N + 1) / (df.get(t, 0) + 1)) + 1)
              * ubiquity_damp(df.get(t, 0), N)
           for t in q_tokens}

    # Field weights. Body TF-IDF alone ranked long essays above the concept page a
    # question was actually about — which is why nothing used this tool and every
    # query went through the 55k-token index instead. What a page IS lives in its
    # title, tags and description; the body is for recall, not for precision.
    W_TITLE, W_TAGS, W_DESC, W_BODY = 6.0, 3.0, 2.0, 1.0

    results = []
    for pg in pages:
        tf = Counter(pg["tokens"])
        length = len(pg["tokens"]) or 1
        body = sum((tf.get(t, 0) / length) * idf[t] for t in q_tokens)

        title_t = set(tokenize(pg["title"]))
        tags_t = set(tokenize(pg["tags"]))
        desc_t = set(tokenize(pg["desc"]))
        hits = lambda field: sum(idf[t] for t in q_tokens if t in field) / len(q_tokens)

        s = (W_TITLE * hits(title_t) + W_TAGS * hits(tags_t)
             + W_DESC * hits(desc_t) + W_BODY * body)

        # All query terms in the title is almost always the page being asked for.
        if title_t and all(t in title_t for t in q_tokens):
            s *= 2.0
        if s > 0:
            results.append((s, pg))
    results.sort(key=lambda x: x[0], reverse=True)
    return results


def main():
    ap = argparse.ArgumentParser(description="Keyword search over the wiki.")
    ap.add_argument("query", help="search query")
    ap.add_argument("--top", type=int, default=8, help="number of results")
    ap.add_argument("--max-visibility", choices=TIERS, default="private",
                    help="most closed tier to search; use the audience's tier when the answer is not "
                         "for the owner (default: private, everything)")
    ap.add_argument("--include-crm", action="store_true",
                    help="also search wiki/crm/ (left out by default)")
    args = ap.parse_args()

    if not WIKI_DIR.exists():
        print(f"No wiki/ directory found at {WIKI_DIR}", file=sys.stderr)
        sys.exit(1)

    held = []
    pages = read_pages(args.max_visibility, args.include_crm, held)
    if held:
        n_tier, n_crm = held.count("tier"), held.count("crm")
        parts = []
        if n_tier:
            parts.append(f"{n_tier} above {args.max_visibility}")
        if n_crm:
            parts.append(f"{n_crm} in wiki/crm/")
        # stderr, so the ranked rows on stdout stay one row per page for anything that reads them.
        print(f"(held back, not searched: {', '.join(parts)})", file=sys.stderr)
    if not pages:
        print("Wiki is empty — nothing to search. Ingest a source first.")
        return

    # A question made entirely of function words ("what is this about?") has nothing to
    # rank on. Say that, rather than "no matches", which reads as a claim about the wiki
    # instead of a claim about the question.
    if not tokenize(args.query) and tokenize(args.query, stop=frozenset()):
        print(f"Every term in {args.query!r} is a stop word — there is nothing to search "
              f"for. Add the subject of the question.")
        return

    ranked = score(pages, args.query)
    if not ranked:
        print(f"No matches for: {args.query!r}")
        return

    rel = WIKI_DIR.parent
    for s, pg in ranked[: args.top]:
        path = pg["path"].relative_to(rel)
        line = f"{s:6.3f}  {path}"
        if pg["desc"]:
            line += f"  —  {pg['desc']}"
        print(line)


if __name__ == "__main__":
    main()
