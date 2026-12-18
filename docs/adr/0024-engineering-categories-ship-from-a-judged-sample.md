# Engineering categories ship from a judged sample

The code audit found what can be removed (dead code, duplication, wrappers) but not code that is hard to work with while every line is reachable. Five model-judged categories now cover that, each defined in `skills/ai-slop-audit/AUDIT.md` by the evidence that makes a finding real:

- `naming-drift`: one domain concept under several names across modules. Evidence: every name and location, and the reference name: the glossary entry, otherwise the dominant name and its count.
- `inconsistent-errors`: one kind of failure handled differently across modules (raised, logged and swallowed, returned as null). Evidence: each instance with its handling, and the convention: an ADR or other project document on error handling, otherwise the dominant handling and its count.
- `shallow-module`: a module whose interface is nearly as large as its body, so callers repeat logic it should own. Evidence: the interface beside the body, and each caller with the lines it repeats. It goes to design work as a `handoff` from the start.
- `unguarded-behaviour`: a function an entrypoint reaches whose tests catch no change to it. Evidence: the reach path, and a mutation run on that function with the tests that claim to cover it: zero killed mutants.
- `analyzer-debt`: an error that an analyzer the project configures (PHPStan, Psalm, tsc, ruff, eslint) reports in an audited file, at the configured level. Evidence: the analyzer's output; the analyzer decides.

None of them gets a code scanner rule: no line pattern or AST walk holds a concept, a convention or a reach path reliably.

## Decisions

- A category ships, meaning `plan` batches its findings, when a judged sample of at least 8 findings on real repositories measures its precision at 70% or more: the bar ADR 0010 sets for the scanner's M tier. Below it, or with fewer findings, it ships report-only: falsified, reported and kept in the ledger, never batched.
- The sample keeps counts only. The repositories are public and named with their commit in `docs/research/2026-12-engineering-precision.md`; no line of their code enters this repository. A user can measure on private code the same way and commit nothing but counts.
- Scan workers proposed the candidates from the category definitions; the main session judged each one by the category's evidence and the Falsify step's reasons, as an audit does. `unguarded-behaviour` was judged by mutation runs (`mutate.py` for Python and JavaScript, the same operator mutants plus a body that throws for PHP), `analyzer-debt` by reading each collected error against the code and the project's own setup.
- The December 2026 sample over pallets/flask, slimphp/Slim and axios/axios measured `inconsistent-errors` at 12 of 17 (71%), so it ships, but only where the project writes its convention down: there 7 of 7 held, against the dominant handling 5 of 10. A finding with no written convention (an ADR or a contributor rule on error handling) is report-only. `naming-drift` (3 of 13), `shallow-module` (3 of 7), `unguarded-behaviour` (6 of 18) and `analyzer-debt` (103 of 238) stay report-only.
- A difference in exception type alone, with every instance raised, is judged not real unless a project document sets the type: the failure is handled the same way. A rule the project writes down (axios's contributor notes require one error class, always with a code) is the convention, as an ADR would be.
- `analyzer-debt` skips the Falsify step. The analyzer, run at the level the project configures, is the project's own verdict (story 65): the audit collects it and never argues with it. What the sample measured is the install the analyzer ran in, which the setup-line rule below settles before a finding is filed.
- Two changes came from the sample. ruff runs with `--no-fix`, since flask's configuration sets `fix = true` and a plain `ruff check` would edit the audited files. An analyzer that cannot resolve the project's imports is checking an incomplete install: its errors in those files are one setup line, never findings. All 134 tsc errors collected from axios were of that kind (sub-projects whose own dependencies were not installed, and the implicit-any errors that follow).

## Considered options

- Shipping all five at once, as the scanner rules once did: rejected. A model-judged category has no frequency to calibrate against, only judged precision, and a noisy one floods the batches.
- Dropping the categories under 70%: rejected. Report-only findings cost the user one line each in the report, and the next sample can promote them; the spec allows either.
- Counting `analyzer-debt` as precise by definition, since the analyzer decides: rejected. The sample shows its precision is the precision of the audit's install: run outside the project's setup it collects errors the project never sees.
- One judge for proposal and verdict: rejected. Scan workers proposed, the main session judged, so a finding had to survive a second reading.

## Consequences

- `plan` batches `inconsistent-errors` findings measured against a written convention; the ones measured against the dominant handling stay report-only, so no batch asks the user to confirm a convention first.
- A category is promoted or demoted only with a new sample in the research note; `tests/test_audit_categories.py` reads the note's counts and fails when AUDIT.md's report-only marks disagree with them.
- The sample is small (three repositories). A second judge re-read it blind and agreed on 52 of 55 model-judged findings (Cohen's kappa 0.89); with the disagreements resolved, `naming-drift` fell from 4 to 3 of 13 and `inconsistent-errors` held at 12 of 17, so no status changed (`docs/research/2026-12-second-judge.md`). `analyzer-debt` measured after the setup rule would read 103 of 104, nearly all one Psalm rule in one repository; it needs a sample over more projects and analyzers before it ships.
