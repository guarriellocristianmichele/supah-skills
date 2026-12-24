"""The project an inventory is read from: its frontend files, their text, and which file an import names. Stdlib only."""
import json
import os
import posixpath
import re

import tsconfig
from frontend import ALIASES, EXTS, PHP_EXTS, STYLE_EXTS, read, split_ext
from inside import inside

# `import a, { b } from`, up to the quote, as one run: nothing after it can make a hostile file be read again and again
# (a word looks behind itself for its start: one that starts with \b is tried at every character, several times slower)
STATEMENT = re.compile(r"(?:import(?<!\wimport)|export(?<!\wexport))[\w*{}\s,$]*")
QUOTED = re.compile(r"""["']([^"'\n]+)["']""")
CALL_IMPORT = re.compile(r"""(?:require(?<!\wrequire)|import(?<!\wimport))\s{0,99}\(\s{0,99}(?:/\*(?:[^*]|\*(?!/)){0,300}\*/\s{0,99}){0,3}["']([^"'\n]+)["']""")
CSS_IMPORT = re.compile(r"""@(?:import|use|forward)\s+(?:url\(\s*)?["']([^"']+)["']""")
HTML_REF = re.compile(r"""<(?:link|script)\b[^>]{0,2000}?\b(?:href|src)\s{0,99}=\s{0,99}["']([^"'#?]+)""", re.I)


def _endings(first):
    """What an import may leave out, the extensions in first before the others."""
    return [""] + [prefix + x for prefix in ("", "/index") for x in sorted(EXTS - PHP_EXTS, key=lambda x: (x not in first, x))]


# a script that imports "./home" means home.ts, also where home.css and home.html sit beside it
ENDINGS, STYLE_ENDINGS = _endings(EXTS - STYLE_EXTS - {".html", ".htm"}), _endings(STYLE_EXTS)


class Project:
    """root: the folder. files: its frontend files, relative to root with forward slashes, in order."""

    def __init__(self, root, files):
        self.root, self.files = root, files
        self._known, self._texts, self._imports, self._resolved = set(files), {}, {}, {}
        package = self._package()
        try:  # the names of the packages the project depends on
            self.packages = {**package.get("dependencies", {}), **package.get("devDependencies", {})}.keys()
        except TypeError:
            self.packages = set()
        imports = package.get("imports")
        self._aliases = tsconfig.aliases(root) + [(pattern, list(_targets(to))) for pattern, to in (
            imports.items() if isinstance(imports, dict) else ())]

    def _package(self):
        """The project's package.json, or {}."""
        try:
            with open(inside(self.root, "package.json") or "", encoding="utf-8") as f:
                package = json.load(f)
        except (OSError, ValueError, RecursionError):
            return {}
        return package if isinstance(package, dict) else {}

    def read(self, file):
        """The text of a file, read once."""
        if file not in self._texts:
            self._texts[file] = read(os.path.join(self.root, file))
        return self._texts[file]

    def imports(self, file):
        """The files that file imports, by any import a script, a style or a page writes."""
        if file not in self._imports:
            text = self.read(file)
            found = [QUOTED.match(text, m.end()) for m in STATEMENT.finditer(text)
                     if m.group(0).rstrip().endswith(("from", "import"))]
            found += [m for pattern in (CALL_IMPORT, CSS_IMPORT, HTML_REF) for m in pattern.finditer(text)]
            specs = [m.group(1) for m in found if m]
            self._imports[file] = {self.resolve(s, file) for s in specs} - {None, file}
        return self._imports[file]

    def resolve(self, spec, importer):
        """The frontend file that spec names in an import of the file importer, or None."""
        spec, style = spec.split("?")[0], split_ext(importer)[1] in STYLE_EXTS
        asked = spec, style, posixpath.dirname(importer) if spec.startswith(("./", "../")) else None
        if asked not in self._resolved:
            self._resolved[asked] = self._resolve(spec, importer, STYLE_ENDINGS if style else ENDINGS)
        return self._resolved[asked]

    def _resolve(self, spec, importer, endings):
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


def _targets(to, depth=0):
    """The files of the project an entry of package.json's imports leads to: a path, a list, or one for each condition."""
    if isinstance(to, str) and to.startswith("./"):
        yield to
    elif isinstance(to, (list, dict)) and depth < 20:
        for part in to.values() if isinstance(to, dict) else to:
            yield from _targets(part, depth + 1)
