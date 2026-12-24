# supah-skills

Agent skills that remove what AI leaves behind in code and prose, and run large jobs across parallel agents within the machine's memory.

## Language

### Code audit

**Slop**:
Complexity the code's behaviour does not need, judged by what the code does and who reaches it.
_Avoid_: bad code, AI code, cruft

**Finding**:
One claim of slop with its location, reproducible evidence, the reach paths checked, a confidence level and a status.
_Avoid_: issue (that is the tracker's word), smell, problem

**Reach path**:
Any way code gets used: static or dynamic import, string reference, entrypoint, public API, config, framework convention, test, sibling package.
_Avoid_: usage, caller (a caller is one kind of reach path)

**Ledger**:
The directory that holds an audit's state across sessions (`.slop-audit/` for code, `.slop-design/` for design, `.deps-review/` for dependencies); the single source of truth for findings and batches.
_Avoid_: cache, report, state file

**Infrastructure row**:
An inventory row of the code audit for one kind of infrastructure file (`infra:ci`, `infra:docker`, `infra:compose`, `infra:env`), judged by `dead-config`, `duplicate-config` and `unpinned-input` while its files stay reach paths for the source rows.
_Avoid_: config module, ops module

**Batch**:
A small group of findings fixed and reverted together, and published as one issue: in a code plan, one category in one area; in a design plan, a token/component, surface, behaviour or handoff batch, worked by `sweep B<n>` (a handoff batch by `craft <surface>`, a behaviour batch outside the skill); in a dependency plan, upgrades applied and tested together by `upgrade B<n>`: a manifest's security fixes, its patch and minor upgrades, or one major upgrade (with the packages released alongside it or required by its target version).
_Avoid_: ticket (the tracker's word), PR, chunk

**Report-only**:
A finding that is falsified, reported and kept in the ledger while `plan` puts it in no batch: every finding of a new model-judged category or usability rule until a judged sample of at least 8 measures its precision at 70% or more (a rule's `Status:` in ai-slop-design's `USABILITY.md`), an `inconsistent-errors` finding with no written convention, and every `unpinned-input` finding for good.
_Avoid_: advisory, warning-only

**Configured analyzer**:
A type checker or linter the project's own configuration sets up (PHPStan, Psalm, tsc, ruff, eslint); the code audit runs it at the configured level only, and each error it reports in an audited file is an `analyzer-debt` finding whose verdict the audit leaves standing.
_Avoid_: linter pass, extra analyzer

**Map issue**:
The one issue per plan that lists every published batch in order with its blockers, under the plan's coverage and finding counts; each batch's issue links to it.
_Avoid_: epic, tracking issue

**Issue marker**:
The hidden comment that ends a published issue and names the skill, the batch and its findings (`<!-- ai-slop-design batch B4 · DS-021 -->`), by which a re-run publish finds the issue again instead of opening a second.
_Avoid_: tag, label (labels are the tracker's)

**Report issue**:
The one issue a scheduled run keeps (`<!-- ai-slop-audit: report -->`, `<!-- deps-review report -->`): its body holds the open findings outside the batches and the commit of the run that last wrote it, with what that run left when it ended PARTIAL, the state the next run reads from a fresh clone; each run that changes something adds one comment with the new and gone findings.
_Avoid_: weekly issue, digest

**Fallout**:
Imports, types and exports that become unused because of a fix, removed with it.
_Avoid_: cleanup, side effects

**Trust boundary**:
A point where data enters from outside the code's control (user input, network, environment, files, deserialization, auth); checks there are security and stay.
_Avoid_: edge, input layer

**Handoff**:
Work passed to whoever owns its cure instead of being patched where it was found. Three senses, told apart by where the word sits:
- _Status_ (`handoff:<skill>` on a code audit finding): the cure is a new interface rather than a removal, so the finding goes to design work (`handoff:codebase-design` when that skill is installed, `handoff:design` otherwise; every `shallow-module` finding starts there); or another skill owns it, as frontend duplication is marked `handoff:ai-slop-design` once the design audit's ledger exists and its inventory holds every file of the group.
- _Keep reason_ (`handoff` after a `chosen` verdict in a design keep file): the whole page sits in a lane and needs a new direction from `craft <surface>`, not a patch.
- _Batch kind_ (`handoff` in a design plan's batch heading): one lane and every surface in it, worked by a restyle; see **Handoff batch**.
_Avoid_: rejection, deferral

### Prose

**Tell**:
A pattern whose frequency marks text as machine-written, whatever the text says.
_Avoid_: AI-ism, slop word, red flag

**Tier**:
How much evidence a tell needs before rewriting: S on one sighting, M unless a keep reason applies, W only when its density metric is flagged.
_Avoid_: severity, level

**Sweep**:
One pass over a text, category by category, that resolves every scanner hit and reads for the tells no regex sees.
_Avoid_: scan (the scanner's step within a sweep), lint, check

**Keep file**:
A TSV of hits and metrics deliberately left in the text, each with a reason (`quote`, `voice`, `literal`, `term`, `dialogue`, or `fp` for a hit that is not a tell). The prose scanner and doc-truth each read one at the repository root on every run, named after the skill (`.slop-prose-keep.tsv`, `.doc-truth-keep.tsv`) and committed with the fixes, so an exception judged once is not judged again; `--keep FILE` adds another, for text outside a repository.
_Avoid_: allowlist, ignore file

### Design

**Reflex**:
A design choice that appears whatever the subject: the default a model reaches for on any brief in the category. Wrong only when nothing (brief, brand, content) chose it.
_Avoid_: AI look, slop style, cliché

**Usability defect**:
A trait of a surface that gets in the way of the task it exists for: a long list nobody can sort, a page whose next action cannot be told. Wrong even when the brand chose it, where a reflex is wrong only when nothing did; content that does not need the remedy (a list short enough to read whole), accessibility, third-party markup or an explicit line in the brief excuses it. Its cure is presentation, or behaviour when it needs new words, props, state or a data call.
_Avoid_: reflex, UX issue, bad practice

**Direction**:
The plan a craft run commits to before writing code: palette, type roles, layout concept, one memorable element, one motion moment, each with the reason it fits the subject.
_Avoid_: theme, style, moodboard

**Lane**:
A saturated aesthetic family a page can fall into even when it avoids every catalogued reflex (cream + serif + clay; near-black + one neon accent; broadsheet hairlines; neo-brutalist offset shadows; the SaaS card kit).
_Avoid_: trend, aesthetic, vibe

**Surface**:
A route or page plus the components only it reaches. Routes that render the same page are one surface, named by the first one declared, and so is a Filament resource with all its pages, named by the path of its panel and its slug. Components reached by several surfaces, or by none a static read can find, form the `shared` unit, so every frontend file belongs to exactly one unit. The unit an audit judges and counts coverage by.
_Avoid_: page (one surface may render several), screen, view

**Planned**:
Three things carry this value in the design ledger, so name the one that has it:
- a _rule_ (`Status: planned` in `USABILITY.md`): enough of its judged findings were real, so they may enter a plan; its opposite is `report-only`.
- a _finding_ (`status: planned` in `findings.md`): it is in a batch that nobody has worked yet; it moves to `fixed`.
- a _batch_ (`Status: planned` in `plan.md`): it is written and waits to be worked; it moves to `done`.
_Avoid_: "planned" alone in a sentence that speaks of two of them

**Unread route**:
A route a project declares in code that a static read cannot follow to its address or its page. The inventory lists it as written, with its place and one reason (`dynamic path`, `dynamic page`, `handler not found`, `page not found`); its files stay in the `shared` unit and are judged there, so it never makes a report PARTIAL as an **unread format** does.
_Avoid_: skipped route, missing route, unsupported route

**Unread format**:
A view format present in a project that the design scanner has no reader for (Twig, ERB, Razor, Handlebars, EJS, Pug, Liquid, Jinja). Its files belong to no surface unit; the inventory counts them by extension, and one of them is enough to make the audit's report PARTIAL. Reported, not supported.
_Avoid_: skipped file (that is a type with no pages in it, or a vendored one), unsupported language

**Reconcile**:
The step of a re-run design audit that compares a fresh scan with the ledger's findings and keep file: a finding whose hit is gone is fixed, one still there is open, one a keep line now covers is resolved, and a hit no finding or keep line covers is new. A finding whose file is in another unit now takes that unit as its **surface**. It replaces a separate verify mode.
_Avoid_: verify, diff, rescan (the rescan is its input)

**Restyle**:
A craft run on an existing surface (`craft <surface>`), usually a sweep's or plan's `handoff`: the brief is read from the page, content and behaviour stay unchanged, and the direction is checked against the lane the page sat in.
_Avoid_: redesign, reskin, makeover

**Design system**:
A project's tokens and shared components, which give each role one look on every surface. Read from the code (the token file, the shared component folder), never from a document that restates it.
_Avoid_: UI kit, theme, style guide

**Role**:
What an element does in the interface (a text field, an action, a container, a status label, media), whatever tag or component renders it.
_Avoid_: element, component type, widget

**Drift**:
One role rendered with different values (radius, height, border, focus ring, colour) on different surfaces when nothing chose the difference: a square input on one page, a pill on another.
_Avoid_: inconsistency, deviation, variance

**Bypass**:
A raw element styled in place where the design system already has the component for its role (`<input className="…">` next to an `Input`).
_Avoid_: override, one-off, escape hatch

**Token/component batch**:
A design plan's batch that replaces copies and drift across surfaces (repeated class strings, duplicate CSS blocks, untokened colours, a role in drift) with one token or component, in three steps: expand adds it, migrate swaps it in a few surfaces at a time, contract removes what the copies left. Planned before every other kind.
_Avoid_: refactor, design-system ticket

**Surface batch**:
A design plan's batch holding one surface's reflexes, judgment-only finds, copy and the usability defects presentation alone cures, fixed in one sweep.
_Avoid_: page fix, route ticket

**Behaviour batch**:
A design plan's batch holding the usability defects of one surface whose cure changes what the page does (sorting, pages, filters, a missing state), with the API change each one needs. Written as a request for development work, since no sweep or restyle may change behaviour; the surface and handoff batches of the same surface wait for it.
_Avoid_: feature ticket, backend batch

**Handoff batch**:
A design plan's batch naming one lane and every surface that sits in it, worked by a restyle instead of patches.
_Avoid_: redesign ticket, lane fix

### Buyer panel

**Panel**:
A fixed set of synthetic buyers for one idea, built once from a segment plan and kept in `.buyer-panel/<slug>/`; a generator of hypotheses, never market evidence.
_Avoid_: survey, focus group, sample (they imply real people)

**Buyer**:
One model-written person of a panel: segment, budget, habits, current solution, last spend, a need that would make them look for something new and one honest objection, unchanged across rounds.
_Avoid_: persona, respondent, customer (respondent stays only inside quoted research note headings)

**Round**:
One offer at one price shown to the panel's buyers in fresh contexts, with its answers, scores, numbers and report in `rounds/<label>/`. Several rounds run together for one question form a series (the price series `p<n>`).
_Avoid_: run, wave, iteration

**Anchor**:
One of five fixed statements of purchase intent, from "definitely not" to "definitely", that the judge matches a buyer's free reaction to; intent is never asked as a number.
_Avoid_: rating, score label, Likert point

**Grounding**:
Comparing what real people did (interviews, a smoke test, pre-sales) with what the panel predicted for the same offer, and storing the ratio in the project's `.buyer-panel/grounding.jsonl` so later rounds of every panel show a corrected figure.
_Avoid_: validation, calibration (calibration means the scanners' corpora here)

**Reason-giver**:
A buyer whose base answer was PASS for the reason a `fix` round targets; only they see the changed offer in its screening rounds.
_Avoid_: objector, detractor

### Dependencies

**Network choice**:
What deps-review may send, asked once before the first call and kept in its ledger: `allow` (package manager commands, plus OSV, the public registry, GitHub releases through `gh api` and endoflife.date), `package-manager` (the commands only) or `offline` (nothing).
_Avoid_: consent, opt-in, online mode

**Private package**:
A dependency whose name must not leave the machine: the project's own scope, a scope or registry configured elsewhere than the public registry, a path, workspace, VCS, URL or alias dependency. Listed in the report as `not sent`, with its reason.
_Avoid_: internal package, secret

**Recording**:
One saved call (a package manager command, a `gh api` call or an HTTP request) and its answer, replayed in place of the real call when `DEPS_REVIEW_REPLAY` names its folder. With `DEPS_REVIEW_RECORD` naming the same folder, only the calls missing a recording run for real and are saved.
_Avoid_: mock, stub, cassette

**Upgrade impact**:
What one upgrade brings and costs, attached to its outdated finding: benefits quoted from the release notes or advisories with their link, the breaking changes the releases announce, and the evidence, each changed API found in the code with file and line.
_Avoid_: changelog summary, risk score

**Pull request verdict**:
deps-review's judgement on one open Dependabot or Renovate pull request, from the upgrade impact at the pull request's version: `merge`, `update-code`, `check` or `wait`, with its reasons. A verdict advises; the developer merges.
_Avoid_: approval, auto-merge

**Advisory**:
A published vulnerability record for a package version (from the package manager's audit or OSV), with its id, severity, link and first fixed version; deps-review reports each one it finds in an installed version.
_Avoid_: CVE (one kind of id), vulnerability alert, warning

**Test baseline**:
The project's test results recorded before the first change (`checks.json` in `.deps-review/`, `checks.md` in `.slop-audit/`, `base.json` for perf-check's timings): the commit, the commands and every failing test by name, so a change is judged against what already failed.
_Avoid_: snapshot, golden run

**Scheduled run**:
A run started by a timer instead of a person (a cloud scheduled task, cron or Task Scheduler), from a fresh clone; it asks nobody, writes only its ledger and one report issue, and changes no code.
_Avoid_: cron job (one way to start it), background run

### Docs and tests

**Claim**:
Anything a doc says the repository has (a linked file, a heading, a script, a flag, an npm script, a make target, an environment variable the code reads), which doc-truth checks against the repository.
_Avoid_: statement, assertion (a test's word)

**Mutant**:
The code with one small change (`<` to `<=`, a return value dropped, a call removed), run against the project's tests by mutation-check.
_Avoid_: variant, fault

**Survivor**:
A mutant every test still passes on: either equivalent (no input tells it from the code) or a gap, a behaviour no test checks.
_Avoid_: escaped bug, miss

### Orchestration

**Job**:
Work split into independent units, run inline or across parallel workers.
_Avoid_: task, workflow, run

**Unit**:
The smallest piece of a job; it needs no output from any unit except its blockers.
_Avoid_: item, chunk, step

**Blocker**:
A unit that must be done before another unit of the same job starts: a dependency the plan declares, or an earlier unit in plan order that edits the same files.
_Avoid_: dependency (the plan's word for the declared kind only), prerequisite

**Frontier**:
The pending units whose blockers are all done, the only ones a job may start; it grows each time a unit is done, without waiting for the rest.
_Avoid_: wave, ready queue

**Integration branch**:
The branch a job that changes code merges every done unit into, and from whose tip each unit starts, so a unit sees its blockers' changes.
_Avoid_: feature branch, release branch

**Checkpoint**:
The `<!-- unit:<id> done -->` marker a worker writes after finishing a unit; it outranks every other record of progress.
_Avoid_: savepoint, progress flag

**Watchdog**:
The background script that measures free memory and writes stop flags when it falls below the reserve.
_Avoid_: monitor, supervisor

### Performance

**Benchmark**:
One command that runs a slow path on the same input every run, with an assert on the result, so `bench.py run` can time it again after every change.
_Avoid_: test (it passes or fails; a benchmark gives a time), load test

**Noise**:
The spread of repeated runs of one benchmark: the interquartile range, q1 to q3, the middle half of the timings. A change beats it when, timed in pairs against the code before it, it wins enough pairs for a sign test at p <= 0.01 and the median pair gains at least 5%.
_Avoid_: variance, error margin, jitter

**Pair**:
One run of the code before a change and one of the code after it, back to back in alternating order, so both see the same machine load; `bench.py ab` times 20.
_Avoid_: trial, sample (one timing)

**Hot spot**:
A profile row with a large own time in the project's code; every change perf-check tries names the one it targets.
_Avoid_: bottleneck (a guess until the profile shows it), slow code

### Learning

**Verdict**:
The judgment recorded on one scanner hit after review (`tell`: a real one, fixed; `kept`: a real one left with a reason; `fp`: not what the rule names), kept per user so a rule's measured precision can move its tier.
_Avoid_: rating, feedback, label (the verdict's field, not the record)

**Lesson**:
A note a skill writes when the user corrects what it did, or when a job fails for a cause it could have avoided; about the project, it is read at the start of the next run there; about the skill itself, it becomes an issue draft for the user to open, never an edit of the skill.
_Avoid_: memory (the agent's own), learning (the verdicts' tier changes), retro

### Distribution

**Scope**:
Where an installed skill lives: global (the user's home folder), project (inside the repository, committed) or local (inside the repository, kept out of git; Claude Code only).
_Avoid_: level, target

**Hook plugin**:
A Claude Code plugin under `plugins/<name>` that holds hooks and no skill; installed only through the plugin marketplace.
_Avoid_: extension, add-on

**Rules file**:
The short text a hook plugin injects at session start (`hooks/rules.md` in slop-guard); every line costs tokens in every session.
_Avoid_: prompt, system prompt, reminder
