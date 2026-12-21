<!-- Moved word for word from CLAUDE.md on 2026-10-13 so it is read when needed, not on every turn.
     CLAUDE.md keeps every rule as a short line and points here for the reasons and the detail. -->

# The index and the log in full

Read this before editing `wiki/index.md`, a shelf, or the log.

## The two navigation files

**`wiki/index.md`** — the **router**, not the catalogue. Sections, counts, and a pointer
to each shelf. The catalogues live under **`wiki/index/`** and are loaded one at a time,
only when a question is squarely in that section. Each wiki has its own set of shelves.

Tiered on 2026-08-23. `index.md` had reached ~55k tokens and was read before every
operation, against a corpus whose median page is ~1.5k: routing cost more than reading
thirty pages, and the map was growing as fast as the territory. The router is now ~9k.
In the source wiki it had grown back to 47.8 KB by 2026-11-11, through long inline rows. Four sections moved to
shelves and it went to 4.1 KB. A wiki may cap its router with `index_router` in `design/budgets.json`, checked
by `tools/check_budgets.py`.

**Retrieval order — search, then graph, then read:**

1. `python3 tools/search.py "<question>" --top 12` — ranks title/tags/description above
   body, so the top hits are the pages the question is *about*. ~1k tokens.
2. `export/wiki.json` for the second hop — `inbound_links`/`outbound_links` make a page's
   neighbourhood a lookup rather than another search.
3. Read the shortlist in full.

**Never load pages in order to decide which pages to load.** Context is for reasoning over
candidates; traversal is for finding them. A query should touch well under 30k tokens of
corpus.

**You update the catalogues on every ingest** — a new page's row goes on its shelf, and the
counts on the router are computed by `tools/sync_index_counts.py`, never typed.

**Live wikis.** A wiki is live when `design/bookkeeping.json` exists. In a live wiki, `tools/rebuild_bookkeeping.py`
rebuilds the catalogue, the month log indexes and the `CLAUDE.md` context block after each save. Do not edit these
generated regions by hand. A proposal may not edit them, and `tools/check_bookkeeping.py` checks this. Write a
one-line `description` on each page instead, and the catalogue follows from it. A page's `type` or `status` places it
where `design/bookkeeping.json` has a region for it. Where it has none, set `shelf:`, or the check fails.
Set `shelf: <region>` to place a page on another shelf. Set `shelf: none` to keep it off the catalogue.
Do not run `sync_log_index.py` or `wiki_context.py` in a live wiki. They write nothing there.

**Saved views.** In a live wiki (`design/bookkeeping.json` exists), a saved view is a list of pages that the rebuild keeps current. Use one when the owner asks for a list.
The list can be "all held commitments" or "questions waiting for a first answer".

- Turn the owner's request into one file in `design/views/`. Name it `<id>.json`, with only a-z, 0-9 and hyphens.
- Set `name` and `filter`. Optionally set `page`, `sort`, `show` and `limit`. `page` defaults to `wiki/views.md`.
- Use only these filter tests: `is`, `is_not`, `one_of`, `missing` and `has_tag`.
- Give each condition one `field` and one test.
- In the same proposal, add the view's empty markers to its page.
  Write `<!-- generated:view-<id> -->` and `<!-- /generated:view-<id> -->`, each alone on its line.
- Never edit inside a view's markers. The rebuild fills them after each save.
- A view lists only pages that its own page may name, under the same tier rule as links.
- Keep a view on a private page unless the owner asks otherwise. A tier change on a listed page reaches the shared version before the next rebuild.
- If `wiki/views.md` is missing, create it with page details and a tier. Make the tier private unless the owner says otherwise.
  Set `shelf: none`. Link to it from the router.
- Make sure the views page's own `type` does not match its filters. Otherwise it lists itself.
- A change to a filter alone shows after the next save that touches a page.
- To retire a view, delete its file and its markers in one proposal.
- Read the line `view: <id> matches N pages` in the proposal check. Confirm that N is what the owner expects.

Example, `design/views/commitments-held.json`:

```json
{
  "name": "Commitments we hold",
  "filter": [{"field": "type", "is": "commitment"}, {"field": "state", "is": "held"}],
  "sort": {"field": "until", "order": "ascending"},
  "show": ["until"]
}
```

**`wiki/log.md`** — the log's **index**. The entries themselves live in **one file per day**
at **`wiki/log/YYYY-MM-DD.md`** (e.g. `wiki/log/2026-08-13.md`). **Append every new entry to
today's file**, creating it (with the same header as the others) if it is the day's first entry,
then run `python3 tools/sync_log_index.py` — it regenerates the month index at
`wiki/log/YYYY-MM.md` from the day files, so the new day's row is never hand-typed and never
forgotten (it was, twice, before this existed — see `wiki/log.md`). Never rewrite past days —
corrections are appended as new entries. To read "the log", read today's file first, then walk
back through the month index.

Per-day, not per-month, since 2026-08-13: a month file is one append point, so two sessions working
on the same day collide every time — that conflict was resolved by hand five times before the split.
July 2026 and earlier remain single month files and were not retrofitted.

Every ingest, query, and lint pass gets one entry. Start each entry with a consistent prefix so
it stays greppable:

```
## [YYYY-MM-DD] ingest | Source Title
## [YYYY-MM-DD] query  | The question asked
## [YYYY-MM-DD] lint   | Health check
## [YYYY-MM-DD] rebuild | Derived-artifact build/rebuild (e.g. the SRPM, a published page)
## [YYYY-MM-DD] repair  | A defect fixed — the artifact restored, not advanced
```

**`rebuild` vs `repair` — the distinction matters, so keep it honest.** A `rebuild` *advances* the
artifact: a new version, a new capability, content it did not carry before. A `repair` *restores* it
to what it should already have been: a regression, a record lost in a previous rebuild, a wrong
figure, a broken link, a defect an audit found. Work that does both is logged as `rebuild`, with what
it repaired named inside the entry.

The point of the split is that **the correction rate becomes visible without a metacognition pass**.
So say plainly whose defect it was — a repair of the model's own earlier error reads `repair | …
(mine)`. A high repair count is not a failure; a repair count hidden inside `rebuild` is. Split
proposed by the 2026-08-13 metacognition pass and adopted the same day, when 74 of August's 184
entries were `rebuild` and nobody could tell how many were advances.
