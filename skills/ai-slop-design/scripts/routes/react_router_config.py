"""React Router's routes.ts, the table of a framework project: route(), index(), layout(), prefix() and relative(), and
flatRoutes(), which brings in the routes that files declare by their names. Remix's route config is the same. Stdlib only."""
import os
import posixpath
from collections import namedtuple

from inside import below, inside
from jscode import At, Call, Member, Name, Object, Sources, Spread
from routes import react_router
from routes._flat_routes import flat_routes, globs, tree
from routes._react_tables import DYNAMIC, NOTHING, UNKNOWN, Node, Shown, Walker, passes_on

NAME = "react-router"
PACKAGES = ("@react-router/dev/routes", "@react-router/fs-routes", "@remix-run/route-config", "@remix-run/fs-routes")
ADAPTERS = "@react-router/remix-routes-option-adapter", "@remix-run/routes-option-adapter"  # their tables are not read
HELPERS = "route", "index", "layout", "prefix", "flatRoutes"
EXTS = ".js", ".jsx", ".ts", ".tsx", ".mjs", ".mts"  # of a config and of a table, the first there is wins
HERE = "import.meta.dirname", "__dirname"
MAX_FLATS = 20  # calls to flatRoutes(), each of which goes through a folder


def uses(project):
    return bool(_table(project))


def read(project):
    return _Reader(project, *_table(project)).read()


def _table(project):
    """(the app folder, its routes file, the basename) of a project that has a route config, or None."""
    if not (react_router.uses(project) or "@react-router/dev" in project.packages):
        return None
    config, folder, basename = _script(project, "react-router.config"), "app", ""
    if config:
        sources = Sources(project.read, project.resolve)
        given = At(config, sources.module(config).export("default"))
        folder, basename = (value and sources.string(value) or default for value, default in (
            (sources.member(given, "appDirectory"), "app"), (sources.member(given, "basename"), "")))
    folder = below(folder)
    table = folder and _script(project, posixpath.normpath(posixpath.join(folder, "routes")))
    # a data router's table may have the same name: this one takes its helpers, or its type, from the framework's packages
    known = "@react-router/dev" in project.packages or table and any(p in project.read(table) for p in (*PACKAGES, *ADAPTERS))
    return ("" if folder == "." else folder, table, basename) if table and known else None


def _script(project, stem):
    """The script with this path less its extension, or None."""
    for file in (stem + ext for ext in EXTS):
        place = inside(project.root, file)
        if place and os.path.isfile(place):
            return file
    return None


def _join(base, path):
    return (base.rstrip("/") + "/" + path.strip("/")).rstrip("/") or "/"


