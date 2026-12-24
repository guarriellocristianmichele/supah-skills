"""The routes a Laravel application declares in its route files. Stdlib only.

read() goes through the files that Laravel loads, in its order: the bootstrap file, the service providers, then the
files of routes/ that none of them names. Each registration of a route that answers GET gives a Declared, whatever its
handler does; what a handler shows is a question for handlers.py and views.py.
"""
import re
from collections import namedtuple

from laravel import handlers
from laravel.app import DEEPEST, Scope
from laravel.handlers import argument
from laravel.php import Expr
from laravel.words import singular

# path: in full, with a leading slash and Laravel's own parameters; None when the source does not tell. written: the
# route as the file has it. verb: the method of the router that declares it, in lower case. handler: Method, Closure
# or Shows; None when it cannot be told. domain: the host it answers on, or None.
Declared = namedtuple("Declared", "path written verb handler domain file line")
# The method of a class. classes: the full names it can have, the first that exists is it.
Method = namedtuple("Method", "classes name")
Closure = namedtuple("Closure", "body")  # a handlers.Body
Shows = namedtuple("Shows", "view scope")  # the Expr that names what a verb of SHOWS shows
LEADS_AWAY = "redirect"  # the handler of Route::redirect, which takes its path from a page declared before it

# What the groups around a route give it. prefix: None when it cannot be told. controller: the names of a class.
Group = namedtuple("Group", "prefix namespace controller domain", defaults=("", None, None, None))

FACADES = ("Route", "Illuminate\\Support\\Facades\\Route", "Volt", "Livewire\\Volt\\Volt")
NOT_READ = ("api", "console", "channels")  # route files that hold no page
GROUP_ATTRIBUTES = ("prefix", "namespace", "controller", "domain")
REDIRECTS = ("redirect", "permanentredirect")
# the verbs that name what they show: a view, a page of Inertia, a component of Livewire, one of Volt -> its parameter
SHOWS = {"view": "view", "inertia": "component", "livewire": "component", "route": "componentName"}
READING = ("get", "any", "match", "fallback", *SHOWS, *REDIRECTS)
RESOURCES = {"resource": False, "apiresource": True, "singleton": False, "apisingleton": True}
SEVERAL = {"resources": "resource", "apiresources": "apiresource", "singletons": "singleton",
           "apisingletons": "apisingleton", "softdeletableresources": "resource"}
FIELD = re.compile(r"\{(\w+):\w+(\??)\}")
PANEL = "Filament\\PanelProvider"  # its panel() is read by filament.py
MOST_ENTERED = 5000  # groups and files, one inside a file that is loaded twice counted twice
LOADS = ("require", "require_once", "include", "include_once")
# the parameters of withRouting that hold route files, by place; `web` holds pages
BOOTSTRAP = {"web": 1, "api": 2, "commands": 3, "channels": 4}


def read(app):
    """[Declared] of an App, in the order of registration."""
    return _Reader(app).read()


def within(app, scope, routes, prefix, domain):
    """[Declared] of the routes that a closure or a file registers, read in scope, in a group with this prefix."""
    reader = _Reader(app)
    reader.group(_Place(scope, Group(prefix, domain=domain), ()), {}, [routes])
    return [route for _, route in reader.found]


def names(routes):
    """{(domain, path): name} of the routes with a path. The domain stands in front of a path that another domain
    answers too."""
    domains = {}
    for route in routes:
        if route.path is not None:
            domains.setdefault(route.path, set()).add(route.domain)
    return {(domain, path): (domain or "") + path if len(answer) > 1 else path
            for path, answer in domains.items() for domain in answer}


