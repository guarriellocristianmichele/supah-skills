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
