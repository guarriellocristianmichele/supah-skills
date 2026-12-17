"""Docs tests: the links between the skills, their commands, their scripts and their READMEs stay true.

One test per rule: ADR 0012's call graph against what the skills call, fan-outs through orchestrate,
supah-help's routes, the commands the docs name, the scripts' flags and exit codes, the ledger
folders, the READMEs' two languages and the glossary. Run: python -m unittest discover -s tests"""
import glob
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(ROOT, "skills", "*", "SKILL.md")))
ADR_0012 = os.path.join("docs", "adr", "0012-skills-reach-each-other-by-files-and-orchestrate.md")
# skill -> its script whose CLI the skill's own files must describe in full
SCRIPTS = {"deps-review": "deps.py", "perf-check": "bench.py", "ai-slop-audit": "codescan.py",
           "ai-slop-prose": "scan.py", "ai-slop-design": "designscan.py"}
# repository scripts whose subcommands AGENTS.md must name
DEV_SCRIPTS = ("calibrate.py", "calibrate_code.py", "calibrate_design.py")
FALLBACK = re.compile(r"\b(without|otherwise|else|not installed)\b", re.I)


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def agent_files(skill):
    """SKILL.md and the mode and reference files beside it: what an agent running the skill reads."""
    folder = os.path.join(ROOT, "skills", skill)
    return [os.path.join(folder, f) for f in sorted(os.listdir(folder))
            if f.endswith(".md") and f != "README.md"]


def agent_text(skill):
    return "\n".join(read(p) for p in agent_files(skill))


def halves(path):
    """A README's English part and its Italiano part."""
    english, italian = read(path).split("\n## Italiano", 1)
    return {"English": english, "Italiano": italian}


def readmes():
    return (["README.md"] + sorted(os.path.relpath(p, ROOT) for p in glob.glob(os.path.join(ROOT, "skills", "*", "README.md")))
            + sorted(os.path.relpath(p, ROOT) for p in glob.glob(os.path.join(ROOT, "plugins", "*", "README.md"))))


def argument_hint(skill):
    return re.search(r'^argument-hint: "(.*)"$', read("skills", skill, "SKILL.md"), re.M).group(1)


def modes(skill):
    """The modes a skill's argument-hint names: the bare first word of each alternative."""
    found = []
    for alternative in argument_hint(skill).split(" | "):
        word = alternative.split()[0] if alternative.split() else ""
        if re.fullmatch(r"[a-z]+", word) and word not in found:
            found.append(word)
    return found


def names(text, skill):
    return re.search(r"(?<![\w.-])%s(?![\w-])" % re.escape(skill), text) is not None


def graph():
    """ADR 0012's call graph: (caller, target skill, without-the-target cell), and the prose after it."""
    text = read(ADR_0012).split("## Call graph", 1)[1].split("\n## ", 1)[0]
    edges = []
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) == 4 and cells[0] not in ("caller",) and not set(cells[0]) <= set("-: "):
            target = next(s for s in SKILLS if cells[1].startswith(s))
            edges.append((cells[0], target, cells[3]))
    prose = text.rsplit("|", 1)[1]
    return edges, prose


def cli(script_path, *args):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, script_path, *args, "--help"], capture_output=True, text=True,
                          encoding="utf-8", env=env, cwd=ROOT).stdout


def interface(script_path):
    """{subcommand or '': set of flags} from the script's --help."""
    main = cli(script_path)
    script = os.path.basename(script_path)
    subs = re.search(r"\{([a-z,_-]+)\}", re.sub(r"--[a-z-]+ \{[^}]*\}", "", main))  # not an option's choices
    subs = subs.group(1).split(",") if subs else []
    for line in re.findall(r"^\s+%s ([a-z].*)$" % re.escape(script), main, re.M):  # docstring usage lines
        subs += [w for w in (part.split()[0] for part in line.split(" | ") if part.split()) if re.fullmatch(r"[a-z]+", w)]
    result = {"": set(re.findall(r"(?<![\w-])(--[a-z][a-z-]*)", main.rsplit("options:", 1)[-1])) - {"--help"}}
    for sub in dict.fromkeys(subs):
        usage = cli(script_path, sub)
        result[sub] = set(re.findall(r"(?<![\w-])(--[a-z][a-z-]*)", usage)) - {"--help"}
    return result


