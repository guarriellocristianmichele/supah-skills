"""What a route's handler returns: a view, an answer that holds none, or something the source does not settle.
Stdlib only.

A returned call is followed into the class of the project it belongs to when the code says which one: `new`, a static
call, the declared type of a property, a parameter or a method, `app(X::class)`.
"""
from collections import namedtuple
from functools import lru_cache

from laravel.app import DEEPEST, Values, bare, branches, union
from laravel.handlers import MOST_FOLLOWED, argument, called, own_method
from laravel.php import MEMBER_OF, Expr

# What an expression can be. view: the Values of the view it renders, or None. plain: True for an answer that is no
# page, such as JSON, a redirect or a download. types: the full names of the classes it can be an object of. text: True
# for a view that is a string already.
Result = namedtuple("Result", "view plain types text", defaults=(None, False, (), False))
PLAIN, UNSETTLED = Result(plain=True), Result()
# views: [Values] of the views that are returned. settled: False when something else is returned that is not known to
# be plain. bodies: [Body] of the methods of other classes that were followed.
Returned = namedtuple("Returned", "views settled bodies")

COMPONENT = "\0inertia/"  # in front of the name of a page of Inertia, a component of the frontend, among the views
SUPPORT = "Illuminate\\Support\\Facades\\"
VIEW, RESPONSE, APP = SUPPORT + "View", SUPPORT + "Response", SUPPORT + "App"
INERTIA = "Inertia\\Inertia"
SAME = {"View": VIEW, "Illuminate\\Contracts\\View\\Factory": VIEW, "Illuminate\\View\\Factory": VIEW,
        "Response": RESPONSE, "Illuminate\\Contracts\\Routing\\ResponseFactory": RESPONSE,
        "Illuminate\\Routing\\ResponseFactory": RESPONSE, "App": APP,
        "Illuminate\\Contracts\\Foundation\\Application": APP, "Illuminate\\Foundation\\Application": APP,
        "Inertia": INERTIA, "Inertia\\ResponseFactory": INERTIA}
HELPERS = {"view": VIEW, "response": RESPONSE, "app": APP, "resolve": APP, "inertia": INERTIA}
MAKE = ("make", "makewith", "get")  # the methods of the application that build an object

PLAIN_TYPES = ("void", "never", "null", "bool", "false", "true", "int", "float", "array", "iterable")
# classes of packages whose objects are sent as a redirect, a file or JSON, by their short names
PLAIN_CLASSES = ("Redirect", "Redirector", "RedirectResponse", "JsonResponse", "StreamedResponse",
                 "StreamedJsonResponse", "BinaryFileResponse", "DB", "Collection", "LengthAwarePaginator", "Paginator")
# namespaces of the packages whose classes Laravel sends as JSON
PLAIN_PARENTS = ("Illuminate\\Database\\", "Illuminate\\Http\\Resources\\", "Illuminate\\Foundation\\Auth\\User")
PLAIN_FUNCTIONS = ("redirect", "back", "to_route", "inertia_location", "abort", "abort_if", "abort_unless",
                   "dd", "exit", "die", "json_encode", "sprintf", "implode", "count", "str_replace", "__", "trans", "trans_choice",
                   "config", "route", "url", "asset", "now", "collect", "array_map", "array_merge", "array_values")
# methods of an object whose class is not known that name the answer they give
PLAIN_METHODS = ("json", "download", "streamdownload", "stream", "response", "redirect", "tojson", "toarray", "user",
                 "paginate", "pluck", "validated")
RUN = ("transaction", "remember", "rememberforever", "rescue", "retry", "block")  # they give what their closure does
OPERATORS = ("==", "===", "!=", "!==", "<", ">", "<=", ">=", "<=>", "+", "-", "*", "/", "%", "&&", "||", "instanceof")


def returned(app, body, find):
    """The Returned of the Body of a handler. find(name): the template of a view, or None."""
    reader = _Returns(app, find)
    results = [] if reader.of_types(body.types).plain else reader.body(_Frame(body, None, ()))
    return Returned([r.view for r in results if r.view], all(r.view or r.plain for r in results), reader.bodies)


