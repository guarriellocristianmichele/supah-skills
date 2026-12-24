"""Vue Router: the records given to createRouter, inline, in a constant, spread or imported, and those that push and
addRoute add. Stdlib only."""
from collections import namedtuple

from jscode import At, Call, Function, Member, Missing, Name, Object, Other, Spread
from routes._code import Tables

NAME = "vue-router"
PACKAGES = NAME, "@ionic/vue-router"  # Ionic's createRouter takes the same options
# what the children of a record are drawn in. bases: the record's full paths, or None when they cannot be told.
# layouts: the files of the components around them
Above = namedtuple("Above", "bases layouts")
TOP = Above([""], [])
MAX_NESTED = 40  # records in one another
MAX_NAMES = 50  # addresses of one record: every alias above it multiplies them
OUTLET = "RouterView"  # as a record's component it shows the children and nothing else
COMPONENT = "render", "template", "setup"  # what an object that is a component has, one of them at least
MAX_HELPERS = 20  # helpers inside one another


def uses(project):
    return not project.packages.isdisjoint(PACKAGES)


def read(project):
    return _Reader(project).read()


def _join(base, path):
    """The full path of a child's: one that starts with a slash is full already."""
    if path.startswith("/"):
        return path
    return base.rstrip("/") + "/" + path if path else base or "/"