def ledgers(skill):
    """The state folders a skill's SKILL.md keeps at the repo root (the shared `.supah/` lessons aside)."""
    return [f for f in re.findall(r"`(\.[a-z-]+/)[^`]*` at the repo root", read("skills", skill, "SKILL.md")) if f != ".supah/"]


def script_path(skill):
    return os.path.join(ROOT, "skills", skill, "scripts", SCRIPTS[skill])


def exit_codes(docstring):
    """The exit codes a script's docstring lists after each `Exit`: `Exit 0 ...; 2 ...`, `else 1`,
    `the exit is 2`, `exit 2`."""
    codes = set()
    for segment in re.findall(r"[Ee]xit (?:codes: )?(.*?)(?=\n\s*\n|\n  \S+\.py |\Z)", docstring, re.S):
        codes |= set(re.findall(r"(?:^|[;,]\s*|\b(?:else|is|exit)\s+)(\d)(?=[ .;,])", segment))
    return codes


class CallGraph(unittest.TestCase):
    def test_every_edge_of_the_graph_is_a_call_the_caller_makes_and_says_what_happens_without_it(self):
        edges, _ = graph()
        self.assertTrue(edges)
        for caller, target, without in edges:
            with self.subTest(edge=(caller, target)):
                self.assertTrue(names(agent_text(caller), target))
                self.assertGreater(len(without.split()), 2, "the without-the-target cell is empty")

    def test_every_skill_a_skill_names_is_an_edge_or_said_not_to_be_one(self):
        edges, prose = graph()
        pairs = {(c, t) for c, t, _ in edges}
        sentences = re.split(r"(?<=[.;])\s", prose)
        for caller in SKILLS:
            if caller == "supah-help":
                self.assertIn("supah-help reads every SKILL.md and calls none", prose)
                continue
            text = agent_text(caller)
            for target in SKILLS:
                if target != caller and names(text, target) and (caller, target) not in pairs:
                    with self.subTest(caller=caller, target=target):
                        self.assertTrue(any(names(s, caller) and names(s, target) for s in sentences),
                                        "named in the skill, but neither an edge nor a stated non-edge")

    def test_a_step_that_fans_out_through_orchestrate_says_what_happens_without_it(self):
        for skill in SKILLS:
            for path in agent_files(skill):
                lines = read(path).splitlines() + [""]
                for i, line in enumerate(lines[:-1]):
                    if "`orchestrate` skill" in line:
                        with self.subTest(file=os.path.relpath(path, ROOT), line=i + 1):
                            self.assertIsNotNone(FALLBACK.search(line + " " + lines[i + 1]))

    def test_a_fan_out_over_more_than_three_units_goes_through_orchestrate(self):
        for skill in SKILLS:
            for path in agent_files(skill):
                for i, line in enumerate(read(path).splitlines()):
                    match = re.search(r"more than (3|three) (files|pending|of them|modules|units)", line, re.I)
                    if match:
                        with self.subTest(file=os.path.relpath(path, ROOT), line=i + 1):
                            self.assertIn("orchestrate", line)


