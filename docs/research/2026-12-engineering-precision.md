# Judged precision of the engineering categories

Measured 2026-12-17 for ADR 0024. Each of the five model-judged categories of ai-slop-audit (`naming-drift`, `inconsistent-errors`, `shallow-module`, `unguarded-behaviour`, `analyzer-debt`) was run on three public repositories, one per language the audit reads. This note keeps counts only: no line of the sampled code is in this repository, and a user can repeat the method on private code and commit nothing but the counts.

## Method

- Each repository was shallow-cloned at the commit below into a scratch folder outside this repository, and its development tools were installed from its own manifest (`uv sync`, `composer install --no-scripts`, `npm ci --ignore-scripts`).
- Candidates: one scan worker per repository read every source module against the category definitions in `skills/ai-slop-audit/AUDIT.md`, applied the Falsify step's reasons itself and returned the findings an audit would report. The main session then judged each one by the category's evidence: a finding is real when the evidence holds on a full reading of the code and none of the Falsify step's reasons applies. Precision is real findings over judged findings.
- `unguarded-behaviour`: each candidate was judged by a mutation run on that one function with the test files that claim to cover it; real means zero killed mutants. Python ran `mutate.py run --function`, JavaScript `mutate.py run --lines`, PHP the same operator mutants applied by a scratch driver plus one mutant whose body only throws (the audit's in-memory fallback, since `mutate.py` does not read PHP).
- `analyzer-debt`: every analyzer the project configures ran through its own install with only the output-format flag added (and `--no-fix` for ruff). Each collected error was judged real when its message is true of the code and the project's own setup would report it, not an artefact of the audit's install.
- Judging rules settled during the sample: a difference in exception type alone, with every instance raised, is not an inconsistency unless a project document sets the type; a name that only a comment uses, a local variable's name, or a stale comment is not naming drift; callers that repeat a branch around a deep module are duplication, not a shallow module.
- A category ships when at least 8 findings are judged and 70% or more are real (ADR 0010's M bar).

## Repositories

| repository | language | commit | analyzers configured |
|---|---|---|---|
| pallets/flask | Python | `49943b5a94413a530761350f04e896f76e8d620e` | ruff 0.16.0 |
| slimphp/Slim | PHP | `7b020de7d22e511414fe69c7c3af913c049f6075` | PHPStan 2.4.0, Psalm 6.21.5 |
| axios/axios | JavaScript | `d0b4227ce75fd93ff069aecda4b45361db4371cb` | eslint 10.16.0, tsc 7.0.2 |

## Counts

| repository | category | judged | real |
|---|---|---|---|
| pallets/flask | naming-drift | 4 | 1 |
| pallets/flask | inconsistent-errors | 5 | 3 |
| pallets/flask | shallow-module | 1 | 0 |
| pallets/flask | unguarded-behaviour | 8 | 5 |
| pallets/flask | analyzer-debt | 0 | 0 |
| slimphp/Slim | naming-drift | 5 | 1 |
| slimphp/Slim | inconsistent-errors | 5 | 2 |
| slimphp/Slim | shallow-module | 2 | 1 |
| slimphp/Slim | unguarded-behaviour | 8 | 0 |
| slimphp/Slim | analyzer-debt | 104 | 103 |
| axios/axios | naming-drift | 4 | 1 |
| axios/axios | inconsistent-errors | 7 | 7 |
| axios/axios | shallow-module | 4 | 2 |
| axios/axios | unguarded-behaviour | 2 | 1 |
| axios/axios | analyzer-debt | 134 | 0 |

## Precision

| category | judged | real | precision | status |
|---|---|---|---|---|
| naming-drift | 13 | 3 | 23% | report-only |
| inconsistent-errors | 17 | 12 | 71% | ships |
| shallow-module | 7 | 3 | 43% | report-only |
| unguarded-behaviour | 18 | 6 | 33% | report-only |
| analyzer-debt | 238 | 103 | 43% | report-only |

## Convention

`inconsistent-errors` split by what its findings were measured against.

| category | convention | judged | real | precision | status |
|---|---|---|---|---|---|
| inconsistent-errors | written | 7 | 7 | 100% | ships |
| inconsistent-errors | dominant handling | 10 | 5 | 50% | report-only |

## What the sample showed

- `naming-drift` finds real drift where one value crosses modules under two names, but most candidates were comment wording, local variable names or names a public interface fixes. The Falsify step's "external contract" reason carries most of the work, and a public parameter name in a library is such a contract.
- `inconsistent-errors` was most precise where the project writes its convention down: all 7 candidates in axios held against its contributor notes. Without a written convention, 5 of 10 held; the misses were deliberate differences and exception types that differ while every instance raises.
- `shallow-module` produced few candidates in three well-factored libraries, too few to measure, and half were deep modules whose callers repeat a branch.
- `unguarded-behaviour`: every PHP candidate had at least one killed mutant, since the scan worker picked functions whose tests miss one branch. The category asks for zero killed mutants on the whole function, so a partly tested function is not a finding. The Python candidates that held were command-line and interactive paths no test runs. Three axios candidates are left out of the counts, since none could be judged: for two, the test files that claim to cover them fail on the unmodified code on this machine (`mutate.py` exits 3), and the third function holds no operator for a mutant to change.
- `analyzer-debt` is only as precise as the install it runs in. In Slim, Psalm 6 (allowed by the project's version constraint, though its CI runs only PHPStan) reported 102 missing override attributes, one cast and one argument that cannot be false in practice. In axios, all 134 tsc errors came from a root configuration with no file list that pulls in sub-projects whose own dependencies were not installed: missing modules, then the implicit-any errors they cause. The audit now treats such errors as one setup line. Measured again under that rule, the same sample would read 103 of 104, almost all one rule in one repository, which is not enough to ship.
- flask's ruff configuration sets `fix = true`, so a plain `ruff check` would have edited the audited files. The audit now passes `--no-fix`.

## Limits

- Three repositories and candidates from one scan worker per repository. A second judge re-read every finding blind on 2026-12-18 and agreed on 52 of the 55 model-judged findings and on 237 of the 238 analyzer errors; the counts above are the resolved ones, and one flask `naming-drift` finding fewer held ([the second judge](2026-12-second-judge.md)).
- The sampled libraries are mature and well tested; an application written quickly, by people or models, would give more candidates per category and may give a different precision.
