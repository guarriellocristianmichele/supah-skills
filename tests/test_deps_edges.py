"""Edge cases for deps-review: version shapes each ecosystem publishes (PEP 440 epochs and local versions,
Composer patch releases and branch aliases, semver build metadata), manifests and lockfiles at the edges of
their formats (empty, lockfile v1/v2/v3, workspaces, no lockfile, unicode names) and Windows paths.
Expected values come from PEP 440, getcomposer.org's "Versions and constraints", semver.org and npm's
package-lock.json documentation. Run: python -m unittest discover -s tests"""
import os
import sys
import unittest

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills", "deps-review", "scripts")
sys.path.insert(0, SCRIPTS)
import versions  # noqa: E402


class VersionOrder(unittest.TestCase):
    def assertOrdered(self, *chain):
        for low, high in zip(chain, chain[1:]):
            with self.subTest(low=low, high=high):
                self.assertTrue(versions.older(low, high))
                self.assertFalse(versions.older(high, low))

    def assertSame(self, a, b):
        with self.subTest(a=a, b=b):
            self.assertFalse(versions.older(a, b))
            self.assertFalse(versions.older(b, a))

    def test_a_pep_440_epoch_outranks_any_release_without_one(self):
        self.assertOrdered("2.0", "99.0", "1!1.0", "1!2.0", "2!0.1")

    def test_an_epoch_is_a_release_not_a_pre_release(self):
        self.assertFalse(versions.prerelease("1!2.0"))
        self.assertTrue(versions.prerelease("1!2.0rc1"))

    def test_the_part_that_moves_ignores_an_unchanged_epoch(self):
        self.assertEqual(versions.update("1!1.0.0", "1!2.0.0"), "major")
        self.assertEqual(versions.update("1!1.0.0", "1!1.1.0"), "minor")

    def test_constraints_compare_epochs(self):
        self.assertTrue(versions.satisfies("1!0.5", ">=2.0", "pep440"))
        self.assertFalse(versions.satisfies("1!0.5", "<2.0", "pep440"))

    def test_local_versions_and_build_metadata_do_not_change_the_order(self):
        self.assertSame("1.0+local.1", "1.0")
        self.assertSame("1.0.0+build.5", "1.0.0")
        self.assertOrdered("1.0+ubuntu1", "1.0.1")
        self.assertFalse(versions.prerelease("1.0+local"))
        self.assertTrue(versions.satisfies("1.0+local", "==1.0", "pep440"))

    def test_composer_patch_releases_come_after_their_release(self):
        for patch in ("1.2.3-p1", "1.2.3-patch2", "1.2.3-pl1", "1.2.3.post1"):
            self.assertOrdered("1.2.3", patch, "1.2.4")
            self.assertFalse(versions.prerelease(patch))

    def test_pre_release_labels_compare_without_regard_to_case(self):
        self.assertOrdered("1.0.0-alpha1", "1.0.0-beta", "1.0.0-RC1", "1.0.0")
        self.assertOrdered("1.0.0-ALPHA", "1.0.0-beta")

    def test_pep_440_dev_releases_come_before_alpha(self):
        self.assertOrdered("2.0.dev1", "2.0a1", "2.0b1", "2.0rc1", "2.0", "2.0.post1")

    def test_composer_four_part_versions_equal_their_three_part_form(self):
        self.assertSame("2.0.0.0", "2.0.0")
        self.assertSame("v1.2.0.0", "1.2")
        self.assertOrdered("1.2.3", "1.2.3.1")

    def test_branches_and_branch_aliases_are_development_builds(self):
        for version in ("dev-main", "dev-feature/x", "2.x-dev", "1.0.x-dev"):
            with self.subTest(version=version):
                self.assertTrue(versions.prerelease(version))
        self.assertOrdered("dev-main", "1.0.0")
        self.assertIsNone(versions.satisfies("1.0.0", "dev-main", "composer"))
        self.assertIsNone(versions.satisfies("1.0.0", "2.x-dev as 1.0.0", "composer"))

    def test_semver_pre_release_identifiers(self):
        self.assertOrdered("1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta.2", "1.0.0-beta.11",
                           "1.0.0-rc.1", "1.0.0")

    def test_an_unreadable_version_sorts_first_and_never_raises(self):
        for junk in ("", None, "latest", "*", "\u00e9", "1" * 400):
            with self.subTest(junk=junk):
                versions.key(junk)
                versions.prerelease(junk)
        self.assertTrue(versions.older("latest", "0.0.1"))

    def test_a_branch_moving_to_a_release_is_a_major_update(self):
        self.assertEqual(versions.update("dev-main", "2.0.0"), "major")
        self.assertEqual(versions.update("dev-main", "dev-next"), "patch")


if __name__ == "__main__":
    unittest.main()


