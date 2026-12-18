# A second judge for the judged samples

Measured 2026-12-18. The code scanner's tiers (ADR 0010, ADR 0022) and the engineering categories' statuses (ADR 0024) rest on verdicts that one model judge gave, the same model that wrote the rules. A second model judge re-read those samples blind, and this note records how far the two agree, how each disagreement was settled and what the settled verdicts changed. Like the notes it checks, it keeps counts and locations only: CodeMirage rows are named by their dataset id and the three repositories by file and line, never by their code.

## Method

- Code hits: every judged hit of the rule and language pairs whose tier changed in #65 (`annotated-isinstance/py`, `bool-return/py`, `catch-rethrow` in Python and JavaScript, `placeholder` in all three languages, `restating-comment/php`, `step-comment/php`, `swallowed-exception` in Python and JavaScript) and of the PHP rules from #66 and #67 (`docblock-type-echo`, `restating-docblock`, `forwarding-wrapper`, `unused-parameter`, `swallowed-exception`, `bool-return`, `annotated-type-check`): 171 hits. The first judge recorded counts per pair, not hit ids, so the hits were drawn again the way it drew them: `calibrate_code.py run` with today's scanner, then `sample RULE --lang L --n N` with seed 0 and N its judged count.
- Engineering findings: the 55 candidates the three scan workers of #79 returned (17 `inconsistent-errors`, 13 `naming-drift`, 7 `shallow-module`, 18 `unguarded-behaviour` with a mutation run) and the 238 analyzer errors (104 from Psalm on Slim, 134 from tsc on axios), read against the repositories at the commits the sample names. Mutation results and analyzer output were read from the first run; Slim's Psalm was run again with the project's own `composer psalm` setup, and gave the same 104 errors.
- Blind: the second judge wrote its verdict and a one-line reason for every hit and finding to a file before it opened the first judge's verdicts, and judged by the rule's own test (a hit is real when the code does not need what it matched) and by each category's evidence and Falsify reasons.
- Comparison: the first judge's verdicts live as counts with a note on what its false positives were (the comments above `PRECISION` in `scripts/calibrate_code.py`, the per-repository counts in `2026-12-engineering-precision.md`). Where the note names the hits, they are compared hit by hit. Where it gives only a count, the comparison assumes the fewest disagreements the two counts allow, so agreement and kappa there are upper bounds.
- Resolution: for each disagreement both reasons and the code were read once more, and the resolved verdict, with its argument, replaced the first one in `PRECISION` and in the engineering note. `calibrate_code.py run` and `report` then recomputed the tiers; `frontier` was not run.

## Agreement

| rule or category | judged | agreed | agreement | kappa |
|---|---|---|---|---|
| annotated-isinstance/py | 4 | 4 | 100% | 1.00 |
| bool-return/py | 5 | 5 | 100% | n/a |
| catch-rethrow/js | 4 | 4 | 100% | n/a |
| catch-rethrow/py | 8 | 8 | 100% | 1.00 |
| placeholder/js | 5 | 5 | 100% | n/a |
| placeholder/php | 8 | 8 | 100% | n/a |
| placeholder/py | 8 | 7 | 88% | 0.71 |
| restating-comment/php | 8 | 8 | 100% | 1.00 |
| step-comment/php | 8 | 8 | 100% | n/a |
| swallowed-exception/js | 5 | 4 | 80% | 0.55 |
| swallowed-exception/py | 15 | 12 | 80% | 0.62 |
| docblock-type-echo/php | 16 | 15 | 94% | 0.00 |
| restating-docblock/php | 16 | 14 | 88% | 0.00 |
| forwarding-wrapper/php | 39 | 18 | 46% | 0.09 |
| unused-parameter/php | 12 | 8 | 67% | 0.38 |
| swallowed-exception/php | 4 | 4 | 100% | 1.00 |
| bool-return/php | 5 | 5 | 100% | n/a |
| annotated-type-check/php | 1 | 1 | 100% | n/a |
| inconsistent-errors | 17 | 16 | 94% | 0.87 |
| naming-drift | 13 | 11 | 85% | 0.58 |
| shallow-module | 7 | 7 | 100% | 1.00 |
| unguarded-behaviour | 18 | 18 | 100% | 1.00 |
| analyzer-debt | 238 | 237 | 100% | 0.99 |

