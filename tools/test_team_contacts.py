#!/usr/bin/env python3
"""test_team_contacts.py — what tools/team_contacts.py must never get wrong: only marked cards leave
the wiki, and only the allowlisted keys of them.

  python3 tools/test_team_contacts.py
"""
import json
import os
import pathlib
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import team_contacts as tc  # noqa: E402


def card(root, kind, slug, title, **f):
    fields = {"crm_stage": "active", "last_contact": "2026-10-01", "next_action": "call him",
              "visibility": "private"} | f
    fm = "\n".join(f"{k}: {v}" for k, v in fields.items())
    p = root / "wiki" / "crm" / kind / f"{slug}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"---\ntype: entity\ntitle: {title}\n{fm}\n---\n\n# {title}\n\n"
                 "**Interactions.**\n- 2026-10-01 · call · secret detail\n", encoding="utf-8")
    return p


def wiki(**fed):
    root = pathlib.Path(tempfile.mkdtemp()) / "some-wiki"
    (root / "design").mkdir(parents=True)
    (root / "design" / "federation.json").write_text(json.dumps(fed), encoding="utf-8")
    return root


def test_unmarked_card_writes_nothing():
    root = wiki(owner="indy-ops")
    card(root, "contacts", "a", "Ann")
    assert tc.entries(root) == []


def test_only_allowlisted_keys():
    root = wiki(owner="indy-ops")
    card(root, "contacts", "a", "Ann", share_with_team="true", crm_org="Acme")
    card(root, "contacts", "b", "Bo", share_with_team="true", crm_org="Acme", team_note="warm intro")
    card(root, "accounts", "c", "Cora Ltd", share_with_team="true")
    by = {e["name"]: e for e in tc.entries(root)}
    assert set(by["Ann"]) == {"kind", "name", "org", "ask"}
    assert set(by["Bo"]) == {"kind", "name", "org", "ask", "note"}
    assert set(by["Cora Ltd"]) == {"kind", "name", "ask"} and by["Cora Ltd"]["kind"] == "account"
    assert by["Ann"]["ask"] == "indy-ops" and by["Ann"]["org"] == "Acme"
    assert [e["name"] for e in tc.entries(root)] == ["Ann", "Bo", "Cora Ltd"]


def test_flag_values():
    root = wiki(owner="indy-ops")
    for i, v in enumerate(['true', '"true"', 'True', 'yes', "'true'", "'yes'", 'false', 'no', '1']):
        card(root, "contacts", f"c{i}", f"N{i}", share_with_team=v)
    card(root, "contacts", "absent", "Absent")
    assert [e["name"] for e in tc.entries(root)] == ["N0", "N1", "N2", "N3", "N4", "N5"]


def test_note_is_cleaned():
    out = tc.clean_note("met at [[Private Page]]\nsecond line " + "x" * 500)
    assert out.startswith("met at second line xxx"), out
    assert len(out) <= 200 and "[[" not in out and "Private Page" not in out


def test_unclosed_link_does_not_leak():
    out = tc.clean_note("a [[Gone]] b intro via [[Private Page")
    assert out == "a b intro via", out


def test_name_and_org_are_link_stripped():
    root = wiki(owner="indy-ops")
    card(root, "contacts", "a", "Ann [[Secret]] Lee", share_with_team="true", crm_org="Acme [[Deal")
    card(root, "contacts", "b", "[[Only Link]]", share_with_team="true")
    by = {e["name"]: e for e in tc.entries(root)}
    assert by["Ann Lee"]["org"] == "Acme", by
    assert "b" in by and "Secret" not in json.dumps(by)


def test_unset_org_and_note_read_as_empty():
    root = wiki(owner="indy-ops")
    for i, v in enumerate(["unset", "UNSET", '"Unset"', "'unset'"]):
        card(root, "contacts", f"u{i}", f"U{i}", share_with_team="true", crm_org=v, team_note=v)
    for e in tc.entries(root):
        assert e["org"] == "" and "note" not in e, e


def run_cli(root):
    out = pathlib.Path(tempfile.mkdtemp())
    assert tc.main(["--root", str(root), "--out", str(out)]) == 0
    return out / "team-contacts.json"


def test_no_owner_publishes_nothing():
    assert not run_cli(wiki()).exists()


def test_commons_publishes_nothing():
    assert not run_cli(wiki(owner="indy-ops", role="commons")).exists()


def test_cli_writes_file():
    root = wiki(owner="indy-ops")
    card(root, "contacts", "a", "Ann", share_with_team="yes")
    data = json.loads(run_cli(root).read_text(encoding="utf-8"))
    assert data["wiki"] == "some-wiki" and data["ask"] == "indy-ops" and len(data["entries"]) == 1


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
    print(f"{len(tests)} passed")
