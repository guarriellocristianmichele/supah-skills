"""ai-slop-design's usability rules (spec #108, ADR 0029): the files an agent follows agree on the rules, the
answers, the ledger and the report line. Run: python -m unittest discover -s tests"""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

RULES = ("missing-pagination", "missing-sort", "table-as-cards", "heavy-filters", "lost-state", "flat-hierarchy",
         "type-scale", "nested-cards", "spacing", "unclear-page", "missing-state")
# the fields of a rule's block in USABILITY.md, in order, one `- Name: text` line each
FIELDS = ("Status", "Cure", "Render", "Matches", "Hurts", "Applies", "Keep", "Threshold", "Evidence", "Fix", "Source")
# the only numbers a source gives as a limit (spec #108, Rules); every other rule reports its measure
THRESHOLDS = {"missing-pagination": "3 to 4 screens", "unclear-page": "one primary action", "missing-state": "1 second"}


def doc(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def design(name):
    return doc("skills", "ai-slop-design", name)


def section(text, heading):
    return text.split("\n## %s\n" % heading, 1)[1].split("\n## ", 1)[0]


def usability_rules():
    """{rule: {field: text}} from USABILITY.md: one `## <rule>` block per rule, one `- Field: text` line per field."""
    blocks = design("USABILITY.md").split("\n# Rules\n", 1)[1]
    return {name: dict(re.findall(r"^- ([A-Z][a-z]+): (.+)$", section(blocks, name), re.M))
            for name in re.findall(r"^## (.+)$", blocks, re.M)}


def note():
    return doc("docs", "research", "2026-12-design-usability.md")


class Rules(unittest.TestCase):
    def test_the_eleven_rules_each_fill_every_field_in_order(self):
        rules = usability_rules()
        self.assertEqual(tuple(rules), RULES)
        for name, fields in rules.items():
            with self.subTest(name):
                self.assertEqual(tuple(fields), FIELDS)

    def test_each_rule_has_a_status_a_cure_and_a_render_need_a_mode_can_read(self):
        for name, fields in usability_rules().items():
            with self.subTest(name):
                self.assertIn(fields["Status"], ("report-only", "planned"))
                self.assertRegex(fields["Cure"], r"^(presentation|behaviour|either; .*presentation.*behaviour.*)$")
                self.assertRegex(fields["Render"], r"^(no|yes|part; .+)$")

    def test_no_rule_is_planned_before_a_judged_sample(self):
        self.assertEqual({f["Status"] for f in usability_rules().values()}, {"report-only"})

    def test_brand_never_excuses_a_defect(self):
        self.assertIn("`brand` is never one", design("USABILITY.md"))
        for name, fields in usability_rules().items():
            with self.subTest(name):
                reasons = re.findall(r"`([a-z0-9]+)`", fields["Keep"])
                self.assertTrue(reasons)
                self.assertLessEqual(set(reasons), {"content", "a11y", "vendor", "brief"})

    def test_a_number_is_a_threshold_only_where_a_source_gives_it(self):
        for name, fields in usability_rules().items():
            with self.subTest(name):
                if name in THRESHOLDS:
                    self.assertIn(THRESHOLDS[name], fields["Threshold"])
                else:
                    self.assertTrue(fields["Threshold"].startswith("none; "), fields["Threshold"])
                    self.assertNotRegex(" ".join(fields.values()), r"\b\d+\s?(px|pixels|%|rem|to|or)\b")

    def test_each_rule_cites_its_section_of_the_note_or_says_it_rests_on_judgment(self):
        for number, name in enumerate(RULES, 1):
            source = usability_rules()[name]["Source"]
            cited, _, rest = source.partition(" · ")
            evidence = section(note(), "%d. %s" % (number, name))
            with self.subTest(name):
                self.assertTrue("rests on judgment" in source or cited)
                for title in cited.split("; "):
                    self.assertRegex(evidence, r"(?m)^- .*%s" % re.escape(title))
                if rest:
                    self.assertRegex(rest, "rests? on judgment|evidence is thin")
        self.assertIn("evidence is thin", usability_rules()["nested-cards"]["Source"])

    def test_the_note_follows_the_rules_with_the_merged_pair_under_flat_hierarchy(self):
        self.assertEqual(re.findall(r"^## \d+\. (.+)$", note(), re.M), list(RULES))
        self.assertEqual(re.findall(r"^\| \d+ ([a-z-]+) \|", note(), re.M), list(RULES))
        merged = section(note(), "6. flat-hierarchy")
        self.assertRegex(merged, r"(?m)^### .*size.*\n(?:.*\n)+### .*[Ww]eight")
        self.assertIn("NN/g, Pairing Typefaces", merged)


if __name__ == "__main__":
    unittest.main()
