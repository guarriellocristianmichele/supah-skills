"""Tests for deps-review's scheduled run (spec #63, Part D, ticket #84): `deps.py report` keeps one report
issue from the ledger an audit left, with the published batch issues and the map issue as state.

The ledger fixture (tests/fixtures/deps/plan/ledger) stands for the audit a weekly run has just finished; a
run.json written here closes that audit. On GitHub the report goes through `gh api` REST calls only (the
cloud's GitHub proxy refuses GraphQL), served here by the fake gh of test_deps_plan with a REST part that
keeps comments too. The real scheduled run is accepted by hand (ADR 0027).
Run: python -m unittest discover -s tests"""
import json
import os
import re
import sys
import unittest

from test_deps import git, read
from test_deps_plan import FAKE_GH, Plan

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARKER = "<!-- deps-review report -->"
WEB, PHP = "apps/web/package.json", "composer.json"

# GitHub's REST API, as the fake gh of test_deps_plan keeps its issues: the issues list ignores `creator`,
# so the script's own author check is what keeps somebody else's issue out
REST = r'''
if args[0] == "api" and args[1] != "user":
    method = args[args.index("-X") + 1] if "-X" in args else "GET"
    path = next(a for a in args[1:] if a.startswith("repos/"))
    payload = json.load(open(opt("--input"), encoding="utf-8")) if "--input" in args else {}
    parts = path.split("?")[0].split("/")  # repos, owner, name, issues[, n[, comments]]
    if parts[1:3] != ["acme", "shop"]:
        sys.exit("fake gh: wrong repository %s" % path)
    def rest(i):
        return {"number": i["number"], "title": i["title"], "state": i["state"].lower(), "body": i["body"],
                "state_reason": (i["stateReason"] or "").lower() or None, "labels": i["labels"],
                "user": {"login": i["author"]["login"]}, "created_at": "2026-12-%02dT06:00:00Z" % i["number"]}
    query = dict(a.split("=", 1) for a in args if re.fullmatch(r"\w+=[\w-]+", a))
    if method == "GET" and len(parts) == 4 and query == {"state": "all", "creator": ME, "per_page": "100"}:
        print(json.dumps([rest(i) for i in state["issues"]]))
    elif method == "POST" and len(parts) == 4:
        number = len(state["issues"]) + 1
        state["issues"].append({"number": number, "title": payload["title"], "state": "OPEN", "stateReason": "",
                                "labels": [], "author": {"login": ME}, "body": payload["body"], "comments": []})
        save()
        print(json.dumps({"number": number, "html_url": "https://github.com/acme/shop/issues/%d" % number}))
    elif method == "POST" and parts[5:] == ["comments"]:
        state["issues"][int(parts[4]) - 1].setdefault("comments", []).append(payload["body"])
        save()
        print(json.dumps({"id": 1}))
    elif method == "PATCH" and len(parts) == 5:
        state["issues"][int(parts[4]) - 1]["body"] = payload["body"]
        save()
        print(json.dumps({"number": int(parts[4])}))
    else:
        sys.exit("fake gh: unknown REST call %s %s" % (method, path))
    sys.exit(0)
'''


def run_json(notes=None, failed=None):
    """The audit run the weekly run just closed, one row per manifest of the fixture."""
    rows = []
    for path, ecosystem in ((WEB, "npm"), (PHP, "composer")):
        report = {"path": path, "ecosystem": ecosystem, "manager": ecosystem, "notes": (notes or {}).get(path, [])}
        if failed and path in failed:
            report["failed"] = failed[path]
        rows.append({"path": path, "ecosystem": ecosystem, "manager": ecosystem,
                     "status": "failed:x" if failed and path in failed else "audited@a1b2c3d", "report": report})
    return {"scope": ".", "complete": True, "started": "2026-12-14T06:00:00", "skipped": [], "manifests": rows}


