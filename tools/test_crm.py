#!/usr/bin/env python3
"""test_crm.py — what tools/crm.py must never get wrong.

  1. `counts` carries numbers only: it feeds a page that is published (locked), so a name in it
     would be a CRM leak.
  2. A follow-up is overdue, due soon, or missing by its date and stage, and a closed or dormant
     relationship is never nagged about.
  3. Logging appends a dated line, replaces the "none logged yet" placeholder, and moves
     last_contact forward only: an older meeting logged late must not make a card look stale.
  4. Logging refuses what would invent state: a future-dated interaction, a due date with no step,
     an unknown stage, and any card that is not private.
  5. Leads leave out organisations already carded or linked from a card, people, places and us.

  python3 tools/test_crm.py
"""
import datetime as dt
import json
import os
import pathlib
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import crm  # noqa: E402

TODAY = dt.date(2026, 10, 15)


def card(root, kind, slug, title, **f):
    fields = {"crm_stage": "active", "crm_owner": "unset", "last_contact": "unset", "next_action": "unset",
              "visibility": "private"} | f
    fm = "\n".join(f"{k}: {v}" for k, v in fields.items())
    p = root / "wiki" / "crm" / kind / f"{slug}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"---\ntype: entity\ntitle: {title}\n{fm}\ntimestamp: 2026-07-17\n---\n\n# {title}\n\n"
                 "**Who.** Someone.\n\n**Interactions.**\n- _None logged yet._\n\n**Next.** none set.\n",
                 encoding="utf-8")
    return p


def page(root, name, title, tags, typ="entity"):
    p = root / "wiki" / f"{name}.md"
    p.write_text(f"---\ntype: {typ}\ntitle: {title}\ntags: [{', '.join(tags)}]\ndescription: d\n---\nbody\n",
                 encoding="utf-8")


def check(name, ok):
    print(("  PASS  " if ok else "  FAIL  ") + name)
    return ok


def wiki(t, name, flags):
    root = pathlib.Path(t) / name
    (root / "design").mkdir(parents=True)
    (root / "design" / "federation.json").write_text(json.dumps(flags))
    return root


def team_card(root, kind, slug, title, extra="", **f):
    fields = {"crm_stage": "active", "crm_owner": '"RobynBennett"', "visibility": "private"} | f
    fm = "\n".join(f"{k}: {v}" for k, v in fields.items())
    p = root / "wiki" / "crm" / kind / f"{slug}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"---\ntype: entity\ntitle: {title}\n{fm}\ntimestamp: 2026-12-01\n---\n\n# {title}\n\n"
                 f"**Who.** An organisation.\n\n{extra}**Next.** none set.\n", encoding="utf-8")
    return p


def raises(argv, root, needle):
    try:
        crm.main(["--root", str(root)] + argv)
    except SystemExit as e:
        return needle in str(e)
    return False


