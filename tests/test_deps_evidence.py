"""Tests for what a deps-review audit and plan report beyond the package managers' own answers: the wanted
version computed from the registry and the manifest's constraint, the runtime's end of life for Composer
and Python, release notes read bullet by bullet, and upgrades whose target versions constrain each other
kept in one batch. Run through deps.py's CLI on the recorded fixtures, as tests/test_deps.py does.
Run: python -m unittest discover -s tests"""
import json

from test_deps import Fixture, root_manifest
from test_deps_plan import Plan


def outdated(manifest):
    return {o["name"]: o for o in manifest["outdated"]}


class NpmWanted(Fixture):
    name = "npm"

    def test_without_npm_outdated_wanted_comes_from_the_registry_and_the_declared_range(self):
        manifest = root_manifest(self.audit("--network", "allow"))
        self.assertTrue(any("npm outdated not run" in n for n in manifest["notes"]), manifest["notes"])
        found = {name: (o["installed"], o["wanted"], o["latest"]) for name, o in outdated(manifest).items()}
        self.assertEqual(found, {"chalk": ("4.1.2", "4.1.2", "6.0.1"),  # ^4.1.2: 4.1.2 is chalk 4's last release
                                 "lodash": ("4.17.20", "4.18.1", "4.18.1"),  # ^4.17.20 allows the latest
                                 "minimist": ("1.2.5", "1.2.5", "1.2.8"),  # pinned
                                 "semver": ("7.5.1", "7.5.4", "7.8.6"),  # ~7.5.1 stays in 7.5
                                 "vue": ("2.7.16", "2.7.16", "3.5.47")})
        self.assertNotIn("wanted unknown", self.deps("audit").stdout)

    def test_the_latest_versions_peers_are_kept_for_plan_optional_ones_left_out(self):
        found = outdated(root_manifest(self.audit("--network", "allow")))
        self.assertEqual(found["vue"]["requires"], {})  # vue 3.5.47's only peer, typescript, is optional
        self.assertEqual(found["lodash"]["requires"], {})


class PnpmWanted(Fixture):
    name = "pnpm"

    def test_pnpm_projects_get_wanted_from_the_registry_too(self):
        found = {name: o["wanted"] for name, o in outdated(root_manifest(self.audit("--network", "allow"))).items()}
        self.assertEqual(found, {"chalk": "4.1.2", "minimist": "1.2.5", "semver": "7.5.4"})


class ComposerEvidence(Fixture):
    name = "composer"

    def test_without_composer_wanted_comes_from_packagist_and_the_constraint(self):
        manifest, = self.audit("--network", "allow")["manifests"]
        found = {name: (o["installed"], o["wanted"], o["latest"]) for name, o in outdated(manifest).items()}
        self.assertEqual(found, {"guzzlehttp/guzzle": ("7.17.4", "7.19.1", "8.8.1"),  # ^7.17
                                 "monolog/monolog": ("2.11.1", "2.11.1", "3.14.0"),  # ^2.3: 2.11.1 is the last 2.x
                                 "phpstan/phpstan": ("1.4.0", "1.12.34", "2.4.0"),  # ^1.4
                                 "symfony/polyfill-mbstring": ("v1.30.0", "v1.44.1", "v1.44.1"),
                                 "symfony/process": ("v5.4.40", "v5.4.54", "v8.2.2")})  # ^5.4

    def test_what_the_latest_version_requires_comes_from_packagist(self):
        manifest, = self.audit("--network", "allow")["manifests"]
        found = outdated(manifest)
        self.assertEqual(found["monolog/monolog"]["requires"], {"psr/log": "^2.0 || ^3.0"})  # php left out
        self.assertEqual(found["guzzlehttp/guzzle"]["requires"]["guzzlehttp/psr7"], "^3.6.2")

    def test_end_of_life_of_the_php_version_composer_json_requires(self):
        manifest, = self.audit("--network", "allow")["manifests"]
        php = {s["product"]: s for s in manifest["support"]}["php"]
        self.assertEqual((php["kind"], php["version"], php["cycle"], php["eol"], php["ended"], php["declared_in"]),
                         ("runtime", "^8.1", "8.1", "2025-12-31", True, "composer.json require.php"))
        self.assertEqual(php["link"], "https://endoflife.date/php")

    def test_a_breaking_change_bullet_is_never_a_benefit(self):
        manifest, = self.audit("--network", "allow")["manifests"]
        monolog = outdated(manifest)["monolog/monolog"]["impact"]
        three = [b for b in monolog["benefits"] if b["version"] == "3.0.0"]
        self.assertEqual(three, [], three)  # 3.0.0's notes list BC breaks and deprecations only
        breaking = [c for c in monolog["breaking"] if c["version"] == "3.0.0"]
        # the wrapped bullet is read whole, from its first line
        self.assertIn("`FormatterInterface`, `HandlerInterface`, `ProcessorInterface`, etc. changed to contain "
                      "`LogRecord $record` instead of `array $record` parameter types.",
                      "\n".join(c["quote"] for c in breaking))
        self.assertIn(("breaking", "The minimum supported PHP version is now `8.1.0`."),
                      {(c["kind"], c["quote"]) for c in breaking})
        self.assertIn(("deprecated", "`Logger::getLevelName()` is now deprecated."),
                      {(c["kind"], c["quote"]) for c in breaking})
        self.assertFalse([c for c in breaking if c["quote"].startswith("be possible by")], breaking)


