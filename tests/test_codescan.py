"""Tests for skills/ai-slop-audit/scripts/codescan.py. Run: python -m unittest discover -s tests"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCAN = os.path.join(ROOT, "skills", "ai-slop-audit", "scripts", "codescan.py")
FIX = os.path.join(ROOT, "tests", "fixtures", "code")


def run(*args, env=None, cwd=None):
    # designed tiers, no learned model; calibration and learning are tested on their own
    env = dict(dict(os.environ, SUPAH_CODE_NO_CALIBRATION="1", SUPAH_CODE_NO_LEARN="1"), **(env or {}))
    return subprocess.run([sys.executable, SCAN, *args], capture_output=True, text=True, encoding="utf-8",
                          env=env, cwd=cwd, timeout=60)


def scan(path, *extra, env=None):
    out = run("--json", *extra, path, env=env)
    return json.loads(out.stdout)[0], out.returncode


def rules(result, tiers="SM"):
    return {h["rule"] for h in result["hits"] if h["tier"] in tiers}


class Python(unittest.TestCase):
    def test_slop(self):
        r, code = scan(os.path.join(FIX, "slop.py"))
        self.assertEqual(code, 1)
        self.assertEqual(rules(r), {"placeholder", "changelog-comment", "step-comment", "restating-comment",
                                    "restating-docstring", "emoji-output", "catch-rethrow", "swallowed-exception",
                                    "annotated-isinstance", "forwarding-wrapper"})
        self.assertEqual(rules(r, "W"), {"bool-return"})
        self.assertEqual(sum(h["rule"] == "restating-comment" for h in r["hits"]), 3)

    def test_human_code_is_clean(self):
        r, code = scan(os.path.join(FIX, "human.py"))
        self.assertEqual((code, r["hits"]), (0, []))

    def test_unparsable_syntax_is_skipped_not_guessed(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "bad.py")
            with open(path, "w", encoding="utf-8") as f:
                f.write("def f(:\n    pass\n")
            r, code = scan(path)
        self.assertIn("cannot parse", r["skipped"])
        self.assertEqual(code, 0)

    def test_keep_file_resolves_a_hit(self):
        with tempfile.TemporaryDirectory() as d:
            keep = os.path.join(d, "keep.tsv")
            with open(keep, "w", encoding="utf-8") as f:
                f.write("forwarding-wrapper\tdef read_config\tterm\n")
            r, _ = scan(os.path.join(FIX, "slop.py"), "--keep", keep)
        kept = [h for h in r["hits"] if h["rule"] == "forwarding-wrapper"]
        self.assertEqual(kept[0]["kept"], "term")


class JavaScript(unittest.TestCase):
    def test_slop(self):
        r, code = scan(os.path.join(FIX, "slop.ts"))
        self.assertEqual(code, 1)
        self.assertEqual(rules(r), {"placeholder", "changelog-comment", "step-comment", "restating-comment",
                                    "emoji-output", "catch-rethrow", "swallowed-exception", "forwarding-wrapper"})

    def test_forwarding_needs_identical_arguments(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "ok.js")
            with open(path, "w", encoding="utf-8") as f:
                f.write("function area(w, h) { return mul(w, h * 2); }\n"
                        "function pick(a, b = 1) { return choose(a, b); }\n")
            r, code = scan(path)
        self.assertEqual((code, r["hits"]), (0, []))


PHP_EXE = shutil.which("php")
NO_PHP = {"PATH": os.path.join(tempfile.gettempdir(), "supah-no-php")}  # a PATH with no php on it
PHP_RULES = {"placeholder", "changelog-comment", "step-comment", "restating-comment", "emoji-output"}


class PHP(unittest.TestCase):
    """Each fixture runs twice: through PHP's tokenizer (php on PATH) and through line patterns (none)."""

    def readers(self):
        yield "line-patterns", NO_PHP
        if PHP_EXE:
            yield "tokenizer", None
        else:  # the tokenizer route needs a php binary; CI without one still covers line patterns
            print("php not on PATH: tokenizer reader not tested", file=sys.stderr)

    def test_slop(self):
        for reader, env in self.readers():
            with self.subTest(reader=reader):
                r, code = scan(os.path.join(FIX, "slop.php"), env=env)
                self.assertEqual(code, 1)
                self.assertEqual(rules(r), PHP_RULES)
                self.assertEqual(sum(h["rule"] == "restating-comment" for h in r["hits"]), 2)
                self.assertEqual(sum(h["rule"] == "placeholder" for h in r["hits"]), 2)
                self.assertEqual([h["line"] for h in r["hits"] if h["rule"] == "emoji-output"], [20, 33])
                self.assertEqual({h["reader"] for h in r["hits"]}, {reader})
                self.assertEqual(r["reader"], reader)

    def test_human_code_is_clean(self):
        for reader, env in self.readers():
            with self.subTest(reader=reader):
                r, code = scan(os.path.join(FIX, "human.php"), env=env)
                self.assertEqual((code, r["hits"]), (0, []))

    def test_keep_file_resolves_a_hit(self):
        with tempfile.TemporaryDirectory() as d:
            keep = os.path.join(d, "keep.tsv")
            with open(keep, "w", encoding="utf-8") as f:
                f.write("step-comment\tStep 1: Read the file\tthe import reads in two passes\n")
            for reader, env in self.readers():
                with self.subTest(reader=reader):
                    r, _ = scan(os.path.join(FIX, "slop.php"), "--keep", keep, env=env)
                    step = [h for h in r["hits"] if h["rule"] == "step-comment"]
                    self.assertEqual(step[0]["kept"], "the import reads in two passes")

    def test_one_php_call_reads_every_file(self):
        if not PHP_EXE:
            self.skipTest("php not on PATH")
        out = run("--json", os.path.join(FIX, "slop.php"), os.path.join(FIX, "human.php"))
        self.assertEqual([r["reader"] for r in json.loads(out.stdout)], ["tokenizer", "tokenizer"])

    def test_blade_templates_get_the_comment_rules_only(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "welcome.blade.php")
            with open(path, "w", encoding="utf-8") as f:
                f.write("<div>\n    {{-- Step 1: Show the greeting --}}\n    <p>{{ $greeting }}</p>\n"
                        "    {{-- TODO: implement the footer --}}\n    @php echo '✅ done'; @endphp\n</div>\n")
            for reader, env in self.readers():
                with self.subTest(reader=reader):
                    r, _ = scan(path, env=env)
                    self.assertEqual({(h["rule"], h["line"]) for h in r["hits"]},
                                     {("step-comment", 2), ("placeholder", 4)})

    def test_rules_lists_php_for_the_comment_and_residue_rules(self):
        out = run("rules")
        langs = {line.split("|")[1].strip(): line.split("|")[4].split() for line in out.stdout.splitlines()[2:]}
        for rule in PHP_RULES:
            self.assertIn("php", langs[rule], rule)