class _Reader:
    def __init__(self, app):
        self.app = app
        self.verbs, self.parameters = {"create": "create", "edit": "edit"}, {}
        self.found = []  # [(the file of routes/ it was read from without being loaded or None, Declared)]
        self.loaded, self.open, self.alone = set(), [], None
        self.entered = self.depth = 0

    def read(self):
        starts = [s for s in [self.app.source("bootstrap/app.php")] if s] + providers(self.app)
        for source in starts:
            cls = next(iter(source.classes.values()), None)
            panel = cls and self.app.base(cls) == PANEL and cls.methods.get("panel")
            start, end = (panel.body.start, panel.body.end) if panel and panel.body else (0, 0)
            place = _Place(Scope(self.app, source, cls=cls), Group(), ())
            self.walk(place, 0, start)
            self.walk(place, end, len(source.tokens))
        files = [f for f in self.app.files("routes", ".php") if not _holds_no_page(f)]
        for file in sorted(files, key=lambda f: (f != "routes/web.php", f)):
            if file not in self.loaded:
                self.alone = file
                self.load(file, Group())
                self.loaded.discard(file)
        self.alone = None
        last = {}
        for alone, route in self.found:  # a file that another loads later was not on its own
            if alone not in self.loaded:
                key = (route.file, route.line, route.written) if route.path is None else (route.domain, route.path)
                last[key] = route
        return list(last.values())

    def load(self, file, group):
        if file in self.open or _holds_no_page(file):
            return
        source = self.app.source(file)
        self.loaded.add(file)
        if source:
            self.open.append(file)
            self.walk(_Place(Scope(self.app, source), group, ("$router",)), 0, len(source.tokens))
            self.open.pop()

    def walk(self, place, i, end):
        """Read the statements between two tokens of the place's file, a whole file or a group."""
        self.entered += 1
        if self.entered > MOST_ENTERED or self.depth > DEEPEST:
            return
        self.depth += 1
        self.statements(place, i, end)
        self.depth -= 1

    def statements(self, place, i, end):
        source = place.scope.source
        end = min(end, len(source.tokens))
        while i < end:
            token, after = source.tokens[i], source.text(i + 1)
            word = token.text.lower()
            if token.kind == "name" and after == "::" and source.resolve(token.text) in FACADES or \
                    token.kind == "var" and after == "->" and token.text in place.routers:
                chain, i = chain_of(source, i + 1)
                self.statement(place, chain)
                continue
            if after == "=" and source.is_closure(i + 2):  # read where a group takes the variable
                i = source.expression(i + 2, end).end
                continue
            if token.kind == "name" and word in LOADS:
                self.load_path(place, source.expression(i + 1, end))
            elif token.kind == "name" and after == "(":
                given = source.arguments(i + 1)
                if word == "loadroutesfrom" and given:
                    self.load_path(place, given[0])
                elif word == "withrouting":
                    self.bootstrap(place, given)
            i += 1

    def load_path(self, place, expr, group=None):
        path = place.scope.path(expr)
        if path and self.app.has(path):
            self.load(path, group or place.group)

    def bootstrap(self, place, given):
        for name, position in BOOTSTRAP.items():
            expr = argument(given, position, name)
            for _, file in place.scope.items(expr) or [(None, expr)] if expr else ():
                if name == "web":
                    self.load_path(place, file)
                else:
                    self.loaded.add(place.scope.path(file))

    def statement(self, place, chain):
        """Read `Route::a(…)->b(…)`: what comes before a group or a route is around it, what comes after
        changes it."""
        given = {}
        for n, (index, name, arguments) in enumerate(chain):
            if name in GROUP_ATTRIBUTES:
                given[name] = arguments[0] if arguments else None
            elif name == "group":
                return self.group(place, given, arguments)
            elif name in READING:
                return self.route(place, given, index, name, arguments, chain[n + 1:])
            elif name in RESOURCES or name in SEVERAL:
                return self.resources(place, index, name, arguments, chain[n + 1:])
            elif name == "resourceverbs" and arguments:
                self.verbs.update(place.strings_by_key(arguments[0]))
            elif name == "resourceparameters" and arguments:
                self.parameters.update(place.strings_by_key(arguments[0]))
        return None

    def group(self, place, given, arguments):
        """`->group(routes)`, or `Route::group(attributes, routes)`."""
        attributes, routes = argument(arguments, 0, "attributes"), argument(arguments, 1, "routes")
        if routes:
            items = place.scope.items(attributes)
            if items is None or any(key is None for key, _ in items):  # it can hold a prefix that nobody sees
                given = {"prefix": attributes}
            for key, value in items or ():
                name = key and place.scope.one(key)
                if name in GROUP_ATTRIBUTES:
                    given[name] = value
        else:
            routes = argument(arguments, 0, "callback")
        if not routes:
            return
        around = place.inside(given)
        for _, each in place.scope.items(routes) or [(None, routes)]:
            closure = closure_of(place.scope.held(each))
            if closure:
                params, body = closure
                routers = place.routers + tuple("$" + param.name for param in params[:1])
                self.walk(around._replace(routers=routers), body.start, body.end)
            else:
                self.load_path(place, each, around.group)

    def route(self, place, given, index, name, arguments, after):
        """A route that a verb of READING declares."""
        source, first = place.scope.source, 0
        if name == "match":
            methods, first = argument(arguments, 0, "methods"), 1
            values = place.scope.strings(methods) if methods else None
            if not values or values.whole and "get" not in [m.lower() for m in values.strings]:
                return
        uri, front, domain = argument(arguments, first, "uri"), [given.get("prefix")], given.get("domain")
        around = place.inside({k: v for k, v in given.items() if k in ("namespace", "controller")})
        if name == "fallback":
            uri, first, path = None, -1, "{fallbackPlaceholder}"
        else:
            path = place.scope.one(uri)
        if name in SHOWS:
            view = argument(arguments, 1, SHOWS[name])
            handler = Shows(view, place.scope) if view else None
        elif name in REDIRECTS:
            handler = LEADS_AWAY
        else:
            action = argument(arguments, first + 1, "action")
            items = action and place.scope.items(action)
            front.insert(0, place.scope.option(items, "prefix"))
            domain = place.scope.option(items, "domain") or domain
            handler = around.handler(action)
        for _, later, more in after:
            if later == "prefix":
                front.insert(0, more[0] if more else None)
            elif later == "domain" and more:
                domain = more[0]
            elif later == "uses" and more:
                handler = around.handler(more[0])
        for prefix in [place.group.prefix] + [place.scope.one(e) for e in reversed(front) if e]:
            path = None if path is None or prefix is None else prefix.strip("/") + "/" + path.strip("/")
        written = "fallback" if uri is None else as_written(uri)
        self.add(place, index, name, path, written, handler, domain)

    def resources(self, place, index, name, arguments, after):
        options = argument(arguments, 2, "options")
        if name in SEVERAL:
            listed = place.scope.items(arguments[0]) if arguments else None
            options, name = argument(arguments, 1, "options"), SEVERAL[name]
        else:
            listed = [(argument(arguments, 0, "name"), argument(arguments, 1, "controller"))]
        for resource, controller in listed or ():
            if resource and controller:
                self.resource(place, index, name, resource, controller, _Options(place.scope, options, after))

    def resource(self, place, index, name, resource, controller, options):
        """The pages of Route::resource or Route::singleton: list, create, show and edit."""
        single, full = "singleton" in name, place.scope.one(resource)
        pages = (["create"] if options.has("creatable") else []) + ["show", "edit"] if single else \
            ["index", "create", "show", "edit"]
        if RESOURCES[name] and not options.values("only"):  # an API has no form
            pages = [p for p in pages if p in ("index", "show")]
        only, without = options.values("only"), options.values("except") or ()
        pages = [p for p in pages if (only is None or p in only) and p not in without]
        if full is None or place.group.prefix is None:
            for page in pages[:1]:
                self.add(place, index, name, None, as_written(resource), None, None)
            return
        before, _, nested = full.rpartition("/")
        names = {**self.parameters, **options.parameters()}
        parents = nested.split(".")
        last = "{%s}" % names.get(parents[-1], singular(parents[-1])).replace("-", "_")
        for page in pages:
            shallow = options.has("shallow") and page in (("edit",) if single else ("show", "edit"))
            chain = [] if shallow else parents[:-1]
            parts = [place.group.prefix, before]
            for parent in chain:
                parts += [parent, "{%s}" % names.get(parent, singular(parent)).replace("-", "_")]
            parts += [parents[-1]] + ([last] if page in ("show", "edit") and not single else [])
            parts += [self.verbs[page]] if page in self.verbs else []
            self.add(place, index, name, "/".join(p.strip("/") for p in parts), as_written(resource),
                     place.handler(controller, page), None)

    def add(self, place, index, verb, path, written, handler, domain):
        source = place.scope.source
        if path is not None:
            path = full(path)
        host = place.scope.one(domain) or as_written(domain) if domain else place.group.domain
        self.found.append((self.alone, Declared(path, written, verb, handler, host, source.path, source.line(index))))


