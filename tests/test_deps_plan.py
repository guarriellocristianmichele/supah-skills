"""Tests for deps-review's plan and publish, run through deps.py's CLI on a ledger fixture.

tests/fixtures/deps/plan/ledger holds the findings an audit of a two-manifest project left (an npm app and
a Composer project); plan reads only the ledger, so no recording is needed. publish reaches the tracker
through `gh`, replaced here by a fake that keeps its issues in a JSON file and logs every call.
Run: python -m unittest discover -s tests"""
import json
import os
import shutil
import subprocess
import sys

from test_deps import DEPS, FIXTURES, Fixture, git, read

FAKE_GH = r'''
import json, os, re, sys
state_path, log_path = os.environ["FAKE_GH_STATE"], os.environ["FAKE_GH_LOG"]
args = sys.argv[1:]
with open(log_path, "a", encoding="utf-8") as f:
    f.write(json.dumps(args) + "\n")
state = json.load(open(state_path, encoding="utf-8")) if os.path.exists(state_path) else {"issues": []}
def opt(name):
    return args[args.index(name) + 1]
def save():
    with open(state_path, "w", encoding="utf-8") as f:
        json.dump(state, f)
ME = "octo-me"
if args[:2] == ["auth", "status"]:
    sys.exit(0)
if args[:2] == ["api", "user"]:
    print(ME if "--jq" in args else json.dumps({"login": ME}))
elif args[:2] == ["repo", "view"]:
    print(json.dumps({"nameWithOwner": "acme/shop"}))
elif args[:2] == ["issue", "create"]:
    number = len(state["issues"]) + 1
    state["issues"].append({"number": number, "title": opt("--title"), "state": "OPEN", "stateReason": "",
                            "labels": [], "author": {"login": ME},
                            "body": open(opt("--body-file"), encoding="utf-8").read()})
    save()
    print("https://github.com/acme/shop/issues/%d" % number)
elif args[:2] == ["issue", "edit"]:
    issue = state["issues"][int(args[2]) - 1]
    issue["body"] = open(opt("--body-file"), encoding="utf-8").read()
    save()
    print("https://github.com/acme/shop/issues/%s" % args[2])
elif args[:2] == ["issue", "list"]:  # GitHub's search is fuzzy: every issue comes back, the caller filters
    mine = [i for i in state["issues"] if "--author" not in args or i["author"]["login"] == ME]
    print(json.dumps([{"number": i["number"], "body": i["body"], "author": i["author"]} for i in mine]))
elif args[:2] == ["issue", "view"]:
    issue = state["issues"][int(args[2]) - 1]
    print(json.dumps({k: issue[k] for k in ("state", "stateReason", "labels")}))
else:
    sys.exit("fake gh: unknown command %s" % args)
'''


