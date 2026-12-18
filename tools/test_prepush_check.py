#!/usr/bin/env python3
"""Tests for prepush_check.py: which commands count as a push, and which repository they push."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import prepush_check as p  # noqa: E402

CASES = [
    ("git push -u origin fix/x", "/w", "/w", "a plain push runs the checks where the chat is"),
    ("rtk git push", "/w", "/w", "the rtk wrapper is still a push"),
    ("cd /a && git add x && git commit -m y && git push", "/w", "/a", "a push after cd runs where it pushes"),
    ("git -C /b push origin main", "/w", "/b", "git -C names the repository"),
    ("git push origin --delete old", "/w", None, "deleting a branch changes no files"),
    ("git push origin :old", "/w", None, "the colon form of delete too"),
    ("git -c http.extraHeader=x push origin main", "/w", "/w", "git -c key=value is still a push"),
    ("git -C /b -c core.x=y push", "/w", "/b", "-C and -c together"),
    ("gh api -X PUT repos/o/r/contents/a.md -f message=m -f content=Zg==", "/w", "/w",
     "writing a file through the API runs the checks"),
    ("gh api repos/o/r/git/refs -f ref=refs/heads/x -f sha=abc", "/w", "/w", "making a branch through the API too"),
    ("gh api repos/o/r/contents/a.md", "/w", None, "reading a file through the API is not a push"),
    ("gh api repos/o/r/pulls/3/reviews -f event=APPROVE", "/w", None, "an API write that is not to files"),
    ("git status && gh pr create --title t", "/w", None, "not a push"),
    ("echo 'git push'", "/w", None, "a quoted mention is not a push"),
]

failures = 0
for command, cwd, want, why in CASES:
    got = p.pushed_repo(command, cwd)
    ok = got == want
    failures += not ok
    print(f"  {'PASS' if ok else 'FAIL'}  {why}" + ("" if ok else f" (got {got!r}, wanted {want!r})"))
# A check that runs past its time stops the push (harness audit, 18 December 2026). Before, the timeout went
# uncaught, the hook exited 1, and Claude Code let the push through unchecked.
import io  # noqa: E402
import json  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402

with tempfile.TemporaryDirectory() as top:
    os.makedirs(os.path.join(top, "tools"))
    open(os.path.join(top, "tools", "gates.py"), "w").close()
    real_run = p.subprocess.run

    def fake_run(args, **kw):
        if args[:2] == ["git", "-C"]:
            return subprocess.CompletedProcess(args, 0, stdout=top + "\n", stderr="")
        raise subprocess.TimeoutExpired(args, kw.get("timeout"))

    p.subprocess.run = fake_run
    stdin, stderr = sys.stdin, sys.stderr
    sys.stdin = io.StringIO(json.dumps({"tool_input": {"command": "git push"}, "cwd": top}))
    sys.stderr = io.StringIO()
    try:
        code = p.main()
    finally:
        p.subprocess.run, sys.stdin, sys.stderr = real_run, stdin, stderr
    ok = code == 2
    failures += not ok
    print(f"  {'PASS' if ok else 'FAIL'}  checks that time out stop the push" + ("" if ok else f" (exit {code})"))

print("all passed." if not failures else f"{failures} failed.")
sys.exit(1 if failures else 0)
