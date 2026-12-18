"""Regression tests for skills/ai-slop-prose/scripts/scan.py. Run: python -m unittest discover -s tests"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCAN = os.path.join(ROOT, "skills", "ai-slop-prose", "scripts", "scan.py")
FIX = os.path.join(ROOT, "tests", "fixtures")
ISOLATED = tempfile.mkdtemp(prefix="supah-prose-test-")


def run(*args, cwd=None):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", SUPAH_PROSE_HOME=ISOLATED,
               SUPAH_PROSE_NO_CALIBRATION="1")  # designed tiers; calibration is tested on its own  # never the user's learned model
    return subprocess.run([sys.executable, SCAN, *args], capture_output=True, text=True,
                          encoding="utf-8", env=env, cwd=cwd)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def scan_json(name, *extra):
    out = run("--json", *extra, os.path.join(FIX, name))
    return json.loads(out.stdout)[0], out.returncode


def rules(result, tiers="SM"):
    return {h["rule"] for h in result["hits"] if h["tier"] in tiers}


class ScanDetects(unittest.TestCase):
    def test_english_slop(self):
        r, code = scan_json("slop-en.md")
        self.assertEqual(r["lang"], "en")
        self.assertEqual(code, 1)
        for rule in ("chat-residue", "staged-opener", "not-x-its-y", "countdown", "self-question",
                     "inflated", "ing-tail", "importance-flag", "tradeoff-denial", "filler-transition",
                     "signposted-ending", "copula-avoidance", "marked-word", "bold-lead-bullet",
                     "title-case", "fragment-run", "em-dash", "vague-attribution"):
            self.assertIn(rule, rules(r), rule)

    def test_italian_slop(self):
        r, code = scan_json("slop-it.md")
        self.assertEqual(r["lang"], "it")
        self.assertEqual(code, 1)
        for rule in ("chat-residue", "not-x-its-y", "countdown", "self-question", "inflated",
                     "ing-tail", "importance-flag", "vague-attribution", "em-dash"):
            self.assertIn(rule, rules(r), rule)
        self.assertIn("summary-closer", rules(r, "W"))  # "In conclusione" is common in human Italian too

    def test_italian_assistant_residue(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "it.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write("Perfetto! Ecco una proposta per la tua email.\n\n**Oggetto della mail**\n\n"
                        "Se hai domande, non esitare a scrivermi: sono qui e posso aiutarti a sistemarla.\n\n"
                        "In sintesi, la mail è pronta da inviare al tuo responsabile.\n")
            out = json.loads(run("--json", "--lang", "it", path).stdout)[0]
        found = {h["rule"] for h in out["hits"]}
        for rule in ("chat-residue", "ecco-opener", "bold-heading", "signposted-ending"):
            self.assertIn(rule, found, rule)

    def test_english_sign_off_without_you(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "en.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write("The cache keeps the last ten results.\n\nLet me know if anything needs changing.\n"
                        "Just let me know whether the limit should be higher.\n")
            out = json.loads(run("--json", "--lang", "en", path).stdout)[0]
        matches = [h["match"] for h in out["hits"] if h["rule"] == "chat-residue"]
        self.assertEqual(len(matches), 2, matches)

    def test_split_contrast_with_contractions(self):
        r, _ = scan_json("contrast-en.md", "--lang", "en")
        lines = {h["line"] for h in r["hits"] if h["rule"] == "not-x-but-y"}
        self.assertEqual(lines, {1, 3, 5, 7}, r["hits"])

    def test_italian_hope_it_helps(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "it.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write("La procedura richiede due passaggi.\n\nSpero che questo ti sia utile!\n\n"
                        "Spero che questa guida vi sia d’aiuto.\n")
            out = json.loads(run("--json", "--lang", "it", path).stdout)[0]
        lines = {h["line"] for h in out["hits"] if h["rule"] == "chat-residue" and h["tier"] == "S"}
        self.assertEqual(lines, {3, 5}, out["hits"])

    def test_ecco_opener_reports_its_own_line(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "it.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write("La riunione è fissata per giovedì.\n\nEcco come preparare la sala.\n")
            out = json.loads(run("--json", "--lang", "it", path).stdout)[0]
        hit = next(h for h in out["hits"] if h["rule"] == "ecco-opener")
        self.assertEqual((hit["line"], hit["col"]), (3, 1))
        self.assertTrue(hit["match"].startswith("Ecco"), hit["match"])

    def test_italian_punctuation(self):
        r, _ = scan_json("punct-it.md")
        for rule in ("accent-error", "double-space", "space-before-punct", "space-after-comma",
                     "space-after-period", "exclamation-stack", "em-dash", "hyphen-as-dash"):
            self.assertIn(rule, rules(r), rule)
        self.assertIn("quote-mix", rules(r, "W"))


class ScanStaysQuiet(unittest.TestCase):
    def test_human_text_has_no_open_hits(self):
        r, code = scan_json("human-en.txt")
        self.assertEqual(rules(r), set())
        self.assertEqual(code, 0)

    def test_code_spans_are_ignored(self):
        r, _ = scan_json("punct-it.md")
        self.assertFalse(any("codice" in h["match"] for h in r["hits"]))


class KeepFile(unittest.TestCase):
    def test_kept_hits_and_metrics_resolve(self):
        with tempfile.TemporaryDirectory() as d:
            keep = os.path.join(d, "keep.tsv")
            with open(keep, "w", encoding="utf-8") as f:
                f.write("not-x-its-y\tisn't just a trend — it's\tquote\n")
                f.write("em-dash\t—\tquote\n")
            r, code = scan_json("compare-original.md", "--keep", keep)
            self.assertTrue(all(h["kept"] for h in r["hits"] if h["tier"] in "SM"))
            self.assertEqual(code, 0)

    def test_repository_keep_file_is_read_without_a_flag(self):
        # a hit kept on purpose stays kept next session: the keep file lives in the repository, not the scratchpad
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, ".git"), "w") as f:  # a worktree's .git is a file; found walking up
                f.write("gitdir: elsewhere\n")
            os.makedirs(os.path.join(d, "docs", "deep"))
            doc = os.path.join(d, "docs", "post.md")
            shutil.copy(os.path.join(FIX, "compare-original.md"), doc)
            with open(os.path.join(d, ".slop-prose-keep.tsv"), "w", encoding="utf-8-sig") as f:
                f.write("# kept on purpose\nnot-x-its-y\tisn't just a trend — it's\tquote\n")
            extra = os.path.join(d, "extra.tsv")
            with open(extra, "w", encoding="utf-8") as f:
                f.write("em-dash\t—\tquote\n")
            out = run("--json", "--keep", extra, doc, cwd=os.path.join(d, "docs", "deep"))
            r = json.loads(out.stdout)[0]
            self.assertEqual(out.returncode, 0, [h for h in r["hits"] if not h["kept"]])
            self.assertEqual(run(doc, cwd=d).returncode, 1)  # the em dashes are kept only by --keep
            missing = run("--keep", os.path.join(d, "nope.tsv"), doc, cwd=d)
        self.assertEqual(missing.returncode, 2)
        self.assertIn("keep file not found", missing.stderr)

    def test_the_keep_file_is_the_one_of_the_scanned_files_repository_not_of_the_current_folder(self):
        with tempfile.TemporaryDirectory() as d:
            repo, elsewhere = os.path.join(d, "repo"), os.path.join(d, "elsewhere")
            os.makedirs(os.path.join(repo, ".git"))
            os.makedirs(os.path.join(elsewhere, ".git"))
            doc = os.path.join(repo, "post.md")
            shutil.copy(os.path.join(FIX, "compare-original.md"), doc)
            with open(os.path.join(repo, ".slop-prose-keep.tsv"), "w", encoding="utf-8") as f:
                f.write("not-x-its-y\tisn't just a trend — it's\tquote\nem-dash\t—\tquote\n")
            with open(os.path.join(elsewhere, ".slop-prose-keep.tsv"), "w", encoding="utf-8") as f:
                f.write("# another project\n")
            self.assertEqual(run(doc, cwd=elsewhere).returncode, 0)
            # --no-repo-keep: only --keep exempts a hit (the release check's README sweep)
            self.assertEqual(run("--no-repo-keep", doc, cwd=repo).returncode, 1)

    def test_outside_a_repository_the_keep_file_of_the_current_folder_is_read(self):
        with tempfile.TemporaryDirectory() as d:
            doc = os.path.join(d, "post.md")
            shutil.copy(os.path.join(FIX, "compare-original.md"), doc)
            with open(os.path.join(d, ".slop-prose-keep.tsv"), "w", encoding="utf-8") as f:
                f.write("not-x-its-y\tisn't just a trend — it's\tquote\nem-dash\t—\tquote\n")
            self.assertEqual(run(doc, cwd=d).returncode, 0)

    def test_an_empty_file_has_no_words(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "empty.md")
            open(path, "w").close()
            out = json.loads(run("--json", path).stdout)[0]
        self.assertEqual(out["metrics"]["words"], 0)


class Fix(unittest.TestCase):
    def test_fix_corrects_and_preserves_code(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "p.md")
            shutil.copy(os.path.join(FIX, "punct-it.md"), path)
            self.assertEqual(run("fix", path).returncode, 0)
            text = read(path)
            for good in ("È una scelta difficile, perché", "cambia. Qual è", "Un po' di",
                         "bene, anche da remoto", "Non so né", "`E' codice , non toccare`"):
                self.assertIn(good, text)
            r = json.loads(run("--json", path).stdout)[0]
            self.assertFalse(rules(r) & {"accent-error", "double-space", "space-before-punct",
                                         "space-after-comma", "space-after-period"})


    def test_fix_keeps_crlf_line_endings(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "crlf.md")
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write("Una riga , perchè.\r\nSeconda riga.\r\n")
            run("fix", path)
            with open(path, encoding="utf-8", newline="") as f:
                text = f.read()
            self.assertEqual(text, "Una riga, perché.\r\nSeconda riga.\r\n")


class Compare(unittest.TestCase):
    def test_reports_lost_facts(self):
        out = run("compare", os.path.join(FIX, "compare-original.md"), os.path.join(FIX, "compare-rewrite.md"))
        self.assertEqual(out.returncode, 1)
        for token in ("https://example.org/s", "`deploy.sh`", "Acme Corp"):
            self.assertIn(token, out.stdout)
        self.assertNotIn("| number | 38", out.stdout)

    def test_fixed_capitals_are_not_lost_names(self):
        # sentence-casing a Title Case heading or lowering a capital after a colon keeps the words
        out = run("compare", os.path.join(FIX, "compare-case-original.md"), os.path.join(FIX, "compare-case-rewrite.md"))
        self.assertEqual(out.returncode, 0, out.stdout)

    def test_a_rewritten_title_case_run_is_not_a_lost_name(self):
        with tempfile.TemporaryDirectory() as d:
            orig, final = os.path.join(d, "orig.md"), os.path.join(d, "final.md")
            with open(orig, "w", encoding="utf-8") as f:
                f.write("# Unlock The Power Of Your Data\n\n## Release: Seamless Data Pipelines\n\n"
                        "We send every report to Acme Corp.\n")
            with open(final, "w", encoding="utf-8") as f:
                f.write("# Get more from your data\n\n## Release notes\n\nWe send every report to Acme Corp.\n")
            out = run("compare", orig, final)
            self.assertEqual(out.returncode, 0, out.stdout)
            with open(final, "w", encoding="utf-8") as f:
                f.write("# Get more from your data\n\nWe send every report to the company.\n")
            out = run("compare", orig, final)
        self.assertEqual(out.returncode, 1)  # a name in a sentence is still a fact
        self.assertIn("Acme Corp", out.stdout)

    def test_a_name_on_a_signature_or_byline_line_is_still_a_fact(self):
        for line, name in (("Thanks, Maria Rossi", "Maria Rossi"), ("Author: Jane Doe", "Jane Doe"),
                           ("Grazie, Maria Grazia Rossi.", "Maria Grazia Rossi")):
            with self.subTest(line=line), tempfile.TemporaryDirectory() as d:
                orig, final = os.path.join(d, "orig.md"), os.path.join(d, "final.md")
                with open(orig, "w", encoding="utf-8") as f:
                    f.write(f"The report is attached.\n\n{line}\n")
                with open(final, "w", encoding="utf-8") as f:
                    f.write("The report is attached.\n\nThanks\n")
                out = run("compare", orig, final)
                self.assertEqual(out.returncode, 1, out.stdout)
                self.assertIn(f"| name | {name} |", out.stdout)

    def test_identical_files_pass(self):
        path = os.path.join(FIX, "slop-en.md")
        self.assertEqual(run("compare", path, path).returncode, 0)


class SourceSweep(unittest.TestCase):
    """A sweep of a source file: the snapshot keeps the extension, so it is read as the same kind of file."""
    ORIGINAL = ('// We delve into the robust signup flow here.\n'
                'export function Signup() {\n'
                '  return <button title="Unlock the full potential of your team">Join 2,000 teams</button>;\n'
                '}\n')
    REWRITE = ORIGINAL.replace("Unlock the full potential of your team", "Start your free trial")

    def sweep(self, d, snapshot_name):
        orig, final = os.path.join(d, snapshot_name), os.path.join(d, "Signup.tsx")
        for path, text in ((orig, self.ORIGINAL), (final, self.REWRITE)):
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        home = os.path.join(d, "home")
        env = dict(os.environ, PYTHONIOENCODING="utf-8", SUPAH_PROSE_HOME=home, SUPAH_PROSE_NO_CALIBRATION="1")
        compare = subprocess.run([sys.executable, SCAN, "compare", orig, final], capture_output=True,
                                 text=True, encoding="utf-8", env=env)
        verdict = subprocess.run([sys.executable, SCAN, "verdict", orig, final], capture_output=True,
                                 text=True, encoding="utf-8", env=env)
        log = read(os.path.join(home, "verdicts.tsv")) if os.path.exists(os.path.join(home, "verdicts.tsv")) else ""
        return compare, verdict, log

    def test_snapshot_named_stem_orig_ext_completes_the_sweep(self):
        with tempfile.TemporaryDirectory() as d:
            compare, verdict, log = self.sweep(d, "Signup.orig.tsx")
        self.assertEqual(compare.returncode, 0, compare.stdout)  # a rewritten UI string is not a lost quote
        self.assertEqual(verdict.returncode, 0, verdict.stderr)
        self.assertIn("inflated", log)  # the rewritten UI string is a tell
        self.assertNotIn("delve", log.lower())  # the code comment was never prose

    def test_compare_keeps_facts_of_ui_strings(self):
        with tempfile.TemporaryDirectory() as d:
            orig, final = os.path.join(d, "Signup.orig.tsx"), os.path.join(d, "Signup.tsx")
            with open(orig, "w", encoding="utf-8") as f:
                f.write(self.ORIGINAL)
            with open(final, "w", encoding="utf-8") as f:
                f.write(self.ORIGINAL.replace("Join 2,000 teams", "Join our teams"))
            out = run("compare", orig, final)
        self.assertEqual(out.returncode, 1)
        self.assertIn("2,000", out.stdout)


class Rules(unittest.TestCase):
    def test_every_category_matches_a_tells_heading(self):
        tells = read(os.path.join(ROOT, "skills", "ai-slop-prose", "TELLS.md"))
        out = run("rules").stdout
        cats = {line.split("|")[2].strip() for line in out.splitlines()
                if line.startswith("| ") and line.count("|") == 5 and "category" not in line}
        for cat in cats:
            self.assertRegex(tells, rf"## \d+\. {cat}\n", cat)

    def test_every_rule_is_listed_in_tells(self):
        tells = read(os.path.join(ROOT, "skills", "ai-slop-prose", "TELLS.md"))
        out = run("rules").stdout
        rules = {line.split("|")[1].strip() for line in out.splitlines()
                 if line.startswith("| ") and line.count("|") == 5 and "category" not in line}
        for rule in rules:
            self.assertIn(f"`{rule}`", tells, rule)


class SweepDoc(unittest.TestCase):
    def test_parallel_workers_never_write_the_shared_keep_file(self):
        # orchestrate workers run at once: each keeps its own scratchpad keep file, the coordinator
        # appends them to the repository's before the rescan (as doc-truth does)
        skill = read(os.path.join(ROOT, "skills", "ai-slop-prose", "SKILL.md"))
        step = skill.split("1. **Snapshot**", 1)[1].split("\n2. ", 1)[0]
        self.assertIn("its own keep file in the scratchpad", step)
        self.assertIn("never to `.slop-prose-keep.tsv`", step)
        self.assertIn("the coordinator appends them to `.slop-prose-keep.tsv`", step)
        self.assertIn("then rescans", step)

    def test_tells_explains_the_isolated_mark(self):
        # the report prints `isolated` in its kept column (#43): TELLS.md says what it means
        tells = read(os.path.join(ROOT, "skills", "ai-slop-prose", "TELLS.md"))
        self.assertIn("A hit marked `isolated` is an M hit shown at W", tells)
        self.assertIn("one rule alone is not enough evidence", tells)


def scan_snippet(text, lang, name="note.md"):
    """Hits of one text written to a temporary file, scanned at the designed tiers."""
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return json.loads(run("--json", "--lang", lang, path).stdout)[0]["hits"]


def hits_of(hits, rule):
    return [h for h in hits if h["rule"] == rule]


class HumanizerGaps(unittest.TestCase):
    """Patterns from the humanizer comparison (docs/research/2026-12-humanizer-comparison.md)."""

    def test_three_sentences_opening_on_the_same_word_in_one_paragraph(self):
        hits = scan_snippet("We moved the backup job to Sunday. We kept the old script for a week. "
                            "We deleted it once the first run passed.\n", "en")
        found = hits_of(hits, "repeated-opener")
        self.assertEqual(len(found), 1, hits)
        self.assertEqual((found[0]["category"], found[0]["tier"]), ("rhythm", "W"))  # anaphora can be deliberate
        self.assertTrue(found[0]["match"].startswith("We deleted"), found[0])

    def test_repeated_openers_across_paragraphs_or_articles_are_not_hits(self):
        hits = scan_snippet("We moved the job. We kept the script.\n\nWe deleted it later.\n\n"
                            "The job runs on Sunday. The script is gone. The log stays for a month.\n", "en")
        self.assertEqual(hits_of(hits, "repeated-opener"), [], hits)

    def test_italian_repeated_openers(self):
        hits = scan_snippet("Abbiamo spostato il backup alla domenica. Abbiamo tenuto il vecchio script. "
                            "Abbiamo cancellato tutto dopo la prima esecuzione.\n", "it")
        self.assertEqual(len(hits_of(hits, "repeated-opener")), 1, hits)

    def test_a_first_sentence_that_only_says_the_heading_matters(self):
        hits = scan_snippet("# Notes\n\n## Backups\n\nBackups are essential. The job copies the database at 02:00.\n\n"
                            "## Logging\n\nLogging matters.\n", "en")
        found = hits_of(hits, "heading-echo")
        self.assertEqual([h["line"] for h in found], [5, 9], hits)
        self.assertEqual(found[0]["match"], "Backups are essential.")
        self.assertEqual(found[0]["category"], "framing")

    def test_a_first_sentence_that_starts_with_the_heading_and_says_something(self):
        hits = scan_snippet("## Install\n\nInstall with the script in the release folder.\n\n"
                            "## Backups\n\nBackups are taken at 02:00 and kept for a month.\n", "en")
        self.assertEqual(hits_of(hits, "heading-echo"), [], hits)

    def test_italian_heading_echo(self):
        hits = scan_snippet("## Sicurezza\n\nLa sicurezza è fondamentale. Le chiavi ruotano ogni mese.\n\n"
                            "## Backup\n\nIl backup parte alle 2 di notte.\n", "it")
        self.assertEqual([h["line"] for h in hits_of(hits, "heading-echo")], [3], hits)

    def test_landscape_counts_toward_density_not_as_a_marked_word(self):
        # as a marked word it tipped a human answer over the evidence bar (2026-12 calibration)
        text = " ".join(["The hiring landscape changed after the merger and the team grew."] * 30) + "\n"
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "note.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            r = json.loads(run("--json", "--lang", "en", path).stdout)[0]
        self.assertEqual(hits_of(r["hits"], "marked-word"), [])
        self.assertIn("style_words_per_1k", r["flags"])

    def test_new_patterns_stay_linear_on_pathological_input(self):
        import time
        text = ("## " + " " * 40000 + "#x\n" + "## Backups\n\n" * 3000 + "We go. " * 20000 + "\n"
                + ("less a, " * 5000) + "\n")
        started = time.monotonic()
        scan_snippet(text, "en")
        self.assertLess(time.monotonic() - started, 10)

    def assert_each_line_hits(self, lang, cases):
        """cases: (line of text, rule it must raise, or None for a line that must raise none of the rules)."""
        watched = {rule for _, rule in cases if rule}
        for line, rule in cases:
            with self.subTest(line=line):
                found = {h["rule"] for h in scan_snippet(line + "\n", lang)} & watched
                self.assertEqual(found, {rule} if rule else set())

    def test_english_line_patterns(self):
        self.assert_each_line_hits("en", [
            ("We're excited to announce the spring schedule for the reading group.", "staged-opener"),
            ("Here's what you need to know about the new parking rules.", "staged-opener"),
            ("The part nobody tells you about is the paperwork.", "staged-opener"),
            ("You're absolutely right, the date is wrong.", None),  # a Reddit reply in the human corpus
            ("Want me to expand the section on refunds?", "chat-residue"),
            ("The queue now drains in four minutes. Let that sink in.", "importance-flag"),
            ("Less paperwork, more time with patients.", "rather-than-merely"),
            ("Information about the founder is not publicly available.", "source-gap"),
            ("I couldn't find any information about the second owner.", "source-gap"),
            ("The table below compares the three price plans.", "meta-text"),
            ("The table below summarizes the releases.", None),  # human licence text (fixtures/human-en.txt)
            ("Some might argue that a weekly meeting is enough.", "strawman"),
            ("Don't get me wrong, the old system worked.", "strawman"),
            ("At its core, the plan is about saving money.", "deep-saying"),
            ("Trust is the currency of a small team.", "deep-saying"),
            ("The meeting ran long -- nobody had read the agenda.", "hyphen-as-dash"),
            ("Some of the parts arrived late, and the rest came on Monday.", None),
            ("The core of the reactor was cooled with sea water.", None),
            ("We announced the schedule on Friday.", None),
            ("Run the script with --json to get the raw hits.", None),
        ])

    def test_italian_line_patterns(self):
        self.assert_each_line_hits("it", [
            ("Ecco cosa devi sapere sul nuovo orario della biblioteca.", "staged-opener"),
            ("Siamo entusiasti di annunciare il programma di primavera del circolo.", "staged-opener"),
            ("Meno burocrazia, più tempo con i pazienti.", "rather-than-merely"),
            ("Non ho trovato informazioni sul secondo proprietario della casa.", "source-gap"),
            ("La tabella qui sotto confronta i tre piani tariffari del servizio.", "meta-text"),
            ("Di seguito trovi i passaggi per chiedere il rimborso.", "meta-text"),
            ("Qualcuno potrebbe obiettare che una riunione a settimana basta.", "strawman"),
            ("Non fraintendermi, il vecchio sistema funzionava.", "strawman"),
            ("Siamo lieti di annunciare la nascita di Marco.", None),
            ("Di seguito il testo integrale della lettera del sindaco.", None),
        ])


class BadInput(unittest.TestCase):
    """A missing path, a directory or a file that is not UTF-8: one line on stderr, the other files go on, exit 2."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.missing = os.path.join(self.dir, "gone.md")
        self.latin = os.path.join(self.dir, "latin.md")
        with open(self.latin, "wb") as f:
            f.write("Caffè e perché.\n".encode("cp1252"))
        self.good = os.path.join(FIX, "slop-en.md")

    def assert_one_line_each(self, out, *paths):
        self.assertNotIn("Traceback", out.stderr)
        lines = out.stderr.strip().splitlines()
        self.assertEqual(len(lines), len(paths), out.stderr)
        for line, path in zip(lines, paths):
            self.assertIn(path, line)

    def test_scan_reports_each_bad_path_and_scans_the_rest(self):
        out = run("--json", self.missing, self.dir, self.latin, self.good)
        self.assertEqual(out.returncode, 2)
        self.assert_one_line_each(out, self.missing, self.dir, self.latin)
        self.assertIn("not UTF-8", out.stderr)
        results = json.loads(out.stdout)
        self.assertEqual([r["file"] for r in results], [self.good])
        self.assertEqual(rules(results[0]), rules(scan_json("slop-en.md")[0]))  # the readable file's hits are unchanged

    def test_markdown_report_still_lists_the_readable_file(self):
        out = run(self.missing, self.good)
        self.assertEqual(out.returncode, 2)
        self.assertIn(self.good, out.stdout)

    def test_only_bad_paths_is_still_exit_2(self):
        self.assertEqual(run(self.missing).returncode, 2)

    def test_fix_skips_a_bad_path(self):
        good = os.path.join(self.dir, "good.md")
        with open(good, "w", encoding="utf-8") as f:
            f.write("Ciao , mondo.\n")
        out = run("fix", self.missing, good)
        self.assertEqual(out.returncode, 2)
        self.assert_one_line_each(out, self.missing)
        self.assertEqual(read(good), "Ciao, mondo.\n")

    def test_compare_names_the_bad_path(self):
        out = run("compare", self.good, self.latin)
        self.assertEqual(out.returncode, 2)
        self.assert_one_line_each(out, self.latin)


