"""The calls a route's handler makes, those of the methods of its own class followed. Stdlib only."""
from collections import namedtuple

from laravel.app import DEEPEST, Scope
from laravel.php import MEMBER_OF

# name: of the function or method. on: None for a function, the full name of the class for a static call, "" for a call
# on an object. after: the Call whose result that object is, or None. arguments: [Expr], read in scope.
Call = namedtuple("Call", "name on after arguments scope")
# A handler that was found: the code body, read in scope. params, types: as of a
# Method, types empty for a closure.
Body = namedtuple("Body", "scope code params types", defaults=((),))

MOST_FOLLOWED = 500  # methods, for one handler
NO_CALL = ("function", "fn", "new")


def of_method(app, cls, name):
    """The Body of a class's method, inherited ones included, or None."""
    method = app.method(cls, name)
    return called(app, cls, method, None, ()) if method and method.body else None


def called(app, cls, method, scope, arguments):
    """The Body of a Method that has one, called on the class cls with arguments, read in scope."""
    names = _given(app, scope, method, arguments, cls) if scope else {}
    return Body(Scope(app, method.owner.source, method.body, cls, method.owner, names), method.body, method.params,
                method.types)


def calls(app, body, seen=None, _depth=0):
    """Every Call in a Body in the order written. A call of a method of the same class gives that method's calls
    after itself, with its parameters known where they were given; the same call again gives them no more,
    nor does one that is in seen, for a caller that asks for several Bodies of one class."""
    seen = set() if seen is None else seen
    source, scope, made = body.code.source, body.scope, {}
    for i in range(body.code.start, min(body.code.end, len(source.tokens))):
        if source.tokens[i].kind != "name" or source.text(i + 1) != "(" or source.text(i - 1).lower() in NO_CALL:
            continue
        name, on, after, own = source.text(i), None, None, None
        if source.text(i - 1) in MEMBER_OF:
            on, holder = "", source.text(i - 2)
            if source.text(i - 1) == "::":
                on = scope.class_named(holder) if source.tokens[i - 2].kind == "name" else ""
                own = holder.lower()
            elif holder == ")":
                after = made.get(i - 2)
            elif holder == "$this":
                own = "static"
        call = Call(name.lstrip("\\"), on, after, source.arguments(i + 1), scope)
        made[source.closer[i + 1]] = call
        yield call
        method = own_method(app, scope, own, name)
        if method and method.body:
            inner = called(app, scope.cls, method, scope, call.arguments)
            key = (method.owner.name, method.name, tuple(sorted(inner.scope.names.items())))
            if key not in seen and len(seen) < MOST_FOLLOWED and _depth < DEEPEST:
                seen.add(key)
                yield from calls(app, inner, seen, _depth + 1)


def own_method(app, scope, on, name):
    """The Method that `static::name()`, `self::` or `parent::` calls in a scope, or None. on: the word before `::`."""
    start = {"static": scope.cls, "self": scope.owner, "parent": scope.owner}.get(on)
    if on == "parent":
        start = start and start.parent and app.find(start.parent)
    return app.method(start, name) if start else None


def _given(app, scope, method, arguments, cls):
    """{variable: Values} for the parameters of a method that is called with these arguments."""
    names = {}
    for place, (name, default, _) in enumerate(method.params):
        given = argument(arguments, place, name)
        if given:
            names["$" + name] = scope.values(given)
        elif default:
            names["$" + name] = Scope(app, method.owner.source, default, cls, method.owner).values(default)
    return names


def value_of(arguments):
    """The Expr of the one argument of a call, without the name it may be given by, or None."""
    for source, a, b in arguments[:1]:
        named = b - a > 2 and source.tokens[a].kind == "name" and source.text(a + 1) == ":"
        return arguments[0]._replace(start=a + 2 * named)
    return None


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
