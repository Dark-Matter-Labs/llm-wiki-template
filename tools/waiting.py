#!/usr/bin/env python3
"""waiting.py — everything that needs a person, in a language that is not git's.

Asked for at the Berlin meeting, 14 September 2026: *how do we make this work for people who
do not know git?* The honest answer turned out not to be "explain git better".

WHAT THE MEASUREMENT FOUND. On 2026-09-15, one wiki in this federation had **61 branches**. **Thirty-seven
had never had a pull request opened for them at all**, the oldest from 4 July, and between
them they carried **66 wiki pages that exist there and nowhere else** — written, committed,
pushed, and then invisible.

(The first pass at that measurement said 30 branches, 20 unproposed, 34 pages. It was reading
one page of the GitHub API without `--paginate`, so "30" was a page size rather than a count.
The tool paginates; a report that silently stops at thirty is worse than no report.)

Nothing was broken. No check failed, no PR sat unreviewed — the review queue was empty all
along, which is exactly why nobody looked. The work was in the one place the system never
shows anyone. A person who does not know what a branch is cannot discover a branch, and the
only surface they are taught is the pull request.

So this is not a git tutorial. It is the missing inbox: one list of what is waiting, written
without the words *branch*, *commit*, *rebase* or *remote*, each item carrying the URL that
does the next step. The intended surface is not this terminal — see
`.github/workflows/waiting.yml`, which keeps one GitHub Issue up to date, because an issue is
a web page a person can read without knowing anything at all.

WHAT IT DOES NOT DO. It never opens the proposal for you. Sixty-six pages nobody has looked
at since July are not obviously all wanted, and a tool that swept them into the corpus would
be making a judgement about somebody's unfinished thinking. It gives you the link.

    python3 tools/waiting.py                 # the list
    python3 tools/waiting.py --json          # for the workflow to render
    python3 tools/waiting.py --repo owner/x  # override the repository it asks about
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import time
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import pathlib
ROOT_P = pathlib.Path(ROOT)


def _run(cmd, cwd=ROOT, timeout=60):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:                                     # noqa: BLE001
        return ""


def repo_slug(override=None) -> str:
    if override:
        return override
    url = _run(["git", "remote", "get-url", "origin"])
    m = re.search(r"[:/]([^/:]+/[^/]+?)(?:\.git)?$", url or "")
    return m.group(1) if m else ""


def _ok(cmd, cwd=ROOT) -> bool:
    """Exit status only. `_run` cannot answer this: a command that succeeds with no output
    and one that fails both come back as the empty string."""
    try:
        return subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=60).returncode == 0
    except Exception:                                     # noqa: BLE001
        return False


def _gh_json(args):
    out = _run(["gh"] + args)
    try:
        return json.loads(out) if out else None
    except ValueError:
        return None


def decisions():
    """Branches somebody has already decided about, from the wiki itself.

    A page records a decision by listing the branches it covers in a `decides:` block. The
    page's own `validation` then says who stood behind it — and that distinction is the
    whole point of this function rather than a simple ignore-list.

    Written 2026-09-15, because the tool's first real output re-opened a question the corpus
    had already closed on 2026-09-03 and had written a page specifically to stop anyone
    re-deriving. An inbox that keeps re-raising settled matters trains people to stop opening
    it, which is the failure this tool exists to end.
    """
    out = {}
    for f in sorted((ROOT_P / "wiki").rglob("*.md")):
        try:
            head = f.read_text(encoding="utf-8", errors="ignore")[:4000]
        except Exception:                                 # noqa: BLE001
            continue
        if "\ndecides:" not in head:
            continue
        fm = head.split("---")[1] if head.startswith("---") else head
        branches = re.findall(r"^\s*-\s*(\S+)\s*$", fm.split("decides:", 1)[1], re.M)
        title = (re.search(r"^title:\s*\"?(.+?)\"?\s*$", fm, re.M) or [None, f.stem])[1]
        when = (re.search(r"^timestamp:\s*(\S+)", fm, re.M) or [None, "?"])[1]
        val = (re.search(r"^validation:\s*(\w+)", fm, re.M) or [None, "machine"])[1]
        by = (re.search(r"^validated_by:\s*(.+)$", fm, re.M) or [None, ""])[1].strip()
        vis = (re.search(r"^visibility:\s*(\w+)", fm, re.M) or [None, "private"])[1]
        for b in branches:
            out[b] = {"page": title, "when": when, "validation": val, "visibility": vis,
                      "validated_by": by, "by_a_person": val != "machine" and bool(by)}
    return out


class Unavailable(RuntimeError):
    """Raised when a question could not be asked, rather than answered with a guess."""


# HOW MUCH OF A PIECE OF WORK IS NOT IN THE WIKI. Added 2026-09-23, when the inbox listed seven
# unproposed branches under "0 page(s) exist there and nowhere else" and that line nearly
# justified discarding them. It counted only pages that were NEW on a branch. One of the seven
# was a 180-line rewrite of a page main already has, plus a published page: 289 of its 293
# added lines were on no page in main. A rewrite is not a new page, so it counted as nothing.
#
# The measure is the one used by hand that day: the lines a branch adds since it left main,
# ignoring the log and very short lines, that appear on NO file in main. "Anywhere", not "in
# the same file", because work also lands another way — under a different name, or re-done
# the same afternoon — and a branch whose words are all on main already has nothing to lose.

#: Shorter lines are too common to mean anything — a heading, `---`, a closing tag — and would
#: match main by accident. The threshold of the 2026-09-23 measurement.
MIN_LINE = 20

#: The log is bookkeeping about work, not the work, and every branch carries some.
LOG_EXCLUDES = [":(exclude)wiki/log", ":(exclude)wiki/log.md"]


def _is_log(path) -> bool:
    return path == "wiki/log.md" or path.startswith("wiki/log/")


def added_lines(ref):
    """The substantive lines `ref` adds since it left main, grouped by the file they are in.

    Keyed by the `diff --git` header only to tell files apart. No path is ever returned to a
    renderer: a count can go into a public repository's issue, a private page's slug cannot.
    """
    patch = _run(["git", "diff", "--no-color", "--no-ext-diff", "--unified=0",
                  f"origin/main...{ref}", "--", "."] + LOG_EXCLUDES)
    files, cur, in_hunk = {}, None, False
    for ln in patch.split("\n"):
        if ln.startswith("diff --git "):
            cur, in_hunk = ln, False
        elif ln.startswith("@@"):
            in_hunk = True
        elif in_hunk and ln.startswith("+"):
            t = ln[1:].strip()
            if len(t) >= MIN_LINE:
                files.setdefault(cur, []).append(t)
    return files


def _cat_blobs(shas, cwd=None):
    """Every blob's bytes, concatenated, in one `git cat-file --batch`; None on failure."""
    try:
        r = subprocess.run(["git", "cat-file", "--batch"], input="\n".join(shas).encode(),
                           cwd=cwd or ROOT, capture_output=True, timeout=300)
        return r.stdout if r.returncode == 0 else None
    except Exception:                                     # noqa: BLE001
        return None


