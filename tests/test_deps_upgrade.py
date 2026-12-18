"""Tests for deps-review's upgrade mode, run through deps.py's CLI on a fixture project.

tests/fixtures/deps/upgrade holds a shop whose tests read the versions package.json pins, and the findings
an audit left: a lodash advisory fixed in 4.17.21, lodash 5 out (a major), chalk one patch behind. plan
makes B1 (security, lodash 4.17.21), B2 (patch-minor, chalk) and B3 (major, lodash 5, after B1). One of the
shop's tests fails before any upgrade. npm is a fake on PATH that rewrites package.json as `npm install`
would and logs each call; the tests are the shop's own, run with this Python.
Run: python -m unittest discover -s tests"""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

from test_deps import DEPS, FIXTURES, Fixture, git, read

FAKE_NPM = r'''
import json, os, sys
with open(os.environ["FAKE_NPM_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps(sys.argv[1:]) + "\n")
if sys.argv[1:2] != ["install"]:
    sys.exit("fake npm: unknown command %s" % sys.argv[1:])
spec = sys.argv[2]
name, version = spec[:spec.rindex("@")], spec[spec.rindex("@") + 1:]
with open("package.json", encoding="utf-8") as f:
    data = json.load(f)
data["dependencies"][name] = "^" + version
with open("package.json", "w", encoding="utf-8", newline="\n") as f:
    f.write(json.dumps(data, indent=2) + "\n")
'''
TESTS = '"%s" -m unittest discover -s checks' % sys.executable
BROKEN = "test_merge_keeps_the_lodash_4_signature"
PRE_EXISTING = "test_locale_file_is_present"