# rule -> lines its slop fixture (tests/fixtures/code/php/<rule>.slop.php) is flagged on by each reader;
# the docblock and type-check rules need the tokens and are off for line patterns
PHP_STRUCTURE = {
    "catch-rethrow": {"tokenizer": [13, 22], "line-patterns": [13, 22]},
    "swallowed-exception": {"tokenizer": [11, 15], "line-patterns": [11, 15]},
    "forwarding-wrapper": {"tokenizer": [10, 15, 21], "line-patterns": [10, 15, 21]},
    "bool-return": {"tokenizer": [5, 16], "line-patterns": [5, 16]},
    "restating-docblock": {"tokenizer": [10, 20], "line-patterns": []},
    "docblock-type-echo": {"tokenizer": [12, 13, 14], "line-patterns": []},
    "annotated-type-check": {"tokenizer": [9, 19], "line-patterns": []},
}
# the comment and residue rules, read the same by both readers
PHP_COMMENTS = {
    "placeholder": [5, 11, 12],
    "changelog-comment": [5, 11],
    "step-comment": [5, 7],
    "restating-comment": [5, 7],
    "emoji-output": [5, 6],
}
PHP_TABLE = dict(PHP_STRUCTURE, **{rule: {"tokenizer": rows, "line-patterns": rows} for rule, rows in PHP_COMMENTS.items()})