def landed(candidates):
    """Which of `candidates` already appear on some file in main, outside the log.

    One read of main's tree per run, however many branches there are, and only the candidate
    lines are held: about 110MB of blobs in the largest wiki, a few seconds, no network.
    None when main could not be read — and then no figure is shown, because every added line
    would look missing and a list that overstates is how this tool loses its readers.
    """
    if not candidates:
        return set()
    tree = _run(["git", "ls-tree", "-r", "-z", "origin/main"])
    if not tree:
        return None
    shas = set()
    for ent in tree.split("\0"):
        meta, _, path = ent.partition("\t")
        parts = meta.split()
        if len(parts) == 3 and parts[1] == "blob" and not _is_log(path):
            shas.add(parts[2])
    data = _cat_blobs(sorted(shas))
    # A partial clone answers "<id> missing" for a blob it lacks and still exits cleanly; read
    # as an empty blob, its lines would all look absent. Not a figure, then.
    if data is None or re.search(rb"(?m)^[0-9a-f]{40,64} missing$", data):
        return None
    return {t for t in (ln.strip() for ln in data.decode("utf-8", "ignore").splitlines())
            if t in candidates}


def unlanded(files, found):
    """Count what `files` (from `added_lines`) adds that `found` says main does not have."""
    added = sum(len(ls) for ls in files.values())
    if found is None:
        return {"added_lines": added, "unlanded_lines": None, "unlanded_files": None}
    missing = [sum(1 for t in ls if t not in found) for ls in files.values()]
    return {"added_lines": added, "unlanded_lines": sum(missing),
            "unlanded_files": sum(1 for n in missing if n)}


def proposal_state(rollup, mergeable, is_draft):
    """A proposal's state in plain words, from its checks and whether GitHub can still save it.

    A clash beats green checks: GitHub greys out the save button, and the wiki's own checks never
    run on a clashing change, so the few that do run pass and made it look ready (2026-10-12).
    """
    if is_draft:
        return "a draft, not finished"
    if mergeable == "CONFLICTING":
        return "clashes with work saved since"
    checks = [c.get("conclusion") or c.get("state") or "" for c in (rollup or [])]
    if not checks or all(c == "" for c in checks):
        return "still being checked"
    if any(c in ("FAILURE", "CANCELLED", "TIMED_OUT") for c in checks):
        return "a check says something is wrong"
    if all(c in ("SUCCESS", "NEUTRAL", "SKIPPED") for c in checks):
        return "checked and ready"
    return "still being checked"


def open_proposals(slug):
    """Pull requests waiting for a person, with their checks in plain words."""
    rows = _gh_json(["pr", "list", "-R", slug, "--state", "open", "--limit", "50",
                     "--json", "number,title,url,createdAt,statusCheckRollup,isDraft,mergeable"]) or []
    out = []
    for p in rows:
        mergeable = p.get("mergeable")
        # A list often answers UNKNOWN until someone opens the proposal; asking for it starts the
        # check, so ask again for any that would otherwise be offered a yes.
        for _ in range(3):
            if mergeable != "UNKNOWN" or proposal_state(p.get("statusCheckRollup"), None, p.get("isDraft")) != "checked and ready":
                break
            time.sleep(2)
            mergeable = (_gh_json(["pr", "view", str(p["number"]), "-R", slug, "--json", "mergeable"]) or {}).get("mergeable")
        out.append({"number": p["number"], "title": p["title"], "url": p["url"],
                    "since": (p.get("createdAt") or "")[:10],
                    "state": proposal_state(p.get("statusCheckRollup"), mergeable, p.get("isDraft"))})
    return out


#: A proposal open this many days is named on the Monday list. Save first does not save the "ask first" kind,
#: and in the pilot one wiki held 14 of them, the oldest nine days old (save-first review, 9 December 2026).
WAITED_DAYS = 3


def waited_long(props, today=None, days=WAITED_DAYS):
    """Proposals opened more than `days` days ago, oldest first."""
    today = today or dt.date.today()
    out = []
    for p in props:
        try:
            since = dt.date.fromisoformat(p.get("since") or "")
        except ValueError:
            continue
        if (today - since).days > days:
            out.append(p)
    return sorted(out, key=lambda p: p["since"])


def save_first_on(root=None) -> bool:
    """True where this wiki's owner switched save first on (.claude/rules/save-first.md)."""
    return ((root or ROOT_P) / ".claude" / "rules" / "save-first.md").exists()


def _waited_line(m):
    """One sentence on proposals that have waited too long, or None."""
    late = m.get("waited_long") or []
    if not late:
        return None
    line = f"{len(late)} of them have waited over {WAITED_DAYS} days, the oldest since {late[0]['since']}."
    if m.get("save_first"):
        line += (" Save first is on here, so these are changes that ask first."
                 " Say \"work through the list\" to take them one at a time.")
    return line


