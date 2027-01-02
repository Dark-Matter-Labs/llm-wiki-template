<!-- Moved word for word from CLAUDE.md on 2026-10-13 so it is read when needed, not on every turn.
     CLAUDE.md keeps every rule as a short line and points here for the reasons and the detail. -->

# The core operations in full

The table of what to run when, and the notes on the site, the Axioms Register and the CRM.

## The core operations

You have skills in `.claude/skills/`. Read the relevant SKILL.md before running one.
In plain-English terms, here is when each fires:

| The owner says something like…                     | You run   |
| -------------------------------------------------- | --------- |
| "add this", "ingest", "here's a new report"        | `ingest`  |
| "what does the wiki say about…", "find", "compare" | `query`   |
| "check the wiki", "is it healthy", "clean up"      | `lint`    |
| "run the weekly check" (where this wiki has the skill; it needs the whole `raw/` library on this machine) | `weekly-check` |
| "catch me up", "what's new", "weekly summary" (read the latest Thursday digest in `wiki/digest/` first: `tools/weekly_digest.py` has counted the week) | `brief`   |
| "I have a new idea / project", "help me think"     | `office-hours` |
| "do deep research on…", "research this properly"   | `deep-research` |
| "sharpen this", "test my idea", "make this defensible" (questions only, no answers) | `office-hours`, sharpen mode |
| "set up a wiki for X", "onboard a new option", "Santiago needs its own wiki" | `onboard` |
| "is this ready to publish / share externally"      | `publish-check` |
| "publish this as a web page", "make a shareable link", "put this on the site" | `publish-web` |
| "challenge this", "run the joker", "what's the counterposition", "steelman the opposite" | `joker` |
| "run the weekly reflection", "what deviated this week" (by hand — the Friday job was deleted 2026-09-18) | `reflect` |
| "how am I using this", "metacognition", "usage patterns" | `metacognition` |
| "what's the gravity / trajectory of the repo", "where does this sit relative to the repo" | `gravity` |
| "make that a skill", "learn this pattern" (asks you to verify before creating) | `make-skill` |
| "run a delta", "measure this against the wiki", "where does this sit / move us", "diff this paper against our position" | `delta` |
| "share this with the team", "contribute this", "propose this to the commons" | `contribute` |
| "share this with Michelle", "send this page to <person>" (one person's own wiki, private) | `contribute`, with `--to-person` |
| "add a contact", "log that meeting", "met X today", "what follow-ups are due", "who do we know at…", "who haven't we spoken to", "funder pipeline", "prep me for my meeting with…" | `crm` (with `tools/crm.py`) |
| "does anyone on the team know X?", "share X's card with the team", "stop sharing X" | `crm` (with `tools/who_knows.py`) |
| "check new requests", "assess this request", "what came in for Indy" | `inbound` (private; drafts only, never sends) |
| "find leads", "lead generation", "who should we approach about…", "who funds…" | `leads` |
| "cross-check this", "get a second opinion", "what would another model say" | `lint`, "A second model's read" |
| "run the luck generator", "who should I talk to", "who's worth a conversation" | `luck` |
| "what don't we know", "what's unanswered", "what is the wiki waiting on" | `open_questions.py`, then `inquiry` |
| "what patterns are emerging", "meta patterns", "what haven't we named yet" | `patterns` |
| "what's waiting for me", "what needs me", "anything outstanding" | `waiting` |
| "ai detox", "make this sound human", "take the AI out of this" | `ai-detox` |
| "copywriting critic", "fix the copy", "check the headings", "write the definition", and before writing any words a reader sees | `copywriting-critic` |
| "dm style", "in our voice", "make this sound like DM" (Dm wikis only) | `dm-style-guide` |
| "xCO voice", "in xCO's voice", "xCO tone" (and anything written for or as xCO) | `xco-voice` |
| "did anything get lost", "check parity" — **and automatically on every rebuild** of an artifact with a countable record set | `.claude/reference/rebuild-parity.md` |
| "do the call notes", "file my call notes", "here are the notes from the call" | `call-notes` |
| "file this everywhere", "put this in my wiki and the team wiki" | `file-everywhere` |
| "work through the list", "keep going", "just do what's next" | `work-through` |
| "fix the clash", "my draft can't be saved", "merge conflicts on <draft>" | `fix-clash` |
| "update the overview", "the overview is out of date" — and when lint names overview drift | `overview-refresh` |
| "update my commitments", "that's done", "what am I on the hook for" | `my-commitments` |
| "from now on…", "always…", "make that a rule", "what rules have I set" | `rulings` |
| "clear the validation backlog", "what needs my sign-off", "take this to the team" | `validation` |
| "rename this", "it's now called X", "is the name right everywhere" | `rename` |
| "update the live page", "fix the page on the site", "it looks wrong on my phone" | `live-page` |
| "are my sources still current", "has this page changed", "refresh the sources" | `lint`, "Sources that changed" |
| "something leaked", "remove this everywhere", "retract this", "I pasted a password" | `retract` |
| "run the INO check", "is this inquiry-native", "does this know what it's testing" — and before a theory of change, proposal, brief, deck or published page leaves the wiki | `ino-check` |
| "refresh the lens", "the lens doesn't show my new page", "relock the lens" | `lens-refresh` (only in a wiki with a lens) |
| "set up my customisations", "use Rooms in my wiki", and when `waiting.py` names a customisation | no skill: take one `wanted` entry in `design/customisations.json` per proposed change, follow its `setup` line with this wiki's own pages, never open another wiki's lens settings, then set its `state` to `done` |
| "make a pre-read for…", "a one-pager for…", "brief them before Thursday" | `pre-read` |
| "add this style guide", "capture our visual guide", "which style guide do we use" | `visual-guide` |
| "help me imagine", "what could this be", "I don't know what I want yet", before designing | `imagine` |
| "design this", "make the page or cards", "make it look good", "it looks too AI" | `design-brief` |
| "review this design", "does this look AI-made", "is this on brand" | `design-brief`, "The critic" |
| "am I over-reading this", "is this extrapolation" — **and automatically whenever the wiki's analysis sits beside someone else's document** | `.claude/reference/source-proportion.md` |

Published web pages live in `docs/` and are served by GitHub Pages at
`https://dark-matter-labs.github.io/indy-llm-wiki/` (styled with the xCO design system).

**The Axioms Register (`wiki/axioms.md`)** is the living register of the corpus's foundational
assumptions — each with a claim, its logic chain, dependencies, and an honest evidence status
(`evidenced | assumptive | contested`; `assumptive` is legitimate). The `joker` skill reads it to
find the orthodoxy it challenges; the `reflect` skill checks whether the week's work moved an axiom;
keep it in step with [[The Core Assumption Chain]] (the narrative build-out of the same spine).

**The CRM (`wiki/crm/`)** is the relationship layer — contacts and accounts as private entity
pages with a dated interaction log and the `[[link]]` graph as the relationship map; `wiki/crm/roster.md`
is its catalogue. Run the `crm` skill for it. **It is the most sensitive data in the repo and is
ALWAYS `visibility: private`** — never public/unlisted, never published or exported, never in the
shared mirror. Calendar integration is **read-only** (log meetings, pre-meeting briefs) and excludes
personal events; writing to the calendar needs the owner's explicit per-action approval. Never fabricate
relationship state (`unset` when unknown).

If intent is ambiguous, ask **one** short clarifying question, then proceed.
