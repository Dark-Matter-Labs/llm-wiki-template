#!/usr/bin/env python3
"""test_rebuild_bookkeeping.py — rebuild and save of tools/rebuild_bookkeeping.py, against a local bare origin.

  python3 tools/test_rebuild_bookkeeping.py
"""

import contextlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from rebuild_bookkeeping import outside, rebuild, save  # noqa: E402

FAILED = []
TMP = tempfile.TemporaryDirectory()
COUNTER = [0]

CFG = {"regions": [{"name": "concepts", "file": "wiki/index/concepts.md", "types": ["concept"], "statuses": []}],
       "exclude_paths": []}
SHELF = "# Concepts\n\n<!-- generated:concepts -->\n<!-- /generated:concepts -->\n"
SAVE_MESSAGE = "chore: rebuild the catalogue, log index and context [skip ci]"


def check(label, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}" + (f"  — {detail}" if not cond and detail else ""))
    if not cond:
        FAILED.append(label)


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                          cwd=cwd, capture_output=True, text=True, check=True).stdout


def fresh(name):
    COUNTER[0] += 1
    d = pathlib.Path(TMP.name) / f"{COUNTER[0]}-{name}"
    d.mkdir()
    return d


def add_page(root, rel, title):
    f = pathlib.Path(root) / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(f"---\ntype: concept\ntitle: {title}\ndescription: About {title}.\n---\n\nBody.\n")


def commit_all(root, message="work"):
    git(root, "add", "-A")
    git(root, "commit", "-m", message)


def push(root):
    git(root, "push", "origin", "HEAD:refs/heads/main")


def head(root):
    return git(root, "rev-parse", "HEAD").strip()


def origin_url(root):
    return git(root, "remote", "get-url", "origin").strip()


def committed_since_start(root):
    return git(root, "log", "origin/main..HEAD", "--format=%s").split()


def clone(url):
    d = fresh("clone")
    git(d.parent, "clone", url, str(d))
    return d


def show(url, spec):
    return git(url, "show", spec)


def file_in(url, spec):
    return subprocess.run(["git", "--git-dir", url, "cat-file", "-e", spec], capture_output=True).returncode == 0


def make_wiki():
    bare = fresh("origin")
    git(bare, "init", "--bare", "-b", "main")
    root = fresh("wiki")
    git(root, "init", "-b", "main")
    (root / "design").mkdir()
    (root / "design" / "bookkeeping.json").write_text(json.dumps(CFG))
    (root / "wiki" / "index").mkdir(parents=True)
    (root / "wiki" / "index" / "concepts.md").write_text(SHELF)
    add_page(root, "wiki/a.md", "A")
    add_page(root, "wiki/b.md", "B")
    commit_all(root, "start")
    git(root, "remote", "add", "origin", str(bare))
    git(root, "fetch", "origin")
    push(root)
    git(root, "fetch", "origin")
    git(root, "checkout", "-q", "--detach")  # save() refuses to run on a checked-out branch
    return root


def test_rebuild_fills_region_and_is_idempotent():
    root = make_wiki()
    check("rebuild lists the shelf", "wiki/index/concepts.md" in rebuild(root))
    check("rows written", "- [[A]] — About A." in (root / "wiki/index/concepts.md").read_text())
    commit_all(root)
    check("second rebuild changes nothing", rebuild(root) == [])


def test_not_live_does_nothing():
    root = fresh("notlive")
    git(root, "init", "-b", "main")
    (root / "x").write_text("x")
    commit_all(root)
    check("not live returns []", rebuild(root) == [])


def test_bad_config_is_a_plain_error():
    root = make_wiki()
    (root / "design" / "bookkeeping.json").write_text("{nope")
    try:
        rebuild(root)
        check("bad config raises ValueError", False)
    except ValueError as e:
        check("bad config raises ValueError", str(e).startswith("design/bookkeeping.json:"), str(e))


def test_missing_region_file_names_it():
    root = make_wiki()
    (root / "wiki/index/concepts.md").unlink()
    try:
        rebuild(root)
        check("missing file is an error", False)
    except ValueError as e:
        check("missing file is an error naming it", "wiki/index/concepts.md" in str(e), str(e))