from test_deps import Fixture, read  # noqa: E402


class NarrowerRuns(Fixture):
    """A run that could not have seen a finding says nothing about it: switching to offline, or to the package
    manager alone, leaves what an allow run found open instead of calling it fixed."""

    def statuses(self):
        import json
        return {f["id"]: f["status"] for f in json.loads(read(self.ledger("findings.json")))["findings"]}

    def test_an_offline_run_fixes_nothing_an_allow_run_found(self):
        self.audit("--network", "allow")
        found = self.statuses()
        self.assertTrue(found)
        self.audit("--network", "offline")
        self.assertEqual(self.statuses(), found)

    def test_a_package_manager_run_fixes_nothing_osv_and_the_registry_found(self):
        self.audit("--network", "allow")
        found = self.statuses()
        self.audit("--network", "package-manager")
        self.assertEqual(self.statuses(), found)
        again = self.audit("--network", "allow")  # the same reach sees the same findings: still open
        self.assertEqual(self.statuses(), found)
        self.assertTrue(again["manifests"])

    def test_the_weekly_report_after_an_offline_run_reports_nothing_gone(self):
        import json
        self.audit("--network", "allow")
        first = json.loads(self.deps("report", "--route", "local", "--json").stdout)
        self.assertEqual(first["action"], "created")
        self.audit("--network", "offline")
        second = self.deps("report", "--route", "local", "--json")
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        result = json.loads(second.stdout)
        self.assertEqual((result["new"], result["gone"]), ([], []), second.stdout)  # the rows stay as they were
        self.assertIn("Network `offline`", read(self.ledger("issues", "report.md")))


