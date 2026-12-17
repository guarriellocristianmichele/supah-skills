#!/usr/bin/env python3
"""Measured performance: time a benchmark, judge a change in pairs, compare two runs, profile Python. Stdlib only.

  bench.py run --cmd "CMD" [--runs N] [--warmup K] [--metric wall|stdout] [--test "CMD"] [--save FILE] [--json]
      Run CMD K times unmeasured (default 1), then N times measured (default 10), and report the
      median and the spread of the timings: the interquartile range, q1 to q3, the middle half of
      the runs. --metric wall (default) times the whole command; stdout reads the seconds from the
      last line CMD prints (a timeit result). --test runs the project's tests once first, so a change
      that breaks them is never measured. --save writes the runs to FILE for `compare`.
      Exit 0 measured; 2 refused (arguments, output that is not seconds); 3 CMD failed on a run;
      4 the tests fail (nothing measured, nothing saved).
  bench.py compare BEFORE.json AFTER.json [--min-gain PCT] [--json]
      For two runs saved apart in time; a single change is judged with `ab`. Verdict: faster when the middle half of the AFTER runs sits wholly below the middle half of
      the BEFORE runs (after q3 < before q1) and the median gained at least the floor: PCT percent
      (default 5) or the larger spread of the two runs in percent of its median, whichever is more;
      slower when it sits wholly above by as much; noise otherwise. Exit 0 faster (keep the change);
      1 noise or slower (revert it); 2 refused (a missing file, runs measured with another metric).
  bench.py ab --cmd "CMD" --before-dir DIR [--runs N] [--warmup K] [--metric wall|stdout] [--test "CMD"]
             [--min-gain PCT] [--save FILE] [--json]
      Time the code before a change (CMD run in DIR, a worktree of the last kept state) and after it
      (CMD run in the current folder) in pairs, alternating which side goes first, so both sides see
      the same machine load. Verdict: faster when the after run won so many pairs that a change doing
      nothing would win as many at most 1 time in 100 (a one-sided sign test, p <= 0.01) and the
      median pair gained at least PCT percent (default 5); slower the other way round; noise
      otherwise. N is 20 pairs by default, 7 at least. --test runs in the current folder first.
      Exit 0 faster (keep the change); 1 noise or slower (revert it); 2 refused; 3 CMD failed; 4 tests fail.
  bench.py profile [--python EXE] [--top N] [--sort own|total] [--json] -- SCRIPT [ARGS] | -m MODULE [ARGS]
      Run a Python script or module once under cProfile and list the functions that take the most
      time, by own time (default) or by total time with callees. Exit 0; 3 the script failed.

CMD runs through the shell, exactly as written, from the current folder (or DIR for `ab`'s before side).
"""
import argparse
import json
import math
import os
import pstats
import statistics
import subprocess
import sys
import tempfile
import time

NOISY_PCT = 10.0
ALPHA = 0.01  # the sign test's p-value for a verdict in `ab`
MIN_PAIRS = 7  # the fewest pairs that can reach ALPHA: 7 wins of 7 give p = 0.0078
FIELDS = ("metric", "median", "q1", "q3", "spread", "spread_pct", "min", "max")


def refuse(message, code=2):
    print(f"bench.py: {message}", file=sys.stderr)
    sys.exit(code)


def secs(value):
    return f"{value:.4g} s"


# ---------- run ----------

