"""ai-slop-design's usability rules (spec #108, ADR 0029): the files an agent follows agree on the rules, the
answers, the ledger and the report line. Run: python -m unittest discover -s tests"""
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

RULES = ("missing-pagination", "missing-sort", "table-as-cards", "heavy-filters", "lost-state", "flat-hierarchy",
         "type-scale", "nested-cards", "spacing", "unclear-page", "missing-state")
# the fields of a rule's block in USABILITY.md, in order, one `- Name: text` line each
FIELDS = ("Status", "Cure", "Render", "Matches", "Hurts", "Applies", "Keep", "Threshold", "Evidence", "Fix", "Source")
ANSWERS = ("pass", "defect", "n/a", "not judged")
ROW = "| surface | rule | answer | evidence | commit |"
REPORT_LINE = ("`Usability: 7 defects on 4 surfaces; 12 answers not judged: render not checked (/orders, /users), "
               "worker failed (/reports)`")
# why a rule is `not judged`, word for word: the report groups by it and a re-run reads it (USABILITY.md, Answers)
REASONS = ("render not checked", "page did not open", "page did not show it", "too little data",
           "source did not show it", "worker failed")
# measure in MEASURE.md: the fields of the snippet's result that carry it
MEASURES = {"First result": ("firstResult", "firstResultScreens", "fieldsBefore"), "List length": ("records", "lengthScreens"),
            "Sizes and weights": ("type", "firstRecord"), "Gaps between siblings": ("inside", "between"),
            "Time": ("page", "slowestCall")}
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


# the judged sample a rule's Status comes from (ADR 0024, ADR 0029): counts, repositories with their commits, and pages
SAMPLE = ("docs", "research", "2026-12-usability-precision.md")
MIN_JUDGED, PRECISION_BAR = 8, 0.70


def cells(line):
    """The cell texts of one row of a Markdown table."""
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def table(text):
    """The rows of the first Markdown table in a text, as lists of cell texts, without its two header lines."""
    return [cells(line) for line in re.search(r"(?:^\|.*\n)+", text + "\n", re.M).group(0).splitlines()[2:]]


def step(name, n, title):
    """The text of step `n. **title**` in a mode file, without the completion criterion after the last one."""
    steps = design(name).split("\n## Steps\n", 1)[-1]
    return steps.split("\n%d. **%s**" % (n, title), 1)[1].split("\n%d. " % (n + 1), 1)[0].split("\n**Completion", 1)[0]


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

    def test_each_rule_has_the_status_its_judged_sample_gives_it(self):
        rules, rows = usability_rules(), table(section(doc(*SAMPLE), "Precision"))
        self.assertEqual([row[0] for row in rows], list(RULES))
        for name, judged, real, precision, status in rows:
            with self.subTest(name):
                enough = int(judged) >= MIN_JUDGED and int(real) >= PRECISION_BAR * int(judged)
                self.assertEqual(status, "planned" if enough else "report-only")
                self.assertEqual(rules[name]["Status"], status)
                self.assertEqual(precision, "%.0f%%" % (100 * int(real) / int(judged)))

    def test_the_sample_adds_up_and_names_the_commit_of_every_repository_it_counts(self):
        text = doc(*SAMPLE)
        commits = {row[0]: row[1].strip("`") for row in table(section(text, "Repositories"))}
        for commit in commits.values():
            self.assertRegex(commit, r"^[0-9a-f]{40}$")
        totals = {name: [0, 0] for name in RULES}
        for repository, rule, judged, real in table(section(text, "Counts")):
            self.assertIn(repository, commits)
            totals[rule][0] += int(judged)
            totals[rule][1] += int(real)
        self.assertEqual({name: tuple(counts) for name, counts in totals.items()},
                         {row[0]: (int(row[1]), int(row[2])) for row in table(section(text, "Precision"))})

    def test_the_scanner_rules_ship_at_the_tier_their_judged_hits_give(self):
        shipped = json.loads(design(os.path.join("scripts", "designscan-calibration.json")))["rules"]
        rows = table(section(doc(*SAMPLE), "Scanner hits"))
        self.assertEqual({row[0] for row in rows}, {"nested-cards", "table-as-cards"})
        for name, judged, real, tier in rows:
            with self.subTest(name):
                self.assertEqual(shipped[name]["precision"], [int(real), int(judged)])
                self.assertEqual(shipped[name]["tier"], tier)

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

    def test_the_readings_the_sample_left_open_are_settled_in_the_rules(self):
        rules = usability_rules()
        self.assertIn("one control and its label is a field", rules["nested-cards"]["Matches"])
        self.assertIn("the number of records", rules["missing-pagination"]["Matches"])

    def test_the_note_follows_the_rules_with_the_merged_pair_under_flat_hierarchy(self):
        self.assertEqual(re.findall(r"^## \d+\. (.+)$", note(), re.M), list(RULES))
        self.assertEqual(re.findall(r"^\| \d+ ([a-z-]+) \|", note(), re.M), list(RULES))
        merged = section(note(), "6. flat-hierarchy")
        self.assertRegex(merged, r"(?m)^### .*size.*\n(?:.*\n)+### .*[Ww]eight")
        self.assertIn("NN/g, Pairing Typefaces", merged)


