"""The code audit's engineering categories (spec #63, Part C and D): each is defined in AUDIT.md with its
evidence and cure, and tests/fixtures/engineering/ holds a real case of each. Run: python -m unittest discover -s tests"""
import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = os.path.join(ROOT, "tests", "fixtures", "engineering")

# model-judged categories added to the audit; each needs a definition and a fixture case
ENGINEERING = ("naming-drift", "inconsistent-errors")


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

    def test_each_category_ships_report_only_until_measured(self):
        for name in ENGINEERING:
            with self.subTest(name):
                self.assertTrue(category(name).startswith(" (report-only)"))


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


if __name__ == "__main__":
    unittest.main()
