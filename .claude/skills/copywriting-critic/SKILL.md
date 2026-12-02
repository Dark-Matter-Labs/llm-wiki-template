---
name: copywriting-critic
description: "Write and check the words a reader will see, before writing or changing any: a page, card, chart, label, toggle, button, slide or definition. \"copywriting critic\", \"ux copy\", \"fix the copy\", \"check the headings\", \"write the definition\", \"why does this read badly\"."
---

# Copywriting critic

## Why this exists

Made by Prateek in the Ocean Studio wiki on 27 November 2026, after many corrections to the copy of its pages.
He suggested it for every wiki. This is the general version. Ocean Studio keeps its own, with its Notion and design
rules.

It is the one place to read before writing words a reader will see. Use it with `ai-detox`, which removes machine
tells, and with `xco-voice` for anything written as xCO, where this wiki has it.

## The rules it gathers

| file | what it holds |
|---|---|
| `.claude/rules/ux-copy.md` | Prateek's ten rules for titles, headings and labels, and Gurden's notes on where they apply |
| `.claude/rules/plain-register.md` | Gurden's plain register and suggested-change rules |
| `.claude/reference/rules-in-full.md` | how the plain register sits beside `ai-detox` |

Those files hold the words as given. Where this skill and a rules file disagree, the rules file wins. Then fix this
skill. The rules below come from Prateek's copy rules in the Ocean Studio wiki. Each rule appears once.

## When it fires

- Before you write or change a page a reader will see: a wiki page, a published page, a slide, a deck or an artifact.
- Before you write a heading, label, toggle, button, chart title, tile or key.
- Before you write or change a definition.
- When someone says a line reads badly, or asks "what is it?".

It does not govern skill files, rule files or other instructions for Claude.

## Method

Work in this order. Do not polish sentences before the structure holds.

1. **Name the job and the page type.** Say in one sentence what the page asks of its reader and why. Write every line
   to serve that. Then name the type:
   - A **brief or pack** speaks to its reader and asks something of them.
   - A **method or reference page** is neutral. It describes. It never addresses the reader or the reader's task.

   Do not mix the two types on one page.
2. **Gather the source's own words.** Take the agreed wording, the invitation, the terms of reference or the register,
   word for word. Do not paraphrase a clear source into a vaguer line. Do not cut what it names, such as who convenes
   and who attends. Keep precise terms and every hedge.
3. **Fix the structure.** Decide the blocks, their order and their labels. Merge blocks that carry the same facts. If
   several lines read badly, look for the structural cause first.
4. **Write the sentences.** Apply the rules below.
5. **Check.** Run the checks at the end of this file. Say that you ran them.

## Headings, labels, toggles and buttons

Prateek's ten rules are in `.claude/rules/ux-copy.md`. These add to them:

- **The first two words carry the meaning.** "Primary", not "Chains placed under it on the map".
- **Name what is counted, in a word or two.** "11 chains", not "11". Say how a count is made in one definition, not in
  the label.
- **Label every block literally.** A reader knows what a block is before reading it.
- **A description sits under its title.** The line that says what a card or section is goes directly under the
  heading, not as the body's first sentence.
- **A lead states the section's intent**: why it is there and what it asks of the reader. It never repeats what the
  reader can already see, such as the titles of the cards below it.
- **Define each term once.** Put the definition in one place, above what it defines: a key, a lead or a glossary term.
  Never repeat a label or its definition on every card, tile or row.
- **A toggle names what it reveals.** "Confidence rules", not "Show details". A button is a verb and a noun.
- **No internal names.** No file, tab, code, view or working name the reader has not met. Name the thing itself, or
  link straight to it.

## Charts and counts

- **A chart's subtitle states the measure, the place and the period.** "Modelled recovery time, years, Greater North
  and Baltic Seas, 2026 scenario".
- **A chart's title on a method or reference page stays neutral.** In a brief it may state the finding. Then it says
  "modelled" or "estimated" where that applies. A modelled result must never read as verified.
- **Give the denominator for a share.** "62% of mapped seagrass area", not "62%".
- **Use one name for a metric everywhere**: tile, axis, tooltip and text.

## Sentences

### The answer comes first

- **Say what it is, in the first words.** "Time commitment: 4–6 hours", not "Everything here…" or "This pack holds…".
- **The first five words carry the most important fact.**

### Describe, do not argue

- **State what the thing is and how it was made.** Leave the case-making to the material.
- **Each sentence states one fact.** Make no claim that it matters. Do not persuade.
- **Authority comes from citation, not adjectives.** Name the standard. Do not call a method "robust" or "rigorous".
- **State the one departure from the standard**, with its reason, in one line. Then stop.

### Every noun can be checked