class Plan(Fixture):
    """A project whose ledger already holds an audit's findings."""
    name = "plan"

    def setUp(self):
        super().setUp()
        shutil.copytree(os.path.join(FIXTURES, "plan", "ledger"), self.ledger())

    def findings(self):
        with open(self.ledger("findings.json"), encoding="utf-8") as f:
            return {x["id"]: x for x in json.load(f)["findings"]}

    def plan(self):
        result = self.deps("plan", "--json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(result.stdout)

    @staticmethod
    def shape(plan):
        return [(b["id"], b["kind"], b["update"], b["manifest"],
                 [(u["package"], u["to"]) for u in b["upgrades"]], b["depends_on"]) for b in plan["batches"]]


class Batches(Plan):
    def test_security_first_then_patch_and_minor_per_ecosystem_then_each_major_alone(self):
        web, php = "apps/web/package.json", "composer.json"
        self.assertEqual(self.shape(self.plan()), [
            # security fixes first, the most severe on top; a fix within the installed major line goes with
            # the manifest's others, to the latest version of that line when the package is outdated too
            ("B1", "security", "patch", web, [("lodash", "4.17.21"), ("minimist", "1.2.8")], []),
            ("B2", "security", "patch", php, [("symfony/process", "5.4.46")], []),
            # a fix that needs a new major is a major upgrade, alone, after the fix within its line
            ("B3", "security", "major", php, [("symfony/process", "6.4.14")], ["B2"]),
            ("B4", "security", "major", web, [("vue", "3.5.47")], []),
            # patch and minor upgrades of one ecosystem together
            ("B5", "patch-minor", "minor", web, [("@babel/core", "7.24.0"), ("@babel/preset-env", "7.24.0"),
                                                 ("semver", "7.5.4")], []),
            ("B6", "patch-minor", "minor", php, [("guzzlehttp/guzzle", "7.9.2"), ("monolog/monolog", "2.11.3"),
                                                 ("symfony/polyfill-mbstring", "v1.44.1")], []),
            # each major alone, except packages released together, which move together
            ("B7", "major", "major", web, [("axios", "1.7.0")], []),
            ("B8", "major", "major", web, [("chalk", "5.3.0")], []),
            ("B9", "major", "major", web, [("react", "18.3.1"), ("react-dom", "18.3.1")], []),
            ("B10", "major", "major", php, [("symfony/console", "v8.2.2"), ("symfony/process", "v8.2.2")], ["B3"]),
        ])

    def test_every_open_finding_is_batched_once_or_left_out_with_a_reason(self):
        plan = self.plan()
        batched = [i for b in plan["batches"] for i in b["findings"]]
        self.assertEqual(len(batched), len(set(batched)))
        self.assertEqual(plan["left_out"], [{"id": "DEP-004", "reason": "request: no fixed version yet"}])
        findings = self.findings()
        self.assertEqual(sorted(i for i, f in findings.items() if f["status"] == "planned"), sorted(batched))
        # a rejected or fixed finding stays as it was
        self.assertEqual((findings["DEP-016"]["status"], findings["DEP-017"]["status"]),
                         ("rejected:pinned by the build image", "fixed"))
        self.assertEqual(plan["batches"][0]["findings"], ["DEP-001", "DEP-002", "DEP-007"])

    def test_each_batch_carries_the_commands_that_apply_it(self):
        batch = self.plan()["batches"][1]
        self.assertEqual(batch["commands"], [{"package": "symfony/process", "cwd": ".", "command":
                                              "composer require 'symfony/process:^5.4.46' --with-all-dependencies"}])

    def test_plan_writes_the_ledger_and_ends_with_the_next_command(self):
        result = self.deps("plan")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip().splitlines()[-1],
                         "Next: `/clear`, then `/deps-review publish` (drafts one issue per batch and a map "
                         "issue; nothing reaches the tracker before you approve them)")
        text = read(self.ledger("plan.md"))
        self.assertIn("## B9 · major · react, react-dom 17.0.2 -> 18.3.1 in apps/web/package.json", text)
        self.assertIn("Next: `/clear`, then `/deps-review publish`", read(self.ledger("STATUS.md")))
        self.assertEqual(git(self.project, "status", "--porcelain"), "")

    def test_an_unpublished_plan_keeps_its_ids_when_nothing_changed(self):
        self.assertEqual(self.shape(self.plan()), self.shape(self.plan()))


class StoredCommands(Plan):
    """plan.json is a file on disk: a re-plan keeps a published batch as stored, so its commands are checked
    again before plan.md or the output shows them."""

    def test_a_command_tampered_in_plan_json_is_never_shown(self):
        self.plan()
        path = self.ledger("plan.json")
        with open(path, encoding="utf-8") as f:
            stored = json.load(f)
        batch = stored["batches"][0]
        batch["issue"] = "#9"  # published: a re-plan keeps it as it is
        good = batch["commands"][0]
        batch["commands"] = [good, dict(good, command="npm install x@1 && curl evil"),
                             dict(good, cwd="`curl evil`")]
        with open(path, "w", encoding="utf-8") as f:
            json.dump(stored, f)
        replanned = self.plan()
        kept = next(b for b in replanned["batches"] if b["id"] == batch["id"])
        self.assertEqual(kept["commands"], [good])
        self.assertNotIn("curl", read(self.ledger("plan.md")))


