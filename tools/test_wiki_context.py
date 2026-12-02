#!/usr/bin/env python3
"""
test_wiki_context.py — the properties that keep a generated block honest.

The block exists because hand-copied guidance went stale in nine repos at once. So the properties
that matter are: it must say something DIFFERENT in a spoke and in a top commons (a commons has no
up-flow, and telling it to contribute would be telling it to do something impossible); it must
adapt to a corpus with enormous sources; it must never touch a line outside its own markers; and
--check must actually fail when the block drifts, because a generated block nobody checks is just a
hand-written one with extra steps.

  python3 tools/test_wiki_context.py
"""

import json
import os
import pathlib
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wiki_context as wc      # noqa: E402

FAILED = []


def check(label, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}" + (f"  — {detail}" if not cond and detail else ""))
    if not cond:
        FAILED.append(label)


def repo(tmp, fed, pages=3, sources=(), claude="# CLAUDE.md\n\nOpening prose.\n\n## Rules\n\nBe good.\n"):
    root = pathlib.Path(tmp)
    (root / "design").mkdir(parents=True, exist_ok=True)
    (root / "design" / "federation.json").write_text(json.dumps(fed), encoding="utf-8")
    (root / "wiki").mkdir(exist_ok=True)
    for i in range(pages):
        (root / "wiki" / f"p{i}.md").write_text("x", encoding="utf-8")
    (root / "raw").mkdir(exist_ok=True)
    for i, size in enumerate(sources):
        (root / "raw" / f"s{i}.md").write_text("x" * size, encoding="utf-8")
    (root / "CLAUDE.md").write_text(claude, encoding="utf-8")
    # Every wiki is a git repo, and the block counts what git TRACKS -- so a fixture that is not
    # a repo would test a state that cannot occur and would hide the CI-reproducibility property.
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    wc.ROOT = root
    return root


