"""The pages that getPages() of a Filament resource lists: what its array holds, followed through variables, methods of
the project and the functions that put arrays together. A part that cannot be read is told, never left out. Stdlib only.
"""
import bisect
import itertools
from collections import namedtuple

from laravel.app import DEEPEST, Budget, bare, branches
from laravel.handlers import Body, called, calls, of_method, own_method, value_of
from laravel.php import MEMBER_OF, Expr
from laravel.returns import returned_exprs

# path: below the resource, None when it cannot be told. page: its Class, None when it is not one of the project. at: the
# Expr of the path.
Listed = namedtuple("Listed", "path page at")

RESOURCE = "Filament\\Resources\\Resource"  # its getPages() lists none
ARR = "Illuminate\\Support\\Arr"
MERGES = ("array_merge", "array_replace")
MOST_READ = 5000  # expressions, for one entry of the list
MOST_LISTED = 500  # entries of one array

# In the methods below an array is {(the key of an entry or None, a Listed): False for one that is there under a condition}.


def pages(app, cls):
    """([Listed] of a resource, [Expr] of the parts of its list that cannot be read), or None for a list that a class
    outside the project gives."""
    body = of_method(app, cls, "getPages") or of_method(app, cls, "getDefaultPages")
    if not body:
        return ([], []) if app.base(cls) == RESOURCE else None
    listing = _Listing(app)
    found = listing.returned(body)
    return list(dict.fromkeys(page for _, page in found)), list(listing.missed)