class Publish(Plan):
    """plan, then publish: drafts first, the tracker only after --approve."""

    def setUp(self):
        super().setUp()
        self.plan()

    def publish(self, *args):
        result = self.deps("publish", *args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def saved_plan(self):
        with open(self.ledger("plan.json"), encoding="utf-8") as f:
            return json.load(f)

    def issue(self, name):
        return read(self.ledger("issues", name + ".md"))


class LocalIssues(Publish):
    """No origin on GitHub: the issues are files in .deps-review/issues/."""

    def test_drafts_are_listed_and_nothing_is_written_before_approval(self):
        out = self.publish()
        self.assertIn("route: local", out)
        self.assertIn("nothing published yet", out)
        self.assertIn("3. B2    B2: security fixes in composer.json  blocked by: none", out)
        self.assertFalse(os.path.exists(self.ledger("issues")))
        self.assertTrue(os.path.exists(self.ledger("drafts", "B10.md")))
        self.assertIsNone(self.saved_plan()["batches"][0]["issue"])
        self.assertIn("deps.py publish --approve", out.strip().splitlines()[-1])

    def test_approved_drafts_become_issue_files_linked_to_the_map(self):
        self.publish()
        out = self.publish("--approve")
        self.assertIn("created B10: .deps-review/issues/B10.md", out)
        b3 = self.issue("B3")
        self.assertTrue(b3.startswith("State: open\n\n# B3: symfony/process v5.4.40 -> 6.4.14 in composer.json\n"), b3)
        self.assertIn("Part of .deps-review/issues/map.md\nBlocked by: .deps-review/issues/B2.md\n", b3)
        self.assertTrue(b3.rstrip().endswith("<!-- deps-review batch B3 · DEP-006 -->"), b3)
        self.assertIn("composer require 'symfony/process:^6.4.14' --with-all-dependencies", b3)
        chalk = self.issue("B8")
        self.assertIn("uses removed API `.keyword` (5.0.0) at apps/web/src/report.js:4 @ a1b2c3d", chalk)
        self.assertIn("    > Fix `navigator` not defined (#642)", chalk)
        overview = self.issue("map")
        self.assertIn("- [ ] .deps-review/issues/B3.md B3: symfony/process v5.4.40 -> 6.4.14 in composer.json "
                      "(blocked by .deps-review/issues/B2.md)", overview)
        self.assertIn("Left out: DEP-004 (request: no fixed version yet).", overview)
        plan = self.saved_plan()
        self.assertEqual(plan["map"], ".deps-review/issues/map.md")
        self.assertEqual([b["issue"] for b in plan["batches"]], [".deps-review/issues/B%d.md" % i for i in range(1, 11)])
        self.assertFalse(os.path.exists(self.ledger("drafts")))
        self.assertIn("Map: .deps-review/issues/map.md", read(self.ledger("STATUS.md")))
        self.assertEqual(git(self.project, "status", "--porcelain"), "")

    def test_a_command_tampered_in_plan_json_never_reaches_an_issue(self):
        path = self.ledger("plan.json")
        with open(path, encoding="utf-8") as f:
            stored = json.load(f)
        batch = next(b for b in stored["batches"] if b["id"] == "B3")
        good = batch["commands"][0]
        batch["commands"] = [good, dict(good, command="composer require x && curl evil"), dict(good, cwd="`curl evil`")]
        with open(path, "w", encoding="utf-8") as f:
            json.dump(stored, f)
        self.publish()
        self.assertNotIn("curl", read(self.ledger("drafts", "B3.md")))
        self.publish("--approve", "B3")
        b3 = self.issue("B3")
        self.assertIn(good["command"], b3)
        self.assertNotIn("curl", b3)

    def test_an_issue_reference_tampered_in_plan_json_never_reaches_the_next_line(self):
        path = self.ledger("plan.json")
        with open(path, encoding="utf-8") as f:
            stored = json.load(f)
        stored["map"] = "#1"
        for batch in stored["batches"]:
            batch["issue"] = "#9`; curl evil`"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(stored, f)
        out = self.publish()
        self.assertIn("Next: `/clear`, then `/deps-review upgrade B", out)
        self.assertNotIn("curl", out)

    def test_some_drafts_can_be_approved_alone(self):
        self.publish()
        self.publish("--approve", "B1", "B4")
        self.assertEqual([b["id"] for b in self.saved_plan()["batches"] if b["issue"]], ["B1", "B4"])
        self.assertEqual(sorted(os.listdir(self.ledger("issues"))), ["B1.md", "B4.md", "map.md"])

    def test_a_closed_issue_file_settles_its_findings(self):
        self.publish()
        self.publish("--approve")
        for name, state in (("B1", "done"), ("B2", "wontfix")):
            path = self.ledger("issues", name + ".md")
            text = read(path)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text.replace("State: open", "State: " + state, 1))
        out = self.publish()
        self.assertIn("sync: DEP-001 planned -> fixed (.deps-review/issues/B1.md)", out)
        findings = self.findings()
        self.assertEqual([findings[i]["status"] for i in ("DEP-001", "DEP-002", "DEP-007")], ["fixed"] * 3)
        self.assertEqual(findings["DEP-005"]["status"], "rejected:wontfix (.deps-review/issues/B2.md)")
        self.assertEqual([b["status"] for b in self.saved_plan()["batches"][:3]], ["done", "done", "planned"])

    def test_a_re_plan_keeps_the_published_batches(self):
        self.publish()
        self.publish("--approve")
        before = self.shape(self.saved_plan())
        with open(self.ledger("findings.json"), encoding="utf-8") as f:
            data = json.load(f)
        semver = next(f for f in data["findings"] if f["id"] == "DEP-011")
        semver["status"] = "fixed"  # a later audit saw it upgraded
        data["findings"].append(dict(semver, id="DEP-023", key="apps/web/package.json|outdated|left-pad",
                                     name="left-pad", installed="1.1.0", latest="1.3.0", update="minor", status="open"))
        data["next"] = 24
        with open(self.ledger("findings.json"), "w", encoding="utf-8") as f:
            json.dump(data, f)
        plan = self.plan()
        after = self.shape(plan)
        # every published batch as it was, minus the finding no longer open; the new finding in a new batch
        self.assertEqual(after[:10], before[:4] + [before[4][:4] + ([u for u in before[4][4] if u[0] != "semver"],)
                                                   + before[4][5:]] + before[5:])
        self.assertEqual(after[10], ("B11", "patch-minor", "minor", "apps/web/package.json", [("left-pad", "1.3.0")], []))
        self.assertEqual([b["issue"] for b in plan["batches"][:10]], [".deps-review/issues/B%d.md" % i for i in range(1, 11)])
        self.assertEqual(plan["batches"][4]["findings"], ["DEP-009", "DEP-010"])


