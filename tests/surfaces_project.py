"""A small project written to a temporary folder and read with `designscan.py surfaces`, for the tests of the inventory.
The one seam of those tests: what the command prints, never a route reader called directly."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCAN = os.path.join(ROOT, "skills", "ai-slop-design", "scripts", "designscan.py")


# runs `surfaces` and prints, in place of the inventory, each path with "outside" in it that Python asks the disk about.
# To look at a link in the current folder without going where it leads (lstat, islink) is no such question
WATCHED = """
import builtins, contextlib, io, os, runpy, sys
asked, home, place = [], os.getcwd() + os.sep, os.path.abspath
def watch(module, name):
    real = getattr(module, name)
    def call(path=".", *a, **k):
        if "outside" in str(path) and not (name in ("lstat", "islink") and place(path).startswith(home)):
            asked.append("%s %s" % (name, path))
        return real(path, *a, **k)
    setattr(module, name, call)
for name in ("listdir", "scandir", "stat", "lstat", "open"):
    watch(os, name)
for name in ("exists", "isfile", "isdir", "islink", "realpath"):
    watch(os.path, name)
watch(builtins, "open")
sys.argv = sys.argv[1:]
sys.path.insert(0, os.path.dirname(sys.argv[0]))
with contextlib.redirect_stdout(io.StringIO()), contextlib.suppress(SystemExit):
    runpy.run_path(sys.argv[0], run_name="__main__")
print("\\n".join(sorted(set(asked))))
"""


# functions of a project whose calls lead nowhere, for the places of a table where one can be called
CALLS = {"returns nothing": "const f = () => {}", "returns itself": "const f = () => f", "calls itself": "const f = (a) => f(a)",
         "two that call each other": "const f = (a) => g(a), g = (a) => f(a)", "leads to one that returns nothing": "const f = () => g(), g = () => {}",
         "gives back its argument": "const f = (a) => a", "never written": "let f"}


def outside(folder):
    """The ways a project in folder/project can write the path of folder/outside: it must read nothing there."""
    full = os.path.join(os.path.realpath(folder), "outside").replace("\\", "/")
    drive, rest = os.path.splitdrive(full)
    host = "//localhost/%s$%s" % (drive[0], rest) if drive else "/" + full
    back = [form.replace("/", "\\") for form in ("../outside", host, "//?/" + full, "//./" + full)]
    return ["../outside", "app/../../outside", full, "./" + full, "/" + full, "app/" + full, host, *back]


def link(target, place):
    """Make place a link to the folder target: a junction on Windows, where a symlink takes a right."""
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(target, place)
    else:
        os.symlink(target, place)


class SurfacesProject(unittest.TestCase):
    def folder(self, files):
        """A temporary folder that holds files: {path: text}."""
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        for name, text in files.items():
            path = os.path.join(folder, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        return folder

    def inventory(self, project, root="."):
        """The inventory of a project, {path: text} or a folder, run from its folder. Every frontend file is in exactly
        one unit."""
        folder = self.folder(project) if isinstance(project, dict) else project
        out = subprocess.run([sys.executable, SCAN, "surfaces", root], capture_output=True, text=True, encoding="utf-8",
                             cwd=folder, timeout=60)
        self.assertEqual((out.returncode, out.stderr), (0, ""))
        data = json.loads(out.stdout)
        placed = [f for u in data["units"] for f in u["files"]]
        self.assertEqual((len(placed), len(set(placed))), (data["files"], data["files"]), "a file in no unit or in two")
        return data

    def asked_outside(self, project):
        """The paths of a folder "outside", or through a link of that name, that the inventory asks the disk about."""
        out = subprocess.run([sys.executable, "-c", WATCHED, SCAN, "surfaces"], capture_output=True, text=True,
                             encoding="utf-8", cwd=project, timeout=60)
        self.assertEqual((out.returncode, out.stderr), (0, ""))
        return out.stdout.split("\n")[:-1] if out.stdout.strip() else []

    def units(self, project, root="."):
        """{unit: files} of a project."""
        return {u["unit"]: u["files"] for u in self.inventory(project, root)["units"]}

    def printed(self, project):
        """The line `surfaces --out` prints for a project."""
        out = subprocess.run([sys.executable, SCAN, "surfaces", "--out", os.path.join(self.folder({}), "surfaces.json")],
                             capture_output=True, text=True, encoding="utf-8", cwd=self.folder(project), timeout=60)
        self.assertEqual((out.returncode, out.stderr), (0, ""))
        return out.stdout.strip()

    def unread(self, project):
        """[(route, file, line, reason)] of the routes that could not be read."""
        return [(r["route"], r["file"], r["line"], r["reason"]) for r in self.inventory(project)["unread_routes"]]


class RouterProject(SurfacesProject):
    """For a router of JavaScript. A class says how the inventory names it, and the folder and ending of its pages."""
    framework = folder_of_pages = ending = ""

    def pages(self, project, folder=None):
        """{surface: its page files, without folder and ending}, and nothing unread."""
        data, folder = self.inventory(project), self.folder_of_pages if folder is None else folder
        self.assertEqual((data["framework"], data["fallback"], data["unread_routes"]), (self.framework, None, []))
        return {u["unit"]: [f.removeprefix(folder + "/").removesuffix(self.ending) for f in u["entries"]]
                for u in data["units"] if u["kind"] == "route"}
