"""React Router's routes written in code: the objects given to createBrowserRouter and its siblings and to useRoutes, and
<Route> elements. Stdlib only.

The tables are read into Nodes first and placed after: what a <Routes> answers at depends on the route that renders it."""
import re
from collections import Counter, namedtuple

from jscode import (EXTS, Array, At, Call, Choice, Concat, Element, Function, Given, Member, Missing, Name, Object, Other, Spread,
                    String)
from frontend import split_ext
from routes import react_router
from routes._code import MAX_ROUTES, Tables

NAME = "react-router"
PACKAGES = "react-router", "react-router-dom", "react-router/dom"
ROUTERS = "createBrowserRouter", "createHashRouter", "createMemoryRouter"
FROM_ELEMENTS = "createRoutesFromElements", "createRoutesFromChildren"
HOSTS = "BrowserRouter", "HashRouter", "MemoryRouter", "StaticRouter", "Router"  # what a <Routes> needs around it
HOST_WORDS = *HOSTS[:-1], "<Router ", "<Router>", "<Router\n"  # and not every RouterProvider
LOADED = "Component", "element", "default"  # what a lazy route's module gives; `default` once a function converts it
# where a guard is given its page, in any case: <Guard element={<Page />} />, <Guard Component={Page} />
PAGE_PROPS = "element", "component", "children", "render", "page"
# a prop, or an option of a helper, that holds something beside the page. What any other holds may be the page
ASIDE = re.compile(r"fallback|loading|skeleton|spinner|placeholder|error|empty|icon|logo|image|avatar|header|footer|title|side|nav"
                   r"|menu|bar|crumb|layout|wrapper|action|button|tab|banner|dialog|modal|left|right|top|bottom|extra|^on[A-Z]|^as$", re.I)
TEXT_TAGS = "p", "h1", "h2", "h3", "h4", "h5", "h6", "span", "a", "b", "strong", "em", "small", "label", "button", "title"
BESIDE = "errorElement", "ErrorBoundary", "hydrateFallbackElement", "HydrateFallback"
NOTHING = "null", "undefined", "false", "true"
MAX_DEPTH = 80  # routes inside one another, and elements around a page
MAX_TABLES = 20, 2000  # tables that render one another, and the places all of them have

# at: where the route is written. own: its path there, or None. path: a string, None when it has none, or DYNAMIC
Node = namedtuple("Node", "at own path index shown children")
DYNAMIC = object()
# pages: the files of the innermost components. around: the other files on screen. reasons: why a page cannot be read.
# empty: there is an outlet or a redirect, which is no page
Shown = namedtuple("Shown", "pages around reasons empty", defaults=((), (), (), False))
UNKNOWN = Shown(reasons=("dynamic page",))
Table = namedtuple("Table", "file nodes base")  # base: what a data router puts before its routes; None for a <Routes>


def uses(project):
    """A project with routes in app/routes/ keeps the convention of its files."""
    return react_router.uses(project) and not react_router.read(project).routes


def read(project):
    return _Reader(project).read()


def _join(base, path):
    return re.sub("//+", "/", base + "/" + path).rstrip("/") or "/"


def _name(node, root, base):
    """The full path of a route in a table that starts at root, or None. base: its parent's."""
    if node.path is DYNAMIC or (root if (node.path or "").startswith("/") else base) is None:
        return None
    return _join(root if (node.path or "").startswith("/") else base, node.path or "")


def _own(name):
    """The address a splat route has when nothing follows, and any other route's name."""
    return name[:-2] or "/" if name and name.endswith("/*") else name


def _together(parts):
    """One Shown of several."""
    parts = list(parts)
    pages, around, reasons = (list(dict.fromkeys(f for part in parts for f in part[i])) for i in range(3))
    return Shown(pages, around, reasons, any(part.empty for part in parts))


def is_from(sources, path, node, name):
    return sources.module(path).means(node, name, *PACKAGES)


