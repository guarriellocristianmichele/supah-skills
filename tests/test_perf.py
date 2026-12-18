"""Tests for skills/perf-check/scripts/bench.py. Run: python -m unittest discover -s tests"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BENCH = os.path.join(ROOT, "skills", "perf-check", "scripts", "bench.py")
FIXTURE = os.path.join(ROOT, "tests", "fixtures", "perf")
PY = '"%s"' % sys.executable

# Prints the next number of a fixed list on each call: a benchmark whose timings are known in advance.
SEQUENCE = '''import sys
samples = [float(s) for s in sys.argv[1].split(",")]
with open("count.txt", "a+") as f:
    f.seek(0)
    i = len(f.read())
    f.write(".")
print("warming up")
print(samples[i])
'''


def bench(cwd, *args, env=None):
    return subprocess.run([sys.executable, BENCH, *args], cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", timeout=600, env=env)


# Stand-ins for tools a machine may lack, each doing what its docs say the real one does.
FAKE_HYPERFINE = '''import json, os, subprocess, sys
args = sys.argv[1:]
out, runs, shell = args[args.index("--export-json") + 1], int(args[args.index("--runs") + 1]), None
command = args[-1]
for a in args:
    if a.startswith("--shell="):
        shell = a.split("=", 1)[1]
if shell is None:
    sys.exit("fake hyperfine: no --shell, so a command with quotes or pipes would not run as written")
if subprocess.run(command, shell=True).returncode:
    sys.exit("Error: Command terminated with non-zero exit code 1 in the first benchmark run.")
times = [float(t) for t in os.environ["FAKE_TIMES"].split(",")][:runs]
with open(out, "w") as f:
    json.dump({"results": [{"command": command, "times": times, "exit_codes": [0] * len(times)}]}, f)
'''

FAKE_NODE = '''import os, shutil, subprocess, sys
args = sys.argv[1:]
for i, a in enumerate(args):
    if a.startswith("--cpu-prof-dir="):
        shutil.copy(os.environ["FAKE_PROFILE"], os.path.join(a.split("=", 1)[1], "CPU.1.cpuprofile"))
'''

FAKE_PHP = '''import os, shutil, sys
args = sys.argv[1:]
if "-r" in args:
    print("yes" if os.environ.get("FAKE_XDEBUG") == "yes" else "no", end="")
    sys.exit(0)
settings = dict(a.split("=", 1) for a in args if "=" in a and a.startswith("xdebug."))
if os.environ.get("FAKE_XDEBUG") == "yes" and settings.get("xdebug.mode") == "profile":
    shutil.copy(os.environ["FAKE_CACHEGRIND"], os.path.join(settings["xdebug.output_dir"], "cachegrind.out.42"))
'''

FAKE_BLACKFIRE = '''import json, sys
if sys.argv[1:3] != ["--json", "run"]:
    sys.exit("fake blackfire: expected --json run")
print(json.dumps({"envelope": {"wt": 123000, "cpu": 120000, "io": 3000, "pmu": 2097152, "nw": 0}}))
print("Profile URL: https://blackfire.io/profiles/0b1c2d3e/graph", file=sys.stderr)
'''


def install(tools_dir, name, source):
    """Put a stand-in for NAME on a PATH made of TOOLS_DIR alone."""
    script = os.path.join(tools_dir, name + "_fake.py")
    with open(script, "w", encoding="utf-8") as f:
        f.write(source)
    if os.name == "nt":
        with open(os.path.join(tools_dir, name + ".cmd"), "w", encoding="utf-8") as f:
            f.write('@"%s" "%s" %%*\n' % (sys.executable, script))
    else:
        launcher = os.path.join(tools_dir, name)
        with open(launcher, "w", encoding="utf-8") as f:
            f.write('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, script))
        os.chmod(launcher, 0o755)


class Scratch(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)


class Statistics(Scratch):
    """Benchmarks whose timings are known, so every number the script prints has a worked answer."""

    def measure(self, name, samples, *extra):
        with open(os.path.join(self.dir, "seq.py"), "w", encoding="utf-8") as f:
            f.write(SEQUENCE)
        if os.path.exists(os.path.join(self.dir, "count.txt")):
            os.remove(os.path.join(self.dir, "count.txt"))
        cmd = "%s seq.py %s" % (PY, ",".join(str(s) for s in samples))
        out = bench(self.dir, "run", "--cmd", cmd, "--runs", str(len(samples)), "--warmup", "0",
                    "--metric", "stdout", "--save", name, *extra)
        self.assertEqual(out.returncode, 0, out.stderr)
        return out

    def compare(self, base, new, *extra):
        self.measure("base.json", base)
        self.measure("new.json", new)
        out = bench(self.dir, "compare", "base.json", "new.json", "--json", *extra)
        self.assertNotIn("Traceback", out.stderr)
        return json.loads(out.stdout), out.returncode

    def test_baseline_reports_median_and_spread(self):
        out = self.measure("base.json", [1.0, 2.0, 3.0, 4.0, 10.0])
        self.assertIn("median 3", out.stdout)
        self.assertIn("spread 2", out.stdout)
        with open(os.path.join(self.dir, "base.json"), encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual((data["median"], data["q1"], data["q3"], data["spread"]), (3.0, 2.0, 4.0, 2.0))
        self.assertEqual((data["min"], data["max"], data["runs"]), (1.0, 10.0, 5))
        self.assertAlmostEqual(data["spread_pct"], 66.67, places=2)

    def test_a_clear_gain_is_kept(self):
        data, code = self.compare([1.00, 1.01, 0.99, 1.02, 0.98], [0.50, 0.51, 0.49, 0.52, 0.48])
        self.assertEqual((data["verdict"], data["keep"], code), ("faster", True, 0))
        self.assertAlmostEqual(data["change_pct"], -50.0, places=1)

    def test_the_same_timings_are_noise(self):
        same = [1.00, 1.01, 0.99, 1.02, 0.98]
        data, code = self.compare(same, same)
        self.assertEqual((data["verdict"], data["keep"], code), ("noise", False, 1))

    def test_a_gain_inside_the_spread_is_noise(self):
        data, code = self.compare([1.0, 1.2, 0.8, 1.3, 0.7], [0.9, 1.1, 0.7, 1.2, 0.6])
        self.assertEqual((data["verdict"], code), ("noise", 1))

    def test_a_gain_beyond_the_spread_but_below_the_floor_is_noise(self):
        base = [1.000, 1.001, 0.999, 1.002, 0.998]
        new = [0.980, 0.981, 0.979, 0.982, 0.978]
        data, code = self.compare(base, new)
        self.assertEqual((data["verdict"], code), ("noise", 1))
        data, code = self.compare(base, new, "--min-gain", "1")
        self.assertEqual((data["verdict"], code), ("faster", 0))

    def test_a_gain_smaller_than_the_spread_is_noise(self):
        data, code = self.compare([0.9, 1.0, 1.0, 1.2, 1.4], [0.80, 0.88, 0.90, 0.92, 0.95])
        self.assertEqual((data["verdict"], data["floor_pct"], code), ("noise", 20.0, 1))

    def test_a_loss_is_slower(self):
        data, code = self.compare([1.00, 1.01, 0.99, 1.02, 0.98], [1.50, 1.51, 1.49, 1.52, 1.48])
        self.assertEqual((data["verdict"], data["keep"], code), ("slower", False, 1))

    def test_compare_prints_before_and_after(self):
        self.compare([1.00, 1.01, 0.99, 1.02, 0.98], [0.50, 0.51, 0.49, 0.52, 0.48])
        out = bench(self.dir, "compare", "base.json", "new.json")
        self.assertIn("before median 1", out.stdout)
        self.assertIn("after median 0.5", out.stdout)
        self.assertIn("faster", out.stdout)

    def test_a_failing_benchmark_is_not_a_measurement(self):
        out = bench(self.dir, "run", "--cmd", '%s -c "import sys; sys.exit(1)"' % PY, "--runs", "3")
        self.assertEqual(out.returncode, 3)
        self.assertNotIn("Traceback", out.stderr)

    def test_output_that_is_not_seconds_is_refused(self):
        out = bench(self.dir, "run", "--cmd", '%s -c "print(\'fast\')"' % PY, "--runs", "3", "--metric", "stdout")
        self.assertEqual(out.returncode, 2)
        self.assertIn("seconds", out.stderr)

    def test_runs_measured_differently_are_not_compared(self):
        self.measure("base.json", [1.0, 1.0, 1.0])
        out = bench(self.dir, "run", "--cmd", '%s -c "pass"' % PY, "--runs", "3", "--save", "wall.json")
        self.assertEqual(out.returncode, 0, out.stderr)
        out = bench(self.dir, "compare", "base.json", "wall.json")
        self.assertEqual(out.returncode, 2)
        self.assertIn("metric", out.stderr)


class Paired(Scratch):
    """`ab` alternates the code before and after a change in pairs; known timings per side."""

    def pairs(self, before, after, *extra):
        with open(os.path.join(self.dir, "seq.py"), "w", encoding="utf-8") as f:
            f.write(SEQUENCE.replace("sys.argv[1]", 'open("samples.txt").read()'))
        for side, samples in (("before", before), ("after", after)):
            os.makedirs(os.path.join(self.dir, side), exist_ok=True)
            with open(os.path.join(self.dir, side, "samples.txt"), "w", encoding="utf-8") as f:
                f.write(",".join(str(x) for x in samples))
            if os.path.exists(os.path.join(self.dir, side, "count.txt")):
                os.remove(os.path.join(self.dir, side, "count.txt"))
        cmd = '%s "%s"' % (PY, os.path.join(self.dir, "seq.py"))
        out = bench(os.path.join(self.dir, "after"), "ab", "--cmd", cmd, "--before-dir",
                    os.path.join(self.dir, "before"), "--runs", str(len(before)), "--warmup", "0",
                    "--metric", "stdout", "--json", *extra)
        self.assertNotIn("Traceback", out.stderr)
        return json.loads(out.stdout), out.returncode

    def test_a_clear_gain_is_kept(self):
        data, code = self.pairs([1.0] * 8, [0.5] * 8)
        self.assertEqual((data["verdict"], data["keep"], code), ("faster", True, 0))
        self.assertEqual(data["pairs"]["wins"], 8)
        self.assertAlmostEqual(data["pairs"]["p_faster"], 1 / 256)
        self.assertAlmostEqual(data["change_pct"], -50.0, places=1)
        self.assertEqual((data["before"]["median"], data["after"]["median"]), (1.0, 0.5))

    def test_the_same_timings_are_noise(self):
        same = [1.0, 1.1, 0.9, 1.2, 0.8, 1.0, 1.1, 0.9]
        data, code = self.pairs(same, same)
        self.assertEqual((data["verdict"], data["keep"], code), ("noise", False, 1))

    def test_drift_shared_by_both_sides_cancels(self):
        # The machine slows down through the run: as blocks the two sides overlap, as pairs the gain shows.
        before = [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5]
        data, code = self.pairs(before, [0.8 * x for x in before])
        self.assertEqual((data["verdict"], code), ("faster", 0))
        self.assertAlmostEqual(data["change_pct"], -20.0, places=1)

    def test_pairs_that_disagree_are_noise(self):
        # 6 wins of 8 is p = 0.145: a change doing nothing does that often.
        data, code = self.pairs([1.0] * 8, [0.5, 0.5, 1.5, 0.5, 0.5, 1.5, 0.5, 0.5])
        self.assertEqual((data["verdict"], data["pairs"]["wins"], code), ("noise", 6, 1))

    def test_a_gain_below_the_floor_is_noise(self):
        before = [1.0, 1.1, 0.9, 1.2, 0.8, 1.0, 1.1, 0.9]
        after = [0.98 * x for x in before]
        data, code = self.pairs(before, after)
        self.assertEqual((data["verdict"], code), ("noise", 1))
        data, code = self.pairs(before, after, "--min-gain", "1")
        self.assertEqual((data["verdict"], code), ("faster", 0))

    def test_a_loss_is_slower(self):
        data, code = self.pairs([1.0] * 8, [1.5] * 8)
        self.assertEqual((data["verdict"], data["keep"], code), ("slower", False, 1))

    def test_prints_before_after_and_the_verdict(self):
        self.pairs([1.0] * 8, [0.5] * 8)
        os.remove(os.path.join(self.dir, "before", "count.txt"))
        os.remove(os.path.join(self.dir, "after", "count.txt"))
        out = bench(os.path.join(self.dir, "after"), "ab", "--cmd", '%s "%s"' % (PY, os.path.join(self.dir, "seq.py")),
                    "--before-dir", os.path.join(self.dir, "before"), "--runs", "8", "--warmup", "0",
                    "--metric", "stdout")
        self.assertIn("before median 1", out.stdout)
        self.assertIn("after median 0.5", out.stdout)
        self.assertIn("verdict faster", out.stdout)

    def test_too_few_pairs_are_refused(self):
        out = bench(self.dir, "ab", "--cmd", "echo 1", "--before-dir", self.dir, "--runs", "6")
        self.assertEqual(out.returncode, 2)
        self.assertIn("7 or more", out.stderr)

    def test_a_missing_before_folder_is_refused(self):
        out = bench(self.dir, "ab", "--cmd", "echo 1", "--before-dir", os.path.join(self.dir, "gone"))
        self.assertEqual(out.returncode, 2)
        self.assertIn("gone", out.stderr)


class Fixture(Scratch):
    """A known slow function, its known fix, and a change that does nothing, timed for real."""

    def setUp(self):
        super().setUp()
        self.before, self.after = os.path.join(self.dir, "before"), os.path.join(self.dir, "after")
        for side in (self.before, self.after):
            os.makedirs(side)
            for name in ("common.py", "bench.py", "test_common.py"):
                shutil.copy(os.path.join(FIXTURE, name), side)
        self.test = "%s -m unittest test_common" % PY

    def ab(self, *extra):
        return bench(self.after, "ab", "--cmd", "%s bench.py" % PY, "--before-dir", self.before,
                     "--test", self.test, "--json", *extra)

    def test_the_baseline_reports_median_and_spread(self):
        out = bench(self.before, "run", "--cmd", "%s bench.py" % PY, "--runs", "5", "--test", self.test)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertRegex(out.stdout, r"median [\d.]+ s  spread [\d.]+ s")

    def test_the_known_fix_is_kept(self):
        shutil.copy(os.path.join(FIXTURE, "common_fixed.py"), os.path.join(self.after, "common.py"))
        out = self.ab()
        self.assertEqual((json.loads(out.stdout)["verdict"], out.returncode), ("faster", 0), out.stdout + out.stderr)

    def test_a_no_op_is_rejected(self):
        with open(os.path.join(self.after, "common.py"), "a", encoding="utf-8") as f:
            f.write("\n# a comment changes nothing\n")
        out = self.ab()
        self.assertEqual((json.loads(out.stdout)["keep"], out.returncode), (False, 1), out.stdout + out.stderr)

    def test_a_change_that_breaks_the_tests_is_not_measured(self):
        with open(os.path.join(self.after, "common.py"), "w", encoding="utf-8") as f:
            f.write("def common(a, b):\n    return sorted(set(a) & set(b))\n")
        for out in (self.ab(), bench(self.after, "run", "--cmd", "%s bench.py" % PY, "--test", self.test,
                                     "--save", "broken.json")):
            self.assertEqual(out.returncode, 4)
            self.assertIn("tests fail", out.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.after, "broken.json")))

    def test_the_profile_points_at_the_slow_function(self):
        out = bench(self.before, "profile", "--json", "--", "bench.py")
        self.assertEqual(out.returncode, 0, out.stderr)
        data = json.loads(out.stdout)
        self.assertEqual(data["profiler"], "cProfile")
        self.assertIn("common", data["rows"][0]["function"])
        text = bench(self.before, "profile", "--", "bench.py").stdout
        self.assertIn("cProfile", text)
        self.assertIn("common.py", text)


class Tools(Scratch):
    """Profilers and timers are used when installed and named in the report; without them the run still completes."""

    def setUp(self):
        super().setUp()
        self.tools = os.path.join(self.dir, "tools")
        self.work = os.path.join(self.dir, "work")
        os.makedirs(self.tools)
        os.makedirs(self.work)
        for name in os.listdir(FIXTURE):
            if os.path.isfile(os.path.join(FIXTURE, name)):
                shutil.copy(os.path.join(FIXTURE, name), self.work)
        self.env = dict(os.environ, PATH=self.tools, FAKE_TIMES="0.5,0.25,0.75,0.5,0.5",
                        FAKE_PROFILE=os.path.join(FIXTURE, "node.cpuprofile"),
                        FAKE_CACHEGRIND=os.path.join(FIXTURE, "xdebug.cachegrind"))

    def run_bench(self, *args):
        out = bench(self.work, *args, env=self.env)
        self.assertNotIn("Traceback", out.stderr)
        return out

    def test_hyperfine_times_a_whole_command_when_installed(self):
        install(self.tools, "hyperfine", FAKE_HYPERFINE)
        out = self.run_bench("run", "--cmd", '%s -c "pass"' % PY, "--runs", "5", "--save", "h.json")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("hyperfine", out.stdout)
        with open(os.path.join(self.work, "h.json"), encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual((data["timer"], data["median"], data["q1"], data["q3"]), ("hyperfine", 0.5, 0.5, 0.5))

    def test_a_command_failing_under_hyperfine_is_not_a_measurement(self):
        install(self.tools, "hyperfine", FAKE_HYPERFINE)
        out = self.run_bench("run", "--cmd", '%s -c "import sys; sys.exit(1)"' % PY, "--runs", "3")
        self.assertEqual(out.returncode, 3)
        self.assertIn("non-zero exit code", out.stderr)

    def test_without_hyperfine_the_script_times_the_command(self):
        out = self.run_bench("run", "--cmd", '%s -c "pass"' % PY, "--runs", "3", "--save", "s.json")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("bench.py", out.stdout)
        with open(os.path.join(self.work, "s.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["timer"], "bench.py")

    def test_runs_timed_by_different_timers_are_not_compared(self):
        self.run_bench("run", "--cmd", '%s -c "pass"' % PY, "--runs", "3", "--save", "s.json")
        install(self.tools, "hyperfine", FAKE_HYPERFINE)
        self.run_bench("run", "--cmd", '%s -c "pass"' % PY, "--runs", "3", "--save", "h.json")
        out = self.run_bench("compare", "s.json", "h.json")
        self.assertEqual(out.returncode, 2)
        self.assertIn("hyperfine", out.stderr)

    def test_node_cpu_prof_profiles_a_javascript_benchmark(self):
        install(self.tools, "node", FAKE_NODE)
        out = self.run_bench("profile", "--json", "--", "bench.js")
        self.assertEqual(out.returncode, 0, out.stderr)
        data = json.loads(out.stdout)
        self.assertEqual(data["profiler"], "node --cpu-prof")
        # Worked from the recorded profile: 44 samples in common(), 13 in the arrow function it calls.
        top, arrow = data["rows"][0], data["rows"][1]
        self.assertEqual((top["function"], top["calls"]), ("/project/common.js:2(common)", None))
        self.assertAlmostEqual(top["own"], 0.068713, places=6)
        self.assertAlmostEqual(top["total"], 0.088792, places=6)
        self.assertEqual(arrow["function"], "/project/common.js:3(<anonymous>)")
        text = self.run_bench("profile", "--", "bench.js").stdout
        self.assertIn("node --cpu-prof", text)
        self.assertIn("common.js:2(common)", text)

    def test_a_javascript_benchmark_needs_node(self):
        out = self.run_bench("profile", "--", "bench.js")
        self.assertEqual(out.returncode, 2)
        self.assertIn("node", out.stderr)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_real_node_points_at_the_slow_function(self):
        # V8 gives the time to common() when it inlines the filter callback and to the callback (common.js:3)
        # when it does not, so the claim is about the file: the slow code leads the list and holds most of the
        # time spent in the project's files. Node's own startup is left out: on GitHub's Windows runners it
        # samples up to 1.5 s, spread over internals. The workload runs some 0.75 s here, past any of those rows.
        out = bench(self.work, "profile", "--json", "--top", "1000", "--", "bench.js")
        self.assertEqual(out.returncode, 0, out.stderr)
        rows = json.loads(out.stdout)["rows"]
        top = [(r["function"], r["own"]) for r in rows[:5]]
        self.assertTrue(rows[0]["function"].startswith("common.js:"), top)
        own = {f: sum(r["own"] for r in rows if r["function"].startswith(f + ":")) for f in ("common.js", "bench.js")}
        self.assertGreater(own["common.js"], own["bench.js"], top)

    def test_xdebug_profiles_a_php_benchmark_when_loaded(self):
        install(self.tools, "php", FAKE_PHP)
        self.env["FAKE_XDEBUG"] = "yes"
        out = self.run_bench("profile", "--json", "--", "bench.php")
        self.assertEqual(out.returncode, 0, out.stderr)
        data = json.loads(out.stdout)
        self.assertEqual(data["profiler"], "Xdebug")
        # Worked from the fixture, in units of 10 ns: in_array 2e6 + 3e6 own; common 1e6 own + 5e6 in calls.
        rows = {r["function"]: r for r in data["rows"]}
        self.assertEqual(data["rows"][0]["function"], "php::in_array")
        self.assertEqual(rows["php::in_array"], {"function": "php::in_array", "calls": 2, "own": 0.05, "total": 0.05})
        self.assertEqual(rows["/project/common.php:3(common)"],
                         {"function": "/project/common.php:3(common)", "calls": 1, "own": 0.01, "total": 0.06})
        self.assertEqual(rows["/project/bench.php:1({main})"]["total"], 0.062)

    def test_blackfire_profiles_php_when_xdebug_is_not_loaded(self):
        install(self.tools, "php", FAKE_PHP)
        install(self.tools, "blackfire", FAKE_BLACKFIRE)
        out = self.run_bench("profile", "--json", "--", "bench.php")
        self.assertEqual(out.returncode, 0, out.stderr)
        data = json.loads(out.stdout)
        self.assertEqual((data["profiler"], data["url"]), ("Blackfire", "https://blackfire.io/profiles/0b1c2d3e/graph"))
        self.assertEqual((data["wall"], data["cpu"], data["memory_mb"]), (0.123, 0.12, 2.0))
        text = self.run_bench("profile", "--", "bench.php").stdout
        self.assertIn("Blackfire", text)
        self.assertIn("https://blackfire.io/profiles/0b1c2d3e/graph", text)

    def test_without_a_php_profiler_the_run_completes_with_the_scripts_timing(self):
        install(self.tools, "php", FAKE_PHP)
        out = self.run_bench("profile", "--json", "--", "bench.php")
        self.assertEqual(out.returncode, 0, out.stderr)
        data = json.loads(out.stdout)
        self.assertEqual((data["profiler"], data["looked_for"], data["rows"]), ("none", ["Xdebug", "Blackfire"], []))
        self.assertGreater(data["seconds"], 0)
        text = self.run_bench("profile", "--", "bench.php").stdout
        self.assertIn("profiler none", text)
        self.assertIn("Xdebug and Blackfire", text)

    def test_tools_lists_what_is_installed(self):
        install(self.tools, "hyperfine", FAKE_HYPERFINE)
        install(self.tools, "php", FAKE_PHP)
        out = self.run_bench("tools", "--json")
        self.assertEqual(out.returncode, 0, out.stderr)
        found = {name: bool(path) for name, path in json.loads(out.stdout).items()}
        self.assertEqual(found, {"cProfile": True, "hyperfine": True, "node --cpu-prof": False, "Xdebug": False,
                                 "Blackfire": False})
        self.env["FAKE_XDEBUG"] = "yes"
        self.assertIn("Xdebug", self.run_bench("tools").stdout)


if __name__ == "__main__":
    unittest.main()


class Seconds(unittest.TestCase):
    """Timings print with four significant digits and never in exponent form: a tiny spread on a quiet
    machine read `5.509e-05 s`."""

    def setUp(self):
        sys.path.insert(0, os.path.dirname(BENCH))
        import bench
        self.secs = bench.secs

    def test_tiny_and_huge_values_have_no_exponent(self):
        self.assertEqual(self.secs(5.509e-05), "0.00005509 s")
        self.assertEqual(self.secs(12345.6), "12346 s")

    def test_ordinary_values_keep_four_significant_digits(self):
        self.assertEqual(self.secs(0.10463), "0.1046 s")
        self.assertEqual(self.secs(1.5), "1.5 s")
        self.assertEqual(self.secs(0), "0 s")
