#!/usr/bin/env python3
"""Measured performance: time a benchmark, judge a change in pairs, compare two runs, profile. Stdlib only.

  bench.py run --cmd "CMD" [--runs N] [--warmup K] [--metric wall|stdout] [--timer auto|hyperfine|bench.py]
               [--test "CMD"] [--save FILE] [--json]
      Run CMD K times unmeasured (default 1), then N times measured (default 10), and report the
      median and the spread of the timings: the interquartile range, q1 to q3, the middle half of
      the runs. --metric wall (default) times the whole command; stdout reads the seconds from the
      last line CMD prints (a timeit result). Wall time is measured by hyperfine when it is on PATH
      (--timer auto, the default), which subtracts the shell's start-up, else by this script's clock;
      the report and the saved file name the timer. --test runs the project's tests once first, so a change
      that breaks them is never measured. --save writes the runs to FILE for `compare`.
      Exit 0 measured; 2 refused (arguments, output that is not seconds); 3 CMD failed on a run;
      4 the tests fail (nothing measured, nothing saved).
  bench.py compare BEFORE.json AFTER.json [--min-gain PCT] [--json]
      For two runs saved apart in time; a single change is judged with `ab`. Verdict: faster when the middle half of the AFTER runs sits wholly below the middle half of
      the BEFORE runs (after q3 < before q1) and the median gained at least the floor: PCT percent
      (default 5) or the larger spread of the two runs in percent of its median, whichever is more;
      slower when it sits wholly above by as much; noise otherwise. Exit 0 faster (keep the change);
      1 noise or slower (revert it); 2 refused (a missing file, runs measured with another metric or timer).
  bench.py ab --cmd "CMD" --before-dir DIR [--runs N] [--warmup K] [--metric wall|stdout] [--test "CMD"]
             [--min-gain PCT] [--save FILE] [--json]
      Time the code before a change (CMD run in DIR, a worktree of the last kept state) and after it
      (CMD run in the current folder) in pairs, alternating which side goes first, so both sides see
      the same machine load. Verdict: faster when the after run won so many pairs that a change doing
      nothing would win as many at most 1 time in 100 (a one-sided sign test, p <= 0.01) and the
      median pair gained at least PCT percent (default 5); slower the other way round; noise
      otherwise. N is 20 pairs by default, 7 at least. --test runs in the current folder first. Pairs
      are timed by this script's clock: hyperfine times a block of runs per command, never pairs.
      Exit 0 faster (keep the change); 1 noise or slower (revert it); 2 refused; 3 CMD failed; 4 tests fail.
  bench.py profile [--profiler auto|cprofile|node|xdebug|blackfire] [--python EXE] [--top N] [--sort own|total]
                   [--json] -- SCRIPT [ARGS] | -m MODULE [ARGS]
      Run the script once under a profiler and list the functions that take the most time, by own
      time (default) or by total time with callees. auto picks by the script's extension: .py or -m
      cProfile (always there; --python names the project's Python); .js, .mjs, .cjs `node --cpu-prof`
      (a sampling profiler: no call counts); .php Xdebug when php has it loaded, else Blackfire when
      `blackfire` is on PATH (its totals and the URL of the profile page, where it shows the hot
      spots). With no profiler for the script, it is run and timed once by this script's clock and
      the report says `profiler none` and what it looked for. Exit 0; 2 the script, its runtime (node,
      php, --python) or the profiler asked for is missing; 3 the script failed.
  bench.py tools [--json]
      List the profilers and hyperfine this machine has, with the path of each one, or `not installed`.

CMD runs through the shell, exactly as written, from the current folder (or DIR for `ab`'s before side).
"""
import argparse
import gzip
import json
import math
import os
import pstats
import re
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

NOISY_PCT = 10.0
ALPHA = 0.01  # the sign test's p-value for a verdict in `ab`
MIN_PAIRS = 7  # the fewest pairs that can reach ALPHA: 7 wins of 7 give p = 0.0078
FIELDS = ("metric", "median", "q1", "q3", "spread", "spread_pct", "min", "max")


def refuse(message, code=2):
    print(f"bench.py: {message}", file=sys.stderr)
    sys.exit(code)


def secs(value):
    text = f"{value:.4g}"
    if "e" in text:  # four significant digits, written out
        text = f"{value:.{max(0, 3 - math.floor(math.log10(abs(value))))}f}"
    return text + " s"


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


