"""Laravel: the routes its route files declare, each with the Blade templates its handler shows, and what
those lead to. What the source says is read by the laravel package; here it becomes a Found. Stdlib only."""
from laravel import routing, views
from laravel.app import App
from laravel.reach import Reach
from routes import Found, Route, Unread

NAME = "laravel"


def uses(project):
    return "laravel/framework" in App(project.root).packages


def read(project):
    app, files = App(project.root), set(project.files)
    found, unread, inside = [], [], []
    named = []  # (Declared, its pages, those beside them, the reasons why some are not read)
    for route in routing.read(app):
        if route.path is None:
            named.append((route, [], [], ["dynamic path"]))
        else:
            named += [(route, *shown) for shown in [_templates(app, files, route)] if shown]
    names = routing.names(route for route, *_ in named)
    for route, pages, beside, reasons in named:
        name = names.get((route.domain, route.path), route.written)
        if pages:
            found.append(Route(name, pages, route.file, route.line))
            inside.append((pages[0], beside))
        unread += [Unread(name, route.file, route.line, reason) for reason in reasons]
    edges = Reach(app, project.files).edges(project.read) if found else {}
    for page, beside in inside:
        edges.setdefault(page, set()).update(beside)
    return Found(found, edges=edges, unread=unread)


def _templates(app, files, route):
    """(the templates a route shows, those that its handler puts into them, the reasons why some are not read), or None
    for a route that shows no page."""
    handler = route.handler
    if isinstance(handler, routing.Shows):
        shown = views.Shown(handler.scope.values(handler.view), views.NOTHING)
    else:
        body = handler.body if isinstance(handler, routing.Closure) else handler and routing.find(app, handler)
        if not body:
            return [], [], ["handler not found"]
        shown = views.shown(app, body, of_error=route.verb == "fallback")
    if shown is None:
        return None
    pages, beside = ([views.template(name, files) for name in values.strings] for values in shown)
    reasons = ([] if shown.pages.whole else ["dynamic page"]) + (["page not found"] if None in pages else [])
    pages = list(dict.fromkeys(filter(None, pages)))
    return pages, [f for f in beside if f and f not in pages], reasons
