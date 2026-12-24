"""The project an inventory is read from: its frontend files, their text, and which file an import names. Stdlib only."""
import json
import os
import posixpath

import tsconfig
from frontend import ALIASES, EXTS, PHP_EXTS, read, split_ext

STYLES = {".css", ".scss", ".less"}


def _endings(first):
    """What an import may leave out, the extensions in first before the others."""
    return [""] + [prefix + x for prefix in ("", "/index") for x in sorted(EXTS - PHP_EXTS, key=lambda x: (x not in first, x))]


# a script that imports "./home" means home.ts, also where home.css and home.html sit beside it
ENDINGS, STYLE_ENDINGS = _endings(EXTS - STYLES - {".html", ".htm"}), _endings(STYLES)


class Project:
    """root: the folder. files: its frontend files, relative to root with forward slashes, in order."""

    def __init__(self, root, files):
        self.root, self.files = root, files
        self._known, self._texts = set(files), {}
        self.packages = self._packages()
        self._aliases = tsconfig.aliases(root)

    def _packages(self):
        """The names of the packages the project's package.json depends on."""
        try:
            with open(os.path.join(self.root, "package.json"), encoding="utf-8") as f:
                package = json.load(f)
            return {**package.get("dependencies", {}), **package.get("devDependencies", {})}.keys()
        except (OSError, ValueError, AttributeError, TypeError):
            return set()

    def read(self, file):
        """The text of a file, read once."""
        if file not in self._texts:
            self._texts[file] = read(os.path.join(self.root, file))
        return self._texts[file]

    def resolve(self, spec, importer):
        """The frontend file that spec names in an import of the file importer, or None."""
        spec = spec.split("?")[0]
        endings = STYLE_ENDINGS if split_ext(importer)[1] in STYLES else ENDINGS
        for base in self._bases(spec, importer):
            base = posixpath.normpath(base)
            for ending in endings:
                if base + ending in self._known:
                    return base + ending
        return None

    def _bases(self, spec, importer):
        """The paths spec can stand for, without the extension it leaves out, the first that exists wins."""
        if spec.startswith(("./", "../")):
            return [posixpath.join(posixpath.dirname(importer), spec)]
        own = tsconfig.expand(self._aliases, spec)
        if spec.startswith("/"):
            return own + [spec[1:], "public/" + spec[1:]]
        return own + next(([t + spec[len(p):] for t in targets] for p, targets in ALIASES if spec.startswith(p)), [])