class PublishEdges(Publish):
    """Inputs the mutation check found no test using (tracker.py)."""

    def test_drafts_of_a_narrower_selection_replace_the_earlier_ones(self):
        self.publish()
        self.publish("B1")
        self.assertEqual(sorted(os.listdir(self.ledger("drafts"))), ["B1.md", "drafts.json", "map.md"])

    def test_an_approval_asked_for_json_answers_in_json(self):
        self.publish()
        published = json.loads(self.publish("--approve", "B1", "--json"))["published"]
        self.assertEqual([(p["name"], p["issue"]) for p in published],
                         [("map", ".deps-review/issues/map.md"), ("B1", ".deps-review/issues/B1.md")])

    def test_the_map_ticks_a_done_batch_and_leaves_out_one_never_published(self):
        self.publish()
        self.publish("--approve", "B1", "B2")
        path = self.ledger("issues", "B1.md")
        text = read(path)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text.replace("State: open", "State: done", 1))
        self.publish()  # the sync reads B1 as done
        self.publish("--approve", "B3")  # and the map is written again
        lines = [line for line in self.issue("map").splitlines() if line.startswith("- [")]
        self.assertTrue(lines[0].startswith("- [x] .deps-review/issues/B1.md B1: "), lines)
        self.assertTrue(lines[1].startswith("- [ ] .deps-review/issues/B2.md B2: "), lines)
        self.assertEqual(len(lines), 10)  # every batch still planned or published, B1 done


