"""Laravel: the routes its route files declare, each with the Blade templates or the page of Inertia its handler shows.
What the source says is read by the laravel package; here it becomes a Found. Stdlib only."""
from laravel import routing, views
from laravel.app import App
from laravel.inertia import Pages
from laravel.returns import COMPONENT, component
from routes import Found, Route, Unread

NAME = "laravel"


def uses(project):
    return "laravel/framework" in App(project.root).packages


def read(project):
    app, files = App(project.root), set(project.files)
    inertia = Pages(app, project)
    found, unread, edges = [], [], {}
    named = []  # (Declared, its pages, those beside them, the reasons why some are not read)
    for route in routing.read(app):
        if route.path is None:
            named.append((route, [], [], ["dynamic path"]))
        else:
            named += [(route, *shown) for shown in [_templates(app, files, inertia, route)] if shown]
    names = routing.names(route for route, *_ in named)
    for route, pages, beside, reasons in named:
        name = names.get((route.domain, route.path), route.written)
        if pages:
            found.append(Route(name, pages, route.file, route.line))
            if beside:
                edges.setdefault(pages[0], set()).update(beside)
        unread += [Unread(name, route.file, route.line, reason) for reason in reasons]
    for page, around in inertia.edges().items():
        edges.setdefault(page, set()).update(around)
    return Found(found, edges=edges, unread=unread, tables=inertia.tables())


def _templates(app, files, inertia, route):
    """(the templates and the pages of Inertia a route shows, the templates that its handler puts into them, the reasons
    why some are not read), or None for a route that shows no page."""
    handler = route.handler
    if isinstance(handler, routing.Shows):
        named = component([handler.view], handler.scope) if route.verb == "inertia" else handler.scope.values(handler.view)
        shown = views.Shown(named, views.NOTHING)
    else:
        body = handler.body if isinstance(handler, routing.Closure) else handler and routing.find(app, handler)
        if not body:
            return [], [], ["handler not found"]
        shown = views.shown(app, body, of_error=route.verb == "fallback")
    if shown is None:
        return None
    pages, reasons = {}, {} if shown.pages.whole else {"dynamic page": None}  # dicts for their order
    for name in shown.pages.strings:
        file, reason = inertia.page(name[len(COMPONENT):]) if name.startswith(COMPONENT) else \
            (views.template(name, files), "page not found")
        if file:
            pages[file] = None
        else:
            reasons[reason] = None
    beside = [views.template(name, files) for name in shown.parts.strings]
    return list(pages), [f for f in beside if f and f not in pages], list(reasons)