class PHPStructure(unittest.TestCase):
    """One slop and one clean fixture per PHP rule, each read by both readers."""
    readers = PHP.readers

    def test_slop_fixture_is_flagged_on_its_lines(self):
        for rule, by_reader in PHP_TABLE.items():
            for reader, env in self.readers():
                with self.subTest(rule=rule, reader=reader):
                    r, _ = scan(os.path.join(FIX, "php", rule + ".slop.php"), env=env)
                    self.assertEqual(r["reader"], reader)
                    self.assertEqual([h["line"] for h in r["hits"] if h["rule"] == rule], by_reader[reader])
                    self.assertEqual({h["rule"] for h in r["hits"]} - {rule}, set())

    def test_clean_fixture_has_no_hit(self):
        for rule in PHP_TABLE:
            for reader, env in self.readers():
                with self.subTest(rule=rule, reader=reader):
                    r, code = scan(os.path.join(FIX, "php", rule + ".clean.php"), env=env)
                    self.assertEqual((code, r["hits"]), (0, []))

    def test_pathological_input_scans_in_linear_time(self):
        # slop-guard scans every save: no PHP pattern may backtrack on a long unclosed catch or @param line
        source = "<?php\ntry { f(); } catch (" + "a " * 20000 + "\n/**\n * @param " + " " * 20000 + "x\n */\n" \
                 "function g(int $a) {}\n" + "if (" * 5000 + "\nfunction h(" + "$a " * 20000 + "\n" \
                 "function k($a): int { return g(" + "$a, " * 20000 + "\n"
        with tempfile.TemporaryDirectory() as d:
            path, tiny = os.path.join(d, "slow.php"), os.path.join(d, "tiny.php")
            for name, text in ((path, source), (tiny, "<?php\nfunction g(int $a) {}\n")):
                with open(name, "w", encoding="utf-8") as f:
                    f.write(text)
            for reader, env in self.readers():
                with self.subTest(reader=reader):
                    started = time.monotonic()
                    scan(tiny, env=env)  # what starting Python (and php) costs on this machine right now
                    baseline, started = time.monotonic() - started, time.monotonic()
                    r, _ = scan(path, env=env)
                    # about 0.15 s more than the tiny file when idle; a backtracking pattern took minutes
                    self.assertLess(time.monotonic() - started - baseline, 1.0)
                    self.assertIn(r["reader"], (reader, "line-patterns"))  # php may reject the broken file

    def test_rules_lists_php_for_every_structural_rule(self):
        out = run("rules")
        langs = {line.split("|")[1].strip(): line.split("|")[4].split() for line in out.stdout.splitlines()[2:]}
        for rule in PHP_STRUCTURE:
            self.assertIn("php", langs[rule], rule)
        for rule in ("restating-docblock", "docblock-type-echo", "annotated-type-check"):
            self.assertEqual(langs[rule], ["php"], rule)


def found(name, rule, env=None):
    """The lines where rule hit in a fixture, and the reader of the file."""
    r, _ = scan(os.path.join(FIX, name), env=env)
    return [h["line"] for h in r["hits"] if h["rule"] == rule], r["reader"]


def other_rules(name, rule, env=None):
    r, _ = scan(os.path.join(FIX, name), env=env)
    return {h["rule"] for h in r["hits"]} - {rule}


class AsyncWithoutAwait(unittest.TestCase):
    """An async function that never awaits: Python through ast, JavaScript and TypeScript by line patterns."""

    def test_python(self):
        self.assertEqual(found("async-without-await.slop.py", "async-without-await")[0], [4, 13, 17])
        self.assertEqual(found("async-without-await.clean.py", "async-without-await")[0], [])

    def test_typescript(self):
        self.assertEqual(found("async-without-await.slop.ts", "async-without-await")[0], [3, 7, 14, 19])
        self.assertEqual(found("async-without-await.clean.ts", "async-without-await")[0], [])

    def test_an_unclosed_body_is_not_guessed(self):
        for ext in ("js", "ts"):
            with self.subTest(ext=ext):
                self.assertEqual(found("unclosed.%s" % ext, "async-without-await")[0], [])

    def test_fixtures_hit_no_other_rule(self):
        for name in ("async-without-await.slop.py", "async-without-await.clean.py",
                     "async-without-await.slop.ts", "async-without-await.clean.ts"):
            with self.subTest(name=name):
                self.assertEqual(other_rules(name, "async-without-await"), set())