class Audit(unittest.TestCase):
    def test_the_answers_are_the_same_four_wherever_an_agent_reads_them(self):
        self.assertEqual(tuple(re.findall(r"^- `([^`]+)`: ", section(design("USABILITY.md"), "Answers").split("**Render**")[0],
                                          re.M)), ANSWERS)
        for where, text in (("brief", self.brief()), ("ledger", self.ledger())):
            for answer in ANSWERS:
                with self.subTest(where=where, answer=answer):
                    self.assertIn("`%s`" % answer, text)

    def test_a_rule_broken_at_one_width_is_a_defect_that_names_the_width(self):
        defect = section(design("USABILITY.md"), "Answers").split("- `defect`: ", 1)[1].split("\n", 1)[0]
        self.assertIn("one width", defect)
        self.assertIn("names the width", defect)

    def test_a_run_without_keep_lines_passes_no_keep_file(self):
        keep = section(design("SKILL.md"), "Ledger").split("\n- `keep.tsv`: ", 1)[1].split("\n", 1)[0]
        for where, text in (("ledger", keep), ("merge", step("AUDIT.md", 7, "Merge"))):
            with self.subTest(where):
                self.assertRegex(text, r"drop `--keep`[^.]* while the file does not exist")

    def brief(self):
        """What a worker is told about usability, inside step 5's quoted brief."""
        lines = [line for line in step("AUDIT.md", 5, "Judge by surface").splitlines() if line.strip().startswith("> Usability:")]
        self.assertEqual(len(lines), 1)
        return lines[0]

    def ledger(self):
        entries = section(design("SKILL.md"), "Ledger").split("\n- `usability.md`: ", 1)[1]
        return entries.split("\n- `", 1)[0]

    def test_the_worker_answers_every_rule_with_evidence_and_never_passes_what_only_a_page_shows(self):
        brief = self.brief()
        self.assertIn("`<skill dir>/USABILITY.md`", brief)
        self.assertIn("answer every rule in it", brief)
        self.assertIn("evidence", brief)
        self.assertIn("`not judged` with `render not checked`, never `pass`", brief)
        self.assertIn("Usability exceptions", brief)

    def test_sort_and_page_findings_say_whether_the_data_call_supports_the_fix(self):
        forms = section(design("USABILITY.md"), "Findings")
        for part in ("`missing-sort` and `missing-pagination`", "`API: supports it`", "`API: needs <change>`",
                     "`API: not read, <where the call is>`"):
            self.assertIn(part, forms)
        unread = design("UNREAD.md").split("Brief for an `unread:` row:", 1)[1].split("\n## ", 1)[0]
        for brief in (self.brief(), unread):
            self.assertIn("`missing-sort` and `missing-pagination`", brief)
            self.assertIn("the `API:` line as USABILITY.md, Findings gives it", brief)
            self.assertNotIn("API: needs", brief)  # a copy of the forms left one of them out

    def test_the_ledger_holds_one_row_per_surface_and_rule_and_a_defect_is_also_a_finding(self):
        self.assertIn("`%s`" % ROW, self.ledger())
        self.assertIn("one row per surface and rule", self.ledger())
        merge = step("AUDIT.md", 7, "Merge")
        self.assertIn("`usability.md`", merge)
        form = "`Hit: usability · <rule> · <what was seen>`"
        for text in (merge, section(design("USABILITY.md"), "Findings"), section(design("SKILL.md"), "Ledger")):
            self.assertIn(form, text)

    def test_the_render_sample_answers_what_waited_for_a_page(self):
        sample = step("AUDIT.md", 8, "Render a sample")
        self.assertIn("`not judged`", sample)
        self.assertIn("USABILITY.md", sample)
        self.assertIn("`usability.md`", sample)
        answer = sample.split("- **Answer**", 1)[1]
        self.assertIn("the answers source gave to the rules a measure serves", answer)
        self.assertIn("rewrite the row", answer)

    def test_the_usability_line_stands_under_the_first_line_and_leaves_complete_as_it_is(self):
        report = step("AUDIT.md", 9, "Report")
        lines = re.findall(r"^   \d+\. \*\*(.+?)\*\*(.*)$", report, re.M)
        self.assertEqual([name for name, _ in lines[:6]],
                         ["Coverage", "Usability", "Unread routes", "Changes", "Usability rules", "Reflexes"])
        self.assertIn("the first line", lines[0][1])
        self.assertIn(REPORT_LINE, lines[1][1])
        self.assertIn("directly under it", lines[1][1])
        self.assertIn("`not judged` never makes the report `PARTIAL`", report)
        self.assertIn("report-only", report)
        completion = design("AUDIT.md").split("**Completion.**", 1)[1]
        self.assertIn("a row in `usability.md` for every rule", completion)
        self.assertIn("the usability line", completion)

    def test_unread_routes_are_listed_in_a_line_of_their_own_and_never_make_a_report_partial(self):
        report = step("AUDIT.md", 9, "Report")
        coverage, line = (re.search(r"^   \d+\. \*\*%s\*\*(.*)$" % name, report, re.M).group(1)
                          for name in ("Coverage", "Unread routes"))
        self.assertNotIn("unread route", coverage)
        self.assertIn("every entry of `unread_routes` in `surfaces.json`", line)
        # the form shows route, file, line and a reason the inventory gives
        example = re.search(r"`Unread routes: 2: (.+?)`", line).group(1)
        entries = re.findall(r"(/\S+) \(([\w./]+):(\d+), ([a-z ]+)\)", example)
        self.assertEqual(len(entries), 2)
        self.assertLessEqual({e[3] for e in entries}, {"dynamic path", "dynamic page", "handler not found", "page not found"})
        self.assertIn("never make the report `PARTIAL`", line)
        completion = design("AUDIT.md").split("**Completion.**", 1)[1]
        self.assertIn("every entry of `unread_routes` with its file, line and reason", completion)
        self.assertIn("no report is `PARTIAL` for them alone", completion)

    def test_every_rule_name_the_skill_writes_is_one_of_the_eleven(self):
        folder = os.path.join(ROOT, "skills", "ai-slop-design")
        for name in sorted(f for f in os.listdir(folder) if f.endswith(".md")):
            for rule in re.findall(r"usability · ([a-z-]+)", design(name)):
                with self.subTest(file=name):
                    self.assertIn(rule, RULES)