def never_proposed(slug):
    """Work on a branch that no open or merged proposal covers.

    Including work added to a branch *after* its proposal merged, which is the common case
    and the one this missed until 2026-09-22.

    The branch is deliberately not shown as the headline. What a person needs to know is
    *what is in it* — how much of it the wiki does not have, how many pages are new, written
    when — and where to click.
    """
    # The branch list comes from GitHub, paginated, not from local refs. Two reasons, and
    # the second is the one that actually bit. `refs/remotes/origin` is a cache of whatever
    # this checkout last saw, so it still lists branches deleted months ago and the answer
    # differs per machine — `--prune` fixes this checkout and not the next one. And the
    # GitHub API pages at 30: the first pass at this measurement reported "30 branches"
    # without `--paginate` and was quietly reporting a page size, against a true 61.
    branches = _gh_json(["api", f"repos/{slug}/branches", "--paginate",
                         "--jq", "[.[].name]"]) or []
    # One query for every proposal ever, rather than one per branch: 50 branches was 50
    # round trips and half a minute.
    # FAILS CLOSED, DELIBERATELY. `_gh_json` returns None when the query could not be made
    # and [] when it genuinely found nothing, and treating those the same is how this tool
    # published a wrong number on its very first real run: the workflow granted `issues:
    # write` and `contents: read` but no `pull-requests` scope, so this query returned
    # nothing, every branch looked unproposed, and 37 pieces of work were reported as 55.
    # A list that silently overstates is worse than no list — it teaches people to discount
    # it, and this whole tool exists because something went unread.
    asked = _gh_json(["pr", "list", "-R", slug, "--state", "all", "--limit", "1000",
                      "--json", "headRefName,mergedAt"])
    if asked is None:
        raise Unavailable("could not ask which work has already been proposed "
                          "(needs `pull-requests: read`)")
    # A PR HAVING EXISTED IS NOT THE SAME AS THE WORK HAVING LANDED, and reading it that way
    # hid twelve branches in this repo on 2026-09-22. The pattern is ordinary: a branch is
    # proposed, merged, and then somebody keeps working on the same branch. Its later commits
    # are in no proposal, are not in main, and were invisible here by construction, because
    # the branch's name was in this set forever after its first merge.
    #
    # So keep the LATEST merge time per branch rather than a bare set of names, and below,
    # skip a branch only while nothing has been added since. A branch whose PR was closed
    # without merging carries no merge time, stays skipped, and that is deliberate: work
    # somebody looked at and turned down should not be raised again by a tool.
    proposed = {}
    for pr in asked:
        b, at = pr.get("headRefName"), pr.get("mergedAt")
        if not b or not at:
            proposed.setdefault(b, None)
            continue
        if proposed.get(b) is None or at > proposed[b]:
            proposed[b] = at
    _run(["git", "fetch", "--quiet", "origin"])
    out, lines_of = [], {}
    for b in branches:
        if b in ("main", "HEAD", "export"):
            continue
        ref = f"origin/{b}"
        if not _ok(["git", "rev-parse", "--verify", "--quiet", ref]):
            continue
        # Already contained in main: nothing waiting.
        if _ok(["git", "merge-base", "--is-ancestor", ref, "origin/main"]):
            continue
        # Ancestry alone is not enough — a squash merge rewrites history, so a branch that
        # WAS merged still fails the test above. Asking whether a proposal ever existed is
        # what separates "merged and left lying around" from "never surfaced to anyone".
        merged_at = proposed.get(b, "__none__")
        if merged_at != "__none__":
            if merged_at is None:
                continue                  # proposed and never merged; closed or still open
            tip = _run(["git", "log", "-1", "--format=%cI", ref])
            if not tip or tip <= merged_at:
                continue                  # nothing added since it landed
        added = [f for f in _run(["git", "diff", "--name-only", "--diff-filter=A",
                                  f"origin/main...{ref}"]).splitlines()
                 if f.startswith("wiki/") and f.endswith(".md") and not _is_log(f)]
        changed = _run(["git", "diff", "--name-only", f"origin/main...{ref}"]).splitlines()
        if not changed:
            continue
        lines_of[b] = added_lines(ref)
        out.append({
            "branch": b,
            "when": _run(["git", "log", "-1", "--format=%ad", "--date=short", ref]),
            "new_pages": len(added),
            "files": len(changed),
            "url": f"https://github.com/{slug}/compare/main...{b}?expand=1",
        })
    found = landed({t for fl in lines_of.values() for ls in fl.values() for t in ls})
    out = [{**r, **unlanded(lines_of[r["branch"]], found)} for r in out]
    out.sort(key=lambda r: (r["when"], -r["new_pages"]))
    return out


#: How many pages to put in front of somebody. `verification.py --sample 3` settled this
#: number for the same reason: a list of 400 is a list nobody starts.
STAND_BEHIND_SAMPLE = 3


def could_go_up(limit=3):
    """Pages here that are eligible for a commons and that it does not already hold.

    `contribution_prompt.py` has computed this since 19 August and nothing has ever run it
    on a cadence. Its own docstring names the asymmetry: the down-flow got a daily cron and
    the up-flow got three consent gates and no rhythm at all, and "a decision nobody is ever
    asked to make is not consent, it is just silence". This is the asking.

    It names and stops. No staging, no bundle, no pull request; `contribute.py` remains the
    only path up, with every refusal intact. Private pages are never candidates, because
    `contribute.eligible` refuses them before this sees them.

    Imported late and defensively: contribution_prompt pulls in `export` and `contribute`,
    and a wiki where those cannot load should lose this section, not the whole report.
    """
    try:
        import contribution_prompt as cp
        import contribute
    except Exception:                                  # noqa: BLE001
        return {"available": False, "why": "the contribution tools could not be loaded"}
    try:
        tgts = cp.targets(contribute.topology())
        if not tgts:
            return {"available": True, "targets": []}   # a top commons owes nobody
        pages = cp.read_wiki(cp.WIKI)
    except Exception as exc:                           # noqa: BLE001
        return {"available": False, "why": f"the wiki could not be read ({exc.__class__.__name__})"}
    out = []
    for name in tgts:
        try:
            already = contribute.commons_titles(name)
        except Exception:                              # noqa: BLE001
            already = None
        allc = cp.candidates(pages, already)
        out.append({"commons": name,
                    "eligible": len(allc),
                    # The denominator matters. "638 could go to power-project" reads as a
                    # backlog; "638 of 824" reads as what it is, which is that almost
                    # nothing has ever been contributed to that commons. Without it the
                    # section is a list of hundreds, and a list of hundreds is one nobody
                    # starts.
                    "pages_here": len(pages),
                    # None means no cached cut, so the overlap could not be checked at all.
                    # Reported as unknown rather than guessed: how wrong a guess would be
                    # depends entirely on how much of the spoke came from the commons.
                    "overlap_unknown": already is None,
                    "top": allc[:limit]})
    return {"available": True, "targets": out}