class Upgrade(Fixture):
    name = "upgrade"

    def setUp(self):
        super().setUp()
        shutil.copytree(os.path.join(FIXTURES, "upgrade", "ledger"), self.ledger())
        fake = os.path.join(self.tmp, "fake_npm.py")
        with open(fake, "w", encoding="utf-8") as f:
            f.write(FAKE_NPM)
        for name, text in (("npm", '#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, fake)),
                           ("npm.cmd", '@"%s" "%s" %%*\r\n' % (sys.executable, fake))):
            path = os.path.join(self.shims, name)
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(text)
            os.chmod(path, 0o755)
        self.npm_log = os.path.join(self.tmp, "npm.log")
        self.env.update(FAKE_NPM_LOG=self.npm_log, PYTHONDONTWRITEBYTECODE="1")  # the shop's tests leave no cache
        self.assertEqual(self.deps("plan").returncode, 0)

    def upgrade(self, *args, code=0, cwd=None):
        result = subprocess.run([sys.executable, DEPS, "upgrade", *args, "--json"], cwd=cwd or self.project,
                                env=self.env, capture_output=True, text=True, encoding="utf-8", timeout=300)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def plan_json(self):
        with open(self.ledger("plan.json"), encoding="utf-8") as f:
            return {b["id"]: b for b in json.load(f)["batches"]}

    def findings(self):
        with open(self.ledger("findings.json"), encoding="utf-8") as f:
            return {x["id"]: x["status"] for x in json.load(f)["findings"]}

    def npm_calls(self):
        return [json.loads(line) for line in read(self.npm_log).splitlines()] if os.path.exists(self.npm_log) else []

    def pinned(self, name):
        return json.loads(read(os.path.join(self.project, "package.json")))["dependencies"][name]

    def baseline(self):
        return self.upgrade("--baseline", "--test", TESTS)

    def land(self, batch):
        report = self.upgrade(batch)
        git(self.project, "commit", "-qam", "%s · upgrade" % batch)
        return report


class Baseline(Upgrade):
    def test_the_baseline_is_recorded_before_the_first_upgrade_with_the_tests_already_failing(self):
        checks = self.baseline()
        self.assertEqual(checks["exit"], 1)
        self.assertEqual([t.split(" ")[0] for t in checks["failed"]], [PRE_EXISTING])
        self.assertEqual(checks["commit"], git(self.project, "rev-parse", "HEAD").strip())
        self.assertEqual(json.loads(read(self.ledger("checks.json")))["command"], TESTS)

    def test_without_a_baseline_no_batch_runs(self):
        refused = self.upgrade("B1", code=8)
        self.assertIn("no test baseline", refused["refused"])
        self.assertIn("--baseline --test", refused["next"])
        self.assertEqual(self.npm_calls(), [])
        self.assertEqual(self.pinned("lodash"), "4.17.20")


class OneBatch(Upgrade):
    def setUp(self):
        super().setUp()
        self.baseline()

    def test_a_batch_that_keeps_the_tests_green_lands_and_settles_its_findings(self):
        report = self.upgrade("B1")
        self.assertEqual((report["result"], report["regressions"]), ("done", []))
        self.assertEqual(self.npm_calls(), [["install", "lodash@4.17.21"]])
        self.assertEqual(self.pinned("lodash"), "^4.17.21")
        self.assertEqual(report["changed"], ["package.json"])
        self.assertEqual(self.plan_json()["B1"]["status"], "done")
        self.assertEqual(self.findings()["DEP-001"], "fixed")
        self.assertIn("commit it as `B1 · security fixes in package.json`", report["next"])
        self.assertIn("`/deps-review upgrade B2`", report["next"])
        self.assertIn("Next: ", read(self.ledger("STATUS.md")))

    def test_a_batch_that_breaks_a_test_stops_naming_it_and_restores_the_change(self):
        self.land("B1")
        report = self.upgrade("B3", code=7)
        self.assertEqual(report["result"], "worse")
        self.assertEqual([t.split(" ")[0] for t in report["regressions"]], [BROKEN])
        self.assertEqual(report["upgrades"], [{"package": "lodash", "from": "4.17.20", "to": "5.0.0"}])
        self.assertIn("package.json", report["diff"])
        self.assertEqual(report["restored"], ["package.json"])
        self.assertEqual(self.pinned("lodash"), "^4.17.21")
        self.assertEqual(git(self.project, "status", "--porcelain", "--untracked-files=no"), "")
        self.assertEqual(self.plan_json()["B3"]["status"], "failed")
        self.assertEqual(self.findings()["DEP-002"], "planned")

    def test_a_test_failing_in_the_baseline_is_pre_existing_not_a_regression(self):
        self.land("B1")
        report = self.upgrade("B3", code=7)
        self.assertEqual([t.split(" ")[0] for t in report["pre_existing"]], [PRE_EXISTING])
        self.assertNotIn(PRE_EXISTING, " ".join(report["regressions"]))
        text = subprocess.run([sys.executable, DEPS, "upgrade", "B2"], cwd=self.project, env=self.env,
                              capture_output=True, text=True, encoding="utf-8", timeout=300).stdout
        self.assertIn("pre-existing (failing in the baseline, not blamed on this batch): " + PRE_EXISTING, text)
        self.assertIn("result: done", text)
        self.assertIn("\nafter: exit 1, 1 failing\n", text)

    def test_a_batch_waits_for_its_blockers(self):
        refused = self.upgrade("B3", code=8)
        self.assertIn("depends on B1", refused["refused"])
        self.assertEqual(self.npm_calls(), [])

    def test_a_dirty_tree_is_refused(self):
        with open(os.path.join(self.project, "package.json"), "a", encoding="utf-8", newline="\n") as f:
            f.write("\n")
        self.assertIn("uncommitted changes", self.upgrade("B1", code=8)["refused"])

    def test_a_name_outside_the_ecosystem_grammar_never_reaches_a_command(self):
        plan = json.loads(read(self.ledger("plan.json")))
        plan["batches"][0]["upgrades"][0]["package"] = "lodash@4.17.21 && echo pwned"
        with open(self.ledger("plan.json"), "w", encoding="utf-8") as f:
            json.dump(plan, f)
        refused = self.upgrade("B1", code=8)
        self.assertIn("outside the npm grammar", refused["refused"])
        self.assertEqual(self.npm_calls(), [])


class SeveralBatches(Upgrade):
    def setUp(self):
        super().setUp()
        self.baseline()

    def test_upgrade_all_lists_the_batches_by_their_blocker_graph_and_runs_nothing(self):
        job = self.upgrade("all")
        self.assertEqual([(u["id"], u["blocked_by"], u["files"]) for u in job["units"]],
                         [("B1", [], ["package.json"]), ("B2", [], ["package.json"]), ("B3", ["B1"], ["package.json"])])
        self.assertIn("orchestrate", job["next"])
        self.assertEqual(self.npm_calls(), [])
        self.assertEqual(git(self.project, "status", "--porcelain"), "")

    def test_a_blocker_outside_the_job_is_named(self):
        job = self.upgrade("B2", "B3")
        self.assertEqual(job["outside"], [{"batch": "B3", "needs": "B1", "status": "planned"}])

    def test_without_orchestrate_the_batches_run_one_by_one_in_plan_order(self):
        for batch in ("B1", "B2"):
            self.land(batch)
        self.upgrade("B3", code=7)
        self.assertEqual([b["status"] for b in self.plan_json().values()], ["done", "done", "failed"])

    def test_a_worker_in_a_linked_worktree_reads_the_main_ledger_and_writes_nothing_there(self):
        tree = os.path.join(self.tmp, "unit-B1")
        git(self.project, "worktree", "add", "-q", "-b", "unit-B1", tree)
        before = read(self.ledger("plan.json"))
        report = self.upgrade("B1", "--worker", cwd=tree)
        self.assertEqual(report["result"], "done")
        self.assertIn("--record B1=done", report["next"])
        self.assertEqual(read(self.ledger("plan.json")), before)
        self.assertFalse(os.path.exists(os.path.join(tree, ".deps-review")))
        self.assertEqual(self.pinned("lodash"), "4.17.20")  # the main checkout is untouched
        recorded = subprocess.run([sys.executable, DEPS, "upgrade", "--record", "B1=done"], cwd=self.project,
                                  env=self.env, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(recorded.returncode, 0, recorded.stdout + recorded.stderr)
        self.assertEqual(self.plan_json()["B1"]["status"], "done")
        self.assertIn("`/deps-review upgrade B2`", recorded.stdout)


class UpgradeEdges(Upgrade):
    """Inputs the mutation check found no test using (upgrade.py)."""

    def setUp(self):
        super().setUp()
        self.baseline()

    def text(self, *args):
        return subprocess.run([sys.executable, DEPS, "upgrade", *args], cwd=self.project, env=self.env,
                              capture_output=True, text=True, encoding="utf-8", timeout=300)

    def test_a_batch_the_plan_does_not_have_is_named_and_nothing_runs(self):
        result = self.text("B99")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("B99: not a batch, its issue, the map or `all`", result.stdout)
        self.assertEqual(self.npm_calls(), [])

    def test_a_job_of_several_batches_is_listed_in_text_with_its_next_step(self):
        result = self.text("B2", "B3")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        lines = result.stdout.strip().splitlines()
        self.assertEqual(lines[0], "deps-review upgrade job · 2 batches")
        self.assertTrue(lines[-1].startswith("Next: run the batches through orchestrate as a graph job"), lines[-1])

    def test_a_package_manager_command_that_fails_stops_the_batch_and_says_which(self):
        for name, text in (("npm", "#!/bin/sh\nexit 3\n"), ("npm.cmd", "@exit /b 3\r\n")):
            with open(os.path.join(self.shims, name), "w", encoding="utf-8", newline="") as f:
                f.write(text)
        report = self.upgrade("B1", code=7)
        self.assertEqual((report["result"], report["reason"], report["after"]),
                         ("worse", "`npm install lodash@4.17.21` failed (exit 3)", None))
        text = self.text("B1").stdout
        self.assertIn("WORSE: `npm install lodash@4.17.21` failed (exit 3); the batch is not applied", text)
        self.assertNotIn("\nafter:", text)
        self.assertEqual(self.pinned("lodash"), "4.17.20")


class FreshBaseline(unittest.TestCase):
    def test_the_first_baseline_of_a_project_creates_an_untracked_ledger(self):
        import tempfile
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        with open(os.path.join(tmp, "package.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        git(tmp, "init", "-q")
        git(tmp, "add", ".")
        git(tmp, "commit", "-qm", "init")
        result = subprocess.run([sys.executable, DEPS, "upgrade", "--baseline", "--test", '"%s" -c pass' % sys.executable,
                                 "--json"], cwd=tmp, capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)["exit"], 0)
        self.assertTrue(os.path.isfile(os.path.join(tmp, ".deps-review", "checks.json")))
        self.assertEqual(git(tmp, "status", "--porcelain"), "")


class TestNames(Upgrade):
    """A failing test is named from the output of each runner the projects use."""
    OUTPUTS = {
        "pytest": ("FAILED tests/test_cart.py::test_total - AssertionError", "tests/test_cart.py::test_total"),
        "jest": ("  ● Cart › adds a line", "Cart › adds a line"),
        "vitest": (" FAIL  src/cart.test.ts > Cart > adds a line", "src/cart.test.ts > Cart > adds a line"),
        "tap": ("not ok 3 - cart adds a line # time=1.2ms", "cart adds a line"),
        "phpunit": ("1) Tests\\CartTest::testTotal", "Tests\\CartTest::testTotal"),
        "pest": ("  FAILED  Tests\\Feature\\CartTest > it adds a line", "Tests\\Feature\\CartTest > it adds a line"),
    }

    def test_each_runner_output_names_the_failing_test(self):
        script = os.path.join(self.tmp, "runner.py")
        for runner, (line, name) in self.OUTPUTS.items():
            with self.subTest(runner):
                with open(script, "w", encoding="utf-8") as f:
                    f.write("import sys\nprint(%r)\nprint('  ● Console')\nsys.exit(1)\n" % line)
                checks = self.upgrade("--baseline", "--test", '"%s" "%s"' % (sys.executable, script))
                self.assertEqual(checks["failed"], [name])


class Hint(unittest.TestCase):
    """`all` and a map reference are targets of upgrade, never modes of their own (SKILL.md's modes table)."""

    def test_the_argument_hint_lists_all_under_upgrade(self):
        with open(os.path.join(os.path.dirname(os.path.dirname(DEPS)), "SKILL.md"), encoding="utf-8") as f:
            hint = re.search(r'^argument-hint: "(.*)"$', f.read(), re.M).group(1)
        modes = [m.split(" ", 1)[0] for m in hint.split(" | ")]
        self.assertEqual(modes, ["audit", "plan", "publish", "prs", "upgrade", "scheduled"])
        self.assertIn("upgrade B<n>…|all|#<map>", hint.split(" | "))