- **Use nouns a reader can check**: a service, a measure, a source, a count.
- **No metaphors that sound plain but say nothing precise**, such as "working as a system" or "spreads beyond any one
  owner".
- **Every "it", "this" and "they" names something** in the sentence before. Recheck after you move a sentence.
- **Qualify what you name.** When a line names something the reader has not met ("a shared paper"), add the few words
  that say what it is, who makes it and what it is for.
- **Numbers carry their unit and their basis.** "€35–77 m a year", "62% of mapped area". A model's number says it is
  modelled or estimated.

### Questions

- **Questions ask for judgement.** Ask open questions (what, where, how, which) that draw reasons, not yes or no.

## Definitions

Prateek's rule (27 November 2026):

- **A definition names the kind of thing and what distinguishes it from others of that kind.**
- **Use the field's own terms, in one sentence.**
- **Give no justification.** No "because" clause. No stacked colons.
- **When the term is the house's own**, borrow recognised wording from an authority, such as IPBES or the OECD, and say
  so.
- **Use the agreed wording where it exists.** Read where this wiki keeps it before you write, change or compare a
  definition. If this wiki has `tools/check_definitions.py`, run it.

Rejected by Prateek:

> Systemic value: the benefits the seas give everyone by working as a system, which no market or budget books ...
> because harm there spreads beyond any one owner.

Better:

> Systemic value: the non-market contributions of the seas to quality of life, comprising ecosystem services,
> dependent public goods and the existence value of marine life.

The first names no kind of thing, argues with "because", and rests on two metaphors. The second names the kind
("non-market contributions"), lists what it comprises, and uses the field's terms.

## The whole page

- **Say each thing once.** No two blocks with the same dates, times, figures or facts. Merge them.
- **Cut filler and process.** No "Everything you need is linked here". No decision notes. No history of how a page was
  made.
- **A method states its limits.** Say what is not established, not reviewed or not sourced, in plain words, near the top.

## Suggested changes

When you propose a change to someone else's wording, follow `.claude/rules/plain-register.md`. Show the change as a
provisional block. Keep the current wording visible. Only a named person adopts a change.

## Approved example

Prateek called this paragraph "excellently written" (27 November 2026):

> Systemic value is assessed qualitatively. Each chain records the ecosystem services, public goods, species and
> habitats its harm degrades. Where one exists, it shows a physical measure and its source. Ecosystem services follow
> CICES, the classification used in the UN ecosystem accounting standard (SEEA EA). Public goods, species and habitats
> are added because those accounts leave them out.

- The first five words give the answer: how systemic value is assessed.
- Each sentence states one fact. None says the method matters.
- Every noun can be checked: services, a measure, a source, a standard.
- The authority is the named standard, not an adjective.
- The last sentence states the one departure from the standard, with its reason. Then the paragraph stops.

## Before and after

| before | after | rule |
|---|---|---|
| "Everything here is what you need for the session" | "Time commitment: 4–6 hours" | say what it is first |
| "Chains placed under it on the map" | "Primary" | first two words |
| "11" | "11 chains" | name what is counted |
| "Show details" | "Confidence rules" | a toggle names what it reveals |
| \* "How the model works" | "Model method" | no narrative heading |
| "Method and sources" (a tab name) | a link to the page itself | no internal names |
| \* "It covers the eight keystones" (after a moved sentence) | "The model covers the eight keystones" | name the "it" |
| \* "We will share a paper" | "We will share a two-page paper the studio writes before the session" | qualify what you name |
| "62%" | "62% of mapped seagrass area" | give the denominator |
| \* "Is the approach right?" | "Which pressures should the approach treat as starting beyond these seas?" | questions ask for judgement |

Rows marked \* are Claude's illustrations. The others come from Prateek's comments and rules in the Ocean Studio wiki.

## Checks

Run these before you show any page, screenshot, slide or proposal:

1. Run `python3 tools/check_titles.py <page>`. It reads a wiki page's headings, or a published page's headings,
   toggles, buttons and labels. Fix what it finds first. A question page keeps its question as its title
   (`ux-copy.md`), so ignore that one flag there.
2. Read each heading, label, toggle and button on its own, as if only its first two words were visible. Rewrite any
   that fail.
3. Read every heading and label against Prateek's ten rules. The tool catches only narrative openings, question marks,
   full stops and capitals.
4. Read every line against the sentence, definition and whole-page rules above.
5. Run `python3 tools/check_prose.py` (the mechanical half of `ai-detox`).
6. Say which checks you ran, and what you did not check.

## Hard rules

- Keep Prateek's and Gurden's rules word for word. Never soften them.
- Never paraphrase a clear source into a vaguer line. Never drop a hedge.
- Never let a modelled number read as verified.
- Never show a page before the checks above have run.
- Never adopt a suggested change for a person. Only a named person adopts one.
