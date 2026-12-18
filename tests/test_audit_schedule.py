"""The code audit's scheduled run (spec #63, Part D, ticket #83): its instructions keep the tracker as state, one report
issue found by a marker, silence when nothing changed, and no write outside the ledger and that issue. The real run is
accepted by hand (ADR 0027); these tests read what the agent follows. Run: python -m unittest discover -s tests"""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL_DIR = os.path.join(ROOT, "skills", "ai-slop-audit")
MARKER = "<!-- ai-slop-audit: report -->"


def doc(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def scheduled():
    return doc("skills", "ai-slop-audit", "SCHEDULED.md")


def step(name):
    """The numbered step of SCHEDULED.md whose bold name is `name`, up to the next step or heading."""
    body = scheduled().split("**%s.**" % name, 1)[1]
    return re.split(r"\n\d+\. \*\*|\n## |\n\*\*Completion", body, maxsplit=1)[0]


class Dispatch(unittest.TestCase):
    def test_skill_lists_the_scheduled_mode_with_its_file_and_argument(self):
        skill = doc("skills", "ai-slop-audit", "SKILL.md")
        self.assertIn("| `scheduled` | `SCHEDULED.md` |", skill)
        hint = re.search(r'^argument-hint: "(.*)"$', skill, re.M).group(1)
        self.assertIn("scheduled", hint.split(" | "))

    def test_the_report_issue_is_the_only_tracker_write_outside_publish(self):
        skill = doc("skills", "ai-slop-audit", "SKILL.md")
        self.assertIn("the report issue `scheduled` keeps", skill)


class Report(unittest.TestCase):
    def test_one_report_issue_is_found_by_its_marker_before_any_create(self):
        text = scheduled()
        self.assertIn(MARKER, text)
        self.assertIn("exactly one", step("State"))
        self.assertIn(MARKER, step("State"))

    def test_the_tracker_is_reached_through_rest_calls_the_cloud_proxy_lets_through(self):
        text = scheduled()
        self.assertIn("gh api", text)
        self.assertIn("GraphQL", text)

    def test_the_report_body_is_the_state_the_next_run_reads(self):
        text = scheduled()
        self.assertIn("Last run: @<sha>", text)
        self.assertIn("## Open findings outside the batches", text)

    def test_a_run_with_no_code_changes_writes_nothing(self):
        body = step("Unchanged")
        self.assertIn("git diff --quiet <last> HEAD", body)
        self.assertIn("writes nothing", body)

    def test_each_run_adds_only_what_changed(self):
        body = step("Report")
        self.assertIn("one comment", body)
        for part in ("new", "gone"):
            self.assertIn(part, body)

    def test_a_partial_run_keeps_the_last_complete_commit(self):
        self.assertIn("PARTIAL", step("Report"))
        self.assertIn("keeps the previous commit", step("Report"))


class AuditOnly(unittest.TestCase):
    def test_the_run_writes_the_ledger_and_the_report_issue_only(self):
        rule = scheduled().split("## Steps", 1)[0].lower()
        for never in ("code", "commit", "branch", "pull request", "batch issue", "label", "clos"):
            self.assertIn(never, rule)

    def test_questions_go_into_the_report_because_nobody_answers(self):
        self.assertIn("nobody answers", scheduled().split("## Steps", 1)[0].lower())


class Ledger(unittest.TestCase):
    def test_a_fresh_clone_rebuilds_the_ledger_from_the_tracker(self):
        text = scheduled().split("## Ledger from the tracker", 1)[1]
        for status in ("`planned`", "`fixed`", "`rejected:wontfix (#<n>)`"):
            self.assertIn(status, text)
        self.assertIn("scanned@<last>", text)
        self.assertIn("one above the highest", text)

    def test_plan_rebuilds_the_ledger_in_a_fresh_clone(self):
        self.assertIn("SCHEDULED.md, Ledger from the tracker", doc("skills", "ai-slop-audit", "PLAN.md"))

    def test_a_shallow_clone_is_deepened_until_the_last_commit_resolves(self):
        self.assertIn("--unshallow", scheduled())


class LocalRun(unittest.TestCase):
    def test_without_a_tracker_the_report_is_a_local_issue_file(self):
        self.assertIn(".slop-audit/issues/report.md", scheduled())

    def test_the_local_recurring_run_is_a_headless_command_on_a_timer(self):
        local = scheduled().split("## Running it every week", 1)[1]
        self.assertIn('claude -p "/ai-slop-audit scheduled"', local)
        self.assertIn("crontab", local)
        self.assertIn("schtasks", local)
        self.assertIn("`/loop`", local)


class Docs(unittest.TestCase):
    def test_the_adr_records_the_tracker_as_state(self):
        adr = doc("docs", "adr", "0027-scheduled-runs-keep-their-state-on-the-tracker.md")
        self.assertIn("report issue", adr)
        self.assertIn("ADR 0027", scheduled())

    def test_readmes_name_the_scheduled_mode_in_english_and_italian(self):
        for readme in (doc("README.md"), doc("skills", "ai-slop-audit", "README.md")):
            english, italian = readme.split("## Italiano", 1)
            self.assertIn("scheduled", english)
            self.assertIn("scheduled", italian)

    def test_glossary_defines_the_report_issue(self):
        self.assertIn("**Report issue**:", doc("GLOSSARY.md"))



class OwnIssues(unittest.TestCase):
    """Anyone can open an issue that holds a marker. Publish and the scheduled run treat an issue found by its
    marker as their own only when the publishing user wrote it and, for a batch, its marker names the batch's
    findings; any other match is someone else's issue (security review on #83)."""

    def rule(self):
        skill = doc("skills", "ai-slop-audit", "SKILL.md")
        return skill.split("**Own issue.**", 1)[1].split("\n\n", 1)[0]

    def test_skill_defines_an_own_issue_by_author_and_finding_ids(self):
        rule = self.rule()
        self.assertIn("gh api user --jq .login", rule)
        self.assertIn("author", rule)
        self.assertIn("finding IDs", rule)

    def test_publish_reuses_only_an_own_issue(self):
        publish = doc("skills", "ai-slop-audit", "PUBLISH.md")
        step = publish.split("**Publish**", 1)[1].split("\n6. ", 1)[0]
        self.assertIn("own issue", step)

    def test_the_scheduled_run_reads_state_from_own_issues_only(self):
        state = step("State")
        self.assertIn(".user.login", state)
        self.assertIn("own issue", state)
        rebuild = scheduled().split("## Ledger from the tracker", 1)[1].split("\n## ", 1)[0]
        self.assertIn("own issue", rebuild.split("- **Batches.**", 1)[1].split("\n- ", 1)[0])
        self.assertIn("own issue", rebuild.split("- **Map.**", 1)[1].split("\n- ", 1)[0])


if __name__ == "__main__":
    unittest.main()