class Sample(unittest.TestCase):
    """Which pages an audit opens, what it measures there and what it leaves unanswered (AUDIT.md step 8, MEASURE.md)."""

    def test_the_sample_adds_up_to_five_routes_with_growing_lists_found_through_their_answers(self):
        sample = step("AUDIT.md", 8, "Render a sample")
        self.assertIn("one route per category", sample)
        self.assertIn("five routes with the most hits", sample)
        self.assertRegex(sample, r"up to five more routes with a \*\*growing list\*\*")
        self.assertRegex(sample, r"\*\*growing list\*\*[^.]*`missing-pagination`")

    def measures(self):
        """{measure: (field cell, rules cell, evidence cell)} from MEASURE.md's table."""
        return {row[0]: row[1:] for row in table(section(design("MEASURE.md"), "Measures"))}

    def snippet(self):
        return section(design("MEASURE.md"), "Snippet").split("```js\n", 1)[1].split("\n```", 1)[0]

    def test_every_measure_names_the_snippet_fields_the_rules_it_serves_and_the_words_of_its_evidence(self):
        self.assertIn("`MEASURE.md` (in this folder)", step("AUDIT.md", 8, "Render a sample"))
        self.assertEqual({name: tuple(re.findall(r"`(\w+)`", row[0])) for name, row in self.measures().items()}, MEASURES)
        for name, (fields, rules, evidence) in self.measures().items():
            with self.subTest(name):
                for field in re.findall(r"`(\w+)`", fields):
                    self.assertRegex(self.snippet(), r"\b%s\b" % field)
                self.assertLessEqual(set(re.findall(r"`([a-z-]+)`", rules)), set(RULES))
                self.assertRegex(evidence, r"^`.+`$")

    def test_two_runs_measure_at_the_same_sizes_before_anything_is_touched(self):
        take = section(design("MEASURE.md"), "Take them")
        self.assertIn("1440x900", take)
        self.assertIn("390x844", take)
        self.assertIn("before any scroll, filter or click", take)

    def test_a_measure_is_evidence_and_no_number_makes_a_defect_of_its_own(self):
        text = design("MEASURE.md")
        self.assertIn("A measure is evidence, never a limit", text)
        self.assertNotRegex(section(text, "Measures"), r"(?i)at least|at most|more than|less than|above|below \d|under \d")

    def test_the_snippet_returns_no_text_of_the_page(self):
        self.assertIn("no text of the page", design("MEASURE.md"))
        self.assertNotRegex(self.snippet(), r"textContent|innerText|outerHTML|innerHTML")

    def test_reasons_for_not_judged_have_one_wording_each(self):
        reasons = re.findall(r"^\| `([^`]+)` \|", section(design("USABILITY.md"), "Answers"), re.M)
        self.assertEqual(tuple(reasons), REASONS)
        named = re.findall(r"([a-z ]+) \(/", REPORT_LINE.split("not judged:")[1])
        self.assertLessEqual({n.strip() for n in named}, set(REASONS))
        for name in ("AUDIT.md", "RERUN.md", "UNREAD.md", "MEASURE.md", "USABILITY.md"):
            for reason in re.findall(r"`not judged` with `([^`]+)`", design(name)):
                with self.subTest(file=name, reason=reason):
                    self.assertIn(reason, REASONS)

    def test_a_list_with_too_little_data_leaves_its_rules_not_judged_and_no_record_is_written(self):
        data = section(design("USABILITY.md"), "Too little data")
        self.assertIn("`not judged` with `too little data`", data)
        for case in ("**Empty**", "**Nearly empty**"):
            self.assertIn(case, data)
        waiting = {name for name, fields in usability_rules().items() if fields["Render"] != "no"}
        nearly = set(re.findall(r"`([a-z-]+)`", data.split("**Nearly empty**", 1)[1].split("\n", 1)[0])) & set(RULES)
        self.assertTrue(nearly and nearly < waiting)
        self.assertIn("environment with realistic data", data)
        self.assertIn("create, edit or delete no record", data)
        self.assertIn("no ground for", data)
        self.assertIn("Too little data", step("AUDIT.md", 8, "Render a sample"))

    def test_without_routes_the_browser_question_also_asks_for_up_to_five_addresses(self):
        fallback = [line for line in step("AUDIT.md", 8, "Render a sample").splitlines() if "**Addresses**" in line]
        self.assertEqual(len(fallback), 1)
        self.assertIn("directory fallback", fallback[0])
        self.assertIn("the same question also asks for up to five addresses", fallback[0])
        self.assertIn("answers go to the directory that holds", fallback[0])
        self.assertIn("only the rules source can settle are answered", fallback[0])
        self.assertIn("`render not checked`", fallback[0])
        self.assertIn("in the directory fallback only", fallback[0])
        self.assertIn("with one route read the sample comes from the route surfaces", fallback[0])

    def test_unread_formats_answer_the_same_rules_on_the_pages_they_already_open(self):
        unread = design("UNREAD.md")
        brief = unread.split("Brief for an `unread:` row:", 1)[1].split("\n## ", 1)[0]
        for name in ("`<skill dir>/USABILITY.md`", "`<skill dir>/MEASURE.md`", "answer every rule in it",
                     "`not judged` with `render not checked`"):
            self.assertIn(name, brief)
        audit = section(unread, "In an audit")
        self.assertIn("`usability.md`", audit.split("**Merge**", 1)[1].split("\n", 1)[0])
        self.assertIn("no page is added for them", audit)

    def test_surfaces_nobody_opened_are_named_in_the_usability_line(self):
        report = step("AUDIT.md", 9, "Report")
        self.assertRegex(report, r"every surface that was not opened stands there by name[^.]*`render not checked`")
        self.assertIn("an `unread:` row counts as a surface in this line", report)


