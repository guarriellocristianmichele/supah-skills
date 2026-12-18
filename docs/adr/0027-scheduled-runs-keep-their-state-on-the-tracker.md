# Scheduled runs keep their state on the tracker

A maintainer wants the code audit to run every week without remembering it. The audit's state is its ledger, `.slop-audit/`, which `.git/info/exclude` keeps out of every commit, so a cloud scheduled task, which clones the repository's default branch afresh on each run, starts with none of it. Without state, each run would judge the whole codebase again and report the same findings every week.

The tracker already holds most of that state: `publish` writes each batch's findings into its issue, with the evidence and a marker, and the map issue names the audited commit. ai-slop-audit gains a mode, `scheduled`, that reads the tracker back as its ledger and keeps one more issue, the **report issue**, for what is not batched yet.

## Decisions

- One report issue per repository, found by the marker `<!-- ai-slop-audit: report -->` at the end of its body, as `publish` finds its own issues by theirs. Its body is the state the next run reads: the last audited commit (`Last run: @<sha>`) and the open findings outside the batches, in the ledger's finding schema. Each run that changes something adds one comment with the new and gone findings, so the issue's history is the audit's history.
- A run whose last run was complete (`COMPLETE: N/N modules`) and with no code change since its commit (`git diff --quiet <last> HEAD`) writes nothing. Silence on the report issue means nothing changed and nothing is left.
- A PARTIAL run is never unchanged. `Last run` names the commit it audited, its status names the budget that stopped it (time, turns or context), and a `Left:` line names the rows and categories still owed, plus the whole-repository passes. The next run resumes from that line, fanning out through `orchestrate` past three units, and writes PARTIAL again only with what is still left. `scripts/schedule.py decide` reads the two lines and makes the stop or resume decision, so `tests/test_audit_schedule.py` covers it; any status it cannot read resumes. Report issue #87 is why: a first run wrote PARTIAL after a scanner pass alone, named HEAD, and the next run read that as unchanged and stopped.
- A complete run checks every category against every row it owes, then the cross-module pass, falsification and record. The scanner pass alone is evidence for those categories, so a run that stops there is PARTIAL.
- A run in a fresh clone rebuilds `.slop-audit/` from the issues: every inventory row starts at the last audited commit, so the audit's own rule (a row whose paths are unchanged moves to HEAD without a rescan) limits the scan to what changed. Batched findings come from the batch issues and take their status from the issue's state; the rest come from the report body. A finding already on the tracker is never judged again, and a person rejects one by editing its status in the body.
- The run is audit-only. It writes the ledger and the report issue; code, commits, branches, pull requests, batch issues, labels and closing issues stay with a person, who runs `plan`, `publish` and `fix` from the report. `plan` in a fresh clone rebuilds the ledger the same way, so the report can be worked from any clone.
- Nobody answers a scheduled run, so a question goes into the report with its options and the item waits.
- The tracker is reached through `gh api` REST calls: the GitHub proxy of Claude Code's cloud sessions refuses GraphQL, which `gh issue` uses.
- Projects without a tracker run the same mode on the local route: the report is the file `.slop-audit/issues/report.md` and the local ledger is the state. Its timer is cron or Task Scheduler running `claude -p "/ai-slop-audit scheduled"`. `/loop` does not fit: it fires only while its session stays open, and it hands a user-invoked skill to Claude as plain text.

## Considered options

- Commit the ledger to the repository, or to a branch of its own: rejected. The ledger stays untracked by design, and a scheduled run that commits or pushes is a run that writes to the repository, which the spec rules out.
- One new issue per run: rejected. A weekly issue fills the tracker with copies of the same findings.
- A GitHub Actions workflow on a `schedule` trigger: not chosen. It needs an API key stored as a repository secret and runs outside the session tools the skill is written for; a cloud scheduled task needs neither.
- Rebuilding state from the map issue alone: rejected. The map lists batches, and findings outside any batch (report-only ones, those not planned yet) would be judged again every week.

## Consequences

- The run itself has no automated test: acceptance is one real scheduled run that opens or updates a single report issue, repeated while it ends PARTIAL until `Last run` names HEAD complete, and then a run with no code change that adds nothing. `tests/test_audit_schedule.py` checks the stop or resume decision and the instructions the agent follows.
- Finding IDs on the tracker continue from the highest one seen there. A local ledger with unpublished findings numbers apart from it, so a person working from the report plans in a clone without `.slop-audit/`.
- A report body past GitHub's 65,536 characters keeps each finding's header and location, and its full block stays in the comment that first reported it.
- A history rewrite that drops the last audited commit turns the next run into a first run, and its comment says so.
- `deps-review scheduled` follows the same pattern with a report issue of its own, with the differences below.

## deps-review

A maintainer also wants new advisories against the project's dependencies to surface within a week. `deps-review` gains the same `scheduled` mode, with three differences.

- Advisories are published without any commit to the repository, so a run cannot stop on `git diff --quiet`. Every run audits again, and `deps.py report` compares the rows it finds with the report body's: an advisory by manifest, package, installed version and advisory id, an outdated package by manifest, package, installed version and update kind, plus the set of manifests the run could not query whole. Equal keys write nothing, so silence still means nothing changed; dates and text are never compared. The marker is `<!-- deps-review report -->`.
- The state needs no ledger rebuild. The audit re-queries everything, so the tracker only says what is already taken care of: a row stays out of the report while an open batch issue of the user's upgrades that package from that version (for an advisory, naming its id), or while that issue is closed as not planned or labelled `wontfix`. DEP IDs differ between clones, so the comparison never uses them. The map issue is named in the body. Only issues the signed-in user opened count, with an exact marker line, as for `publish` (ADR 0023).
- The first-run network question (ADR 0023) cannot be asked. The choice comes from the schedule's prompt (`/deps-review scheduled allow`), so the person who sets up the schedule answers it; else from a stored choice on a local machine; else it is `offline`, the most private, and the report asks for a choice. A committed choice stays refused: it would answer the question for anyone who can push. A manifest audited offline, failed, or cut off from a host keeps its rows from the last body, so an outage never reports advisories gone. The cloud's default network does not reach `api.osv.dev` or `endoflife.date`; the setup adds them to the environment's allowed domains.

The script makes the tracker calls itself, through `gh api` REST requests, so the comparison is code and `tests/test_deps_report.py` covers it with a fake `gh`. Acceptance is still one real scheduled run that opens or updates a single report issue, and a second run with no dependency change that adds nothing.
