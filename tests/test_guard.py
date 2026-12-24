"""Tests for plugins/slop-guard/hooks/guard.py. Run: python -m unittest discover -s tests"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, "plugins", "slop-guard", "hooks", "guard.py")
HOME = tempfile.mkdtemp()  # empty learned model, so results don't depend on the machine's verdicts
SLOP = "This isn't about speed. It's about trust. I hope this helps — let me know!\n"


def run(command, event=None, raw=None):
    env = dict(os.environ, SUPAH_PROSE_HOME=HOME, SUPAH_DESIGN_HOME=HOME)
    data = raw if raw is not None else json.dumps(event) if event is not None else ""
    return subprocess.run([sys.executable, GUARD, command], input=data, capture_output=True,
                          text=True, encoding="utf-8", env=env, timeout=60)


def write(path, content):
    return {"tool_name": "Write", "tool_input": {"file_path": path, "content": content}}


class Session(unittest.TestCase):
    def test_prints_rules_within_token_budget(self):
        out = run("session")
        self.assertEqual(out.returncode, 0)
        self.assertIn("slop-guard", out.stdout)
        self.assertLess(len(out.stdout), 800, "rules are injected every session: keep them short")
        self.assertIn("one look per role", out.stdout)


class Post(unittest.TestCase):
    def test_reports_tells_in_one_line(self):
        out = run("post", write(os.path.join(HOME, "notes.md"), SLOP))
        self.assertEqual(out.returncode, 2)
        self.assertEqual(out.stdout, "")
        self.assertEqual(len(out.stderr.strip().splitlines()), 1)
        for rule in ("chat-residue", "em-dash"):
            self.assertIn(rule, out.stderr)
        self.assertIn("—", out.stderr)

    def test_silent_on_clean_prose(self):
        out = run("post", write(os.path.join(HOME, "notes.md"), "The cache keeps the last ten results.\n"))
        self.assertEqual((out.returncode, out.stdout, out.stderr), (0, "", ""))

    def test_edit_scans_only_the_new_text(self):
        event = {"tool_name": "Edit", "tool_input": {"file_path": os.path.join(HOME, "notes.md"),
                                                      "old_string": SLOP, "new_string": "The cache is small.\n"}}
        self.assertEqual(run("post", event).returncode, 0)

    def test_multiedit_scans_every_new_string(self):
        event = {"tool_name": "MultiEdit", "tool_input": {"file_path": os.path.join(HOME, "notes.md"),
                                                           "edits": [{"old_string": "a", "new_string": "Fine."},
                                                                     {"old_string": "b", "new_string": SLOP}]}}
        self.assertEqual(run("post", event).returncode, 2)

    def test_skips_other_files_and_agent_documents(self):
        skill = os.path.join(HOME, "skill")
        os.makedirs(skill, exist_ok=True)
        open(os.path.join(skill, "SKILL.md"), "w").close()
        for path in ("data.csv", "SKILL.md", "AGENTS.md", os.path.join(".claude", "notes.md"),
                     os.path.join("skill", "TELLS.md")):
            with self.subTest(path=path):
                self.assertEqual(run("post", write(os.path.join(HOME, path), SLOP)).returncode, 0)

    def test_code_reports_hits_on_the_new_lines_only(self):
        path = os.path.join(HOME, "app.py")
        old = "def parse(raw):\n    try:\n        return int(raw)\n    except ValueError as e:\n        raise e\n"
        added = "\n\ndef double(x):\n    # Return the double\n    return x * 2\n"
        with open(path, "w", encoding="utf-8") as f:
            f.write(old + added)
        edit = {"tool_name": "Edit", "tool_input": {"file_path": path, "old_string": "", "new_string": added}}
        out = run("post", edit)
        self.assertEqual(out.returncode, 2)
        self.assertIn("restating-comment", out.stderr)
        self.assertNotIn("catch-rethrow", out.stderr)  # written earlier, not by this edit
        out = run("post", write(path, old + added))
        self.assertIn("catch-rethrow", out.stderr)

    def test_clean_code_is_silent(self):
        path = os.path.join(HOME, "clean.ts")
        text = "export function area(w: number, h: number) {\n  return w * h;\n}\n"
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        out = run("post", write(path, text))
        self.assertEqual((out.returncode, out.stderr), (0, ""))

    def test_php_placeholder_is_reported_in_one_line(self):
        path = os.path.join(HOME, "Importer.php")
        text = "<?php\n\nfunction import(array $rows): void\n{\n    // TODO: implement the import\n}\n"
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        out = run("post", write(path, text))
        self.assertEqual(out.returncode, 2)
        self.assertEqual(len(out.stderr.strip().splitlines()), 1)
        self.assertIn('placeholder "TODO: implement the import"', out.stderr)

    def test_clean_php_is_silent(self):
        path = os.path.join(HOME, "Area.php")
        text = "<?php\n\nfunction area(int $w, int $h): int\n{\n    return $w * $h;\n}\n"
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        out = run("post", write(path, text))
        self.assertEqual((out.returncode, out.stdout, out.stderr), (0, "", ""))

    def test_code_written_with_crlf_is_still_matched_to_its_lines(self):
        path = os.path.join(HOME, "crlf.py")
        text = "def load(path):\r\n    # TODO: implement the loader\r\n    return path\r\n"
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        out = run("post", write(path, text))
        self.assertEqual(out.returncode, 2, out.stderr)
        self.assertIn('placeholder "TODO: implement the loader"', out.stderr)

    def test_an_edit_whose_text_also_appears_earlier_is_still_scanned(self):
        path = os.path.join(HOME, "twice.py")
        new = "    # TODO: implement the loader\n"
        with open(path, "w", encoding="utf-8") as f:  # the same text sits in the docstring above
            f.write('"""Loaders.\n\n' + new + '"""\n\n\ndef load(path):\n' + new + "    return path\n")
        event = {"tool_name": "Edit", "tool_input": {"file_path": path, "old_string": "    pass\n", "new_string": new}}
        out = run("post", event)
        self.assertEqual(out.returncode, 2, out.stderr)
        self.assertIn('placeholder "TODO: implement the loader"', out.stderr)

    def test_a_file_with_a_byte_order_mark_is_scanned(self):
        path = os.path.join(HOME, "bom.py")
        text = "def load(path):\n    # TODO: implement the loader\n    return path\n"
        with open(path, "w", encoding="utf-8-sig") as f:
            f.write(text)
        out = run("post", write(path, text))
        self.assertEqual(out.returncode, 2, out.stderr)
        self.assertIn('placeholder "TODO: implement the loader"', out.stderr)

    def test_readme_next_to_skill_is_scanned(self):
        os.makedirs(os.path.join(HOME, "skill"), exist_ok=True)
        open(os.path.join(HOME, "skill", "SKILL.md"), "w").close()
        self.assertEqual(run("post", write(os.path.join(HOME, "skill", "README.md"), SLOP)).returncode, 2)


INPUT = ('export function Input({ className, ...props }) {\n'
         '  return <input className={"h-10 rounded-md border border-input px-3 " + className} {...props} />\n}\n')


class DesignSystem(unittest.TestCase):
    """ADR 0021: a frontend file is compared with the project's design system, on the lines just written."""

    @classmethod
    def setUpClass(cls):
        cls.app = os.path.join(HOME, "web")
        os.makedirs(os.path.join(cls.app, "components", "ui"), exist_ok=True)
        os.makedirs(os.path.join(cls.app, "app"), exist_ok=True)
        open(os.path.join(cls.app, "package.json"), "w").close()
        with open(os.path.join(cls.app, "components", "ui", "input.tsx"), "w", encoding="utf-8") as f:
            f.write(INPUT)

    def save(self, rel, text, added=None):
        path = os.path.join(self.app, *rel.split("/"))
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        if added is None:
            return run("post", write(path, text))
        return run("post", {"tool_name": "Edit", "tool_input": {"file_path": path, "old_string": "",
                                                                 "new_string": added}})

    def test_a_raw_input_styled_in_place_names_the_component(self):
        out = self.save("app/page.tsx", 'export default function P() {\n'
                                        '  return <input name="q" className="rounded-full border h-12" />\n}\n')
        self.assertEqual(out.returncode, 2)
        self.assertEqual(len(out.stderr.strip().splitlines()), 1)
        self.assertIn('bypass "<input> → Input (components/ui/input.tsx): border h-12 rounded-full"', out.stderr)
        self.assertIn("design system's components", out.stderr)

    def test_drift_on_a_component_and_only_on_the_new_lines(self):
        old = '<input name="q" className="rounded-full border h-12" />\n'
        added = '<Input name="city" className="rounded-full" />\n'
        out = self.save("app/form.tsx", old + added, added)
        self.assertEqual(out.returncode, 2)
        self.assertIn('role-drift "Input radius rounded-full (system: rounded-md)"', out.stderr)
        self.assertNotIn("bypass", out.stderr)  # written earlier, not by this edit

    def test_the_system_changing_itself_is_silent(self):
        text = INPUT.replace("rounded-md", "rounded-full")
        self.assertEqual(self.save("components/ui/input.tsx", text).returncode, 0)
        self.save("components/ui/input.tsx", INPUT)

    def test_reflexes_are_reported_in_a_vue_file(self):
        out = self.save("app/Hero.vue", '<template>\n  <h1 class="bg-gradient-to-r from-pink-500 to-orange-400 '
                                        'bg-clip-text text-transparent">Hi</h1>\n</template>\n')
        self.assertEqual(out.returncode, 2)
        self.assertIn("gradient-text", out.stderr)

    def test_a_candidate_for_a_usability_defect_is_silent(self):
        # ADR 0029: both rules ship at tier W, and the guard reports S and M
        with open(os.path.join(ROOT, "tests", "fixtures", "design", "cards", "bad-page.tsx"), encoding="utf-8") as f:
            out = self.save("app/orders.tsx", f.read())
        self.assertEqual((out.returncode, out.stdout, out.stderr), (0, "", ""))

    def test_a_component_used_as_the_system_says_is_silent(self):
        out = self.save("app/ok.tsx", 'export default function P() {\n  return <Input name="q" className="w-full" />\n}\n')
        self.assertEqual((out.returncode, out.stderr), (0, ""))