class WhitespaceRuns(unittest.TestCase):
    """slop-guard scans every write: a long run of blank lines must not cost quadratic time."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, os.path.dirname(SCAN))
        import scan
        cls.scan = scan

    def elapsed(self, text, lang):
        started = time.monotonic()
        self.scan.scan_text(text, lang, {})
        return time.monotonic() - started

    def test_blank_lines_scan_in_linear_time(self):
        # "\n " * 20000 took about 45 s: `^\s*` at every line start ran to the end of the blank lines
        cases = {"newline-space": "\n " * 20000, "newlines": "\n" * 40000, "space-newline": " \n" * 20000,
                 "tab-newline": "\n\t" * 20000, "then-bullet": "\n " * 20000 + "- **Foo:** bar\n",
                 "then-heading": "\n " * 20000 + "# Title\n\n**Bold heading**\n"}
        for name, text in cases.items():
            for lang in ("en", "it"):
                with self.subTest(name=name, lang=lang):
                    self.assertLess(self.elapsed(text, lang), 5.0)

    def test_unclosed_link_brackets_scan_in_linear_time(self):
        # "[\n" * 20000 took about 4 s and the trailing-space case below about 38 s: the link-only label
        # (`[label](url)` alone on a line, which may span lines) looked for its `]` and `)` from every line start
        cases = {"open-bracket": "[\n" * 20000, "open-paren": "[a](\n" * 20000,
                 "closed-late": "[\n" * 20000 + "](x)" + " " * 20000 + "y",
                 "blank-after-link": "[\n" * 20000 + "](x)" + " \n" * 20000 + "y"}
        for name, text in cases.items():
            with self.subTest(name=name):
                self.assertLess(self.elapsed(text, "en"), 2.0)

    def test_link_only_lines_are_still_labels(self):
        # a link alone on its lines, with the blank lines before and the space after it, is not a sentence
        cases = {"Intro.\n\n[label](https://x)\n\nNext one.": ["Intro.", "Next one."],
                 "Intro.\n[two\nlines](x\ny)  \nNext one.": ["Intro.", "Next one."],
                 "Intro.\n[label](x) trailing words.": ["Intro.\n[label](x) trailing words."],
                 "Intro.\n[label] (x)\n": ["Intro.\n[label] (x)"],
                 "Intro.\n[label](x)\n \n": ["Intro."]}
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(self.scan.sentences(text), expected)

    def test_a_bullet_after_a_blank_line_is_reported_on_its_own_line(self):
        text = "Intro text here.\n\n- **Foo:** bar\n- **Baz:** qux\n\n## 🎉 Party\n\n \n- 🎉 cake\n"
        hits = self.scan.scan_text(text, "en", {})["hits"]
        self.assertEqual([h["line"] for h in hits_of(hits, "bold-lead-bullet")], [3, 4])
        self.assertEqual([h["line"] for h in hits_of(hits, "emoji-marker")], [6, 9])

    def test_sentences_still_drop_list_markers_and_labels_with_their_blank_lines(self):
        # the sentence split the calibration was measured on, kept as it was
        cases = {"Para one.\n\n- item two": ["Para one.\nitem two"],
                 "Para one.\n\n## Head\nnext line.": ["Para one.", "next line."],
                 "Intro.\n \n\t\n1. first\n2. Second one.": ["Intro.\nfirst\nSecond one."],
                 "a\n\n\n[link](x)\n\nB c.": ["a", "B c."],
                 "x  \n\n- \n\n- y z.": ["x  \ny z."]}
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(self.scan.sentences(text), expected)


if __name__ == "__main__":
    unittest.main()