def team_tests():
    D = dt.date.fromisoformat
    r = []
    with tempfile.TemporaryDirectory() as t:
        team = wiki(t, "team", {"role": "commons", "team_contacts": True})
        plain = wiki(t, "plain", {"role": "commons"})
        personal = wiki(t, "personal", {"role": "spoke"})
        acme = team_card(team, "accounts", "acme", "Acme", crm_stage="active")
        r.append(check("team mode is on only with the flag", crm.is_team(team) and not crm.is_team(plain)
                       and not crm.is_team(personal)))
        r.append(check("log is refused in team mode", raises(["log", "acme", "--kind", "call", "--note", "x"], team, "no interaction log")))
        r.append(check("leads is still refused in a commons", raises(["leads"], team, "shared wiki")))
        line = crm.set_stage(acme, today=D("2027-01-12"), stage="committed", holder="RobynBennett")
        r.append(check("a stage change writes one history line", line == "- 2027-01-12 · active → committed"))
        text = acme.read_text()
        r.append(check("the line sits under a Stage history block",
                       text.index("**Stage history.**") < text.index(line) < text.index("**Next.**")))
        r.append(check("the same stage again writes none", crm.set_stage(acme, today=D("2027-01-13"), stage="committed") is None
                       and acme.read_text().count("→") == 1))
        crm.set_stage(acme, today=D("2027-01-14"), holder="Someone-Else")
        r.append(check("holder is stored as given", 'crm_owner: "Someone-Else"' in acme.read_text()
                       and "RobynBennett" not in acme.read_text()))
        crm.set_stage(acme, today=D("2027-02-01"), stage="closed")
        r.append(check("a second change adds a second line", acme.read_text().count("→") == 2))
        unset = team_card(team, "contacts", "solo", "Solo Person")
        unset.write_text(unset.read_text().replace("crm_stage: active\n", ""))
        r.append(check("an unset old stage prints as unset",
                       crm.set_stage(unset, today=D("2027-01-12"), stage="prospect") == "- 2027-01-12 · unset → prospect"))
        nxt = team_card(team, "contacts", "nx", "Nx Person")
        crm.set_stage(nxt, today=D("2027-01-12"), nxt="Send the brief", due_on=D("2027-01-20"))
        r.append(check("next step and date are recorded",
                       'next_action: "Send the brief"' in nxt.read_text() and "next_action_due: 2027-01-20" in nxt.read_text()))
        for label, kw in (("an unknown stage", {"stage": "hot"}), ("a due date with no step", {"due_on": D("2027-01-20")})):
            try:
                crm.set_stage(nxt, today=D("2027-01-12"), **kw)
                ok = False
            except SystemExit:
                ok = True
            r.append(check(f"stage refuses {label}", ok))
        pub = team_card(team, "contacts", "pub", "Pub Person", visibility="internal")
        try:
            crm.set_stage(pub, today=D("2027-01-12"), stage="active")
            ok = False
        except SystemExit:
            ok = True
        r.append(check("stage refuses a card that is not private", ok))
        r.append(check("a personal wiki refuses stage", raises(["stage", "x", "--stage", "active"], personal, "not turned team contacts on")))
    with tempfile.TemporaryDirectory() as t:
        clean = wiki(t, "clean", {"team_contacts": True})
        team_card(clean, "accounts", "acme", "Acme")
        team_card(clean, "contacts", "ana", "Ana Example")
        r.append(check("check-team passes a clean wiki", crm.main(["--root", str(clean), "check-team"]) == 0))
        dup = wiki(t, "dup", {"team_contacts": True})
        team_card(dup, "accounts", "acme", "Acme")
        team_card(dup, "accounts", "acme-2", "  ACME ")
        r.append(check("a duplicate organisation is a problem", any("Acme" in p or "ACME" in p for p in crm.team_problems(dup))))
        r.append(check("check-team exits 1 on a problem", crm.main(["--root", str(dup), "check-team"]) == 1))
        logged = wiki(t, "logged", {"team_contacts": True})
        team_card(logged, "contacts", "l", "Logged", extra="**Interactions.**\n- x\n\n")
        r.append(check("an Interactions block is a problem", any("Interactions" in p for p in crm.team_problems(logged))))
        lc = wiki(t, "lc", {"team_contacts": True})
        team_card(lc, "contacts", "l", "Dated", last_contact="2027-01-01")
        r.append(check("last_contact is a problem", any("last_contact" in p for p in crm.team_problems(lc))))
        internal = wiki(t, "internal", {"team_contacts": True})
        team_card(internal, "contacts", "i", "Open", visibility="internal")
        r.append(check("a non-private card is a problem", any("private" in p for p in crm.team_problems(internal))))
        pers = wiki(t, "pers", {"role": "spoke"})
        card(pers, "contacts", "dee", "Dee Example")
        r.append(check("a personal wiki is unchanged: log works",
                       crm.main(["--root", str(pers), "--today", "2026-10-15", "log", "dee", "--kind", "note", "--note", "n"]) == 0))
    with tempfile.TemporaryDirectory() as t:
        hw = wiki(t, "holders", {"team_contacts": True})
        team_card(hw, "accounts", "acme", "Acme")
        team_card(hw, "accounts", "beta", "Beta Org", crm_owner="unset")
        team_card(hw, "contacts", "pia", "Pia Person", crm_owner="unset")
        cs = crm.cards(hw)
        acme_only = [c for c in cs if c["slug"] == "acme"]
        r.append(check("a holder with access is fine", crm.orphaned(acme_only, {"robynbennett"}) == []))
        r.append(check("case does not matter", crm.orphaned(acme_only, {"ROBYNBENNETT"}) == []))
        r.append(check("a holder without access is listed", sorted(c["slug"] for c in crm.orphaned(cs, {"fangjui"})) == ["acme", "beta"]))
        r.append(check("unset holder is listed", "beta" in [c["slug"] for c in crm.orphaned(cs, {"robynbennett"})]))
        r.append(check("a person card is never listed", "pia" not in [c["slug"] for c in crm.orphaned(cs, {"fangjui"})]))
        gone = {c["slug"]: crm.holder_line(c) for c in crm.orphaned(cs, {"fangjui"})}
        r.append(check("an unset holder reads has no holder", gone["beta"] == "Beta Org: has no holder. Who takes it?"))
        r.append(check("a holder who left keeps the old wording",
                       gone["acme"] == "Acme: its holder no longer has access. Who takes it?"))
        for label, v in (("a space", "bad login"), ("an at sign", "@robyn"), ("40 characters", "a" * 40), ("a quote", 'x"y')):
            try:
                crm.set_stage(acme_card := hw / "wiki" / "crm" / "accounts" / "acme.md", today=D("2027-01-12"), holder=v)
                ok = False
            except SystemExit as e:
                ok = "GitHub login" in str(e) and "bad" not in acme_card.read_text()
            r.append(check(f"holder refuses {label}", ok))
        before = (hw / "wiki" / "crm" / "accounts" / "acme.md").read_text()
        r.append(check("stage with nothing to change is refused",
                       raises(["stage", "acme"], hw, "nothing to change")
                       and (hw / "wiki" / "crm" / "accounts" / "acme.md").read_text() == before))
        r.append(check("no login list means not checked", crm.orphaned(cs, None) is None))
        lf = pathlib.Path(t) / "logins.txt"
        lf.write_text("RobynBennett\n\nfangjui\n")
        r.append(check("a login file is read, blanks skipped", crm.read_logins(lf) == {"robynbennett", "fangjui"}))
        ef = pathlib.Path(t) / "empty.txt"
        ef.write_text("\n  \n")
        r.append(check("an empty login file means not checked", crm.read_logins(ef) is None))
        r.append(check("a missing login file means not checked", crm.read_logins(pathlib.Path(t) / "nope.txt") is None))
        r.append(check("holders lists and exits 0", crm.main(["--root", str(hw), "holders", "--logins-file", str(lf)]) == 0))
        r.append(check("holders says so when it cannot check",
                       crm.main(["--root", str(hw), "holders", "--logins-file", str(pathlib.Path(t) / "nope.txt")]) == 0))
        r.append(check("holders is refused outside team mode", raises(["holders", "--logins-file", str(lf)], wiki(t, "pl", {"role": "spoke"}),
                                                                      "not turned team contacts on")))
    return r


