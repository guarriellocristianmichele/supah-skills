"""The code audit's engineering categories (spec #63, Part C and D): each is defined in AUDIT.md with its
evidence and cure, and tests/fixtures/engineering/ holds a real case of each. Run: python -m unittest discover -s tests"""
import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = os.path.join(ROOT, "tests", "fixtures", "engineering")
MUTATE = os.path.join(ROOT, "skills", "mutation-check", "scripts", "mutate.py")

# model-judged categories added to the audit; each needs a definition and a fixture case
ENGINEERING = ("naming-drift", "inconsistent-errors", "shallow-module", "unguarded-behaviour")


def doc(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def category(name):
    """The category's bullet in AUDIT.md's category list, up to the next bullet."""
    categories = doc("skills", "ai-slop-audit", "AUDIT.md").split("## Categories", 1)[1]
    return categories.split("- **%s**" % name, 1)[1].split("\n- **", 1)[0]


class Definitions(unittest.TestCase):
    def test_each_category_names_its_evidence_and_its_cure(self):
        for name in ENGINEERING:
            with self.subTest(name):
                body = category(name)
                self.assertIn("Evidence:", body)
                self.assertIn("Cure:", body)

    def test_naming_drift_takes_the_glossary_as_reference_and_the_dominant_name_without_one(self):
        body = category("naming-drift")
        self.assertIn("every name and location", body)
        self.assertIn("the glossary entry", body)
        self.assertIn("the dominant name and its count", body)

    def test_inconsistent_errors_lists_each_handling_and_follows_an_error_handling_adr(self):
        body = category("inconsistent-errors")
        for handling in ("raised", "logged and swallowed", "returned as null"):
            self.assertIn(handling, body)
        self.assertIn("each instance", body)
        self.assertIn("an ADR on error handling", body)

    def test_shallow_module_names_the_callers_and_goes_to_design_work_from_the_start(self):
        body = category("shallow-module")
        self.assertIn("interface", body)
        self.assertIn("each caller with the lines it repeats", body)
        self.assertIn("`handoff` status from SKILL.md's Companions table when it is filed", body)
        self.assertIn("never plans or fixes it", body)

    def test_unguarded_behaviour_is_proven_by_a_mutation_run_from_an_entrypoint(self):
        body = category("unguarded-behaviour")
        self.assertIn("the reach path from an entrypoint", body)
        self.assertIn("the tests that claim to cover it", body)
        self.assertIn("zero killed mutants", body)
        self.assertIn("`mutation-check`", body)
        self.assertIn("as `tautological-test` does", body)

    def test_each_category_ships_report_only_until_measured(self):
        for name in ENGINEERING:
            with self.subTest(name):
                self.assertTrue(category(name).startswith(" (report-only)"))


class Companions(unittest.TestCase):
    def test_design_work_goes_to_codebase_design_when_installed(self):
        table = doc("skills", "ai-slop-audit", "SKILL.md").split("## Companions", 1)[1].split("\n## ", 1)[0]
        row = next(line for line in table.splitlines() if "new interface" in line)
        self.assertIn("`handoff:codebase-design` when the `codebase-design` skill is installed", row)
        self.assertIn("`handoff:design`", row)
        self.assertNotIn("improve-codebase-architecture", table)


def step(text, n, title):
    return text.split("%d. **%s" % (n, title), 1)[1].split("\n%d. " % (n + 1), 1)[0]


class Workflow(unittest.TestCase):
    def test_style_stays_with_the_linters(self):
        intro = doc("skills", "ai-slop-audit", "AUDIT.md").split("## Categories", 1)[1].split("\n- **", 1)[0]
        for style in ("line length", "formatting", "naming case"):
            self.assertIn(style, intro)
        self.assertIn("never evidence", intro)

    def test_falsify_names_the_reason_that_would_make_a_judged_finding_wrong(self):
        falsify = step(doc("skills", "ai-slop-audit", "AUDIT.md"), 5, "Falsify")
        for name in ENGINEERING:
            self.assertIn("`%s`" % name, falsify)
        self.assertIn("names the paths or reasons checked", falsify)

    def test_the_report_gives_one_line_per_category_and_no_score(self):
        report = step(doc("skills", "ai-slop-audit", "AUDIT.md"), 7, "Report")
        self.assertIn("one line per category", report)
        self.assertIn("report-only categories marked", report)
        self.assertIn("a score, grade or cleanliness number has no place in it", report)

    def test_plan_keeps_report_only_findings_outside_the_batches(self):
        plan = doc("skills", "ai-slop-audit", "PLAN.md")
        self.assertIn("report-only", step(plan, 1, "Load"))
        self.assertIn("report-only", plan.split("**Completion.**", 1)[1])


def cases(name=None):
    with open(os.path.join(CASES, "cases.json"), encoding="utf-8") as f:
        every = json.load(f)["cases"]
    return [c for c in every if name in (None, c["category"])]


def line_at(case, location):
    with open(os.path.join(CASES, case["dir"], location["file"]), encoding="utf-8") as f:
        lines = f.read().splitlines()
    return lines[location["line"] - 1] if 0 < location["line"] <= len(lines) else ""


class Fixtures(unittest.TestCase):
    def test_every_category_has_a_case_and_every_case_a_defined_category(self):
        self.assertLessEqual(set(ENGINEERING), {c["category"] for c in cases()})
        for c in cases():
            with self.subTest(c["dir"]):
                self.assertIn("Evidence:", category(c["category"]))
                self.assertTrue(c["claim"])

    def test_every_location_a_case_names_holds_its_text(self):
        for c in cases():
            for location in ([c["reference"]] if "reference" in c else []) + c["instances"]:
                with self.subTest(case=c["dir"], file=location["file"], line=location["line"]):
                    self.assertIn(location["text"], line_at(c, location))

    def test_naming_drift_has_a_glossary_case_and_a_dominant_name_case(self):
        by_reference = {c["reference"]["file"] if "reference" in c else None: c for c in cases("naming-drift")}
        glossary = by_reference["GLOSSARY.md"]
        self.assertIn("_Avoid_", doc("tests", "fixtures", "engineering", glossary["dir"], "GLOSSARY.md"))
        dominant = by_reference[None]
        self.assertFalse(os.path.exists(os.path.join(CASES, dominant["dir"], "GLOSSARY.md")))
        counts = {}
        for i in dominant["instances"]:
            counts[i["name"]] = counts.get(i["name"], 0) + 1
        top, *rest = sorted(counts.values(), reverse=True)
        self.assertTrue(rest and top > rest[0], counts)
        for c in (glossary, dominant):
            self.assertGreater(len({i["file"] for i in c["instances"]}), 1, c["dir"])

    def test_inconsistent_errors_handles_one_failure_three_ways_against_an_adr(self):
        (c,) = cases("inconsistent-errors")
        self.assertTrue(c["reference"]["file"].startswith("docs/adr/"))
        self.assertEqual({i["handling"] for i in c["instances"]},
                         {"raised", "logged and swallowed", "returned as null"})
        self.assertEqual(len({i["file"] for i in c["instances"]}), len(c["instances"]))

    def test_shallow_module_has_one_line_bodies_and_callers_that_repeat_them(self):
        (c,) = cases("shallow-module")
        module = c["reference"]["file"]
        tree = ast.parse(doc("tests", "fixtures", "engineering", c["dir"], module))
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
        self.assertGreater(len(functions), 1)
        for f in functions:
            self.assertEqual(len(f.body), 1, f.name)
        callers = {i["file"] for i in c["instances"]}
        self.assertNotIn(module, callers)
        self.assertGreater(len(callers), 1)
        self.assertEqual(len({i["text"] for i in c["instances"]}), 1, "every caller repeats the same chain")


class UnguardedFixture(unittest.TestCase):
    """The unguarded function's claim, rerun: the tests that claim to cover it kill none of its mutants."""

    def setUp(self):
        (self.case,) = cases("unguarded-behaviour")
        self.dir = os.path.join(tempfile.mkdtemp(), "project")
        shutil.copytree(os.path.join(CASES, self.case["dir"]), self.dir)
        for args in (["init", "-q"], ["add", "."], ["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "fixture"]):
            subprocess.run(["git", *args], cwd=self.dir, check=True, capture_output=True)

    def tearDown(self):
        shutil.rmtree(os.path.dirname(self.dir), ignore_errors=True)

    def test_an_entrypoint_reaches_the_function(self):
        hops = self.case["reach"]
        self.assertEqual(hops[0]["file"], self.case["entrypoint"])
        for hop in hops:
            self.assertIn(hop["text"], line_at(self.case, hop))
        self.assertIn(self.case["function"] + "(", hops[-1]["text"])

    def test_the_tests_that_claim_to_cover_it_kill_no_mutant(self):
        (where,) = self.case["instances"]
        out = subprocess.run([sys.executable, MUTATE, "run", where["file"], "--function", self.case["function"], "--json",
                              "--test", '"%s" -m unittest %s' % (sys.executable, self.case["tests"])],
                             cwd=self.dir, capture_output=True, text=True, encoding="utf-8", timeout=300)
        self.assertEqual(out.returncode, 1, out.stderr)
        data = json.loads(out.stdout)
        self.assertGreater(data["mutants"], 0)
        self.assertEqual(data["killed"], 0)


if __name__ == "__main__":
    unittest.main()