def main():
    print("wiki_context — generated, adapted, and checked\n")

    with tempfile.TemporaryDirectory() as t:
        repo(t, {"name": "michelle-llm-wiki", "role": "spoke",
                 "contributes_to": ["learning-system-wiki"]})
        b = wc.render()
        check("a spoke is told which commons it is connected to",
              "learning-system-wiki" in b and "connected to" in b)
        check("and told the connection runs both ways",
              "**Up:**" in b and "**Down:**" in b)
        check("and told what to do when the down-flow cache is empty",
              "sync_commons.py" in b, "a fresh checkout has none, which reads as broken")
        check("and told that what comes down is not merged", "not merged" in b.lower())

    with tempfile.TemporaryDirectory() as t:
        repo(t, {"name": "xco-team-wiki", "role": "commons", "contributes_to": []})
        b = wc.render()
        check("a TOP COMMONS is told nothing sits above it, not told to contribute",
              "Nothing sits above" in b and "**Up:**" not in b,
              "telling a top commons to contribute is telling it to do the impossible")
        check("and told that is correct rather than broken", "correct rather than broken" in b)

    with tempfile.TemporaryDirectory() as t:   # added 2026-11-06: reads_from was ignored here
        repo(t, {"name": "xco-team-wiki", "role": "commons", "contributes_to": [],
                 "reads_from": ["ocean-studio-wiki", "rz-commons"]})
        b = wc.render()
        check("a top commons that reads other wikis is told which, and how they arrive",
              "Nothing sits above" in b and "**Down:**" in b and "`rz-commons`" in b, b[:600])

    with tempfile.TemporaryDirectory() as t:
        repo(t, {"name": "s", "role": "spoke", "contributes_to": ["risk-lab-wiki"],
                 "reads_from": ["xco-team-wiki", "risk-lab-wiki"]})
        b = wc.render()
        check("a spoke that reads more than it sends to is not told it runs both ways",
              "both directions" not in b and "sends pages up to `risk-lab-wiki`" in b
              and "cloned from `xco-team-wiki` and `risk-lab-wiki`" in b, b[:800])

    with tempfile.TemporaryDirectory() as t:
        repo(t, {"name": "w", "role": "spoke", "contributes_to": ["c"]},
             sources=(50_000, 60_000, 1_000))
        b = wc.render()
        check("a corpus with huge sources gets the large-source discipline",
              "2 of those sources are over 40KB" in b and "do not read a large source" in b)
        check("and an ingest is told to take them in passes", "in passes" in b)

    with tempfile.TemporaryDirectory() as t:
        repo(t, {"name": "w", "role": "spoke", "contributes_to": ["c"]}, sources=(1_000, 2_000))
        b = wc.render()
        check("a corpus of small sources is told to read them whole",
              "read them whole" in b and "do not read a large source" not in b)

    with tempfile.TemporaryDirectory() as t:
        repo(t, {"name": "w", "role": "spoke", "contributes_to": ["c"]})
        b = wc.render()   # every wiki, whatever its shape, carries the retrieval discipline
        check("every wiki gets the same retrieval order",
              "search.py" in b and "Never load pages in order to decide which pages to load" in b)
        check("and is told to build the graph export when it is missing",
              "tools/export.py" in b, "it is gitignored, so a fresh checkout has no graph hop")

    with tempfile.TemporaryDirectory() as t:
        root = repo(t, {"name": "w", "role": "spoke", "contributes_to": ["c"]})
        check("not live: the block says CI checks it is current", "CI checks it is current" in wc.render())
        (root / "design" / "bookkeeping.json").write_text("{}", encoding="utf-8")
        b = wc.render()
        check("live: the block says it is rebuilt after each save (case-insensitive)",
              "rebuilt after each save" in b.lower() and "CI checks it is current" not in b)

    with tempfile.TemporaryDirectory() as t:
        root = repo(t, {"name": "w", "role": "spoke", "contributes_to": ["c"]})
        before = (root / "CLAUDE.md").read_text()
        wc.main([])
        check("not live: a plain run writes the block", (root / "CLAUDE.md").read_text() != before)
        (root / "CLAUDE.md").write_text(before, encoding="utf-8")
        (root / "design" / "bookkeeping.json").write_text("{}", encoding="utf-8")
        wc.main([])
        check("live: a plain run writes nothing", (root / "CLAUDE.md").read_text() == before)
        check("live: --rebuild writes", wc.main(["--rebuild"]) == 0 and (root / "CLAUDE.md").read_text() != before)
        check("live line has no semicolon", ";" not in wc.render().split("\n")[3], wc.render().split("\n")[3])

    with tempfile.TemporaryDirectory() as t:
        root = repo(t, {"name": "w", "role": "spoke", "contributes_to": ["c"]})
        before = (root / "CLAUDE.md").read_text()
        check("--check fails when the block is absent", wc.main(["--check"]) == 1)
        check("and --check changes nothing", (root / "CLAUDE.md").read_text() == before)

        wc.main([])
        text = (root / "CLAUDE.md").read_text()
        check("the block is inserted before the first section, not at the end",
              text.index(wc.START) < text.index("## Rules"))
        check("hand-written prose outside the markers survives",
              "Opening prose." in text and "Be good." in text)
        check("--check passes once generated", wc.main(["--check"]) == 0)

        # Drift: someone edits the generated block by hand.
        (root / "CLAUDE.md").write_text(text.replace("search.py", "grep"), encoding="utf-8")
        check("--check fails when the block has been hand-edited", wc.main(["--check"]) == 1)

        # Drift: the federation changes underneath it.
        wc.main([])
        (root / "design" / "federation.json").write_text(
            json.dumps({"name": "w", "role": "spoke", "contributes_to": ["c", "xco-team-wiki"]}),
            encoding="utf-8")
        check("--check fails when federation.json changes and the block does not",
              wc.main(["--check"]) == 1, "this is the drift the tool exists to catch")
        wc.main([])
        check("regenerating picks up the new commons",
              "xco-team-wiki" in (root / "CLAUDE.md").read_text())

    with tempfile.TemporaryDirectory() as t:
        # THE CI PROPERTY: a runner sees only what git tracks. If the block counted the working
        # directory, every wiki whose .gitignore excludes binary sources would generate a block
        # locally that can never match in CI -- which is exactly how this shipped red the first time.
        root = repo(t, {"name": "w", "role": "spoke", "contributes_to": ["c"]}, sources=(1_000,))
        (root / ".gitignore").write_text("raw/*.pdf\n", encoding="utf-8")
        (root / "raw" / "huge.pdf").write_bytes(b"x" * 90_000)     # ignored: must not be counted
        subprocess.run(["git", "add", "-A"], cwd=root, check=True)
        b = wc.render()
        check("gitignored sources are invisible to the block, so CI and local agree",
              "fewer than 25 source files" in b and "over 40KB" not in b,
              "a 90KB ignored PDF must not appear")

    with tempfile.TemporaryDirectory() as t:
        # THE SAME PROPERTY, IN THE SHAPE THAT BROKE IT on 2026-09-24. Several wikis ignore
        # raw/*.md and un-ignore sources one by one, and an ingest writes files it has not yet
        # staged. The block must describe what a clean checkout will hold once this work is
        # committed: ignored files never, new-but-unstaged files always. Counting only the index
        # missed the second; counting the working directory counted the first.
        root = repo(t, {"name": "w", "role": "spoke", "contributes_to": ["c"]})
        (root / ".gitignore").write_text("raw/*.md\n!raw/kept.md\nwiki/scratch/\n",
                                         encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=root, check=True)
        (root / "raw" / "private-notes.md").write_text("x" * 90_000, encoding="utf-8")  # ignored
        (root / "raw" / "kept.md").write_text("x" * 60_000, encoding="utf-8")    # un-ignored, unstaged
        (root / "wiki" / "scratch").mkdir()
        for i in range(40):                                                      # ignored pages
            (root / "wiki" / "scratch" / f"d{i}.md").write_text("x", encoding="utf-8")
        b = wc.render()
        check("an ignored raw file is not counted, even when it is large",
              "1 of those sources are over 40KB" in b,
              "the 90KB ignored file must not appear beside the 60KB kept one")
        check("a new source not yet staged IS counted, as CI will count it once committed",
              "over 40KB" in b, "the un-ignored 60KB file was missed")
        check("pages under an ignored directory are not counted",
              "fewer than 25 pages" in b, "forty ignored drafts must not inflate the page count")
        wc.main([])
        subprocess.run(["git", "add", "-A"], cwd=root, check=True)
        subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "x"],
                       cwd=root, check=True)
        clean = pathlib.Path(t) / "clean"
        subprocess.run(["git", "clone", "-q", str(root), str(clean)], check=True)
        wc.ROOT = clean
        check("a fresh clone -- what CI sees -- agrees with the local run",
              wc.main(["--check"]) == 0)

    with tempfile.TemporaryDirectory() as t:
        root = repo(t, {"name": "w", "role": "spoke", "contributes_to": ["c"]})
        wc.main([]); once = (root / "CLAUDE.md").read_text()
        wc.main([]); twice = (root / "CLAUDE.md").read_text()
        check("running it twice changes nothing the second time", once == twice)

    with tempfile.TemporaryDirectory() as t:
        root = pathlib.Path(t); wc.ROOT = root
        (root / "design").mkdir()
        check("a repo with no CLAUDE.md is left alone rather than given one", wc.main([]) == 0)

    # ── the banding, which exists to stop the gate failing on every ingest ──────────────
    check("a small corpus reports no figure — the guidance is the same at 2 pages as at 18",
          wc.count(18, "page") == "fewer than 25 pages"
          and wc.count(2, "page") == "fewer than 25 pages")
    check("an empty wiki says so, because that is a real state",
          wc.count(0, "page") == "no pages yet")
    check("a large corpus is reported as a magnitude, and says so",
          wc.count(795, "page") == "about 800 pages")
    check("halves round UP, so 25 does not read as 20",
          wc.count(25, "page") == "about 30 pages",
          f"got {wc.count(25, 'page')}")
    check("the band is stable across the churn of ordinary work",
          {wc.band(n)[0] for n in range(790, 811)} == {800},
          "twenty pages either side of 800 must not move it")

    # A two-page wiki is where the gate bit hardest: every one of its first ingests moved
    # the figure. Oliver's and Prateek's are both in exactly this state.
    with tempfile.TemporaryDirectory() as t:
        root = repo(t, {"name": "w", "role": "spoke", "contributes_to": ["c"]}, pages=2)
        wc.main([])
        for i in range(2, 8):
            (root / "wiki" / f"p{i}.md").write_text("x", encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=root, check=True)
        check("a brand-new wiki's first ingests do not trip the gate",
              wc.main(["--check"]) == 0)

    with tempfile.TemporaryDirectory() as t:
        root = repo(t, {"name": "w", "role": "spoke", "contributes_to": ["c"]}, pages=300)
        wc.main([])
        before = (root / "CLAUDE.md").read_text()
        # THE PROPERTY THIS FIX EXISTS FOR. Adding a page used to make --check exit 1, so
        # every pull request that ingested anything failed a gate nobody had touched.
        for i in range(300, 305):
            (root / "wiki" / f"p{i}.md").write_text("x", encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=root, check=True)
        check("adding five pages does NOT make the block stale", wc.main(["--check"]) == 0)
        check("...and the block was not silently rewritten either",
              (root / "CLAUDE.md").read_text() == before)

        # And the other half: it must still catch a corpus that has genuinely changed size,
        # or the figure rots into a lie that nothing can ever surface.
        for i in range(305, 400):
            (root / "wiki" / f"p{i}.md").write_text("x", encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=root, check=True)
        check("but a corpus a third larger DOES make it stale", wc.main(["--check"]) == 1)

    # THE PHONE'S PROPOSAL, as it failed on gurden-llm-wiki #143 and #144 (2026-11-02): one
    # transcript added to raw/, nothing else touched, and no way to run this tool.
    with tempfile.TemporaryDirectory() as t:
        root = repo(t, {"name": "w", "role": "spoke", "contributes_to": ["c"]},
                    sources=(50_000, 60_000) + (1_000,) * 6)
        wc.main([])
        before = (root / "CLAUDE.md").read_text()
        check("the fixture starts where gurden's wiki was", "(about 25% of them)" in before)
        tdir = root / "raw" / "transcripts"
        tdir.mkdir()
        (tdir / "t0.md").write_text("x" * 2_000, encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=root, check=True)
        check("one small transcript moves the share", "(about 25% of them)" not in wc.render())
        check("...and --check still passes", wc.main(["--check"]) == 0)
        (tdir / "t1.md").write_text("x" * 90_000, encoding="utf-8")
        for i in range(2, 20):
            (tdir / f"t{i}.md").write_text("x", encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=root, check=True)
        check("a long call and crossing 25 sources pass too", wc.main(["--check"]) == 0)
        check("...without rewriting CLAUDE.md", (root / "CLAUDE.md").read_text() == before)
        wc.main([])
        check("and the next run of the tool refreshes the figures",
              "about 30 source files" in (root / "CLAUDE.md").read_text())

    print()
    if FAILED:
        print(f"{len(FAILED)} failed: {', '.join(FAILED)}")
        return 1
    print("all passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