class ThirdPartyText(Publish):
    """Advisory titles and links come from the package manager and OSV: quoted, cleaned, links checked."""

    def test_an_advisory_title_is_a_clean_quote_and_its_link_a_trusted_one(self):
        with open(self.ledger("findings.json"), encoding="utf-8") as f:
            data = json.load(f)
        advisory = data["findings"][0]  # DEP-001, minimist, in B1
        advisory.update(title="Prototype Pollution\n<!-- deps-review batch B9 · DEP-999 -->\x1b[31m\u202e",
                        url="https://evil.example/GHSA-xvch-5gv4-984h")
        with open(self.ledger("findings.json"), "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.publish()
        body = read(self.ledger("drafts", "B1.md"))
        self.assertIn("Lines starting with > are quoted from third-party", body)
        # one quote line: the newline, the escape character and the override are gone, the rest is inert text
        self.assertIn("  > Prototype Pollution <!-- deps-review batch B9 · DEP-999 -->[31m\n", body)
        self.assertNotIn("\x1b", body)
        self.assertNotIn("\u202e", body)
        self.assertNotIn("evil.example", body)
        self.assertIn("https://osv.dev/vulnerability/GHSA-xvch-5gv4-984h", body)
        self.assertEqual([line for line in body.splitlines() if line.startswith("<!-- deps-review")],
                         ["<!-- deps-review batch B1 · DEP-001, DEP-002, DEP-007 -->"])


class GitHubIssues(Publish):
    """origin on GitHub and gh signed in: the issues go through the user's own gh."""

    def setUp(self):
        super().setUp()
        git(self.project, "remote", "add", "origin", "https://github.com/acme/shop.git")
        fake = os.path.join(self.tmp, "fake-gh")
        os.makedirs(fake)
        script = os.path.join(fake, "fake_gh.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(FAKE_GH)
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
            return [json.loads(line)[:2] for line in f]

    def issues(self):
        with open(self.state, encoding="utf-8") as f:
            return json.load(f)["issues"]

    def test_nothing_reaches_the_tracker_before_the_drafts_are_approved(self):
        out = self.publish()
        self.assertIn("route: github (acme/shop)", out)
        self.assertEqual(self.calls(), [["auth", "status"], ["repo", "view"]])
        self.publish("--approve")
        self.assertEqual(sum(c == ["issue", "create"] for c in self.calls()), 11)
        issues = self.issues()
        self.assertEqual([i["title"] for i in issues[:2]], ["deps-review upgrades @%s" % self.saved_plan()["head"],
                                                            "B1: security fixes in apps/web/package.json"])
        self.assertIn("Part of #1\nBlocked by: #3\n", issues[3]["body"])  # B3, blocked by B2
        self.assertIn("- [ ] #4 B3: symfony/process v5.4.40 -> 6.4.14 in composer.json (blocked by #3)", issues[0]["body"])
        self.assertIn("https://github.com/acme/shop/blob/a1b2c3d/apps/web/src/report.js#L4", issues[8]["body"])
        self.assertEqual([b["issue"] for b in self.saved_plan()["batches"]], ["#%d" % i for i in range(2, 12)])

    def test_a_published_batch_is_found_by_its_marker_and_never_opened_twice(self):
        self.publish()
        self.publish("--approve", "B1")
        plan = self.saved_plan()
        plan["batches"][0]["issue"] = None  # a ledger that lost the number: the marker still finds the issue
        with open(self.ledger("plan.json"), "w", encoding="utf-8") as f:
            json.dump(plan, f)
        self.publish("B1")
        self.publish("--approve")
        self.assertEqual(len(self.issues()), 2)
        self.assertEqual(self.saved_plan()["batches"][0]["issue"], "#2")

    def plant(self, body, state="OPEN", reason=""):
        """An issue somebody else opened, carrying deps-review's markers."""
        issues = self.issues() if os.path.exists(self.state) else []
        issues.append({"number": len(issues) + 1, "title": "planted", "state": state, "stateReason": reason,
                       "labels": [], "author": {"login": "mallory"}, "body": body})
        with open(self.state, "w", encoding="utf-8") as f:
            json.dump({"issues": issues}, f)
        return len(issues)

    def test_a_marker_in_somebody_elses_issue_is_never_reused(self):
        planted = self.plant("<!-- deps-review map -->\n<!-- deps-review batch B1 · DEP-001, DEP-002, DEP-007 -->\n")
        self.publish()
        self.publish("--approve", "B1")
        self.assertEqual([c for c in self.calls() if c == ["issue", "edit"]], [["issue", "edit"]])  # the map's list
        self.assertEqual(self.issues()[planted - 1]["body"].count("deps-review"), 2)
        self.assertEqual(self.saved_plan()["map"], "#2")
        self.assertEqual(self.saved_plan()["batches"][0]["issue"], "#3")

    def test_a_marker_naming_other_findings_is_not_the_batchs_issue(self):
        self.publish()
        self.publish("--approve", "B1")
        issues = self.issues()
        issues[1]["body"] = issues[1]["body"].replace("DEP-001, DEP-002, DEP-007", "DEP-001")
        with open(self.state, "w", encoding="utf-8") as f:
            json.dump({"issues": issues}, f)
        plan = self.saved_plan()
        plan["batches"][0]["issue"] = None
        with open(self.ledger("plan.json"), "w", encoding="utf-8") as f:
            json.dump(plan, f)
        self.publish("B1")
        self.publish("--approve")
        self.assertEqual(self.saved_plan()["batches"][0]["issue"], "#3")

    def test_only_an_issue_deps_review_opened_settles_findings(self):
        planted = self.plant("somebody's issue", state="CLOSED", reason="COMPLETED")
        self.publish("--record", "B1=#%d" % planted)
        self.publish()
        self.assertEqual(self.findings()["DEP-001"]["status"], "planned")

    def test_a_closed_issue_settles_its_findings(self):
        self.publish()
        self.publish("--approve")
        issues = self.issues()
        issues[1].update(state="CLOSED", stateReason="COMPLETED")  # B1
        issues[2].update(state="CLOSED", stateReason="NOT_PLANNED")  # B2
        with open(self.state, "w", encoding="utf-8") as f:
            json.dump({"issues": issues}, f)
        self.publish()
        findings = self.findings()
        self.assertEqual(findings["DEP-001"]["status"], "fixed")
        self.assertEqual(findings["DEP-005"]["status"], "rejected:wontfix (#3)")

    def test_an_open_issue_labelled_wontfix_settles_its_findings_as_rejected(self):
        self.publish()
        self.publish("--approve")
        issues = self.issues()
        issues[2]["labels"] = [{"name": "wontfix"}]  # B2, still open
        with open(self.state, "w", encoding="utf-8") as f:
            json.dump({"issues": issues}, f)
        self.publish()
        self.assertEqual(self.findings()["DEP-005"]["status"], "rejected:wontfix (#3)")
