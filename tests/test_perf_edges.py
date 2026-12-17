"""Edge cases for skills/perf-check/scripts/bench.py found by running every mode end to end: what it refuses
and how it says so. Run: python -m unittest discover -s tests"""
import json
import os
import unittest

from test_perf import FIXTURE, PY, Scratch, bench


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


if __name__ == "__main__":
    unittest.main()
