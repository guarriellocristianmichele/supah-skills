# Performance changes are kept only when a repeated benchmark beats its noise

A model asked to make code faster rewrites what looks slow: a loop turned into a comprehension, a cache added, a call inlined. Most such changes are never timed, some are slower, and each one makes the code harder to read. ADR 0004 settled the same kind of question for memory: orchestrate measures free RAM before it dispatches instead of estimating it. perf-check applies that rule to speed: a change is kept only when a measurement says it helped.

The skill turns the slow path into a benchmark, one command that runs it on the same input every time. `scripts/bench.py run` times it several times (1 warmup and 10 measured runs by default) and reports the median and the spread, the interquartile range. `profile` runs a Python benchmark once under `cProfile` and lists the functions by own time. `ab` judges one change: it times the code before the change (a git worktree of the last kept state) and after it in pairs, and gives a verdict: faster, noise or slower. A change is tried only on a hot spot the profile shows, and kept only on `faster` with the tests green; everything else is reverted and listed in the report.

## Decisions

- A verdict comes from pairs, not from two blocks of runs. On a machine running other agents, six blocks of the same unchanged benchmark had medians from 0.26 s to 0.37 s, and comparing blocks (the middle halves apart, the gain above 5% and both spreads) kept a change that only added a comment in 1 of 4 tries under load. Back-to-back pairs see the same load, so its drift cancels in each pair's ratio.
- Each pair takes turns at going first, so a cache warmed by the previous run favours neither side.
- A change is faster when the after run wins so many of the pairs that a change doing nothing would win as many at most once in a hundred (a one-sided sign test, p <= 0.01), and the median pair gains at least 5%. The sign test counts wins only, so one run hit by a background job moves it by one pair at most. The 5% floor keeps a real but tiny gain from costing a harder line of code. 20 pairs is the default; under 7 the test can never pass, so `ab` refuses. A first paired rule, 3 pairs in 4 won, kept the comment-only change in 3 of 6 tries with two benchmarks running at once; the sign test kept it in none of 8 tries under the same load and under the full test suite.
- `compare` stays for two runs saved apart in time. Its verdict needs the middle halves apart and a gain above both 5% and each run's spread, because drift between them is unknown.
- `run --test` and `ab --test` run the project's tests before timing, and a red run exits without measuring or saving, so a change that breaks behaviour can never be kept for its speed.
- With `--metric stdout` the benchmark prints its own seconds, from `timeit`, so interpreter start-up does not dilute a short path. Wall time is the default for whole commands.
- Standard library only (ADR 0002): `cProfile` and `timeit` always work for Python. Other tools are called only when installed, found on `PATH`, and the report names the one used: `node --cpu-prof` for JavaScript, Xdebug and then Blackfire for PHP, `hyperfine` for whole commands. With none for the language, `profile` times one run itself and says `profiler none`, so a run never stops on a missing tool.
- Xdebug comes before Blackfire: its profile stays on the machine and gives rows the script reads; Blackfire uploads the profile to the user's account and gives totals and a link.
- `hyperfine` times `run`, not `ab`: it runs every repetition of one command before the next, which is the block design rejected above. It subtracts the shell's start-up, so runs timed by hyperfine and by the script differ by that much, and `compare` refuses to mix them.

## Considered options

- Mean and standard deviation: rejected. One slow run from a background job moves both, and timings are skewed, never normal.
- Blocks of runs compared by overlap and a floor: rejected for single changes (above); kept as `compare` for runs taken apart.
- A signed-rank test on the pair ratios: rejected for now. It has more power for small gains, but the sign test is one line to explain in a report, and the 5% floor already sets aside the small gains where power would matter.
- Optimizing by reading the code: rejected. It is the guess this skill exists to replace.

## Consequences

- A change to the verdict, the floor or the defaults comes with a test in `tests/test_perf.py`, which times a known slow function, its known fix and a change that does nothing, and checks known timings for every verdict.
- Judging a change needs both versions runnable at once: the skill keeps the last kept state in a worktree, and the benchmark reads the code from the folder it runs in. What git ignores (`node_modules`, `vendor`, build output) has to be linked or built in the worktree.
- A gain the machine's noise hides cannot be kept. The skill says so and asks the user to quiet the machine or time more pairs, never to lower the bar for one change.
- Pages in a browser are a later step; the skill measures code and commands.