# A Body with what its caller gave it: caller, the _Frame that reads arguments, or None for the handler itself.
_Frame = namedtuple("_Frame", "body caller arguments")


class _Returns:
    """The reading of one handler. Each method that takes code gives the [Result] it can be, none for code that is
    being read already."""

    def __init__(self, app, find):
        self.app, self.find, self.bodies = app, find, []
        self.open, self.done = [], {}  # what is being read, and [Result] by a method or a variable that was
        self.depth = 0

    def body(self, frame):
        out = []
        for expr in returned_exprs(frame.body.code):
            out += self.finished(self.results(expr, frame))
        return out

    def finished(self, results):
        """Results as Laravel sends them: an object with toResponse is what that returns."""
        out = []
        for result in results:
            if not result.view and not result.plain:
                classes = [c for c in map(self.app.find, result.types) if c]
                if len(classes) == 1 and self.app.method(classes[0], "toResponse"):
                    out += self.follow(classes[0], self.app.method(classes[0], "toResponse"), None, ())
                    continue
            out.append(result)
        return out

    def results(self, expr, frame):
        if self.depth > 2 * DEEPEST:
            return [UNSETTLED]
        self.depth += 1
        try:
            return self.read(expr, frame)
        finally:
            self.depth -= 1

    def read(self, expr, frame):
        source, a, b = bare(expr)
        if source.text(a) == "@":
            a += 1
        word = source.text(a).lower()
        if a >= b or word in ("throw", "!", "-"):
            return [PLAIN]
        if source.is_closure(a):
            return [UNSETTLED]
        assigned = source.find(a, b, "=")
        if assigned < b:
            return self.results(Expr(source, assigned + 1, b), frame)
        either = branches(Expr(source, a, b))
        if either:
            return [r for each in either for r in self.results(each, frame)]
        if source.find(a, b, *OPERATORS) < b:
            return [PLAIN]
        joined = source.split(a, b, ".")
        if len(joined) > 1:
            return self.content(joined, frame)
        if word == "clone":
            a += 1
        return self.chain(source, a, b, frame)

    def content(self, exprs, frame):
        """The Results of text that is put together, or sent: the views in it, else it is plain."""
        return [r for e in exprs for r in self.results(e, frame) if r.view] or [PLAIN]

    def sent(self, given, frame):
        """The Results of `response(content, status, headers)`. A view that was made a string and goes out with headers
        of its own is a file to download."""
        views = self.content(given[:1], frame)
        return [PLAIN if r.text and argument(given, 2, "headers") else r for r in views]

    def chain(self, source, a, b, frame):
        """The Results of `a()->b()->c`."""
        results, i = self.first(source, a, b, frame)
        while i < b and source.text(i) in MEMBER_OF:
            name = source.text(i + 1)
            if source.text(i + 2) == "(":
                results = self.member(results, name, source.arguments(i + 2), frame)
                i = source.skip(i + 2)
            else:
                results = [r if r.view or r.plain else self.held(r.types, name) for r in results]
                i += 2
        return results if i >= b else [UNSETTLED]

    def first(self, source, a, b, frame):
        """The Results of what a chain starts with, and where it goes on."""
        token, after, scope = source.tokens[a], source.text(a + 1), frame.body.scope
        word = token.text.lstrip("\\").lower()
        if token.kind == "var":
            if token.text == "$this":
                return [self.of_types([scope.cls.name] if scope.cls else ())], a + 1
            return self.variable(token.text, frame), a + 1
        if token.text == "(":
            end = source.skip(a)
            return self.results(Expr(source, a + 1, end - 1), frame), end
        if token.kind != "name" or word == "array":
            return [PLAIN], source.skip(a + (word == "array"))
        if word == "new":
            if source.tokens[a + 1:a + 2] and source.tokens[a + 1].kind == "name" and after.lower() != "class":
                given = source.arguments(a + 2) if source.text(a + 2) == "(" else ()
                return self.built(scope.class_named(after), given, frame), \
                    source.skip(a + 2) if source.text(a + 2) == "(" else a + 2
            return [UNSETTLED], b
        if after == "(":
            return self.function(word, source.arguments(a + 1), frame), source.skip(a + 1)
        if after == "::" and source.text(a + 3) == "(":
            name, given = source.text(a + 2), source.arguments(a + 3)
            own = own_method(self.app, scope, word, name)
            on = [self.of_types([scope.class_named(token.text)])]
            return self.follow(scope.cls, own, frame, given) if own else self.member(on, name, given, frame), \
                source.skip(a + 3)
        if word in ("include", "require", "include_once", "require_once"):
            return [UNSETTLED], b
        if after != "::":
            return [PLAIN], a + 1
        return [UNSETTLED if source.text(a + 2).startswith("$") else PLAIN], a + 3  # a property, or a constant

    def variable(self, name, frame):
        key = (frame.body.scope, name)
        if key in self.open:
            return []
        if key not in self.done:
            self.open.append(key)
            out = []
            for expr in frame.body.scope.assigned.get(name, ()):
                out += self.results(expr, frame) if expr else [UNSETTLED]
            place = next((i for i, p in enumerate(frame.body.params) if "$" + p.name == name), None)
            if place is not None:
                param = frame.body.params[place]
                given = argument(frame.arguments, place, param.name)
                out += self.results(given, frame.caller) if given else [self.of_types(param.types)]
            self.open.pop()
            self.done[key] = list(dict.fromkeys(out)) or [UNSETTLED]
        return self.done[key]

    def function(self, name, given, frame):
        if name in ("view", "response") and given:
            return self.member([Result(types=(HELPERS[name],))], "make", given, frame)
        if name == "inertia" and given:
            return [Result(view=component(given, frame.body.scope))]
        if name in ("app", "resolve") and given:
            return [self.object(given, frame)]
        if name in HELPERS:
            return [Result(types=(HELPERS[name],))]
        if name == "tap" and given:
            return self.results(given[0], frame)
        return [PLAIN] if name in PLAIN_FUNCTIONS else self.run(name, given, frame)

    def run(self, name, given, frame, otherwise=UNSETTLED):
        """The Results of a call that gives what a closure among its arguments returns, or else otherwise."""
        source = frame.body.code.source
        closures = [e for e in given if e.source.is_closure(e.start)] if name in RUN else ()
        out = []
        for closure in closures:
            start = source.find(closure.start, closure.end, "{", "=>")
            end = source.closer.get(start, closure.end)
            out += self.body(frame._replace(body=frame.body._replace(code=Expr(source, start + 1, end))))
        return out if closures else [otherwise]

    def object(self, given, frame):
        """The Result of `app(X::class)`."""
        name = frame.body.scope.one(given[0]) if given else None
        return self.of_types([name.lstrip("\\")] if name else ())

    def built(self, name, given, frame):
        """The Results of `new X(…)`."""
        result = self.of_types([name])
        if not result.plain and name.endswith("Response") and not self.app.find(name):  # its text comes first
            return self.sent(given, frame)
        return [result]

    def member(self, results, name, given, frame):
        """The Results of a method called on objects."""
        out, word = [], name.lower()
        for result in results:
            classes = [c for c in map(self.app.find, result.types) if c]
            methods = [(c, m) for c, m in ((c, self.app.method(c, name)) for c in classes) if m]
            if methods and not result.view:
                for cls, method in methods:
                    out += self.follow(cls, method, frame, given)
            elif result.view or result.plain and word not in RUN:
                out.append(result._replace(text=result.text or word in ("render", "tohtml")))
            elif VIEW in result.types:
                expr = argument(given, 0, "views" if word == "first" else "view") if word in ("make", "first") else None
                out.append(Result(view=views_of(frame.body.scope, expr, self.find)) if expr else
                           result if word == "share" else UNSETTLED)
            elif RESPONSE in result.types:
                expr = argument(given, 0, "view") if word == "view" else None
                out += [Result(view=views_of(frame.body.scope, expr, self.find))] if expr else \
                    self.sent(given, frame) if word == "make" else [PLAIN]
            elif INERTIA in result.types and word in ("render", "location", "back", "flash"):
                out.append(Result(view=component(given, frame.body.scope)) if word == "render" else
                           result if word == "flash" else PLAIN)
            elif APP in result.types and word in MAKE:
                out.append(self.object(given, frame))
            elif word in PLAIN_METHODS:
                out.append(PLAIN)
            else:
                out += self.run(word, given, frame, PLAIN if result.plain else UNSETTLED)
        return out

    def held(self, types, name):
        """The Result of a property of an object."""
        for cls in filter(None, map(self.app.find, types)):
            for each in self.app.lineage(cls):
                if name in each.types:
                    return self.of_types(each.types[name])
        return UNSETTLED

    def follow(self, cls, method, caller, given):
        """The Results of a Method called on an object of the class cls."""
        types = [cls.name if t in ("static", "self") else t for t in method.types]
        declared = self.of_types(types)
        if declared.plain or not method.body:
            return [declared]
        body = called(self.app, cls, method, caller and caller.body.scope, given)
        frame = _Frame(body, caller, tuple(given))
        key = (cls.name, method.owner.name, method.name, tuple(sorted(body.scope.names.items())),
               tuple((e.source.path, e.start) for e in given))
        if key in self.open:
            return []
        if len(self.done) > MOST_FOLLOWED:
            return [UNSETTLED]
        if key not in self.done:
            self.open.append(key)
            results = self.body(frame) or [PLAIN]
            self.open.pop()
            self.done[key] = list(dict.fromkeys(r if r.view or r.plain or r.types else declared for r in results))
            self.bodies.append(body)
        return self.done[key]

    def known(self, name):
        return SAME.get(name, name)

    def of_types(self, types):
        """The Result of an object of one of some types."""
        types = tuple(self.known(t) for t in types)
        return Result(plain=bool(types) and all(map(self.is_plain, types)), types=types)

    def is_plain(self, name):
        """True for a type that Laravel sends as something else than a page."""
        cls = self.app.find(name)
        for each in self.app.lineage(cls) if cls else ():
            name = each.parent or name
        return name in PLAIN_TYPES or name.startswith(PLAIN_PARENTS) or \
            name.rpartition("\\")[2] in PLAIN_CLASSES and not self.app.find(name)