class UnusedParameter(unittest.TestCase):
    """Overrides, interface methods, callbacks and stubs are left out; every language reports only the
    unused parameters after the last used one, since a caller fills the earlier ones by position."""

    def test_python(self):
        self.assertEqual(found("unused-parameter.slop.py", "unused-parameter")[0], [1, 5, 10, 14])
        self.assertEqual(found("unused-parameter.clean.py", "unused-parameter")[0], [])

    def test_javascript(self):
        self.assertEqual(found("unused-parameter.slop.js", "unused-parameter")[0], [1, 5])
        self.assertEqual(found("unused-parameter.clean.js", "unused-parameter")[0], [])

    def test_an_unclosed_body_is_not_guessed(self):
        for ext in ("js", "ts"):
            with self.subTest(ext=ext):
                self.assertEqual(found("unclosed.%s" % ext, "unused-parameter")[0], [])

    def test_the_match_names_the_unused_parameters(self):
        r, _ = scan(os.path.join(FIX, "unused-parameter.slop.py"))
        self.assertEqual(r["hits"][0]["match"], "render: unused strict")

    def test_php_needs_the_tokenizer(self):
        self.assertEqual(found("unused-parameter.slop.php", "unused-parameter", NO_PHP), ([], "line-patterns"))
        if not PHP_EXE:
            self.skipTest("php not on PATH")
        self.assertEqual(found("unused-parameter.slop.php", "unused-parameter"), ([3, 10, 15], "tokenizer"))
        self.assertEqual(found("unused-parameter.clean.php", "unused-parameter"), ([], "tokenizer"))

    def test_fixtures_hit_no_other_rule(self):
        for name in ("unused-parameter.slop.py", "unused-parameter.clean.py", "unused-parameter.slop.js",
                     "unused-parameter.clean.js", "unused-parameter.slop.php", "unused-parameter.clean.php"):
            with self.subTest(name=name):
                self.assertEqual(other_rules(name, "unused-parameter"), set())

    def test_designed_tier_only_asks_for_review(self):
        r, code = scan(os.path.join(FIX, "unused-parameter.slop.py"))
        self.assertEqual(({h["tier"] for h in r["hits"]}, code), ({"W"}, 0))


class BoolReturnInJavaScript(unittest.TestCase):
    def test_if_else_returning_true_and_false(self):
        self.assertEqual(found("bool-return.slop.js", "bool-return")[0], [2, 10, 14])
        self.assertEqual(found("bool-return.clean.js", "bool-return")[0], [])

    def test_fixtures_hit_no_other_rule(self):
        for name in ("bool-return.slop.js", "bool-return.clean.js"):
            with self.subTest(name=name):
                self.assertEqual(other_rules(name, "bool-return"), set())

    def test_rules_lists_js_for_the_new_rules(self):
        out = run("rules")
        langs = {line.split("|")[1].strip(): line.split("|")[4].split() for line in out.stdout.splitlines()[2:]}
        self.assertEqual(langs["bool-return"], ["py", "js", "php"])
        self.assertEqual(langs["async-without-await"], ["py", "js"])
        self.assertEqual(langs["unused-parameter"], ["py", "js", "php"])


class Directories(unittest.TestCase):
    def test_a_directory_is_scanned_file_by_file(self):
        out = run("--json", FIX)
        self.assertEqual(out.stderr, "")
        files = {os.path.basename(r["file"]) for r in json.loads(out.stdout)}
        self.assertTrue({"slop.py", "human.py", "slop.ts"} <= files, files)