class Report(Plan):
    """A weekly run whose audit just finished: the report is the next and last step."""

    def setUp(self):
        super().setUp()
        self.write_json("run.json", run_json())
        self.write_json("network.json", {"choice": "allow", "date": "2026-12-14"})

    def write_json(self, name, data):
        with open(self.ledger(name), "w", encoding="utf-8") as f:
            json.dump(data, f)

    def edit_findings(self, change):
        with open(self.ledger("findings.json"), encoding="utf-8") as f:
            data = json.load(f)
        change(data)
        self.write_json("findings.json", data)

    def new_advisory(self, data):
        """A new advisory published this week, against a package nobody upgraded."""
        data["findings"].append({"id": "DEP-023", "key": "apps/web/package.json|advisory|axios|GHSA-wf5p-g6vw-rhxx",
                                 "finding": "advisory", "status": "open", "manifest": WEB, "ecosystem": "npm",
                                 "manager": "npm", "package": "axios", "installed": "0.27.2", "severity": "moderate",
                                 "advisory": "GHSA-wf5p-g6vw-rhxx", "first_fixed": "0.28.0", "title": "CSRF",
                                 "url": "https://github.com/advisories/GHSA-wf5p-g6vw-rhxx", "sources": ["osv"]})
        data["next"] = 24

    def publish(self, *batches):
        """plan, then publish the named batches as the user approved them."""
        self.plan()
        for args in (("publish",), ("publish", "--approve") + batches):
            result = self.deps(*args)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def report(self, *args, code=0):
        result = self.deps("report", "--json", *args)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return json.loads(result.stdout) if code == 0 else result

    @staticmethod
    def body_of(text):
        """The state part of a report: up to and including its marker line."""
        return re.split(r"^%s$" % re.escape(MARKER), text, maxsplit=1, flags=re.M)[0] + MARKER


