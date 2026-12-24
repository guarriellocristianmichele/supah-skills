"""The names of React Router's route files, as flatRoutes() of @react-router/fs-routes reads them. Not a reader itself.
Stdlib only."""
import posixpath
import re
from collections import namedtuple
from fnmatch import fnmatchcase

from frontend import split_ext

EXTS = ".js", ".jsx", ".ts", ".tsx"  # the first there is wins; the .md and .mdx it takes too are no frontend files
MAX_GLOBS = 50  # of the files to leave out
BRACES = re.compile(r"\{([^{}]*)\}")
UNREADABLE = re.compile(r"[!@+?*]\(|\\")  # in a glob: a group of alternatives, an escape

# path: below its parent's, None when it has none. taken: another file, kept in its place, has the same address
Flat = namedtuple("Flat", "file path index taken children")


def tree(files):
    """{name: None for a file, the same again for a folder} of these files."""
    top = {}
    for file in files:
        *folders, name = file.split("/")
        inner = top
        for folder in folders:
            inner = inner.setdefault(folder, {})
        inner[name] = None
    return top


def flat_routes(top, app, folder, ignored=()):
    """[Flat] of the route files in a folder: files at its top, and folders in it that hold a route or an index file.
    top: the tree() of the project's files. ignored: the globs to leave out, relative to the folder app."""
    for name in folder.split("/"):
        top = top.get(name) or {}
    found = {}  # the name of a route, which its extension or its folder's file is no part of -> its file
    for name, inner in sorted(top.items()):
        path = posixpath.join(folder, name)
        if name.startswith(".") or any(_matches(glob, posixpath.relpath(path, app or ".")) for glob in ignored):
            continue
        if inner:
            module = next((stem + ext for stem in ("route", "index") for ext in EXTS if stem + ext in inner), None)
            if module:
                found.setdefault(name, path + "/" + module)
        elif split_ext(name)[1] in EXTS:
            found.setdefault(split_ext(name)[0], path)
    return _nested(found)


def _nested(files):
    """The Flats of {route name: file}. A route is inside the one with the longest name that its own starts with."""
    paths, indexes, taken, children = {}, set(), set(), {None: []}
    kept = set()  # the addresses that have a file, and whether it is an index route's
    for name in sorted(files, key=len, reverse=True):
        segments = _segments(name)
        if segments[-1:] == [("_index", "_index")]:
            indexes.add(name)
            segments.pop()
        paths[name] = path = "/".join(_shown(segments))
        address = path, name in indexes
        if name in indexes or path and not name.split(".")[-1].startswith("_"):  # layouts may share an address
            if address in kept:
                taken.add(name)
            kept.add(address)
        above = next((name[:i] for i in range(len(name) - 1, 0, -1) if name[i] == "." and name[:i] in files), None)
        children.setdefault(above, []).append(name)

    def flat(name, above):
        path = paths[name]
        return Flat(files[name], path[len(above):].strip("/") or None, name in indexes, name in taken,
                    [flat(child, path) for child in children.get(name, ())])
    return [flat(name, "") for name in children[None]]


def _segments(name):
    """[(segment, as written)] of a route's name: `$x` is `:x`, a last `$` is `*`, `(x)` is `x?`, and `[x]` is x as it is."""
    found, text, written, optional, literal = [], "", "", False, False
    for i, c in enumerate(name + "."):
        if i == len(name) or c == "." and not optional and not literal:
            found += [(text, written)] if text else []
            text = written = ""
            continue
        written += c
        if literal or c == "[":
            text += c if literal and c != "]" else ""
            literal = c != "]"
        elif c in "()" and optional == (c == ")"):
            optional = not optional
            text += "?" if c == ")" else ""
        elif c == "$" and not text:
            text = "*" if i == len(name) - 1 else ":"
        else:
            text += c
    return found


def _shown(segments):
    """The segments that are in the address: not those with a `_` in front, and without one at the end."""
    return [text[:-1] if text.endswith("_") and written.endswith("_") else text for text, written in segments
            if not (text.startswith("_") and written.startswith("_"))]


def globs(patterns):
    """The globs of these patterns with their braces written out, or None when one cannot be read."""
    found, todo = [], list(patterns)
    while todo:
        glob = todo.pop()
        braces = BRACES.search(glob)
        if len(found) + len(todo) > MAX_GLOBS or len(glob) > 1000 or UNREADABLE.search(glob) or glob.startswith("!") \
                or braces and "," not in braces[1]:
            return None
        if braces:
            todo += [glob[:braces.start()] + part + glob[braces.end():] for part in braces[1].split(",")]
        else:
            found.append(glob)
    return found


def _matches(glob, path):
    """True when a glob matches the whole path. `**` stands for any number of folders, `*` for a part of one name."""
    names, ends = path.split("/"), {0}
    for part in glob.split("/"):
        ends = set(range(min(ends), len(names) + 1)) if part == "**" else \
            {i + 1 for i in ends if i < len(names) and fnmatchcase(names[i], part)}
        if not ends:
            return False
    return len(names) in ends
