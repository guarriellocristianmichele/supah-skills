"""React Router's routes.ts, the table of a framework project: route(), index(), layout(), prefix() and relative(), and
flatRoutes(), which brings in the routes that files declare by their names. Remix's route config is the same. Stdlib only."""
import os
import posixpath
from collections import namedtuple

from inside import below, inside
from jscode import Array, At, Call, Choice, Member, Name, Object, Sources, Spread
from routes import react_router
from routes._code import MAX_ROUTES, Tables
from routes._flat_routes import flat_routes, globs, tree
from routes.react_router_code import NOTHING, passes_on

NAME = "react-router"
PACKAGES = ("@react-router/dev/routes", "@react-router/fs-routes", "@remix-run/route-config", "@remix-run/fs-routes")
ADAPTERS = "@react-router/remix-routes-option-adapter", "@remix-run/routes-option-adapter"  # their tables are not read
HELPERS = "route", "index", "layout", "prefix", "flatRoutes"
EXTS = ".js", ".jsx", ".ts", ".tsx", ".mjs", ".mts"  # of a config and of a table, the first there is wins
HERE = "import.meta.dirname", "__dirname"
MAX_DEPTH = 80  # routes inside one another
MAX_FLATS = 20  # calls to flatRoutes(), each of which goes through a folder

# at: where the route is written. own: its path there, or None. path: a string, None when it has none, or DYNAMIC.
# file: its module, or None. shows: the module draws a page. reason: why the module, or the entry, cannot be read
Node = namedtuple("Node", "at own path index file shows reason children")
DYNAMIC = object()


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


class _Reader:
    def __init__(self, project, app, table, basename):
        self.project, self.app, self.table = project, app, table
        self.base = _join("", basename)
        self.tables = Tables(project)
        self.sources = self.tables.sources
        self.count = 0  # of the routes read
        self.files, self.flats = tree(project.files), 0  # flats: the calls to flatRoutes()

    def read(self):
        table = At(self.table, self.sources.module(self.table).export("default"))
        self.tables.table(self.table)
        nodes = self.nodes(table, ()) if table.node else []
        root = self.project.resolve("./root", self.table)
        self.place(nodes, self.base, [root] if root else [])
        return self.tables.found()

    # --- the table ---

    def nodes(self, at, inside):
        """The routes a value stands for. inside: the values around it, so that a loop ends."""
        value = self.sources.follow(at)
        node = value.node
        if value in inside or len(inside) > MAX_DEPTH or self.count >= MAX_ROUTES:
            return [self.unknown(at)] if self.count <= MAX_ROUTES else []
        inside, made = (*inside, value), self.sources.called(at)
        if made and value.node is not made[0].node:  # a route that a function makes is written where that is called
            return [n._replace(own=made[0]) for n in self.nodes(value._replace(call=None), (*inside[:-1], made[0]))]
        if isinstance(node, Choice):
            return [n for option in node.options for n in self.nodes(At(value.path, option), inside)]
        items = self.sources.items(value)
        if items != [value]:
            return [n for item in items for n in self.nodes(item, inside)]
        if isinstance(node, Object):  # an entry written out
            path, file, index, children = (self.sources.member(value, k) for k in ("path", "file", "index", "children"))
            return [self.route(value, path, file, index, children, self.app, inside)]
        if isinstance(node, Call) and not any(isinstance(arg, Spread) for arg in node.args):
            found = self.helped(value, inside)
            if found is not None:
                return found
        if isinstance(node, Name) and node.name in NOTHING:
            return []
        return [self.unknown(at)]

    def helped(self, at, inside):
        """The routes that a call to one of the helpers makes, or None for another call."""
        name, folder = self.helper(at)
        args = [At(at.path, arg) for arg in at.node.args] + [None] * 4
        if name == "prefix":
            return self.prefixed(args[0] and self.sources.string(args[0]), self.nodes(args[1], inside) if args[1] else [])
        if name == "flatRoutes":
            return self.flat(at, args[0])
        if name == "index":
            return [self.route(at, None, args[0], True, None, folder, inside)]
        if name in ("route", "layout"):
            path, args = (args[0], args[1:]) if name == "route" else (None, args)
            file, options, children = args[:3]
            if not children and options and not isinstance(self.sources.follow(options).node, Object):
                options, children = None, options
            index = options and self.sources.member(options, "index")
            return [self.route(at, path, file, index, children, folder, inside)]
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
                self.count += 1
                yield Node(at, None, f.path, f.index, f.file, not f.taken and self.draws(f.file), None, list(nodes(f.children)))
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

    def unknown(self, at):
        """A part of a table that cannot be read: a route whose path is not known."""
        self.tables.table(at.path)
        self.count += 1
        return Node(at, None, DYNAMIC, False, None, False, "dynamic path", [])

    def route(self, at, own, file, index, children, folder, inside):
        self.tables.table(at.path)
        self.count += 1
        path = self.sources.follow(own).node if own else None
        if path is None or isinstance(path, Name) and path.name in NOTHING:
            own = path = None
        else:
            path = self.sources.string(own)
            path = DYNAMIC if path is None else path
        index = index is True or bool(index) and getattr(index.node, "name", None) == "true"
        return Node(at, own, path, index, *self.module(file, folder),
                    self.nodes(children, inside) if children else [])

    def module(self, at, folder):
        """(file, shows, reason) of a route's module."""
        written = at and self.sources.string(at)
        if written is None or folder is None:
            return None, False, "dynamic page"
        written = written.replace("\\", "/")
        importer = posixpath.join(folder, "routes.ts")  # as if a script in that folder imported it
        file = None if written.startswith("/") else self.project.resolve("./" + written, importer)
        return (file, self.draws(file), None) if file else (None, False, "page not found")

    def draws(self, file):
        """True for a module with a page to show: one with no default export only answers with data, and one that only
        redirects or passes on to the routes below it is no page either."""
        module = self.sources.module(file) if "default" in self.project.read(file) else None
        page = module and module.export("default")
        return bool(page) and not passes_on(self.sources, self.sources.follow(At(file, page)))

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
        under = self.place(node.children, name, [*layouts, node.file] if node.file else layouts)
        if node.path is None and not node.index:  # without an address of its own it is a layout
            return under
        if name is None:
            if node.shows or node.reason:
                self.tables.miss(node.own or node.at, "dynamic path")
            return under
        if name not in under:
            if node.shows:
                self.tables.route([name], [node.file], node.own or node.at, layouts, index)
            elif node.reason:
                self.tables.miss(node.own or node.at, node.reason, name)
        return under | {name}