class BadInput(unittest.TestCase):
    def test_a_missing_path_is_one_line_and_the_rest_is_scanned(self):
        with tempfile.TemporaryDirectory() as d:
            gone = os.path.join(d, "gone.py")
            good = os.path.join(FIX, "slop.py")
            out = run("--json", gone, good)
        self.assertEqual(out.returncode, 2)
        self.assertNotIn("Traceback", out.stderr)
        self.assertEqual(len(out.stderr.strip().splitlines()), 1, out.stderr)
        self.assertIn(gone, out.stderr)
        results = json.loads(out.stdout)
        self.assertEqual([r["file"] for r in results], [good])
        self.assertEqual(rules(results[0]), rules(scan(good)[0]))  # the readable file's hits are unchanged

    def test_a_missing_keep_file_is_a_usage_error(self):
        out = run("--keep", os.path.join(FIX, "no-such-keep.tsv"), os.path.join(FIX, "slop.py"))
        self.assertEqual(out.returncode, 2)
        self.assertNotIn("Traceback", out.stderr)
        self.assertIn("no-such-keep.tsv", out.stderr)

    def test_a_file_that_is_not_utf8_is_still_scanned(self):
        # source code is read with replacement characters: its rules look at code, not at accented text
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "latin.py")
            with open(path, "wb") as f:
                f.write("# caffè\ndef f(x):\n    return x\n".encode("cp1252"))
            out = run("--json", path)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout)[0]["file"], path)


WRAPPER = "def get_json(url):\n    return fetch_json(url)\n"


class Learning(unittest.TestCase):
    def test_every_hit_carries_its_source_line_as_context(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "client.py")
            with open(path, "w", encoding="utf-8") as f:
                f.write(WRAPPER)
            r, _ = scan(path)
        self.assertEqual(r["hits"][0]["context"], "def get_json(url):")

    def test_an_audit_records_its_judgments_once_and_the_model_learns_from_them(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "client.py")
            with open(path, "w", encoding="utf-8") as f:
                f.write(WRAPPER)
            judged = os.path.join(d, "judged.tsv")
            with open(judged, "w", encoding="utf-8") as f:
                f.write("# label<TAB>file<TAB>line<TAB>rule\nfp\t%s\t1\tforwarding-wrapper\n" % path)
            env = {"SUPAH_CODE_HOME": d}
            first = run("verdict", "--judged", judged, env=env)
            second = run("verdict", "--judged", judged, env=env)
            with open(os.path.join(d, "verdicts.tsv"), encoding="utf-8") as f:
                rows = [line.rstrip("\n").split("\t") for line in f][1:]
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual([(r[1], r[2], r[5]) for r in rows], [("py", "forwarding-wrapper", "fp")])
        self.assertIn("recorded 0 verdicts", second.stdout)
        self.assertIn("forwarding-wrapper/py: 1/30 verdicts", first.stdout)

    def test_php_hits_are_recorded_and_count_toward_their_own_30_verdicts(self):
        with tempfile.TemporaryDirectory() as d:
            judged = os.path.join(d, "judged.tsv")
            with open(judged, "w", encoding="utf-8") as f:
                f.write("tell\t%s\t11\tstep-comment\nfp\t%s\t15\trestating-comment\n" % ((os.path.join(FIX, "slop.php"),) * 2))
            out = run("verdict", "--judged", judged, env=dict(NO_PHP, SUPAH_CODE_HOME=d))
            with open(os.path.join(d, "verdicts.tsv"), encoding="utf-8") as f:
                rows = [line.rstrip("\n").split("\t") for line in f][1:]
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual([(r[1], r[2], r[5]) for r in rows],
                         [("php", "step-comment", "tell"), ("php", "restating-comment", "fp")])
        self.assertIn("step-comment/php: 1/30 verdicts", out.stdout)
        self.assertIn("restating-comment/php: 1/30 verdicts", out.stdout)

    def test_a_context_judged_fp_twice_is_kept_by_the_learned_model(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "client.py")
            with open(path, "w", encoding="utf-8") as f:
                f.write(WRAPPER)
            h = scan(path)[0]["hits"][0]
            with open(os.path.join(d, "verdicts.tsv"), "w", encoding="utf-8") as f:
                f.write("\t".join(["time", "lang", "rule", "category", "tier", "label", "reason", "source", "match",
                                   "context"]) + "\n")
                for _ in range(2):
                    f.write("\t".join(["2026-11-18T10:00:00", "py", h["rule"], h["category"], h["tier"], "fp", "fp",
                                       "model", h["match"], h["context"]]) + "\n")
            run("learn", env={"SUPAH_CODE_HOME": d})
            learned, _ = scan(path, env={"SUPAH_CODE_HOME": d, "SUPAH_CODE_NO_LEARN": ""})
        self.assertEqual(learned["hits"][0]["kept"], "learned:context")