def find_exe(name):
    """The full path of name on PATH, searching absolute entries only. On Windows, CreateProcess and
    shutil.which (Python 3.10) look in the current folder first, where a benchmarked repository could plant
    a php.exe; a relative entry, an empty one or the current folder itself is skipped for the same
    reason. FileNotFoundError when name is on no such entry."""
    here = os.path.normcase(os.path.abspath(os.getcwd()))
    exts = [""]
    if os.name == "nt":
        exts = [e for e in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(os.pathsep) if e]
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        folder = folder.strip().strip('"')
        if not folder or not os.path.isabs(folder) or os.path.normcase(os.path.abspath(folder)) == here:
            continue
        for ext in exts:
            candidate = os.path.join(folder, name + ext)
            if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                return candidate
    raise FileNotFoundError("%s: not found on PATH" % name)


def tool(name):
    """find_exe's path for name, or "" when it is not installed."""
    try:
        return find_exe(name)
    except FileNotFoundError:
        return ""


def shell():
    """The shell `subprocess.run(shell=True)` uses, for hyperfine to run CMD the same way."""
    return "cmd.exe" if os.name == "nt" else "sh"


def hyperfine_samples(a):
    """N timings of CMD measured by hyperfine: (samples, error)."""
    fd, out = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    try:
        proc = subprocess.run([tool("hyperfine"), "--runs", str(a.runs), "--warmup", str(a.warmup),
                               f"--shell={shell()}", "--style", "basic", "--export-json", out, a.cmd],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode:
            return None, f"exit {proc.returncode}: " + " | ".join(proc.stderr.strip().splitlines()[-5:])
        with open(out, encoding="utf-8") as f:
            return [float(t) for t in json.load(f)["results"][0]["times"]], ""
    finally:
        os.remove(out)


def pick_timer(a):
    """hyperfine for wall time when it is installed (or asked for), else this script's own clock."""
    if a.timer == "hyperfine" and a.metric == "stdout":
        refuse("--timer hyperfine measures wall time: drop --metric stdout or use --timer bench.py")
    if a.timer == "hyperfine" and not tool("hyperfine"):
        refuse("--timer hyperfine: hyperfine is not on PATH; install it or use --timer bench.py")
    if a.timer == "auto":
        return "hyperfine" if a.metric == "wall" and tool("hyperfine") else "bench.py"
    return a.timer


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


def run_data(a, samples, timer="bench.py"):
    data = {"cmd": a.cmd, "metric": a.metric, "timer": timer, "runs": a.runs, "warmup": a.warmup, "tests": a.test,
            **summary(samples)}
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
    timer = pick_timer(a)
    tests_green(a.test)
    if timer == "hyperfine":
        samples, error = hyperfine_samples(a)
        if samples is None:
            refuse(f"hyperfine failed, so nothing was measured: {error}", 3)
    else:
        samples = []
        for i in range(a.warmup + a.runs):
            value, error = once(a.cmd, a.metric)
            if value is None:
                refuse(f"run {i + 1} failed, so nothing was measured: {error}", 3)
            if i >= a.warmup:
                samples.append(value)
    data = run_data(a, samples, timer)
    save(a.save, data)
    if a.json:
        print(json.dumps(data, indent=1))
        return 0
    timing = f"wall time by {timer}" if a.metric == "wall" else "seconds printed by the command"
    print(f"{a.runs} runs of `{a.cmd}` ({timing}, {a.warmup} warmup)" + (", tests green" if a.test else ""))
    print(describe(data))
    if data["noisy"]:
        print(f"noisy: the spread is above {NOISY_PCT:.0f}% of the median; quiet the machine or raise --runs "
              "before comparing")
    if timer == "bench.py" and a.metric == "wall" and a.timer == "auto":
        print("timer bench.py: hyperfine is not on PATH, so this script's own clock timed the runs")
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
    timers = (before.get("timer", "bench.py"), after.get("timer", "bench.py"))
    if timers[0] != timers[1]:
        refuse(f"{a.before} was timed by {timers[0]} and {a.after} by {timers[1]}, which subtracts the shell's "
               "start-up: measure both with the same --timer")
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
    print(f"{a.runs} pairs of `{a.cmd}` timed by bench.py, before in {a.before_dir}, after here"
          + (", tests green" if a.test else ""))
    print(f"before {describe(data['before'])}")
    print(f"after {describe(data['after'])}")
    print(f"pairs after/before: median {pairs['median']:.3f}, q1 {pairs['q1']:.3f}, q3 {pairs['q3']:.3f}; "
          f"after won {pairs['wins']} of {a.runs}")
    print(f"change {change:+.1f}% in the median pair (medians {secs(data['before']['median'])} -> "
          f"{secs(data['after']['median'])})")
    print(f"verdict {kind}: {reason}; " + ("keep the change" if kind == "faster" else "revert the change"))
    return 0 if kind == "faster" else 1


# ---------- profile ----------

def failed(proc):
    return f"exit {proc.returncode}: " + " | ".join(proc.stderr.strip().splitlines()[-5:])


def place(path, line, name):
    """`path:line(name)`, the path relative to the current folder when it is inside it."""
    full = os.path.abspath(path)
    cwd = os.path.abspath(os.getcwd())
    if os.path.normcase(full).startswith(os.path.normcase(cwd) + os.sep):
        path = os.path.relpath(full, cwd).replace(os.sep, "/")
    return f"{path}:{line}({name})"


def top_rows(rows, a):
    rows.sort(key=lambda r: r[a.sort], reverse=True)
    return rows[:a.top]


def cprofile(a, target):
    """Hot spots from one run under cProfile: (result, error)."""
    fd, out = tempfile.mkstemp(suffix=".prof")
    os.close(fd)
    try:
        try:
            proc = subprocess.run([a.python, "-m", "cProfile", "-o", out, *target], capture_output=True, text=True,
                                  encoding="utf-8", errors="replace")
        except OSError as e:
            refuse(f"--python {a.python}: cannot be run ({e.strerror or e}): give the project's Python")
        if proc.returncode:
            return None, failed(proc)
        stats = pstats.Stats(out).stats
    finally:
        os.remove(out)
    rows = [{"function": name if path == "~" else place(path, line, name), "calls": nc, "own": round(tt, 6),
             "total": round(ct, 6)} for (path, line, name), (_cc, nc, tt, ct, _callers) in stats.items()]
    return {"rows": top_rows(rows, a)}, ""


def cpuprofile_rows(profile):
    """Rows from a V8 .cpuprofile: own time is the time between a sample and the next, given to the sampled
    function; total adds its callees, counted once when the function recurses. Calls are not sampled."""
    nodes = {n["id"]: n for n in profile["nodes"]}
    own = dict.fromkeys(nodes, 0)
    samples, deltas = profile.get("samples", []), profile.get("timeDeltas", [])
    for i, node in enumerate(samples[:-1]):
        own[node] += deltas[i + 1]

    def key(node):
        frame = nodes[node]["callFrame"]
        name, url = frame["functionName"] or "<anonymous>", frame["url"]
        if not url:
            return name
        if not url.startswith("file://"):
            return f"{url}:{frame['lineNumber'] + 1}({name})"
        path = urllib.parse.urlparse(url).path
        local = urllib.request.url2pathname(path)
        return place(local if os.path.exists(local) else path, frame["lineNumber"] + 1, name)

    children = {n: nodes[n].get("children", []) for n in nodes}
    roots = set(nodes) - {c for kids in children.values() for c in kids}
    inclusive, order, rows, on_path = dict(own), [], {}, {}
    stack = [(r, False) for r in roots]
    while stack:  # depth first, iterative: deep recursion in the profiled code makes deep trees
        node, leaving = stack.pop()
        k = key(node)
        if leaving:
            on_path[k] -= 1
            for c in children[node]:
                inclusive[node] += inclusive[c]
            if not on_path[k]:
                rows.setdefault(k, {"function": k, "calls": None, "own": 0, "total": 0})["total"] += inclusive[node]
            continue
        order.append(node)
        on_path[k] = on_path.get(k, 0) + 1
        stack.append((node, True))
        stack.extend((c, False) for c in children[node])
    for node in order:
        rows.setdefault(key(node), {"function": key(node), "calls": None, "own": 0, "total": 0})["own"] += own[node]
    hidden = {"(root)", "(idle)"}
    return [{**r, "own": round(r["own"] / 1e6, 6), "total": round(r["total"] / 1e6, 6)}
            for k, r in rows.items() if k not in hidden]


def node_cpu_prof(a, target):
    """Hot spots from one run under `node --cpu-prof`: (result, error)."""
    with tempfile.TemporaryDirectory() as out:
        proc = subprocess.run([tool("node"), "--cpu-prof", f"--cpu-prof-dir={out}", *target],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode:
            return None, failed(proc)
        rows = []
        for name in sorted(os.listdir(out)):
            if name.endswith(".cpuprofile"):
                with open(os.path.join(out, name), encoding="utf-8") as f:
                    rows += cpuprofile_rows(json.load(f))
    if not rows:
        return None, "node wrote no .cpuprofile file"
    return {"rows": top_rows(rows, a)}, ""


TIME_UNITS = {"Time_(10ns)": 1e-8, "Time_(ns)": 1e-9, "Time_(µs)": 1e-6, "Time_(us)": 1e-6, "Time": 1e-6}


def cachegrind_rows(text):
    """Rows from an Xdebug cachegrind file. Own time is a function's cost lines; total adds the inclusive cost
    of each call it makes; calls counts the calls made to it (the blocks written for it when nothing calls it).
    Names are compressed: `fn=(3) name` the first time, `fn=(3)` after. Xdebug 3 writes Time_(10ns),
    Xdebug 2 plain Time in microseconds."""
    names, unit, here, call, funcs = {"fl": {}, "fn": {}}, 1e-6, None, None, {}
    fl = cfl = cfn = ""

    def name(kind, value):
        value = value.strip()
        if value.startswith("("):
            ref, _, rest = value.partition(")")
            if rest.strip():
                names[kind][ref] = rest.strip()
            return names[kind].get(ref, ref + ")")
        return value

    for line in text.splitlines():
        if line.startswith("events:"):
            unit = TIME_UNITS.get(line.split()[1], 1e-6)
        elif line.startswith("fl="):
            fl = name("fl", line[3:])
        elif line.startswith("fn="):
            here = (fl, name("fn", line[3:]))
            f = funcs.setdefault(here, {"own": 0, "calls_in": 0, "blocks": 0, "line": None, "total": 0})
            f["blocks"] += 1
        elif line.startswith("cfl=") or line.startswith("cfi="):
            cfl = name("fl", line[4:])
        elif line.startswith("cfn="):
            cfn = name("fn", line[4:])
        elif line.startswith("calls="):
            call = ((cfl or fl), cfn), int(line[6:].split()[0])
        elif here and line[:1] and (line[0].isdigit() or line[0] in "+-*"):
            parts = line.split()
            cost = int(parts[1]) if len(parts) > 1 else 0
            if call:
                target, count = call
                funcs.setdefault(target, {"own": 0, "calls_in": 0, "blocks": 0, "line": None, "total": 0})
                funcs[target]["calls_in"] += count
                funcs[here]["total"] += cost
                call, cfl = None, ""
            else:
                funcs[here]["own"] += cost
                if funcs[here]["line"] is None and parts[0].isdigit():
                    funcs[here]["line"] = parts[0]
    rows = []
    for (path, fn), f in funcs.items():
        internal = path in ("php:internal", "") or fn.startswith("php::")
        rows.append({"function": fn if internal else place(path, f["line"] or 0, fn),
                     "calls": f["calls_in"] or f["blocks"], "own": round(f["own"] * unit, 6),
                     "total": round((f["own"] + f["total"]) * unit, 6)})
    return rows


def php_with_xdebug():
    """The php on PATH when Xdebug is loaded in it, else ''."""
    php = tool("php")
    if not php:
        return ""
    proc = subprocess.run([php, "-r", "echo extension_loaded('xdebug') ? 'yes' : 'no';"], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    return php if proc.stdout.strip() == "yes" else ""


def xdebug(a, target):
    """Hot spots from one run with Xdebug's profiler: (result, error)."""
    with tempfile.TemporaryDirectory() as out:
        settings = {"xdebug.mode": "profile", "xdebug.start_with_request": "yes", "xdebug.output_dir": out,
                    "xdebug.profiler_output_name": "cachegrind.out.%p", "xdebug.use_compression": "0"}
        flags = [x for k, v in settings.items() for x in ("-d", f"{k}={v}")]
        proc = subprocess.run([tool("php"), *flags, *target], capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        if proc.returncode:
            return None, failed(proc)
        rows = []
        for name in sorted(os.listdir(out)):
            if name.startswith("cachegrind.out"):
                opener = gzip.open if name.endswith(".gz") else open
                with opener(os.path.join(out, name), "rt", encoding="utf-8", errors="replace") as f:
                    rows += cachegrind_rows(f.read())
    if not rows:
        return None, "Xdebug wrote no cachegrind file: check xdebug.mode is not forced by XDEBUG_MODE"
    return {"rows": top_rows(rows, a)}, ""


def blackfire(a, target):
    """One run under `blackfire run`: its totals and the profile page, where Blackfire shows the hot spots."""
    proc = subprocess.run([tool("blackfire"), "--json", "run", tool("php"), *target],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode:
        return None, failed(proc)
    data, out = {}, proc.stdout.strip()
    for i, line in enumerate(out.splitlines()):  # the script's own output may come before the JSON
        if line.startswith("{"):
            try:
                data = json.loads("\n".join(out.splitlines()[i:]))
                break
            except ValueError:
                continue
    env = data.get("envelope", {})
    url = re.search(r"https://[^\s\"']*blackfire\.io/[^\s\"']+", proc.stderr + "\n" + proc.stdout)
    return {"rows": [], "wall": round(env.get("wt", 0) / 1e6, 6), "cpu": round(env.get("cpu", 0) / 1e6, 6),
            "memory_mb": round(env.get("pmu", 0) / 1048576, 2), "url": url.group(0) if url else None}, ""


# Each profiler: its name in the report, the language it reads, what it needs, how to find that, its collector.
PROFILERS = {
    "cprofile": ("cProfile", "python", "Python", lambda: sys.executable, cprofile),
    "node": ("node --cpu-prof", "javascript", "node on PATH", lambda: tool("node"), node_cpu_prof),
    "xdebug": ("Xdebug", "php", "php on PATH with the Xdebug extension loaded", php_with_xdebug, xdebug),
    "blackfire": ("Blackfire", "php", "blackfire and php on PATH",
                  lambda: tool("blackfire") if tool("php") else "", blackfire),
}
LANGUAGES = {".py": "python", ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript", ".php": "php"}
RUNNERS = {"javascript": "node", "php": "php"}


def language(target):
    if target[0] == "-m":
        return "python"
    return LANGUAGES.get(os.path.splitext(target[0])[1].lower())


def choose_profiler(a, target):
    """The profiler for TARGET: the one asked for, else the first installed one for its language, else none."""
    lang = language(target)
    if a.profiler != "auto":
        if not PROFILERS[a.profiler][3]():
            refuse(f"--profiler {a.profiler} needs {PROFILERS[a.profiler][2]}")
        return a.profiler
    runner = RUNNERS.get(lang)
    if runner and not tool(runner):
        refuse(f"{target[0]} needs {runner}, which is not on PATH")
    for name, (_label, lang_of, _needs, found, _collect) in PROFILERS.items():
        if lang_of == lang and found():
            return name
    return None


def unprofiled(a, target):
    """One timed run of TARGET when no profiler for its language is installed: (seconds, error)."""
    lang = language(target)
    cmd = [tool(RUNNERS[lang]), *target] if lang in RUNNERS else target
    start = time.perf_counter()
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    elapsed = time.perf_counter() - start
    return (None, failed(proc)) if proc.returncode else (round(elapsed, 6), "")


def looked_for(target):
    lang = language(target)
    return [PROFILERS[n][0] for n, p in PROFILERS.items() if p[1] == lang]


def cmd_profile(a, target):
    if not target:
        refuse("profile needs the script to run after `--`: profile -- bench.py, or profile -- -m package.module")
    if target[0] != "-m" and not os.path.isfile(target[0]):
        refuse(f"{target[0]}: no such file: give the script to profile after `--`, from the current folder")
    name = choose_profiler(a, target)
    if name is None:
        seconds, error = unprofiled(a, target)
        if seconds is None:
            refuse(f"the script failed: {error}", 3)
        tried = looked_for(target)
        why = ("no profiler for it is installed (looked for " + " and ".join(tried) + ")") if tried \
            else "no profiler reads this kind of file"
        if a.json:
            print(json.dumps({"profiler": "none", "looked_for": tried, "target": target, "seconds": seconds,
                              "rows": []}, indent=1))
            return 0
        print(f"profiler none: {why}; 1 run of {' '.join(target)} took {secs(seconds)} by bench.py's clock")
        print("without a profile there is no hot spot to aim a change at: install "
              + (" or ".join(tried) if tried else "a profiler for it") + ", or time parts of the path with `run`")
        return 0
    label, _lang, _needs, _found, collect = PROFILERS[name]
    result, error = collect(a, target)
    if result is None:
        refuse(f"the profiled script failed: {error}", 3)
    if a.json:
        print(json.dumps({"profiler": label, "target": target, "sort": a.sort, **result}, indent=1))
        return 0
    if "url" in result:
        print(f"profiler {label}, 1 run of {' '.join(target)}: wall {secs(result['wall'])}, cpu "
              f"{secs(result['cpu'])}, peak memory {result['memory_mb']} MB")
        print(f"the hot spots are on the profile page: {result['url'] or 'no URL printed, see `blackfire` output'}")
        return 0
    print(f"profiler {label}, 1 run of {' '.join(target)}, by {a.sort} time")
    if result["rows"]:
        print(f"{'own s':>9} {'total s':>9} {'calls':>9}  function")
    for r in result["rows"]:
        calls = "-" if r["calls"] is None else r["calls"]
        print(f"{r['own']:>9.4f} {r['total']:>9.4f} {calls:>9}  {r['function']}")
    return 0


def cmd_tools(a):
    """What this machine has: each profiler and hyperfine, with the path used, or nothing."""
    found = {label: found() or None for label, _lang, _needs, found, _collect in PROFILERS.values()}
    found["hyperfine"] = tool("hyperfine") or None
    if a.json:
        print(json.dumps(found, indent=1))
        return 0
    for label, path in found.items():
        print(f"{label:<16} {path or 'not installed'}")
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
    r.add_argument("--runs", type=int, default=10, help="timed runs (default 10)")
    r.add_argument("--warmup", type=int, default=1, help="untimed runs first (default 1)")
    r.add_argument("--metric", choices=("wall", "stdout"), default="wall",
                   help="wall: time the whole command (default); stdout: read the seconds from its last output line")
    r.add_argument("--timer", choices=("auto", "hyperfine", "bench.py"), default="auto",
                   help="who times wall-time runs: hyperfine when installed (auto), or this script")
    r.add_argument("--test", help="the project's test command, run once before timing")
    r.add_argument("--save", help="write the runs to this file, for compare")
    r.add_argument("--json", action="store_true", help="print JSON instead of the text report")
    c = sub.add_parser("compare")
    c.add_argument("before", help="a run saved by run --save before the change")
    c.add_argument("after", help="a run saved by run --save after it")
    c.add_argument("--min-gain", type=float, default=5.0, help="smallest gain in percent worth a change")
    c.add_argument("--json", action="store_true", help="print JSON instead of the text report")
    b = sub.add_parser("ab")
    b.add_argument("--cmd", required=True, help="the benchmark command, run through the shell on each side")
    b.add_argument("--before-dir", required=True, help="a worktree of the code before the change")
    b.add_argument("--runs", type=int, default=20, help="pairs to time")
    b.add_argument("--warmup", type=int, default=1, help="untimed pairs first")
    b.add_argument("--metric", choices=("wall", "stdout"), default="wall",
                   help="wall: time the whole command (default); stdout: read the seconds from its last output line")
    b.add_argument("--test", help="the project's test command, run once here before timing")
    b.add_argument("--min-gain", type=float, default=5.0, help="smallest gain in percent worth a change")
    b.add_argument("--save", help="write the pairs and the verdict to this file")
    b.add_argument("--json", action="store_true", help="print JSON instead of the text report")
    f = sub.add_parser("profile")
    f.add_argument("--profiler", choices=("auto", *sorted(PROFILERS)), default="auto",
                   help="auto: the first installed profiler for the script's language")
    f.add_argument("--python", default=sys.executable, help="the project's Python (default: this one)")
    f.add_argument("--top", type=int, default=15, help="functions to list (default 15)")
    f.add_argument("--sort", choices=("own", "total"), default="own",
                   help="own: time in the function itself (default); total: with the functions it calls")
    f.add_argument("--json", action="store_true", help="print JSON instead of the text report")
    t = sub.add_parser("tools")
    t.add_argument("--json", action="store_true", help="print JSON instead of the text report")
    a = p.parse_args(args)
    if a.mode == "run":
        return cmd_run(a)
    if a.mode == "compare":
        return cmd_compare(a)
    if a.mode == "ab":
        return cmd_ab(a)
    if a.mode == "tools":
        return cmd_tools(a)
    return cmd_profile(a, target)


if __name__ == "__main__":
    sys.exit(main())