class PythonEvidence(Fixture):
    name = "python"

    def setUp(self):
        super().setUp()
        for name in list(self.env):  # the user's pip and uv settings stay out, as in test_deps.Python
            if name.upper().startswith(("PIP_", "UV_")):
                self.env.pop(name)
        self.env.update(APPDATA=self.tmp, XDG_CONFIG_HOME=self.tmp, ProgramData=self.tmp)

    def manifests(self):
        return {m["path"]: m for m in self.audit("--network", "allow")["manifests"]}

    def test_wanted_comes_from_pypi_and_the_declared_specifier(self):
        manifests = self.manifests()
        found = {(path, name): o["wanted"] for path, m in manifests.items() for name, o in outdated(m).items()}
        self.assertEqual(found, {("pyproject.toml", "pyjwt"): "2.15.1",  # >=2.0
                                 ("pyproject.toml", "requests"): "2.34.2",  # >=2.25,<3
                                 ("legacy/pyproject.toml", "pyjwt"): "2.0.0",  # Poetry's exact version
                                 ("legacy/pyproject.toml", "urllib3"): "1.26.2",
                                 ("tools/requirements.txt", "idna"): "2.10",  # ==2.10
                                 ("tools/requirements.txt", "pyjwt"): "2.0.0",
                                 ("tools/requirements.txt", "urllib3"): "1.26.2"})

    def test_what_the_latest_version_requires_comes_from_pypi(self):
        requests = outdated(self.manifests()["pyproject.toml"])["requests"]
        self.assertEqual(requests["requires"], {"charset-normalizer": "<4,>=2", "idna": "<4,>=2.5",
                                                "urllib3": "<3,>=1.26", "certifi": ">=2023.5.7"})  # extras left out

    def test_end_of_life_of_the_python_version_the_project_requires(self):
        manifests = self.manifests()
        rows = {path: [(s["product"], s["kind"], s["version"], s["cycle"], s["eol"], s["declared_in"])
                       for s in m["support"]] for path, m in manifests.items()}
        self.assertEqual(rows["pyproject.toml"],
                         [("python", "runtime", ">=3.10", "3.10", "2026-10-01", "pyproject.toml requires-python")])
        self.assertEqual(rows["legacy/pyproject.toml"],
                         [("python", "runtime", "^3.10", "3.10", "2026-10-01",
                           "legacy/pyproject.toml tool.poetry.dependencies.python")])