def passes_on(sources, at):
    """True for a component that only redirects or only shows the routes below it."""
    returned = sources.module(at.path).returned(at.node) if isinstance(at.node, Function) else None
    values = sources.options(At(at.path, returned)) if returned else []
    drawn = [v for v in values if isinstance(v.node, Element)]
    return bool(drawn) and all(any(is_from(sources, v.path, v.node.name, name) for name in ("Navigate", "Outlet"))
                               for v in drawn) and all(v in drawn or getattr(v.node, "name", None) in NOTHING for v in values)


class _Reader:
    def __init__(self, project):
        self.project = project
        self.tables = Tables(project)
        self.sources = self.tables.sources
        self.shows = Counter()  # file -> the routes that show it as their page
        self.found, self.placed = [], set()  # the Tables, and the positions of those with a router or a route around
        self.read_so_far = self.places = 0  # routes, and tables placed
        self.listed, self.bases = set(), []  # the files the routes show, and what comes before each table's routes

    def read(self):
        for f in self.tables.scripts(*ROUTERS, "useRoutes", "Routes", "Switch"):
            module = self.sources.module(f)
            for call in (c for name in ROUTERS for c in module.uses(name, *PACKAGES)):
                self.table(f, call.args[:1], self.basename(f, call.args[1:]))
            for call in module.uses("useRoutes", *PACKAGES):
                self.table(f, call.args[:1])
            for element in module.drawn("Routes", *PACKAGES):
                self.table(f, element.children)
            for element in module.drawn("Switch", *PACKAGES):  # React Router 5, whose tables are not read
                self.tables.miss(At(f, element), "dynamic path")
        self.listed = {f for table in self.found for f in self.files(table.nodes)}
        rendered = any(table.base is None for table in self.found)
        hosts = [(self.basename(f, [element.props]), self.reach([f]))
                 for f in (self.tables.scripts(*HOST_WORDS) if rendered else ())
                 for name in HOSTS for element in self.sources.module(f).drawn(name, *PACKAGES)]
        # with no router in the project, a table that no route shows starts at the root
        alone = None if hosts or any(table.base is not None for table in self.found) else self.reach(self.listed)
        for table in self.found:
            around = [base for base, reach in hosts if table.file in reach]
            around += [""] if alone is not None and table.file not in alone else []
            self.bases.append(table.base if table.base is not None else around[0] if around else None)
        self.place_all([i for i, base in enumerate(self.bases) if base is not None], self.bases, [], ())
        for i, table in enumerate(self.found):
            if i not in self.placed:
                self.place(table.nodes, None, None, [], (i,))
        return self.tables.found()

    # --- the tables ---

    def table(self, f, values, base=None):
        self.tables.table(f)
        self.found.append(Table(f, [n for value in values for n in self.nodes(At(f, value), ())], base))

    def basename(self, f, options):
        """The basename a router is given, or "": one the source does not tell is a matter of where the app is served."""
        value = self.sources.member(At(f, options[0]), "basename") if options else None
        return value and self.sources.string(value) or ""

    def nodes(self, at, inside):
        """The routes a value stands for. inside: the values around it, so that a loop ends."""
        value = self.sources.follow(at)
        node = value.node
        if value in inside or len(inside) > MAX_DEPTH or self.read_so_far >= MAX_ROUTES:
            return [self.unknown(at)] if self.read_so_far <= MAX_ROUTES else []
        inside = (*inside, value)
        if isinstance(node, Choice):
            return [n for option in node.options for n in self.nodes(At(value.path, option), inside)]
        items = self.sources.items(value)
        if items != [value]:
            return [n for item in items for n in self.nodes(item, inside)]
        if isinstance(node, Object):
            children = self.sources.member(value, "children")
            return [self.route(at, value, value, [children] if children else [], inside)]
        if isinstance(node, Element):
            children = [At(value.path, child) for child in node.children]
            if self.is_from(value.path, node.name, "Route"):
                return [self.route(at, value, At(value.path, node.props), children, inside)]
            if node.name is None or getattr(node.name, "name", getattr(node.name, "key", None)) == "Fragment":
                return [n for child in children for n in self.nodes(child, inside)]
        if isinstance(node, Call) and any(self.is_from(value.path, node.callee, name) for name in FROM_ELEMENTS):
            return [n for arg in node.args for n in self.nodes(At(value.path, arg), inside)]
        if isinstance(node, String) or isinstance(node, Name) and node.name in NOTHING:
            return []
        return [self.unknown(at)]

    def is_from(self, path, node, name):
        return is_from(self.sources, path, node, name)

    def unknown(self, at):
        """A part of a table that cannot be read: a route whose path is not known."""
        self.tables.table(at.path)
        self.read_so_far += 1
        return Node(at, None, DYNAMIC, False, UNKNOWN, [])

    def route(self, written, at, props, children, inside):
        """The Node of a route. written: what the table holds, `at` itself or the call that makes it. props: its keys or
        attributes."""
        self.tables.table(at.path)
        self.read_so_far += 1
        own, index = self.sources.member(props, "path"), self.sources.member(props, "index")
        path = self.sources.string(own) if own else None
        shown = self.tables.listed(self.shown, props)
        self.shows.update(shown.pages)
        made = self.sources.called(written)
        return Node(at, made[0] if made else own, DYNAMIC if own and path is None else path,
                    bool(index) and getattr(index.node, "name", None) != "false", shown,
                    [n for child in children for n in self.nodes(child, inside)])

    # --- what a route shows ---

    def shown(self, props):
        """The Shown of a route, from its element, its Component or what it loads."""
        found = []
        for key, read in (("element", self.drawn), ("Component", self.component), ("lazy", self.lazy)):
            value = self.sources.member(props, key)
            if value and isinstance(value.node, Spread):  # something spread into the route may hold its page
                return UNKNOWN
            if value:
                shown = read(value, props.path, ())
                # a page of tags alone has no file to be named by
                found.append(UNKNOWN if key == "element" and not any(shown) and self.has_markup(value) else shown)
        beside = [self.sources.member(props, key) for key in BESIDE]
        return _together(found + [Shown(around=self.reached(value, props.path, ())) for value in beside if value])

    def lazy(self, at, table, inside):
        """A function that loads the route, or an object with one for each key."""
        value = self.sources.follow(at)
        if not isinstance(value.node, Object):
            return self.loaded(value, LOADED, table, inside) or UNKNOWN
        page, around = Shown(), []
        for key, held in self.sources.entries(value):
            read = self.loaded(held, (key, "default"), table, inside)
            if key in ("Component", "element"):
                page = read or UNKNOWN
            elif read:
                around += [*read.pages, *read.around]
        return page._replace(around=[*page.around, *around])

    def loaded(self, at, names, table, inside):
        """The Shown of what an import() in a value leads to, or None when there is none."""
        found = self.sources.loaded(at, names)
        return _together(self.component(value, table, inside) for value in found) if found else None

    def drawn(self, at, table, inside):
        """The Shown of an element: its innermost components are the pages. A function that makes the element is around
        them, as the components are that hold them."""
        made, value = self.sources.called(at), self.sources.follow(at)
        shown = self.element(value, table, inside)
        return self.around(shown, made[1].path, table) if made else shown

    def around(self, shown, file, table):
        """shown with the file of a function that is given the page around it."""
        return shown if file == table or file in shown.pages else shown._replace(around=[*shown.around, file])

    def element(self, value, table, inside):
        node = value.node
        if value in inside or len(inside) > MAX_DEPTH:
            return UNKNOWN
        inside = (*inside, value)
        if isinstance(node, Choice):
            return _together(self.drawn(At(value.path, option), table, inside) for option in node.options)
        if isinstance(node, Call):  # wrap(<Page />)
            return Shown(empty=True) if self.is_from(value.path, node.callee, "useOutlet") else self.made(value, ("default",), table, inside)
        if isinstance(node, Function):  # a child of <Guard>{(user) => <Page user={user} />}</Guard>
            returned = self.sources.module(value.path).returned(node)
            return self.drawn(At(value.path, returned), table, inside) if returned else UNKNOWN
        if not isinstance(node, Element):
            return Shown() if self.is_data(value) else UNKNOWN
        children = [self.drawn(At(value.path, child), table, inside) for child in node.children]
        inner = _together(children)
        if any(child is UNKNOWN for child in children):  # what is not known may be the page, and the others beside it
            inner = Shown(around=[*inner.pages, *inner.around], reasons=UNKNOWN.reasons)
            if isinstance(node.name, String) and node.name.value in TEXT_TAGS:
                inner = inner._replace(reasons=())
        props = {key: held for key, held in self.sources.entries(At(value.path, node.props)) if key}
        given = [key for key in props if key.lower() in PAGE_PROPS and not self.is_data(props[key])]
        held = [key for key in props if key not in given and self.is_drawn(props[key])]
        if not (inner.pages or inner.reasons or inner.empty):
            if len(given) == 1:
                inner = _together([inner, self.given(props[given[0]], table, inside)])
            elif given or any(not ASIDE.search(key) for key in held) and node.name and not isinstance(node.name, String):
                inner = inner._replace(reasons=UNKNOWN.reasons)
            given = given[1:]
        around = [*inner.around, *(f for key in held + given for f in self.reached(props[key], table, inside))]
        if node.name is None or isinstance(node.name, String):
            return inner._replace(around=around)
        name = At(value.path, node.name)
        if inner.pages or inner.reasons or inner.empty:
            return inner._replace(around=[*around, *self.reached(name, table, inside)])
        own = self.component(name, table, inside)
        return own._replace(around=[*around, *own.around])

    def is_element(self, at):
        return any(isinstance(value.node, Element) for value in self.sources.options(at))

    def is_data(self, at):
        """True for a value that shows no component, such as a string."""
        return all(isinstance(node, (String, Concat, Array, Object)) or isinstance(node, Name) and node.name in NOTHING
                   or isinstance(node, Other) and not self.is_class(value)
                   for value in self.sources.options(at) for node in [value.node])

    def is_class(self, at):
        return isinstance(at.node, Other) and self.sources.module(at.path).source(at.node).startswith("class")

    def is_drawn(self, at, depth=0):
        """True for a value that is surely an element or a component: a file, a class, a function that returns an element,
        lazy(), and what another function makes of one."""
        if depth > MAX_DEPTH or self.is_element(at):
            return depth <= MAX_DEPTH
        value = self.sources.follow(at, False)
        node = value.node
        if isinstance(node, Choice):
            return any(self.is_drawn(At(value.path, option), depth + 1) for option in node.options)
        if isinstance(node, Function):
            returned = self.sources.module(value.path).returned(node)
            return bool(returned) and self.is_element(At(value.path, returned))
        call = node.object if isinstance(node, Member) else node
        if isinstance(call, Call):
            return any(self.sources.loaded(arg) or self.is_drawn(arg, depth + 1) for arg in self.arguments(At(value.path, call)))
        return split_ext(value.path)[1] in EXTS if node is None else self.is_class(value)

    def arguments(self, call):
        """The values that a call gives, those in an object apart, without the ones that go beside a page."""
        found = []
        for arg in (At(call.path, arg) for arg in call.node.args):
            entries = self.sources.entries(arg)
            found += [value for key, value in entries if key and not ASIDE.search(key)] if entries else [arg]
        return found

    def given(self, at, table, inside):
        """The Shown of a page that a component or a function is given."""
        return (self.drawn if self.is_element(at) else self.component)(at, table, inside)

    def component(self, at, table, inside):
        """The Shown of a component. One declared in table, the file of its route, has no file of its own to be a page."""
        value = self.sources.follow(at, False)
        node = value.node
        if value in inside or len(inside) > MAX_DEPTH:
            return UNKNOWN
        inside = (*inside, value)
        if node is None:
            return Shown([value.path])
        if isinstance(node, Missing):
            return self.missing(value)
        if isinstance(node, Element):
            return self.drawn(value, table, inside)
        if isinstance(node, Choice):
            return _together(self.component(At(value.path, option), table, inside) for option in node.options)
        call, names = node, ("default",)
        if isinstance(node, Member) and isinstance(node.key, str):  # const { Page } = load(() => import("./pages"))
            call, names = node.object, (node.key,)
        if isinstance(call, Call):
            return self.made(At(value.path, call), names, table, inside)
        if isinstance(node, Name) and node.name in NOTHING:
            return Shown()
        if self.sources.module(value.path).is_parameter(node):
            return UNKNOWN
        if value.path != table:
            return Shown(around=[value.path], empty=True) if passes_on(self.sources, value) else Shown([value.path])
        return self.local(value, table, inside) if isinstance(node, Function) else UNKNOWN

    def made(self, call, names, table, inside):
        """The Shown of what a call gives back, a component or an element: the page is what the call is given, and the
        function is around it. names: the exports of a module it loads."""
        args, helper = self.arguments(call), self.sources.called(call)
        given = [read for arg in args if (read := self.loaded(arg, names, table, inside))]  # lazy(() => import("./Page"))
        if not given and call.path != table and not any(isinstance(arg, Given) for arg in call.node.args):
            # export default memo(Page), in the file of the page
            unknown = any(self.sources.module(call.path).is_parameter(arg) for arg in call.node.args)
            return UNKNOWN if unknown else Shown([call.path])
        given += [self.given(arg, table, inside) for arg in args if not self.sources.loaded(arg, names) and self.is_drawn(arg)]
        if len(given) == 1:
            return self.around(given[0], helper[1].path, table) if helper else given[0]
        value = self.sources.follow(call) if helper else call
        if value == call:
            return UNKNOWN
        shown = (self.component if isinstance(value.node, Call) else self.drawn)(value, table, inside)
        known = {f for read in given for f in read.pages}  # a page and its layout: the page is the one inside the other
        fits = len(shown.pages) == 1 and not shown.reasons and (not given or shown.pages[0] in known)
        return self.around(shown, helper[1].path, table) if fits else UNKNOWN

    def missing(self, at):
        """The Shown of a component that is in no file of the project."""
        source = at.node.source
        if source in PACKAGES:  # Navigate, Outlet
            return Shown(empty=True)
        if source and self.project.resolve(source, at.path):  # a file that exports no such thing: the route shows nothing
            return Shown(empty=True)
        return Shown(reasons=("page not found" if source else "dynamic page",))

    def local(self, at, table, inside):
        """A component declared beside its route is what it draws. With markup of its own it is a layout, when it holds an
        outlet, or a page that has no file."""
        returned = self.sources.module(at.path).returned(at.node)
        if not returned:
            return UNKNOWN
        value = At(at.path, returned)
        inner = self.drawn(value, table, inside)
        if not self.has_markup(value):
            return inner
        return Shown((), [*inner.around, *inner.pages], () if inner.empty else ("dynamic page",), inner.empty)

    def has_markup(self, at, depth=0):
        """True when a tag of the page itself, such as a div, is in a value."""
        return depth < MAX_DEPTH and any(
            isinstance(value.node, Element) and (isinstance(value.node.name, String) or any(
                self.has_markup(At(value.path, child), depth + 1) for child in value.node.children))
            for value in self.sources.options(at))

    def reached(self, at, table, inside):
        """The files that an element or a component beside the page shows."""
        shown = self.given(at, table, inside)
        return [*shown.pages, *shown.around]

    # --- the address of each route ---

    def files(self, nodes):
        """The files that the routes of a table show."""
        return {f for n in nodes for f in [*n.shown.pages, *n.shown.around, *self.files(n.children)]}

    def reach(self, start):
        """The files that start reaches by imports, short of those that a route shows."""
        todo, seen = list(start), set(start)
        while todo:
            new = self.project.imports(todo.pop()) - seen - self.listed
            seen |= new
            todo += new
        return seen

    def place_all(self, tables, bases, layouts, inside):
        """Place the tables at these positions, each below its base. One <Routes> beside another often fills a slot, a title
        bar or a row of tabs: when another table has a page at half or more of the addresses it shows something at, what it
        shows is on those pages and is no page. Gives the addresses that the tables answer at."""
        self.placed.update(tables)
        self.places += len(tables)
        addresses = {i: self.addresses(self.found[i].nodes, bases[i], bases[i]) for i in tables}
        shows = {i: {name for node, name in addresses[i] if node.shown.pages or node.shown.reasons} for i in tables}
        pages, given, slots = set(), set(), []  # given: the addresses of the tables that are no slot, redirects included
        for i in sorted(tables, key=lambda i: (self.found[i].base is None, -len(shows[i]))):
            taken = [name for name in shows[i] if name in pages or name.endswith("/*") and _own(name) in given]
            if self.found[i].base is None and 2 * len(taken) >= len(shows[i]) > 0:
                slots.append(i)
            else:
                pages |= shows[i]
                given.update(_own(name) for _, name in addresses[i])
        below = {name for i in tables if i not in slots
                 for name in self.place(self.found[i].nodes, bases[i], bases[i], layouts, (*inside, i))}
        for i in slots:
            for node, name in addresses[i]:
                own, shown = _own(name), node.shown
                if name in shows[i] and below.isdisjoint((name, own)):  # no other table has it: it may be a page after all
                    self.tables.miss(node.own or node.at, "dynamic page", name)
                names = {r.name for r in self.tables.routes if own in (r.name, "/") or r.name.startswith(own + "/")}
                for f in [*shown.pages, *shown.around] if names else ():
                    self.tables.layouts.setdefault(f, set()).update(names)
        return below

    def addresses(self, nodes, root, base):
        """(a route, its address) for each route of a table that has one."""
        found = []
        for node in nodes:
            name = _name(node, root, base)
            if name and (node.path is not None or node.index):
                found.append((node, name))
            found += self.addresses(node.children, root, name)
        return found

    def place(self, nodes, root, base, layouts, inside):
        """Add the routes of nodes below the address base, in a table that starts at root; None is an address not known.
        Gives the addresses they answer at. layouts: the files around them. inside: the tables."""
        return {name for node in nodes for name in self.put(node, root, base, layouts, inside)}

    def put(self, node, root, base, layouts, inside):
        shown, name = node.shown, _name(node, root, base)
        own = _own(name)
        within = [*layouts, *shown.around, *shown.pages]
        index, below = len(self.tables.routes), self.place(node.children, root, name, within, inside)
        rendered = self.rendered(node, inside)
        if rendered:
            below |= self.place_all(rendered, dict.fromkeys(rendered, own), within, inside)
        if node.path is None and not node.index:  # without an address of its own it is a layout
            return below
        if name is None or below.isdisjoint((name, own)):  # a `*` below a route with a path leaves it its own address
            if name and shown.pages:
                pages = sorted(shown.pages, key=self.shows.get)  # a file that other routes show too is beside the page
                self.tables.route([name], pages, node.own or node.at, [*layouts, *shown.around], index)
            reasons = shown.reasons if name else ("dynamic path",) if shown.pages or shown.reasons else ()
            for reason in reasons:
                self.tables.miss(node.own or node.at, reason, name)
        return below | {name} - {None}

    def rendered(self, node, inside):
        """The positions of the tables that the page of a splat route renders."""
        if node.path is not DYNAMIC and not (node.path or "").endswith("*"):
            return []
        if len(inside) > MAX_TABLES[0] or self.places > MAX_TABLES[1] or self.tables.full():
            return []
        reach = self.reach([*node.shown.pages, *node.shown.around])
        return [i for i, table in enumerate(self.found) if table.file in reach and i not in inside and self.bases[i] is None]
