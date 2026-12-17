"""Tests for deps-review's reading of declared constraints (skills/deps-review/scripts/versions.py): the
"wanted" version is the highest published one the manifest's constraint allows, read as npm, Composer
or PEP 440 write constraints. Expected values come from each ecosystem's documentation (node-semver's
range grammar, getcomposer.org's "Versions and constraints", PEP 440 and Poetry's dependency
specification). Run: python -m unittest discover -s tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills", "deps-review", "scripts"))
import versions  # noqa: E402


class Satisfies(unittest.TestCase):
    def check(self, flavor, constraint, inside, outside):
        for version in inside:
            with self.subTest(constraint=constraint, version=version):
                self.assertTrue(versions.satisfies(version, constraint, flavor))
        for version in outside:
            with self.subTest(constraint=constraint, version=version):
                self.assertFalse(versions.satisfies(version, constraint, flavor))

    def test_npm_ranges(self):
        self.check("npm", "^4.1.2", ["4.1.2", "4.9.0"], ["4.1.1", "5.0.0", "5.0.0-beta.1"])
        self.check("npm", "^0.3.1", ["0.3.1", "0.3.9"], ["0.4.0"])
        self.check("npm", "^0.0.3", ["0.0.3"], ["0.0.4"])
        self.check("npm", "~7.5.1", ["7.5.1", "7.5.4"], ["7.6.0", "7.5.0"])
        self.check("npm", "~1.2", ["1.2.0", "1.2.9"], ["1.3.0"])
        self.check("npm", "~1", ["1.0.0", "1.9.9"], ["2.0.0"])
        self.check("npm", "1.2.5", ["1.2.5"], ["1.2.6"])
        self.check("npm", "1.2", ["1.2.0", "1.2.7"], ["1.3.0"])
        self.check("npm", "1.x", ["1.0.0", "1.99.0"], ["2.0.0"])
        self.check("npm", "*", ["0.0.1", "9.0.0"], [])
        self.check("npm", ">=1.2.7 <1.3.0", ["1.2.7", "1.2.99"], ["1.2.6", "1.3.0"])
        self.check("npm", ">= 2.1.2 < 3.0.0", ["2.1.2", "2.9.0"], ["3.0.0"])
        self.check("npm", "1.2.3 - 2.3.4", ["1.2.3", "2.3.4"], ["2.3.5"])
        self.check("npm", "1.2.3 - 2.3", ["2.3.99"], ["2.4.0"])
        self.check("npm", "^1.0.0 || ^2.0.0", ["1.5.0", "2.1.0"], ["3.0.0"])
        self.check("npm", ">1.2", ["1.3.0"], ["1.2.9"])
        self.check("npm", "<=1.2", ["1.2.9"], ["1.3.0"])

    def test_composer_constraints(self):
        self.check("composer", "^2.3", ["2.3.0", "2.11.1"], ["3.0.0"])
        self.check("composer", "^1.30", ["v1.30.0", "v1.44.1"], ["v2.0.0"])
        self.check("composer", "~1.2", ["1.2.0", "1.9.0"], ["2.0.0", "1.1.0"])  # the last number given may move
        self.check("composer", "~1.2.3", ["1.2.3", "1.2.9"], ["1.3.0"])
        self.check("composer", "1.0.*", ["1.0.0", "1.0.9"], ["1.1.0"])
        self.check("composer", ">=1.0 <1.1 || >=1.2", ["1.0.5", "1.2.0", "3.0.0"], ["1.1.0"])
        self.check("composer", ">=1.0,<2.0", ["1.5.0"], ["2.0.0"])
        self.check("composer", "^1.0|^2.0", ["2.4.0"], ["3.0.0"])
        self.check("composer", "^5.4@dev", ["v5.4.40"], ["v6.0.0"])
        self.check("composer", "1.2", ["1.2.0"], ["1.2.1"])  # an exact version
        self.check("composer", "!=1.5.0", ["1.4.0"], ["1.5.0"])

    def test_pep_440_specifiers_and_poetry_constraints(self):
        self.check("pep440", ">=2.25,<3", ["2.25.0", "2.32.5"], ["3.0.0", "2.24.0"])
        self.check("pep440", "~=1.4.5", ["1.4.5", "1.4.99"], ["1.5.0"])
        self.check("pep440", "~=2.2", ["2.2", "2.9"], ["3.0"])
        self.check("pep440", "==1.26.*", ["1.26.0", "1.26.20"], ["1.27.0"])
        self.check("pep440", "!=1.26.*", ["1.25.0", "2.0.0"], ["1.26.3"])
        self.check("pep440", "==2.0", ["2.0.0", "2.0"], ["2.0.1"])
        self.check("pep440", "1.26.2", ["1.26.2"], ["1.26.3"])  # Poetry: an exact version
        self.check("pep440", "^2.1", ["2.1", "2.9.9"], ["3.0"])  # Poetry's caret
        self.check("pep440", "~2.1", ["2.1.4"], ["2.2.0"])  # Poetry's tilde
        self.check("pep440", "(>=2.0)", ["2.0", "3.1"], ["1.9"])

    def test_what_is_not_a_constraint_is_unknown(self):
        for flavor, text in (("npm", "github:shopfront/legacy-charts#v2.0.1"), ("npm", "file:./packages/local-utils"),
                             ("composer", "dev-main"), ("pep440", "@ git+https://example.org/x.git"), ("npm", "next")):
            with self.subTest(text=text):
                self.assertIsNone(versions.satisfies("1.0.0", text, flavor))
                self.assertIsNone(versions.wanted(["1.0.0"], text, flavor))


class Wanted(unittest.TestCase):
    def test_the_highest_published_version_the_constraint_allows(self):
        published = ["4.0.0", "4.1.0", "4.1.2", "5.0.0", "5.6.2", "6.0.1"]
        self.assertEqual(versions.wanted(published, "^4.1.0", "npm"), "4.1.2")
        self.assertEqual(versions.wanted(["v2.10.0", "2.11.1", "3.0.0", "3.14.0"], "^2.3", "composer"), "2.11.1")
        self.assertEqual(versions.wanted(["2.31.0", "2.32.5", "3.0.0b1"], ">=2.25,<4", "pep440"), "2.32.5")

    def test_pre_releases_only_when_the_constraint_names_one(self):
        published = ["1.0.0", "1.1.0-beta.1", "2.0.0-rc.1"]
        self.assertEqual(versions.wanted(published, "^1.0.0", "npm"), "1.0.0")
        self.assertEqual(versions.wanted(published, ">=1.1.0-beta.0 <2", "npm"), "1.1.0-beta.1")

    def test_nothing_published_meets_it(self):
        self.assertIsNone(versions.wanted(["1.0.0"], "^2.0.0", "npm"))

    def test_the_registry_is_asked_only_when_the_latest_version_does_not_fit(self):
        asked = []

        def published():
            asked.append(True)
            return ["7.5.1", "7.5.4", "7.6.0"]

        self.assertEqual(versions.resolve_wanted("^7.5.1", "npm", "7.6.0", published), "7.6.0")
        self.assertEqual(asked, [])
        self.assertEqual(versions.resolve_wanted("~7.5.1", "npm", "7.6.0", published), "7.5.4")
        self.assertEqual(asked, [True])
        self.assertIsNone(versions.resolve_wanted("~7.5.1", "npm", "7.6.0", lambda: None))
        self.assertIsNone(versions.resolve_wanted("file:../x", "npm", "7.6.0", published))


if __name__ == "__main__":
    unittest.main()
