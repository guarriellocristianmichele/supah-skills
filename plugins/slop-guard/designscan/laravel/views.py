"""The views a handler names, and their template files. Stdlib only."""
from collections import namedtuple

from laravel.app import Values, union
from laravel.handlers import argument

# The Values of the views a handler shows. parts: those it renders to a string while it shows another one.
Shown = namedtuple("Shown", "pages parts")

FOLDER = "resources/views/"
ENDINGS = (".blade.php", ".php", ".css", ".html")  # what Laravel looks for, in its order
ERRORS = "errors"  # Laravel's folder for the pages of errors
# a class whose static methods are those of the helper
FACADES = {prefix + name: name.lower() for prefix in ("", "Illuminate\\Support\\Facades\\")
           for name in ("View", "Response")}


def shown(calls, of_error=False):
    """The Shown of a handler from its Calls, or None when it renders nothing. The page of an error that a handler
    names on its way to a page or a download is not what its route shows; of_error keeps it, for a fallback route."""
    views, to_string = [], set()
    for call in calls:
        expr = _view(call)
        if expr:
            views.append((call, call.scope.strings(expr)))
        if call.to_string:
            to_string.add(id(call))
        if call.name.lower() in ("render", "tohtml"):
            while call.after:
                call = call.after
                to_string.add(id(call))
    if not of_error:
        views = [v for v in views if not v[1].strings or not all(map(_of_error, v[1].strings))]
    pages = [values for call, values in views if id(call) not in to_string]
    parts = [values for call, values in views if id(call) in to_string]
    if not views:
        return None
    return Shown(union(pages), union(parts)) if pages else Shown(union(parts), Values((), True))


def _of_error(name):
    return name.replace("/", ".").split(".")[0] == ERRORS


def _view(call):
    """The Expr that names the view a Call renders, or None."""
    name, after = call.name.lower(), call.after
    helper = after.name.lower() if after and after.on is None and not after.arguments else FACADES.get(call.on)
    if name == "view" and (call.on is None or helper == "response") or name in ("make", "first") and helper == "view":
        return argument(call.arguments, 0, "views" if name == "first" else "view")
    return None


def template(name, files):
    """The template of a view among files, the project's frontend files, or None."""
    if "::" in name:  # of a package
        return None
    path = FOLDER + name.replace(".", "/")
    return next((path + ending for ending in ENDINGS if path + ending in files), None)