def contributed_but_gone():
    """Pages a commons says came from here, whose source this wiki no longer has.

    Contribution stamps `origin` and `origin_rev` on the copy that goes up. Neither names
    the page: the commons keeps the source's slug, so the two are joined by path, and a
    rename here silently breaks the join. Nothing notices. The commons copy stays correct
    and readable, and only its pointer home is wrong.

    Measured 2026-09-18 across the federation: 634 of 638 contributed pages still resolve,
    and the four that do not are two renames (`lint: action all five health-check items`
    moved both) and two pages deleted from the wiki they came from after contributing.

    Computed from this checkout alone — the cached commons cut under `.commons/` already
    carries `origin`, so no spoke needs any other repository present. It is a report and
    not a gate, deliberately: a rename is ordinary good work, and a check that fails CI for
    doing it is a check somebody turns off.
    """
    root = ROOT_P
    me = root.name
    wiki = root / "wiki"
    if not wiki.exists():
        return {"available": False, "rows": []}
    mine = {str(f.relative_to(wiki))[:-3] for f in wiki.rglob("*.md")}
    # Since 2026-10-29 a shared copy is named from its title, not from this wiki's filename
    # (contribute.py, Fang's rule extended), so a page is also found here by its title.
    def key(t):
        return "".join(c for c in str(t or "").lower() if c.isalnum())
    my_titles = set()
    for f in wiki.rglob("*.md"):
        for line in f.read_text(encoding="utf-8", errors="ignore").split("\n")[1:40]:
            if line.startswith("title:"):
                my_titles.add(key(line[6:]))
                break
    cuts = sorted((root / ".commons").rglob("wiki.shared.json")) if (root / ".commons").exists() else []
    if not cuts:
        return {"available": False, "rows": []}
    rows = []
    for cut in cuts:
        commons = cut.relative_to(root / ".commons").parts[0]
        try:
            nodes = json.loads(cut.read_text(encoding="utf-8")).get("nodes") or []
        except Exception:                              # noqa: BLE001
            continue
        for n in nodes:
            if n.get("origin") != me:
                continue
            slug = n.get("slug") or n.get("id")
            if slug and slug not in mine and key(n.get("title")) not in my_titles:
                rows.append({"commons": commons, "slug": slug,
                             "title": n.get("title") or slug,
                             "visibility": n.get("visibility") or "internal"})
    rows.sort(key=lambda r: (r["commons"], r["slug"]))
    return {"available": True, "rows": rows}


def nothing_stands_behind(limit=STAND_BEHIND_SAMPLE):
    """The load-bearing pages in this wiki nobody has confirmed, as a short sample.

    Weight is inbound links: a page the rest of the corpus leans on matters more than one
    nothing cites. `dormant` pages are skipped, and so is anything already validated.

    NO AUTHORSHIP IS READ, and none may be. "Which pages did X write" is the question the
    house rule refuses, and it would be the obvious way to build this. The list is per
    repository instead, which is enough: in a personal wiki the owner is the only person who
    could stand behind anything, and in a commons the question belongs to whoever opens it.

    Empty, rather than wrong, when the graph has not been built: a fresh checkout has no
    `export/wiki.json`, and guessing from filenames would put invented weights in front of a
    person who has no way to check them.
    """
    f = ROOT_P / "export" / "wiki.json"
    if not f.exists():
        return {"available": False, "pages": [], "total_unvalidated": 0}
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except Exception:                                      # noqa: BLE001
        return {"available": False, "pages": [], "total_unvalidated": 0}
    nodes = d["nodes"] if isinstance(d, dict) and "nodes" in d else d
    if isinstance(nodes, dict):
        nodes = list(nodes.values())
    live = [n for n in nodes
            if (n.get("validation") or "machine") == "machine"
            and n.get("status") != "dormant"]
    ranked = sorted(live, key=lambda n: (-len(n.get("inbound_links") or []),
                                         str(n.get("title") or "")))
    # Three levels, not two (Gurden, 3 December 2026): a page can be backed by default
    # (`validation_note: default`, not read through) or be confirmed by a person. The export does
    # not carry the note, so it is read from the page. Counts only: no name is read or shown.
    backed = [n for n in nodes if (n.get("validation") or "machine") != "machine"
              and n.get("status") != "dormant"]
    by_default = sum(1 for n in backed if _default_note(n.get("slug")))
    return {
        "available": True,
        "total_unvalidated": len(live),
        "total_default": by_default,
        "total_confirmed": len(backed) - by_default,
        "total_pages": len(nodes),
        "pages": [{"title": n.get("title"), "slug": n.get("slug"),
                   "leaned_on_by": len(n.get("inbound_links") or []),
                   "visibility": n.get("visibility", "private")}
                  for n in ranked[:limit] if (n.get("inbound_links") or [])],
    }


def _default_note(slug):
    """True when the page's details say `validation_note: default`: backed by default, not read through."""
    try:
        head = (ROOT_P / "wiki" / f"{slug}.md").read_text(encoding="utf-8", errors="ignore")[:4000]
    except (OSError, TypeError):
        return False
    return bool(re.search(r"^validation_note:[ \t]*default\b", head.split("\n---", 1)[0], re.M))


def held_here():
    """Files in this wiki that the shared layer will never correct again.

    A held file is one somebody adapted locally. The sync is right to refuse to overwrite it
    and was silent about the consequence: it is exempt from every later fix, and in a checkout
    it looks identical to a current one. On 2026-09-15 a correction reached ten wikis and not
    the eleventh for exactly that reason, and only a hand check across every repository found
    it.

    Computed from this repository alone, with no source checkout and no network: the travelling
    manifest `design/shared-layer.json` says what is meant to be shared, and
    `design/.sync-state.json` records the digest of what this wiki last accepted. A path with
    a base whose file no longer matches it was changed here. A path with NO base was never
    written at all, which is the older and quieter case, and the one that caused the miss.
    """
    root = ROOT_P
    try:
        man = json.loads((root / "design" / "shared-layer.json").read_text(encoding="utf-8"))
        shared = man.get("shared") or []
    except Exception:                                  # noqa: BLE001
        return {"available": False, "files": [], "is_source": False}
    # The SOURCE wiki emits the shared layer and never accepts from it, so it records no base
    # for anything and every file would read as held. Nothing here is held; the question does
    # not apply. The first version of this reported all 94 shared files as held in the source,
    # which is the loudest possible way for a staleness report to be useless.
    if man.get("source") and man["source"] == root.name:
        return {"available": True, "files": [], "is_source": True,
                "shared_total": len(shared)}
    try:
        base = json.loads(
            (root / "design" / ".sync-state.json").read_text(encoding="utf-8")).get("written", {})
    except Exception:                                  # noqa: BLE001
        base = {}
    try:
        adapted = json.loads(
            (root / "design" / ".sync-state.json").read_text(encoding="utf-8")).get("adapted") or {}
    except Exception:                                  # noqa: BLE001
        adapted = {}
    out = []
    for rel in sorted(shared):
        f = root / rel
        if not f.exists():
            continue
        recorded = base.get(rel)
        # A file that differs ON PURPOSE is not the same finding as one somebody edited and
        # forgot, and reporting them identically is how this list starts getting skipped. The
        # commons ONBOARDING.md is written for a contributor joining a shared corpus rather
        # than an owner starting a personal one, and calling that "never accepted" was crying
        # wolf about a file somebody maintains by hand.
        if rel in adapted:
            out.append({"path": rel, "deliberate": True,
                        "why": f"adapted here on purpose — {adapted[rel].get('why', 'no reason recorded')}",
                        "reviewed_at": adapted[rel].get("reviewed_at")})
        elif recorded is None:
            out.append({"path": rel, "why": "never accepted from the shared layer"})
        elif hashlib.sha256(f.read_bytes()).hexdigest() != recorded:
            out.append({"path": rel, "why": "changed here since it was last accepted"})
    return {"available": True, "files": out, "is_source": False,
            "shared_total": len(shared)}


