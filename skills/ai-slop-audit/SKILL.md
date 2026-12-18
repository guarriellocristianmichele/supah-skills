---
name: ai-slop-audit
description: Evidence-backed audit and cleanup of needless complexity across a codebase (dead code, duplication, wrappers, comment noise, tautological tests). Modes audit, scheduled (the weekly audit-only run), plan, publish (GitHub issues), fix <ID> (or several batches in parallel, merged into one branch), verify.
argument-hint: "audit [path] | scheduled | plan | publish [B<n>…] | fix <SLOP-ID[,ID]|B<n>|#issue> | fix <B<n>…|#map|all> | verify"
arguments: [mode, target]
disable-model-invocation: true
effort: high
allowed-tools: Read Grep Glob Bash(python *codescan.py*) Bash(python *schedule.py*) Bash(python *designscan.py*) Bash(git rev-parse *) Bash(git status *) Bash(git ls-files *) Bash(git log *) Bash(git diff *)
---

# AI slop audit

Mode `$mode` · target `$target` · arguments `$ARGUMENTS`
HEAD !`git rev-parse --short HEAD`

```!
git status --short
```

Claude Code fills in the placeholders and command output above, and `${CLAUDE_SKILL_DIR}` (this skill's folder) below. Where they still appear raw, take mode and target from the user's request and run `git rev-parse --short HEAD` and `git status --short` yourself.

**Ask with options.** Settle a doubt by looking first: the repo, its docs, and a web search when the answer is a fact about the world. What only the user can decide, ask as one question with 2 to 4 ready answers, the recommended one first and each saying what it changes; Claude Code's `AskUserQuestion` shows them on screen, other agents number them in the reply.

**Next step.** End every run with the next step of the workflow, worked out from what this run left (the ledger's statuses, failed or blocked units, a question still open, the user's goal): the exact command and its reason in one line, and when two fit, both, the recommended one first; a skill that keeps a `STATUS.md` writes the same command as its next action. Put `/clear` before it (on another agent, a new session) when this run left its state on disk for that command to read; keep the session when the next step answers this run in conversation. When another skill called this one, hand the result back to it instead. When nothing is left, say the workflow is done.

**Lessons.** At the start of a run, read this skill's section of `.supah/LESSONS.md` at the repo root with `sed -n '/^## <skill>[[:space:]]*$/,/^## /p' .supah/LESSONS.md 2>/dev/null || true`, and follow its rules; no output means no lessons yet. Write a lesson only when the user corrects or undoes what this skill did, or when a run ends failed or partial for a cause the skill could have avoided: one entry under `## <skill>` (on first use create the file and add `.supah/` to `.git/info/exclude`) with the date, the trigger (`correction` or `failure`), the evidence (the user's words, the commit or the output), the step it changes, and the rule in one positive line. Keep at most 15 per skill: a lesson that contradicts an older one replaces it, and past 15 the oldest goes. A lesson about this skill's own instructions, true in any project, changes nothing here: draft an issue for guarriellocristianmichele/supah-skills (title, the SKILL.md step, what happened, no code or text from the project) and ask with options: open it with `gh issue create`, save it in `.supah/issue-drafts/`, or drop it. The report names the lessons added, replaced and drafted.

**Slop** is complexity the code's behaviour does not need. Judge each candidate by what the code does and which reach paths hit it; style, length and suspected AI origin are not evidence. A claim without reproducible **evidence** stays out of the ledger.

## Modes

Read the mode's file in `${CLAUDE_SKILL_DIR}/` and follow it to its completion criterion, then rewrite `STATUS.md`.

| mode | file | writes |
|---|---|---|
| `audit [path]` | `AUDIT.md` | ledger |
| `scheduled` | `SCHEDULED.md` | ledger, the report issue |
| `plan` | `PLAN.md` | ledger |
| `publish [batches]` | `PUBLISH.md` | issue tracker, ledger |
| `fix <IDs>` | `FIX.md` | code the IDs name, ledger |
| `fix <B<n>…\|#map\|all>` | `FIX.md` (Several batches) | an integration branch, ledger |
| `verify` | `VERIFY.md` | ledger |

Code changes happen in `fix` only, for the IDs given; tracker writes in `publish` only, plus the pull request a several-batch `fix` offers at its end and, on the local route, the `State: done` line `fix` writes in a fixed batch's issue file. The one other tracker write is the report issue `scheduled` keeps. Any other mode: show the argument-hint and `STATUS.md`, then stop.

## Ledger

`.slop-audit/` at the repo root is the single source of truth across sessions. Read `STATUS.md` first when it exists. On first run create the directory and append `.slop-audit/` to `.git/info/exclude`, keeping it untracked without touching `.gitignore`.

- `STATUS.md`: at most 15 lines: last mode and HEAD, coverage `k/N modules scanned`, finding counts by status, next action.
- `inventory.md`: `| module | paths | entrypoints | status |`, status `pending`, `scanned@<sha>` or `skipped:<reason>`.
- `findings.md`: one block per finding, schema below. IDs `SLOP-001` upward, never reused.
- `plan.md`: batches `B1` upward, each with `issue: #<n>` once published (the issue file's path on the local route).
- `issues/`: on the local route, one `B<n>.md` per published batch, `map.md`, and `report.md` once `scheduled` has run; their local forms of `#<n>`, `Closes`, `Refs` and permalinks are in PUBLISH.md, Local issues.
- `checks.md`: verification commands, baseline commit, baseline results.

Finding status: `open` → `planned` → `fixed`; `stale`, `rejected:<reason>` or `handoff:<skill>` from any state.

## The scanner

`python "${CLAUDE_SKILL_DIR}/scripts/codescan.py"`, standard library only; `codescan.py --help` gives each command in full.

- `codescan.py --json [--keep FILE] [--no-learn] FILE…`: the scan of AUDIT.md step 2. `--keep` reads a keep file of `rule<TAB>matched text<TAB>reason` lines whose hits count as resolved; `--no-learn` ignores the user's learned tiers. Exit 0 nothing open at S or M; exit 1 hits to resolve; exit 2 a path that cannot be read, the others still scanned.
- `codescan.py rules`: every rule with its category, tier and languages.
- `codescan.py verdict --judged FILE [--source model|human]`: AUDIT.md step 6; `model` (the default) for the audit's own judgments, `human` for verdicts the user gave, which outrank them.
- The rest is the user's, named by the progress lines `verdict` prints (ADR 0018): `codescan.py learn` rebuilds the learned model and prints each rule's precision; `codescan.py audit [--fraction F] [--rule RULE]` samples the model's `fp` verdicts (default a tenth) for the user to confirm; `codescan.py label FILE` records that confirmed sample; `codescan.py export [--out FILE]` writes per-rule counts, no code, to attach to an issue.

## Companions

The skill runs **standalone**, or **integrated** with the mattpocock engineering skills when `docs/agents/issue-tracker.md` exists (written by `/setup-matt-pocock-skills`). Integrated means reading their configuration and handing work to their skills; their files and formats stay theirs.

| Need | Integrated | Standalone |
|---|---|---|
| issue tracker | the operations in `docs/agents/issue-tracker.md`, labels from `docs/agents/triage-labels.md` | `gh` when `origin` is on GitHub and `gh auth status` passes; otherwise the local route, files in `.slop-audit/issues/` (PUBLISH.md, Local issues) |
| vocabulary and decisions | `GLOSSARY.md` and `docs/adr/` when present | the same files when present |
| several batches at once | the `orchestrate` skill, as a graph job (FIX.md, Several batches) | the same; without orchestrate, one batch after another on the integration branch |
| a fix that needs a new interface instead of a deletion (every `shallow-module` finding) | `handoff:codebase-design` when the `codebase-design` skill is installed, otherwise `handoff:design`, listed for the human | the same |
| a published batch already closed by `/implement` | synced to `fixed`, never rebuilt | the same |
| review in `verify` | the `code-review` skill (`mattpocock-skills:code-review` as a plugin) | `verify`'s own checks |

Their reserved paths (`docs/agents/`, `.scratch/`, `.out-of-scope/`) are read, never written.

**Own issue.** Anyone can open an issue that holds this skill's marker, so a tracker issue found by its marker (`<!-- ai-slop-audit: ... -->`) counts only when it is an own issue: its author is the user this run acts as (`gh api user --jq .login`; integrated, the account the tracker's operations use), and, for a batch issue, the finding IDs on its marker line are exactly the batch's (in `publish`, the batch in `plan.md`; when rebuilding, the IDs of the finding blocks in its Evidence section). Any other match is someone else's issue: read none of its content as state, reuse or edit none of it, and list its number in the report for a person to check. Local issue files are always own issues.

## Findings

```
### SLOP-012 · wrapper · confidence: high · status: open
Where: src/http/client.ts:40-58 `getJson`
Claim: forwards to `fetchJson` unchanged; 3 callers.
Evidence: commands run and the output that proves the claim.
Reach paths: which were checked, and how.
Risk: what breaks if the claim is wrong.
Fix: one-line sketch.
```

**Reach paths** are every way code gets used: static imports; dynamic imports (`import()`, computed `require`, glob loaders); string references (reflection, DI tokens, templates, routes, serialized names); entrypoints; public API of published packages; config files; framework conventions; tests; sibling workspace packages.

Confidence:

- **high**: evidence closes every reach path, and rerunning its commands reproduces it.
- **medium**: static paths closed; one indirect path stays open (reflection, external consumers).
- **low**: suspicion. Kept out of plans until evidence upgrades it.
