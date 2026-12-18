"""The code audit's infrastructure categories (spec #63, Part D): infra files are inventory rows of their own,
judged by dead-config, duplicate-config and unpinned-input, and tests/fixtures/engineering/infrastructure/
holds one repository with a case of each. Run: python -m unittest discover -s tests"""
import os
import re
import unittest

from test_audit_categories import CASES, cases, category, doc, line_at, step

INFRASTRUCTURE = ("dead-config", "duplicate-config", "unpinned-input")
AUDIT = ("skills", "ai-slop-audit", "AUDIT.md")


def repository_files(case):
    """Every file of the case's repository, as (relative path, text)."""
    top = os.path.join(CASES, case["dir"])
    for folder, _, names in os.walk(top):
        for name in names:
            path = os.path.join(folder, name)
            with open(path, encoding="utf-8") as f:
                yield os.path.relpath(path, top).replace(os.sep, "/"), f.read()


class Definitions(unittest.TestCase):
    def test_each_category_names_its_evidence_and_its_cure(self):
        for name in INFRASTRUCTURE:
            with self.subTest(name):
                body = category(name)
                self.assertIn("Evidence:", body)
                self.assertIn("Cure:", body)

    def test_dead_and_duplicate_config_are_planned_and_unpinned_input_is_report_only(self):
        # story 80: infrastructure findings go through the same plan and fix flow as code findings
        for name in INFRASTRUCTURE:
            with self.subTest(name):
                self.assertEqual(category(name).startswith(" (report-only)"), name == "unpinned-input")

    def test_dead_config_covers_env_variables_docker_stages_and_ci_jobs(self):
        body = category("dead-config")
        for subject in ("env variable", "`COPY --from`", "`--target`", "`needs:`"):
            self.assertIn(subject, body)
        self.assertIn("the declaration and the search over every reach path", body)

    def test_duplicate_config_names_the_place_that_would_hold_the_steps_once(self):
        body = category("duplicate-config")
        self.assertIn("both locations and the shared span", body)
        for holder in ("reusable workflow", "anchor", "shared stage"):
            self.assertIn(holder, body)

    def test_unpinned_input_is_never_planned_whatever_its_precision(self):
        body = category("unpinned-input")
        self.assertIn("branch", body)
        self.assertIn("`latest`", body)
        self.assertIn("never batches it", body)
        self.assertIn("whatever its measured precision", body)


class Workflow(unittest.TestCase):
    def test_the_inventory_gives_infrastructure_files_rows_of_their_own_kind(self):
        inventory = step(doc(*AUDIT), 1, "Inventory")
        for row in ("`infra:ci`", "`infra:docker`", "`infra:compose`", "`infra:env`"):
            self.assertIn(row, inventory)
        for name in INFRASTRUCTURE:
            self.assertIn("`%s`" % name, inventory)

    def test_live_accounts_and_terraform_state_stay_unread(self):
        inventory = step(doc(*AUDIT), 1, "Inventory")
        for unread in ("Terraform state", "cloud resources", "live accounts"):
            self.assertIn(unread, inventory)
        self.assertIn("never enters a finding", inventory)

    def test_plan_protects_an_infrastructure_batch_with_the_commands_that_read_its_files(self):
        checks = step(doc("skills", "ai-slop-audit", "PLAN.md"), 3, "Checks")
        for command in ("`docker compose config`", "`docker build --target <stage>`", "`actionlint`"):
            self.assertIn(command, checks)

    def test_falsify_names_the_reason_that_would_make_an_infrastructure_finding_wrong(self):
        falsify = step(doc(*AUDIT), 5, "Falsify")
        for name in INFRASTRUCTURE:
            self.assertIn("`%s`" % name, falsify)


class Fixture(unittest.TestCase):
    def test_one_repository_holds_a_case_of_each_category(self):
        dirs = {c["dir"] for name in INFRASTRUCTURE for c in cases(name)}
        self.assertEqual(dirs, {"infrastructure"})
        self.assertEqual({c["kind"] for c in cases("dead-config")}, {"env variable", "docker stage"})

    def test_a_dead_name_is_read_nowhere_but_its_declaration(self):
        for c in cases("dead-config"):
            (declaration,) = c["instances"]
            word = re.compile(r"(?<![\w-])%s(?![\w-])" % re.escape(c["name"]))
            with self.subTest(c["name"]):
                hits = [(path, n) for path, text in repository_files(c)
                        for n, line in enumerate(text.splitlines(), 1) if word.search(line)]
                self.assertEqual(hits, [(declaration["file"], declaration["line"])])

    def test_the_live_stages_are_reached_and_the_dead_one_is_not(self):
        (c,) = [c for c in cases("dead-config") if c["kind"] == "docker stage"]
        dockerfile = dict(repository_files(c))["Dockerfile"]
        stages = re.findall(r"^FROM \S+ AS (\S+)$", dockerfile, re.M)
        self.assertIn(c["name"], stages)
        everything = "\n".join(text for _, text in repository_files(c))
        for stage in stages[:-1]:
            reached = re.search(r"--from=%s\b|--target[ =]%s\b|target: %s\b|^FROM %s\b" % ((stage,) * 4), everything, re.M)
            with self.subTest(stage):
                self.assertEqual(reached is None, stage == c["name"])

    def test_a_copied_job_shares_its_span_in_both_workflows(self):
        (c,) = cases("duplicate-config")
        first, second = c["instances"]
        self.assertNotEqual(first["file"], second["file"])
        span = lambda i: [line_at(c, dict(i, line=i["line"] + k)) for k in range(c["span"])]
        self.assertEqual(span(first), span(second))
        self.assertGreaterEqual(c["span"], 5)

    def test_the_unpinned_action_is_used_by_a_branch(self):
        (c,) = cases("unpinned-input")
        for i in c["instances"]:
            self.assertTrue(line_at(c, i).strip().endswith("@" + i["ref"]))
            self.assertIn(i["ref"], ("main", "master"))


if __name__ == "__main__":
    unittest.main()