class Project(unittest.TestCase):
    """A project written file by file into a fresh git repository and audited offline: nothing runs or leaves
    the machine, and the report says what was read and what stays home."""

    def make(self, files):
        import json
        import shutil
        import subprocess
        import tempfile
        from test_deps import git
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.project = os.path.join(self.tmp, "project")
        for path, text in files.items():
            full = os.path.join(self.project, *path.split("/"))
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8", newline="") as f:
                f.write(text if isinstance(text, str) else json.dumps(text, indent=2))
        git(self.project, "init", "-q")
        git(self.project, "add", ".")
        git(self.project, "commit", "-qm", "fixture")
        self.subprocess, self.json = subprocess, json

    def audit(self, *args, code=0):
        env = {k: v for k, v in os.environ.items()
               if not k.lower().startswith(("npm_config_", "yarn_", "corepack_", "pip_", "uv_", "deps_review_"))}
        env.update(PYTHONIOENCODING="utf-8", HOME=self.tmp, USERPROFILE=self.tmp, APPDATA=self.tmp,
                   COMPOSER_HOME=os.path.join(self.tmp, "composer-home"))
        result = self.subprocess.run([sys.executable, os.path.join(SCRIPTS, "deps.py"), "audit", "--json",
                                      "--network", "offline", *args], cwd=self.project, env=env,
                                     capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return self.json.loads(result.stdout) if code == 0 else result

    def manifest(self, report, path):
        return next(m for m in report["manifests"] if m["path"] == path)


class WindowsPaths(Project):
    def test_npm_keeps_a_windows_path_dependency_home(self):
        # npm-package-arg reads a spec starting with `.`, `/`, `\\` or a drive letter as a folder on disk
        self.make({"package.json": {"name": "app", "dependencies": {
            "dotted": "..\\libs\\dotted", "here": ".\\here", "drive": "C:\\work\\drive", "slashdrive": "d:/work/x",
            "unc": "\\\\server\\share\\unc", "lodash": "^4.17.0"}}})
        report = self.manifest(self.audit(), "package.json")
        self.assertEqual({n["name"]: n["reason"] for n in report["not_sent"]},
                         {"dotted": "path", "here": "path", "drive": "path", "slashdrive": "path", "unc": "path"})

    def test_npm_reads_a_lockfile_entry_resolved_to_a_drive_as_a_path(self):
        self.make({"package.json": {"name": "app", "dependencies": {"tool": "^1.0.0"}},
                   "package-lock.json": {"lockfileVersion": 3, "packages": {
                       "": {"name": "app"},
                       "node_modules/tool": {"version": "1.0.0", "resolved": "C:\\cache\\tool-1.0.0.tgz"}}}})
        report = self.manifest(self.audit(), "package.json")
        self.assertEqual(report["not_sent"], [{"name": "tool", "reason": "path"}])

    def test_python_keeps_a_windows_path_requirement_home(self):
        self.make({"requirements.txt": "..\\libs\\mylib\nC:\\wheels\\tool-1.0-py3-none-any.whl\nrequests==2.0\n"})
        report = self.manifest(self.audit(), "requirements.txt")
        self.assertEqual({n["reason"] for n in report["not_sent"]}, {"path"})
        self.assertEqual(len(report["not_sent"]), 2)
        self.assertIn("requests", [d["name"] for d in report["dependencies"]])


class UnicodeNames(Project):
    def test_a_python_name_outside_pep_508_is_never_cut_down_to_a_public_one(self):
        # `naïve` is no PEP 508 name: reading it as `na` would send the name of somebody else's package
        self.make({"requirements.txt": "na\u00efve>=1.0\n\u00fcnicode==2.0\nrequests==2.0\n"})
        report = self.manifest(self.audit(), "requirements.txt")
        self.assertEqual([d["name"] for d in report["dependencies"]], ["requests"])

    def test_npm_and_composer_names_with_unicode_are_read_and_written_intact(self):
        self.make({"package.json": {"name": "app", "dependencies": {"caf\u00e9": "^1.0.0"}},
                   "composer.json": {"name": "me/app", "require": {"v\u00e9ndor/p\u00e4ckage": "^1.0"}}})
        report = self.audit()
        self.assertEqual([d["name"] for d in self.manifest(report, "package.json")["dependencies"]], ["caf\u00e9"])
        self.assertEqual([d["name"] for d in self.manifest(report, "composer.json")["dependencies"]],
                         ["v\u00e9ndor/p\u00e4ckage"])


LODASH = {"name": "app", "version": "1.0.0", "dependencies": {"lodash": "^4.17.0"}}


class Lockfiles(Project):
    def installed(self, files, path="package.json"):
        self.make(files)
        report = self.manifest(self.audit(), path)
        return {d["name"]: d["installed"] for d in report["dependencies"]}, report

    def test_package_lock_versions_1_2_and_3(self):
        v1 = {"lockfileVersion": 1, "dependencies": {"lodash": {"version": "4.17.20", "resolved":
              "https://registry.npmjs.org/lodash/-/lodash-4.17.20.tgz", "dependencies": {}}}}
        v3 = {"lockfileVersion": 3, "packages": {"": {"name": "app"}, "node_modules/lodash": {
              "version": "4.17.21", "resolved": "https://registry.npmjs.org/lodash/-/lodash-4.17.21.tgz"}}}
        v2 = dict(v3, lockfileVersion=2, dependencies={"lodash": {"version": "4.17.19"}})  # packages wins
        for lock, version in ((v1, "4.17.20"), (v2, "4.17.21"), (v3, "4.17.21")):
            with self.subTest(lockfile=lock["lockfileVersion"]):
                self.assertEqual(self.installed({"package.json": LODASH, "package-lock.json": lock})[0],
                                 {"lodash": version})

    def test_pnpm_lock_formats_5_6_and_9(self):
        for header in ("  /lodash/4.17.20:", "  /lodash@4.17.20:", "  lodash@4.17.20:", "  'lodash@4.17.20':"):
            lock = "lockfileVersion: '9.0'\n\nimporters:\n  .: {}\n\npackages:\n\n%s\n    resolution: {integrity: sha512-x}\n" % header
            with self.subTest(header=header):
                self.assertEqual(self.installed({"package.json": LODASH, "pnpm-lock.yaml": lock})[0],
                                 {"lodash": "4.17.20"})

    def test_yarn_classic_and_berry_locks(self):
        classic = ('# yarn lockfile v1\n\n\nlodash@^4.17.0:\n  version "4.17.20"\n  resolved '
                   '"https://registry.yarnpkg.com/lodash/-/lodash-4.17.20.tgz#abc"\n')
        berry = ('__metadata:\n  version: 8\n\n"lodash@npm:^4.17.0":\n  version: 4.17.21\n'
                 '  resolution: "lodash@npm:4.17.21"\n')
        for lock, version in ((classic, "4.17.20"), (berry, "4.17.21")):
            with self.subTest(version=version):
                self.assertEqual(self.installed({"package.json": LODASH, "yarn.lock": lock})[0], {"lodash": version})

    def test_without_a_lockfile_the_installed_version_is_unknown_and_said(self):
        installed, report = self.installed({"package.json": LODASH})
        self.assertEqual(installed, {"lodash": None})
        self.assertTrue(any("no lockfile" in n for n in report["notes"]), report["notes"])

    def test_a_workspace_member_reads_the_root_lockfile_and_keeps_its_siblings_home(self):
        root = {"name": "mono", "private": True, "workspaces": ["packages/*"], "dependencies": {"lodash": "^4.17.0"}}
        app = {"name": "app", "dependencies": {"ui": "*", "lodash": "^4.17.0"}}
        lock = {"lockfileVersion": 3, "packages": {
            "": {"name": "mono", "workspaces": ["packages/*"]},
            "node_modules/app": {"resolved": "packages/app", "link": True},
            "node_modules/ui": {"resolved": "packages/ui", "link": True},
            "node_modules/lodash": {"version": "4.17.21", "resolved": "https://registry.npmjs.org/lodash/-/lodash-4.17.21.tgz"},
            "packages/app": {"name": "app"}, "packages/ui": {"name": "ui", "version": "0.1.0"}}}
        installed, report = self.installed({"package.json": root, "package-lock.json": lock,
                                            "packages/app/package.json": app,
                                            "packages/ui/package.json": {"name": "ui", "version": "0.1.0"}},
                                           "packages/app/package.json")
        self.assertEqual(installed, {"lodash": "4.17.21", "ui": None})
        self.assertEqual(report["not_sent"], [{"name": "app", "reason": "path"}, {"name": "ui", "reason": "path"}])

    def test_python_lockfiles_give_the_installed_versions(self):
        pyproject = '[project]\nname = "app"\nversion = "1.0"\ndependencies = ["requests>=2.0"]\n'
        uv = 'version = 1\n\n[[package]]\nname = "requests"\nversion = "2.31.0"\nsource = { registry = "https://pypi.org/simple" }\n'
        poetry = '[[package]]\nname = "requests"\nversion = "2.30.0"\n\n[package.source]\ntype = "legacy"\nurl = "https://pypi.org/simple"\n'
        for name, lock, version in (("uv.lock", uv, "2.31.0"), ("poetry.lock", poetry, "2.30.0")):
            with self.subTest(lockfile=name):
                installed, _ = self.installed({"pyproject.toml": pyproject, name: lock}, "pyproject.toml")
                self.assertEqual(installed, {"requests": version})


class EmptyManifests(Project):
    def test_an_empty_or_bare_manifest_is_reported_with_nothing_declared(self):
        for files in ({"package.json": "{}"}, {"composer.json": "{}"}, {"requirements.txt": ""},
                      {"requirements.txt": "# only a comment\n\n"}, {"pyproject.toml": ""},
                      {"pyproject.toml": "[project]\nname = \"app\"\n"},
                      {"package.json": {"name": "app", "dependencies": {}}, "package-lock.json": "{}"}):
            with self.subTest(files=files):
                self.make(files)
                report = self.audit()
                path = next(iter(files))
                manifest = self.manifest(report, path)
                self.assertEqual((manifest["dependencies"], manifest["outdated"], manifest["advisories"]), ([], [], []))

    def test_a_manifest_that_is_not_json_fails_that_manifest_alone(self):
        self.make({"package.json": "", "app/package.json": LODASH, "composer.json": "{not json"})
        report = self.audit()
        broken = {m["path"]: m for m in report["manifests"]}
        self.assertEqual([d["name"] for d in broken["app/package.json"]["dependencies"]], ["lodash"])
        for path in ("package.json", "composer.json"):
            with self.subTest(path=path):
                self.assertTrue(broken[path].get("failed") or broken[path]["notes"], broken[path])


class ManifestArgument(Project):
    """`audit --manifest` takes a listed manifest however an orchestrate worker spells it: as listed, with
    Windows separators, absolute, or relative to the folder the worker runs in."""

    def setUp(self):
        self.make({"apps/web/package.json": LODASH, "apps/admin/package.json": LODASH})
        self.audit("--list")

    def run_in(self, cwd, path):
        env = {k: v for k, v in os.environ.items() if not k.lower().startswith(("npm_config_", "deps_review_"))}
        env.update(PYTHONIOENCODING="utf-8", HOME=self.tmp, USERPROFILE=self.tmp)
        return self.subprocess.run([sys.executable, os.path.join(SCRIPTS, "deps.py"), "audit", "--json",
                                    "--manifest", path], cwd=cwd, env=env, capture_output=True, text=True,
                                   encoding="utf-8", timeout=120)

    def test_every_spelling_of_a_listed_manifest_is_audited(self):
        web = os.path.join(self.project, "apps", "web")
        for cwd, path in ((self.project, "apps/web/package.json"), (self.project, "apps\\web\\package.json"),
                          (self.project, "./apps/web/package.json"),
                          (self.project, os.path.join(web, "package.json")), (web, "package.json")):
            with self.subTest(cwd=cwd, path=path):
                result = self.run_in(cwd, path)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual([m["path"] for m in self.json.loads(result.stdout)["manifests"]],
                                 ["apps/web/package.json"])

    def test_a_path_outside_the_run_is_refused(self):
        outside = os.path.join(self.tmp, "package.json")
        with open(outside, "w", encoding="utf-8") as f:
            f.write("{}")
        for path in ("nope/package.json", outside, "../package.json"):
            with self.subTest(path=path):
                result = self.run_in(self.project, path)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn("not a manifest of the audit in progress", result.stderr)