class JudgedOnce(unittest.TestCase):
    def test_the_same_hit_named_by_another_path_is_not_recorded_twice(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "client.py")
            with open(path, "w", encoding="utf-8") as f:
                f.write(WRAPPER)
            judged = os.path.join(d, "judged.tsv")
            env = {"SUPAH_CODE_HOME": os.path.join(d, "store")}
            with open(judged, "w", encoding="utf-8") as f:
                f.write("fp\t%s\t1\tforwarding-wrapper\n" % path)
            run("verdict", "--judged", judged, env=env)
            with open(judged, "w", encoding="utf-8") as f:
                f.write("fp\tclient.py\t1\tforwarding-wrapper\n")  # the same file, relative to the cwd below
            second = run("verdict", "--judged", judged, env=env, cwd=d)
        self.assertIn("recorded 0 verdicts", second.stdout)
        self.assertIn("1 already recorded", second.stdout)
        self.assertIn("forwarding-wrapper/py: 1/30 verdicts", second.stdout)

    def test_the_same_place_in_another_project_is_its_own_verdict(self):
        with tempfile.TemporaryDirectory() as d:
            env = {"SUPAH_CODE_HOME": os.path.join(d, "store")}
            for project in ("p1", "p2"):
                os.makedirs(os.path.join(d, project, ".git"))
                path = os.path.join(d, project, "client.py")
                with open(path, "w", encoding="utf-8") as f:
                    f.write(WRAPPER)
                judged = os.path.join(d, project, "judged.tsv")
                with open(judged, "w", encoding="utf-8") as f:
                    f.write("fp\t%s\t1\tforwarding-wrapper\n" % path)
                out = run("verdict", "--judged", judged, env=env)
                self.assertIn("recorded 1 verdicts", out.stdout, project)

    def test_a_missing_file_is_skipped_and_the_rest_recorded(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "client.py")
            with open(path, "w", encoding="utf-8") as f:
                f.write(WRAPPER)
            judged = os.path.join(d, "judged.tsv")
            with open(judged, "w", encoding="utf-8") as f:
                f.write("fp\t%s\t1\tforwarding-wrapper\n" % os.path.join(d, "gone.py"))
                f.write("fp\t%s\t1\tforwarding-wrapper\n" % d)
                f.write("fp\t%s\t1\tforwarding-wrapper\n" % path)
            out = run("verdict", "--judged", judged, env={"SUPAH_CODE_HOME": os.path.join(d, "store")})
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("recorded 1 verdicts", out.stdout)
        self.assertIn("gone.py", out.stderr)


