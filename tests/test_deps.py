"""Tests for skills/deps-review/scripts/deps.py, run through its CLI on fixture projects.

Every run replays recorded responses (DEPS_REVIEW_REPLAY): package manager output and HTTP alike. A real
call cannot pass unnoticed: PATH starts with shims of every package manager that leave a marker file,
and HTTP goes to a proxy that refuses connections. Run: python -m unittest discover -s tests"""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEPS = os.path.join(ROOT, "skills", "deps-review", "scripts", "deps.py")
FIXTURES = os.path.join(ROOT, "tests", "fixtures", "deps")
MANAGERS = ("npm", "pnpm", "yarn", "composer", "pip", "pip-audit")
# the npm fixture's packages that must never leave the machine, and why
NPM_PRIVATE = {"@shopfront/design-tokens": "own scope", "local-utils": "path", "legacy-charts": "vcs"}


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout


def root_manifest(report):
    """The fixture's own package.json; packages/local-utils is a manifest of its own."""
    return next(m for m in report["manifests"] if m["path"] == "package.json")


def recorded_requests(folder):
    found = []
    for path in sorted(glob.glob(os.path.join(folder, "*.json"))):
        with open(path, encoding="utf-8") as f:
            found.append((os.path.basename(path), json.load(f)["request"]))
    return found


