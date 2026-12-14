#!/usr/bin/env python3
"""test_check_budgets.py — the budget check's own cases, on a throwaway wiki it builds and removes."""

import json
import pathlib
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check_budgets as B  # noqa: E402


def main() -> int:
    fails = []
    check = lambda name, ok: fails.append(name) if not ok else print(f"  ok   {name}")
    check("a description's bytes are counted", B.description_bytes("---\nname: x\ndescription: Does a thing.\n---\nBody") == len("Does a thing."))
    check("a multi-line description stops at the next field",
          B.description_bytes("---\nname: x\ndescription: one\n  two\nother: y\n---\n") == len("one\n  two"))
    with tempfile.TemporaryDirectory() as t:
        root = pathlib.Path(t)
        (root / ".claude" / "rules").mkdir(parents=True)
        (root / ".claude" / "skills" / "big").mkdir(parents=True)
        (root / "CLAUDE.md").write_text("x" * 1000)
        (root / ".claude" / "rules" / "r.md").write_text("y" * 500)
        (root / ".claude" / "skills" / "big" / "SKILL.md").write_text("---\nname: big\ndescription: abc\n---\n" + "z" * 2000)
        m = B.measure(root)
        check("always loaded is CLAUDE.md, rules and descriptions", m["always_loaded"] == 1503)
        b = B.initial_budgets(m)
        check("the first budget leaves headroom", b["always_loaded"] >= m["always_loaded"] * 1.15)
        check("today's sizes pass their own budget", B.problems(m, b) == [])
        m2 = dict(m, always_loaded=b["always_loaded"] + 1)
        check("growing past the budget is reported", any("always loaded" in p for p in B.problems(m2, b)))
        m3 = dict(m, largest_skill=b["skill_body_max"] + 1)
        check("an oversized skill is reported by name", any("big skill" in p for p in B.problems(m3, b)))
        check("an index budget is ignored until a wiki sets one", B.problems(dict(m, index_router=10**6), b) == [])
        check("read-before-answer is always loaded plus the index", m["startup_total"] == m["always_loaded"] + m["index_router"])
        check("a startup total is ignored until a wiki sets startup_max", B.problems(dict(m, startup_total=10**6), b) == [])
        check("a startup total over startup_max is reported",
              any("before its first answer" in p for p in B.problems(dict(m, startup_total=9001), dict(b, startup_max=9000))))
        check("an index over its budget is reported", any("index.md" in p for p in B.problems(dict(m, index_router=9001), dict(b, index_router=9000))))
        (root / "instructions").mkdir()
        (root / "instructions" / "rules.md").write_text("w" * 4000)
        (root / "EDITING.md").write_text("e" * 300)
        (root / "CLAUDE.md").write_text("x" * 1000 + "\nRead `instructions/rules.md`, `EDITING.md`, `wiki/index.md`, "
                                        "`.claude/reference/a.md` and `missing.md`.\n")
        base = B.measure(root)["always_loaded"]
        ms = B.measure(root, ["instructions/rules.md"])
        check("a declared startup read counts toward always loaded", ms["always_loaded"] == base + 4000)
        check("a startup read can push a wiki over its budget",
              any("startup reads 4,000" in p for p in B.problems(ms, dict(b, always_loaded=base + 100))))
        check("files CLAUDE.md names are offered, never counted",
              B.named_in_claude_md(root) == ["instructions/rules.md", "EDITING.md"])
        check("a declared file is not offered again", B.named_in_claude_md(root, ["instructions/rules.md"]) == ["EDITING.md"])
    with tempfile.TemporaryDirectory() as t:
        root = pathlib.Path(t)
        git = lambda *a: subprocess.run(["git", "-C", t, "-c", "user.name=t", "-c", "user.email=t@t", *a],
                                        capture_output=True, text=True, check=True)
        git("init", "-q", "-b", "main")
        (root / "docs").mkdir()
        (root / "docs" / "old-big.html").write_bytes(b"x" * 2000)
        (root / "data").mkdir()
        (root / "data" / "model.zip").write_bytes(b"a" * 600000)
        (root / "data" / "small.xlsx").write_bytes(b"a" * 1000)
        git("add", "-A"); git("commit", "-q", "-m", "base")
        git("checkout", "-q", "-b", "proposal")
        (root / "docs" / "new-big.html").write_bytes(b"y" * 3000)
        (root / "docs" / "locked.html").write_bytes(b"<script>crypto.subtle.decrypt</script>" + b"z" * 300000)
        (root / "wiki").mkdir()
        (root / "wiki" / "status.md").write_text("s" * 500)
        (root / "data" / "model.zip").write_bytes(b"b" * 600000)
        (root / "data" / "small.xlsx").write_bytes(b"b" * 1000)
        (root / "data" / "first.zip").write_bytes(b"c" * 600000)
        (root / "docs" / "lens").mkdir()
        (root / "docs" / "lens" / "index.html").write_text("<p>lens</p>")
        git("add", "-A"); git("commit", "-q", "-m", "change")
        names = B.changed_files(root, base="main")
        check("only files the proposal adds or changes are listed", names == ["data/first.zip", "data/model.zip",
              "data/small.xlsx", "docs/lens/index.html", "docs/locked.html", "docs/new-big.html", "wiki/status.md"])
        mod = B.modified_files(root, base="main")
        check("only files the base already had count as saved again", mod == {"data/model.zip", "data/small.xlsx"})
        bfound = B.file_problems(root, names, {}, mod)
        check("a big bundle saved again is reported", any("model.zip" in p for p in bfound))
        check("a big bundle added the first time passes", not any("first.zip" in p for p in bfound))
        check("a small bundle saved again passes", not any("small.xlsx" in p for p in bfound))
        check("a lens page is reported", any("docs/lens/index.html is a lens page" in p for p in bfound))
        check("a wiki that keeps its lens on purpose passes", not any("lens page" in p for p in
              B.file_problems(root, names, {"lens_pages_allowed": True}, mod)))
        check("a page that only mentions lens in its name passes",
              B.LENS_PAGE.match("docs/banos/img/skylense-chart.jpg") is None and B.LENS_PAGE.match("docs/lensing.html") is None)
        check("an allowed bundle passes", not any("model.zip" in p for p in
              B.file_problems(root, names, {"large_files_allowed": ["data/model.zip"]}, mod)))
        small = {"file_max": 2500}
        found = B.file_problems(root, names, small)
        check("a new file over the limit is reported", any("new-big.html" in p for p in found))
        check("an unchanged big file is not reported", not any("old-big.html" in p for p in found))
        check("an encrypted page under docs/ is reported", any("locked.html is an encrypted page" in p for p in
              B.file_problems(root, names, {})))
        check("an allowed large file passes", not any("new-big.html" in p for p in
              B.file_problems(root, names, dict(small, large_files_allowed=["docs/new-big.html"]))))
        check("a file budget is ignored until a wiki sets one", not any("status.md" in p for p in found))
        check("a file over its own budget is reported", any("status.md" in p for p in
              B.file_problems(root, [], {"files": {"wiki/status.md": 400}})))
        git("checkout", "-q", "main")
        check("on main itself nothing is judged", B.changed_files(root, base="main") == [])
    with tempfile.TemporaryDirectory() as t:
        root = pathlib.Path(t)
        (root / ".claude" / "skills" / "a").mkdir(parents=True)
        (root / ".claude" / "skills" / "b").mkdir(parents=True)
        (root / "ref.md").write_text("r" * 700)
        (root / ".claude" / "skills" / "a" / "craft.md").write_text("c" * 300)
        a = ("---\nname: a\ndescription: d\n---\n# A\n\n## Reads\n\n- **Read:** `ref.md` and `craft.md`.\n"
             "- **When needed:** `ref.md`.\n- **Do not read:** `missing.md`.\n\n## Steps\n" + "s" * 100)
        (root / ".claude" / "skills" / "a" / "SKILL.md").write_text(a)
        (root / ".claude" / "skills" / "b" / "SKILL.md").write_text("---\nname: b\ndescription: d\n---\n" + "z" * 40)
        check("the Read line's files are found from the root and the skill's folder",
              [f.name for f in B.reads_files(a, root, root / ".claude" / "skills" / "a")] == ["ref.md", "craft.md"])
        m = B.measure(root)
        check("a run counts the body and the Read line only",
              m["largest_run_name"] == "a" and m["largest_run"] == m["skill_bodies"]["a"] + 1000)
        check("the run budget is ignored until a wiki sets one", B.problems(m, {"always_loaded": 10**6, "skill_body_max": 10**6}) == [])
        check("a run over its budget is reported", any("run of the" in p for p in
              B.problems(m, {"always_loaded": 10**6, "skill_body_max": 10**6, "skill_run_max": 100})))
        req = B.problems(m, {"always_loaded": 10**6, "skill_body_max": 10**6, "reads_required_over": 50})
        check("a big skill with no Reads section is reported", any("b skill" in p and "## Reads" in p for p in req))
        check("a skill with a Reads section is not", not any("the a skill" in p for p in req))
    for f in fails:
        print(f"  FAIL {f}")
    print(f"{len(fails)} check(s) failed" if fails else "all checks passed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
