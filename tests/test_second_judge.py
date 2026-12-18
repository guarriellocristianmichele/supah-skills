"""The second judge (docs/research/2026-12-second-judge.md): its resolved counts are the ones the code scanner's
tiers and the engineering categories' statuses are computed from. Run: python -m unittest discover -s tests"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import calibrate_code  # noqa: E402

NOTE = os.path.join(ROOT, "docs", "research", "2026-12-second-judge.md")
SAMPLE = os.path.join(ROOT, "docs", "research", "2026-12-engineering-precision.md")


def table(path, heading):
    """The rows of the first Markdown table under `## <heading>`, as lists of cell texts."""
    with open(path, encoding="utf-8") as f:
        section = f.read().split("\n## %s\n" % heading, 1)[1].split("\n## ", 1)[0]
    rows = [line.strip().strip("|").split("|") for line in section.splitlines() if line.startswith("|")]
    return [[cell.strip().strip("`") for cell in row] for row in rows[2:]]


class Resolved(unittest.TestCase):
    def rows(self):
        return {row[0]: (int(row[1]), int(row[3])) for row in table(NOTE, "Resolved counts")}

    def test_code_pairs_use_the_resolved_counts(self):
        rows = {k: v for k, v in self.rows().items() if "/" in k}
        self.assertTrue(rows)
        for pair, (judged, real) in rows.items():
            with self.subTest(pair):
                self.assertEqual(calibrate_code.PRECISION[pair], (real, judged))

    def test_engineering_categories_use_the_resolved_counts(self):
        rows = {k: v for k, v in self.rows().items() if "/" not in k}
        measured = {row[0]: (int(row[1]), int(row[2])) for row in table(SAMPLE, "Precision")}
        self.assertEqual(set(rows), set(measured))
        for name, counts in rows.items():
            with self.subTest(name):
                self.assertEqual(measured[name], counts)


class Agreement(unittest.TestCase):
    def test_each_row_agrees_on_no_more_hits_than_it_judged(self):
        for row in table(NOTE, "Agreement"):
            with self.subTest(row[0]):
                self.assertLessEqual(int(row[2]), int(row[1]))

    def test_every_disagreement_has_a_resolved_verdict(self):
        rows = table(NOTE, "Disagreements")
        self.assertTrue(rows)
        for row in rows:
            with self.subTest(row[1]):
                self.assertIn(row[4], ("real", "fp"))
                self.assertTrue(row[5])


if __name__ == "__main__":
    unittest.main()