class Rerun(unittest.TestCase):
    """A re-run audit answers again only what a trigger names, and closes the findings whose defect is gone (issue #112)."""

    def rerun(self):
        return design("RERUN.md")

    def part(self, name):
        return self.rerun().split("**%s.**" % name, 1)[1].split("\n\n**", 1)[0]

    def rows(self, text):
        return {row[0].strip("`"): row[1:] for row in table(text)}

    def test_three_triggers_and_no_other_make_a_surface_answered_again(self):
        triggers = self.rows(self.part("Triggers"))
        self.assertEqual(list(triggers), ["changed", "missing", "browser"])
        self.assertIn("since", triggers["changed"][0])
        self.assertEqual(triggers["changed"][1], "every rule")
        self.assertIn("a ledger older than the usability rules", triggers["missing"][0])
        self.assertIn("`worker failed`", triggers["missing"][0])
        for name in ("missing", "browser"):
            self.assertIn("those rules", triggers[name][1])
        self.assertIn("keeps its rows as they are", self.part("Triggers"))

    def test_a_defect_whose_finding_was_closed_is_answered_again_even_when_no_file_changed(self):
        # an issue closed early, or merged and not pulled, marks the finding `fixed` with the defect still there
        closed = "a row says `defect` and its finding is `fixed` or `stale`"
        self.assertIn(closed, self.rows(self.part("Triggers"))["changed"][0])

    def test_every_reason_for_not_judged_says_whether_a_trigger_takes_it_up(self):
        triggers = self.part("Triggers")
        for reason in REASONS:
            with self.subTest(reason):
                self.assertIn("`%s`" % reason, triggers)
        waits = next(s for s in re.split(r"(?<=\.) ", triggers) if "`source did not show it`" in s)
        self.assertIn("`page did not show it`", waits)
        self.assertIn("wait", waits)
        data = next(s for s in re.split(r"(?<=\.) ", triggers) if "`too little data`" in s)
        self.assertIn("environment with realistic data", data)

    def test_a_scanned_surface_gets_its_answers_without_its_reflexes_judged_again(self):
        judge = self.part("Judge")
        self.assertIn("Usability paragraph of the unit brief alone", judge)
        self.assertIn("`<rules>`", judge)
        self.assertIn("no reflex", judge)
        self.assertRegex(judge, "`pending` row that already has usability findings")
        self.assertIn("reflexes are not judged again", step("AUDIT.md", 1, "Ledger"))
        self.assertIn("`RERUN.md` (in this folder), which you read before step 4", step("AUDIT.md", 1, "Ledger"))
        for n, title in ((1, "Ledger"), (4, "Scan once"), (5, "Judge by surface"), (7, "Merge"), (8, "Render a sample")):
            with self.subTest(step=n):
                self.assertIn("RERUN.md", step("AUDIT.md", n, title))

    def test_a_finding_whose_defect_is_gone_closes_and_one_still_there_keeps_its_id(self):
        findings = self.part("Findings")
        moves = self.rows(findings)
        self.assertEqual({was: tuple(to) for was, to in moves.items()},
                         {"open`, `planned": ("as it was", "`fixed`"), "fixed`, `stale": ("`open`", "`fixed`"),
                          "rejected:<reason>": ("as it was", "as it was")})
        kept = findings.split("- **Still there**", 1)[1].split("\n- **", 1)[0]
        self.assertIn("keeps its ID", kept)
        self.assertIn("`Scanned:` takes the commit of this run", kept)
        self.assertIn("no second finding", kept)

    def test_a_finding_nobody_could_check_is_not_closed(self):
        unsettled = self.part("Findings").split("- **Not settled**", 1)[1].split("\n- **", 1)[0]
        self.assertIn("`not judged`", unsettled)
        self.assertIn("status and `Scanned:` as they were", unsettled)
        self.assertIn("names its ID", unsettled)

    def bullet(self, part, name):
        return self.part(part).split("- **%s**" % name, 1)[1].split("\n- **", 1)[0].split("\n\n", 1)[0]

    def test_only_a_surface_whose_files_are_gone_closes_its_usability_findings(self):
        self.assertIn("RERUN.md, **Units gone**", step("AUDIT.md", 2, "Inventory"))
        moved, deleted = self.bullet("Units gone", "Moved"), self.bullet("Units gone", "Deleted")
        self.assertIn("directories of an older ledger became routes", moved)
        self.assertIn("ID, status and keep lines stand", moved)
        self.assertIn("`pending` and judged whole", moved)
        self.assertIn("gone from disk", deleted)
        self.assertIn("`no unit holds a file of`", deleted)  # as the reconcile prints it (test_surfaces_ledger.py)
        closing = self.bullet("Findings", "Surface deleted")
        self.assertIn("is gone with it", closing)
        self.assertIn("(**Units gone**)", closing)
        # one that moved to a unit already judged is answered there too
        self.assertIn("a `usability ·` finding moved here and no row names it", self.part("Triggers"))
        self.assertIn("none that is `open` or `planned` names a unit that is `skipped:removed`",
                      design("AUDIT.md").split("**Completion.**", 1)[1])

    def test_an_open_job_over_directories_that_became_routes_is_not_continued(self):
        self.assertIn("continues from it, unless its units are directories the inventory no longer has (RERUN.md, **Units gone**)",
                      step("AUDIT.md", 1, "Ledger"))
        self.assertIn("move `.slop-design/orchestrator/design-audit/` aside", self.part("Units gone"))

    def test_the_brief_of_a_route_new_to_the_ledger_names_what_its_files_already_have(self):
        brief = next(line for line in self.part("Judge").splitlines() if line.startswith("> Already judged"))
        self.assertIn("findings `<ID · status · Hit · Where, one per line, or none>`", brief)
        self.assertIn("keep lines `<rule · match · reason, one per line, or none>`", brief)
        self.assertIn("write no reflex and no keep line for a hit or trait they name", brief)
        self.assertIn("a `pending` unit whose files already have findings or kept hits gets them at the end of its brief",
                      step("AUDIT.md", 5, "Judge by surface"))

    def test_the_reconcile_stays_the_judge_of_scanner_hits(self):
        self.assertIn("the reconcile has settled", self.part("Findings"))

    def test_the_page_is_opened_only_for_rows_it_can_settle(self):
        page = self.part("Page")
        self.assertIn("Ask only when", page)
        self.assertIn("same draws", page)
        self.assertIn("`too little data`", page)
        self.assertIn("no earlier run opened", page)

    def test_answers_read_in_uncommitted_files_are_marked_and_read_again(self):
        self.assertIn("`<sha>-dirty`", step("AUDIT.md", 7, "Merge").split("- **Usability answers**", 1)[1])
        self.assertIn("any file of the surface has uncommitted changes", step("AUDIT.md", 7, "Merge"))
        self.assertIn("a row written `<sha>-dirty`", self.part("Triggers"))

    def test_the_rerun_line_counts_the_usability_answers_that_changed(self):
        report = step("AUDIT.md", 9, "Report")
        line = report.split("**Changes**, on a re-run only", 1)[1].split("**Usability rules**", 1)[0]
        self.assertRegex(line, r"`usability answers: \d+ changed \(.*defect to pass.*\), \d+ added`")
        self.assertIn("the copy of `usability.md`", line)

    def test_every_scanned_surface_ends_with_a_row_for_every_rule(self):
        completion = design("AUDIT.md").split("**Completion.**", 1)[1].split("\n## ", 1)[0]
        self.assertIn("every row of `inventory.md` that is `scanned@<sha>` has a row in `usability.md` for every rule", completion)
        self.assertIn("no row still meets `changed` or `missing`", completion)

    def test_the_ledger_and_the_unread_rows_name_the_same_way_to_close(self):
        self.assertIn("RERUN.md", section(design("SKILL.md"), "Ledger"))
        self.assertIn("RERUN.md", section(design("UNREAD.md"), "In an audit"))