Kappa is n/a where both judges called every hit real, and near 0 where one judge called a single hit a false positive in a pair the other called all real: agreement is high there, and kappa has no spread to measure. Overall, Cohen's kappa is 0.51 on the 171 code hits (138 agreed, 81%), 0.89 on the 55 engineering findings (52 agreed) and 0.65 on the two together (190 of 226). The analyzer errors were judged in groups by rule (one verdict per Psalm rule, one for all tsc errors), so they are reported apart. `unguarded-behaviour` was decided by the mutation runs both judges read, so its agreement checks the reading, not a judgment.

Had the blind verdicts stood unresolved, two tiers would have moved: `restating-docblock/php` from M to S (16 of 16) and `placeholder/py` from M to W (5 of 8).

## Disagreements

A first verdict marked with `*` is reconstructed from the first judge's note, which names its false positives by kind and not by hit.

| sample | hit or finding | first | second | resolved | argument |
|---|---|---|---|---|---|
| placeholder/py | `train#200:85` | real | fp | real | The exercise instruction stays above code already written and records nothing, unlike the TODO notes at `train#293:63` and `train#11416:30`, which record a limitation of working code. |
| swallowed-exception/js | `train#1531:39` | fp* | real | real | The note's false positives are browser and polyfill guards; this is neither. The try wraps `require` of files already checked to exist, so it hides a config file that throws. |
| swallowed-exception/py | `train#549:93` | real* | fp | real | The first judge's test is checkable: a broad catch is a false positive only with a stated reason (a comment, `noqa` or `nosec`) or a fallback right after. "Harmless outside a notebook" was the second judge's guess; nothing in the code says it. |
| swallowed-exception/py | `train#674:55` | real* | fp | real | Same test: a bare `except: pass` in a test helper, no reason, and it hides a typo as well as a missing header. |
| docblock-type-echo/php | `train#5966:26` | fp | real | fp | Magento's coding standard requires a `@param` for every argument, so the project needs the tag the rule calls an echo. |
| restating-docblock/php | `train#6129:80` | fp | real | fp | A WordPress theme: WPCS requires the summary line. |
| restating-docblock/php | `test#2691:24` | fp | real | fp | A WordPress plugin, the same sniff. |
| forwarding-wrapper/php | `train#122053:92` | fp | real | real | The class extends `Command`, which has no such hook, so nothing imposes the method; a protected helper that renames another own method. |
| forwarding-wrapper/php | `train#129493:26` | fp | real | real | No caller contract, and the helper passes no flag, so it adds nothing over `htmlspecialchars`. |
| forwarding-wrapper/php | `train#126009:44` | real | fp | real | Nothing declares `generate()`; a public method that only hands the call to the generator it holds. |
| forwarding-wrapper/php | `train#125146:54`, `:59`, `:64`, `:69` | real | fp | real | `BasePublisherService` implements no interface; each method repeats the implementation's name and arguments. |
| forwarding-wrapper/php | `train#123378:42`, `:66`, `:110`, `:134`, `:146`, `:158`, `:170`, `:182` | real | fp | real | This `ProductService` implements no interface, unlike the Laminas original (`train#5782`, whose interface makes its four hits false positives); each method only renames a mapper call. |
| forwarding-wrapper/php | `test#56095:64`, `:74`, `:84` | real | fp | real | `Connect` declares no interface; same name, same arguments, passed to the provider. |
| forwarding-wrapper/php | `test#51721:67` | real | fp | real | Nothing visible declares it; a shortcut to the controller's auth collaborator. |
| forwarding-wrapper/php | `train#127511:52` | real | fp | fp | The class mirrors Phalcon's Volt engine, whose compiled templates call `$this->isIncluded()`: the template contract imposes the method. |
| forwarding-wrapper/php | `test#55816:39` | real | fp | fp | `ArchivedProviderInterface`, on line 4 of the same file, declares `getInboxThreads`: the reason the Laminas methods are false positives. |
| unused-parameter/php | `train#121850:76`, `train#131648:87` | fp* | real | fp | xajax handlers: the client calls them with these arguments, and the bodies are placeholders that will read them. |
| unused-parameter/php | `train#120763:97`, `train#132154:60`, `test#51182:80` | fp* | real | fp | Placeholder or simulated bodies; the parameter is needed once the body is written, and `placeholder` is the rule for the missing body. |
| inconsistent-errors | flask E4, `app.py:350` and `testing.py:59` | real* | fp | real | Two checks of caller input are `assert`s, which `python -O` removes, while every other input check raises: one raises and one does nothing, which is more than a difference in exception type. The other two asserts are internal invariants and do not count. |
| naming-drift | flask N2, `cli.py:231` against `import_name` | real* | fp | real | The dotted import name crosses into `locate_app` as `module_name`, a parameter of a module-level function, not a local; one value, two names, nothing fixes the second. |
| naming-drift | flask N1, N3 or N4 (the note does not say which) | real* | fp | fp | Every name in them is a public keyword argument, a documented signal key or `Request.blueprint`: an external contract fixes each. |
| analyzer-debt | Slim Psalm `PossiblyFalseArgument`, `Route.php:356` | fp | real | fp | `class_implements` receives an object here and cannot return false, so the message is not true of the code. |