TWO = {"regions": CFG["regions"] + [{"name": "extra", "file": "wiki/index/concepts.md", "types": ["goal"]}],
       "exclude_paths": []}


def test_missing_or_broken_markers_stop_the_rebuild():
    root = make_wiki()
    (root / "design" / "bookkeeping.json").write_text(json.dumps(TWO))
    shelf = root / "wiki/index/concepts.md"
    for label, text, needle in (("markers missing for a configured region", SHELF, 'region "extra"'),
                                ("broken markers", SHELF.replace("<!-- /generated:concepts -->\n", ""),
                                 'region marker "concepts"')):
        shelf.write_text(text)
        try:
            rebuild(root)
            check(f"{label}: raises", False)
        except ValueError as e:
            check(f"{label}: raises naming the file and region",
                  "wiki/index/concepts.md" in str(e) and needle in str(e), str(e))
        check(f"{label}: nothing written", shelf.read_text() == text)


def test_save_without_change_makes_no_commit():
    root = make_wiki()
    rebuild(root)
    commit_all(root)
    push(root)
    before = head(root)
    check("save with nothing to do returns 0 and commits nothing",
          save(root, origin_url(root)) == 0 and head(root) == before)


def test_save_pushes_with_message_and_author():
    root = make_wiki()
    check("save returns 0", save(root, origin_url(root)) == 0)
    url = origin_url(root)
    check("shelf saved to origin", "- [[A]]" in show(url, "main:wiki/index/concepts.md"))
    check("exact message", git(url, "log", "-1", "--format=%s", "main").strip() == SAVE_MESSAGE)
    check("author", git(url, "log", "-1", "--format=%an <%ae>", "main").strip()
          == "dino-bookkeeper <dino-bookkeeper@users.noreply.github.com>")


def test_save_refuses_other_changes():
    root = make_wiki()
    (root / "wiki/a.md").write_text("changed by mistake")
    check("refuses with 2, commits nothing", save(root, origin_url(root)) == 2 and not committed_since_start(root))


def test_save_retries_when_main_moved():
    root = make_wiki()
    other = clone(origin_url(root))
    add_page(other, "wiki/c.md", "C")
    commit_all(other, "a save lands meanwhile")
    push(other)
    check("save returns 0", save(root, origin_url(root)) == 0)
    check("new row saved", "- [[C]]" in show(origin_url(root), "main:wiki/index/concepts.md"))
    check("the other save survives", file_in(origin_url(root), "main:wiki/c.md"))


def test_save_refuses_on_a_checked_out_branch():
    root = make_wiki()
    git(root, "checkout", "-q", "main")
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        code = save(root, origin_url(root))
    check("save on a branch returns 1 and says why", code == 1 and "branch" in err.getvalue(), err.getvalue())
    check("nothing was written", "- [[A]]" not in (root / "wiki/index/concepts.md").read_text())


def test_save_refuses_when_head_is_ahead_of_main():
    root = make_wiki()
    url = origin_url(root)
    main_before = git(url, "rev-parse", "main").strip()
    (root / "wiki/sneaky.md").write_text("unreviewed")
    commit_all(root, "unreviewed work")
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        code = save(root, url)
    check("returns 2 and says why", code == 2 and "HEAD is not on main" in err.getvalue(), err.getvalue())
    check("origin main unchanged", git(url, "rev-parse", "main").strip() == main_before)
    check("nothing committed on top", git(root, "log", "-1", "--format=%s").strip() == "unreviewed work")


def test_save_works_when_head_equals_main():
    root = make_wiki()
    check("HEAD equals main, save returns 0", save(root, origin_url(root)) == 0)


def refuse_pushes(root):
    """Make origin accept fetches and refuse every push, so save() reaches its retry path."""
    hook = pathlib.Path(origin_url(root)) / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho refused by test >&2\nexit 1\n")
    hook.chmod(0o755)