class ScannerHits(unittest.TestCase):
    """The scanner gives candidates for two of the rules; the audit judges them once (issue #110)."""

    HITS = ("nested-cards", "table-as-cards")

    def test_a_hit_that_is_a_defect_is_the_finding_and_fills_the_answer(self):
        hits = section(design("USABILITY.md"), "Scanner hits")
        for rule in self.HITS:
            self.assertIn("`%s`" % rule, hits)
        self.assertIn("`Hit: <rule> · <match>`", hits)
        self.assertIn("no `usability ·` finding for the same place", hits)
        self.assertIn("`defect`", hits)
        self.assertIn("keep line", hits)

    def test_a_keep_line_of_these_rules_names_its_file_wherever_an_agent_writes_one(self):
        form = "`<rule><TAB><match><TAB><reason><TAB><file>`"
        self.assertIn(form, section(design("USABILITY.md"), "Scanner hits"))
        self.assertIn(form, step("AUDIT.md", 5, "Judge by surface"))
        self.assertIn("`<TAB>file`", section(design("SKILL.md"), "Verdicts"))
        self.assertIn("`<TAB>file`", design("PUBLISH.md"))

    def test_what_the_scanner_does_not_follow_stays_with_judgment(self):
        hits = section(design("USABILITY.md"), "Scanner hits")
        self.assertIn("in another file", hits)
        self.assertIn("Filament", hits)
        for form in ("<Card title={o.number}", "<OrderCard "):
            self.assertIn(form, hits)
            self.assertIn(form, design(os.path.join("scripts", "designscan.py")).split('"""')[1])

    def test_the_audits_brief_merge_and_report_take_the_hits_once(self):
        brief = next(line for line in step("AUDIT.md", 5, "Judge by surface").splitlines() if line.strip().startswith("> Usability:"))
        for text in (brief, step("AUDIT.md", 7, "Merge"), step("AUDIT.md", 9, "Report")):
            self.assertRegex(text, "scanner hit")
        self.assertIn("Scanner hits", brief)
        self.assertIn("already has its finding", step("AUDIT.md", 7, "Merge"))

    def test_the_rule_says_that_three_values_are_this_projects_choice(self):
        self.assertRegex(usability_rules()["table-as-cards"]["Threshold"], "three short values.*this project's choice")

    def test_the_scanner_help_names_the_category_and_its_limits(self):
        help_text = " ".join(doc("skills", "ai-slop-design", "scripts", "designscan.py").split('"""')[1].split())
        for part in self.HITS + ("within one file", "three short values"):
            self.assertIn(part, help_text)


def bullet(text, name):
    """One `- **name**` item of a list, up to the next item of the same level."""
    return text.split("- **%s**" % name, 1)[1].split("\n   - **", 1)[0].split("\n\n   IDs", 1)[0]


class Plan(unittest.TestCase):
    """plan puts a cure that changes what the page does in a behaviour batch, and a report-only rule in none."""

    KINDS = ("token/component", "behaviour", "surface", "handoff")

    def format(self):
        return design("PLAN.md").split("\n## plan.md\n", 1)[1]

    def example(self):
        """{heading: {field: text}} of the example plan, and its header lines under the key None."""
        header, *blocks = self.format().split("```markdown\n", 1)[1].split("```", 1)[0].split("\n## ")
        fields = lambda text: dict(re.findall(r"^([A-Z][A-Za-z-]+): (.+)$", text, re.M))
        return {None: fields(header), **{b.splitlines()[0]: fields(b) for b in blocks}}

    def test_a_plan_after_the_ledger_moved_groups_findings_by_the_page_that_holds_them(self):
        # the reconcile rewrites `Surface:` from a directory to a route (test_surfaces_ledger.py)
        self.assertRegex(step("PLAN.md", 3, "Sort"), r"\*\*surface\*\*: everything else, by its `Surface:` unit")
        self.assertIn("with the units its findings now name in place of any in its `Surfaces:` that the inventory no longer has",
                      step("PLAN.md", 4, "Batch"))

    def test_one_test_sorts_a_usability_finding(self):
        sort = step("PLAN.md", 3, "Sort")
        test = "new words, props, state or a data call mean behaviour"
        self.assertEqual([name for name in ("USABILITY.md", "PLAN.md", "SWEEP.md", "CRAFT.md") if test in design(name)],
                         ["USABILITY.md"])
        self.assertIn("the test in USABILITY.md, Findings", sort)
        self.assertIn("`table-as-cards` is always behaviour", sort)
        self.assertEqual(usability_rules()["table-as-cards"]["Cure"], "behaviour")
        # a lane takes every finding of its surface, so the behaviour test has to come first
        self.assertLess(sort.index("- **behaviour**"), sort.index("- **handoff**"))

    def test_a_report_only_finding_is_set_aside_before_any_kind_and_stays_open(self):
        sort = step("PLAN.md", 3, "Sort")
        aside = sort.split("- **behaviour**", 1)[0]
        self.assertIn("`Status: report-only`", aside)
        self.assertIn("for a scanner hit, as the bare `<rule>`", aside)
        self.assertIn("stays `open`", aside)
        self.assertIn("in no batch", aside)
        completion = design("PLAN.md").split("**Completion.**", 1)[1].split("\n## ", 1)[0]
        self.assertIn("report-only", completion)

    def test_the_surface_and_handoff_batches_of_a_surface_wait_for_its_behaviour_batch_and_no_other_does(self):
        batch = step("PLAN.md", 4, "Batch")
        order = [batch.index("- **%s**" % kind) for kind in self.KINDS]
        self.assertEqual(order, sorted(order))
        self.assertIn("one batch per unit", bullet(batch, "behaviour"))
        self.assertIn("Batches of other surfaces do not wait for it", bullet(batch, "behaviour"))
        self.assertIn("the behaviour batch of its unit", bullet(batch, "surface"))
        self.assertIn("the behaviour batch of each of its surfaces", bullet(batch, "handoff"))
        ids = batch.split("IDs are `B<n>` in plan order", 1)[1]
        self.assertLess(ids.index("behaviour batches"), ids.index("surface batches"))
        self.assertLess(ids.index("surface batches"), ids.index("handoff batches"))

    def test_the_format_has_the_kind_with_the_api_change_as_a_field(self):
        fmt = self.format()
        self.assertIn("`behaviour`", fmt.split("- **Heading**", 1)[1].split("\n", 1)[0])
        api = fmt.split("- **API**: ", 1)[1].split("\n", 1)[0]
        for form in ("behaviour batches only", "`supports it`", "`needs <change>`", "`not read, <where the call is>`",
                     "`none needed`"):
            self.assertIn(form, api)
        block = fmt.split(" · behaviour · ", 1)[1].split("\n## ", 1)[0]
        keys = re.findall(r"^([A-Z][A-Za-z-]+):", block, re.M)
        self.assertEqual(keys, ["Surfaces", "Files", "Findings", "Depends-on", "Change", "API", "Checks", "Work",
                                "Status", "Issue"])
        self.assertEqual(re.findall(r"^- (\w+): ", block, re.M), ["usability", "content", "render"])

    def test_a_behaviour_batch_is_worked_outside_the_skill(self):
        work = [f["Work"] for heading, f in self.example().items() if heading and " · behaviour · " in heading]
        self.assertEqual(len(work), 1)
        self.assertIn("development outside this skill", work[0])
        self.assertNotIn("/ai-slop-design", work[0])
        rule = self.format().split("- **Work**: ", 1)[1].split("\n", 1)[0]
        for text in ("`/to-spec`", "`/implement`", "where those skills are installed", "runs nothing"):
            self.assertIn(text, rule)

    def test_the_example_batches_planned_rules_and_counts_the_report_only_ones_in_its_header(self):
        fmt, rules = self.format(), usability_rules()
        batched = re.findall(r"`([a-z-]+)`", re.search(r"In the example (DS-.+)", fmt).group(1))
        self.assertTrue(batched)
        self.assertEqual({(rules[name]["Status"], rules[name]["Cure"]) for name in batched}, {("planned", "behaviour")})
        example = self.example()
        counted = re.findall(r"([a-z-]+) \d+", example[None]["Report-only"])
        self.assertTrue(counted)
        self.assertEqual({rules[name]["Status"] for name in counted}, {"report-only"})

    def test_a_usability_finding_is_read_again_when_its_files_changed(self):
        fresh = step("PLAN.md", 2, "Freshness")
        self.assertIn("Judgment, copy, lane and usability findings", fresh)
        self.assertIn("`Render:`", fresh)