def customisations_asked():
    """Customisations asked for in d.INO Home and not set up yet: their names, from design/customisations.json.

    d.INO Home's "Use this in my wiki" only records the request; Claude sets it up from the
    entry's own `setup` line. Without this line a request sat in the file and nothing ever mentioned it (26 Oct 2026)."""
    try:
        doc = json.loads((ROOT_P / "design" / "customisations.json").read_text(encoding="utf-8"))
        return [w.get("name") or w.get("id") for w in doc.get("wanted") or [] if w.get("state") == "wanted"]
    except (OSError, ValueError, AttributeError):
        return []


def known_problems(oldest=5):
    """The oldest entries on the checks' registers of known problems, and the totals over time (debt_registers.py).

    Added 6 December 2026, at Gurden's request. The registers say they "must only ever shrink", and nothing ever
    asked a person to shrink them: indy listed the same 30 missing sources from 12 October to 6 December. None when
    the tool is missing or fails, so an old wiki without it shows nothing rather than a wrong count."""
    try:
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import debt_registers
        return debt_registers.gather(ROOT_P, oldest=oldest)
    except Exception:  # noqa: BLE001 - a report section must never stop the whole list
        return None


def team_cards_held():
    """Team contact cards whose holder no longer has access: {"checked": bool, "titles": [...]}.

    None unless this wiki has team contacts on, so every other wiki's list is unchanged. The login list is the file
    named by TEAM_LOGINS_FILE (one GitHub login per line, written by the workflow); without it, "not checked"."""
    try:
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import crm
        team = crm.is_team(ROOT_P)
    except Exception:  # noqa: BLE001 - an old wiki without crm.py shows nothing
        return None
    if not team:
        return None
    try:
        path = os.environ.get("TEAM_LOGINS_FILE")
        gone = crm.orphaned(crm.cards(ROOT_P), crm.read_logins(path) if path else None)
    except Exception:  # noqa: BLE001 - in a team wiki a failure must say so, never look like "all fine"
        return {"checked": False, "titles": []}
    if gone is None:
        return {"checked": False, "titles": []}
    return {"checked": True, "titles": [c["title"] for c in gone], "lines": [crm.holder_line(c) for c in gone]}


def gather(slug):
    props = open_proposals(slug)
    m = {"repo": slug, "proposals": props, "never_proposed": [],
         "waited_long": waited_long(props), "save_first": save_first_on(),
         "known_problems": known_problems(),
         "decided": [], "unavailable": None, "stand_behind": nothing_stands_behind(),
         "held": held_here(), "customise": customisations_asked(),
         "suggestions": marked_suggestions(),
         "gone": contributed_but_gone(),
         "up": could_go_up()}
    team = team_cards_held()
    if team is not None:
        m["team"] = team
    try:
        found = never_proposed(slug)
    except Unavailable as exc:
        m["unavailable"] = str(exc)
        return m
    decided = decisions()
    for r in found:
        d = decided.get(r["branch"])
        if d:
            m["decided"].append({**r, "decision": d})
        else:
            m["never_proposed"].append(r)
    return m


#: A suggested change, as .claude/rules/plain-register.md writes it: kept beside the current wording until a person adopts it.
SUGGESTION = re.compile(r"^\s*>\s*\*\*\[PROVISIONAL / proposed\]\*\*\s*(.+?)\s*$", re.M)


def marked_suggestions():
    """Pages carrying suggested changes that wait for a person, one row per page, oldest first.

    Added 3 December 2026. That day Claude left six suggestions for Indy on pages that rest on the Axioms Register,
    and the note sent to him said "ask what is waiting". This list did not include them, so the one place a person
    is told to look would have shown nothing. A suggestion nobody is shown is never adopted and never dropped."""
    rows = []
    for f in sorted((ROOT_P / "wiki").rglob("*.md")):
        try:
            text = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        found = SUGGESTION.findall(text)
        if not found:
            continue
        fm = text.split("---")[1] if text.startswith("---") else ""
        title = (re.search(r"^title:\s*\"?(.+?)\"?\s*$", fm, re.M) or [None, f.stem])[1]
        vis = (re.search(r"^visibility:\s*(\w+)", fm, re.M) or [None, "private"])[1]
        parts = [[s.strip() for s in line.split("·")] for line in found]
        dates = sorted(x[-1] for x in parts if re.fullmatch(r"\d{4}-\d{2}-\d{2}", x[-1]))
        rows.append({"page": str(title), "path": str(f.relative_to(ROOT_P)), "visibility": vis,
                     "count": len(found), "ids": [x[0] for x in parts],
                     "since": dates[0] if dates else "?",
                     "contacts": f.relative_to(ROOT_P).parts[:2] == ("wiki", "crm")})
    return sorted(rows, key=lambda r: (r["since"], r["page"]))


def _lines_total(rows):
    """Lines not in the wiki across `rows`, or None if any row could not be measured."""
    vals = [r.get("unlanded_lines") for r in rows]
    return None if any(v is None for v in vals) else sum(vals)


def _held_in(rows):
    """What a set of pieces holds, as sentences both renderers share.

    The page count stays, and is never again allowed to stand alone: on 2026-09-23 "0 page(s)
    exist there and nowhere else" sat over 289 lines the wiki did not have, and read as nothing.
    Counts only — no path, so nothing here needs the private-title guard.
    """
    pages = sum(r.get("new_pages", 0) for r in rows)
    lines = _lines_total(rows)
    if lines is None:
        return ["How much of it is not in the wiki yet could not be measured.",
                f"{pages} page(s) exist there and nowhere else."]
    if lines == 0 and pages:
        # A new page of nothing but short lines counts no lines and still exists nowhere else.
        return ["No line long enough to count is missing from the wiki,",
                f"but {pages} page(s) exist there and nowhere else. Look before setting them aside."]
    if lines == 0:
        return ["Every line in them is already in the wiki (log entries and very short "
                "lines aside), so setting them aside loses nothing."]
    files = sum(r.get("unlanded_files") or 0 for r in rows)
    out = [f"{lines} line(s) in them are not in the wiki yet, across {files} file(s)."]
    out.append(f"{pages} page(s) exist there and nowhere else." if pages else
               "No new wiki page among them, which is why counting new pages alone read as nothing.")
    return out