class Router(unittest.TestCase):
    def router_texts(self):
        texts = {"SKILL.md": read("skills", "supah-help", "SKILL.md")}
        for half, text in halves(os.path.join("skills", "supah-help", "README.md")).items():
            texts["README.md " + half] = text
        return texts

    def test_supah_help_routes_to_every_skill(self):
        for where, text in self.router_texts().items():
            for skill in SKILLS:
                if skill != "supah-help":
                    with self.subTest(where=where, skill=skill):
                        self.assertTrue(names(text, skill))

    def test_supah_help_routes_to_every_mode_of_every_skill(self):
        for where, text in self.router_texts().items():
            for skill in SKILLS:
                rows = [line for line in text.splitlines() if "/" + skill in line]
                for mode in modes(skill):
                    with self.subTest(where=where, skill=skill, mode=mode):
                        self.assertTrue(any(re.search(r"`(/%s(:%s)? )?%s\b" % (skill, skill, mode), row) for row in rows))

    def test_supah_help_routes_to_every_command_of_perf_checks_script(self):
        subs = [s for s in interface(script_path("perf-check")) if s]
        for where, text in self.router_texts().items():
            rows = " ".join(line for line in text.splitlines() if "/perf-check" in line)
            for sub in subs:
                with self.subTest(where=where, command=sub):
                    self.assertRegex(rows, r"`%s\b" % sub)

    def test_supah_help_lists_every_ledger_where_an_interrupted_session_resumes(self):
        folders = {f for skill in SKILLS for f in ledgers(skill)}
        self.assertIn(".perf-check/", folders)
        for where, text in self.router_texts().items():
            row = [line for line in text.splitlines() if "interrott" in line or "interrupted" in line]
            self.assertTrue(row, where)
            for ledger in sorted(folders):
                with self.subTest(where=where, ledger=ledger):
                    self.assertIn("`%s`" % ledger, row[0])


class Commands(unittest.TestCase):
    MODED = [s for s in SKILLS if modes(s) and not argument_hint(s).startswith("[")]

    def documents(self):
        paths = [os.path.join(ROOT, p) for p in readmes()] + [os.path.join(ROOT, "GLOSSARY.md"), os.path.join(ROOT, "AGENTS.md")]
        paths += glob.glob(os.path.join(ROOT, "docs", "adr", "*.md"))
        for skill in SKILLS:
            paths += agent_files(skill) + glob.glob(os.path.join(ROOT, "skills", skill, "scripts", "**", "*.py"), recursive=True)
        return paths

    def test_every_command_a_doc_or_a_script_names_is_a_real_mode(self):
        pattern = re.compile(r"/(%s)(?::(?:%s))? ([a-z][a-z-]*)\b" % ("|".join(self.MODED), "|".join(self.MODED)))
        for path in self.documents():
            text = read(path)
            for skill, word in pattern.findall(text):
                with self.subTest(file=os.path.relpath(path, ROOT), command="/%s %s" % (skill, word)):
                    self.assertIn(word, modes(skill))

    def test_the_pattern_catches_a_mode_that_does_not_exist(self):
        self.assertNotIn("upgrades", modes("deps-review"))
        self.assertEqual(modes("deps-review"), ["audit", "plan", "publish", "prs", "upgrade", "scheduled"])


class Scripts(unittest.TestCase):
    def test_every_subcommand_and_flag_of_a_skills_script_is_described_in_the_skill(self):
        for skill, script in SCRIPTS.items():
            text = agent_text(skill)
            for sub, flags in interface(script_path(skill)).items():
                if sub:
                    with self.subTest(skill=skill, command=sub):
                        self.assertRegex(text, r'%s"? %s\b' % (re.escape(script), sub))
                for flag in flags:
                    with self.subTest(skill=skill, command=sub, flag=flag):
                        self.assertRegex(text, r"(?<![\w-])%s(?![\w-])" % re.escape(flag))

    def test_every_flag_the_skill_writes_exists_in_the_script(self):
        for skill, script in SCRIPTS.items():
            cli_ = interface(script_path(skill))
            for span in re.findall(r"`([^`]*%s[^`]*)`" % re.escape(script), agent_text(skill)):
                rest = span.split(script, 1)[1].lstrip('>"').split()
                sub = rest[0] if rest and rest[0] in cli_ else ""
                for flag in re.findall(r"(?<![\w-])(--[a-z][a-z-]*)", " ".join(rest)):
                    with self.subTest(skill=skill, span=span[:80], flag=flag):
                        self.assertIn(flag, cli_[sub] | cli_[""] | {"--help"})

    def test_every_exit_code_a_skills_script_lists_is_described_in_the_skill(self):
        least = {"deps-review": 9, "perf-check": 5, "ai-slop-audit": 3, "ai-slop-prose": 3, "ai-slop-design": 3}
        self.assertEqual(set(least), set(SCRIPTS))
        for skill, minimum in least.items():
            doc = read("skills", skill, "scripts", SCRIPTS[skill])
            codes = exit_codes(doc.split('"""', 2)[1])
            self.assertGreaterEqual(len(codes), minimum, skill)
            text = agent_text(skill)
            for code in sorted(codes):
                with self.subTest(skill=skill, code=code):
                    self.assertRegex(text, r"(?i)\bexit %s\b" % code)

    def test_agents_md_names_every_subcommand_of_the_calibration_scripts(self):
        agents = read("AGENTS.md")
        for script in DEV_SCRIPTS:
            line = next(l for l in agents.splitlines() if "scripts/%s " % script in l)
            for sub, _ in interface(os.path.join(ROOT, "scripts", script)).items():
                if sub:
                    with self.subTest(script=script, command=sub):
                        self.assertRegex(line, r"`(python scripts/%s )?%s\b" % (re.escape(script), sub))