class Calibration(unittest.TestCase):
    def test_every_rule_has_a_calibrated_tier(self):
        sys.path.insert(0, os.path.dirname(SCAN))
        import codescan
        with open(codescan.CALIBRATION_FILE, encoding="utf-8") as f:
            data = json.load(f)
        rules = data["rules"]
        for rule, (_, _, langs) in codescan.RULES.items():
            for lang in [l for l in langs.split() if l in data["sizes"]]:  # languages with a stratum
                with self.subTest(rule=rule, lang=lang):
                    self.assertIn(rules["%s/%s" % (rule, lang)]["tier"], ("S", "M", "W"))

    def test_no_rule_holds_s_or_m_on_fewer_than_8_judged_hits_in_its_language(self):
        with open(os.path.join(os.path.dirname(SCAN), "codescan-calibration.json"), encoding="utf-8") as f:
            rules = json.load(f)["rules"]
        for pair, row in rules.items():
            if row["tier"] in ("S", "M"):
                with self.subTest(pair=pair):
                    self.assertGreaterEqual(row["precision"][1], 8, "%s is %s on %d judged hits" % (
                        pair, row["tier"], row["precision"][1]))

    def test_shipped_tiers_follow_judged_precision(self):
        out = subprocess.run([sys.executable, SCAN, "rules"], capture_output=True, text=True, encoding="utf-8")
        tiers = {line.split("|")[1].strip(): line.split("|")[3].strip() for line in out.stdout.splitlines()[2:]}
        self.assertEqual(tiers["catch-rethrow"], "M/W/W")  # py 7 of 8 judged hits real; js only 4 judged; php none
        self.assertEqual(tiers["forwarding-wrapper"], "W/W/W")  # py 3 of 8, js 5 of 8, php held (below)

    def test_php_takes_its_tiers_from_its_own_judged_hits(self):
        out = subprocess.run([sys.executable, SCAN, "rules"], capture_output=True, text=True, encoding="utf-8")
        tiers = {line.split("|")[1].strip(): line.split("|")[3].strip() for line in out.stdout.splitlines()[2:]}
        self.assertEqual(tiers["step-comment"], "W/W/S")  # php 8 of 8 judged hits real, py 4 of 8
        self.assertEqual(tiers["restating-comment"], "S/S/M")  # php 6 of 8
        self.assertEqual(tiers["docblock-type-echo"], "S")  # 15 of 16
        self.assertEqual(tiers["restating-docblock"], "M")  # 14 of 16

    def test_forwarding_wrapper_in_php_is_held_at_w_whatever_its_precision(self):
        # 30 of 39 real, but only in AI files: every hit in a human file was a framework convention
        with open(os.path.join(os.path.dirname(SCAN), "codescan-calibration.json"), encoding="utf-8") as f:
            row = json.load(f)["rules"]["forwarding-wrapper/php"]
        self.assertEqual((row["tier"], row["precision"]), ("W", [30, 39]))
        self.assertIn("framework conventions", row["held"])


class Rules(unittest.TestCase):
    def test_lists_every_rule(self):
        out = run("rules")
        self.assertEqual(out.returncode, 0)
        for rule in ("placeholder", "forwarding-wrapper", "bool-return"):
            self.assertIn(rule, out.stdout)


if __name__ == "__main__":
    unittest.main()


def audit_doc(name):
    with open(os.path.join(ROOT, "skills", "ai-slop-audit", name), encoding="utf-8") as f:
        return f.read()


class AuditProcedure(unittest.TestCase):
    """The procedure gaps the simulated-user runs found (#49), held in the mode files."""

    def test_rows_scanned_at_an_older_commit_are_refreshed_so_the_audit_can_complete(self):
        scan_step = audit_doc("AUDIT.md").split("3. **Scan.**", 1)[1].split("\n4. ", 1)[0]
        self.assertIn("git diff --quiet <sha> HEAD -- <paths>", scan_step)
        self.assertIn("becomes `scanned@<HEAD>` without a rescan", scan_step)
        self.assertIn("goes back to `pending`", scan_step)

    def test_a_tautological_test_is_judged_alone_not_with_its_file(self):
        category = audit_doc("AUDIT.md").split("- **tautological-test**", 1)[1].split("\n- **", 1)[0]
        self.assertNotIn("with that test file alone", category)
        self.assertIn("selects that one test", category)
        self.assertIn("::", category)
        self.assertIn("-k", category)
        self.assertIn("-t", category)

    def test_the_local_route_names_an_equivalent_for_every_github_form(self):
        local = audit_doc("PUBLISH.md").split("## Local issues", 1)[1].split("\n## ", 1)[0]
        for form in ("`#<n>`", "`Part of #<map>`", "`Blocked by: #<n>`", "`Closes #<n>`", "`Refs #<n>`",
                     "`fix #<n>`", "`fix #<map>`", "permalink", "closed"):
            self.assertIn(form, local)
        for local_form in (".slop-audit/issues/B<n>.md", ".slop-audit/issues/map.md", "`State: open`",
                           "`State: done`", "`State: wontfix`", "<path>:<start>-<end> @ <sha>"):
            self.assertIn(local_form, local)

    def test_fix_and_its_job_point_to_the_local_equivalents(self):
        fix = audit_doc("FIX.md")
        self.assertIn("PUBLISH.md, Local issues", fix)
        self.assertIn("`fix .slop-audit/issues/map.md`", fix)