def once(cmd, metric, cwd=None):
    """One run of CMD: its seconds, or None and the tail of its stderr when it fails."""
    start = time.perf_counter()
    proc = subprocess.run(cmd, shell=True, cwd=cwd, stdout=subprocess.PIPE if metric == "stdout" else subprocess.DEVNULL,
                          stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    elapsed = time.perf_counter() - start
    if proc.returncode:
        return None, f"exit {proc.returncode}: " + " | ".join(proc.stderr.strip().splitlines()[-5:])
    if metric == "wall":
        return elapsed, ""
    lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    try:
        value = float(lines[-1])
    except (IndexError, ValueError):
        refuse(f"--metric stdout needs the last line CMD prints to be seconds, got {lines[-1] if lines else 'nothing'!r}")
    if value <= 0:
        refuse(f"--metric stdout needs a positive number of seconds, got {value}")
    return value, ""


def summary(samples):
    q1, median, q3 = statistics.quantiles(samples, n=4, method="inclusive")
    spread = q3 - q1
    return {"median": median, "q1": q1, "q3": q3, "spread": spread,
            "spread_pct": round(spread / median * 100, 2), "min": min(samples), "max": max(samples)}


def describe(s):
    return (f"median {secs(s['median'])}  spread {secs(s['spread'])} ({s['spread_pct']:.1f}% of the median: "
            f"q1 {secs(s['q1'])}, q3 {secs(s['q3'])})  min {secs(s['min'])}  max {secs(s['max'])}")


def check_counts(a):
    if a.runs < 3:
        refuse("--runs must be 3 or more: a spread needs several runs")
    if a.warmup < 0:
        refuse("--warmup cannot be negative")


def tests_green(test):
    """Run the project's tests once; a red run ends the command before anything is timed."""
    if not test:
        return
    proc = subprocess.run(test, shell=True, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode:
        tail = (proc.stdout + proc.stderr).strip().splitlines()[-5:]
        refuse("tests fail, so nothing was measured: " + " | ".join(tail), 4)


def run_data(a, samples):
    data = {"cmd": a.cmd, "metric": a.metric, "runs": a.runs, "warmup": a.warmup, "tests": a.test, **summary(samples)}
    data["noisy"] = data["spread_pct"] > NOISY_PCT
    data["samples"] = samples
    return data


def save(path, data):
    if path:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)


def cmd_run(a):
    check_counts(a)
    tests_green(a.test)
    samples = []
    for i in range(a.warmup + a.runs):
        value, error = once(a.cmd, a.metric)
        if value is None:
            refuse(f"run {i + 1} failed, so nothing was measured: {error}", 3)
        if i >= a.warmup:
            samples.append(value)
    data = run_data(a, samples)
    save(a.save, data)
    if a.json:
        print(json.dumps(data, indent=1))
        return 0
    timing = "wall time" if a.metric == "wall" else "seconds printed by the command"
    print(f"{a.runs} runs of `{a.cmd}` ({timing}, {a.warmup} warmup)" + (", tests green" if a.test else ""))
    print(describe(data))
    if data["noisy"]:
        print(f"noisy: the spread is above {NOISY_PCT:.0f}% of the median; quiet the machine or raise --runs "
              "before comparing")
    if a.save:
        print(f"saved {a.save}")
    return 0


# ---------- compare ----------

def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except OSError:
        refuse(f"{path}: no such file; save one with `run --save {path}`")
    except ValueError:
        refuse(f"{path}: not a file written by `run --save`")
    if not isinstance(data, dict) or not set(FIELDS) <= set(data):
        refuse(f"{path}: not a file written by `run --save`")
    return data


def verdict(before, after, floor):
    """(verdict, change in percent, reason). Runs measured in separate blocks drift with the machine's load,
    so a gain counts only when it clears both the overlap test and the floor."""
    change = (after["median"] - before["median"]) / before["median"] * 100
    if after["q3"] < before["q1"] and -change >= floor:
        return "faster", change, (f"the middle half of the after runs sits below the before runs' and the median "
                                  f"gained {-change:.1f}% (floor {floor:g}%)")
    if after["q1"] > before["q3"] and change >= floor:
        return "slower", change, (f"the middle half of the after runs sits above the before runs' and the median "
                                  f"lost {change:.1f}% (floor {floor:g}%)")
    if after["q3"] < before["q1"]:
        return "noise", change, f"below the before runs, but the {-change:.1f}% gain is under the {floor:g}% floor"
    return "noise", change, "the middle halves of the two runs overlap, so the change is inside the noise"


def cmd_compare(a):
    before, after = load(a.before), load(a.after)
    if before["metric"] != after["metric"]:
        refuse(f"{a.before} was measured with --metric {before['metric']} and {a.after} with "
               f"--metric {after['metric']}: measure both the same way")
    floor = max(a.min_gain, before["spread_pct"], after["spread_pct"])
    kind, change, reason = verdict(before, after, floor)
    keys = ("median", "q1", "q3", "spread", "spread_pct", "runs", "cmd")
    data = {"verdict": kind, "keep": kind == "faster", "change_pct": round(change, 2), "floor_pct": floor,
            "reason": reason, "before": {k: before.get(k) for k in keys}, "after": {k: after.get(k) for k in keys}}
    if a.json:
        print(json.dumps(data, indent=1))
    else:
        print(f"before {describe(before)}")
        print(f"after {describe(after)}")
        print(f"change {change:+.1f}% ({secs(before['median'])} -> {secs(after['median'])})")
        print(f"verdict {kind}: {reason}; " + ("keep the change" if kind == "faster" else "revert the change"))
    return 0 if kind == "faster" else 1


# ---------- ab ----------

def tail(n, k):
    """One-sided sign test: the chance of k or more wins in n pairs when the change does nothing."""
    return sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n


def paired_verdict(ratios, min_gain):
    """(verdict, change in percent, ratio pairs and wins, reason) from the after/before ratio of each pair."""
    q1, median, q3 = statistics.quantiles(ratios, n=4, method="inclusive")
    n, wins, losses = len(ratios), sum(r < 1 for r in ratios), sum(r > 1 for r in ratios)
    change = (median - 1) * 100
    stats = {"median": median, "q1": q1, "q3": q3, "wins": wins, "losses": losses,
             "p_faster": tail(n, wins), "p_slower": tail(n, losses)}
    won = f"the after run won {wins} of {n} pairs (sign test p = {stats['p_faster']:.2g})"
    if stats["p_faster"] <= ALPHA and -change >= min_gain:
        return "faster", change, stats, f"{won} and the median pair gained {-change:.1f}% (floor {min_gain:g}%)"
    if stats["p_slower"] <= ALPHA and change >= min_gain:
        return "slower", change, stats, (f"the after run lost {losses} of {n} pairs (sign test p = "
                                         f"{stats['p_slower']:.2g}) and the median pair lost {change:.1f}%")
    if stats["p_faster"] <= ALPHA:
        return "noise", change, stats, f"{won}, but the {-change:.1f}% gain is under the {min_gain:g}% floor"
    return "noise", change, stats, f"{won}: above {ALPHA:g}, so the change is inside the noise"


def cmd_ab(a):
    check_counts(a)
    if a.runs < MIN_PAIRS:
        refuse(f"--runs must be {MIN_PAIRS} or more for ab: fewer pairs can never pass the sign test")
    if not os.path.isdir(a.before_dir):
        refuse(f"--before-dir {a.before_dir}: no such folder; add one with `git worktree add --detach {a.before_dir}`")
    tests_green(a.test)
    sides = {"before": [], "after": []}
    for i in range(a.warmup + a.runs):
        order = (("before", a.before_dir), ("after", None))
        for side, cwd in (order if i % 2 == 0 else order[::-1]):
            value, error = once(a.cmd, a.metric, cwd)
            if value is None:
                refuse(f"{side} run {i + 1} failed, so nothing was measured: {error}", 3)
            if i >= a.warmup:
                sides[side].append(value)
    ratios = [after / before for before, after in zip(sides["before"], sides["after"])]
    kind, change, pairs, reason = paired_verdict(ratios, a.min_gain)
    data = {"verdict": kind, "keep": kind == "faster", "change_pct": round(change, 2), "min_gain_pct": a.min_gain,
            "reason": reason, "pairs": pairs, "before_dir": a.before_dir,
            "before": run_data(a, sides["before"]), "after": run_data(a, sides["after"])}
    save(a.save, data)
    if a.json:
        print(json.dumps(data, indent=1))
        return 0 if kind == "faster" else 1
    print(f"{a.runs} pairs of `{a.cmd}`, before in {a.before_dir}, after here" + (", tests green" if a.test else ""))
    print(f"before {describe(data['before'])}")
    print(f"after {describe(data['after'])}")
    print(f"pairs after/before: median {pairs['median']:.3f}, q1 {pairs['q1']:.3f}, q3 {pairs['q3']:.3f}; "
          f"after won {pairs['wins']} of {a.runs}")
    print(f"change {change:+.1f}% in the median pair (medians {secs(data['before']['median'])} -> "
          f"{secs(data['after']['median'])})")
    print(f"verdict {kind}: {reason}; " + ("keep the change" if kind == "faster" else "revert the change"))
    return 0 if kind == "faster" else 1


# ---------- profile ----------

def label(key, cwd):
    path, line, name = key
    if path == "~":
        return name
    full = os.path.abspath(path)
    if os.path.normcase(full).startswith(os.path.normcase(cwd) + os.sep):
        path = os.path.relpath(full, cwd).replace(os.sep, "/")
    return f"{path}:{line}({name})"


def cprofile(python, target, top, sort):
    """Hot spots from one run under cProfile: (rows, error)."""
    fd, out = tempfile.mkstemp(suffix=".prof")
    os.close(fd)
    try:
        proc = subprocess.run([python, "-m", "cProfile", "-o", out, *target], capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        if proc.returncode:
            return None, f"exit {proc.returncode}: " + " | ".join(proc.stderr.strip().splitlines()[-5:])
        stats = pstats.Stats(out).stats
    finally:
        os.remove(out)
    cwd = os.path.abspath(os.getcwd())
    rows = [{"function": label(key, cwd), "calls": nc, "own": round(tt, 6), "total": round(ct, 6)}
            for key, (_cc, nc, tt, ct, _callers) in stats.items()]
    rows.sort(key=lambda r: r[sort], reverse=True)
    return rows[:top], ""


# Each profiler: its name, the command it runs, and how it reads hot spots into rows.
PROFILERS = {"cprofile": ("cProfile", "python -m cProfile", cprofile)}


def cmd_profile(a, target):
    if not target:
        refuse("profile needs the script to run after `--`: profile -- bench.py, or profile -- -m package.module")
    name, how, collect = PROFILERS[a.profiler]
    rows, error = collect(a.python, target, a.top, a.sort)
    if rows is None:
        refuse(f"the profiled script failed: {error}", 3)
    if a.json:
        print(json.dumps({"profiler": name, "target": target, "sort": a.sort, "rows": rows}, indent=1))
        return 0
    print(f"profiler {name} ({how}), 1 run of {' '.join(target)}, by {a.sort} time")
    print(f"{'own s':>9} {'total s':>9} {'calls':>9}  function")
    for r in rows:
        print(f"{r['own']:>9.4f} {r['total']:>9.4f} {r['calls']:>9}  {r['function']}")
    return 0


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args, target = sys.argv[1:], []
    if "--" in args:
        i = args.index("--")
        args, target = args[:i], args[i + 1:]
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="mode", required=True)
    r = sub.add_parser("run")
    r.add_argument("--cmd", required=True, help="the benchmark command, run through the shell")
    r.add_argument("--runs", type=int, default=10)
    r.add_argument("--warmup", type=int, default=1)
    r.add_argument("--metric", choices=("wall", "stdout"), default="wall")
    r.add_argument("--test", help="the project's test command, run once before timing")
    r.add_argument("--save")
    r.add_argument("--json", action="store_true")
    c = sub.add_parser("compare")
    c.add_argument("before")
    c.add_argument("after")
    c.add_argument("--min-gain", type=float, default=5.0, help="smallest gain in percent worth a change")
    c.add_argument("--json", action="store_true")
    b = sub.add_parser("ab")
    b.add_argument("--cmd", required=True, help="the benchmark command, run through the shell on each side")
    b.add_argument("--before-dir", required=True, help="a worktree of the code before the change")
    b.add_argument("--runs", type=int, default=20, help="pairs to time")
    b.add_argument("--warmup", type=int, default=1, help="untimed pairs first")
    b.add_argument("--metric", choices=("wall", "stdout"), default="wall")
    b.add_argument("--test", help="the project's test command, run once here before timing")
    b.add_argument("--min-gain", type=float, default=5.0, help="smallest gain in percent worth a change")
    b.add_argument("--save")
    b.add_argument("--json", action="store_true")
    f = sub.add_parser("profile")
    f.add_argument("--profiler", choices=sorted(PROFILERS), default="cprofile")
    f.add_argument("--python", default=sys.executable, help="the project's Python (default: this one)")
    f.add_argument("--top", type=int, default=15)
    f.add_argument("--sort", choices=("own", "total"), default="own")
    f.add_argument("--json", action="store_true")
    a = p.parse_args(args)
    if a.mode == "run":
        return cmd_run(a)
    if a.mode == "compare":
        return cmd_compare(a)
    if a.mode == "ab":
        return cmd_ab(a)
    return cmd_profile(a, target)


if __name__ == "__main__":
    sys.exit(main())
