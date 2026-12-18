# The code scanner's tiers come from judged precision, not from how AI-typical a pattern is

`skills/ai-slop-audit/scripts/codescan.py` finds mechanical slop in Python (with `ast` and `tokenize`) and in JavaScript and TypeScript (with regexes over the code a small lexer leaves): placeholders, comments that restate the next line or narrate an edit, catch blocks that only rethrow, swallowed broad exceptions, runtime type checks that repeat an annotation, forwarding wrappers, `if c: return True else: return False`. As in ADR 0003, the scanner finds candidates and the audit judges them. A tier says how often a hit turns out to be real when someone reads it: S at 90% and M at 70% of at least 8 hits judged in that language, W below or with fewer. Verdicts live in `PRECISION` in `scripts/calibrate_code.py`, per rule and language.

The prose rule (ADR 0007) measures authorship evidence: a pattern earns a tier when it is rare in human text and common in AI text. That is the wrong question for code. Slop is complexity the behaviour does not need, whoever wrote it, and a catch that only rethrows is as useless in a human file as in a generated one. The calibration showed it: on 1,000 human files per language (CodeMirage, GitHub code cleaned in May 2022), 1,200 files per language from ten 2025 models and 212 files from Sonnet 5.5, no rule reached a likelihood ratio of 20, and most stayed under 3.

## Findings that shaped the rules

- Sonnet 5.5 writes almost none of the classic tells: no restating comments in 93 parsed Python files (3.9% of human files, 8.5% of 2025-model files), no forwarding wrappers, rethrows or placeholders. Asked to write a file from a description, a frontier model now produces code that looks like 2022 human code on these patterns. Its slop sits in design (options, fallbacks, validation nobody needs), which the audit's reach paths judge and a regex cannot.
- `changelog-comment` first matched "Modified BSD License" and "Fixed header on scroll" (0 of 5 hits real). It now matches only narrated edits ("Updated to…", "Now uses…"), which no file in the corpora contains; it keeps its designed tier until verdicts exist.
- 12.6% of the human Python files are Python 2 and do not parse; they are left out rather than guessed.
- A model that recognises a seed file recalls it: 47 of 260 Sonnet files matched their seed on more than half their lines (one reproduced a Bitcoin Core licence header). They are set aside as human code, as CodeMirage does with its BLEU cap.

## Considered options

- ADR 0007's likelihood-ratio tiers: rejected for the reason above; with them every rule but two fell to W, and slop-guard would have stayed silent on code.
- A larger frontier sample (1,800 files across Opus, Sonnet and Haiku): deferred. 260 Sonnet generations cost $27 in API-equivalent usage, four times the estimate, because of `@path` attachments and cache writes; the script now neutralises `@` and turns caching off.

## Consequences

- Rates and likelihood ratios stay in `docs/research/2026-11-code-calibration-results.md` as context: they say where today's models differ, not whether a hit is real.
- ADR 0018 adds per-user learning on top of these shipped tiers: an audit's judged hits go into the user's own log, and after 30 verdicts a rule's tier follows them on that machine.
- Eight verdicts per rule and language is the minimum for S or M, enforced by a test on the shipped calibration file. A rule's precision does not carry from one language to another: the same regex meets other idioms, licence headers, IDE stubs and framework conventions in each. The first verdicts were pooled across Python and JavaScript; re-judged per language, rules the corpus holds too few hits of (`placeholder` in JavaScript, `catch-rethrow` in JavaScript, `changelog-comment`, `emoji-output`) ship at W until judged hits or the user's own verdicts (ADR 0018) move them. Every pair below 8 judged hits has had all its corpus hits judged (December 2026: `swallowed-exception` in PHP 2 of 4 real, `annotated-type-check` 1 of 1, `bool-return` 1 of 1 in JavaScript and 5 of 5 in PHP), so the corpus can move none of them; no tier changed. A second judge then re-read 171 of the judged hits blind (`docs/research/2026-12-second-judge.md`): it agreed on 138 (Cohen's kappa 0.51, mostly on whether a service method that only delegates is a wrapper), and the resolved verdicts moved three counts and no tier. More verdicts, from audits or slop-guard sessions, go into `PRECISION`, then `calibrate_code.py report` and `release.py --sync`.
- The next corpus for frontier slop is agent patches against human patches for the same task (SWE-bench-style), where design-level slop shows up.
