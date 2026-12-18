"""Tests for the repository rules scripts/release.py checks. Run: python -m unittest discover -s tests"""
import glob
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import release  # noqa: E402


def agent_bash():
    """The bash an agent's shell tool runs: Git Bash on Windows, where C:\\Windows\\System32\\bash.exe is the
    WSL launcher and, with no distribution installed (GitHub's runners), prints install help instead."""
    git = os.path.join(os.environ.get("ProgramFiles", ""), "Git", "bin", "bash.exe")
    for bash in ([git] if os.name == "nt" else []) + [shutil.which("bash")]:
        if not bash or not os.path.isfile(bash):
            continue
        try:
            probe = subprocess.run([bash, "-c", "echo ok"], capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            continue
        if probe.returncode == 0 and probe.stdout.strip() == "ok":
            return bash
    return None


class Copies(unittest.TestCase):
    def test_every_copy_of_learn_and_the_scanners_equals_its_source(self):
        self.assertEqual(release.check_scanner_copy(), [])


UNITTEST_FAILED = """\
.....F..E..
======================================================================
FAIL: test_slow (tests.test_perf.Tools.test_slow)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "tests/test_perf.py", line 391, in test_slow
    self.assertTrue(False, rows)
AssertionError: False is not true : ['(program)']

======================================================================
ERROR: test_missing (tests.test_deps.Run.test_missing)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "tests/test_deps.py", line 12, in test_missing
    open("nowhere")
FileNotFoundError: [Errno 2] No such file or directory: 'nowhere'

----------------------------------------------------------------------
Ran 11 tests in 0.5s

FAILED (failures=1, errors=1)
"""


class Run(unittest.TestCase):
    """A failing step names every failing test with its traceback, so a CI log alone shows what broke."""

    def step(self, output, code):
        script = "import sys; sys.stderr.write(%r); sys.exit(%d)" % (output, code)
        with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            ok = release.run("tests", [sys.executable, "-c", script])
        return ok, out.getvalue()

    def test_a_failing_step_prints_every_fail_and_error_block_with_its_traceback(self):
        ok, out = self.step(UNITTEST_FAILED, 1)
        self.assertFalse(ok)
        for line in ("FAIL: test_slow (tests.test_perf.Tools.test_slow)", "line 391, in test_slow",
                     "AssertionError: False is not true : ['(program)']",
                     "ERROR: test_missing (tests.test_deps.Run.test_missing)",
                     "FileNotFoundError: [Errno 2] No such file or directory: 'nowhere'",
                     "FAILED (failures=1, errors=1)"):
            self.assertIn(line, out)
        self.assertLess(out.index("FAIL: test_slow"), out.index("ERROR: test_missing"))

    def test_a_passing_step_stays_short(self):
        ok, out = self.step("x\n" * 50 + "Ran 11 tests in 0.5s\n\nOK\n", 0)
        self.assertTrue(ok)
        self.assertIn("OK", out)
        self.assertLessEqual(len(out.strip().splitlines()), 7)

    def test_a_failing_step_without_unittest_blocks_still_prints_its_tail(self):
        ok, out = self.step("line\n" * 20 + "CHECK BROKE\n", 1)
        self.assertFalse(ok)
        self.assertIn("CHECK BROKE", out)
        self.assertLessEqual(len(out.strip().splitlines()), 7)


class ReadmeSweep(unittest.TestCase):
    def test_readme_exceptions_come_only_from_docs_readme_keep(self):
        # a root .slop-prose-keep.tsv must not silently exempt README hits (AGENTS.md)
        cmd = release.readme_sweep(["README.md"])
        self.assertIn("--no-repo-keep", cmd)
        self.assertEqual(cmd[cmd.index("--keep") + 1], release.KEEP)


class Paragraphs(unittest.TestCase):
    def test_every_skill_carries_the_three_shared_paragraphs_in_order(self):
        for path in glob.glob(os.path.join(ROOT, "skills", "*", "SKILL.md")):
            with open(path, encoding="utf-8") as f:
                text = f.read()
            with self.subTest(skill=os.path.basename(os.path.dirname(path))):
                at = [text.find(p) for p in (release.ASK_WITH_OPTIONS, release.NEXT_STEP, release.LESSONS)]
                self.assertNotIn(-1, at)
                self.assertEqual(at, sorted(at))

    def test_the_lessons_read_command_exits_0_when_the_file_is_missing(self):
        # a project without .supah/ made the read end the agent's Bash call with exit code 2
        bash = agent_bash()
        if not bash:
            self.skipTest("no working bash")
        found = re.search(r"`(sed [^`]*LESSONS\.md[^`]*)`", release.LESSONS)
        self.assertIsNotNone(found, "the Lessons paragraph names its read command")
        cmd = found.group(1).replace("<skill>", "ai-slop-design")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as empty:
            run = subprocess.run([bash, "-c", cmd], cwd=empty, capture_output=True, text=True)
            self.assertEqual((run.returncode, run.stdout), (0, ""))
            os.mkdir(os.path.join(empty, ".supah"))
            with open(os.path.join(empty, ".supah", "LESSONS.md"), "w", encoding="utf-8") as f:
                f.write("## ai-slop-design-extra\n- no\n## ai-slop-design\n- yes\n## orchestrate\n- no\n")
            run = subprocess.run([bash, "-c", cmd], cwd=empty, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0)
            self.assertIn("- yes", run.stdout)
            self.assertNotIn("- no", run.stdout)


if __name__ == "__main__":
    unittest.main()
