# ai-slop-audit

A Claude Code skill that finds and removes needless complexity across a whole codebase: dead code, duplication, unused exports and dependencies, premature abstractions, pass-through wrappers, unjustified defensive checks, logic that already exists elsewhere, tautological or redundant tests, incoherent organisation, shallow modules that leave their logic to the callers, and functions no test protects. It judges code by what it does and who reaches it, never by style, length or a guess about who wrote it. Every finding carries evidence you can rerun; every change is applied only by ID, in a small batch, behind tests.

*Versione italiana in fondo: [Italiano](#italiano).*

## Contents

- [Install](#install)
- [Modes](#modes)
- [A typical run](#a-typical-run)
- [The ledger](#the-ledger)
- [Findings](#findings)
- [Weekly runs](#weekly-runs)
- [Standalone or with the mattpocock skills](#standalone-or-with-the-mattpocock-skills)
- [Guardrails](#guardrails)
- [For agents](#for-agents)
- [Limits](#limits)
- [Italiano](#italiano)

## Install

This skill alone, for any agent (asks for global or project scope):

```sh
npx skills@latest add guarriellocristianmichele/supah-skills -s ai-slop-audit
```

This skill alone, as a Claude Code plugin (`--scope user`, `project` or `local`):

```sh
claude plugin install ai-slop-audit --marketplace guarriellocristianmichele/supah-skills --scope user
```

Inside a Claude Code session: `/plugin install ai-slop-audit --marketplace guarriellocristianmichele/supah-skills`. The [repository README](../../README.md#installation-1-minute-setup) covers every route, the full set, and what each scope means.

The skill needs git, and works best with the [`orchestrate`](../orchestrate/README.md) skill installed for large codebases. With [`ai-slop-design`](../ai-slop-design/README.md) installed as well, frontend modules get its duplication rules as evidence: the same class string in three components, identical CSS blocks, a colour repeated instead of a token. Once `/ai-slop-design audit` has written its ledger (`.slop-design/findings.md`), the copies whose files are all in its inventory are its findings: this audit marks them `handoff:ai-slop-design` and leaves them to `/ai-slop-design plan`, so each one is reported once; a copy in a file outside that inventory stays a finding here. Publishing to GitHub needs `gh` and a repo configured with `/setup-matt-pocock-skills`.

The skill is user-invoked (`disable-model-invocation: true`): it runs only when you type its name.

## Modes

| Command | Reads | Writes | Ends when |
|---|---|---|---|
| `/ai-slop-audit audit` | the whole repo | ledger only | every module is `scanned@<sha>` or `skipped:<reason>`; the report starts `COMPLETE: N/N` or `PARTIAL: k/N` |
| `/ai-slop-audit audit <path>` | modules under `<path>` | ledger only | the same, for that path; the report starts `SCOPED: <path>` |
| `/ai-slop-audit scheduled` | the code changed since the last run, and the issues earlier runs left | ledger, one report issue | the report issue names HEAD and lists what is new or gone; a PARTIAL run names what is left, and the next run resumes it; with no code change after a complete run, nothing is written |
| `/ai-slop-audit plan` | open findings | ledger only | every high or medium finding is in a batch or rejected with a reason; every batch has a protecting check |
| `/ai-slop-audit publish [B1 B4…]` | planned batches | issue tracker, ledger | each batch has exactly one issue, with its blocking edges |
| `/ai-slop-audit fix <IDs>` | the named findings | code, ledger | checks are no worse than baseline, removed symbols have zero references, the diff is shown |
| `/ai-slop-audit fix B2 B5`, `fix #<map>`, `fix all` | the named batches, the map issue's, or every planned one | code on an integration branch, ledger | every batch is done, failed or blocked; `verify` ran on the branch; you are asked before a pull request opens |
| `/ai-slop-audit verify` | everything since the baseline commit | ledger only | every check ran; the report starts `VERIFIED` or `FAILED: n items` |
| `/ai-slop-audit` | ledger | nothing | prints the argument hint and the current status |

`fix` accepts finding IDs (`SLOP-012`, `SLOP-012,SLOP-014`), one batch (`B3`), or a published batch's issue number (`#123`; without GitHub, its file `.slop-audit/issues/B3.md`). Naming the ID is the approval: nothing else changes. A batch whose `depends-on` is not fixed yet asks first, and each fix ends with the commit to make, because the next one needs a clean tree.

Several batches at once (`fix B2 B5`, `fix #<map>` for every batch of the map issue, `fix all`) run in parallel through `orchestrate`. Each batch works in its own git worktree, installs the dependencies, runs its checks and commits; it is then merged into one integration branch, `slop/audit-<sha>`, and only after that do the batches that depend on it start. Batches that touch the same file wait for each other. A failed batch reopens its findings and holds back only its dependents. At the end `verify` runs on the integration branch and you choose whether to open one pull request that closes the done issues. Your checkout stays on its branch, and running the same command again resumes the job.

## A typical run

```text
/ai-slop-audit audit          # inventory, scan, cross-module pass, falsification
/ai-slop-audit audit          # again, if the first run ended PARTIAL: it resumes
/ai-slop-audit plan           # baseline checks, scoring, batches B1…Bn
/ai-slop-audit publish        # optional: one GitHub issue per batch
/ai-slop-audit fix B1         # one batch, tests first, then the change
/ai-slop-audit fix #124       # or by issue number
/ai-slop-audit fix all        # or every batch, in parallel, into one branch
/ai-slop-audit verify         # final regression check across all fixes
```

What each step does:

1. **audit** lists tracked files, groups them into modules (CI workflows, Dockerfiles, compose files and env files get rows of their own), and finds the entrypoints (manifest `main`/`exports`/`bin`, framework conventions, CLI and worker scripts, files referenced by build or CI config). It runs the unused-code analyzers the project already has (knip, ts-prune, depcheck, vulture, jscpd, compiler unused flags) and treats their output as evidence, never as a verdict. It also runs the type checkers and linters the project configures (PHPStan or Psalm, tsc, ruff, eslint) at the configured level and collects their errors. It then scans each module against twenty-two categories, compares helpers across modules for semantic duplication, and tries to disprove every finding before keeping it.
2. **plan** discovers the project's test, lint, typecheck and build commands from its manifests and CI config, runs them, and records the baseline. It scores each finding (value × confidence against risk), records dependencies between findings, and groups them into small batches that can each be reverted on their own.
3. **fix** checks that the tree is clean and the baseline exists, reruns the finding's evidence at the current commit, runs the protecting checks (writing a characterization test first when none covers the behaviour), makes the change plus its direct fallout, and runs the checks again. If they get worse, it restores the touched files and reopens the finding.
4. **verify** runs every check against the baseline, confirms that each fix touched only its own files, that the public surface is unchanged, that no dependency was added, that every removed test has a coverage proof, and that every guard at a trust boundary still exists.

## The ledger

Everything lives in `.slop-audit/` at the repo root, added to `.git/info/exclude` so it never shows up in commits. It is the memory across sessions: close the terminal halfway through an audit and the next run continues from it. After a commit, a new `audit` moves the modules the commit left untouched to the new commit without rescanning them, and rescans only the changed ones.

| File | Contents |
|---|---|
| `STATUS.md` | up to 15 lines: last mode and commit, coverage, finding counts by status, next action |
| `inventory.md` | one row per module, and one per kind of infrastructure file: paths, entrypoints, status (`pending`, `scanned@<sha>`, `skipped:<reason>`) |
| `findings.md` | one block per finding (schema below); IDs `SLOP-001` upward, never reused |
| `plan.md` | batches `B1` upward, with `issue: #<n>` once published |
| `checks.md` | verification commands, baseline commit, baseline results |

Finding status moves `open` → `planned` → `fixed`, and can become `stale` (the evidence no longer reproduces) or `rejected:<reason>` at any point.

## Findings

```markdown
### SLOP-012 · wrapper · confidence: high · status: open
Where: src/http/client.ts:40-58 `getJson`
Claim: forwards to `fetchJson` unchanged; 3 callers.
Evidence: commands run and the output that proves the claim.
Reach paths: which were checked, and how.
Risk: what breaks if the claim is wrong.
Fix: one-line sketch.
```

**Reach paths** are every way code gets used: static imports; dynamic imports (`import()`, computed `require`, glob loaders); string references (reflection, DI tokens, templates, routes, serialized names); entrypoints; the public API of published packages; config files; framework conventions; tests; sibling workspace packages.

| Confidence | Meaning | Can be fixed? |
|---|---|---|
| high | the evidence closes every reach path, and rerunning its commands reproduces it | yes |
| medium | static paths closed; one indirect path stays open (reflection, external consumers) | yes, behind a protecting check |
| low | a suspicion | no, until new evidence upgrades it |

The twenty-two categories, each with the evidence it requires, are in [`AUDIT.md`](AUDIT.md): dead-code, unused-export / unused-file, unused-dependency, textual duplication, semantic duplication, reinvented, premature-abstraction, wrapper, defensive-check, comment-noise, residue, tautological-test, redundant-test, incoherent-organization, dead-config, duplicate-config, unpinned-input, naming-drift, inconsistent-errors, shallow-module, unguarded-behaviour, analyzer-debt.

CI workflows, Dockerfiles, compose files and env files are judged by three categories of their own. dead-config reports an env variable declared and read nowhere, a Docker stage that no `COPY --from`, `FROM` or `--target` uses, and a CI job that repeats another one with nothing depending on it; the evidence is the declaration and the search over every reach path. duplicate-config reports steps copied across workflows, services or stages, with both locations, the shared span, and the reusable workflow, YAML anchor or shared stage that would hold them once. unpinned-input reports an action used by a branch and a base image used by `latest`; pinning is your decision, so it stays report-only for good and never enters a batch. These findings go through the same falsification, plan, publish and fix steps, and `plan` protects them with `docker compose config`, `docker build --target` and `actionlint` when installed. The audit reads the repository's files only: Terraform state, cloud resources and live accounts stay untouched, and from env files it takes the variable names, never their values.

naming-drift reports one domain concept found under several names, with every name and location, measured against the glossary entry or, without a glossary, against the most common name and its count. inconsistent-errors reports one kind of failure handled differently across modules (raised in one, logged and swallowed in another, returned as null in a third), measured against your ADR on error handling when there is one. shallow-module reports a module whose interface is nearly as large as its body, with each caller that repeats the logic the module should own; the cure is a deeper module, so the finding goes straight to design work (`codebase-design` when you have it) and is never patched here. unguarded-behaviour reports a function an entrypoint reaches whose tests catch no change to it, proven by a `mutation-check` run on that function with the tests that claim to cover it: zero changes caught. analyzer-debt collects the errors your own analyzers report on the audited files: PHPStan or Psalm, tsc, ruff and eslint run only when your project configures them, at the level and with the rules, baseline and ignores of your configuration, and the analyzer's verdict stands; the cure is a change to the code, while the configuration stays yours to change. An analyzer that cannot find your project's modules or types is checking an incomplete install, so it becomes one line in the report naming the install to run, and ruff runs with `--no-fix` so it never edits your files. A judged sample over three public repositories measured inconsistent-errors at 71% precision, so `plan` batches its findings like any other category's when an ADR or your contributor docs write the error-handling convention down. Measured against the most common handling instead, 5 of 10 held, so those findings stay report-only. The other four measured lower, or on too few findings, and stay report-only: they appear in the report and the ledger, and `plan` keeps them out of the batches until a new sample shows their precision. The counts are in [the research note](../../docs/research/2026-12-engineering-precision.md). A second judge re-read the sample blind and agreed on 52 of its 55 findings, and no category changed status ([the comparison](../../docs/research/2026-12-second-judge.md)). The report gives counts and evidence, never a score or a grade, and line length, formatting and naming case stay with your linters.

## The code scanner

`scripts/codescan.py` lists the mechanical patterns in Python, JavaScript, TypeScript and PHP, 16 rules in all: placeholders, comments that restate the next line or narrate an edit, catch blocks that only rethrow, swallowed broad exceptions, runtime type checks that repeat an annotation, forwarding wrappers, an if/else that returns true and false, async functions that never await, parameters the body never reads. In PHP it also flags docblocks that repeat the signature, and `@param` or `@return` types that copy the native declaration. A parameter whose signature something else fixes (an override, an interface, a decorator, a callback) is left out, and in every language only the parameters after the last one read are reported, since a caller fills the earlier ones by position. The audit runs it in its tooling step and treats every hit as a candidate. Python is parsed with `ast`, so a file in syntax the interpreter can't read is reported as skipped. PHP is read by PHP's own tokenizer when `php` is on your `PATH` (one call per scan), and otherwise by the scanner's own lexer, which blanks strings, comments, heredoc and nowdoc bodies and the HTML outside `<?php ?>` before the patterns run; on the calibration corpus it finds the same hits as the tokenizer for every rule they share. Without the tokenizer, PHP keeps the comment, residue and catch rules, wrappers and `if`/`else` returning `true` and `false`, read by pattern as JavaScript is; the rules that need a docblock or a parameter's use (docblocks, type checks, unused parameters) are off. Blade templates get the comment rules only. Each hit in the `--json` report names its reader (`ast`, `tokenizer` or `line-patterns`), so you know how narrow the read was ([ADR 0022](../../docs/adr/0022-php-is-read-by-its-own-tokenizer-or-by-line-patterns.md)). A path that does not exist is one line on stderr, the other files are still scanned, and the exit code is 2, which wins over the 1 for open hits.

```sh
python skills/ai-slop-audit/scripts/codescan.py src/**/*.py   # exit 1 when an S or M hit is open
python skills/ai-slop-audit/scripts/codescan.py --json app     # PHP too: each hit says tokenizer or line-patterns
python skills/ai-slop-audit/scripts/codescan.py src           # a folder: its source files, skipping hidden, vendored and built folders
python skills/ai-slop-audit/scripts/codescan.py rules         # every rule with its tier
```

Tiers come from reading sampled hits, not from how AI-typical a pattern is (ADR 0010): a catch that only rethrows is useless whoever wrote it. The [calibration](../../docs/research/2026-11-code-calibration-results.md) ran on 1,000 human files per language from 2022, about 1,000 files per language from ten 2025 models, and 212 files from Sonnet 5.5 (none for PHP yet). A rule reaches S or M in a language only after at least 8 of its hits in that language were read, so a pattern too rare in the corpus to judge ships at W until your own verdicts move it. Forwarding wrappers in PHP stay at W even so: their real hits were all in AI files, and every hit in a human file was a framework convention (a WordPress override, a service method its interface requires). Sonnet 5.5 wrote almost none of these patterns; its slop is in design, which the categories above judge through reach paths.

The scanner also learns on your machine ([ADR 0018](../../docs/adr/0018-every-scanner-learns-its-tiers-from-the-users-verdicts.md)). After the falsification step, the audit records each judged hit with `codescan.py verdict --judged`: `tell` when it became a finding, `fp` when it was disproved. After 30 verdicts on a rule, its tier follows the precision measured on your code, and each audit prints how far every rule is. `codescan.py learn` lists the rules, `audit` asks you to confirm a sample, `export` writes the counts with no code in them, and `--no-learn` gives the shipped tiers.

## Weekly runs

`/ai-slop-audit scheduled` is the audit for a timer. A cloud scheduled task starts from a fresh clone that has no `.slop-audit/`, so this mode reads its state from the tracker instead: the batch issues `publish` wrote, the map issue, and one **report issue** that the run keeps, found by a hidden marker; only issues your account opened count. The report's body holds the last audited commit and the open findings outside the batches; the run rebuilds the ledger from them, scans only the modules changed since that commit, and adds one comment with the findings that are new and the ones that are gone. A complete run checks every category against every module it owes. When a time, turn or context budget runs out first, the report says PARTIAL, names the budget and lists what is left, and the next run resumes from there even with no code change. With no code change since a complete run it writes nothing, so a quiet report means nothing changed and nothing is left. It never changes code, opens a pull request or creates a batch issue: you turn the report into batches with `plan` and `publish`, and `plan` in a fresh clone rebuilds the ledger from the tracker the same way. Questions it would ask go into the report with their options.

To run it every week in the cloud, create a scheduled task with `/schedule` (or at claude.ai/code/routines): your repository, a weekly cron such as `0 6 * * 1`, and the prompt `/ai-slop-audit:ai-slop-audit scheduled` with the plugin added to your claude.ai account, or `/ai-slop-audit scheduled` with the skill committed under the repository's `.claude/skills/`. Skills and plugins installed only on your machine are not in the cloud session.

Without a tracker, run it on your machine's timer: cron (`0 6 * * 1 cd /path/to/repo && claude -p "/ai-slop-audit scheduled" --permission-mode acceptEdits --allowedTools "Read,Grep,Glob,Bash(python *),Bash(git *),Bash(rg *),Bash(gh api *)"`) or Windows Task Scheduler (`schtasks`). The local ledger is then the state and the report is `.slop-audit/issues/report.md`. `/loop` is no substitute: it runs only while its session stays open, and it does not start a skill you invoke by hand. [`SCHEDULED.md`](SCHEDULED.md) has the steps, and ADR 0027 the reasons.

## Standalone or with the mattpocock skills

The skill works on its own. When the repo has been set up for the [mattpocock engineering skills](https://github.com/mattpocock/skills) (the file `docs/agents/issue-tracker.md` exists), it reads their configuration and hands them the work they own. It never copies their formats or writes their files (`docs/agents/`, `.scratch/`, `.out-of-scope/`).

| | Standalone | With the mattpocock skills |
|---|---|---|
| Where `publish` writes | GitHub issues through `gh` when `origin` is on GitHub; otherwise `.slop-audit/issues/B<n>.md` and `map.md`, which you close by changing their first line to `State: done` or `State: wontfix` | the tracker configured in `docs/agents/issue-tracker.md`, through its documented operations |
| Labels | none | the tracker's `ready-for-agent` (all findings high, a protecting check exists) or `needs-triage`, so `/triage` and `/implement #<n>` pick them up |
| Design work (a fix that needs a new interface, not a deletion) | status `handoff:codebase-design` when that skill is installed, otherwise `handoff:design`, listed for you | the same |
| A batch already built by `/implement` | | synced to `fixed` by `fix` and `publish`, never rebuilt |
| Review in `verify` | `verify`'s own checks | plus the `code-review` skill, with the issues as the spec |
| Vocabulary and decisions | `GLOSSARY.md` and `docs/adr/` when present | the same |

On both routes `publish` creates one map issue per audit (`AI slop audit @<sha>`) and one issue per batch, linked to the map, with the plan's dependencies as blocking links. Each issue says what changes, lists the done-when checks (baseline, no new dependency, justified test removals, trust-boundary guards untouched), and keeps the evidence as permalinks pinned to the scanned commit (`path:line @ <sha>` in local files). A hidden marker prevents duplicates on reruns, and a rerun syncs the ledger with closed issues. An issue counts only when your account opened it and its marker names the batch's findings: one that someone else opens with a copied marker is listed for you to check, never reused. Nothing is created before you approve the drafts.

## Guardrails

- `audit`, `plan` and `verify` never change code; only `fix` does, and only for the IDs given.
- `fix` never adds a dependency. A fix that would need one goes back to `open`.
- A test is deleted or merged only with proof that its behaviour stays asserted: the name and assertion of the test that still covers it, or before and after coverage numbers where the project measures coverage.
- Checks at a trust boundary (user input, network, environment, files, deserialization, auth, FFI) are security and stay.
- A partial scan is reported as `PARTIAL`, with the modules still pending, never as complete.
- Terraform state, cloud resources and live accounts are never read; env files are read for variable names only.

## For agents

`SKILL.md` holds the dispatch table and the shared rules; each mode's steps are in its own file (`AUDIT.md`, `SCHEDULED.md`, `PLAN.md`, `PUBLISH.md`, `FIX.md`, `VERIFY.md`). Read only the file of the mode you run. Read `.slop-audit/STATUS.md` first when it exists. Outside Claude Code, take the mode from the user's request and run `git rev-parse --short HEAD` and `git status --short` yourself, since the injected lines will appear raw.

## Limits

- Dynamic reach (reflection, string-built names, external consumers of a published API) can be narrowed but not always closed; such findings stay at medium confidence.
- The skill relies on the project's own checks. A codebase with no tests gets characterization tests written first, which take time and need your review.
- Analyzers run only when the project already configures them, at the level its configuration sets; none are installed.
- The code scanner reads Python, JavaScript, TypeScript and PHP only. It reads JavaScript, and PHP when `php` is not on your `PATH`, with a lexer that blanks strings, comments and templates and then with patterns, which see no function structure, so its rules there are narrower. PHP has its own calibration, on CodeMirage files only: no Claude-written PHP was generated.

## Italiano

Skill di Claude Code che trova e rimuove la complessità inutile in un'intera codebase: codice morto, duplicazioni, export e dipendenze inutilizzati, astrazioni premature, wrapper che inoltrano e basta, controlli difensivi ingiustificati, logica già presente altrove, test tautologici o ridondanti, organizzazione incoerente, un concetto chiamato con nomi diversi (`naming-drift`), uno stesso errore gestito in modi diversi (`inconsistent-errors`), moduli superficiali che lasciano la logica ai chiamanti (`shallow-module`), funzioni che nessun test protegge (`unguarded-behaviour`), errori che i tuoi analizzatori già segnalano (`analyzer-debt`). Giudica il codice da cosa fa e da chi lo raggiunge, mai dallo stile, dalla lunghezza o da chi si suppone l'abbia scritto. Ogni problema ha prove rieseguibili; ogni modifica si applica solo per ID, a piccoli lotti, protetta dai test.

### Modalità

| Comando | Cosa fa |
|---|---|
| `/ai-slop-audit audit [percorso]` | inventario dei moduli e analisi in sola lettura; riprende da dove si era fermata |
| `/ai-slop-audit scheduled` | l'audit settimanale per un timer: lo stato è sul tracker, aggiorna una sola issue di report, riprende un'esecuzione `PARTIAL` e non scrive nulla se il codice non è cambiato dopo un'esecuzione completa |
| `/ai-slop-audit plan` | baseline di test, lint, typecheck e build, priorità, rischi, dipendenze, lotti `B1…Bn` |
| `/ai-slop-audit publish [lotti]` | una issue per lotto, con dipendenze e prove, dopo la tua approvazione |
| `/ai-slop-audit fix <ID>` | corregge solo gli ID indicati (`SLOP-012`, `B3` o `#123`), con test prima e verifica dopo |
| `/ai-slop-audit fix all` | lavora tutti i lotti (o `B2 B5`, o quelli della issue mappa `#<map>`) in parallelo, ognuno nel suo worktree, uniti in un integration branch nell'ordine delle dipendenze; lancia `verify` e chiede prima di aprire una pull request |
| `/ai-slop-audit verify` | controllo finale: check, regressioni, superficie pubblica, dipendenze, test rimossi |

### Scanner del codice

`scripts/codescan.py` trova i pattern meccanici in Python, JavaScript, TypeScript e PHP, 16 regole in tutto: placeholder, commenti che ripetono la riga sotto o raccontano una modifica, catch che rilanciano e basta, eccezioni generiche ingoiate, controlli di tipo che ripetono l'annotazione, wrapper che inoltrano, if/else che restituiscono true e false, funzioni async che non usano mai await, parametri che il corpo non legge. Un parametro la cui firma è fissata da altro (un override, un'interfaccia, un decoratore, una callback) resta fuori, e in ogni linguaggio vengono segnalati solo i parametri dopo l'ultimo letto, perché chi chiama passa i primi per posizione. L'audit lo usa come primo passo e tratta ogni risultato come un candidato. Su PHP segnala anche i docblock che ripetono la firma e i tipi di `@param` o `@return` uguali a quelli dichiarati nel codice. Se `php` è nel `PATH`, il file viene letto dal tokenizer di PHP (una chiamata per scansione), altrimenti dal lexer dello scanner, che prima dei pattern svuota stringhe, commenti, corpi heredoc e nowdoc e l'HTML fuori da `<?php ?>`, e sul corpus di calibrazione trova gli stessi risultati del tokenizer per ogni regola in comune: in quel caso restano le regole sui commenti, sui residui e sui catch, i wrapper e gli `if`/`else` che restituiscono `true` e `false`, letti per pattern come in JavaScript, mentre quelle che leggono un docblock o l'uso di un parametro (docblock, controlli di tipo, parametri inutilizzati) sono spente. I template Blade hanno solo le regole sui commenti. Nel report `--json` ogni risultato dice chi l'ha letto (`ast`, `tokenizer` o `line-patterns`). Anche PHP ha la sua calibrazione, sui soli file CodeMirage, senza PHP scritto da Claude. Accetta file o cartelle; da una cartella salta quelle nascoste, vendorizzate e di build. Un percorso che non esiste è una riga su stderr, gli altri file vengono analizzati lo stesso e l'exit code è 2, che prevale sull'1 dei risultati aperti; `codescan.py rules` elenca ogni regola con il suo livello. La [calibrazione](../../docs/research/2026-11-code-calibration-results.md) è stata fatta su 1.000 file umani per linguaggio del 2022, circa 1.000 file per linguaggio di dieci modelli del 2025 e 212 file di Sonnet 5.5 (per PHP ancora nessuno). I livelli vengono dalla lettura di campioni di risultati, non da quanto un pattern sia tipico dell'AI: un catch che rilancia e basta è inutile chiunque l'abbia scritto. Una regola arriva a S o M in un linguaggio solo dopo la lettura di almeno 8 suoi risultati in quel linguaggio; un pattern troppo raro nel corpus resta W finché non lo spostano i tuoi verdetti. I wrapper che inoltrano in PHP restano W comunque: i risultati veri stavano tutti in file scritti dall'AI, e ogni risultato in un file umano era una convenzione del framework (un override di WordPress, un metodo richiesto dall'interfaccia del servizio). Sul codice di Sonnet 5.5 questi pattern quasi non compaiono; il suo slop sta nel design, che l'audit giudica con i percorsi di raggiungibilità. Lo scanner impara anche dai tuoi giudizi: dopo la falsificazione l'audit registra ogni risultato giudicato (`codescan.py verdict --judged`), e dopo 30 verdetti su una regola il suo livello segue la precisione misurata sul tuo codice. `codescan.py learn` mostra le regole, `audit` ti fa confermare un campione, `export` scrive i conteggi senza codice e `--no-learn` usa i livelli di serie.

### Stato tra sessioni

Tutto vive in `.slop-audit/`, escluso da git: `STATUS.md` (riepilogo in al massimo 15 righe: ultima modalità e commit, copertura, conteggi dei problemi per stato, prossima azione), `inventory.md` (moduli), `findings.md` (problemi), `plan.md` (lotti), `checks.md` (comandi e baseline). Una scansione interrotta riprende dal primo modulo in sospeso e viene dichiarata `PARTIAL` finché non è completa. Dopo un commit, un nuovo `audit` porta al nuovo commit i moduli che il commit non ha toccato, senza rianalizzarli, e rianalizza solo quelli cambiati.

### Esecuzioni settimanali

`/ai-slop-audit scheduled` è l'audit pensato per un timer. Un'attività pianificata nel cloud parte da un clone nuovo, senza `.slop-audit/`, quindi questa modalità legge lo stato dal tracker: le issue dei lotti scritte da `publish`, la issue mappa e una sola **issue di report**, ritrovata grazie a un marcatore nascosto. Contano solo le issue aperte dal tuo account: una issue aperta da altri con lo stesso marcatore finisce nel report, mai riusata. Il corpo del report tiene l'ultimo commit analizzato e i problemi aperti fuori dai lotti; da lì l'esecuzione ricostruisce il registro, analizza solo i moduli cambiati dopo quel commit e aggiunge un commento con i problemi nuovi e quelli spariti. Un'esecuzione completa controlla ogni categoria su ogni modulo che le spetta. Se prima si esaurisce un budget di tempo, di turni o di contesto, il report dice `PARTIAL`, nomina il budget ed elenca quello che resta, e l'esecuzione successiva riprende da lì anche se il codice non è cambiato. Se il codice non è cambiato dopo un'esecuzione completa non scrive nulla: un report che tace vuol dire che non è cambiato niente e non resta niente da fare. Non modifica mai il codice, non apre pull request e non crea issue di lotto: i lotti li fai tu con `plan` e `publish`, e `plan` in un clone nuovo ricostruisce il registro dal tracker allo stesso modo. Le domande finiscono nel report con le loro opzioni.

Per farla girare ogni settimana nel cloud crea un'attività pianificata con `/schedule` (o su claude.ai/code/routines): il repository, un cron settimanale come `0 6 * * 1` e il prompt `/ai-slop-audit:ai-slop-audit scheduled` con il plugin aggiunto al tuo account claude.ai, oppure `/ai-slop-audit scheduled` con la skill nel repository sotto `.claude/skills/`. Le skill e i plugin installati solo sul tuo computer non arrivano nella sessione cloud. Senza tracker usa il timer del tuo computer, cron o l'Utilità di pianificazione di Windows (`schtasks`), con `claude -p "/ai-slop-audit scheduled"`: lo stato è il registro locale e il report è `.slop-audit/issues/report.md`. `/loop` non basta: gira solo finché la sessione resta aperta e non avvia una skill che si lancia a mano.

### Infrastruttura

Workflow di CI, Dockerfile, file compose e file env hanno righe proprie nell'inventario e tre categorie. `dead-config` segnala una variabile d'ambiente dichiarata e mai letta, uno stage Docker che nessun `COPY --from`, `FROM` o `--target` usa, un job di CI che ripete un altro job e da cui nulla dipende; la prova è la dichiarazione con la ricerca su ogni percorso di raggiungibilità. `duplicate-config` segnala passi copiati tra workflow, servizi o stage, con le due posizioni, il tratto in comune e il workflow riutilizzabile, l'anchor YAML o lo stage condiviso che li terrebbe in un posto solo. `unpinned-input` segnala un'action usata da un branch e un'immagine base usata con `latest`: fissare la versione spetta a te, quindi resta sempre una segnalazione e non entra mai in un lotto. Questi problemi seguono gli stessi passi di falsificazione, piano, pubblicazione e correzione, e `plan` li protegge con `docker compose config`, `docker build --target` e `actionlint` se installato. L'audit legge solo i file del repository: stato di Terraform, risorse cloud e account reali restano intatti, e dei file env legge i nomi delle variabili, mai i valori.

### Nomi, errori, moduli, test e analizzatori

`naming-drift` segnala un concetto del dominio che compare con più nomi, con ogni nome e la sua posizione; il riferimento è la voce del glossario, o senza glossario il nome più usato con il suo conteggio. `inconsistent-errors` segnala uno stesso tipo di errore gestito in modi diversi tra i moduli (sollevato in uno, registrato nel log e ignorato in un altro, restituito come null in un terzo); se esiste un ADR sulla gestione degli errori, quello è la convenzione. `shallow-module` segnala un modulo la cui interfaccia è grande quasi quanto il suo corpo, con ogni chiamante che ripete la logica che il modulo dovrebbe possedere; la cura è un modulo più profondo, quindi la segnalazione passa subito al lavoro di design (`codebase-design`, se ce l'hai) e qui non si corregge mai. `unguarded-behaviour` segnala una funzione raggiunta da un entrypoint i cui test non notano alcuna modifica, e lo prova con un'esecuzione di `mutation-check` su quella funzione con i test che dicono di coprirla: nessuna modifica scoperta. `analyzer-debt` raccoglie gli errori che i tuoi analizzatori segnalano sui file analizzati: PHPStan o Psalm, tsc, ruff ed eslint girano solo se il progetto li configura, al livello e con le regole, la baseline e le esclusioni della tua configurazione, e il giudizio resta dell'analizzatore; la cura è una modifica al codice, mentre la configurazione la cambi solo tu. Un analizzatore che non trova i moduli o i tipi del progetto sta controllando un'installazione incompleta: diventa una riga nel report con l'installazione da fare, e ruff gira con `--no-fix`, così non modifica mai i tuoi file. Un campione giudicato su tre repository pubblici ha misurato `inconsistent-errors` al 71% di precisione, quindi `plan` ne mette i problemi nei lotti come per le altre categorie quando un ADR o le regole per chi contribuisce fissano per iscritto come gestire gli errori. Misurati sulla gestione più diffusa ne hanno retto 5 su 10, quindi quei problemi restano solo segnalazioni. Le altre quattro hanno misurato meno, o su troppo pochi casi, e restano solo segnalazioni: compaiono nel report e nel registro, e `plan` le tiene fuori dai lotti finché un nuovo campione non ne misura la precisione. I conteggi sono nella [nota di ricerca](../../docs/research/2026-12-engineering-precision.md). Un secondo giudice ha riletto il campione senza vedere i primi giudizi ed è d'accordo su 52 dei 55 casi; nessuna categoria ha cambiato stato ([il confronto](../../docs/research/2026-12-second-judge.md)). Il report dà conteggi e prove, mai punteggi o voti; lunghezza delle righe, formattazione e maiuscole nei nomi restano ai tuoi linter.

### Confidenza

Alta confidenza vuol dire che le prove escludono ogni modo in cui il codice può essere usato. Media vuol dire che resta aperto un uso indiretto (reflection, consumatori esterni), e il problema si corregge solo con un check che protegge il comportamento. Bassa è un sospetto, che resta fuori dal piano finché nuove prove non lo confermano.

### Da sola o con le skill di mattpocock

La skill funziona da sola: `publish` crea le issue su GitHub con `gh`, oppure file in `.slop-audit/issues/` se il repo non è su GitHub: `B3.md` per lotto e `map.md`, che si chiudono cambiando la prima riga in `State: done` o `State: wontfix`, e che `fix` accetta al posto del numero di issue. Se nel repo è stato lanciato `/setup-matt-pocock-skills` (esiste `docs/agents/issue-tracker.md`), usa quel tracker e quelle label: `ready-for-agent` per `/implement`, `needs-triage` per `/triage`. Passa i problemi di design a `codebase-design` (stato `handoff:codebase-design`; senza quella skill, `handoff:design`, elencati per te) e aggiunge `code-review` alla verifica finale. Con `ai-slop-design` installata, nei moduli frontend usa le sue regole di duplicazione (classi, blocchi CSS e colori copiati) come prova. Se `/ai-slop-design audit` ha già scritto il suo registro (`.slop-design/findings.md`), le copie i cui file sono tutti nel suo inventario sono sue: questo audit le segna `handoff:ai-slop-design` e le lascia a `/ai-slop-design plan`, così ognuna compare una volta sola; una copia in un file fuori da quell'inventario resta una segnalazione di questo audit. Non copia mai i loro formati e non scrive nei loro file.

### Regole fisse

Nessuna modifica al codice fuori da `fix`, che chiede prima di lavorare un lotto con dipendenze non ancora sistemate e chiude indicando il commit da fare; nessuna dipendenza aggiunta; nessun test eliminato senza dimostrare che il suo comportamento resta verificato; i controlli ai confini di fiducia (input, rete, file, autenticazione) restano dove sono; stato di Terraform, risorse cloud e account reali non vengono mai letti, e dei file env solo i nomi delle variabili.
