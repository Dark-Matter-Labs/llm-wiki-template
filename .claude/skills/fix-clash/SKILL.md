---
name: fix-clash
description: "Bring a waiting draft up to date when it clashes with the saved version, keeping both sides' work. \"fix the clash\", \"my draft can't be saved\", \"merge conflicts on <draft>\"."
---

# Fix a clash on a waiting draft

## Why this exists

Learned from Gurden, verified on 7 December 2026. In one week, four drafts clashed with the saved version while
they waited: imagination-wiki #47, indy-llm-wiki #894, georgia-llm-wiki #240 and oliver-llm-wiki #300. Each fix
took the same steps. Across all wikis, 47 saves in the 60 days to 7 December did nothing but settle a clash. Most
clashes sit in the overview and the month log list.

## Method

1. **Check the draft.** Run `gh pr view <n> --json mergeable,files`. If it is mergeable, say so and stop.
2. **Work in a separate copy.** Make a worktree on the draft's branch. Never work in a copy another chat uses.
3. **Bring in the saved version.** Run `git merge origin/main`.
4. **Settle each clashing file by its kind:**
   - **A generated file.** This covers the month log list (`wiki/log/YYYY-MM.md`), the catalogue, the
     `CLAUDE.md` context block and index counts. Never merge it by hand. Take the saved side. Then rebuild it with
     `sync_log_index.py`, `wiki_context.py` and `sync_index_counts.py`. Skip the rebuild where
     `design/bookkeeping.json` exists, because it runs after the save.
   - **A day log file.** Keep every entry from both sides. Never drop an entry. Never rewrite a past day.
   - **A page the draft rewrote,** usually the overview. Read what the saved side changed since the draft began:
     `git diff $(git merge-base HEAD origin/main) origin/main -- <file>`. Keep the draft's text. Then add back
     each change from the saved side: new sources in the details, new open questions, renamed links.
   - **A page both sides edited for different reasons.** Keep both edits. If they disagree on a fact, keep both
     and ask the owner.
5. **Run the checks.** Run `python3 tools/gates.py`. Run `python3 tools/quote_check.py --check` on each page you
   changed.
6. **Save to the draft.** Check the branch name. Commit the merge. Push once to the draft's branch.
7. **Confirm.** Check that GitHub now reports the draft as mergeable.

## Output

For each draft, say in plain words:

1. what the saved version had changed while the draft waited;
2. what you kept from each side;
3. anything you could not settle, as one question;
4. who saves it: the owner in a personal wiki, a second person in a shared wiki.

## Rules

- **Never lose the other side's work.** Nothing filed while the draft waited may disappear.
- **Never force-push, and never rewrite a draft's history.** Never open a new draft to escape a clash.
- **Never choose between two facts.** Keep both, and ask the owner.
- **Never save the draft as part of this,** unless the save-first rule covers it and the owner asked.
- **Never send anyone to github.com to merge.**

## Connections

`waiting`, `federation-waiting` and `work-through` find drafts that clash. `.claude/rules/pushing.md` says push once.
