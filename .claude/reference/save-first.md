# Save first, undo later: switching it on

Shared on 9 December 2026, after a two-week pilot in four personal wikis (indy, robyn, prateek and gurden, from
25 November). The design is indy-llm-wiki#834. Gurden chose to offer it to every personal wiki on 9 December 2026.

This file does nothing by itself. Save first is on in a wiki only when that wiki has `.claude/rules/save-first.md`.
`finishing.md` already says that file replaces its "Shall I merge this?" step.

## Who may switch it on

- **A personal wiki (`role: spoke`) only.** A commons keeps a second person. Never switch it on there.
- **Only on the owner's yes, in their own chat.** A weekly update never switches it on. Neither does Gurden.

## Switching it on

1. Ask the owner once, in plain words: "Your wiki can save the changes you ask for by itself, once the automatic
   checks pass. You can say 'undo that' at any time. Shall I switch it on?"
2. On a yes, check that GitHub can save by itself here:
   `gh api repos/<owner>/<repo> --jq .allow_auto_merge` must answer `true`.
3. Check that the checks must pass first:
   `gh api repos/<owner>/<repo>/rules/branches/main --jq '[.[].type]'` must include `required_status_checks`.
4. If either check fails, stop. Tell the owner which setting is missing, and tell Gurden. Do not switch it on.
5. Copy the block under "The rule" below into `.claude/rules/save-first.md`, unchanged.
6. Add a log entry with the owner's yes and the date.
7. This touches machinery, so propose it and ask "Shall I merge this?". It is the last change that asks.

## The rule

```markdown
# Save first, undo later

This wiki's own rule, switched on by its owner. The steps and the undo are in `.claude/reference/save-first.md`.

**In this wiki, a change the owner asks for saves itself once GitHub's checks pass.** Push once, open the
proposal ready (not as a draft), then turn on saving: `gh pr merge <n> --auto --merge`. In a cloud chat, where `gh pr`
is refused, use `gh api -X PUT repos/<owner>/<repo>/pulls/<n>/ccr/auto_merge -f merge_method=merge`.
Then say in one plain line what was saved, ending: "Say 'undo that' to reverse it."
For these saves, this replaces the "Shall I merge this?" step in `finishing.md`.

**These still ask first, with "Shall I merge this?":**
- a change that widens who can read a page: `visibility` away from `private`, or `shared_with:`;
- removing a page, a section of a page, or anything in `raw/`;
- this wiki's machinery: `CLAUDE.md`, `.claude/`, `tools/`, `.github/`, `design/`;
- anything that reaches other people: a contribution, a message, a publish to `docs/`;
- budgets, commitments of time or money, claims about a named person, contested pages, and pages that close a decision;
- `wiki/crm/`.

**Undo.** On "undo that", "undo the <subject> change" or "what did you save today?", read the reference file first.
```

## Undo

- "Undo that" reverses the last save in this chat, with a reverting proposal that saves itself the same way.
- "Undo the <subject> change" finds a save by its subject in the day's saved proposals.
- "What did you save today?" lists the day's saved proposals, one line each.

## Stop and look

If more than one save in ten is undone, stop saving by itself and tell the owner and Gurden.

## Drafts that still wait

Save first does not reach the "ask first" list, so those drafts still wait for a yes. In the pilot, one wiki held
14 of them, the oldest nine days old. The Monday list (`tools/waiting.py`) names drafts that have waited over three
days. The owner can say "work through the list" to take them one at a time.

## Switching it off

Remove `.claude/rules/save-first.md`, with the owner's yes, and log it. Every change then asks again.