def views_of(scope, expr, find):
    """The Values of the views an expression names. Of a list Laravel shows the first that exists, so those without a
    template count only when none has one. find: as of returned()."""
    items, found = scope.items(expr), []
    if items is None:
        return scope.values(expr)
    names = [scope.values(value) for _, value in items]
    for values in names:
        there = tuple(filter(find, values.strings))
        found.append(values._replace(strings=there))
        if values.whole and there == values.strings:
            break
    return union(found if any(values.strings for values in found) else names)


def component(given, scope):
    """The Values of the page that `Inertia::render('Orders/Index', …)` names, each behind COMPONENT."""
    expr = argument(given, 0, "component")
    values = scope.values(expr) if expr else Values((), False)
    return Values(tuple(COMPONENT + name for name in values.strings), values.whole)


@lru_cache(None)
def returned_exprs(code):
    """[the Exprs that a body returns], those of the functions in it left out."""
    out, source, i, end = [], code.source, code.start, min(code.end, len(code.source.tokens))
    if source.text(i - 1) == "=>":  # of an arrow function
        return [code]
    while i < end:
        word = source.text(i).lower()
        if source.tokens[i].kind != "name":
            i += 1
        elif source.is_closure(i):
            start = source.find(i, end, "{", "=>")
            i = source.skip(start) if source.text(start) == "{" else source.expression(start + 1, end).end
        elif word == "class" and source.text(i - 1).lower() == "new":
            i = source.skip(source.find(i, end, "{"))
        else:
            if word == "return" and source.text(i - 1) not in MEMBER_OF:
                out.append(source.expression(i + 1, end))
            i += 1
    return out
