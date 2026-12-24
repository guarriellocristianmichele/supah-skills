"""Angular: the tables given to provideRouter and RouterModule.forRoot, the ones their routes load, from a route file or a
module, and those of the modules an app imports. Stdlib only."""
import re
from collections import namedtuple

from frontend import split_ext
from jscode import EXTS, Array, At, Choice, Function, Missing, Object, Spread
from routes._angular_classes import CORE, ROUTER, Classes
from routes._code import Tables

NAME = "angular"
IMPORTED = re.compile(r"""\bfrom\s*["']%s["']""" % ROUTER)
# what the children of a route are drawn in. base: the route's full path, or None when it cannot be told. layouts: the
# files of the components around them. path: the path as written, to name a child at the same address when base is None
Above = namedtuple("Above", "base layouts path")
TOP = Above("/", [], None)
UNKNOWN = Above(None, [], None)  # around a table that nothing read mounts
MAX_NESTED = 40  # routes in one another


def uses(project):
    """An app of a monorepo has no Angular in a package.json of its own, so what its files import counts too."""
    return not project.packages.isdisjoint((CORE, ROUTER)) or any(
        IMPORTED.search(project.read(f)) for f in project.files if split_ext(f)[1] in EXTS)


def read(project):
    return _Reader(project).read()


def _join(base, path):
    return base.rstrip("/") + "/" + path.lstrip("/") if path else base


