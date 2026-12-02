#!/usr/bin/env python3
"""test_who_knows.py — what tools/who_knows.py must never get wrong.

  1. Matching ignores case, accents and punctuation, and needs at least three letters.
  2. The answer names the person to ask (display name, else login), never uses pronouns, and
     never lists names when too many match.
  3. An unreadable list is said plainly, and is not the same as "nobody knows them".

  python3 tools/test_who_knows.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import who_knows as w  # noqa: E402

KEMP = {"kind": "contact", "name": "Luke Kemp", "org": "CSER", "ask": "robyn-dm",
        "ask_name": "Robyn", "note": "met at CSER"}


def test_one_match():
    assert w.answer("kemp", [KEMP], []) == "Robyn has a connection to Luke Kemp (met at CSER). Ask Robyn."
    bare = {k: v for k, v in KEMP.items() if k != "ask_name"}
    assert w.answer("kemp", [bare], []) == "robyn-dm has a connection to Luke Kemp (met at CSER). Ask robyn-dm."


def test_two_people_know_same():
    other = {"kind": "contact", "name": "Luke Kemp", "org": "CSER", "ask": "sam-dm", "ask_name": "Sam"}
    out = w.answer("kemp", [other, KEMP], [])
    assert "Ask Robyn." in out and "Ask Sam." in out
    assert out.index("Robyn") < out.index("Sam")


def test_nobody():
    assert w.answer("zzz", [KEMP], []) == (
        "Nobody on the team has shared a connection to zzz. That does not mean nobody knows them.")


def test_nobody_with_unchecked_wikis():
    nobody = "Nobody on the team has shared a connection to zzz. That does not mean nobody knows them."
    assert w.answer("zzz", [KEMP], [], 0) == nobody
    assert w.answer("zzz", [KEMP], [], 1) == nobody + " 1 team wiki could not be checked."
    assert w.answer("zzz", [KEMP], [], 3) == nobody + " 3 team wikis could not be checked."
    # a match is unchanged by skipped wikis
    assert w.answer("kemp", [KEMP], [], 2) == "Robyn has a connection to Luke Kemp (met at CSER). Ask Robyn."


def test_unreachable():
    assert w.answer("kemp", None, []) == (
        "I could not check the team's shared contacts just now, so I can't say whether anyone knows kemp.")


def test_too_short():
    for q in ("a", "", "  ab "):
        assert w.answer(q, [KEMP], []) == "Give at least three letters of a name or organisation."


def test_too_many():
    many = [{"kind": "contact", "name": f"Kemp {i}", "org": "", "ask": "x"} for i in range(6)]
    out = w.answer("kemp", many, [])
    assert out == "More than five shared contacts match kemp. Try a fuller name."
    assert len(w.matches(many, "kemp")) == 6


def test_fold():
    assert w.fold("Søren St. John's") == "soren st johns"
    assert w.fold("Zoë  O'Neil") == "zoe oneil"


def test_org_match_and_no_org():
    acct = {"kind": "account", "name": "Acme Trust", "ask": "a"}
    assert w.matches([acct, KEMP], "cser") == [KEMP]
    assert w.matches([acct], "acme") == [acct]


def test_own_card_first():
    out = w.answer("kemp", [KEMP], [{"title": "Luke Kemp"}])
    assert out.startswith("You already have a card for Luke Kemp.")
    assert out.endswith("Ask Robyn.")
    assert w.answer("kemp", None, [{"title": "Luke Kemp"}]).startswith("You already have a card for Luke Kemp.")


def test_fold_separators():
    assert w.fold("Jean-Luc") == "jean luc"
    assert w.fold("a/b_c \u2013 d") == "a b c d"
    assert w.fold("St. John's") == "st johns"


def test_own_card_with_too_many():
    many = [{"kind": "contact", "name": f"Kemp {i}", "ask": "x"} for i in range(6)]
    assert w.answer("kemp", many, [{"title": "Kemp X"}]) == (
        "You already have a card for Kemp X. More than five shared contacts match kemp. Try a fuller name.")


def _fetch(monkey_run):
    real = w.subprocess.run
    w.subprocess.run = monkey_run
    try:
        return w.fetch_combined()
    finally:
        w.subprocess.run = real


def _done(code, out):
    return lambda *a, **k: w.subprocess.CompletedProcess(a, code, out, "")


def _timeout(*a, **k):
    raise w.subprocess.TimeoutExpired("gh", 30)


def test_fetch_combined():
    assert _fetch(_done(1, "{}")) is None
    assert _fetch(_done(0, "not json")) is None
    assert _fetch(_done(0, '{"a": 1}')) is None
    assert _fetch(_done(0, '[{"name": "A"}]')) is None    # the old bare list is not accepted
    assert _fetch(_done(0, '{"entries": "x"}')) is None
    assert _fetch(_done(0, '{"collected": "2026-11-16", "skipped": ["r", 3], "entries": [{"name": "A"}, 3, "x", null]}')) == {
        "collected": "2026-11-16", "skipped": ["r"], "entries": [{"name": "A"}]}
    assert _fetch(_done(0, '{"skipped": "r", "entries": []}')) == {"collected": "", "skipped": [], "entries": []}
    assert _fetch(_timeout) is None


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
