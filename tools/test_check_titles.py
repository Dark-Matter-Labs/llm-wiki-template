#!/usr/bin/env python3
"""test_check_titles.py — the titles check finds narrative, question, full-stop and capitals breaches."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check_titles as T  # noqa: E402

FAILS = []


def case(name, cond):
    print(("ok    " if cond else "FAIL  ") + name)
    if not cond:
        FAILS.append(name)


page = """---
title: "How it works"
---

# Model method

## How the model works

```
# What this code does
```

## Is the approach right?

### Version log.

## SOURCES
"""
found = {t: why for _, _, t, why in T.breaches(page, md=True)}
case("a wiki page's frontmatter title is not read as a heading", "How it works" not in found)
case("a literal heading passes", "Model method" not in found)
case("a narrative heading is caught", "narrative" in found.get("How the model works", ""))
case("a heading inside code is ignored", "What this code does" not in found)
case("a question heading is caught", "question mark" in found.get("Is the approach right?", ""))
case("a full stop on a heading is caught", "full stop" in found.get("Version log.", ""))
case("a heading in capitals is caught", "capitals" in found.get("SOURCES", ""))

html = '<h2>What it is not yet</h2><button>OPEN</button><summary>Confidence rules</summary>'
found = {t: why for _, _, t, why in T.breaches(html)}
case("an HTML narrative heading is caught", "What it is not yet" in found)
case("a button may be in capitals", "OPEN" not in found)
case("a literal toggle passes", "Confidence rules" not in found)
case("a line number points at the heading", T.breaches(page, md=True)[0][0] == 7)

sys.exit(1 if FAILS else 0)