class _Reader:
    def __init__(self, project):
        self.project, self.tables = project, Tables(project)
        self.sources = self.tables.sources
        self.classes = Classes(project, self.sources)
        self.seen = set()  # the records and the tables read, as (file, start)

    def read(self):
        files = [(f, self.sources.module(f)) for f in self.tables.scripts(ROUTER)]
        for f, module in files:
            for call in module.uses("provideRouter", ROUTER):
                self.tables.table(f)
                if call.args:
                    self.routes(At(f, call.args[0]), TOP)
        roots = [t for f, module in files for call in module.calls("forRoot") if (t := self.classes.router_call(At(f, call)))]
        for table in [t for module in self.eager(roots) for t in self.classes.tables(module)] + roots:
            self.unseen(table, TOP)
        # a table that nothing read mounts has no address that can be told
        for f, module in files:
            for call in module.calls("forChild"):
                table = self.classes.router_call(At(f, call))
                if table:
                    self.unseen(table, UNKNOWN)
            for node in module.of_type("Routes") + module.of_type("Route"):
                for record in self.sources.items(At(f, node)):
                    if isinstance(record.node, Object):
                        self.unseen(record, UNKNOWN, alone=True)
        found = self.tables.found()
        return found._replace(edges=self.classes.edges(), tables={**found.tables, **self.modules(found.tables)})

    def eager(self, roots):
        """The modules an app starts with: those it bootstraps, those that bring a root table, and those given to
        importProvidersFrom."""
        scripts, roots = set(self.tables.scripts(CORE)), {(t.path, t.node.start) for t in roots}
        modules = [m for m in self.classes.all("NgModule") if m.key[0] in scripts]
        found = [m for m in modules if self.classes.option(m, "bootstrap")]
        found += [m for m in modules if not roots.isdisjoint((t.path, t.node.start) for t in self.classes.tables(m))]
        for f in self.tables.scripts("importProvidersFrom"):
            for call in self.sources.module(f).uses("importProvidersFrom", CORE):
                for _, value in (part for arg in call.args for part in self.classes.parts(At(f, arg))):
                    declared = self.classes.declared(value)
                    found += [declared] if declared and declared.kind == "NgModule" else []
        return found

    def modules(self, tables):
        """{file: the files it reaches} of each file that declares a module, without the components it lists."""
        found = {}
        for module in self.classes.all("NgModule"):
            f, listed = module.key[0], set()
            for key in ("declarations", "imports", "exports", "bootstrap"):
                for item, value in self.classes.parts(self.classes.option(module, key)):
                    declared = self.classes.declared(value)
                    if declared and declared.kind != "NgModule":
                        self.sources.crossed = set()
                        self.sources.follow(item)
                        listed |= {to for importer, to in self.sources.crossed if importer == f}
            if f not in found:
                found[f] = tables[f] if f in tables else {
                    self.project.resolve(spec, f) for spec in self.sources.module(f).imports()} - {None, f}
            found[f] = found[f] - listed
        return found

    def unseen(self, at, above, alone=False):
        """Read a table, or one route when alone, unless it was read already."""
        key = at.path, at.node.start
        if key not in self.seen:
            self.seen.add(key)
            self.tables.table(at.path)
            self.record(at, above, ()) if alone else self.routes(at, above)

    def routes(self, at, above, inside=()):
        """Read a table: the addresses its routes answer at."""
        self.seen.add((at.path, at.node.start))
        first, answers, beside = len(self.tables.routes), set(), []
        for item in self.sources.items(at):
            outlet = self.known(item, "outlet") if isinstance(item.node, Object) else None
            path = self.known(item, "path") if outlet and self.sources.string(outlet) != "primary" else None
            if path and self.sources.string(path) == "":
                beside.append(item)
            else:
                answers |= self.record(item, above, inside)
        for item in beside:
            self.beside(item, above, first)
        return answers

    def beside(self, at, above, first):
        """A route of a named outlet with no path of its own shows next to its siblings: a view of the page at the same
        address, or a layout around them all when no page is there. first: the place of the first sibling."""
        self.seen.add((at.path, at.node.start))
        files, _ = self.tables.listed(self.pages, at)
        siblings = range(first, len(self.tables.routes))
        same = [i for i in siblings if self.tables.routes[i].name == above.base]
        for i in same:
            route = self.tables.routes[i]
            self.tables.routes[i] = route._replace(pages=list(dict.fromkeys([*route.pages, *files])))
        for f in files if siblings and not same else ():
            self.tables.layouts.setdefault(f, set()).update(self.tables.routes[i].name for i in siblings)

    def record(self, at, above, inside):
        """Read a route and those below it: the addresses they answer at, a redirect's too. None stands for the parent's
        own address when that cannot be told. inside: the routes around it, so that a loop ends."""
        if not isinstance(at.node, Object) or (at.path, at.node.start) in inside or len(inside) > MAX_NESTED:
            self.tables.miss(at, "dynamic path")
            return set()
        self.tables.table(at.path)
        self.seen.add((at.path, at.node.start))
        own, outlet = self.known(at, "path"), self.known(at, "outlet")
        path = self.sources.string(own) if own else None
        aside = outlet and self.sources.string(outlet) != "primary"
        if aside and path is not None:
            name = self.sources.string(outlet)
            path = name and "(%s:%s)" % (name, path)
        name = None if path is None or above.base is None else _join(above.base, path)
        own = own or self.known(at, "matcher") or at
        if path == "" and name is None:
            own = above.path or at
        answer = {name} if name or path == "" else set()
        if self.known(at, "redirectTo"):
            return answer
        pages, reasons = self.tables.listed(self.pages, at)
        index = len(self.tables.routes)
        inner = Above(None if aside else name, above.layouts + pages, own)
        below = self.children(at, own, name, inner, (*inside, (at.path, at.node.start)))
        if below is not None:
            if path == "":  # a group or a layout, with no address of its own
                return below
            if name in below:
                return below - {None} | answer
        if name and pages:
            self.tables.route([name], pages, own, above.layouts, index)
        elif pages or reasons:
            for reason in reasons if name else ["dynamic path"]:
                self.tables.miss(own, reason, name)
        return (below or set()) - {None} | answer

    def children(self, at, own, name, inner, inside):
        """The addresses the routes below this one answer at, or None when it has none below it."""
        children, load = self.known(at, "children"), self.known(at, "loadChildren")
        if children:
            return self.routes(children, inner, inside) if self.sources.items(children) else None
        if not load:
            return None
        below, tables = set(), [t for option in self.sources.options(load) for found in self.given(option) or [option]
                                for t in self.loaded(found)]
        for table in tables:
            if table:
                below |= self.routes(table, inner, inside)
            else:  # a child may sit at this route's own address
                self.tables.miss(own, "handler not found", name)
                below.add(name)
        return below

    def loaded(self, at):
        """The tables that loadChildren leads to, from a route file or a module; None for one that cannot be read."""
        module = self.classes.declared(at)
        if module:
            return self.classes.tables(module) or [None]
        return [at if isinstance(at.node, (Array, Choice)) or self.sources.items(at) != [at] else None]

    def given(self, at):
        """What a loader leads to: `() => import("./a")`, `() => import("./a").then((m) => m.A)`, `() => A`."""
        found = self.sources.loaded(at)
        if not found and isinstance(at.node, Function):
            value = self.sources.module(at.path).returned(at.node)
            found = self.sources.options(At(at.path, value)) if value else []
        return found

    def known(self, at, key):
        """A route's value, or None when it has none or something spread into the route may set it."""
        value = self.sources.member(at, key)
        return None if value and isinstance(value.node, Spread) else value

    def pages(self, at):
        """(the files of the components a route shows, why others cannot be read)."""
        shown = [(key, value) for key in ("component", "loadComponent") if (value := self.sources.member(at, key))]
        shown = [s for s in shown if not isinstance(s[1].node, Spread)] or shown[:1]
        files, reasons = [], []
        for key, value in shown:
            for option in self.sources.options(value):
                for found in key == "loadComponent" and self.given(option) or [option]:
                    file, reason = self.page(found)
                    files += [file] if file and file not in files else []
                    reasons += [reason] if reason and reason not in reasons else []
        return files, reasons

    def page(self, at):
        """(file, None) of a component, (None, why) for one that cannot be read, (None, None) for the router's own."""
        declared = self.classes.declared(at)
        if declared and declared.kind == "Component":
            return at.path, None
        if isinstance(at.node, Missing) and at.node.source:
            return None, None if at.node.source == ROUTER else "page not found"
        return None, "dynamic page"