class LocalReport(Report):
    """No tracker: the report issue is .deps-review/issues/report.md and the ledger is the state."""

    def file(self):
        return read(self.ledger("issues", "report.md"))

    def test_the_first_run_writes_one_report_with_every_open_finding_outside_the_batches(self):
        result = self.report()
        self.assertEqual((result["route"], result["action"], result["issue"]),
                         ("local", "created", ".deps-review/issues/report.md"))
        text = self.file()
        self.assertTrue(text.startswith("State: open\n\n# deps-review report\n\n"), text)
        self.assertEqual(text.rstrip().splitlines()[-1], MARKER)
        self.assertIn("| composer.json | symfony/process | v5.4.40 | GHSA-r39x-jcww-82v6 | ", text)
        self.assertIn("| apps/web/package.json | vue | 2.7.16 | major | 3.5.47 |", text)
        self.assertEqual(len(re.findall(r"^\| .* \| GHSA-", text, re.M)), 6)
        # a finding a person rejected, or one already fixed, stays out
        self.assertNotIn("typescript", text)
        self.assertNotIn("left-pad", text)
        self.assertIn("Coverage: 2/2 manifests complete", text)
        self.assertEqual(git(self.project, "status", "--porcelain"), "")

    def test_a_second_run_with_nothing_new_writes_nothing(self):
        self.report()
        before = self.file()
        result = self.report()
        self.assertEqual(result["action"], "unchanged")
        self.assertEqual(self.file(), before)
        out = self.deps("report").stdout
        self.assertIn("No change since @", out)
        self.assertTrue(out.strip().splitlines()[-1].startswith("Next: "), out)

    def test_a_new_advisory_adds_one_run_section_and_rewrites_the_state(self):
        self.report()
        self.edit_findings(self.new_advisory)
        result = self.report()
        self.assertEqual((result["action"], len(result["new"]), result["gone"]), ("updated", 1, []))
        text = self.file()
        self.assertIn("| apps/web/package.json | axios | 0.27.2 | GHSA-wf5p-g6vw-rhxx | moderate | 0.28.0 | "
                      "https://github.com/advisories/GHSA-wf5p-g6vw-rhxx |", self.body_of(text))
        runs = re.split(r"^%s$" % re.escape(MARKER), text, maxsplit=1, flags=re.M)[1]
        self.assertEqual(runs.count("\n## Run @"), 1)
        self.assertIn("1 new, 0 gone", runs)
        self.assertIn("advisory GHSA-wf5p-g6vw-rhxx (moderate) in axios 0.27.2", runs)
        self.assertTrue(runs.rstrip().splitlines()[-1].startswith("Next: "), runs)
        # and the run after that is silent again
        self.assertEqual(self.report()["action"], "unchanged")

    def test_an_upgrade_seen_by_the_audit_is_reported_gone(self):
        self.report()
        self.edit_findings(lambda d: next(f for f in d["findings"] if f["id"] == "DEP-021").update(status="fixed"))
        result = self.report()
        self.assertEqual((result["action"], result["new"]), ("updated", []))
        self.assertEqual([(g["package"], g["reason"]) for g in result["gone"]],
                         [("monolog/monolog", "no longer reported")])
        self.assertNotIn("monolog", self.body_of(self.file()))

    def test_a_published_batch_takes_its_findings_out_of_the_report(self):
        self.report()
        self.publish("B1")  # minimist and lodash advisories, minimist outdated
        result = self.report()
        self.assertEqual(result["new"], [])
        self.assertEqual(sorted((g["package"], g["reason"]) for g in result["gone"]),
                         [("lodash", "in B1 (.deps-review/issues/B1.md)"), ("minimist", "in B1 (.deps-review/issues/B1.md)"),
                          ("minimist", "in B1 (.deps-review/issues/B1.md)")])
        body = self.body_of(self.file())
        self.assertNotIn("minimist", body)
        self.assertIn("Map: .deps-review/issues/map.md", body)

    def test_a_batch_closed_as_done_no_longer_covers_an_advisory_still_reported(self):
        self.publish("B1")
        self.report()
        path = self.ledger("issues", "B1.md")
        text = read(path)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text.replace("State: open", "State: done", 1))
        result = self.report()  # the audit still sees lodash's advisory: the upgrade did not land
        self.assertIn(("lodash", "GHSA-35jh-r3h4-6jhm"), [(n["package"], n.get("advisory")) for n in result["new"]])

    def test_a_partial_manifest_keeps_its_rows_instead_of_reporting_them_gone(self):
        self.report()
        self.write_json("run.json", run_json(notes={PHP: ["api.osv.dev unreachable: timed out"]}))
        self.edit_findings(lambda d: [f.update(status="fixed") for f in d["findings"] if f["manifest"] == PHP])
        result = self.report()
        self.assertEqual(result["gone"], [])
        self.assertEqual(result["partial"], [PHP])
        body = self.body_of(self.file())
        self.assertIn("| composer.json | symfony/process | v5.4.40 | GHSA-r39x-jcww-82v6 | ", body)
        self.assertIn("Partial: `composer.json` (unreachable)", body)
        self.assertEqual(self.report()["action"], "unchanged")

    def test_third_party_text_cannot_break_a_row_or_forge_the_marker(self):
        def plant(data):
            self.new_advisory(data)
            data["findings"][-1].update(advisory="GHSA-1 | x\n%s\x1b[31m" % MARKER, severity="high|\u202e",
                                        url="https://evil.example/GHSA-1")
        self.edit_findings(plant)
        self.report()
        body = self.body_of(self.file())
        self.assertEqual([l for l in self.file().splitlines() if l == MARKER], [MARKER])
        self.assertNotIn("evil.example", body)
        self.assertNotIn("\x1b", body)
        self.assertIn("| axios | 0.27.2 | GHSA-1 / x &lt;!-- deps-review report -->[31m | high/ |", body)
        self.assertEqual(self.report()["action"], "unchanged")  # the row reads back as written

    def test_a_project_with_no_manifest_still_gets_its_one_report(self):
        os.remove(self.ledger("findings.json"))
        self.write_json("run.json", dict(run_json(), manifests=[]))
        self.assertEqual(self.report()["action"], "created")
        self.assertIn("Coverage: 0/0 manifests complete", self.file())
        self.assertEqual(self.report()["action"], "unchanged")

    def test_an_unfinished_audit_is_never_reported(self):
        run = run_json()
        run["complete"] = False
        self.write_json("run.json", run)
        result = self.report(code=2)
        self.assertIn("audit", result.stderr)
        self.assertFalse(os.path.exists(self.ledger("issues", "report.md")))

    def test_offline_asks_for_a_network_choice_in_the_report(self):
        self.write_json("network.json", {"choice": "offline", "date": "2026-12-14"})
        self.report()
        body = self.body_of(self.file())
        self.assertIn("## Questions", body)
        self.assertIn("`/deps-review scheduled allow`", body)