class _Reader(Walker):
    def __init__(self, project, app, table, basename):
        super().__init__(project)
        self.app, self.table, self.base = app, table, _join("", basename)
        self.files, self.flats = tree(project.files), 0  # flats: the calls to flatRoutes()

    def read(self):
        table = At(self.table, self.sources.module(self.table).export("default"))
        self.tables.mark(self.table)
        nodes = self.nodes(table) if table.node else []
        root = self.project.resolve("./root", self.table)
        self.place(nodes, self.base, [root] if root else [])
        return self.tables.found()

    # --- the table ---

    def entry(self, value, inside):
        node = value.node
        if isinstance(node, Object):  # an entry written out
            path, file, index, children = (self.sources.member(value, k) for k in ("path", "file", "index", "children"))
            return [self.declared(value, path, file, index, children, self.app, inside)]
        if isinstance(node, Call) and not any(isinstance(arg, Spread) for arg in node.args):
            return self.helped(value, inside)
        return None

    def helped(self, at, inside):
        """The routes that a call to one of the helpers makes, or None for another call."""
        name, folder = self.helper(at)
        args = [At(at.path, arg) for arg in at.node.args] + [None] * 4
        if name == "prefix":
            return self.prefixed(args[0] and self.sources.string(args[0]), self.nodes(args[1], inside) if args[1] else [])
        if name == "flatRoutes":
            return self.flat(at, args[0])
        if name == "index":
            return [self.declared(at, None, args[0], True, None, folder, inside)]
        if name in ("route", "layout"):
            path, args = (args[0], args[1:]) if name == "route" else (None, args)
            file, options, children = args[:3]
            if not children and options and not isinstance(self.sources.follow(options).node, Object):
                options, children = None, options
            index = options and self.sources.member(options, "index")
            return [self.declared(at, path, file, index, children, folder, inside)]
        return None

    def flat(self, at, options):
        """The routes that the names of files declare, or None when the options do not say which files."""
        folder, ignored = "routes", []
        if options:
            root, globs_ = (self.sources.member(options, key) for key in ("rootDirectory", "ignoredRouteFiles"))
            if not isinstance(self.sources.follow(options).node, Object):
                return None
            folder = self.sources.string(root) if root else folder
            ignored = [self.sources.string(glob) for glob in self.sources.items(globs_)] if globs_ else ignored
        folder = below(posixpath.join(self.app, folder.replace("\\", "/"))) if folder else None
        ignored = globs(ignored) if None not in ignored else None
        self.flats += 1
        if folder is None or folder == (self.app or ".") or ignored is None or self.flats > MAX_FLATS:
            return None

        def nodes(flats):
            for f in flats:
                self.tables.count()
                shown = Shown(around=[f.file]) if f.taken else self.drawn(f.file)
                yield Node(at, None, f.path, f.index, shown, list(nodes(f.children)))
        return list(nodes(flat_routes(self.files, self.app, folder, ignored)))

    def helper(self, at):
        """(the helper a call is made to, the folder its files are in) or (None, None). A folder is None when the source
        does not tell it."""
        callee, module = at.node.callee, self.sources.module(at.path)
        for name in HELPERS:
            if module.means(callee, name, *PACKAGES):
                return name, self.app
        made = self.sources.follow(At(at.path, callee))  # const { route } = relative(import.meta.dirname)
        if isinstance(made.node, Member) and made.node.key in HELPERS:
            maker = self.sources.follow(At(made.path, made.node.object))
            if isinstance(maker.node, Call) and self.sources.module(maker.path).means(maker.node.callee, "relative", *PACKAGES):
                return made.node.key, self.relative(maker)
        return None, None

    def relative(self, at):
        """The folder given to relative(): the one the file is in, or a path from the root of the project."""
        folder = At(at.path, at.node.args[0]) if at.node.args else None
        if folder is None:
            return None
        if self.sources.module(at.path).source(folder.node) in HERE:
            return posixpath.dirname(at.path)
        given = self.sources.string(folder)
        return below(given) if given else None

    def declared(self, at, own, file, index, children, folder, inside):
        path = self.sources.follow(own).node if own else None
        if path is None or isinstance(path, Name) and path.name in NOTHING:
            own = path = None
        else:
            path = self.sources.string(own)
            path = DYNAMIC if path is None else path
        index = index is True or bool(index) and getattr(index.node, "name", None) == "true"
        return self.route(at, own, path, index, lambda: self.module(file, folder), [children] if children else [], inside)

    def module(self, at, folder):
        """The Shown of a route's module."""
        written = at and self.sources.string(at)
        if written is None or folder is None:
            return UNKNOWN
        written = written.replace("\\", "/")
        importer = posixpath.join(folder, "routes.ts")  # as if a script in that folder imported it
        file = None if written.startswith("/") else self.project.resolve("./" + written, importer)
        return self.drawn(file) if file else Shown(reasons=["page not found"])

    def drawn(self, file):
        """The Shown of a module. One with no default export only answers with data, and one that only redirects or passes
        on to the routes below it is no page either."""
        module = self.sources.module(file) if "default" in self.project.read(file) else None
        page = module and module.export("default")
        draws = page and not passes_on(self.sources, self.sources.follow(At(file, page)))
        return Shown([file]) if draws else Shown(around=[file])

    def prefixed(self, prefix, nodes):
        """The routes with prefix before their paths. A layout has none, so its children get it."""
        found = []
        for node in nodes:
            if node.index or node.path is not None:
                known = prefix is not None and node.path is not DYNAMIC
                path = DYNAMIC if not known else prefix if not node.path else prefix.rstrip("/") + "/" + node.path.lstrip("/")
                found.append(node._replace(path=path))
            else:
                found.append(node._replace(children=self.prefixed(prefix, node.children)))
        return found

    # --- the address of each route ---

    def place(self, nodes, base, layouts):
        """Add the routes of nodes below the address base, None when that is not known. Gives the addresses they answer at.
        layouts: the files around them."""
        return {name for node in nodes for name in self.put(node, base, layouts)}

    def put(self, node, base, layouts):
        path = node.path or ""
        name = None if path is DYNAMIC or base is None and not path.startswith("/") else \
            _join(self.base if path.startswith("/") else base, path)
        index = len(self.tables.routes)
        under = self.place(node.children, name, [*layouts, *node.shown.around, *node.shown.pages])
        if node.path is None and not node.index:  # without an address of its own it is a layout
            return under
        self.tables.settle([name] if name else [], node.shown.pages, node.shown.reasons, node.own or node.at, layouts, index, under)
        return under | {name} - {None}
