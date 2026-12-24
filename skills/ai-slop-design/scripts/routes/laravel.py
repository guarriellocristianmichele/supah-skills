"""Laravel: the routes its route files declare and the pages of its Filament panels, each with the Blade templates or
classes it shows, and what those lead to. What the source says is read by the laravel package; here it becomes a Found.
Stdlib only."""
from laravel import filament, routing, views
from laravel.app import App
from laravel.reach import Reach
from routes import Found, Route, Unread

NAME = "laravel"


def uses(project):
    return "laravel/framework" in App(project.root).packages


def read(project):
    app, files = App(project.root), set(project.files)
    shown, unread = [], []
    named = []  # (Declared, its pages, those beside them, the reasons why some are not read)
    declared = routing.read(app)
    own = {(route.domain, route.path) for route in declared if route.path is not None}
    declared += [route for route in filament.read(app) if (route.domain, route.path) not in own]  # registered first
    for route in declared:
        if route.handler == routing.LEADS_AWAY:
            continue
        if route.path is None:
            named.append((route, [], [], [getattr(route.handler, "reason", None) or "dynamic path"]))
        else:
            named += [(route, *shows) for shows in [_templates(app, files, route)] if shows]
    names = routing.names(route for route, *_ in named)
    for route, pages, beside, reasons in named:
        name = names.get((route.domain, route.path), route.written)
        if pages:
            shown.append((Route(name, pages, route.file, route.line), beside))
        unread += [Unread(name, route.file, route.line, reason) for reason in reasons]
    edges = Reach(app, project.files).edges(project.read) if shown else {}
    found = [route._replace(pages=_whole_first(route.pages, edges)) for route, _ in shown]
    for route, (_, beside) in zip(found, shown):
        edges.setdefault(route.pages[0], set()).update(beside)
    return Found(found, edges=edges, unread=unread)


def _whole_first(pages, edges):
    """The pages of a route, those that are a part of another one last: a handler may send a part alone to a script."""
    if len(pages) < 2:
        return pages
    held = {page: _held(page, edges) for page in pages}
    return sorted(pages, key=lambda page: any(page in held[p] and p not in held[page] for p in pages if p != page))


def _held(page, edges):
    """Every file that a template leads to, over the edges."""
    seen, todo = set(), [page]
    while todo:
        new = edges.get(todo.pop(), set()) - seen
        seen |= new
        todo += new
    return seen


def _templates(app, files, route):
    """(the templates a route shows, those that its handler puts into them, the reasons why some are not read), or None
    for a route that shows no page."""
    handler = route.handler
    if isinstance(handler, filament.Screen):
        pages = [f for f in dict.fromkeys(handler.files) if f in files]
        return pages, [f for f in handler.beside if f in files], [] if pages else [handler.reason or "page not found"]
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
