"""The units of the design audit's inventory: surfaces, the shared unit, or directories. Stdlib only.

A surface is a route or page plus the files only it reaches. Files reached by several surfaces, or by none a static
read can find, form the shared unit. Every frontend file lands in exactly one unit, so an audit's coverage k/N means
what it says. Which routes there are is a question for the readers in routes/; the grouping here is the same for all.
"""
import re

import routes
from project import Project

SPLIT_UNIT_ABOVE = 40  # files; a unit above this splits by directory, so one worker context holds it
IMPORT = re.compile(r"""(?:\bimport\s*(?:[\w*{}\s,$]+?\s*from\s*)?|\bexport\s*[\w*{}\s,$]*?\s*from\s*|"""
                    r"""\b(?:require|import)\s*\(\s*)["']([^"'\n]+)["']""")
CSS_IMPORT = re.compile(r"""@(?:import|use|forward)\s+(?:url\(\s*)?["']([^"']+)["']""")
HTML_REF = re.compile(r"""<(?:link|script)\b[^>]*?\b(?:href|src)\s*=\s*["']([^"'#?]+)""", re.I)


def build(root, files):
    """(framework, units) for the frontend files under root, both relative to it. framework is None when no reader
    knows the project; the units are directories when no route was found."""
    project = Project(root, files)
    reader = routes.reader_for(project)
    found = reader.read(project) if reader else routes.Found()
    return reader and reader.NAME, by_route(project, found) if found.routes else by_directory(files)


def by_route(project, found):
    """One unit per route name, with the files only it reaches, and the shared unit for the rest."""
    entries = {}
    for route in found.routes:
        entries.setdefault(route.name, {}).update(dict.fromkeys(route.pages))
    graph = import_graph(project)
    for f, targets in found.edges.items():
        graph[f] |= targets
    owner = {f: name for name, pages in entries.items() for f in pages}
    reach = {f: set() for f in project.files}
    for name, pages in entries.items():
        todo, seen = list(pages) + [f for f, below in found.layouts.items() if name in below], set()
        while todo:
            f = todo.pop()
            if f not in seen:
                seen.add(f)
                reach[f].add(name)
                todo += graph[f]
    members = {name: list(pages) for name, pages in entries.items()}
    shared, unreached = [], set()
    for f in project.files:
        if f in owner:
            continue
        if len(reach[f]) == 1:
            members[next(iter(reach[f]))].append(f)
        else:
            shared.append(f)
            if not reach[f]:
                unreached.add(f)
    units = [{"unit": name, "kind": "route", "entries": sorted(entries[name]), "files": sorted(members[name])}
             for name in sorted(members)]
    groups = {"shared": shared} if len(shared) <= SPLIT_UNIT_ABOVE else \
        {"shared:" + k: v for k, v in split_by_directory(shared).items()}
    return units + [{"unit": name, "kind": "shared", "entries": [], "files": sorted(groups[name]),
                     "unreached": sorted(unreached.intersection(groups[name]))} for name in sorted(groups) if groups[name]]


def by_directory(files):
    base = "src/" if files and all(f.startswith("src/") for f in files) else ""
    return [{"unit": name, "kind": "directory", "entries": [], "files": sorted(members)}
            for name, members in sorted(split_by_directory(files, base).items())]


def import_graph(project):
    """{file: the files it imports}, by any import a script, a style or a page writes."""
    graph = {}
    for f in project.files:
        text = project.read(f)
        specs = [m.group(1) for pattern in (IMPORT, CSS_IMPORT, HTML_REF) for m in pattern.finditer(text)]
        graph[f] = {t for t in (project.resolve(s, f) for s in specs) if t and t != f}
    return graph


def split_by_directory(files, prefix=""):
    """Group files by their next directory below prefix; groups above SPLIT_UNIT_ABOVE split again."""
    groups = {}
    for f in files:
        rest = f[len(prefix):].split("/")
        groups.setdefault(prefix + rest[0] if len(rest) > 1 else prefix.rstrip("/") or ".", []).append(f)
    out = {}
    for key, members in groups.items():
        deeper = [f for f in members if "/" in f[len(key) + 1:]] if key != prefix.rstrip("/") and key != "." else []
        if len(members) > SPLIT_UNIT_ABOVE and deeper:
            out.update(split_by_directory(members, key + "/"))
        else:
            out[key] = members
    return out