class Publish(unittest.TestCase):
    """A behaviour batch becomes an issue a developer can work from, and its closing updates the ledger."""

    def variant(self):
        return design("PUBLISH.md").split("\n### Behaviour batches\n", 1)[1]

    def test_the_issue_says_what_the_interface_and_the_api_must_do_with_evidence_and_checks(self):
        for heading in ("**Interface**", "**API change**", "**Work it**", "**Done when**", "**Not part of this**"):
            self.assertIn(heading, self.variant())
        self.assertIn("`API:`", self.variant())
        self.assertIn("evidence", self.variant())
        self.assertIn("`usability`, `content` and `render`", self.variant())

    def test_a_person_looks_at_it_first(self):
        labels = step("PUBLISH.md", 4, "Draft")
        triage = labels.split("its `needs-triage` for every other batch", 1)[1]
        self.assertIn("a behaviour batch", triage)
        self.assertIn("a judged usability one", triage)

    def test_the_issues_close_updates_the_ledger_on_both_routes(self):
        self.assertIn("Closed as completed: every ID in its `Findings:` becomes `fixed`", step("PUBLISH.md", 3, "Sync"))
        self.assertIn("behaviour batch", step("PUBLISH.md", 3, "Sync"))
        local = section(design("PUBLISH.md"), "Local issues")
        closing = [line for line in local.splitlines() if line.startswith("| `Closes #<n>`")]
        self.assertIn("behaviour batch", closing[0])
        self.assertIn("`State: done`", closing[0])

    def test_the_map_carries_the_report_only_count(self):
        self.assertIn("report-only", design("PUBLISH.md").split("The map issue holds", 1)[1].split("\n", 1)[0])


