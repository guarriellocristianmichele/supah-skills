"""Edge cases for deps-review: version shapes each ecosystem publishes (PEP 440 epochs and local versions,
Composer patch releases and branch aliases, semver build metadata), manifests and lockfiles at the edges of
their formats (empty, lockfile v1/v2/v3, workspaces, no lockfile, unicode names) and Windows paths.
Expected values come from PEP 440, getcomposer.org's "Versions and constraints", semver.org and npm's
package-lock.json documentation. Run: python -m unittest discover -s tests"""
import os
import re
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

    def test_the_part_that_moves(self):
        for installed, latest, kind in (("1.1.0", "1.2.0", "minor"), ("1.1.0", "1.1.9", "patch"), ("1.1.0", "2.0.0", "major"),
                                        ("0.1.0", "0.2.0", "major"), ("0.1.0", "0.1.5", "patch"), ("0.0.1", "0.0.2", "patch")):
            with self.subTest(installed=installed, latest=latest):
                self.assertEqual(versions.update(installed, latest), kind)

    def test_only_trailing_zero_parts_past_the_third_drop(self):
        self.assertSame("1.2.3.0", "1.2.3")
        self.assertOrdered("1.2.3", "1.2.3.0.1")

    def test_a_numeric_pre_release_identifier_comes_before_a_word(self):
        self.assertOrdered("1.0.0-2", "1.0.0-11", "1.0.0-alpha")

    def test_a_branch_moving_to_a_release_is_a_major_update(self):
        self.assertEqual(versions.update("dev-main", "2.0.0"), "major")
        self.assertEqual(versions.update("dev-main", "dev-next"), "patch")


if __name__ == "__main__":
    unittest.main()


class NpmPrereleaseOrder(unittest.TestCase):
    """npm compares pre-release labels by SemVer 2.0.0 precedence (semver.org, item 11): dot-separated
    identifiers, numeric ones as numbers, others in ASCII order, numeric below alphanumeric, a shorter set
    below a longer one it starts. No label has a special place, `dev` included."""

    def assertOrdered(self, *chain):
        for low, high in zip(chain, chain[1:]):
            with self.subTest(low=low, high=high):
                self.assertTrue(versions.older(low, high, "npm"))
                self.assertFalse(versions.older(high, low, "npm"))

    def test_the_example_from_semver_org(self):
        self.assertOrdered("1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta", "1.0.0-beta.2",
                           "1.0.0-beta.11", "1.0.0-rc.1", "1.0.0")

    def test_a_label_with_digits_in_it_is_one_identifier_compared_as_text(self):
        self.assertOrdered("1.0.0-beta1", "1.0.0-beta11", "1.0.0-beta2")
        self.assertOrdered("1.0.0-alpha.1", "1.0.0-alpha1")

    def test_labels_compare_in_ascii_order_with_case(self):
        self.assertOrdered("1.0.0-RC.1", "1.0.0-alpha", "1.0.0-rc.1")

    def test_dev_has_no_special_place(self):
        self.assertOrdered("1.0.0-alpha", "1.0.0-dev", "1.0.0-rc")
        self.assertOrdered("1.0.0-canary.1", "1.0.0-dev.1", "1.0.0-next.1")

    def test_a_numeric_identifier_comes_before_an_alphanumeric_one(self):
        self.assertOrdered("1.0.0-999", "1.0.0-0a", "1.0.0-a")
        self.assertOrdered("1.0.0-x.2", "1.0.0-x.10", "1.0.0-x.a")

    def test_every_label_is_a_pre_release_patch_ones_included(self):
        self.assertOrdered("1.2.3-p1", "1.2.3")
        self.assertOrdered("1.2.3-patch.1", "1.2.3", "1.2.4-0")
        self.assertTrue(versions.prerelease("1.2.3-p1", "npm"))

    def test_build_metadata_still_does_not_count(self):
        self.assertFalse(versions.older("1.0.0-beta.2+exp.sha.5114f85", "1.0.0-beta.2", "npm"))
        self.assertFalse(versions.older("1.0.0-beta.2", "1.0.0-beta.2+build.9", "npm"))

    def test_composer_and_python_keep_their_own_dev_ordering(self):
        self.assertTrue(versions.older("1.0.0-dev", "1.0.0-alpha"))
        self.assertTrue(versions.older("2.0.dev1", "2.0a1"))
        self.assertTrue(versions.older("1.0.0-beta2", "1.0.0-beta11"))

    def test_npm_constraints_read_their_bounds_the_same_way(self):
        self.assertFalse(versions.satisfies("2.0.0-beta11", ">=2.0.0-beta2", "npm"))
        self.assertTrue(versions.satisfies("2.0.0-beta2", ">=2.0.0-beta11", "npm"))
        self.assertEqual(versions.wanted(["2.0.0-beta2", "2.0.0-beta11"], ">=2.0.0-beta1", "npm"), "2.0.0-beta2")
        self.assertEqual(versions.wanted(["2.0.0-beta2", "2.0.0-beta11"], ">=2.0.0-beta1", "composer"), "2.0.0-beta11")

    def test_osv_takes_the_lowest_npm_fix_by_semver_precedence(self):
        import osv
        vuln = {"affected": [{"package": {"ecosystem": "npm", "name": "left-pad"},
                              "ranges": [{"events": [{"introduced": "0"}, {"fixed": "1.0.0-beta2"}, {"fixed": "1.0.0-beta11"}]}]}]}
        self.assertEqual(osv.first_fixed(vuln, "npm", "left-pad", "1.0.0-beta1"), "1.0.0-beta11")