def test_save_gives_up_after_the_tries():
    root = make_wiki()
    refuse_pushes(root)
    url = origin_url(root)
    main_before = git(url, "rev-parse", "main").strip()
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        code = save(root, url, tries=2)
    check("a remote that refuses pushes returns 1 after the tries",
          code == 1 and "gave up after 2 tries" in err.getvalue(), err.getvalue())
    check("origin main unchanged", git(url, "rev-parse", "main").strip() == main_before)


def test_save_cannot_fetch_main_returns_1():
    root = make_wiki()
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        code = save(root, str(fresh("nowhere")), tries=2)
    check("an unreachable remote returns 1 and says so", code == 1 and "could not fetch main" in err.getvalue(),
          err.getvalue())


def push_unreviewed_tag_named_main(root):
    """Push a tag called main at an unreviewed commit built on main. Returns that commit's id."""
    other = clone(origin_url(root))
    (other / "wiki" / "unreviewed.md").write_text("unreviewed")
    commit_all(other, "unreviewed work")
    git(other, "push", "origin", "HEAD:refs/tags/main")
    return git(other, "rev-parse", "HEAD").strip()


def in_main(url, sha):
    return subprocess.run(["git", "--git-dir", url, "merge-base", "--is-ancestor", sha, "refs/heads/main"],
                          capture_output=True).returncode == 0


def test_a_tag_named_main_is_never_fetched_instead_of_the_branch():
    root = make_wiki()
    url = origin_url(root)
    bad = push_unreviewed_tag_named_main(root)
    check("a normal save still succeeds", save(root, url) == 0)
    check("the tagged commit is not in origin main", not in_main(url, bad))
    check("the shelf was saved", "- [[A]]" in show(url, "refs/heads/main:wiki/index/concepts.md"))


def test_a_tag_named_main_is_ignored_on_the_retry_path_too():
    root = make_wiki()
    url = origin_url(root)
    bad = push_unreviewed_tag_named_main(root)
    other = clone(url)
    add_page(other, "wiki/c.md", "C")
    commit_all(other, "a save lands meanwhile")
    push(other)
    check("save through a refused first push returns 0", save(root, url) == 0)
    check("the tagged commit is not in origin main", not in_main(url, bad))
    check("new row saved", "- [[C]]" in show(url, "refs/heads/main:wiki/index/concepts.md"))


def test_save_commits_a_new_month_index():
    root = make_wiki()
    (root / "tools").mkdir()
    shutil.copy(pathlib.Path(__file__).resolve().parent / "sync_log_index.py", root / "tools")
    day = root / "wiki/log/2099-01-05.md"
    day.parent.mkdir(parents=True, exist_ok=True)
    day.write_text("# Log\n\n## [2099-01-05] ingest | A thing\n\nBody.\n")
    commit_all(root, "first day of a new month")
    push(root)
    url = origin_url(root)
    check("origin has no month index yet", not file_in(url, "main:wiki/log/2099-01.md"))
    check("save returns 0", save(root, url) == 0)
    check("new month index saved to origin", file_in(url, "main:wiki/log/2099-01.md"))


def test_exit_2_names_the_blocking_path():
    root = make_wiki()
    (root / "wiki/a.md").write_text("changed by mistake")
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        code = save(root, origin_url(root))
    check("exit 2 names wiki/a.md on stderr", code == 2 and "wiki/a.md" in err.getvalue(), err.getvalue())


def test_failed_push_never_prints_the_token():
    root = make_wiki()
    refuse_pushes(root)
    secret_url = "https://x-access-token:SECRETTOKEN@example.invalid/x.git"
    git(root, "config", f"url.{origin_url(root)}.insteadOf", secret_url)
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = save(root, secret_url, tries=2)
    text = out.getvalue() + err.getvalue()
    check("gives up with 1", code == 1, str(code))
    check("says the push was refused and that it gave up",
          "push refused (try 1 of 2)" in text and "gave up after 2 tries" in text, text)
    check("token absent from output", "SECRETTOKEN" not in text, text)


def test_outside_lists_only_other_changes():
    root = make_wiki()
    rebuild(root)
    check("bookkeeping alone is not outside", outside(root) == [])
    (root / "wiki/a.md").write_text("changed")
    check("page change is outside", outside(root) == ["wiki/a.md"], str(outside(root)))