class _Place(namedtuple("_Place", "scope group routers")):
    """Where a route is declared: the Scope of its file, the Group around it, and the variables that hold the router."""

    def strings_by_key(self, expr):
        """{key: string} of an array literal, without what cannot be told."""
        pairs = [(self.scope.one(k), self.scope.one(v)) for k, v in self.scope.items(expr) or () if k]
        return {k: v for k, v in pairs if k and v}

    def inside(self, given):
        """This place in a group with attributes: {name: Expr}."""
        group, one = self.group, self.scope.one
        prefix, namespace, domain = group.prefix, group.namespace, group.domain
        if given.get("prefix"):
            more = one(given["prefix"])
            prefix = None if prefix is None or more is None else prefix.strip("/") + "/" + more.strip("/")
        if given.get("namespace"):
            more = one(given["namespace"])
            if more:
                namespace = more.strip("\\") if not namespace or more[0] == "\\" else \
                    namespace.strip("\\") + "\\" + more.strip("\\")
        if given.get("domain"):
            domain = one(given["domain"]) or as_written(given["domain"])
        controller = group.controller
        if given.get("controller"):
            name = one(given["controller"])
            controller = self.classes(name, namespace) if name else None
        return self._replace(group=Group(prefix, namespace, controller, domain))

    def classes(self, name, namespace):
        """The full names a class can have that a route names by a string, the one Laravel tries first."""
        plain = name.strip("\\")
        inside = [namespace + "\\" + plain] if namespace and name[0] != "\\" and not name.startswith(namespace) else []
        usual = [prefix + "Http\\Controllers\\" + plain for prefix, folders in self.scope.app.psr4
                 if any(f == "app" for f in folders)]
        return tuple(inside + [plain] + usual)

    def handler(self, action, page=None, depth=0):
        """The handler an action names, or None. page: the method, for the controller of a resource."""
        if not action or depth > DEEPEST:
            return None
        closure = closure_of(self.scope.held(action))
        if closure:
            return Closure(handlers.Body(self.scope, closure[1], closure[0]))
        items = self.scope.items(action)
        if items is None:
            name = self.scope.one(action)
            return self.named(name if page is None else name + "@" + page) if name else None
        uses = self.scope.option(items, "uses")
        if uses:
            return self.handler(uses, depth=depth + 1)
        plain = [value for key, value in items if key is None]
        if len(plain) == 2 and not any(closure_of(e) for e in plain):
            name, method = (self.scope.one(e) for e in plain)
            return Method((name.strip("\\"),), method) if name and method else None
        found = next((e for e in plain if closure_of(e) or self.scope.items(e)), None)
        return self.handler(found, depth=depth + 1) if found else None

    def named(self, name):
        """The handler of `Controller@method`, of an invokable class, or of a method in a controller group."""
        cls, _, method = name.partition("@")
        group = self.group.controller
        if group and not method:
            found = first(self.scope.app, group)
            if found and self.scope.app.method(found, name) or not first(self.scope.app, self.classes(name, None)):
                return Method(group, name)
        return Method(self.classes(cls, self.group.namespace), method or "__invoke")