def main():
    results = []
    with tempfile.TemporaryDirectory() as t:
        root = pathlib.Path(t)
        card(root, "contacts", "ana", "Ana Example", next_action='"send the paper"', next_action_due="2026-10-10")
        card(root, "contacts", "ben", "Ben Example", next_action='"call back by 2026-10-18"')
        card(root, "contacts", "cy", "Cy Example")                                    # open, no next step
        card(root, "accounts", "old", "Old Org", crm_stage="closed", next_action_due="2026-01-01",
             next_action='"x"')
        card(root, "contacts", "quiet", "Quiet Example", last_contact="2026-05-01", next_action='"y"')
        r = crm.due(crm.cards(root), TODAY, 7)
        results.append(check("an overdue step is overdue", [x["title"] for x in r["overdue"]] == ["Ana Example"]))
        results.append(check("a date inside next_action still counts", [x["title"] for x in r["due_soon"]] == ["Ben Example"]))
        results.append(check("an open card with no step is listed", [x["title"] for x in r["no_next_step"]] == ["Cy Example"]))
        results.append(check("a closed relationship is never nagged", all(x["title"] != "Old Org" for x in r["overdue"])))
        results.append(check("gone quiet after 90 days", [x["title"] for x in r["gone_quiet"]] == ["Quiet Example"]))
        n = json.dumps(crm.counts(r))
        results.append(check("counts carry no names", "Example" not in n and "Org" not in n))

        p = card(root, "contacts", "dee", "Dee Example", last_contact="2026-10-01")
        crm.log(p, kind="meeting", note="Talked\nabout the fund.", when=dt.date(2026, 9, 1), today=TODAY,
                nxt="Send the brief", due_on=dt.date(2026, 10, 20), why="they asked", stage="prospect")
        text = p.read_text()
        results.append(check("the dated line is appended, on one line", "- 2026-09-01 · meeting · Talked about the fund." in text))
        results.append(check("the placeholder is gone", "None logged yet" not in text))
        results.append(check("last_contact never moves back", "last_contact: 2026-10-01" in text))
        results.append(check("next step, date and reason are recorded",
                             'next_action: "Send the brief (why: they asked)"' in text and "next_action_due: 2026-10-20" in text))
        results.append(check("the stage is set only when given", "crm_stage: prospect" in text))
        crm.log(p, kind="call", note="Second call.", when=TODAY, today=TODAY)
        text = p.read_text()
        results.append(check("a second entry follows the first", text.index("2026-09-01 ·") < text.index("2026-10-15 · call")))
        results.append(check("last_contact moves forward", "last_contact: 2026-10-15" in text))

        def refuses(**kw):
            args = {"kind": "meeting", "note": "n", "when": TODAY, "today": TODAY} | kw
            try:
                crm.log(p, **args)
            except SystemExit:
                return True
            return False
        results.append(check("refuses a future-dated interaction", refuses(when=TODAY + dt.timedelta(days=1))))
        results.append(check("refuses a due date with no step", refuses(due_on=TODAY)))
        results.append(check("refuses an unknown stage", refuses(stage="hot")))
        results.append(check("refuses an empty note", refuses(note="  ")))
        pub = card(root, "contacts", "pub", "Pub Example", visibility="internal")
        try:
            crm.log(pub, kind="note", note="n", when=TODAY, today=TODAY)
            refused = False
        except SystemExit:
            refused = True
        results.append(check("refuses a card that is not private", refused))

        page(root, "known-org", "Known Org", ["funding"])
        page(root, "linked-org", "Linked Org", ["funding"])
        page(root, "new-org", "New Org", ["water"])
        page(root, "a-person", "A Person", ["person"])
        page(root, "a-place", "A Place", ["place"])
        page(root, "us", "Us", ["dark-matter-labs"])
        page(root, "idea", "An Idea", ["water"], typ="concept")
        (root / "wiki" / "mentions.md").write_text("---\ntitle: M\n---\n[[New Org]] and [[New Org]]\n")
        card(root, "accounts", "known-org", "Known Org")
        p2 = card(root, "contacts", "eve", "Eve Example")
        p2.write_text(p2.read_text() + "\nWorks with [[Linked Org]].\n")
        found = [x["title"] for x in crm.leads(root)]
        results.append(check("leads are uncarded, unlinked organisations only", found == ["New Org"]))
        results.append(check("leads count how often the wiki links them", crm.leads(root)[0]["mentions"] == 2))
        # This wiki's own work is not a lead (Prateek's leads were his own projects, 16 October 2026).
        page(root, "our-project", "Our Project", ["water"])
        page(root, "our-tool", "Our Tool", ["our-studio"])
        (root / "design").mkdir(exist_ok=True)
        (root / "design" / "crm.json").write_text('{"own_work_tags": ["our-studio"]}')
        crm.main(["--root", str(root), "not-a-lead", "our project"])
        found = [x["title"] for x in crm.leads(root)]
        results.append(check("own work, by title or by tag, is not a lead", found == ["New Org"]))
        saved = json.loads((root / "design" / "crm.json").read_text())
        results.append(check("not-a-lead keeps the page's own title and the tags already there",
                             saved == {"own_work_tags": ["our-studio"], "own_work": ["Our Project"]}))
        try:
            crm.main(["--root", str(root), "not-a-lead", "No Such Page"])
            unknown_refused = False
        except SystemExit:
            unknown_refused = True
        results.append(check("not-a-lead refuses a title the wiki does not have", unknown_refused))
        (root / "design" / "crm.json").write_text("{not json")
        try:
            crm.leads(root)
            bad_refused = False
        except SystemExit:
            bad_refused = True
        results.append(check("a broken design/crm.json stops with a message", bad_refused))
        (root / "design" / "federation.json").write_text('{"role": "commons"}')
        def refused_in_commons(args):
            try:
                crm.main(["--root", str(root)] + args)
            except SystemExit as e:
                return "shared wiki" in str(e)
            return False
        results.append(check("a shared wiki logs nothing", refused_in_commons(["log", "dee", "--kind", "note", "--note", "n"])))
        results.append(check("a shared wiki finds no leads", refused_in_commons(["leads"])))
    results += team_tests()
    print("\nall passed" if all(results) else "\nFAILED")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
