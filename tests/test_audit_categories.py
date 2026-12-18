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
ENGINEERING = ("naming-drift", "inconsistent-errors", "shallow-module", "unguarded-behaviour", "analyzer-debt")
# the analyzers analyzer-debt collects, with the files that configure each (any of them means configured)
ANALYZERS = {
    "PHPStan": ("phpstan.neon", "phpstan.neon.dist", "phpstan.dist.neon"),
    "Psalm": ("psalm.xml", "psalm.xml.dist"),
    "tsc": ("tsconfig.json",),
    "ruff": ("ruff.toml", ".ruff.toml"),
    "eslint": ("eslint.config.js", "eslint.config.mjs", "eslint.config.cjs", "eslint.config.ts", ".eslintrc.json", ".eslintrc.js"),
}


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

    def test_analyzer_debt_takes_the_analyzers_output_as_evidence_and_fixes_the_code(self):
        body = category("analyzer-debt")
        for field in ("the analyzer", "the rule or error identifier", "the configuration file and level"):
            self.assertIn(field, body)
        cure = body.split("Cure:", 1)[1]
        self.assertIn("change the code", cure)
        self.assertIn("baseline", cure)

    def test_each_category_ships_only_at_its_measured_precision(self):
        for name, (judged, real) in measured().items():
            with self.subTest(name):
                ships = judged >= MIN_JUDGED and real >= PRECISION_BAR * judged
                self.assertEqual(not category(name).startswith(" (report-only)"), ships)


# the judged sample (ADR 0024): counts only, per category, over real repositories
SAMPLE = ("docs", "research", "2026-12-engineering-precision.md")
MIN_JUDGED, PRECISION_BAR = 8, 0.70


def table(text, heading):
    """The rows of the first Markdown table under `## <heading>`, as lists of cell texts."""
    section = text.split("\n## %s\n" % heading, 1)[1].split("\n## ", 1)[0]
    rows = [line.strip().strip("|").split("|") for line in section.splitlines() if line.startswith("|")]
    return [[cell.strip().strip("`") for cell in row] for row in rows[2:]]


def measured():
    """{category: (judged, real)} from the sample's totals table."""
    return {row[0]: (int(row[1]), int(row[2])) for row in table(doc(*SAMPLE), "Precision")}


