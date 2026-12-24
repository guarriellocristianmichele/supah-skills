"""The views a handler names, and their template files. Stdlib only."""
import itertools
from collections import namedtuple

from laravel.app import UNKNOWN, Values, union
from laravel.handlers import argument, calls, of_method
from laravel.returns import COMPONENT, INERTIA, SAME, component, returned, returned_exprs, views_of

# The Values of the views a route shows, a page of Inertia behind COMPONENT. parts: those its handler puts into them.
Shown = namedtuple("Shown", "pages parts")

# What a route leads to. pages: the files it shows, beside: those its handler puts into them or draws them in, reasons:
# why some are not read.
Answer = namedtuple("Answer", "pages beside reasons", defaults=((), (), ()))

FOLDER = "resources/views/"
ENDINGS = (".blade.php", ".php", ".css", ".html")  # what Laravel looks for, in its order
NOTHING = Values((), True)
ERRORS = "errors"  # Laravel's folder for the pages of errors
# a class whose static methods are those of the helper
FACADES = {prefix + name: name.lower() for prefix in ("", "Illuminate\\Support\\Facades\\")
           for name in ("View", "Response")}
FACADES.update(("Filament\\%s\\Components\\View" % part, "view") for part in ("Schemas", "Forms", "Infolists"))


def shown(app, body, find, of_error=False):
    """The Shown of a handler's Body, or None when what it returns is no page: JSON, a redirect, a file, plain text.
    Its pages are UNKNOWN when it returns something that cannot be followed. The page of an error that a handler names
    on its way to a page or a download is not what its route shows; of_error keeps it, for a fallback route. find: as of
    returned()."""
    def counts(values):
        return of_error or not values.strings or not all(map(_of_error, values.strings))

    result = returned(app, body, find)
    pages = [view for view in result.views if counts(view)]
    if not pages and result.settled:
        return None
    beside = [view for each in [body] + result.bodies for view in named(app, each, find) if counts(view)]
    if not pages:  # what it returns is not followed: the views that it names tell
        return Shown(union(beside) if beside else UNKNOWN, NOTHING)
    pages = union(pages)
    parts = tuple(name for name in union(beside).strings if name not in pages.strings and not name.startswith(COMPONENT))
    return Shown(pages, Values(parts, True))


def together(answers):
    """The Answer that several are for one route, each file and reason once."""
    pages, beside, reasons = (list(dict.fromkeys(itertools.chain(*parts))) for parts in zip(Answer(), *answers))
    own = set(pages)
    return Answer(pages, [file for file in beside if file not in own], reasons)


def _of_error(name):
    return name.replace("/", ".").split(".")[0] == ERRORS


def drawn(app, cls, getter, name):
    """The Values that a class of Filament gives by a method, or without one by the default of a property."""
    body = of_method(app, cls, getter)
    if body:
        return union(map(body.scope.values, returned_exprs(body.code)))
    scope, default = app.property(cls, name) or (None, None)
    return scope.values(default) if default else NOTHING


def named(app, body, find, seen=None):
    """The Values of every view that the code of a Body names, a page of Inertia behind COMPONENT. find: as of returned().
    seen: as of calls()."""
    for call in calls(app, body, seen):
        name, after = call.name.lower(), call.after
        helper = after.name.lower() if after and after.on is None and not after.arguments else FACADES.get(call.on)
        if name == "view" and (call.on is None or helper == "response" or call.on == "" and _of_filament(call)) or \
                name in ("make", "first") and helper == "view":
            expr = argument(call.arguments, 0, "views" if name == "first" else "view")
            if expr:
                yield views_of(call.scope, expr, find)
        elif call.arguments and (name == "inertia" and call.on is None or
                                 name == "render" and (SAME.get(call.on, call.on) == INERTIA or helper == "inertia")):
            yield component(call.arguments, call.scope)


def _of_filament(call):
    """True for a call in a file that uses Filament, whose fields, columns and actions take a view of the project."""
    return any(name.startswith("Filament\\") for name in call.scope.source.imports.values())


def template(name, files, folder=FOLDER):
    """The template of a view among files, the project's frontend files, or None. folder: where it lies."""
    if "::" in name or name.startswith(COMPONENT):  # of a package, or a page of Inertia
        return None
    path = folder + name.replace(".", "/")
    return next((path + ending for ending in ENDINGS if path + ending in files), None)
