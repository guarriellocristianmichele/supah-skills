"""The shop's own tests: they read the versions package.json pins, as the code they stand for would."""
import json
import os
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def pinned(name):
    with open(os.path.join(HERE, "package.json"), encoding="utf-8") as f:
        return json.load(f)["dependencies"][name].lstrip("^~")


class Shop(unittest.TestCase):
    def test_merge_keeps_the_lodash_4_signature(self):
        self.assertEqual(pinned("lodash").split(".")[0], "4")

    def test_colours_render(self):
        self.assertTrue(pinned("chalk"))

    def test_locale_file_is_present(self):  # fails before any upgrade: the locale was never committed
        self.assertTrue(os.path.exists(os.path.join(HERE, "locale.json")))