class _Options:
    """What a resource is registered with: its array of options, then the calls after it, which win."""

    def __init__(self, scope, array, after):
        self.scope = scope
        self.given = {scope.one(key): [value] for key, value in scope.items(array) or () if key} if array else {}
        self.renamed = [arguments for _, name, arguments in after if name == "parameter" and len(arguments) == 2]
        self.given.update((name, arguments) for _, name, arguments in after)

    def has(self, name):
        """True when an option is set, and not to false."""
        given = self.given.get(name)
        return given is not None and not (given and as_written(given[0]).lower() == "false")

    def values(self, name):
        """The strings of an option written as one array or as several arguments, or None without it."""
        given = self.given.get(name)
        return None if given is None else [s for e in given for s in self.scope.strings(e).strings]

    def parameters(self):
        """{resource: the name of its parameter}, for those given."""
        named = [item for e in self.given.get("parameters", ()) for item in self.scope.items(e) or () if item[0]]
        pairs = [(self.scope.one(a), self.scope.one(b)) for a, b in named + self.renamed]
        return {a: b for a, b in pairs if a and b}


def full(path):
    """A path as Laravel has it: one slash in front and between its parts, a parameter without the column it is found by."""
    return "/" + "/".join(part for part in FIELD.sub(r"{\1\2}", path).split("/") if part)