class Fixture(unittest.TestCase):
    """A fixture project copied into a fresh git repository, run with replayed responses only."""
    name = "npm"

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.project = os.path.join(self.tmp, "project")
        shutil.copytree(os.path.join(FIXTURES, self.name, "project"), self.project)
        git(self.project, "init", "-q")
        git(self.project, "add", ".")
        git(self.project, "commit", "-qm", "fixture")
        self.recordings = os.path.join(FIXTURES, self.name, "recordings")
        self.marker = os.path.join(self.tmp, "real-call")
        shims = os.path.join(self.tmp, "shims")
        os.makedirs(shims)
        for manager in MANAGERS:
            for name, text in ((manager, f'#!/bin/sh\necho "$0 $@" >> "{self.marker}"\nexit 1\n'),
                               (manager + ".cmd", f'@echo %0 %* >> "{self.marker}"\r\n@exit /b 1\r\n')):
                path = os.path.join(shims, name)
                with open(path, "w", encoding="utf-8", newline="") as f:
                    f.write(text)
                os.chmod(path, 0o755)
        self.env = dict(os.environ, PATH=shims + os.pathsep + os.environ.get("PATH", ""),
                        HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9",
                        http_proxy="http://127.0.0.1:9", https_proxy="http://127.0.0.1:9",
                        NO_PROXY="", no_proxy="", PYTHONIOENCODING="utf-8",
                        DEPS_REVIEW_REPLAY=self.recordings)
        self.env.pop("DEPS_REVIEW_RECORD", None)

    def tearDown(self):
        self.assertFalse(os.path.exists(self.marker), "a real package manager command ran")

    def deps(self, *args, replay=None):
        env = dict(self.env, DEPS_REVIEW_REPLAY=replay or self.recordings)
        return subprocess.run([sys.executable, DEPS, *args], cwd=self.project, env=env, capture_output=True,
                              text=True, encoding="utf-8", timeout=120)

    def audit(self, *args):
        result = self.deps("audit", "--json", *args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def ledger(self, *parts):
        return os.path.join(self.project, ".deps-review", *parts)


class FirstRun(Fixture):
    def test_the_first_run_asks_before_any_network_call(self):
        empty = os.path.join(self.tmp, "no-recordings")
        os.makedirs(empty)
        result = self.deps("audit", replay=empty)  # any request would miss a recording and exit 3
        self.assertEqual(result.returncode, 4, result.stdout + result.stderr)
        for choice in ("allow", "package-manager", "offline"):
            self.assertIn(f"--network {choice}", result.stdout)
        self.assertIn("api.osv.dev", result.stdout)
        self.assertIn("registry.npmjs.org", result.stdout)
        self.assertTrue(result.stdout.strip().splitlines()[-1].startswith("Next:"), result.stdout)

    def test_the_answer_is_kept_in_the_ledger_for_the_next_runs(self):
        self.audit("--network", "allow")
        with open(self.ledger("network.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["choice"], "allow")
        again = self.audit()
        self.assertEqual(again["network"]["choice"], "allow")
        self.assertTrue(again["network"]["requests"])


class Audit(Fixture):
    def test_outdated_packages_carry_installed_wanted_and_latest(self):
        report = self.audit("--network", "allow")
        self.assertEqual([(m["path"], m["ecosystem"], m["manager"]) for m in report["manifests"]],
                         [("package.json", "npm", "npm"), ("packages/local-utils/package.json", "npm", "npm")])
        self.assertEqual(report["manifests"][1]["notes"], ["no dependencies declared"])
        manifest = root_manifest(report)
        outdated = {o["name"]: o for o in manifest["outdated"]}
        self.assertEqual({k: outdated["lodash"][k] for k in ("installed", "wanted", "latest", "update")},
                         {"installed": "4.17.20", "wanted": "4.18.1", "latest": "4.18.1", "update": "minor"})
        self.assertEqual(outdated["chalk"]["update"], "major")
        self.assertTrue(outdated["chalk"]["dev"])
        self.assertEqual(outdated["lodash"]["repository"], "https://github.com/lodash/lodash")

    def test_advisories_carry_their_link_and_first_fixed_version(self):
        manifest = root_manifest(self.audit("--network", "allow"))
        advisories = {a["advisory"]: a for a in manifest["advisories"]}
        lodash = advisories["GHSA-35jh-r3h4-6jhm"]
        self.assertEqual((lodash["package"], lodash["installed"], lodash["first_fixed"], lodash["severity"]),
                         ("lodash", "4.17.20", "4.17.21", "high"))
        self.assertEqual(lodash["url"], "https://github.com/advisories/GHSA-35jh-r3h4-6jhm")
        self.assertIn("npm audit", lodash["sources"])
        self.assertEqual(advisories["GHSA-xvch-5gv4-984h"]["first_fixed"], "1.2.6")

    def test_an_advisory_both_sources_report_is_listed_once(self):
        manifest = root_manifest(self.audit("--network", "allow"))
        ids = [a["advisory"] for a in manifest["advisories"]]
        self.assertEqual(len(ids), len(set(ids)))
        both = {a["advisory"]: a["sources"] for a in manifest["advisories"]}["GHSA-35jh-r3h4-6jhm"]
        self.assertEqual(both, ["npm audit", "OSV"])

    def test_osv_fills_in_when_the_package_manager_audit_fails(self):
        broken = os.path.join(self.tmp, "broken")
        shutil.copytree(self.recordings, broken)
        path, = glob.glob(os.path.join(broken, "npm-audit-*.json"))
        with open(path, encoding="utf-8") as f:
            recording = json.load(f)
        recording["response"] = {"exit": 1, "stdout": {"error": {
            "code": "ENOAUDIT", "summary": "Your configured registry (https://npm.shopfront.example/) may not support audit requests, or the audit endpoint may be temporarily unavailable.",
            "detail": ""}}}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(recording, f)
        result = self.deps("audit", "--json", "--network", "allow", replay=broken)
        self.assertEqual(result.returncode, 0, result.stderr)
        manifest = root_manifest(json.loads(result.stdout))
        semver = {a["advisory"]: a for a in manifest["advisories"] if a["package"] == "semver"}
        self.assertEqual(semver["GHSA-c2qf-rxjj-qqgw"]["sources"], ["OSV"])
        self.assertEqual(semver["GHSA-c2qf-rxjj-qqgw"]["first_fixed"], "7.5.2")
        self.assertTrue(any("ENOAUDIT" in note for note in manifest["notes"]), manifest["notes"])

    def test_private_packages_never_reach_a_recorded_request(self):
        manifest = root_manifest(self.audit("--network", "allow"))
        self.assertEqual({p["name"]: p["reason"] for p in manifest["not_sent"]}, NPM_PRIVATE)
        requests = recorded_requests(self.recordings)
        self.assertTrue(requests)
        for name, request in requests:
            text = json.dumps(request)
            for private in list(NPM_PRIVATE) + ["@shopfront"]:
                with self.subTest(recording=name, private=private):
                    self.assertNotIn(private, text)

    def test_a_request_with_no_recording_stops_the_run_instead_of_going_out(self):
        partial = os.path.join(self.tmp, "partial")
        shutil.copytree(self.recordings, partial)
        for path in glob.glob(os.path.join(partial, "*querybatch*.json")):
            os.remove(path)
        result = self.deps("audit", "--network", "allow", replay=partial)
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertIn("api.osv.dev/v1/querybatch", result.stderr)

    def test_the_package_manager_choice_sends_nothing_else(self):
        report = self.audit("--network", "package-manager")
        self.assertEqual(report["network"]["requests"], [])
        self.assertEqual(report["network"]["commands"], ["npm outdated --json", "npm audit --json"])
        manifest = root_manifest(report)
        self.assertIn("lodash", {o["name"] for o in manifest["outdated"]})
        self.assertIn("GHSA-35jh-r3h4-6jhm", {a["advisory"] for a in manifest["advisories"]})

    def test_offline_runs_no_command_and_sends_nothing(self):
        report = self.audit("--network", "offline")
        self.assertEqual((report["network"]["requests"], report["network"]["commands"]), ([], []))
        manifest = root_manifest(report)
        self.assertEqual((manifest["outdated"], manifest["advisories"]), ([], []))
        self.assertIn("lodash", {d["name"]: d for d in manifest["dependencies"]})


class OtherManagers:
    """pnpm and yarn classic projects, recorded from the real tools, give the same evidence as npm."""

    def check(self, manager, commands):
        report = self.audit("--network", "allow")
        self.assertEqual(report["network"]["commands"], commands)
        manifest = root_manifest(report)
        self.assertEqual(manifest["manager"], manager)
        outdated = {o["name"]: o for o in manifest["outdated"]}
        self.assertEqual({k: outdated["semver"][k] for k in ("installed", "wanted", "latest", "update")},
                         {"installed": "7.5.4", "wanted": "7.5.4", "latest": "7.8.6", "update": "minor"})
        self.assertEqual(outdated["semver"]["sources"], [f"{manager} outdated", "registry.npmjs.org"])
        minimist = {a["advisory"]: a for a in manifest["advisories"]}["GHSA-xvch-5gv4-984h"]
        self.assertEqual((minimist["installed"], minimist["first_fixed"], minimist["sources"]),
                         ("1.2.5", "1.2.6", [f"{manager} audit", "OSV"]))
        self.assertEqual(manifest["not_sent"], [{"name": "local-utils", "reason": "path"}])


class Pnpm(OtherManagers, Fixture):
    name = "pnpm"

    def test_pnpm_projects_get_the_same_evidence(self):
        self.check("pnpm", ["pnpm outdated --format json", "pnpm audit --json"])


class Yarn(OtherManagers, Fixture):
    name = "yarn"

    def test_yarn_classic_projects_get_the_same_evidence(self):
        self.check("yarn", ["yarn outdated --json", "yarn audit --json"])


class Ledger(Fixture):
    def test_the_ledger_is_excluded_locally_and_no_tracked_file_changes(self):
        self.audit("--network", "allow")
        self.assertEqual(git(self.project, "status", "--porcelain"), "")
        exclude = git(self.project, "rev-parse", "--git-path", "info/exclude").strip()
        with open(os.path.join(self.project, exclude), encoding="utf-8") as f:
            self.assertIn(".deps-review/", f.read().splitlines())
        for name in ("STATUS.md", "inventory.md", "findings.md", "findings.json"):
            self.assertTrue(os.path.exists(self.ledger(name)), name)
        with open(self.ledger("inventory.md"), encoding="utf-8") as f:
            self.assertRegex(f.read(), r"\| package\.json \| npm \| npm \| audited@[0-9a-f]{7,} \|")

    def test_finding_ids_stay_the_same_across_runs(self):
        first = self.audit("--network", "allow")["manifests"][0]
        second = self.audit()["manifests"][0]
        ids = lambda m: sorted((f["id"], f["finding"]) for f in m["outdated"] + m["advisories"])
        self.assertEqual(ids(first), ids(second))
        self.assertEqual(sorted(i for i, _ in ids(first))[0], "DEP-001")

    def test_every_run_ends_with_the_next_command(self):
        result = self.deps("audit", "--network", "allow")
        self.assertEqual(result.returncode, 0, result.stderr)
        last = result.stdout.strip().splitlines()[-1]
        self.assertTrue(last.startswith("Next: `"), last)
        with open(self.ledger("STATUS.md"), encoding="utf-8") as f:
            self.assertIn(last.split("`")[1], f.read())


if __name__ == "__main__":
    unittest.main()