class _Reader:
    def __init__(self, project):
        self.project, self.tables = project, Tables(project)
        self.sources = self.tables.sources
        self.named = {}  # a record's name -> the Above of its children, for addRoute(name, record)

    def read(self):
        files = [(f, self.sources.module(f)) for f in self.tables.scripts("createRouter", "addRoute")]
        for f, module in files:
            for call in module.uses("createRouter", *PACKAGES):
                self.table(f, call)
        for f, module in files:
            for call in module.calls("addRoute"):
                self.added(f, call)
        for f in self.tables.scripts(NAME):
            self.unlike(f)
        return self.tables.found()

    def table(self, f, call):
        self.tables.table(f)
        if not call.args:
            return
        options = At(f, call.args[0])
        routes = self.sources.member(options, "routes")
        if routes:
            self.records(routes, TOP)
        elif not isinstance(self.sources.follow(options).node, Object):
            self.tables.miss(options, "dynamic path")

    def unlike(self, f):
        """`new VueRouter({ routes })` of Vue Router 3, whose table is not read: one unread route in its place."""
        module = self.sources.module(f) if "new " in self.project.read(f) else None
        for call in module.uses("default", NAME) if module else ():
            if module.source(call.callee) != "default":  # the word itself, in `export default (…)`
                routes = self.sources.member(At(f, call.args[0]), "routes") if call.args else None
                self.tables.miss(routes or At(f, call), "dynamic path")

    def added(self, f, call):
        """router.addRoute(record), or router.addRoute(the parent's name, record)."""
        if not call.args or not isinstance(call.callee, Member) or getattr(call.callee.object, "name", None) == "this" \
                or isinstance(self.sources.follow(At(f, call.callee)).node, Function):  # a method of the project's own
            return
        above = TOP
        if len(call.args) > 1:
            above = self.named.get(self.sources.string(At(f, call.args[0])), Above(None, []))
        for record in self.sources.options(At(f, call.args[-1])):
            self.record(record, above, ())

    def records(self, at, above, inside=()):
        """Read an array of records: the addresses they answer at."""
        return {name for item in self.sources.items(at) for name in self.record(item, above, inside)}

    def record(self, at, above, inside):
        """Read a record and its children: the addresses they answer at, those that redirect too. "" stands for the
        parent's own address when that cannot be told. inside: the records around it, so that a loop ends."""
        if not isinstance(at.node, Object) or at in inside or len(inside) > MAX_NESTED or self.tables.full():
            self.tables.miss(at, "dynamic path")
            return set()
        self.tables.table(at.path)
        own, children, redirect = (self.known(at, key) for key in ("path", "children", "redirect"))
        written = at.call or own or at  # one that a function makes is written where that is called
        path = self.sources.string(own) if own else None
        paths, bases = [] if path is None else [path, *self.aliases(at)], above.bases or [""]
        if len(paths) * len(bases) > MAX_NAMES:
            self.tables.miss(written, "dynamic path")
            paths, bases = [path], bases[:MAX_NAMES]
        names = list(dict.fromkeys(_join(base, p) for p in paths for base in bases if above.bases or p.startswith("/")))
        pages, reasons, helpers = self.tables.listed(self.pages, at)
        around = [p for p in pages if p != at.path]  # a component written in the table only shows the children
        layouts = above.layouts + helpers
        inner = Above(names or None, layouts + around)
        name = self.known(at, "name")
        if name and self.sources.string(name):
            self.named[self.sources.string(name)] = inner
        index, below = len(self.tables.routes), set()
        if children:
            pages, below = around, self.records(children, inner, (*inside, at))
        answers = set(names) or {""} & {path}
        if not redirect and not (names[0] if names else "") in below:
            if names and pages:
                self.tables.route(names, pages, own, layouts, index)
            elif pages or reasons:
                reasons = reasons if names else ["dynamic path"]
            for reason in reasons:
                self.tables.miss(written, reason, names[0] if names else None)
        return answers | below - {""}

    def known(self, at, key):
        """A record's value, or None when it has none or something spread into the record may set it."""
        value = self.sources.member(at, key)
        return None if value and isinstance(value.node, Spread) else value

    def aliases(self, at):
        """The aliases of a record as written, one or an array of them. One that cannot be read is an unread route."""
        found = []
        alias = self.known(at, "alias")
        for value in self.sources.items(alias) if alias else ():
            text = self.sources.string(value)
            if text is None:
                self.tables.miss(value, "dynamic path")
            else:
                found.append(text)
        return found

    def pages(self, record):
        """(the page files of a record, the one of the default view first; why others cannot be read; the files of the
        functions that a page is given to)."""
        page, views = self.sources.member(record, "component"), self.sources.member(record, "components")
        shown = [page] if page else []
        if views and not page:
            entries = self.sources.entries(views) or [(None, views)]
            shown = [value for _, value in sorted(entries, key=lambda e: e[0] != "default")]
        files, reasons, helpers = [], [], []
        for value in shown:
            for option in self.sources.options(value):
                for file, reason in self.shown(option, value.path, helpers):
                    files += [file] if file and file not in files else []
                    reasons += [reason] if reason and reason not in reasons else []
        return files, reasons, helpers

    def shown(self, option, table, helpers, depth=0):
        """(file, None) of each component that a value shows, (None, why) for one that cannot be read. table: the file of
        the record. helpers: a list for the files of the functions that a page is given to."""
        node, call = option.node, option.call or (option if isinstance(option.node, Call) else None)
        loaded = [self.file(at) for at in self.sources.loaded(option)]
        if not call or depth > MAX_HELPERS:
            return loaded or [self.component(option, table)]
        given = [part for arg in call.node.args for part in self.given(At(call.path, arg), table, helpers, depth)]
        if option.call:
            helper = self.sources.called(call)[1].path
            helpers += [helper] if helper != table and helper not in helpers else []
        if len({file for file, _ in given if file}) > 1:  # a page and its layout, and which is which is not told
            return [(None, "dynamic page")]
        if given or loaded:
            return given or loaded
        if call.path != table or not option.call and getattr(node.callee, "name", None) == "defineComponent":
            return [(call.path, None)]
        return [(None, "dynamic page")]

    def given(self, at, table, helpers, depth):
        """What shown() says of an argument that is a component or loads one: `defineAsyncComponent({ loader })` too."""
        found = []
        for option in self.sources.options(self.sources.member(at, "loader") or at):
            node = option.node
            if node is None or self.sources.loaded(option) or option.call or isinstance(node, Call) or \
                    isinstance(node, Object) and any(self.sources.member(option, key) for key in COMPONENT):
                found += [part for part in self.shown(option, table, helpers, depth + 1)
                          if part[0] or part[1] != "dynamic page" or self.sources.loaded(option)]
        return found

    def file(self, at):
        """What shown() says of what an import() leads to."""
        if not isinstance(at.node, Missing):
            return at.path, None
        return None, "page not found" if at.node.source else "dynamic page"

    def component(self, at, table):
        """What shown() says of a component that no function makes."""
        node = at.node
        if isinstance(node, Missing) and node.source:
            return None, None if node.source in PACKAGES else "page not found"
        if isinstance(node, Name) and node.name == OUTLET:
            return None, None
        if node is None or isinstance(node, Object) or isinstance(node, (Function, Other)) and at.path != table:
            return at.path, None
        return None, "dynamic page"
