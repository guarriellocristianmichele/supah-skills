# scheduled

The weekly run, started by a timer instead of a person: a cloud scheduled task (`/schedule`) from a fresh clone of the default branch, or a local recurring run (Running it every week, below). It audits what changed since the last run and keeps one **report issue** up to date (ADR 0027).

The run writes the ledger and the report issue only. Code, commits, branches, pull requests, batch issues, labels and closing an issue stay with a person: `plan`, `publish` and `fix`, run by hand from the report. Nobody answers during a scheduled run: where another mode would ask with options, write the question and its options, recommended first, into the report, and leave that item undone.

## Steps

1. **Route.** The route in SKILL.md's Companions table. On a tracker, make every call through `gh api` REST requests: the cloud's GitHub proxy refuses GraphQL, which `gh issue` and `gh pr` use. Integrated, follow `docs/agents/issue-tracker.md` and send each of its `gh issue` operations as the matching `gh api` call. `{owner}/{repo}` in a path is filled by `gh api` from `origin`; when it cannot be, write them from `git remote get-url origin`. Without a tracker, the local route: the report is the file `.slop-audit/issues/report.md`, read in step 2 instead of the tracker, and the ledger is the state.
2. **State.** List the issues whose body holds an ai-slop-audit marker: `gh api --paginate "repos/{owner}/{repo}/issues?state=all&per_page=100" --jq '.[] | select(.pull_request == null) | select((.body // "") | contains("<!-- ai-slop-audit:")) | {number, state, state_reason, title, body, author: .user.login}'`, then keep only own issues (SKILL.md, Own issue: compare `author` with `gh api user --jq .login`) and list the rest in the report as someone else's issues. The report issue is the own issue whose body ends with `<!-- ai-slop-audit: report -->`: exactly one is used, the oldest open one when several match, and the others are listed in the report as duplicates for a person to close. None: this is the first run, with no last commit.
3. **Unchanged.** A first run goes on to step 4. Otherwise read `<last>` from the report's `Last run: @<sha>` line. A fresh clone may be shallow: when `git cat-file -e <last>` fails, run `git fetch --unshallow`, and if `<last>` still does not resolve, the history was rewritten, so audit as a first run and say so in the comment. When `git diff --quiet <last> HEAD` exits 0, the run writes nothing, on the tracker or in the ledger, and ends with `No change since @<last>`.
4. **Audit.** When `.slop-audit/` is missing, rebuild it first (Ledger from the tracker, below). Then follow AUDIT.md steps 2 to 6 on the rows its step 3 sends back to `pending` (every row on a first run, after its step 1). A finding found again keeps its ID, and an `open` or `planned` finding not found again becomes `stale`.
5. **Report.** Compare with the state: **new** findings are the IDs this run created; **gone** findings are those the state held `open` or `planned` that are now `stale` or `fixed`. Then:
   - First run: create the report issue (`gh api repos/{owner}/{repo}/issues -f title='AI slop audit report' -F body=@<scratchpad>/report.md`) with the body template below.
   - Later runs with something new or gone: add one comment with the comment template (`gh api repos/{owner}/{repo}/issues/<n>/comments -F body=@<file>`) and rewrite the body (`gh api -X PATCH repos/{owner}/{repo}/issues/<n> -F body=@<file>`).
   - Code changed and nothing new or gone: rewrite the body's `Last run` line only, so the next run diffs from here.
   - A PARTIAL audit keeps the previous commit in `Last run` and names the rows still pending, so the next run scans them again; its findings are already in the body and keep their IDs.
   On the local route, the body is the file after its `State: open` line, and each comment is a `## Run @<last>..@<sha>` section appended to the file.
6. **End** with the next step, also the comment's last line: `/ai-slop-audit plan`, then `publish`, in a clone, to batch the new findings.

**Completion.** Either the run wrote nothing because no code changed, or the report issue (exactly one, found by its marker) has a `Last run` line naming HEAD (the previous commit on a PARTIAL audit) and every new and gone finding of this run sits in one comment, or in the body on a first run.

## Ledger from the tracker

A fresh clone has no `.slop-audit/`; the tracker holds what earlier runs judged, so those findings are read back and never judged again. Create `.slop-audit/` as SKILL.md's Ledger section says, then:

- **Inventory.** AUDIT.md step 1, then every row that is not `skipped:` becomes `scanned@<last>`. AUDIT.md step 3 then sends back to `pending` exactly the rows with changes since `<last>`, new modules included.
- **Batches.** Each own issue whose marker names a batch (`<!-- ai-slop-audit: B3 SLOP-004 SLOP-007 -->`) becomes a `plan.md` batch with `issue: #<n>`, and the finding blocks in its Evidence section become findings: `planned` while the issue is open, `fixed` when closed as completed, `rejected:wontfix (#<n>)` when closed as not planned or labelled `wontfix`.
- **Report.** The finding blocks under the body's `## Open findings outside the batches` become findings with the status each block names; a person rejects one by editing its status to `rejected:<reason>`.
- **Map.** The newest own issue titled `AI slop audit @<sha>` is the map, named in `STATUS.md`.
- **IDs.** The next ID is one above the highest `SLOP-` ID seen in any of these own issues.

## Templates

Locations are permalinks pinned to the scanned commit, as in PUBLISH.md's issue template. Past GitHub's 65,536-character body limit, keep each finding's header, `Where:` and `Claim:` lines in the body and its full block in the comment that first reported it, where the rebuild reads it.

Body:

```markdown
> Kept by `/ai-slop-audit scheduled`. Each run that changes something adds a comment; this body is the state the next run reads. Set a finding's status to `rejected:<reason>` to keep it out of later runs.

Last run: @<sha> · <YYYY-MM-DD> · COMPLETE: N/N modules
Map: #<map> (or none)
Findings: <count by status>

## Open findings outside the batches

<finding blocks, SKILL.md schema>

<!-- ai-slop-audit: report -->
```

Comment:

```markdown
Run @<last>..@<sha> · <k> new, <m> gone · COMPLETE: N/N modules

## New

<finding blocks>

## Gone

- SLOP-012 (#45): stale, the evidence no longer reproduces at <sha>

## Questions

<one per doubt, with its options, recommended first>

Next: `/ai-slop-audit plan`, then `publish`, in a clone, to batch the new findings.
```

## Running it every week

- **Cloud, with a tracker.** `/schedule` in Claude Code, or claude.ai/code/routines: the repository, a weekly cron such as `0 6 * * 1` (UTC), and the prompt `/ai-slop-audit:ai-slop-audit scheduled` when the plugin is added to the claude.ai account (claude.ai/customize/plugins), or `/ai-slop-audit scheduled` when the skill is committed under the repository's `.claude/skills/`. Skills under `~/.claude/` and user-scope plugins stay on the machine that has them. GitHub access comes from the GitHub connector or `/web-setup`; the default network allowlist includes GitHub.
- **Local, with or without a tracker.** A headless run on the machine's timer, in the repository: `claude -p "/ai-slop-audit scheduled" --permission-mode acceptEdits --allowedTools "Read,Grep,Glob,Bash(python *),Bash(git *),Bash(rg *),Bash(gh api *)"`. With crontab: `0 6 * * 1 cd /path/to/repo && <that command>`. On Windows, put `cd /d C:\path\to\repo` and the command in a `.cmd` file and run `schtasks /Create /SC WEEKLY /D MON /ST 06:00 /TN ai-slop-audit /TR C:\path\to\weekly-audit.cmd`. The timer is cron or Task Scheduler rather than `/loop`: a loop fires only while its session stays open, and it hands a user-invoked skill like this one to Claude as plain text.