class ConstraintEdges(unittest.TestCase):
    """Inputs the mutation check found no test using (skills/mutation-check on versions.py)."""

    def test_pep_440_arbitrary_equality_matches_the_text(self):
        self.assertTrue(versions.satisfies("1.0", "===1.0", "pep440"))
        self.assertFalse(versions.satisfies("1.0.0", "===1.0", "pep440"))

    def test_a_bare_wildcard_bound_allows_everything_or_nothing_known(self):
        self.assertTrue(versions.satisfies("0.0.1", ">=*", "npm"))
        self.assertIsNone(versions.satisfies("0.0.1", "<*", "npm"))

    def test_latest_is_any_version_for_npm_only(self):
        self.assertTrue(versions.satisfies("1.0.0", "latest", "npm"))
        self.assertIsNone(versions.satisfies("1.0.0", "latest", "composer"))

    def test_a_hyphen_range_with_an_unreadable_side_is_unknown(self):
        for text in ("1.2.3 - foo", "1.2.3 - 2.x", "foo - 1.2.3"):
            with self.subTest(text=text):
                self.assertIsNone(versions.satisfies("1.5.0", text, "npm"))

    def test_a_partial_upper_bound_of_a_hyphen_range_is_a_wildcard_in_composer_too(self):
        # getcomposer.org: "1.0 - 2.0 is equivalent to >=1.0.0 <2.1 as the 2.0 becomes 2.0.*";
        # "1.0.0 - 2.1.0 is equivalent to >=1.0.0 <=2.1.0"
        self.assertTrue(versions.satisfies("2.0.5", "1.0 - 2.0", "composer"))
        self.assertFalse(versions.satisfies("2.1.0", "1.0 - 2.0", "composer"))
        self.assertTrue(versions.satisfies("2.1.0", "1.0.0 - 2.1.0", "composer"))
        self.assertFalse(versions.satisfies("2.1.0.1", "1.0.0 - 2.1.0", "composer"))

    def test_bounds_are_exclusive_where_the_operator_says_so(self):
        self.assertTrue(versions.satisfies("1.27.0-0", "!=1.26.*", "pep440"))
        self.assertFalse(versions.satisfies("2.0.0-0", "<2.0.0", "npm"))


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
        self.audit("--network", "allow")
        third = self.deps("report", "--route", "local", "--json")
        self.assertEqual(json.loads(third.stdout)["action"], "updated", third.stdout)
        runs = re.findall(r"^## Run @\w+", read(self.ledger("issues", "report.md")), re.M)
        self.assertEqual(len(runs), 2, runs)  # every run section stays, the newest last

    def test_the_report_next_step(self):
        import scheduled
        ref = ".deps-review/issues/report.md"
        self.assertEqual(scheduled.next_step([{"package": "x"}], "allow", ref),
                         "in a clone, `/deps-review audit`, then `/clear` and `/deps-review plan` and `publish` to "
                         "batch the findings in the report (.deps-review/issues/report.md)")
        self.assertEqual(scheduled.next_step([], "allow", ref),
                         "nothing: no open advisory or outdated package outside the batches; the next weekly run "
                         "checks again")
        self.assertTrue(scheduled.next_step([{"package": "x"}], "offline", ref).startswith("name a network choice"))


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

    def audit(self, *args, code=0, network="offline", replay=None, variables=None):
        """deps.py audit --json under network; replay is {name: (request, response)} written as the recordings
        every command and request is answered from (transport.py's format)."""
        env = {k: v for k, v in os.environ.items()
               if not k.lower().startswith(("npm_config_", "yarn_", "corepack_", "pip_", "uv_", "deps_review_"))}
        env.update(PYTHONIOENCODING="utf-8", HOME=self.tmp, USERPROFILE=self.tmp, APPDATA=self.tmp,
                   COMPOSER_HOME=os.path.join(self.tmp, "composer-home"), **(variables or {}))
        if replay is not None:
            folder = os.path.join(self.tmp, "recordings")
            os.makedirs(folder, exist_ok=True)
            for name, (request, response) in replay.items():
                with open(os.path.join(folder, name + ".json"), "w", encoding="utf-8") as f:
                    self.json.dump({"request": request, "response": response}, f)
            env["DEPS_REVIEW_REPLAY"] = folder
        result = self.subprocess.run([sys.executable, os.path.join(SCRIPTS, "deps.py"), "audit", "--json",
                                      "--network", network, *args], cwd=self.project, env=env,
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
        # read as Windows paths on every system: on Linux os.path.basename kept the whole `..\\libs\\mylib`
        self.assertEqual(report["not_sent"], [{"name": "mylib", "reason": "path"}, {"name": "tool", "reason": "path"}])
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


class ProjectFiles(Project):
    """The readers every ecosystem shares (ecosystems/_common.py), through the audit and the runtimes()
    each module exposes: inputs the mutation check found no test using."""

    def test_a_manifest_holding_json_that_is_not_an_object_fails_with_that_reason(self):
        self.make({"package.json": "[]"})
        report = self.manifest(self.audit(), "package.json")
        self.assertEqual(report["failed"], "ValueError: package.json holds no JSON object")

    def test_composer_without_a_lockfile_says_so(self):
        self.make({"composer.json": {"name": "me/app", "require": {"monolog/monolog": "^2.0"}}})
        report = self.manifest(self.audit(), "composer.json")
        self.assertNotIn("failed", report)
        self.assertIn("no composer.lock: installed versions come from composer alone", report["notes"])
        self.assertEqual([(d["name"], d["installed"]) for d in report["dependencies"]], [("monolog/monolog", None)])

    def test_the_node_version_comes_from_nvmrc_when_engines_names_none(self):
        from ecosystems import npm
        self.make({"apps/web/package.json": {"name": "web"}, ".nvmrc": "v20.11.1\n"})
        manifest = os.path.join(self.project, "apps", "web", "package.json")
        self.assertEqual(npm.runtimes(manifest, self.project),
                         [{"product": "nodejs", "version": "v20.11.1", "declared_in": ".nvmrc"}])

    def test_no_engines_and_no_version_file_declare_no_runtime(self):
        from ecosystems import npm
        self.make({"package.json": {"name": "web"}})
        self.assertEqual(npm.runtimes(os.path.join(self.project, "package.json"), self.project), [])

    def test_json_after_a_warning_spanning_several_lines_is_read(self):
        from ecosystems._common import json_docs
        self.assertEqual(json_docs('Warning: the lock file is not up to date\n{\n  "installed": []\n}\n'),
                         [{"installed": []}])
        self.assertEqual(json_docs('{"type": "a"}\n{"type": "b"}\n'), [{"type": "a"}, {"type": "b"}])
        self.assertEqual(json_docs("not json 1"), [])


def npm_answers(outdated, audit):
    """Recordings of `npm outdated --json` and `npm audit --json` run at the project's root."""
    return {"outdated": ({"command": ["npm", "outdated", "--json"], "cwd": "."}, {"exit": 1, "stdout": outdated}),
            "audit": ({"command": ["npm", "audit", "--json"], "cwd": "."}, {"exit": 1, "stdout": audit})}


class NpmOutput(Project):
    """npm's own outdated and audit output, read under the package-manager choice: inputs the mutation check
    found no test using."""
    LOCK = {"lockfileVersion": 3, "packages": {"": {"name": "app"}, **{
        "node_modules/%s" % n: {"version": v, "resolved": "https://registry.npmjs.org/%s/-/%s-%s.tgz" % (n, n, v)}
        for n, v in (("lodash", "4.17.20"), ("react", "18.0.0"), ("chalk", "4.1.2"))}}}
    PACKAGE = {"name": "app", "dependencies": {"lodash": "^4.17.0", "react": "^18.0.0", "chalk": "^4.0.0"}}

    def run_npm(self, outdated, audit):
        self.make({"package.json": self.PACKAGE, "package-lock.json": self.LOCK})
        return self.manifest(self.audit(network="package-manager", replay=npm_answers(outdated, audit)), "package.json")

    def test_only_a_package_behind_its_latest_version_is_outdated(self):
        report = self.run_npm({"lodash": {"current": "4.17.20", "wanted": "4.17.21", "latest": "4.17.21"},
                               "react": {"current": "18.0.0", "wanted": "18.0.0", "latest": "18.0.0"},
                               "chalk": {"current": "4.1.2", "wanted": "4.1.2"}}, {})
        self.assertEqual([(o["name"], o["installed"], o["latest"]) for o in report["outdated"]],
                         [("lodash", "4.17.20", "4.17.21")])
        self.assertEqual([n for n in report["notes"] if "failed" in n], [])

    def test_npm_6_advisories_take_the_versions_found_and_need_no_link(self):
        legacy = {"advisories": {"1523": {"module_name": "lodash", "id": 1523, "title": "Prototype Pollution",
                                          "severity": "high", "cves": ["CVE-2019-10744"], "patched_versions": ">=4.17.12",
                                          "findings": [{"version": "4.17.11"}]}}}
        report = self.run_npm({}, legacy)
        self.assertEqual([(a["package"], a["installed"], a["advisory"], a["url"], a["first_fixed"])
                          for a in report["advisories"]],
                         [("lodash", "4.17.11", "npm-1523", "", "4.17.12")])  # the version npm found, not the lock's

    def test_a_pre_release_label_that_is_lower_by_semver_precedence_is_not_outdated(self):
        self.LOCK = dict(self.LOCK, packages=dict(self.LOCK["packages"], **{"node_modules/react": {
            "version": "19.0.0-beta2", "resolved": "https://registry.npmjs.org/react/-/react-19.0.0-beta2.tgz"}}))
        report = self.run_npm({"react": {"current": "19.0.0-beta2", "wanted": "19.0.0-beta2", "latest": "19.0.0-beta11"},
                               "lodash": {"current": "4.17.20", "wanted": "4.17.21", "latest": "4.17.21"}}, {})
        self.assertEqual([o["name"] for o in report["outdated"]], ["lodash"])  # beta11 sorts before beta2

    def test_a_failed_outdated_run_is_noted(self):
        report = self.run_npm({"error": {"code": "E404", "summary": "Not found"}}, {})
        self.assertIn("npm outdated --json failed: E404 Not found", report["notes"])


class NpmProjectCode(Project):
    def test_engines_without_a_version_fall_back_to_the_version_file(self):
        from ecosystems import npm
        for node in ("*", 18, None):
            with self.subTest(node=node):
                self.make({"package.json": {"name": "web", "engines": {"node": node}}, ".node-version": "20.1.0\n"})
                self.assertEqual(npm.runtimes(os.path.join(self.project, "package.json"), self.project),
                                 [{"product": "nodejs", "version": "20.1.0", "declared_in": ".node-version"}])

    def test_a_dev_engines_package_manager_npm_cannot_vouch_for_keeps_it_from_running(self):
        from ecosystems import npm
        for wanted in ({"name": "bun"}, {"name": "npm", "version": "https://evil.example/npm.tgz"}, ["npm"]):
            with self.subTest(wanted=wanted):
                self.make({"package.json": {"name": "web", "devEngines": {"packageManager": wanted}}})
                self.assertEqual(npm.runs_project_code("npm", self.project, self.project),
                                 "devEngines.packageManager in package.json")
        self.make({"package.json": {"name": "web", "devEngines": {"packageManager": {"name": "pnpm", "version": "^9"}}}})
        self.assertIsNone(npm.runs_project_code("npm", self.project, self.project))

    def test_the_audit_hands_every_private_name_to_the_transport_guard(self):
        from ecosystems import npm
        from transport import Transport
        self.make({"package.json": {"name": "@me/app", "dependencies": {"@me/ui": "^1.0.0", "local": "file:../local",
                                                                       "lodash": "^4.17.0"}}})
        transport = Transport(self.project, "offline")
        npm.audit(os.path.join(self.project, "package.json"), transport, {})
        self.assertEqual([transport.is_private(n) for n in ("@me/ui", "@me/other", "local", "lodash")],
                         [True, True, True, False])


COMPOSER_ENV = {"COMPOSER_ROOT_VERSION": "dev-main", "COMPOSER_HOME": "<fresh folder>", "COMPOSER_CACHE_DIR": "<fresh folder>"}
COMPOSER_FLAGS = ["--locked", "--format=json", "--no-plugins", "--no-scripts", "--no-interaction"]
MONOLOG = {"name": "monolog/monolog", "version": "2.9.1", "notification-url": "https://packagist.org/downloads/",
           "dist": {"type": "zip", "url": "https://api.github.com/repos/Seldaek/monolog/zipball/abc"}}


class ComposerSources(Project):
    """Where composer.json says packages come from, and what composer and Packagist answer: inputs the
    mutation check found no test using."""

    def sources(self, repositories):
        from ecosystems import composer
        self.make({"composer.json": {"name": "me/app"}})
        os.environ["COMPOSER_HOME"], old = os.path.join(self.tmp, "composer-home"), os.environ.get("COMPOSER_HOME")
        try:
            return composer.private_sources(self.project, {"repositories": repositories})
        finally:
            os.environ.pop("COMPOSER_HOME") if old is None else os.environ.__setitem__("COMPOSER_HOME", old)

    def test_packagist_named_as_a_composer_repository_is_public(self):
        self.assertEqual(self.sources([{"type": "composer", "url": "https://repo.packagist.org"}]), [])

    def test_packagist_url_under_another_type_or_an_entry_of_unknown_shape_is_private(self):
        self.assertEqual(len(self.sources([{"type": "vcs", "url": "https://packagist.org"}])), 1)
        self.assertEqual(self.sources(["https://example.org/repo"]), ["unknown repository ? in composer.json"])

    def test_a_failed_composer_audit_is_noted(self):
        self.make({"composer.json": {"name": "me/app", "require": {"monolog/monolog": "^2.0"}},
                   "composer.lock": {"packages": [MONOLOG], "packages-dev": []}})
        command = lambda verb, *extra: {"command": ["composer", verb, *extra, *COMPOSER_FLAGS], "cwd": ".",
                                        "env": COMPOSER_ENV}
        report = self.manifest(self.audit(network="package-manager", replay={
            "outdated": (command("outdated", "--direct"), {"exit": 0, "stdout": {"locked": []}}),
            "audit": (command("audit"), {"exit": 1, "stdout": "Could not read the lock file"})}), "composer.json")
        self.assertIn("composer audit --locked --format=json --no-plugins --no-scripts --no-interaction failed: "
                      "exit 1 with no JSON output", report["notes"])

    def test_packagist_and_osv_out_of_reach_are_noted(self):
        from ecosystems import composer
        from transport import Transport

        class Down(Transport):
            def _http(self, request, accept=None):
                raise OSError("unreachable")

        self.make({"composer.json": {"name": "me/app", "require": {"monolog/monolog": "^2.0"},
                                     "repositories": [{"type": "path", "url": "../lib"}]},
                   "composer.lock": {"packages": [MONOLOG], "packages-dev": []}})
        report = composer.audit(os.path.join(self.project, "composer.json"), Down(self.project, "allow"), {})
        self.assertIn("repo.packagist.org unreachable: unreachable", report["notes"])
        self.assertIn("api.osv.dev unreachable: unreachable", report["notes"])

    def test_a_release_published_as_a_zip_names_its_repository_from_the_zip_url(self):
        from ecosystems import composer

        class Packagist:
            def get_json(self, url):
                return {"packages": {"me/lib": [{"version": "2.0.0", "dist": {
                    "url": "https://api.github.com/repos/me/lib/zipball/0123abc"}}]}}

        self.assertEqual(composer.packagist_latest(Packagist(), "me/lib"), ("2.0.0", "https://github.com/me/lib"))


def packagist_entry(name, version):
    """A composer.lock entry Packagist served: its notification url, a GitHub zip and git source."""
    return {"name": name, "version": version, "notification-url": "https://packagist.org/downloads/",
            "source": {"type": "git", "url": "https://github.com/%s.git" % name, "reference": "1a2b3c4"},
            "dist": {"type": "zip", "url": "https://api.github.com/repos/%s/zipball/1a2b3c4" % name}}


class BranchInstalls(Project):
    """A package installed from a branch (`dev-main`, the `2.x-dev` branch alias) has no version to compare:
    it is reported on a branch, never as an outdated major, and no batch upgrades it."""

    def composer_report(self, network="package-manager"):
        self.make({"composer.json": {"name": "me/app", "require": {
                       "monolog/monolog": "^2.0", "acme/widget": "dev-main", "acme/tools": "2.x-dev"}},
                   "composer.lock": {"packages": [MONOLOG, packagist_entry("acme/widget", "dev-main"),
                                                  packagist_entry("acme/tools", "2.x-dev")], "packages-dev": []}})
        command = lambda verb, *extra: {"command": ["composer", verb, *extra, *COMPOSER_FLAGS], "cwd": ".",
                                        "env": COMPOSER_ENV}
        # composer outdated prints a branch install with its commit, and the newest release as its latest
        locked = [{"name": "monolog/monolog", "version": "2.9.1", "latest": "3.5.0", "latest-status": "update-possible"},
                  {"name": "acme/widget", "version": "dev-main 1a2b3c4", "latest": "v3.1.0", "latest-status": "update-possible"},
                  {"name": "acme/tools", "version": "2.x-dev 1a2b3c4", "latest": "3.0.0", "latest-status": "update-possible"}]
        return self.manifest(self.audit(network=network, replay={
            "outdated": (command("outdated", "--direct"), {"exit": 0, "stdout": {"locked": locked}}),
            "audit": (command("audit"), {"exit": 0, "stdout": {"advisories": {}}})}), "composer.json")

    def test_a_composer_branch_install_is_on_a_branch_not_outdated(self):
        report = self.composer_report()
        self.assertEqual([(o["name"], o["update"]) for o in report["outdated"]], [("monolog/monolog", "major")])
        self.assertEqual(report["branch"], [
            {"name": "acme/tools", "installed": "2.x-dev 1a2b3c4", "latest": "3.0.0"},
            {"name": "acme/widget", "installed": "dev-main 1a2b3c4", "latest": "v3.1.0"}])

    def test_the_text_report_lists_branch_installs_on_their_own_line(self):
        import deps
        report = {"path": "composer.json", "ecosystem": "composer", "manager": "composer", "advisories": [],
                  "outdated": [], "not_sent": [], "notes": [], "support": [],
                  "branch": [{"name": "acme/widget", "installed": "dev-main 1a2b3c4", "latest": "v3.1.0"}]}
        sent = type("Sent", (), {"commands": [], "requests": []})()
        text = deps.text_report([report], sent, "package-manager", "nothing")
        self.assertIn("  on a branch (1): acme/widget dev-main 1a2b3c4 (latest v3.1.0)", text.splitlines())

    def test_a_branch_is_told_apart_from_a_pre_release(self):
        for version in ("dev-main", "dev-feature/x 1a2b3c4", "DEV-master", "2.x-dev", "1.0.x-dev abc", "v2.x-dev"):
            with self.subTest(version=version):
                self.assertTrue(versions.branch(version))
        for version in ("1.0.0", "1.0.0-dev", "2.0.dev1", "1.0.0-beta", "3.0.0-dev.1", "", None, "devtools-1.0"):
            with self.subTest(version=version):
                self.assertFalse(versions.branch(version))

    def test_an_advisory_on_a_branch_install_is_left_out_of_every_batch(self):
        import batches
        findings = [{"id": "DEP-001", "finding": "advisory", "manifest": "composer.json", "package": "acme/widget",
                     "installed": "dev-main", "first_fixed": "3.1.0", "severity": "high"},
                    {"id": "DEP-002", "finding": "advisory", "manifest": "composer.json", "package": "monolog/monolog",
                     "installed": "2.9.1", "first_fixed": "2.9.2", "severity": "high"}]
        units, left_out = batches.upgrades(findings)
        self.assertEqual([u["package"] for u in units], ["monolog/monolog"])
        self.assertEqual(left_out, [{"id": "DEP-001",
                                     "reason": "acme/widget: installed from a branch, no version to upgrade from"}])

    def test_npm_and_python_git_installs_stay_vcs_and_never_outdated(self):
        self.make({"package.json": {"name": "web", "dependencies": {"widget": "github:acme/widget#main"}},
                   "package-lock.json": {"lockfileVersion": 3, "packages": {"": {"name": "web"}, "node_modules/widget": {
                       "version": "1.0.0", "resolved": "git+ssh://git@github.com/acme/widget.git#1a2b3c4"}}},
                   "py/requirements.txt": "widget @ git+https://github.com/acme/widget@main\n"})
        report = self.audit(network="package-manager", replay=npm_answers(
            {"widget": {"current": "1.0.0", "wanted": "git", "latest": "2.0.0"}}, {}))
        for path in ("package.json", "py/requirements.txt"):
            with self.subTest(path=path):
                manifest = self.manifest(report, path)
                self.assertEqual(manifest["outdated"], [])
                self.assertEqual(manifest["not_sent"], [{"name": "widget", "reason": "vcs"}])
                self.assertEqual(manifest.get("branch", []), [])


class PythonIndexes(Project):
    """Index settings that make every package private: inputs the mutation check found no test using."""
    PYPROJECT = '[project]\nname = "app"\nversion = "1.0"\ndependencies = ["requests>=2.0", "rich>=13"]\n'

    def not_sent(self, extra="", env=None):
        self.make({"pyproject.toml": self.PYPROJECT + extra})
        report = self.manifest(self.audit(variables=env), "pyproject.toml")
        return sorted(n["name"] for n in report["not_sent"])

    def test_no_index_in_the_environment_or_uv_settings_keeps_every_package_home(self):
        self.assertEqual(self.not_sent(env={"PIP_NO_INDEX": "1"}), ["requests", "rich"])
        self.assertEqual(self.not_sent("\n[tool.uv]\nno-index = true\n"), ["requests", "rich"])

    def test_a_uv_index_other_than_pypi_is_private_and_pypi_itself_is_not(self):
        self.assertEqual(self.not_sent('\n[[tool.uv.index]]\nname = "corp"\nurl = "https://pypi.corp.example/simple"\n'),
                         ["requests", "rich"])
        self.assertEqual(self.not_sent('\n[[tool.uv.index]]\nname = "pypi"\nurl = "https://pypi.org/simple"\n'), [])

    def test_a_release_whose_every_file_was_yanked_is_not_published(self):
        from ecosystems import python
        self.assertEqual(python.published({"releases": {"1.0": [{"yanked": False}], "2.0": [{"yanked": True}],
                                                        "2.1": [{"yanked": True}, {"yanked": False}], "3.0": []}}),
                         ["1.0", "2.1", "3.0"])


class ReleaseNotes(unittest.TestCase):
    """How one release's notes are read (impact.py): inputs the mutation check found no test using."""
    BASE = "https://github.com/o/r"

    def read(self, body):
        import impact
        return impact.read_release({"body": body}, "2.0.0", self.BASE)

    def test_lines_under_a_documentation_or_chores_heading_are_no_benefit(self):
        benefits, costs = self.read("## Documentation\n- Fix typo in the README (#12)\n\n"
                                    "## Bug fixes\n- Fix a crash on empty input (#13)\n")
        self.assertEqual([(b["kind"], b["quote"], b["link"]) for b in benefits],
                         [("fix", "Fix a crash on empty input (#13)", self.BASE + "/issues/13")])
        self.assertEqual(costs, [])

    def test_a_short_line_ending_in_a_colon_heads_the_bullets_after_it(self):
        benefits, costs = self.read("Noteworthy BC Breaks:\n\n- Changed `Foo.bar()` to take two arguments\n")
        self.assertEqual(benefits, [])
        self.assertEqual([(c["kind"], c["quote"], c["apis"]) for c in costs],
                         [("breaking", "Changed `Foo.bar()` to take two arguments", ["Foo.bar"])])

    def test_a_file_name_is_no_api(self):
        import impact
        self.assertEqual(impact.apis("Removed support for `config.json` and `app.yaml`", "pkg"), [])
        self.assertEqual(impact.apis("Removed `Client.send()`", "pkg"), ["Client.send"])

    def test_a_repository_off_github_gets_a_note_instead_of_a_changelog(self):
        import impact
        from transport import Transport
        item = {"name": "lib", "installed": "1.0.0", "repository": "https://gitlab.com/o/lib"}
        result = impact.upgrade(item, "2.0.0", {"advisories": []}, None, "package.json", Transport(".", "allow"), {})
        self.assertEqual((result["changelog"], result["notes"]),
                         (None, ["changelog not read: https://gitlab.com/o/lib is not on GitHub, read its changelog there"]))


class BotPullRequestSteps(Project):
    """The Next line of `prs` for each mix of verdicts, and its refusal of a tracked ledger: inputs the mutation
    check found no test using (prs.py)."""

    def pull(self, number, verdict, security=False):
        return {"number": number, "verdict": verdict, "security": security}

    def test_the_next_step_follows_the_verdicts(self):
        import prs
        p = self.pull
        cases = [
            ([p(21, "merge", True), p(23, "merge"), p(4, "check")],
             "`/deps-review audit` after you merge #21, #23 on GitHub (fixes advisories; verdicts in .deps-review/prs.md)"),
            ([p(21, "merge")],
             "`/deps-review audit` after you merge #21 on GitHub (sourced benefits, no changed API used here; "
             "verdicts in .deps-review/prs.md)"),
            ([p(5, "update-code"), p(4, "check")],
             "`/deps-review prs` after the code listed for #5 in .deps-review/prs.md is changed on its branch"),
            ([p(4, "check"), p(7, "wait")], "`/deps-review prs` after you check #4 by hand (reasons in .deps-review/prs.md)"),
            ([p(7, "wait")], "`/deps-review audit` (the open pull requests can wait: none brings a sourced benefit)"),
        ]
        for pulls, step in cases:
            with self.subTest(verdicts=[x["verdict"] for x in pulls]):
                self.assertEqual(prs.next_step(pulls), step)

    def test_a_ledger_git_tracks_is_refused_before_anything_runs(self):
        self.make({"package.json": LODASH, ".deps-review/network.json": {"choice": "allow"}})
        env = {k: v for k, v in os.environ.items() if not k.lower().startswith("deps_review_")}
        result = self.subprocess.run([sys.executable, os.path.join(SCRIPTS, "deps.py"), "prs"], cwd=self.project,
                                     env=dict(env, PYTHONIOENCODING="utf-8"), capture_output=True, text=True,
                                     encoding="utf-8", timeout=120)
        self.assertEqual(result.returncode, 6, result.stdout + result.stderr)
        self.assertIn("Next: remove .deps-review/ from the repository, then `/deps-review prs`", result.stdout)


class TransportSeam(unittest.TestCase):
    """transport.py's own promises, checked with local programs and a local HTTP server only: inputs the
    mutation check found no test using (every other test replays recordings)."""

    def setUp(self):
        import shutil
        import tempfile
        from unittest import mock
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, "project")
        os.makedirs(self.root)
        patcher = mock.patch.dict(os.environ, {"NO_PROXY": "*", "no_proxy": "*"})
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in ("DEPS_REVIEW_REPLAY", "DEPS_REVIEW_RECORD", "HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
            os.environ.pop(name, None)

    def transport(self, choice, **variables):
        from unittest import mock
        from transport import Transport
        with mock.patch.dict(os.environ, variables):
            return Transport(self.root, choice)

    def python(self):
        return os.path.splitext(os.path.basename(sys.executable))[0]  # python, found on PATH outside the project

    def test_a_command_runs_with_its_variables_and_a_fresh_folder_that_exists(self):
        from unittest import mock
        script = "import os; print(os.environ['X'], os.path.isdir(os.environ['COMPOSER_HOME']))"
        with mock.patch.dict(os.environ, {"PATH": os.path.dirname(sys.executable) + os.pathsep + os.environ["PATH"]}):
            code, out = self.transport("package-manager").run([self.python(), "-c", script], self.root,
                                                               {"X": "set"}, ("COMPOSER_HOME",))
        self.assertEqual((code, out.strip()), (0, "set True"))

    def test_a_recorded_command_replays_the_same_answer(self):
        from unittest import mock
        folder = os.path.join(self.tmp, "recordings")
        argv = [self.python(), "-c", "import json; print(json.dumps({'a': 1}))"]
        with mock.patch.dict(os.environ, {"PATH": os.path.dirname(sys.executable) + os.pathsep + os.environ["PATH"]}):
            recorded = self.transport("package-manager", DEPS_REVIEW_RECORD=folder).run(argv, self.root)
        saved = [f for f in os.listdir(folder) if f.endswith(".json")]
        self.assertEqual(len(saved), 1)
        with open(os.path.join(folder, saved[0]), encoding="utf-8") as f:
            self.assertEqual(self.json_load(f), {"request": {"command": argv, "cwd": "."},
                                                 "response": {"exit": 0, "stdout": {"a": 1}}})
        replayed = self.transport("package-manager", DEPS_REVIEW_REPLAY=folder).run(argv, self.root)
        self.assertEqual(recorded[0], replayed[0])
        self.assertEqual(self.json_loads(recorded[1]), self.json_loads(replayed[1]))

    @staticmethod
    def json_load(f):
        import json
        return json.load(f)

    @staticmethod
    def json_loads(text):
        import json
        return json.loads(text)

    def test_a_recorded_request_replays_the_same_answer(self):
        import http.server
        import json
        import threading

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = json.dumps({"version": "1.2.3"}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = "http://127.0.0.1:%d/lodash/latest" % server.server_address[1]
        folder = os.path.join(self.tmp, "recordings")
        self.assertEqual(self.transport("allow", DEPS_REVIEW_RECORD=folder).get_json(url), {"version": "1.2.3"})
        self.assertEqual(len(os.listdir(folder)), 1)
        server.shutdown()
        self.assertEqual(self.transport("allow", DEPS_REVIEW_REPLAY=folder).get_json(url), {"version": "1.2.3"})

    def test_a_private_scope_is_caught_in_a_path_or_a_body(self):
        from transport import PrivacyError
        transport = self.transport("allow")
        transport.mark_private(scopes={"@acme"})
        self.assertEqual(transport.carried_private("https://registry.npmjs.org/@acme/ui/latest"), "@acme")
        self.assertEqual(transport.carried_private("https://api.osv.dev/v1/querybatch",
                                                   {"queries": [{"package": {"name": "@acme/ui"}}]}), "@acme")
        self.assertIsNone(transport.carried_private("https://registry.npmjs.org/@acmecorp/ui/latest"))
        with self.assertRaises(PrivacyError):
            transport.get_json("https://registry.npmjs.org/@acme/ui/latest")


class LedgerLock(unittest.TestCase):
    """Parallel audit workers take turns through .deps-review/lock (orchestrate fan-out)."""

    def setUp(self):
        import ledger
        import tempfile
        self.ledger_module = ledger
        self.root = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.root, ledger.FOLDER))
        self.ledger = ledger.Ledger(self.root)

    def open_refusing(self, error, times):
        real = os.open
        calls = []

        def fake(path, flags, *rest):
            calls.append(path)
            if len(calls) <= times:
                raise error
            return real(path, flags, *rest)
        return fake, calls

    def test_a_lock_being_deleted_on_windows_is_waited_for(self):
        from unittest import mock
        fake, calls = self.open_refusing(PermissionError(13, "Permission denied"), 2)
        with mock.patch.object(self.ledger_module.os, "name", "nt"), \
                mock.patch.object(self.ledger_module.os, "open", fake):
            with self.ledger.lock():
                self.assertTrue(os.path.exists(self.ledger.path("lock")))
        self.assertEqual(len(calls), 3)
        self.assertFalse(os.path.exists(self.ledger.path("lock")))

    def test_a_denied_lock_elsewhere_is_an_error(self):
        from unittest import mock
        fake, _ = self.open_refusing(PermissionError(13, "Permission denied"), 1)
        with mock.patch.object(self.ledger_module.os, "name", "posix"), \
                mock.patch.object(self.ledger_module.os, "open", fake):
            with self.assertRaises(PermissionError):
                with self.ledger.lock():
                    pass
