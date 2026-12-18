"""The code audit's scheduled run (spec #63, Part D, ticket #83): its instructions keep the tracker as state, one report
issue found by a marker, silence when nothing changed, and no write outside the ledger and that issue. The real run is
accepted by hand (ADR 0027); these tests read what the agent follows. Run: python -m unittest discover -s tests"""
import os
import re
import subprocess
import sys
import tempfile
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

    def test_only_a_complete_run_with_no_code_change_writes_nothing(self):
        body = step("Decide")
        self.assertIn("schedule.py\" decide --body", body)
        stop = body.split("- `stop`:", 1)[1].split("\n", 1)[0]
        self.assertIn("`COMPLETE`", stop)
        self.assertIn("git diff --quiet <last> HEAD", stop)
        self.assertIn("writes nothing", stop)
        self.assertIn("the only decision that ends the run", stop)

    def test_each_run_adds_only_what_changed(self):
        body = step("Report")
        self.assertIn("one comment", body)
        for part in ("new", "gone"):
            self.assertIn(part, body)

    def test_a_partial_run_names_head_the_budget_and_what_is_left(self):
        report = step("Report")
        self.assertIn("`Last run` names HEAD", report)
        for part in ("PARTIAL: k/N modules", "the budget that stopped it", "`Left:` line"):
            self.assertIn(part, report)
        self.assertIn("Left: <row>; <row> (<category>, <category>); cross-module pass", scheduled())

    def test_a_complete_run_covers_every_category_over_every_owed_row(self):
        coverage = scheduled().split("**Coverage.**", 1)[1].split("\n\n", 1)[0]
        for part in ("every category in AUDIT.md", "every row", "cross-module pass", "since the last complete run",
                     "budget"):
            self.assertIn(part, coverage)
        self.assertIn("`orchestrate` past three", step("Audit"))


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


class BodyFiles(unittest.TestCase):
    """Report text quotes code and issues: a body reaches gh only as a file, never through a shell string, where
    its backtick spans would run (the cloud run of 2026-12-18 ran `release.py --sync` from a finding that way)."""

    def test_every_body_goes_to_gh_as_a_file(self):
        for name in ("SCHEDULED.md", "PUBLISH.md"):
            text = doc("skills", "ai-slop-audit", name)
            with self.subTest(name):
                self.assertIn("<<'EOF'", text)
                self.assertEqual(re.findall(r"body=(?!@)", text), [])
                # schedule.py decide --body takes a file too
                self.assertEqual(re.findall(r"(?<!decide )--body(?!-file)", text), [])


    def test_every_pull_request_body_goes_to_gh_as_a_file(self):
        for path in (("ai-slop-audit", "FIX.md"), ("ai-slop-design", "SWEEP.md"), ("deps-review", "UPGRADE.md")):
            text = doc("skills", *path)
            with self.subTest(path[1]):
                self.assertNotIn("`gh pr create`", text)
                self.assertIn("gh pr create --body-file", text)

SCHEDULE = os.path.join(SKILL_DIR, "scripts", "schedule.py")


class Decide(unittest.TestCase):
    """`schedule.py decide` reads the report body's `Last run` line and the repository, and says whether the run
    stops, resumes a PARTIAL audit or audits the change. Report issue #87: a PARTIAL first run at HEAD was taken for
    an unchanged one, and the second run stopped with the audit unfinished."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        self.git("init", "-q")
        self.commit("a.py", "x = 1\n")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
                               *args], cwd=self.repo, capture_output=True, text=True, check=True).stdout.strip()

    def commit(self, name, text):
        with open(os.path.join(self.repo, name), "w", encoding="utf-8") as f:
            f.write(text)
        self.git("add", name)
        self.git("commit", "-q", "-m", name)
        return self.git("rev-parse", "HEAD")

    def decide(self, body):
        path = os.path.join(self.repo, "body.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write(body)
        run = subprocess.run([sys.executable, SCHEDULE, "decide", "--body", path], cwd=self.repo,
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        return run.stdout.strip()

    def test_a_partial_run_at_head_resumes_instead_of_stopping(self):
        head = self.git("rev-parse", "HEAD")
        out = self.decide("Last run: @%s · 2026-12-18 · PARTIAL: scanner pass over 81 Python files; no "
                          "cross-module review yet\n\n<!-- ai-slop-audit: report -->\n" % head)
        self.assertTrue(out.startswith("resume @%s" % head), out)

    def test_only_a_complete_run_at_head_stops(self):
        head = self.git("rev-parse", "HEAD")
        out = self.decide("Last run: @%s · 2026-12-18 · COMPLETE: 4/4 modules\n" % head)
        self.assertEqual(out, "stop @%s: No change since @%s" % (head, head))

    def test_a_complete_count_short_of_its_total_resumes(self):
        head = self.git("rev-parse", "HEAD")
        out = self.decide("Last run: @%s · 2026-12-18 · COMPLETE: 3/4 modules\n" % head)
        self.assertTrue(out.startswith("resume @%s" % head), out)

    def test_a_complete_run_before_a_code_change_audits_the_change(self):
        last = self.git("rev-parse", "HEAD")
        self.commit("b.py", "y = 2\n")
        out = self.decide("Last run: @%s · 2026-12-18 · COMPLETE: 4/4 modules\n" % last)
        self.assertTrue(out.startswith("audit @%s" % last), out)

    def test_a_partial_run_names_what_its_left_line_holds(self):
        last = self.git("rev-parse", "HEAD")
        self.commit("b.py", "y = 2\n")
        out = self.decide("Last run: @%s · 2026-12-18 · PARTIAL: 1/3 modules · stopped by: turn budget\n"
                          "Left: src/api; src/db (tautological-test); cross-module pass\n" % last)
        self.assertEqual(out, "resume @%s: left src/api; src/db (tautological-test); cross-module pass; "
                              "code changed since" % last)

    def test_a_body_without_a_last_run_line_is_a_first_run(self):
        self.assertTrue(self.decide("no state here\n<!-- ai-slop-audit: report -->\n").startswith("first"))

    def test_a_last_commit_a_full_clone_lacks_was_rewritten_away(self):
        out = self.decide("Last run: @%s · 2026-12-18 · COMPLETE: 4/4 modules\n" % ("ab" * 20))
        self.assertTrue(out.startswith("rewritten @"), out)

    def test_a_last_commit_a_shallow_clone_lacks_asks_to_deepen_first(self):
        last = self.git("rev-parse", "HEAD")
        self.commit("b.py", "y = 2\n")
        clone = os.path.join(self.repo, "shallow")
        subprocess.run(["git", "clone", "-q", "--depth", "1", "file://" + self.repo.replace("\\", "/"), clone],
                       capture_output=True, check=True)
        self.repo = clone
        out = self.decide("Last run: @%s · 2026-12-18 · COMPLETE: 4/4 modules\n" % last)
        self.assertTrue(out.startswith("unresolved @%s" % last), out)


if __name__ == "__main__":
    unittest.main()
