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
    """(framework, units, unread routes) for the frontend files under root, both relative to it. framework is None when no
    reader knows the project; the units are directories when not one route could be read."""
    project = Project(root, files)
    reader = routes.reader_for(project)
    found = reader.read(project) if reader else routes.Found()
    units = by_route(project, found) if found.routes else by_directory(files)
    return reader and reader.NAME, units, [u._asdict() for u in found.unread]


class Surface:
    """The routes that show one page: their names in the order declared, their pages, and the other files they show."""

    def __init__(self):
        self.routes, self.pages, self.views = {}, {}, {}  # dicts for their order

    def add(self, other):
        for mine, its in ((self.routes, other.routes), (self.pages, other.pages), (self.views, other.views)):
            mine.update(its)


def surfaces(routes):
    """The surfaces of routes, in the order declared. Routes with one name or one page are one."""
    found, held = [], {}  # held: a name or a page -> its surface
    for route in routes:
        keys = [("route", route.name), ("page", route.pages[0])]
        same = [s for s in found if s in (held.get(keys[0]), held.get(keys[1]))]
        surface = same[0] if same else Surface()
        for other in same[1:]:  # this route ties two together
            surface.add(other)
            found.remove(other)
            held.update((k, surface) for k, s in held.items() if s is other)
        if not same:
            found.append(surface)
        surface.routes[route.name] = surface.pages[route.pages[0]] = None
        surface.views.update(dict.fromkeys(route.pages[1:]))
        held.update(dict.fromkeys(keys, surface))
    return found


def by_route(project, found):
    """One unit per surface, with the files only it reaches, and the shared unit for the rest."""
    units = surfaces(found.routes)
    graph = {**import_graph(project), **found.tables}
    for f, targets in found.edges.items():
        graph[f] = graph[f] | targets
    owner = {f: s for s in units for f in s.pages}
    reach = {f: [] for f in project.files}
    for s in units:
        todo = [*s.pages, *s.views, *(f for f, below in found.layouts.items() if not below.isdisjoint(s.routes))]
        seen = set()
        while todo:
            f = todo.pop()
            if f not in seen:
                seen.add(f)
                reach[f].append(s)
                todo += graph[f]
    members, shared, unreached = {id(s): list(s.pages) for s in units}, [], set()
    for f in project.files:
        if f in owner:
            continue
        if len(reach[f]) == 1:
            members[id(reach[f][0])].append(f)
        else:
            shared.append(f)
            if not reach[f]:
                unreached.add(f)
    rows = [{"unit": next(iter(s.routes)), "kind": "route", "routes": list(s.routes),
             "entries": sorted({*s.pages, *s.views}.intersection(members[id(s)])), "files": sorted(members[id(s)])}
            for s in units]
    groups = {"shared": shared} if len(shared) <= SPLIT_UNIT_ABOVE else \
        {"shared:" + k: v for k, v in split_by_directory(shared).items()}
    return sorted(rows, key=lambda u: u["unit"]) + [
        {"unit": name, "kind": "shared", "entries": [], "files": sorted(groups[name]),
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