def _what(p):
    """One piece of work's contents, in words."""
    pages = f"{p['new_pages']} new page(s)" if p.get("new_pages") else ""
    n = p.get("unlanded_lines")
    if n is None:
        return ", ".join(s for s in (pages, "not measured") if s)
    if n == 0:
        return (pages + ", but " if pages else "") + "every line already in the wiki"
    return ", ".join(s for s in (f"{n} line(s) not in the wiki, {p['unlanded_files']} file(s)",
                                 pages) if s)


def _summary(rows):
    """A group's contents in one clause, for the already-decided lines."""
    pages = sum(r.get("new_pages", 0) for r in rows)
    lines = _lines_total(rows)
    if lines is None:
        return f"{pages} new page(s), not measured"
    return f"{lines} line(s) not in the wiki, {pages} new page(s)"


def render(m) -> str:
    out = [f"What's waiting for you — {m['repo']}", ""]
    props, never = m["proposals"], m["never_proposed"]

    if props:
        out.append(f"  {len(props)} change(s) proposed, waiting for you to say yes")
        for p in props:
            out.append(f"     {p['title'][:66]}")
            out.append(f"       {p['state']} · since {p['since']} · {p['url']}")
        if _waited_line(m):
            out.append(f"     {_waited_line(m)}")
        out.append("")

    if never:
        out.append(f"  {len(never)} piece(s) of work that were never proposed")
        out += [f"     {s}" for s in _held_in(never)]
        out.append("     Written, saved, and never put forward, so nothing has ever asked")
        out.append("     you about them. Open a link to see the change and propose it.")
        for p in never[:12]:
            out.append(f"     {p['when']}  {_what(p):<44} {p['url']}")
        if len(never) > 12:
            out.append(f"     … and {len(never) - 12} more")
        out.append("")


    dec = m.get("decided") or []
    if dec:
        by_page = {}
        for d in dec:
            by_page.setdefault((d["decision"]["page"], d["decision"]["when"],
                                d["decision"]["by_a_person"]), []).append(d)
        out.append(f"  {len(dec)} piece(s) already decided about — not listed above")
        for (page, when, person), items in by_page.items():
            out.append(f"     {len(items)} of them ({_summary(items)}), by \"{page[:48]}\" ({when})")
            if not person:
                out.append("       NOBODY HAS STOOD BEHIND THAT DECISION — it is recorded at")
                out.append("       machine validation, so it is a proposal that has been")
                out.append("       treated as settled. A person can confirm it or reopen it.")
        out.append("")

    sb = m.get("stand_behind") or {}
    if sb.get("pages"):
        out.append(f"  {sb['total_unvalidated']} page(s) nobody has stood behind, of "
                   f"{sb['total_pages']}")
        if "total_default" in sb:
            out.append(f"     {sb['total_default']} carry their author by default, not read through yet; "
                       f"{sb['total_confirmed']} a person has confirmed.")
        out.append("     Confirming one takes three lines and only a person can do it.")
        for r in sb["pages"]:
            out.append(f"     {r['leaned_on_by']:3d} other page(s) lean on: {str(r['title'])[:58]}")
        out.append("")

    h = m.get("held") or {}
    if h.get("files"):
        accidental = [r for r in h["files"] if not r.get("deliberate")]
        out.append(f"  {len(h['files'])} shared file(s) this wiki will never be sent "
                   f"corrections for ({len(accidental)} not declared deliberate)")
        for r in h["files"][:5]:
            out.append(f"     {r['path']}  ({r['why']})")
        out.append("")

    if m.get("customise"):
        out.append(f"  {len(m['customise'])} customisation(s) asked for in d.INO Home, not set up yet: "
                   + ", ".join(m["customise"]))
        out.append("     Say \"set up my customisations\" and Claude sets each one up from its entry there, with this wiki's own content.")
        out.append("")

    sg = m.get("suggestions") or []
    if sg:
        out.append(f"  {sum(r['count'] for r in sg)} suggested change(s) waiting on {len(sg)} page(s)")
        out.append("     Each sits beside the wording it would replace. Only a person adopts or drops one.")
        for r in sg:
            out.append(f"     since {r['since']}  {r['count']:2d}  {r['page'][:60]}  ({', '.join(r['ids'][:6])}{', …' if len(r['ids']) > 6 else ''})")
        out.append("     Say \"show me the suggested changes on <page>\" to go through them.")
        out.append("")

    kp = m.get("known_problems") or {}
    if kp.get("oldest"):
        was = (f", {kp['weeks_ago']} {kp['weeks']} weeks ago" if kp.get("weeks_ago") is not None else "")
        out.append(f"  {kp['open']} known problem(s) to decide{was}; the {len(kp['oldest'])} oldest:")
        for c in kp["oldest"]:
            since = f"before {c['since']}" if c.get("before") else c.get("since") or "?"
            out.append(f"     {since:<18} {c['what']}: {c['entry'][:60]}")
        out.append("     Say \"go through the known problems\" and Claude takes them one at a time.")
        out.append("")

    u = m.get("up") or {}
    if u.get("available") is False:
        out.append(f"  What could go to the commons was not worked out: {u.get('why')}")
        out.append("")
    for t in (u.get("targets") or []):
        if t["overlap_unknown"]:
            out.append(f"  {t['commons']}: {t['eligible']} page(s) eligible here; whether it "
                       f"already holds them could not be checked")
            out.append("")
        elif t["eligible"]:
            out.append(f"  {t['eligible']} of {t['pages_here']} page(s) here could go to "
                       f"{t['commons']} and have not")
            for c in t["top"]:
                out.append(f"     {c['inbound']:3d} inbound  {c['slug']}  [{c['visibility']}]")
            out.append("     Naming them is all this does. Sharing one is a person's decision.")
            out.append("")

    g = m.get("gone") or {}
    if g.get("available") is False:
        out.append("  Contributed pages could not be checked: no commons cut in this checkout.")
        out.append("     Run tools/sync_commons.py, or set COMMONS_READ_TOKEN in CI.")
        out.append("")
    if g.get("rows"):
        out.append(f"  {len(g['rows'])} page(s) the commons says came from here no longer exist here")
        for r in g["rows"][:5]:
            out.append(f"     {r['commons']}: wiki/{r['slug']}.md")
        out.append("     Renamed or removed since contributing. The copy up there is fine;")
        out.append("     what is broken is its pointer home.")
        out.append("")

    tm = m.get("team")
    if tm and not tm["checked"]:
        out.append("  Could not check who holds the team's contact cards.")
        out.append("")
    elif tm and tm["titles"]:
        out.append(f"  {len(tm['titles'])} team contact card(s) need a holder")
        for t in tm["lines"][:10]:
            out.append(f"     {t}")
        out.append("")

    if m.get("unavailable"):
        out.append(f"  !! {m['unavailable']}")
        out.append("     So the list of work nobody put forward is NOT shown. It would have")
        out.append("     counted every piece of work, including everything already settled.")
        out.append("")
    elif not props and not never and not (m.get("known_problems") or {}).get("oldest") and not m.get("team"):
        out.append("  Nothing is waiting. Everything written has been proposed and settled.")
        out.append("")

    out.append("  This list never acts for you. Old work is not automatically wanted work,")
    out.append("  and deciding that is the part a person does.")
    return "\n".join(out)


