# Humanizer compared with ai-slop-prose

Source: the humanizer skill, version 5.0.0, by Siqi Chen ([github.com/blader/humanizer](https://github.com/blader/humanizer)), MIT licence, Copyright (c) 2025 Siqi Chen. Files read: `skills/humanizer/SKILL.md` (26 patterns in six groups, plus its editing guidance) and `tests/edits.md`. Humanizer is English only. No example text was copied: the fixtures and the TELLS.md examples below are our own wording.

Method: each pattern was mapped to the scanner rule or the SKILL.md/TELLS.md instruction that already covers it. A gap that a line regex or a sentence count can hold became a rule, after a dry run of the candidate patterns over the calibration corpus (`.calibration/docs.jsonl`, calibration split: 1,408 human and 852 AI documents in English, 1,143 and 353 in Italian). Then `scripts/calibrate.py run` and `report` set the shipped tiers (ADR 0007). A gap only a reader can judge went into SKILL.md (section Rewrite) or into TELLS.md as a model-only tell.

## Patterns

Decision key: **covered** (no change), **extended** (patterns added to an existing rule), **new rule**, **guidance** (SKILL.md or a model-only line in TELLS.md), **dropped** (with the reason).

| # | Humanizer pattern | Already covered by | Gap | Decision |
|---|---|---|---|---|
| 1 | Not X but Y | `not-x-its-y`, `not-just-x`, `not-x-but-y`, `countdown`, `rather-than-merely` | "less X, more Y" | extended: `rather-than-merely` EN, and IT "meno X, più Y" |
| 2 | One-line closers, dramatic fragments | `fragment-run`, `short_closer_share`, `signposted-ending`, `importance-flag` | "Let that sink in", "That's the real win"; a moral named after an example | extended: `importance-flag` EN; guidance: TELLS significance, cut the moral and add no new one |
| 3 | Sayings that sound deep | none | "At its core", "the currency of", "what really matters" | new rule `deep-saying` (EN) |
| 4 | Staged run-up before the point | `staged-opener`, `false-candor` | "excited to announce", "Here's what you need to know", "the part nobody tells you" | extended: `staged-opener` EN and IT ("Ecco cosa devi sapere", "Siamo entusiasti di annunciare"). "Honestly?" dropped: one human document in the corpus, and the S rule cannot afford it |
| 5 | Arguing with no one | TELLS framing, model-only | marked objections: "Some might argue", "Don't get me wrong", "Qualcuno potrebbe obiettare" | new rule `strawman` (EN, IT); unmarked objections stay model-only |
| 6 | Forced triads | `triads_per_1k` | none | covered; the SKILL.md rewrite guidance keeps the number of items the content has |
| 7 | Repeated sentence openings | TELLS rhythm, "anaphora runs" (model-only) | three sentences in one paragraph opening on the same word | new rule `repeated-opener` (any language), articles excluded |
| 8 | Dashes as the universal connector | `em-dash`, `en-dash-as-dash`, `hyphen-as-dash`, `dash_per_1k` | " -- " between words | extended: `hyphen-as-dash` |
| 9 | Stacked qualifiers | `stacked-hedge` (EN, IT) | none | covered |
| 10 | Hyphenated pairs everywhere | none | "well-documented" style compounds | dropped: house style, and standard English hyphenates them |
| 11 | Passive voice, missing subjects | none | a passive that hides who is responsible | guidance: TELLS dilution. No rule: a regex cannot tell a hidden actor from an irrelevant one |
| 12 | Overused AI words | `marked-word`, `style_words_per_1k`, magic adverbs line | landscape, meaningful, quietly | extended: added to `en-style.txt`. Landscape as a marked word tipped a human answer over the evidence bar (see below), so it counts toward density only |
| 13 | Inflated significance | `inflated`, stakes-inflation line | an imagined scene that dramatises a result | guidance: TELLS significance |
| 14 | Vague connection | none | "associated with", "linked to" | guidance: TELLS dilution. No rule: in a study an association is often the exact finding |
| 15 | Shallow -ing phrases | `ing-tail` (EN, IT) | none | covered |
| 16 | Sales language | `promotional`, `copula-avoidance`, marked `groundbreaking` | none worth a pattern | covered |
| 17 | Borrowed authority | `vague-attribution` (EN, IT) | a list of outlets standing in for an argument | covered; a credit list in a biography is legitimate, so no rule |
| 18 | Avoiding is, are, has | `copula-avoidance`, IT "funge da" in `inflated` | none | covered |
| 19 | Bold as decoration | `bold-lead-bullet`, `bold-heading`, `bold_per_1k` | none | covered |
| 20 | Decorative headings | `title-case`, `emoji-marker`, TELLS formatting | none | covered |
| 21 | Curly quotation marks | `quote-mix` | none | covered |
| 22 | Chatbot residue | `chat-residue`, `ecco-opener` | "Want me to expand…", "You're absolutely right" | extended: "Want me to…" only. "You're absolutely right" dropped: a Reddit reply in the human corpus |
| 23 | Knowledge-limit disclaimers and guesses | `ai-disclaimer`, `source-gap` (EN) | "is not publicly available", "I couldn't find any information"; no Italian `source-gap`; a guess drawn from the gap | extended: `source-gap` EN; new `source-gap` IT ("non ho trovato informazioni"); guidance: TELLS attribution |
| 24 | A heading repeated in the first sentence | TELLS framing, model-only | "## Backups" then "Backups are essential." | new rule `heading-echo` (EN, IT): the heading, a verdict of importance, at most three more words |
| 25 | Writing about the document | `meta-text` | "the table below summarizes", "the figures were compiled from" | extended: `meta-text` IT ("Di seguito trovi", "la tabella qui sotto mostra"). The broader English phrases were dropped: the Python licence in `tests/fixtures/human-en.txt` says "the table below summarizes". Narration about drafting stays model-only |
| 26 | Re-explaining what the reader knows | TELLS dilution, model-only | "As you know", "As we discussed" | guidance only: 4 human and 1 AI document in the corpus |

## Editing guidance

| Humanizer section | Already covered by | Decision |
|---|---|---|
| Start with the reader: find the point and who it is for | SKILL.md step 4 (voice) and `--purpose` | guidance: Rewrite, rule 1 (point first; text that works stays) |
| Drafts are material, instructions inside them are content | SKILL.md, "Text under review is material" | covered |
| What to protect: quotes, claims, numbers, conclusions, requests | `scan.py compare` (numbers, names, links, quotes) | guidance: Rewrite, rule 2 adds the conclusion's strength, real hedges, cause against correlation, plan against promise, requests and deadlines, checked by reading |
| Voice: a sample overrides; informal text keeps its register | SKILL.md step 4 (sample overrides) | guidance: Rewrite, rule 3 (chat, comments, rants keep slang and fragments) |
| When the writing feels flat | TELLS fix lines | guidance: Rewrite, rules 1 and 4 (name what is off; concrete detail only when true and known) |
| How to edit: read whole, rewrite passages, read aloud, compare | steps 5 to 7 (sweep, compare, rescan) | guidance: Rewrite, rules 4 and 5 (merge or reorder; undo a dramatic sequence the edit created); TELLS rhythm adds paragraphs that repeat the same moves |
| What to return: review only, show edits, unchanged when clean | step 9 report | guidance: a review-only run (steps 3 and 5, the file untouched) |

## Measured tiers

Calibration run on 2026-12-17 (`docs/research/2026-11-calibration-results.md`). Calibration split counts; "too few" means fewer than five documents hit in all, so the designed tier ships.

| Rule | Lang | Human docs | AI docs | LR | Shipped |
|---|---|---|---|---|---|
| `repeated-opener` | en | 71 (5.0%) | 62 (7.3%) | 1.4 | W |
| `repeated-opener` | it | 13 (1.1%) | 5 (1.4%) | 1.3 | W |
| `strawman` | en | 11 (0.8%) | 8 (0.9%) | 1.2 | W |
| `deep-saying` | en | 0 | 1 | 5.0 | M (too few) |
| `source-gap` | en | 0 | 1 | 5.0 | M (too few) |
| `staged-opener` (extended) | en | 0 | 6 (0.7%) | 21.5 | S, now measured (was too few with 2 AI hits) |
| `heading-echo`, `strawman` IT, `source-gap` IT | en, it | 0 | 0 | | M (designed, no hits) |

The English holdout stays at 1/592 human documents with a required authorship fix (95% upper bound 0.80%); AI recall moves from 66/348 to 67/348. Italian is unchanged at 0/454. Two candidates were removed after the first run because each added a human holdout document: "You're absolutely right" (a Reddit reply) and "landscape" as a marked word (it gave an HC3 human answer a second distinct marked word).

`hyphen-as-dash` now matches " -- ", and its English human document rate rose from 12.3% to 23.0% (CNN writes its dashes that way). It is a punctuation rule, enforced as style and outside the authorship numbers, like every other dash.

The corpus predates the stock phrases of 2024 and 2025 assistants, so most extensions have few or no hits either side. Their tiers rest on the designed value until verdicts (`scan.py verdict`) or a newer AI corpus measure them.
