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


def bench(cwd, *args):
    return subprocess.run([sys.executable, BENCH, *args], cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", timeout=600)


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


if __name__ == "__main__":
    unittest.main()
