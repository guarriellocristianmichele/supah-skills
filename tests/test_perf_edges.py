"""Edge cases for skills/perf-check/scripts/bench.py found by running every mode end to end: what it refuses
and how it says so. Run: python -m unittest discover -s tests"""
import json
import os
import unittest

import test_perf
from test_perf import PY, Scratch, bench


class ProfileRefusals(Scratch):
    def test_a_script_that_does_not_exist_is_refused_by_name(self):
        for script in ("missing.py", "missing.js", "missing.php"):
            with self.subTest(script=script):
                out = bench(self.dir, "profile", "--", script)
                self.assertEqual(out.returncode, 2, out.stdout + out.stderr)
                self.assertIn("%s: no such file" % script, out.stderr)
                self.assertNotIn("Traceback", out.stderr)

    def test_a_python_that_does_not_exist_is_refused_by_name(self):
        with open(os.path.join(self.dir, "b.py"), "w", encoding="utf-8") as f:
            f.write("print(1)\n")
        missing = os.path.join(self.dir, "nowhere", "python.exe")
        out = bench(self.dir, "profile", "--python", missing, "--", "b.py")
        self.assertEqual(out.returncode, 2, out.stdout + out.stderr)
        self.assertIn(missing, out.stderr)
        self.assertNotIn("Traceback", out.stderr)

    def test_a_module_is_profiled_without_a_file_check(self):
        out = bench(self.dir, "profile", "--top", "3", "--json", "--", "-m", "timeit", "-n", "10", "pass")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertEqual(json.loads(out.stdout)["profiler"], "cProfile")


class RunRefusals(Scratch):
    def test_fewer_than_three_runs_are_refused(self):
        for runs in ("0", "1", "2", "-4"):
            with self.subTest(runs=runs):
                out = bench(self.dir, "run", "--cmd", "%s -c pass" % PY, "--runs", runs)
                self.assertEqual(out.returncode, 2, out.stdout + out.stderr)
                self.assertIn("--runs must be 3 or more", out.stderr)

    def test_stdout_with_no_seconds_is_refused(self):
        out = bench(self.dir, "run", "--cmd", "%s -c pass" % PY, "--metric", "stdout", "--runs", "3")
        self.assertEqual(out.returncode, 2, out.stdout + out.stderr)
        self.assertIn("got 'nothing'", out.stderr)

    def test_compare_names_the_file_that_is_missing(self):
        out = bench(self.dir, "compare", "a.json", "b.json")
        self.assertEqual(out.returncode, 2)
        self.assertIn("a.json: no such file", out.stderr)

    def test_comparing_a_run_with_itself_is_noise(self):
        path = os.path.join(self.dir, "a.json")
        saved = bench(self.dir, "run", "--cmd", "%s -c \"print(0.5)\"" % PY, "--metric", "stdout", "--runs", "3",
                      "--save", path)
        self.assertEqual(saved.returncode, 0, saved.stdout + saved.stderr)
        out = bench(self.dir, "compare", path, path, "--json")
        self.assertEqual((json.loads(out.stdout)["verdict"], out.returncode), ("noise", 1))



class Boundaries(Scratch):
    """Inputs the mutation check found no test using (bench.py): a worked answer at each boundary."""
    measure, compare = test_perf.Statistics.measure, test_perf.Statistics.compare

    def test_middle_halves_that_touch_are_noise_however_large_the_gain(self):
        # before q1 0.9, median 1.0, q3 1.1 (spread 20%); after q1 0.75, median 0.79, q3 0.9: the after q3 meets the
        # before q1, so the halves overlap at that point even though the median gained 21%, over the 20% floor
        data, code = self.compare([0.9, 0.9, 1.0, 1.1, 1.1], [0.75, 0.75, 0.79, 0.9, 0.9])
        self.assertEqual((data["after"]["q3"], data["before"]["q1"]), (0.9, 0.9))
        self.assertEqual((data["verdict"], code), ("noise", 1))

    def test_failing_tests_are_quoted_by_their_last_lines(self):
        script = os.path.join(self.dir, "t.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write("import sys\nfor i in range(1, 9):\n    print('line %d' % i)\nsys.exit(1)\n")
        out = bench(self.dir, "run", "--cmd", "%s -c pass" % PY, "--test", '%s "%s"' % (PY, script))
        self.assertEqual(out.returncode, 4)
        self.assertIn("tests fail, so nothing was measured: line 4 | line 5 | line 6 | line 7 | line 8", out.stderr)


class PairedBoundaries(Scratch):
    pairs = test_perf.Paired.pairs

    def test_a_loss_exactly_at_the_floor_is_slower(self):
        # every pair loses, by 25% exactly (1.25 / 1.0 has no rounding): a loss of the floor counts
        data, code = self.pairs([1.0] * 8, [1.25] * 8, "--min-gain", "25")
        self.assertEqual((data["verdict"], data["change_pct"], code), ("slower", 25.0, 1))


class PairedFailure(Scratch):
    def test_a_side_that_fails_stops_the_pairs_with_exit_3(self):
        os.makedirs(os.path.join(self.dir, "before"))
        out = bench(self.dir, "ab", "--cmd", "%s -c \"import sys; sys.exit(2)\"" % PY, "--before-dir",
                    os.path.join(self.dir, "before"), "--runs", "7", "--warmup", "0")
        self.assertEqual(out.returncode, 3, out.stdout + out.stderr)
        self.assertIn("before run 1 failed, so nothing was measured", out.stderr)


if __name__ == "__main__":
    unittest.main()