class Sweep(unittest.TestCase):
    """A sweep fixes the presentation defects of planned rules and lists the rest; none works a behaviour batch."""

    def test_a_behaviour_batch_given_to_sweep_stops_and_names_its_work_line(self):
        load = section(design("SWEEP.md"), "Batch").split("- **Load**", 1)[1].split("\n- **", 1)[0]
        rule = next(s for s in re.split(r"(?<=\.) ", load) if "behaviour batch by development" in s)
        self.assertIn("name its `Work:` line and stop", rule)
        self.assertLess(load.index(rule), load.index("every batch in its `Depends-on:`"))

    def test_a_several_batch_sweep_lists_it_with_the_batches_that_wait_for_it(self):
        select = section(design("SWEEP.md"), "Several batches").split("1. **Select.**", 1)[1].split("\n2. ", 1)[0]
        out = next(s for s in re.split(r"(?<=\.) ", select) if "stay out" in s)
        self.assertIn("Handoff and behaviour batches", out)
        self.assertIn("a judged usability one", out)
        self.assertIn("every batch that depends on one of them", out)
        self.assertIn("with its `Work:` line", out)
        self.assertIn("`blocked by B<n>`", out)

    def checklist(self):
        return section(design("SWEEP.md"), "Usability")

    def item(self, name):
        return self.checklist().split("- **%s**" % name, 1)[1].split("\n- **", 1)[0].split("\n\n", 1)[0]

    def test_a_sweep_answers_every_rule_for_the_pages_its_files_render(self):
        self.assertIn("every rule of `USABILITY.md`", self.checklist())
        self.assertIn("every page the files in scope render", self.checklist())
        self.assertIn("Usability", step("SWEEP.md", 6, "Read for what the scanner cannot see"))

    def test_an_opened_page_is_measured_before_an_answer_and_after_a_fix(self):
        look = step("CRAFT.md", 10, "Look")
        for text in (self.checklist(), look):
            self.assertIn("`MEASURE.md` (in this folder)", text)
        self.assertIn("measured again", self.item("fixed"))
        self.assertIn("measure and answer the rule again", look)

    def test_a_batch_closes_a_usability_finding_only_on_a_pass(self):
        ledger = step("SWEEP.md", 11, "Ledger")
        self.assertIn("its rule answered `pass` after the fix", ledger)
        self.assertIn("goes back to `open` and leaves the batch's `Findings:`", ledger)
        self.assertIn("SWEEP.md step 11", design("CRAFT.md"))

    def test_an_unpublished_behaviour_batch_has_a_way_out_wherever_a_batch_waits_for_it(self):
        plan = section(design("SKILL.md"), "Ledger").split("\n- `plan.md`: ", 1)[1].split("\n", 1)[0]
        for where, text in (("sweep", section(design("SWEEP.md"), "Batch")), ("ledger", plan),
                            ("restyle", section(design("CRAFT.md"), "Restyle").split("- **Batch**", 1)[1].split("\n", 1)[0])):
            with self.subTest(where):
                self.assertRegex(text, r"never published, `/ai-slop-design audit` and then `plan`")

    def test_only_a_presentation_defect_of_a_planned_rule_is_fixed(self):
        fixed, listed = self.item("fixed"), self.item("listed")
        self.assertIn("the rule's own `Status:` in USABILITY.md is `planned`", fixed)
        # the other sense of the word in this file: a batch waits to be worked
        self.assertIn("the batch's own `Status:` in `plan.md` must be `planned`", section(design("SWEEP.md"), "Batch"))
        self.assertIn("`presentation:`", fixed)
        self.assertIn("`behaviour:`", listed)
        self.assertIn("`/ai-slop-design audit`", listed)
        self.assertIn("`Status: report-only`", listed)
        self.assertIn("unfixed", listed)

    def test_a_usability_fix_leaves_every_string_handler_prop_and_data_call(self):
        fixed = self.item("fixed")
        for kept in ("string", "link", "field", "handler", "prop", "data call"):
            self.assertIn(kept, fixed)
        self.assertIn("Content, behaviour and accessibility stay as they were", step("SWEEP.md", 5, "Fix"))

    def test_a_usability_hit_is_settled_by_its_rule_not_fixed_as_a_reflex(self):
        self.assertIn("category `usability`", self.checklist())
        self.assertIn("USABILITY.md, Scanner hits", self.checklist())
        self.assertIn("scanner hits included", self.item("listed"))
        self.assertIn("category `usability`", step("SWEEP.md", 4, "Judge"))
        self.assertIn("usability hits", step("SWEEP.md", 3, "Scan"))

    def test_the_report_has_a_usability_line_with_fixed_listed_and_not_judged(self):
        self.assertRegex(self.checklist(), r"`Usability: \d+ defects? fixed, \d+ listed; \d+ answers not judged: ")
        self.assertIn("usability line", step("SWEEP.md", 10, "Report"))
        self.assertIn("usability line", design("SWEEP.md").rsplit("**Completion.**", 1)[1])

    def test_a_batch_sweep_works_the_usability_findings_it_holds_and_no_other(self):
        batch = section(design("SWEEP.md"), "Batch")
        read = batch.split("- **Read and copy**", 1)[1].split("\n- **", 1)[0]
        self.assertIn("usability findings", read)
        self.assertIn("checklist is not answered", read)
        judge = batch.split("- **Judge**", 1)[1].split("\n- **", 1)[0]
        self.assertIn("category `usability`", judge)


class Craft(unittest.TestCase):
    """A new page starts from its users' tasks and ends without a defect; a restyle leaves behaviour alone."""

    def restyle(self, name):
        return section(design("CRAFT.md"), "Restyle").split("\n- **%s**" % name, 1)[1].split("\n- **", 1)[0]

    def test_the_tasks_step_comes_before_the_reflex_answer_and_the_direction(self):
        titles = re.findall(r"^\d+\. \*\*(.+?)\*\*", design("CRAFT.md").split("\n## Steps\n", 1)[1], re.M)
        self.assertLess(titles.index("Tasks"), titles.index("Reflex answer"))
        self.assertLess(titles.index("Reflex answer"), titles.index("Direction"))

    def test_the_tasks_step_settles_every_list_of_a_product_page(self):
        tasks = step("CRAFT.md", 4, "Tasks")
        for verb in ("find", "compare", "edit", "act"):
            self.assertRegex(tasks, r"\b%s\b" % verb)
        self.assertEqual(re.findall(r"^   - ([a-z ]+): ", tasks, re.M),
                         ["columns", "initial order", "pages", "filters", "states", "phone"])
        for state in ("empty", "no results", "loading", "error"):
            self.assertIn(state, tasks)
        self.assertIn("SaaS product UI", tasks)
        self.assertIn("\n## SaaS product UI\n", design("CATEGORIES.md"))

    def test_what_an_existing_api_cannot_serve_is_asked_about_and_never_written(self):
        tasks = step("CRAFT.md", 4, "Tasks")
        self.assertIn("Changing an existing API is development work outside this skill", tasks)
        self.assertIn("explicit line in the brief", tasks)

    def test_the_tasks_step_is_skipped_only_with_a_reason(self):
        skip = next(x for x in step("CRAFT.md", 4, "Tasks").split(". ") if "skips" in x)
        self.assertIn("reason", skip)

    def test_tasks_is_exempt_by_name_from_differing_from_the_reflex_answer(self):
        self.assertIn("The Tasks notes are exempt from the reflex answer", step("CRAFT.md", 4, "Tasks"))
        self.assertEqual(design("CRAFT.md").count("exempt"), 1)
        self.assertIn("The layout differs around a table the Tasks notes ask for",
                      step("CRAFT.md", 7, "Check the direction"))

    def test_the_build_follows_the_tasks_notes(self):
        self.assertIn("Tasks notes", step("CRAFT.md", 8, "Build"))
        self.assertIn("Tasks notes", design("CRAFT.md").rsplit("**Completion.**", 1)[1])

    def test_the_finished_page_answers_every_rule_and_only_the_brief_excuses_a_defect(self):
        look = step("CRAFT.md", 10, "Look")
        self.assertIn("every rule of `USABILITY.md`", look)
        self.assertIn("every `defect` is fixed", look)
        self.assertIn("whatever the rule's `Status:`", look)
        self.assertIn("only when an explicit line in the brief", look)

    def test_a_restyle_fixes_presentation_and_lists_behaviour(self):
        rule = self.restyle("Usability")
        self.assertIn("scanner hits included", rule)
        self.assertIn("whatever the rule's `Status:`", rule)
        self.assertNotIn("report-only", rule)
        self.assertIn("`presentation:`", rule)
        self.assertIn("`behaviour:`", rule)
        self.assertIn("listed", rule)
        self.assertIn("content check again", rule)
        check = self.restyle("Content check")
        for kept in ("strings", "handlers", "props", "data calls"):
            self.assertIn(kept, check)
        self.assertIn("nothing is added", self.restyle("Tasks"))

    def test_a_restyle_stops_while_a_batch_its_handoff_waits_for_is_unfinished(self):
        rule = self.restyle("Batch")
        self.assertIn("`Depends-on:`", rule)
        self.assertIn("`done`", rule)
        self.assertIn("behaviour batch", rule)
        self.assertIn("ask with options", rule)
        names = re.findall(r"^- \*\*(.+?)\*\*", section(design("CRAFT.md"), "Restyle"), re.M)
        self.assertEqual(names[0], "Batch")

    def test_the_steps_other_files_point_at_are_the_ones_craft_has(self):
        self.assertIn("orchestrate", step("CRAFT.md", 7, "Check the direction"))
        self.assertIn("CRAFT.md step 7", design("SKILL.md"))