class PeerBatches(Plan):
    """The plan ledger plus upgrades whose target versions require other packages, as the audit stores them
    from the registry (the npm peerDependencies of @vitejs/plugin-vue 5.2.1, react-redux 9.2.0 and
    babel-loader 9.2.1)."""

    def setUp(self):
        super().setUp()
        with open(self.ledger("findings.json"), encoding="utf-8") as f:
            data = json.load(f)
        web = {"finding": "outdated", "status": "open", "manifest": "apps/web/package.json", "ecosystem": "npm",
               "manager": "npm", "dev": False, "wanted": None, "repository": None, "sources": ["npm outdated"]}
        for number, name, installed, latest, update, requires in (
                (23, "@vitejs/plugin-vue", "4.6.2", "5.2.1", "major", {"vite": "^5.0.0 || ^6.0.0", "vue": "^3.2.25"}),
                (24, "vite", "4.5.3", "6.0.0", "major", {}),
                (25, "react-redux", "9.1.0", "9.2.0", "minor", {"react": "^18.0 || ^19"}),
                (26, "babel-loader", "8.3.0", "9.2.1", "major", {"@babel/core": "^7.12.0", "webpack": ">=5"})):
            data["findings"].append(dict(web, key="apps/web/package.json|outdated|" + name, name=name, installed=installed,
                                         latest=latest, update=update, requires=requires, id="DEP-%03d" % number))
        data["next"] = 27
        with open(self.ledger("findings.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, indent=1)

    def test_a_plugin_moves_with_the_host_its_target_requires(self):
        batches = self.plan()["batches"]
        plugin = next(b for b in batches if "@vitejs/plugin-vue" in {u["package"] for u in b["upgrades"]})
        # vite 6.0.0 and vue 3.5.47 are the versions plugin-vue 5.2.1 needs; vue's is also its security fix
        self.assertEqual([(u["package"], u["from"], u["to"]) for u in plugin["upgrades"]],
                         [("@vitejs/plugin-vue", "4.6.2", "5.2.1"), ("vite", "4.5.3", "6.0.0"), ("vue", "2.7.16", "3.5.47")])
        self.assertEqual((plugin["kind"], plugin["update"]), ("security", "major"))
        self.assertEqual(plugin["title"], "@vitejs/plugin-vue 4.6.2 -> 5.2.1, vite 4.5.3 -> 6.0.0, vue 2.7.16 -> 3.5.47 "
                                          "in apps/web/package.json")
        self.assertEqual([c["command"] for c in plugin["commands"]],
                         ["npm install @vitejs/plugin-vue@5.2.1", "npm install vite@6.0.0", "npm install vue@3.5.47"])
        moved = [u["package"] for b in batches for u in b["upgrades"]]
        self.assertEqual([moved.count(p) for p in ("@vitejs/plugin-vue", "vite", "vue")], [1, 1, 1])

    def test_a_peer_the_installed_host_does_not_meet_joins_the_hosts_batch(self):
        batches = self.plan()["batches"]
        react = next(b for b in batches if "react" in {u["package"] for u in b["upgrades"]})
        # react-redux 9.2.0 wants react ^18.0 || ^19: react 17.0.2 has to move to 18.3.1 with it
        self.assertEqual([(u["package"], u["to"]) for u in react["upgrades"]],
                         [("react", "18.3.1"), ("react-dom", "18.3.1"), ("react-redux", "9.2.0")])
        # two different moves in one batch: the title names each one
        self.assertEqual(react["title"], "react 17.0.2 -> 18.3.1, react-dom 17.0.2 -> 18.3.1, react-redux 9.1.0 -> 9.2.0 "
                                         "in apps/web/package.json")

    def test_a_requirement_the_installed_version_meets_keeps_the_upgrade_alone(self):
        batches = self.plan()["batches"]
        loader = next(b for b in batches if "babel-loader" in {u["package"] for u in b["upgrades"]})
        # babel-loader 9.2.1 wants @babel/core ^7.12.0, which 7.20.0 already is
        self.assertEqual(([(u["package"], u["to"]) for u in loader["upgrades"]], loader["kind"]),
                         ([("babel-loader", "9.2.1")], "major"))

if __name__ == "__main__":
    import unittest
    unittest.main()