VIEW = json.dumps({"name": "Concepts", "filter": [{"field": "type", "is": "concept"}]})


def add_view(root, vid="x", page="wiki/views.md", text=VIEW, front="", markers=None):
    f = pathlib.Path(root) / page
    f.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(f"<!-- generated:view-{i} -->\n<!-- /generated:view-{i} -->\n" for i in (markers or [vid]))
    if not f.exists():
        f.write_text(f"---\ntype: concept\ntitle: Views\ndescription: Views.\n{front}---\n\n{body}")
    else:
        f.write_text(f.read_text() + body)
    (pathlib.Path(root) / "design" / "views").mkdir(parents=True, exist_ok=True)
    (pathlib.Path(root) / "design" / "views" / f"{vid}.json").write_text(text)


def test_view_filled_and_idempotent():
    root = make_wiki()
    add_view(root, front="visibility: private\n")
    commit_all(root)
    check("rebuild lists the view page", "wiki/views.md" in rebuild(root))
    t = (root / "wiki/views.md").read_text()
    check("view rows written", "- [[A]] — About A." in t and "- [[B]] — About B." in t, t)
    commit_all(root)
    check("second run changes nothing", rebuild(root) == [])


def test_two_views_one_page():
    root = make_wiki()
    add_view(root, "x", front="visibility: private\n")
    add_view(root, "y", text=json.dumps({"name": "Y", "filter": [{"field": "title", "is": "B"}]}))
    commit_all(root)
    rebuild(root)
    t = (root / "wiki/views.md").read_text()
    x, y = t.split("generated:view-y -->")[0], t.split("generated:view-y -->")[1]
    check("both regions filled", "[[A]]" in x and "[[B]]" in x and "[[B]]" in y and "[[A]]" not in y, t)
    commit_all(root)
    check("second run idempotent", rebuild(root) == [])


def test_view_on_internal_page_hides_private():
    root = make_wiki()
    for n, v in (("P", "private"), ("I", "internal"), ("U", "public # open"), ("N", None)):
        add_page(root, f"wiki/{n.lower()}.md", n)
        if v:
            f = root / f"wiki/{n.lower()}.md"
            f.write_text(f.read_text().replace("---\n\n", f"visibility: {v}\n---\n\n", 1))
    add_view(root, front="visibility: internal # team\n")
    commit_all(root)
    rebuild(root)
    t = (root / "wiki/views.md").read_text()
    check("internal and commented public listed", "[[I]]" in t and "[[U]]" in t, t)
    check("private and unmarked pages hidden", "[[P]]" not in t and "[[N]]" not in t and "[[A]]" not in t, t)


def test_view_page_missing_markers_stops_before_writing():
    root = make_wiki()
    add_view(root, markers=["other"])
    commit_all(root)
    try:
        rebuild(root)
        check("missing markers raise", False)
    except ValueError as e:
        check("error names the view file", str(e).startswith("design/views/x.json:"), str(e))
    check("nothing written", git(root, "status", "--porcelain") == "")


def test_broken_view_file_stops_before_writing():
    root = make_wiki()
    add_view(root, text=json.dumps({"name": "X", "filter": [], "limit": 0}))
    commit_all(root)
    try:
        rebuild(root)
        check("broken view raises", False)
    except ValueError as e:
        check("error names the file", str(e).startswith("design/views/x.json:"), str(e))
    check("catalogue shelf not written either", git(root, "status", "--porcelain") == "")


def test_bad_bytes_in_a_view_page_name_the_file():
    root = make_wiki()
    add_view(root, front="visibility: private\n")
    f = root / "wiki/views.md"
    f.write_bytes(f.read_bytes() + b"\xff\n")
    commit_all(root)
    try:
        rebuild(root)
        check("bad bytes raise", False)
    except ValueError as e:
        check("error names the page", str(e) == "wiki/views.md: not valid UTF-8", str(e))


def main():
    print("rebuild_bookkeeping — rebuild, outside, save\n")
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    TMP.cleanup()
    if FAILED:
        print(f"\n{len(FAILED)} failed")
        sys.exit(1)
    print("\nall passed")


if __name__ == "__main__":
    main()