Two count differences stay open. The first judge read 15 of 16 `swallowed-exception/py` hits drawn with `--n 16`, so its sample may hold one hit this one did not; on these 15 the resolved count is 8, against its 9. For `unused-parameter/php` its note fits five of this judge's real hits, one more than the count difference, so one of them may have been real for it too.

## Resolved counts

| sample | judged | first | resolved | before | after |
|---|---|---|---|---|---|
| annotated-isinstance/py | 4 | 3 | 3 | W | W |
| bool-return/py | 5 | 5 | 5 | W | W |
| catch-rethrow/js | 4 | 4 | 4 | W | W |
| catch-rethrow/py | 8 | 7 | 7 | M | M |
| placeholder/js | 5 | 5 | 5 | W | W |
| placeholder/php | 8 | 8 | 8 | S | S |
| placeholder/py | 8 | 6 | 6 | M | M |
| restating-comment/php | 8 | 6 | 6 | M | M |
| step-comment/php | 8 | 8 | 8 | S | S |
| swallowed-exception/js | 5 | 1 | 2 | W | W |
| swallowed-exception/py | 15 | 9 | 8 | W | W |
| docblock-type-echo/php | 16 | 15 | 15 | S | S |
| restating-docblock/php | 16 | 14 | 14 | M | M |
| forwarding-wrapper/php | 39 | 30 | 30 | W (held) | W (held) |
| unused-parameter/php | 12 | 3 | 2 | W | W |
| swallowed-exception/php | 4 | 2 | 2 | W | W |
| bool-return/php | 5 | 5 | 5 | W | W |
| annotated-type-check/php | 1 | 1 | 1 | W | W |
| inconsistent-errors | 17 | 12 | 12 | ships | ships |
| naming-drift | 13 | 4 | 3 | report-only | report-only |
| shallow-module | 7 | 3 | 3 | report-only | report-only |
| unguarded-behaviour | 18 | 6 | 6 | report-only | report-only |
| analyzer-debt | 238 | 103 | 103 | report-only | report-only |

## Tier changes

None. Three code counts moved (`swallowed-exception/js` 1 to 2 of 5, `swallowed-exception/py` 9 to 8 of 15, `unused-parameter/php` 3 to 2 of 12), each at W before and after. `forwarding-wrapper/php` keeps 30 of 39 with four hits changed, and every hit in a human file is still a framework convention, so the reason it is held at W stands. `inconsistent-errors` holds at 12 of 17 (71%): the resolved flask verdicts give the first judge's 3 of 5. With a written convention it is 7 of 7, against the most common handling 5 of 10, as before. `naming-drift` falls to 3 of 13 (23%).

## What the disagreements show

- Most code disagreements are one question: is a method that only delegates to a collaborator a wrapper? Settled by what the scanner's own filter asks: a method that an interface, a parent, a callback or a template contract declares is not real, and one that nothing imposes is, whichever object it calls.
- The first judge applied project standards it could see from the code (Magento, WordPress) and the second did not; the settled verdicts follow the standards, since a tag or summary the project's linter requires is a tag the code needs.
- For swallowed exceptions the first judge's test (a stated reason or a fallback) is checkable from the code, where the second judge's ("harmless") was a guess about intent; the settled verdicts use the first.

## Limits

- Both judges are models of the same family; a human audit of these samples, which the comments above `PRECISION` already offer, is the stronger check.
- The first verdicts were recorded as counts, so a hit-by-hit comparison was possible only where the note names the false positives; elsewhere the agreement is an upper bound.
- Samples were drawn with today's scanner. A hit the scanner no longer reports, or a new one at the same seed, can make a sample differ from the one first judged.