class LoadsLittle(unittest.TestCase):
    def test_a_save_loads_the_design_scanner_without_the_inventory_or_its_route_readers(self):
        path = os.path.join(HOME, "page.tsx")
        with open(path, "w", encoding="utf-8") as f:
            f.write("export const Page = () => <p>Orders</p>;\n")
        out = subprocess.run([sys.executable, "-X", "importtime", GUARD, "post"], capture_output=True, text=True,
                             input=json.dumps(write(path, "export const Page = () => <p>Orders</p>;\n")),
                             encoding="utf-8", env=dict(os.environ, SUPAH_DESIGN_HOME=HOME), timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        loaded = {line.rsplit("|", 1)[-1].strip() for line in out.stderr.splitlines()}
        self.assertIn("designscan", loaded)
        copies = os.path.join(ROOT, "plugins", "slop-guard", "designscan")
        for name in ("inventory", "routes", "project", "tsconfig", "jscode"):
            self.assertTrue(os.path.exists(os.path.join(copies, name)) or os.path.exists(os.path.join(copies, name + ".py")), name)
            self.assertNotIn(name, loaded)


class PhpDesign(unittest.TestCase):
    """Blade templates and PHP classes get the design reflexes next to the code findings, on the new lines."""

    @classmethod
    def setUpClass(cls):
        cls.app = os.path.join(HOME, "laravel")
        os.makedirs(cls.app)
        open(os.path.join(cls.app, "composer.json"), "w").close()

    def save(self, rel, text, added=None):
        path = os.path.join(self.app, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        if added is None:
            return run("post", write(path, text))
        return run("post", {"tool_name": "Edit", "tool_input": {"file_path": path, "old_string": "",
                                                                 "new_string": added}})

    def assertSilent(self, out):
        self.assertEqual((out.returncode, out.stdout, out.stderr), (0, "", ""))

    def test_a_blade_file_names_only_the_middot_of_the_new_line(self):
        old = "<p>{{ $item->name }} · {{ $item->size }}</p>\n"
        added = "<p>{{ $order->city }} · {{ $order->date }}</p>\n"
        out = self.save("resources/views/order.blade.php", old + added, added)
        self.assertEqual(out.returncode, 2, out.stderr)
        self.assertEqual(len(out.stderr.strip().splitlines()), 1)
        self.assertIn('slop-guard order.blade.php: middot-meta "{{ $order->city }} · {{ $order->date }}". ', out.stderr)
        self.assertNotIn("$item", out.stderr)

    def test_code_and_design_findings_of_a_php_class_come_in_one_line(self):
        out = self.save("app/Filament/OrderResource.php",
                        "<?php\n\nclass OrderResource\n{\n    // TODO: implement the filters\n"
                        "    public function facts($a, $b)\n    {\n        return implode(' · ', [$a, $b]);\n    }\n}\n")
        self.assertEqual(out.returncode, 2, out.stderr)
        self.assertEqual(len(out.stderr.strip().splitlines()), 1)
        self.assertIn("placeholder \"TODO: implement the filters\"; middot-meta \"implode(' · ', [$a, $b])\". ", out.stderr)

    def test_a_separator_added_on_a_later_line_of_the_text_is_reported(self):
        for rel, text, added in (
                ("resources/views/facts.blade.php", "<p>\n  {{ $a }}\n%s</p>\n", "  · {{ $b }}\n"),
                ("resources/js/facts.tsx", "export const F = ({ a, b }) => (\n  <p>\n    {a}\n%s    {b}\n  </p>\n);\n", "    {' · '}\n"),
                ("app/Line.php", "<?php\n\nclass Line\n{\n    public function facts($a)\n    {\n        return implode(\n%s"
                                 "            $a\n        );\n    }\n}\n", "            ' · ',\n")):
            out = self.save(rel, text % added, added)
            self.assertEqual(out.returncode, 2, rel)
            self.assertEqual(len(out.stderr.strip().splitlines()), 1)
            self.assertIn("middot-meta", out.stderr)
        self.assertSilent(self.save("app/Line.php", text % added, "class Line\n"))

    def test_a_php_edit_leaves_the_old_middot_alone(self):
        added = "    public function total($a)\n    {\n        return $a * 2;\n    }\n"
        self.assertSilent(self.save("app/Facts.php", "<?php\n\nclass Facts\n{\n    public function facts($a, $b)\n    {\n"
                                    "        return \"$a · $b\";\n    }\n\n" + added + "}\n", added))

    def test_clean_blade_and_php_writes_and_php_tests_are_silent(self):
        middot = "<?php\n\nclass Facts\n{\n    public function facts($a, $b)\n    {\n        return \"$a · $b\";\n    }\n}\n"
        self.assertSilent(self.save("resources/views/clean.blade.php",
                                    "@section('title', 'Orders · Shop')\n{{-- name · size --}}\n<p>{{ $item->name }}</p>\n"))
        self.assertSilent(self.save("app/Clean.php", middot.replace(" · ", ", ")))
        self.assertSilent(self.save("tests/Feature/FactsTest.php", middot))
        self.assertSilent(self.save("database/migrations/2026_01_01_facts.php", middot))

    def test_a_view_format_the_scanner_cannot_read_is_silent(self):
        self.assertSilent(self.save("templates/order.html.twig", "<p>{{ item.name }} · {{ item.size }}</p>\n"))


class MalformedInput(unittest.TestCase):
    """A hook that crashes prints a traceback into the session; bad input is not the writer's slop."""

    def assertSilent(self, out):
        self.assertEqual((out.returncode, out.stdout, out.stderr), (0, "", ""))

    def test_empty_stdin_is_silent(self):
        self.assertSilent(run("post"))

    def test_malformed_json_is_silent(self):
        self.assertSilent(run("post", raw='{"tool_name": "Write", "tool_input": {'))

    def test_json_array_is_silent(self):
        self.assertSilent(run("post", [write(os.path.join(HOME, "notes.md"), SLOP)]))

    def test_fields_of_the_wrong_type_are_silent(self):
        notes = os.path.join(HOME, "notes.md")
        for tool_input in ("notes.md", ["notes.md"], {"file_path": 7, "content": SLOP},
                           {"file_path": notes, "content": 7}, {"file_path": notes, "content": None},
                           {"file_path": notes, "edits": "Fine."}, {"file_path": notes, "edits": [SLOP]},
                           {"file_path": notes, "edits": [{"new_string": 7}]},
                           {"file_path": notes, "new_string": ["Fine."]}):
            with self.subTest(tool_input=tool_input):
                self.assertSilent(run("post", {"tool_name": "Write", "tool_input": tool_input}))


if __name__ == "__main__":
    unittest.main()
