"""The calls a route's handler makes, those of the methods of its own class followed. Stdlib only."""
from collections import namedtuple

from laravel.app import Scope
from laravel.php import MEMBER_OF

# name: of the function or method. on: None for a function, the full name of the class for a static call, "" for a call
# on an object. after: the Call whose result that object is, or None. arguments: [Expr], read in scope. to_string: True
# after a `(string)`.
Call = namedtuple("Call", "name on after arguments scope to_string")
# A handler that was found: the code body, read in scope.
Body = namedtuple("Body", "scope code")

NO_CALL = ("function", "fn", "new")


def of_method(app, cls, name):
    """The Body of a class's method, inherited ones included, or None."""
    method = app.method(cls, name)
    return _body(app, cls, method, {}) if method and method.body else None


def _body(app, cls, method, names):
    return Body(Scope(app, method.owner.source, method.body, cls, method.owner, names), method.body)


def calls(app, body, _seen=None):
    """Every Call in a Body in the order written. A call of a method of the same class gives that method's calls
    after itself, with its parameters known where they were given; the same call again gives them no more."""
    _seen = set() if _seen is None else _seen
    source, scope, made = body.code.source, body.scope, {}
    for i in range(body.code.start, min(body.code.end, len(source.tokens))):
        if source.tokens[i].kind != "name" or source.text(i + 1) != "(" or source.text(i - 1).lower() in NO_CALL:
            continue
        name, on, after, own = source.text(i), None, None, None
        if source.text(i - 1) in MEMBER_OF:
            on, holder = "", source.text(i - 2)
            if source.text(i - 1) == "::":
                on = scope.class_named(holder) if source.tokens[i - 2].kind == "name" else ""
                own = holder.lower() if holder.lower() in ("self", "static", "parent") else None
            elif holder == ")":
                after = made.get(i - 2)
            elif holder == "$this":
                own = "static"
        cast = i - (3 if on else 1)  # before `view` and before `View::make`
        to_string = source.text(cast) == ")" and source.text(cast - 1).lower() == "string"
        call = Call(name.lstrip("\\"), on, after, source.arguments(i + 1), scope, to_string)
        made[source.closer[i + 1]] = call
        yield call
        method = _own_method(app, scope, own, name) if own else None
        if method and method.body:
            names = _given(app, scope, method, call.arguments)
            key = (method.owner.name, method.name, tuple(sorted(names.items())))
            if key not in _seen:
                _seen.add(key)
                yield from calls(app, _body(app, scope.cls, method, names), _seen)


def _own_method(app, scope, own, name):
    start = scope.cls if own == "static" else scope.owner
    if own == "parent":
        start = start and start.parent and app.find(start.parent)
    return app.method(start, name) if start else None


def _given(app, scope, method, arguments):
    """{variable: Values} for the parameters of a method that is called with these arguments."""
    names = {}
    for place, (name, default) in enumerate(method.params):
        given = argument(arguments, place, name)
        if given:
            names["$" + name] = scope.values(given)
        elif default:
            names["$" + name] = Scope(app, method.owner.source, default, scope.cls, method.owner).values(default)
    return names


def argument(arguments, place, name):
    """The Expr given for the parameter at place, by its place or by its name, or None."""
    for i, given in enumerate(arguments):
        source, a, b = given
        named = b - a > 2 and source.tokens[a].kind == "name" and source.text(a + 1) == ":"
        if named and source.text(a) == name:
            return given._replace(start=a + 2)
        if not named and i == place:
            return given
    return None
