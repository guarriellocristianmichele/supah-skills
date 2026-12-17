---
name: perf-check
description: Make slow code faster with proof, a repeatable benchmark and a profile, keeping each change only when it beats the noise with the tests green. Use when code or a command is slow, when asked to optimize or speed something up, or to check a claimed speedup.
argument-hint: "<slow path: function, endpoint or command> [test command]"
allowed-tools: Bash(git status *) Bash(git diff *)
---

# Perf check

A **benchmark** is one command that runs the slow path on the same input every time. Its **noise** is the spread of repeated runs: the middle half of the timings, q1 to q3. A **pair** is one run of the code before a change and one after it, back to back. A **hot spot** is a profile row with a large own time. The job: "slow" turned into a number, every change aimed at a hot spot, and every change kept or reverted on a measured verdict.

Claude Code fills in `${CLAUDE_SKILL_DIR}` (this skill's folder) and `$ARGUMENTS` (what the user typed after the skill name); elsewhere, resolve them yourself. The script is `python "${CLAUDE_SKILL_DIR}/scripts/bench.py"`; `run`, `ab` and `profile` execute commands through the shell, so they are not pre-approved: the user sees and confirms each one.

**Ask with options.** Settle a doubt by looking first: the repo, its docs, and a web search when the answer is a fact about the world. What only the user can decide, ask as one question with 2 to 4 ready answers, the recommended one first and each saying what it changes; Claude Code's `AskUserQuestion` shows them on screen, other agents number them in the reply.

**Next step.** End every run with the next step of the workflow, worked out from what this run left (the ledger's statuses, failed or blocked units, a question still open, the user's goal): the exact command and its reason in one line, and when two fit, both, the recommended one first; a skill that keeps a `STATUS.md` writes the same command as its next action. Put `/clear` before it (on another agent, a new session) when this run left its state on disk for that command to read; keep the session when the next step answers this run in conversation. When another skill called this one, hand the result back to it instead. When nothing is left, say the workflow is done.

**Lessons.** At the start of a run, read this skill's section of `.supah/LESSONS.md` at the repo root with `sed -n '/^## <skill>[[:space:]]*$/,/^## /p' .supah/LESSONS.md 2>/dev/null || true`, and follow its rules; no output means no lessons yet. Write a lesson only when the user corrects or undoes what this skill did, or when a run ends failed or partial for a cause the skill could have avoided: one entry under `## <skill>` (on first use create the file and add `.supah/` to `.git/info/exclude`) with the date, the trigger (`correction` or `failure`), the evidence (the user's words, the commit or the output), the step it changes, and the rule in one positive line. Keep at most 15 per skill: a lesson that contradicts an older one replaces it, and past 15 the oldest goes. A lesson about this skill's own instructions, true in any project, changes nothing here: draft an issue for guarriellocristianmichele/supah-skills (title, the SKILL.md step, what happened, no code or text from the project) and ask with options: open it with `gh issue create`, save it in `.supah/issue-drafts/`, or drop it. The report names the lessons added, replaced and drafted.

## The script

`bench.py --help` gives each command in full; the Steps use them in this order:

- `bench.py tools [--json]`: the profilers and `hyperfine` this machine has, with their paths.
- `bench.py run --cmd CMD [--test CMD] [--runs N] [--warmup K] [--metric wall|stdout] [--timer auto|hyperfine|bench.py] [--save FILE] [--json]`: the baseline, `--warmup` untimed runs (default 1) then `--runs` timed ones (default 10). Exit 0 measured; exit 2 refused (arguments, or output that is not seconds); exit 3 the benchmark failed; exit 4 the tests fail.
- `bench.py profile [--profiler auto|cprofile|node|xdebug|blackfire] [--python EXE] [--top N] [--sort own|total] [--json] -- SCRIPT | -m MODULE`: the hot spots, `--top` rows (default 15). Exit 0; exit 2 the script, its runtime (node, php, `--python`) or the profiler asked for is missing; exit 3 the script failed.
- `bench.py ab --cmd CMD --before-dir DIR [--test CMD] [--runs N] [--warmup K] [--min-gain PCT] [--metric wall|stdout] [--save FILE] [--json]`: one change judged in pairs (`--runs` pairs, default 20, at least 7; `--min-gain` the smallest gain worth keeping, default 5%). Exit 0 faster; exit 1 noise or slower; exit 2 refused; exit 3 the benchmark failed; exit 4 the tests fail.
- `bench.py compare BEFORE.json AFTER.json [--min-gain PCT] [--json]`: two runs saved by `run --save` apart in time (another day, another machine state), judged by their spreads; a single change is judged with `ab`. Exit 0 faster; exit 1 noise or slower; exit 2 refused (a missing file, or runs measured with another metric or timer).

`--json` prints the same result as JSON.

## Steps

State lives in `.perf-check/<name>/` at the repo root, `<name>` a short slug of the slow path; on first use add `.perf-check/` to `.git/info/exclude`. The kept changes live on the branch `perf/<name>`, one commit each. When `.perf-check/<name>/` already holds `base.json`, a run was interrupted: switch to `perf/<name>`, read `log.md`, and go on from step 5 with the candidates it has no line for. One benchmark runs at a time: two at once load the machine and skew each other's timings.

1. **Slow path**: the function, endpoint or command in `$ARGUMENTS`, and the input that makes it slow. When the input is unknown, ask with options (a size from the user's report, a fixture from the tests, data the user points to).
2. **Benchmark and tests**: write the benchmark so it is repeatable: fixed input, fixed seed, no network, and an assert on the result so a broken path fails instead of getting fast. It reads the code from the folder it runs in, so the same command times any worktree. For Python, `.perf-check/<name>/bench.py`, called by its absolute path, puts `os.getcwd()` first on `sys.path`, imports the path, times the call with `timeit`, and prints seconds per call on its last line (`--metric stdout`). For Node or PHP, `.perf-check/<name>/bench.js` or `bench.php`, also called by its absolute path, loads the path from `process.cwd()` or `getcwd()`, runs it with the assert, and is timed as a whole command (wall time), like any other command. The test command is the narrowest one from the project's scripts that covers the path. Done when the benchmark exits 0 twice with the same result.
3. **Clean start**: `git status` shows no change in the files the path reaches; when it does, ask with options: commit them first (recommended), or stash them with `git stash push -- <files>` and pop the stash at the end. Then `git switch -c perf/<name>`, and `git worktree add --detach .perf-check/<name>/start` and the same for `.perf-check/<name>/before`: `start` keeps the code as it was, `before` the last kept state. A worktree holds only tracked files: link or build there what the benchmark needs that git ignores (`node_modules`, `vendor`, build output).
4. **Baseline**: `bench.py run --cmd "<benchmark>" --test "<tests>" --save .perf-check/<name>/base.json`. It runs the tests once, then the benchmark 1 + 10 times, and prints the median, the spread and the timer: `hyperfine` for wall time when it is on PATH, else `bench.py`'s own clock. Exit 4: the tests fail before any change; stop and report that. Exit 3: the benchmark failed; fix it in step 2. A `noisy` line (spread above 10% of the median) means the machine is busy: quiet it (builds, browsers, other agents) and measure again; when it stays noisy, carry that into the report.
5. **Profile**: `bench.py tools` lists the profilers installed. `bench.py profile -- .perf-check/<name>/bench.<ext>` (or `-- -m <module>`), saved to `.perf-check/<name>/profile.txt`, picks one by extension and names it on its first line: cProfile for Python (add `--python <the project's Python>`), `node --cpu-prof` for `.js`, Xdebug for `.php` when php loads it, else Blackfire. The hot spots are the top rows by own time in the project's code; `--sort total` shows which project function calls a hot built-in. Every candidate change names the row it targets and why it should help. Leave alone the code no top row points to, however slow it looks.
   - Blackfire prints totals and the URL of a profile page in the user's Blackfire account, where the rows are: ask the user for the top rows from that page.
   - `profiler none`: no profiler for that language is installed, and the line holds one timed run instead. Ask with options: install the profiler it looked for and profile again (recommended), or aim changes with `run` timings of parts of the path, and say in the report that no profile was taken.
6. **One change at a time**, in order of the target row's own time:
   1. Make the change in the working tree.
   2. `bench.py ab --cmd "<benchmark>" --before-dir .perf-check/<name>/before --test "<tests>" --save .perf-check/<name>/c<n>.json`. It runs the tests, then times the before and after code in 20 pairs, alternating which goes first, so both sides see the same machine load. Exit 4: the change breaks the tests; revert it. Exit 0, `faster`: keep it: commit it on the branch with the numbers in the message, then `git -C .perf-check/<name>/before checkout --detach perf/<name>`. Exit 1, `noise` or `slower`: revert it with `git checkout -- <files>`.
   3. Log it in `.perf-check/<name>/log.md`: the change in one line, the row it targets, the verdict and its reason line, the before and after medians and spreads, the change in percent.
   4. After a kept change, profile again: the hot spots move.

   Done when every candidate has a line in the log and `git status` shows a clean tree.
7. **Total**: `bench.py ab --cmd "<benchmark>" --before-dir .perf-check/<name>/start --save .perf-check/<name>/total.json`, then `git worktree remove` both worktrees.

## Report

- The benchmark command, the profiler used (or `none` and what it looked for), the timer, the baseline median and spread.
- Every kept change: what it changed, the profile row, before and after median and spread, the gain.
- The total from step 7, and the branch `perf/<name>` with its commits; merging it is the user's call.
- Every reverted change with its verdict (`noise`, `slower`, breaks the tests) and its numbers.
- Hot spots left untried, and why.

**Completion.** Every change tried has a verdict from `ab` or a failing test run, every kept change has before and after numbers, the tree is clean, and both worktrees are removed.