class Sample(unittest.TestCase):
    def test_every_category_is_measured(self):
        self.assertEqual(set(measured()), set(ENGINEERING))

    def test_totals_add_up_the_per_repository_counts(self):
        totals = {name: [0, 0] for name in ENGINEERING}
        for row in table(doc(*SAMPLE), "Counts"):
            totals[row[1]][0] += int(row[2])
            totals[row[1]][1] += int(row[3])
        self.assertEqual({name: tuple(n) for name, n in totals.items()}, measured())

    def test_the_precision_column_and_status_follow_the_counts(self):
        for row in table(doc(*SAMPLE), "Precision"):
            judged, real = int(row[1]), int(row[2])
            with self.subTest(row[0]):
                self.assertEqual(row[3], "%d%%" % round(100 * real / judged) if judged else "-")
                ships = judged >= MIN_JUDGED and real >= PRECISION_BAR * judged
                self.assertEqual(row[4], "ships" if ships else "report-only")

    def test_inconsistent_errors_ships_only_where_a_written_convention_holds_it(self):
        rows = {row[1]: (int(row[2]), int(row[3]), row[5]) for row in table(doc(*SAMPLE), "Convention")}
        self.assertEqual(set(rows), {"written", "dominant handling"})
        self.assertEqual(tuple(map(sum, zip(*[r[:2] for r in rows.values()]))), measured()["inconsistent-errors"])
        total_judged, total_real = measured()["inconsistent-errors"]
        category_ships = total_judged >= MIN_JUDGED and total_real >= PRECISION_BAR * total_judged
        for convention, (judged, real, status) in rows.items():
            with self.subTest(convention):
                # the category clears the bar; a part of it under the bar stays out of the batches
                ships = category_ships and real >= PRECISION_BAR * judged
                self.assertEqual(status, "ships" if ships else "report-only")
        body = category("inconsistent-errors")
        self.assertIn("with no written convention, is report-only", body)
        self.assertIn("an `inconsistent-errors` finding with no written convention", doc("skills", "ai-slop-audit", "PLAN.md"))

    def test_each_repository_is_named_with_its_commit(self):
        repositories = table(doc(*SAMPLE), "Repositories")
        self.assertGreaterEqual(len(repositories), 2)
        for row in repositories:
            with self.subTest(row[0]):
                self.assertRegex(row[0], r"^[\w.-]+/[\w.-]+$")
                self.assertRegex(row[2], r"^[0-9a-f]{40}$")
        names = {row[0] for row in repositories}
        self.assertEqual({row[0] for row in table(doc(*SAMPLE), "Counts")}, names)

    def test_the_adr_records_each_category_and_the_sample(self):
        adr = doc("docs", "adr", "0024-engineering-categories-ship-from-a-judged-sample.md")
        for name in ENGINEERING:
            self.assertIn("`%s`" % name, adr)
        self.assertIn(SAMPLE[-1], adr)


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

    def test_tooling_names_php_among_the_files_the_code_scanner_reads(self):
        tooling = step(doc("skills", "ai-slop-audit", "AUDIT.md"), 2, "Tooling")
        scanner = tooling.split("codescan.py", 1)[1].split(".", 1)[0]
        self.assertIn("PHP files", scanner)

    def test_tooling_runs_only_the_analyzers_the_project_configures_at_their_level(self):
        tooling = step(doc("skills", "ai-slop-audit", "AUDIT.md"), 2, "Tooling")
        for analyzer, configs in ANALYZERS.items():
            with self.subTest(analyzer):
                self.assertIn(analyzer, tooling)
                self.assertIn("`%s`" % configs[0], tooling)
        self.assertIn("at the level and with the rules its configuration sets", tooling)
        self.assertIn("An analyzer the project does not configure is never run", tooling)
        self.assertIn("the analyzer decides", tooling)

    def test_tooling_never_lets_an_analyzer_edit_files(self):
        tooling = step(doc("skills", "ai-slop-audit", "AUDIT.md"), 2, "Tooling")
        self.assertIn("`ruff check --no-fix --output-format=json <files>`", tooling)

    def test_errors_from_an_incomplete_install_are_a_setup_line_not_findings(self):
        # the judged sample (ADR 0024): every tsc error collected from axios came from sub-projects whose own
        # dependencies were not installed ("Cannot find module", then the implicit-any errors that follow)
        tooling = step(doc("skills", "ai-slop-audit", "AUDIT.md"), 2, "Tooling")
        self.assertIn("cannot resolve", tooling)
        self.assertIn("a setup line in the report", tooling)

    def test_falsify_leaves_the_analyzers_verdict_standing(self):
        falsify = step(doc("skills", "ai-slop-audit", "AUDIT.md"), 5, "Falsify")
        self.assertIn("`analyzer-debt` is not falsified", falsify)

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


    def test_analyzer_debt_project_configures_one_analyzer_at_a_level(self):
        (c,) = cases("analyzer-debt")
        project = os.path.join(CASES, c["dir"])
        configured = [a for a, configs in ANALYZERS.items()
                      if any(os.path.exists(os.path.join(project, f)) for f in configs)]
        self.assertEqual(configured, [c["analyzer"]])
        self.assertIn(c["config"], ANALYZERS[c["analyzer"]])
        self.assertEqual(c["reference"]["file"], c["config"])
        self.assertIn("level: %d" % c["level"], c["reference"]["text"])
        (finding,) = c["instances"]
        self.assertTrue(finding["identifier"] and finding["message"])


@unittest.skipUnless(shutil.which("phpstan"), "phpstan is not on PATH")
class AnalyzerFixture(unittest.TestCase):
    """The analyzer-debt claim, rerun: PHPStan at the configured level reports the case's finding, one level lower it does not."""

    def analyse(self, *flags):
        (c,) = cases("analyzer-debt")
        (finding,) = c["instances"]
        out = subprocess.run([shutil.which("phpstan"), "analyse", "--no-progress", "--error-format=json", *flags,
                              finding["file"]], cwd=os.path.join(CASES, c["dir"]), capture_output=True, text=True,
                             encoding="utf-8", timeout=300)
        report = json.loads(out.stdout[out.stdout.index("{"):])
        return finding, [m for f in report["files"].values() for m in f["messages"]]

    def test_the_configured_level_reports_the_finding(self):
        finding, messages = self.analyse()
        self.assertEqual([(m["line"], m["identifier"], m["message"]) for m in messages],
                         [(finding["line"], finding["identifier"], finding["message"])])

    def test_a_lower_level_misses_it(self):
        (c,) = cases("analyzer-debt")
        _, messages = self.analyse("--level=%d" % (c["level"] - 1))
        self.assertEqual(messages, [])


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