class _Listing:
    """missed: {an Expr that cannot be read: None}, a dict for its order."""

    def __init__(self, app):
        self.app, self.missed = app, {}
        self.budget, self.depth, self.followed = Budget(MOST_READ), 0, 0
        self.open, self.done = set(), {}  # what once() is reading, and {what it read: its array}

    def once(self, key, expr, read, *given):
        """read(*given), the array of an expression, known by key. All that reads another expression goes through here, so
        that no code is read without end: what is being read already adds nothing, what was read is not read again, and
        what lies too deep or is one too many is missed."""
        if key in self.open:
            return {}
        if key not in self.done:
            if self.depth > 2 * DEEPEST or not self.budget.spend():
                return self.miss(expr)
            self.open.add(key)
            self.depth += 1
            self.done[key] = read(*given)
            self.depth -= 1
            self.open.remove(key)
        return self.done[key]

    def either(self, exprs, body):
        """The array that one of several expressions gives."""
        return self.any((expr, self.read(expr, body)) for expr in exprs)

    def any(self, arrays):
        """The array that one of several is, each given with its Expr."""
        out, (_, only) = {}, next(arrays, (None, {}))
        for n, (expr, array) in enumerate(arrays):
            out = self.over(out if n else dict.fromkeys(only, False), dict.fromkeys(array, False), expr)
        return out or only

    def over(self, array, more, expr, first=False):
        """An array with the entries of another after its own, which replace those of the same key. first: its own win.
        expr: gives the other, and is missed when the array has no room for it."""
        if len(array) + len(more) > MOST_LISTED:
            self.miss(expr)
            return array
        winner, loser = (array, more) if first else (more, array)
        taken = {key for (key, _), sure in winner.items() if sure and key is not None}
        kept = {entry: sure for entry, sure in loser.items() if entry[0] not in taken}
        return {**array, **kept} if first else {**kept, **more}

    def read(self, expr, body):
        """The array that an expression in a Body gives."""
        return self.once((expr, body.scope), expr, self.array, expr, body)

    def array(self, expr, body):
        source, a, b = bare(expr)
        text, word = source.text, source.text(a).lower().lstrip("\\")
        conditional = branches(Expr(source, a, b))
        if conditional:
            return self.either(conditional, body)
        sides = source.split(a, b, "+")
        if len(sides) > 1:  # the first one with a key wins
            out = {}
            for side in reversed(sides):
                out = self.over(self.read(side, body), out, side, first=True)
            return out
        literal = a + (word == "array")
        if text(literal) in ("[", "(") and source.skip(literal) == b:
            return self.entries(source.arguments(literal), body)
        if b - a == 1 and source.tokens[a].kind == "var":
            return self.variable(text(a), expr, body)
        if b - a == 1 and word == "null":
            return {}
        if text(a + 1) == "(" and source.skip(a + 1) == b:
            given = source.arguments(a + 1)
            if word in MERGES:
                out = {}
                for each in given:
                    out = self.over(out, self.read(each, body), each)
                return out
            same = word == "array_unique" and given or word == "array_filter" and len(given) == 1
            return self.read(given[0], body) if same else self.unknown(expr, body)
        if text(a + 1) in MEMBER_OF and a + 3 == b:
            scope, held = body.scope.cls and self.app.property(body.scope.cls, text(a + 2).lstrip("$")) or (None, None)
            if held and word in ("$this", "self", "static"):
                if self.app.changes(body.scope.cls, text(a + 2).lstrip("$")):
                    self.miss(expr)
                return self.once((body.scope.cls, held), expr, self.read, held, Body(scope, held, ()))
        elif text(a + 1) in MEMBER_OF and text(a + 3) == "(" and source.skip(a + 3) == b:
            return self.call(expr, a, body)
        return self.unknown(expr, body)

    def entries(self, parts, body):
        """The array of the entries between its brackets."""
        out = {}
        for part in parts:
            source, arrow = part.source, part.source.find(part.start, part.end, "=>")
            if not self.followed:
                self.budget.renew()
            if source.text(part.start) == "...":
                more = self.read(part._replace(start=part.start + 1), body)
            else:
                key = body.scope.one(part._replace(end=arrow)) if arrow < part.end else None
                more = self.page(key, part._replace(start=arrow + 1) if arrow < part.end else part, body)
            out = self.over(out, more, part)
        return out

    def page(self, key, expr, body, sure=True):
        """The array of one entry: `X::route('/')`."""
        expr = body.scope.held(expr)
        return self.once((key, expr, body.scope, sure), expr, self.entry, key, expr, body, sure)

    def entry(self, key, expr, body, sure):
        source, a, b = bare(expr)
        conditional = branches(Expr(source, a, b))
        if conditional:
            return self.any((each, self.page(key, each, body)) for each in conditional)
        if source.text(a).lower() == "null" and b - a == 1:
            return {}
        given = value_of(source.arguments(a + 3)) if source.text(a + 1) == "::" and source.text(a + 3) == "(" else None
        if given and source.tokens[a].kind == "name" and source.text(a + 2).lower() == "route":
            page = self.app.find(body.scope.class_named(source.text(a)))
            return {(key, Listed(body.scope.one(given), page, given)): sure}
        return self.miss(expr)

    def variable(self, name, expr, body):
        """The array that a variable holds, with what the code of the Body puts under a key or takes away."""
        return self.once((name, body.scope), expr, self.value, name, expr, body)

    def value(self, name, expr, body):
        out, values = {}, body.scope.assigned.get(name) or [None]
        for value in values:
            more = self.read(value, body) if value else self.miss(expr)
            out = self.over(out, more if len(values) == 1 else dict.fromkeys(more, False), value or expr)
        return self.changed(name, out, body)

    def changed(self, name, out, body):
        """The array of a variable after each `$name['key'] = …` and `unset($name['key'])`."""
        source, start, end = body.code.source, body.code.start, min(body.code.end, len(body.code.source.tokens))
        places = source.indexed.get(name, ())
        for i in places[bisect.bisect_left(places, start):bisect.bisect_left(places, end)]:
            after = source.skip(i + 1)
            inner = Expr(source, i + 2, after - 1)
            key, sure = body.scope.one(inner) if inner.start < inner.end else None, source.conditions(start, i) == []
            if source.text(after) == "=":
                value = source.expression(after + 1, end)
                out = self.over(out, self.page(key, value, body, sure), value)
            elif source.text(i - 2).lower() == "unset" and sure:
                out = self.first(out, inner) if key is None else {e: sure for e, sure in out.items() if e[0] != key}
        return out

    def call(self, expr, a, body):
        """The array that a method called at a gives."""
        source, scope = expr.source, body.scope
        word, name, given = source.text(a).lower(), source.text(a + 2), source.arguments(a + 3)
        cls, method = scope.cls, own_method(self.app, scope, "static" if word == "$this" else word, name)
        if not method and source.tokens[a].kind == "name" and word not in ("self", "static", "parent"):
            named = scope.class_named(source.text(a))
            if named == ARR and name in ("except", "only") and len(given) == 2:
                return self.chosen(name, self.read(given[0], body), scope.strings(given[1]), expr)
            cls = self.app.find(named)
            method = cls and self.app.method(cls, name)
        if method and method.body:
            return self.follow(cls, method, given, expr, body)
        if word == "parent" and name.lower() == "getpages" and self.app.base(cls) == RESOURCE:
            return {}
        return self.unknown(expr, body)

    def follow(self, cls, method, given, expr, body):
        inner = called(self.app, cls, method, body.scope, given)
        key = (method.owner, method.name, tuple(sorted(inner.scope.names.items())))
        self.followed += 1
        out = self.once(key, expr, self.returned, inner)
        self.followed -= 1
        return out

    def returned(self, body):
        return self.either(returned_exprs(body.code), body)

    def chosen(self, name, array, keys, expr):
        """The array that Arr::except or Arr::only leaves."""
        if not keys.whole:
            return self.first(array, expr)
        return {entry: sure for entry, sure in array.items() if (entry[0] in keys.strings) == (name == "only")}

    def unknown(self, expr, body):
        """What is sure of an array that something else makes of the pages in an expression."""
        given = itertools.islice(((call, value_of(call.arguments)) for call in calls(
            self.app, Body(body.scope, expr, ())) if call.name == "route" and call.on), MOST_LISTED)
        listed = {(None, Listed(call.scope.one(at), self.app.find(call.on), at)): False for call, at in given if at}
        return self.first(listed, expr)

    def first(self, array, expr):
        """An array of which entries may be gone: that of the resource's own address stays."""
        self.miss(expr)
        return {entry: False for entry in array if entry[1].path is not None and not entry[1].path.strip("/")}

    def miss(self, expr):
        self.missed[expr] = None
        return {}