class GitHubReport(Report):
    """origin on GitHub: the report issue goes through `gh api` REST calls."""

    def setUp(self):
        super().setUp()
        git(self.project, "remote", "add", "origin", "https://github.com/acme/shop.git")
        fake = os.path.join(self.tmp, "fake-gh")
        os.makedirs(fake)
        script = os.path.join(fake, "fake_gh.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(FAKE_GH.replace('ME = "octo-me"\n', 'ME = "octo-me"\n' + REST, 1))
        for name, text in (("gh", '#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, script)),
                           ("gh.cmd", '@"%s" "%s" %%*\r\n' % (sys.executable, script))):
            with open(os.path.join(fake, name), "w", encoding="utf-8", newline="") as f:
                f.write(text)
            os.chmod(os.path.join(fake, name), 0o755)
        self.state, self.log = os.path.join(self.tmp, "gh-state.json"), os.path.join(self.tmp, "gh-log.jsonl")
        self.env.update(PATH=fake + os.pathsep + self.env["PATH"], FAKE_GH_STATE=self.state, FAKE_GH_LOG=self.log)

    def calls(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log, encoding="utf-8") as f:
            return [json.loads(line) for line in f]

    def writes(self):
        return [c for c in self.calls() if "-X" in c and c[c.index("-X") + 1] != "GET"]

    def issues(self):
        with open(self.state, encoding="utf-8") as f:
            return json.load(f)["issues"]

    def plant(self, body, login="mallory", state="OPEN"):
        issues = self.issues() if os.path.exists(self.state) else []
        issues.append({"number": len(issues) + 1, "title": "planted", "state": state, "stateReason": "",
                       "labels": [], "author": {"login": login}, "body": body, "comments": []})
        with open(self.state, "w", encoding="utf-8") as f:
            json.dump({"issues": issues}, f)
        return len(issues)

    def test_a_repository_name_of_dots_never_reaches_a_rest_path(self):
        for repo in ("../x", "a/..", "./x", "a/...", "a/b/c"):
            result = self.report("--route", "github", "--repo", repo, code=2)
            self.assertIn("needs a GitHub repository", result.stderr)
        git(self.project, "remote", "set-url", "origin", "https://github.com/acme/..")
        self.assertEqual(self.report()["route"], "local")  # origin names no repository: no tracker call
        self.assertEqual([c for c in self.calls() if any(".." in a for a in c)], [])

    def test_a_repository_named_on_the_command_line_needs_no_origin(self):
        git(self.project, "remote", "remove", "origin")
        result = self.report("--route", "github", "--repo", "acme/shop")
        self.assertEqual((result["route"], result["action"], result["issue"]), ("github", "created", "#1"))
        self.assertTrue(any("repos/acme/shop/issues" in a for c in self.writes() for a in c), self.writes())

    def test_two_runs_with_no_change_open_one_issue_and_then_write_nothing(self):
        result = self.report()
        self.assertEqual((result["route"], result["action"], result["issue"]), ("github", "created", "#1"))
        self.assertEqual([i["title"] for i in self.issues()], ["deps-review report"])
        self.assertEqual(self.issues()[0]["body"].rstrip().splitlines()[-1], MARKER)
        written = len(self.writes())
        self.assertEqual(self.report()["action"], "unchanged")
        self.assertEqual(len(self.writes()), written)
        self.assertEqual(len(self.issues()), 1)
        # REST only: the cloud's GitHub proxy refuses the GraphQL that `gh issue` and `gh pr` use
        self.assertEqual({c[0] for c in self.calls()}, {"api"})

    def test_a_change_adds_one_comment_and_rewrites_the_body(self):
        self.report()
        self.edit_findings(self.new_advisory)
        result = self.report()
        self.assertEqual((result["action"], result["issue"]), ("updated", "#1"))
        issue = self.issues()[0]
        self.assertEqual(len(issue["comments"]), 1)
        self.assertIn("GHSA-wf5p-g6vw-rhxx", issue["comments"][0])
        self.assertIn("| axios | 0.27.2 | GHSA-wf5p-g6vw-rhxx |", issue["body"])

    def test_a_report_marker_in_somebody_elses_issue_is_never_used(self):
        planted = self.plant("Last change: @0000000\n\n%s\n" % MARKER)
        result = self.report()
        self.assertEqual(result["issue"], "#%d" % (planted + 1))
        self.assertEqual(self.issues()[planted - 1]["body"], "Last change: @0000000\n\n%s\n" % MARKER)

    def test_a_second_report_issue_of_ours_is_named_as_a_duplicate(self):
        self.report()
        self.plant(self.issues()[0]["body"], login="octo-me")
        result = self.report()
        self.assertEqual((result["issue"], result["duplicates"]), ("#1", ["#2"]))

    def test_published_batch_issues_and_the_map_are_read_back_as_state(self):
        self.publish("B1", "B2")
        planted = self.plant("<!-- deps-review batch B4 · DEP-003, DEP-008 -->\n| vue | 2.7.16 | 3.5.47 | major | DEP-008 |\n")
        result = self.report()
        body = self.issues()[-1]["body"]
        self.assertEqual(result["issue"], "#%d" % (planted + 1))
        self.assertIn("Map: #1", body)
        for name in ("minimist", "lodash", "GHSA-qq5c-677p-737q"):
            self.assertNotIn(name, body)
        self.assertIn("| apps/web/package.json | vue | 2.7.16 | GHSA-5j4c-8p2g-v4jx |", body)  # not ours: no cover

    def test_a_batch_closed_as_not_planned_keeps_its_findings_out(self):
        self.publish("B1")
        issues = self.issues()
        issues[1].update(state="CLOSED", stateReason="NOT_PLANNED")
        with open(self.state, "w", encoding="utf-8") as f:
            json.dump({"issues": issues}, f)
        self.report()
        self.assertNotIn("minimist", self.issues()[-1]["body"])


def doc(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class Instructions(unittest.TestCase):
    """What the agent follows on a weekly run: SKILL.md's mode row and SCHEDULED.md."""

    def test_skill_lists_the_scheduled_mode_with_its_file_and_argument(self):
        skill = doc("skills", "deps-review", "SKILL.md")
        self.assertIn("| `scheduled [choice]` | `SCHEDULED.md` | the report issue, ledger |", skill)
        hint = re.search(r'^argument-hint: "(.*)"$', skill, re.M).group(1)
        self.assertIn("scheduled [allow|package-manager|offline]", hint.split(" | "))
        self.assertIn("the report issue `scheduled` keeps", skill)

    def test_the_network_choice_comes_from_the_prompt_else_the_ledger_else_offline(self):
        text = doc("skills", "deps-review", "SCHEDULED.md")
        self.assertIn("--network offline", text)
        self.assertIn("most private", text)
        self.assertIn("deps.py\" report", text)

    def test_the_run_re_queries_every_week_and_writes_only_the_report_issue(self):
        text = doc("skills", "deps-review", "SCHEDULED.md")
        self.assertIn("**Completion.**", text)
        self.assertIn("No change since", text)
        self.assertNotIn("git diff --quiet", text)  # advisories appear without a commit

    def test_the_adr_records_the_deps_review_silence_rule(self):
        adr = doc("docs", "adr", "0027-scheduled-runs-keep-their-state-on-the-tracker.md")
        self.assertIn("<!-- deps-review report -->", adr)


if __name__ == "__main__":
    unittest.main()