class Readmes(unittest.TestCase):
    def test_the_release_check_sweeps_each_part_of_a_readme_with_its_own_language(self):
        # the scanner picks one language per file: a README half Italian was swept with one rule set
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import release
        self.assertEqual(release.readme_sweep(["README.md"], "it")[-3:], ["--lang", "it", "README.md"])
        original = read("README.md")
        with tempfile.TemporaryDirectory() as folder:
            parts = release.split_readmes(["README.md"], folder)
            english, italian = (read(parts[lang][0]) for lang in ("en", "it"))
        self.assertEqual(english.count("\n"), original.count("\n"))
        self.assertEqual(italian.count("\n"), original.count("\n"))
        self.assertNotIn("## Italiano", english)
        self.assertTrue(italian.strip().startswith("## Italiano"))
        self.assertEqual(english.strip() + "\n\n" + italian.strip(), original.strip())

    def test_the_root_readme_names_every_skill_and_plugin_in_both_languages(self):
        plugins = [os.path.basename(os.path.dirname(os.path.dirname(p)))
                   for p in glob.glob(os.path.join(ROOT, "plugins", "*", ".claude-plugin", "plugin.json"))]
        for half, text in halves("README.md").items():
            for name in SKILLS + plugins:
                with self.subTest(half=half, name=name):
                    self.assertTrue(names(text, name))

    def test_every_skill_readme_names_every_mode_in_both_languages(self):
        for skill in SKILLS:
            for half, text in halves(os.path.join("skills", skill, "README.md")).items():
                for mode in modes(skill):
                    with self.subTest(skill=skill, half=half, mode=mode):
                        self.assertRegex(text, r"`(/%s )?%s\b" % (skill, mode))

    def test_every_ledger_folder_is_named_in_its_skills_readme_in_both_languages(self):
        for skill in SKILLS:
            for ledger in ledgers(skill):
                for half, text in halves(os.path.join("skills", skill, "README.md")).items():
                    with self.subTest(skill=skill, half=half, ledger=ledger):
                        self.assertIn(ledger, text)

    def test_every_script_command_a_readme_names_is_named_in_both_languages(self):
        for skill, script in SCRIPTS.items():
            subs = [s for s in interface(script_path(skill)) if s]
            parts = halves(os.path.join("skills", skill, "README.md"))
            for sub in subs:
                pattern = r'%s"? %s\b' % (re.escape(script), sub)
                if re.search(pattern, parts["English"]):
                    with self.subTest(skill=skill, command=sub):
                        self.assertRegex(parts["Italiano"], pattern)


class Glossary(unittest.TestCase):
    def test_every_term_a_skill_defines_is_in_the_glossary(self):
        glossary = {t.lower() for t in re.findall(r"^\*\*([^*]+)\*\*:$", read("GLOSSARY.md"), re.M)}
        for skill in SKILLS:
            for term in re.findall(r"\*\*([a-z][a-z -]+)\*\*\.? (?:is|are|means)\b", agent_text(skill), re.I):
                singular = re.sub(r"s$", "", term.lower())
                with self.subTest(skill=skill, term=term):
                    self.assertTrue(term.lower() in glossary or singular in glossary)


if __name__ == "__main__":
    unittest.main()