def markdown(m, public_safe: bool = False) -> str:
    """The same list as a GitHub Issue body — the surface a non-coder actually uses.

    `public_safe` withholds the TITLE of any decision page that is not `visibility: public`.
    The body is the same either way; only the name of the page is dropped.

    Added 2026-09-15, the day this shipped to eleven repositories, one of which
    (llm-wiki-template) is public. The decision page in this wiki is `private`, and its title
    was going straight into an issue body with nothing in the path asking what tier it was.
    In a private repository an issue is inside the same boundary as the pages, so the title
    is shown; in a public one it is not, and the workflow decides which by asking GitHub
    rather than by assuming.
    """
    props, never = m["proposals"], m["never_proposed"]
    out = ["*Everything below needs a person. Nothing here happens on its own.*", ""]

    if props:
        out += [f"## {len(props)} change(s) proposed, waiting for you", ""]
        for p in props:
            out.append(f"- **[{p['title']}]({p['url']})** — {p['state']}, since {p['since']}")
        if _waited_line(m):
            out += ["", _waited_line(m)]
        out.append("")

    if never:
        held = _held_in(never)
        out += [f"## {len(never)} piece(s) of work nobody ever put forward", "",
                f"**{held[0]}** " + " ".join(held[1:] + [
                    "They were written and saved, and then nothing ever asked you about them "
                    "— so nothing has been wrong, and nothing has been visible either."]), "",
                "Open one to see exactly what it would add. The green button on that page "
                "proposes it; you can also just close the tab and nothing happens.", "",
                "| written | what's in it | open it |", "|---|---|---|"]
        for p in never:
            out.append(f"| {p['when']} | {_what(p)} | [look]({p['url']}) |")
        out.append("")


    dec = m.get("decided") or []
    if dec:
        by_page = {}
        for d in dec:
            by_page.setdefault((d["decision"]["page"], d["decision"]["when"],
                                d["decision"]["by_a_person"],
                                d["decision"].get("visibility", "private")), []).append(d)
        out += ["## Already decided about", "",
                "Listed here rather than above, so this page does not keep asking you the "
                "same closed question every week.", ""]
        for (page, when, person, vis), items in by_page.items():
            named = page if (vis == "public" or not public_safe) else "a page in this wiki"
            out.append(f"- **{len(items)} piece(s)**, {_summary(items)} — decided by "
                       f"*{named}* ({when})")
            if not person:
                out.append("  - **Nobody has stood behind that decision.** It is recorded at "
                           "`validation: machine` — a proposal that has been treated as "
                           "settled. A person can confirm it, or reopen it.")
        out.append("")

    sb = m.get("stand_behind") or {}
    # Same boundary as the decision titles above: in a public repository the sample may name
    # only pages that are themselves public. Without this the feature added on 2026-09-16
    # would have published private page titles into llm-wiki-template's issue, which is the
    # exact hole closed the day before for the decision page.
    rows = [r for r in sb.get("pages", [])
            if not public_safe or r.get("visibility") == "public"]
    if rows:
        out += [f"## {sb['total_unvalidated']} page(s) nobody has stood behind", "",
                *([f"Of the {sb['total_pages']} pages, {sb['total_default']} carry their author by default "
                   f"and are not read through yet, and {sb['total_confirmed']} a person has confirmed.", ""]
                  if "total_default" in sb else []),
                "Nothing here is broken. These are pages the rest of the wiki leans on that "
                "**no person has confirmed**, so the system records them as written by a "
                "machine and believed by nobody.", "",
                "Confirming one is three lines at the top of the page, and it is one of the "
                "few things a model may never do for you. Open a page, use the pencil icon, "
                "and add:", "",
                "```yaml", "validation: self", "validated_by: [Your Name]",
                f"validated_at: {dt.date.today().isoformat()}", "```", "",
                "The date is the one people leave out, and without it the confirmation is "
                "invisible to every read-out.", "",
                "| how many pages lean on it | page |", "|---|---|"]
        for r in rows:
            out.append(f"| {r['leaned_on_by']} | {r['title']} |")
        out += ["", "Three, not a list of hundreds, because a list of hundreds is one nobody "
                    "starts.", ""]

    h = m.get("held") or {}
    if h.get("files"):
        out += [f"## {len(h['files'])} file(s) here will not receive shared corrections", "",
                "These files are part of the shared layer that keeps every wiki's tooling and "
                "guides the same, and this wiki's copies differ. The consequence is the part "
                "worth knowing: a fix made elsewhere will not reach them, and a stale copy "
                "looks exactly like a current one.", "",
                "A row marked **on purpose** is a deliberate adaptation somebody reviewed and "
                "recorded, and needs nothing from you. The others are files that differ for "
                "reasons nobody wrote down, which is the only part of this list worth "
                "reading twice.", "",
                "| file | why |", "|---|---|"]
        for r in h["files"][:10]:
            mark = " **on purpose**" if r.get("deliberate") else ""
            out.append(f"| `{r['path']}`{mark} | {r['why']} |")
        if len(h["files"]) > 10:
            out.append(f"| … and {len(h['files']) - 10} more | |")
        out.append("")

    sg = m.get("suggestions") or []
    if sg:
        out += [f"## {sum(r['count'] for r in sg)} suggested change(s) wait for a person", "",
                "Each sits on its page beside the wording it would replace. Only a person adopts or drops one.", "",
                "| since | how many | page |", "|---|---|---|"]
        for r in sg:
            # A contacts page is never named outside the wiki, and a public repository sees only public titles.
            name = ("a contacts page" if r.get("contacts")
                    else r["page"] if not public_safe or r.get("visibility") == "public"
                    else f"an {r.get('visibility')} page" if str(r.get("visibility"))[:1] in "aeiou"
                    else f"a {r.get('visibility')} page")
            out.append(f"| {r['since']} | {r['count']} | {name} |")
        out.append("")

    kp = m.get("known_problems") or {}
    if kp.get("oldest"):
        out += [f"## Known problems to decide: {len(kp['oldest'])} oldest of {kp['open']}", "",
                "The automatic checks let these through on purpose, so an old problem does not block a save. "
                "Each one needs a person to choose what happens. Say \"go through the known problems\" to Claude, "
                "and it takes them one at a time.", ""]
        if public_safe:
            out += ["This wiki is public, so the problems are counted here and not named.", ""]
        else:
            out += ["| listed since | problem | which | choices |", "|---|---|---|---|"]
            for c in kp["oldest"]:
                since = f"before {c['since']}" if c.get("before") else c.get("since") or "unknown"
                which = c["entry"].replace("|", "\\|")
                out.append(f"| {since} | {c['what']} | `{which}` | {'; '.join(c['choices'])} |")
            out.append("")
        was = (str(kp["weeks_ago"]) if kp.get("weeks_ago") is not None else "not enough history yet to compare")
        out += [f"Open now: {kp['open']}. {kp['weeks']} weeks ago: {was}.", ""]

    u = m.get("up") or {}
    if u.get("available") is False:
        out += ["## What could go to the commons was not worked out", "",
                f"**{u.get('why')}** — so this section found nothing because it looked at "
                "nothing, which is not the same as finding nothing to share.", ""]
    for t in (u.get("targets") or []):
        if t["overlap_unknown"]:
            out += [f"## {t['eligible']} page(s) here are eligible for {t['commons']}", "",
                    "Whether it already holds them could not be checked: there is no cached "
                    "export of that commons here. The count is of what is eligible, not of "
                    "what is new, and the difference between those can be almost everything "
                    "or almost nothing depending on how much of this wiki came from there.",
                    ""]
        elif t["eligible"]:
            share = (f"Nearly everything here, which usually means little has ever gone to "
                     f"that commons rather than that there are {t['eligible']} decisions "
                     f"waiting. " if t["pages_here"] and t["eligible"] > t["pages_here"] // 2
                     else "")
            out += [f"## {t['eligible']} of {t['pages_here']} page(s) here could go to "
                    f"{t['commons']}", "",
                    share + "Eligible, and not already held there. The down-flow from a commons runs "
                    "daily; the up-flow has three consent gates and no cadence, so this is "
                    "the only thing that asks. **Naming them is all it does** — sharing one "
                    "is a decision, and `contribute` is still the only path up.", "",
                    "| page | inbound links |", "|---|---|"]
            for c in t["top"]:
                named = (f"`{c['slug']}`" if (c["visibility"] == "public" or not public_safe)
                         else "a page in this wiki")
                out.append(f"| {named} | {c['inbound']} |")
            if t["eligible"] > len(t["top"]):
                out.append(f"| … and {t['eligible'] - len(t['top'])} more | |")
            out.append("")

    g = m.get("gone") or {}
    if g.get("available") is False:
        out += ["## Contributed pages could not be checked", "",
                "This section reports pages a commons holds and says came from here, whose "
                "source has since been renamed or removed. It needs the commons cut, and "
                "there is none in this checkout, so **it found nothing because it looked at "
                "nothing** — which is not the same as finding nothing wrong.", "",
                "Run `python3 tools/sync_commons.py` locally, or set `COMMONS_READ_TOKEN` so "
                "the weekly run can fetch it.", ""]
    if g.get("rows"):
        out += [f"## {len(g['rows'])} contributed page(s) have lost the path home", "",
                "A commons holds these pages and records that they came from this wiki. It "
                "keeps the source's own slug, so the two are joined by path rather than by "
                "any identifier — and that path no longer exists here, because the page was "
                "renamed or removed after it was contributed.", "",
                "Nothing is broken up there: the copy is correct and readable, and "
                "`origin_rev` still pins the commit it came from, so the original is "
                "recoverable. What is lost is the way back. Worth a look only if you want "
                "the commons to point at where the thinking lives now.", "",
                "| commons | path it expects here |", "|---|---|"]
        for r in g["rows"][:10]:
            named = (f"`wiki/{r['slug']}.md`" if (r.get("visibility") == "public" or not public_safe)
                     else "a page contributed from this wiki")
            out.append(f"| {r['commons']} | {named} |")
        if len(g["rows"]) > 10:
            out.append(f"| … and {len(g['rows']) - 10} more | |")
        out.append("")

    tm = m.get("team")
    if tm and not tm["checked"]:
        out += ["## Team contact cards were not checked", "",
                "Could not check who holds the team's contact cards.", ""]
    elif tm and tm["titles"]:
        n = len(tm["titles"])
        card_s, verb = ("team contact card", "needs") if n == 1 else ("team contact cards", "need")
        out += [f"## {n} {card_s} {verb} a holder", ""]
        if public_safe:
            out += [f"{n} {card_s} {verb} a holder. Who takes {'it' if n == 1 else 'them'}?", ""]
        else:
            out += [f"{t}  " for t in tm["lines"]] + [""]

    if m.get("unavailable"):
        out += ["## Part of this list could not be worked out", "",
                f"**{m['unavailable']}**", "",
                "The list of work nobody put forward is deliberately not shown rather than "
                "shown wrong: without that answer it would count everything, including work "
                "that was settled months ago.", ""]
    elif not props and not never and not (m.get("known_problems") or {}).get("oldest") and not m.get("team"):
        out += ["## Nothing is waiting", "",
                "Everything written has been put forward and settled.", ""]

    out += ["---",
            "*Kept up to date by `.github/workflows/waiting.yml`. Old work is not "
            "automatically wanted work, so this list never acts for you.*"]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="What needs a person, in plain language.")
    ap.add_argument("--repo", help="owner/name; default is this checkout's origin")
    ap.add_argument("--json", action="store_true", help="emit the list as JSON")
    ap.add_argument("--markdown", action="store_true",
                    help="emit a GitHub Issue body")
    ap.add_argument("--public-safe", action="store_true",
                    help="withhold the title of any decision page that is not public")
    a = ap.parse_args(argv)
    # Validate at the boundary. An empty or malformed --repo previously fell through to the
    # checkout's own origin and reported on a DIFFERENT repository than the one asked for,
    # which is the worst way to be wrong: confidently, about the wrong thing.
    if a.repo is not None and not re.fullmatch(r"[A-Za-z0-9._-]+/[A-Za-z0-9._-]+", a.repo):
        print(f"--repo must look like owner/name, not {a.repo!r}", file=sys.stderr)
        return 2
    slug = repo_slug(a.repo)
    if not slug:
        print("could not work out which repository this is — pass --repo owner/name",
              file=sys.stderr)
        return 2
    m = gather(slug)
    if a.json:
        print(json.dumps(m, indent=2))
    elif a.markdown:
        print(markdown(m, public_safe=a.public_safe))
    else:
        print(render(m))
    return 0


if __name__ == "__main__":
    sys.exit(main())