def first(app, names):
    """The Class of the first of some full names that the project has, or None."""
    return next((c for c in map(app.find, names) if c), None)


def find(app, method):
    """The Body of a Method, or None when the project has no such class or method."""
    cls = first(app, method.classes)
    return cls and handlers.of_method(app, cls, method.name)


def _holds_no_page(file):
    """True for routes/api.php, routes/api/orders.php and their like."""
    parts = file.split("/")
    return parts[0] == "routes" and len(parts) > 1 and parts[1].partition(".")[0] in NOT_READ


def chain_of(source, i):
    """The calls from the `::` or `->` at i on: [(index of the name, name in lower case, arguments)], and where the
    code goes on."""
    out = []
    while source.text(i) in ("::", "->", "?->") and source.text(i + 2) == "(":
        out.append((i + 1, source.text(i + 1).lower(), source.arguments(i + 2)))
        i = source.skip(i + 2)
    return out, max(i, 1) if out else i + 1


def closure_of(expr):
    """(parameters, the Expr of its body) of a function or an arrow function, or None."""
    source, a, b = expr
    if not source.is_closure(a):
        return None
    a += source.text(a).lower() == "static"
    word = source.text(a).lower()
    a += 2 if source.text(a + 1) == "&" else 1
    start = source.find(a, b, "=>" if word == "fn" else "{")
    return source.parameters(a), Expr(source, start + 1, b if word == "fn" else source.closer.get(start, b))


def as_written(expr):
    """An expression as the route's own text: a string without its quotes, else the code."""
    source, a, b = expr
    if b - a == 1 and source.tokens[a].kind == "string" and source.tokens[a].pieces is not None:
        return "".join(text for text, _ in source.tokens[a].pieces)
    return source.written(a, b)


def providers(app):
    """The Sources of the service providers the application registers. When its configuration names none of those there
    are, it keeps that elsewhere, and all of them count."""
    files = sorted({f for _, folders in app.psr4 for folder in folders
                    for f in app.files(folder, "Provider.php")})
    sources = {cls.name: s for s in map(app.source, files) if s for cls in s.classes.values()}
    todo = [s for s in map(app.source, ("bootstrap/app.php", "bootstrap/providers.php", "config/app.php")) if s]
    named = {}
    while todo:
        for name in _class_names(todo.pop(0)):
            if name in sources and name not in named:
                named[name] = sources[name]
                todo.append(sources[name])
    return [sources[name] for name in sources if name in named or not named]


def _class_names(source):
    """The full names of the classes a file names, in its code or in a string."""
    for i, token in enumerate(source.tokens):
        if token.kind == "name" and source.text(i + 1) == "::":
            yield source.resolve(token.text)
        elif token.kind == "string" and token.pieces and len(token.pieces) == 1:
            yield token.pieces[0][0].lstrip("\\")