class Readmes(unittest.TestCase):
    """The READMEs and the manifests describe the check that USABILITY.md defines, in both languages."""

    CURES = {"English": {"presentation": "presentation", "behaviour": "behaviour", "either": "either"},
             "Italiano": {"presentation": "presentazione", "behaviour": "comportamento", "either": "una delle due"}}

    def halves(self, *parts):
        return dict(zip(("English", "Italiano"), doc(*parts).split("## Italiano", 1)))

    def test_the_skills_readme_has_every_rule_with_its_cure_and_status_in_both_languages(self):
        rules = usability_rules()
        for half, text in self.halves("skills", "ai-slop-design", "README.md").items():
            rows = [cells(line) for line in text.splitlines() if re.match(r"\| `(%s)` \|" % "|".join(RULES), line)]
            self.assertEqual([row[0].strip("`") for row in rows], list(RULES), half)
            for name, _, cure, status in rows:
                rule = rules[name.strip("`")]
                with self.subTest(half=half, rule=name):
                    self.assertEqual(cure, self.CURES[half][rule["Cure"].split(";")[0]])
                    self.assertEqual(status, "`%s`" % rule["Status"])

    def test_the_skills_readme_has_the_four_answers_the_report_line_and_the_behaviour_batch(self):
        for half, text in self.halves("skills", "ai-slop-design", "README.md").items():
            for item in ["- `%s`: " % answer for answer in ANSWERS] + [REPORT_LINE]:
                with self.subTest(half=half, item=item):
                    self.assertIn(item, text)
            self.assertIn({"English": "behaviour batch", "Italiano": "lotto di comportamento"}[half], text)

    def test_the_root_readme_and_the_router_name_the_check_in_both_languages(self):
        for parts in (("README.md",), ("skills", "supah-help", "README.md")):
            english, italian = self.halves(*parts).values()
            self.assertRegex(english, r"behaviour batch", parts)
            self.assertRegex(italian, r"lott[oi] di comportamento", parts)
        self.assertIn("usability", self.halves("README.md")["English"])
        self.assertIn("usabilità", self.halves("README.md")["Italiano"])

    def test_the_skills_descriptions_mention_usability(self):
        self.assertIn("usability", design("SKILL.md").split("\n---\n", 1)[0])
        entry = next(e for e in json.loads(doc(".claude-plugin", "marketplace.json"))["plugins"]
                     if e["name"] == "ai-slop-design")
        self.assertIn("usability", entry["description"])


class Pointers(unittest.TestCase):
    def test_the_agent_files_leave_the_number_of_rules_and_the_scanners_two_to_usability_md(self):
        for name in ("SKILL.md", "AUDIT.md", "RERUN.md", "UNREAD.md", "SWEEP.md", "CRAFT.md", "PLAN.md", "PUBLISH.md"):
            with self.subTest(name):
                self.assertNotRegex(design(name), "eleven")
                self.assertNotIn("`nested-cards`", design(name))
        self.assertNotIn("eleven", doc("skills", "supah-help", "SKILL.md"))

    def test_the_usability_route_clears_after_every_command_that_leaves_its_state_on_disk(self):
        for name in ("SKILL.md", "README.md"):
            text = doc("skills", "supah-help", name)
            routes = re.findall(r"`/ai-slop-design publish` → (.{0,14})`/to-spec`", text)
            self.assertTrue(routes)
            self.assertEqual(set(routes), {"`/clear` → "})

    def test_the_glossary_tells_the_three_planned_apart(self):
        entry = doc("GLOSSARY.md").split("\n**Planned**:\n", 1)[1].split("\n**", 1)[0]
        for sense in ("a _rule_", "a _finding_", "a _batch_"):
            self.assertIn(sense, entry)

    def test_reflexes_names_the_usability_rules_in_one_line(self):
        lines = [line for line in design("REFLEXES.md").splitlines() if "USABILITY.md" in line]
        self.assertEqual(len(lines), 1)
        self.assertIn("`brand`", lines[0])

    def test_categories_carry_the_exceptions(self):
        exceptions = dict(re.findall(r"^- (.+?): (.+)$", section(design("CATEGORIES.md"), "Usability exceptions"), re.M))
        self.assertEqual(set(exceptions), {"Native apps", "Feeds"})
        self.assertIn("`lost-state`", exceptions["Native apps"])
        self.assertIn("back keeps the place", exceptions["Native apps"])
        self.assertIn("`missing-pagination`", exceptions["Feeds"])


if __name__ == "__main__":
    unittest.main()
