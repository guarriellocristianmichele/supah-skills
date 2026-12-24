"""Laravel: the routes its route files declare and the pages of its Filament panels, each with the Blade templates, the
page of Inertia, the component of Livewire or the classes it shows, and what those lead to. What the source says is read
by the laravel package; here it becomes a Found. Stdlib only."""
from laravel import filament, routing, views
from laravel.app import App, Values
from laravel.inertia import Pages
from laravel.livewire import Livewire
from laravel.reach import Reach
from laravel.returns import COMPONENT, component
from routes import Found, Route, Unread

NAME = "laravel"


def uses(project):
    return "laravel/framework" in App(project.root).packages


def read(project):
    app, files = App(project.root), set(project.files)
    panels, loaded = filament.read(app)
    inertia, livewire = Pages(app, project), Livewire(app, files, [route.handler for route in panels])
    shown, unread = [], []
    named = []  # (Declared, its pages, those beside them, the reasons why some are not read)
    declared = routing.read(app, loaded)
    own = {(route.domain, route.path) for route in declared if route.path is not None}
    declared += [route for route in panels if (route.domain, route.path) not in own]  # registered first
    for route in declared:
        shows = _templates(app, livewire, inertia, route)
        if shows:
            unknown = [], [], [getattr(route.handler, "reason", None) or "dynamic path"]
            named.append((route, *(shows if route.path is not None else unknown)))
    names = routing.names(route for route, *_ in named)
    for route, pages, beside, reasons in named:
        name = names.get((route.domain, route.path), route.written)
        if pages:
            shown.append((Route(name, pages, route.file, route.line), beside))
        unread += [Unread(name, route.file, route.line, reason) for reason in reasons]
    edges = _edges(app, project, inertia, livewire) if shown else {}
    found = [route._replace(pages=_whole_first(route.pages, edges)) for route, _ in shown]
    for route, (_, beside) in zip(found, shown):
        edges.setdefault(route.pages[0], set()).update(beside)
    return Found(found, edges=edges, unread=unread, tables=inertia.tables())


def _edges(app, project, inertia, livewire):
    """{file: the files it leads to}. A page of Inertia that a template gives to @vite is only loaded sooner: the root
    template is around every page, and would tie them to that one."""
    edges = Reach(app, project.files, livewire).edges(project.read)
    edges = {file: reached - inertia.shown.keys() for file, reached in edges.items()}
    for page, around in inertia.edges().items():
        edges.setdefault(page, set()).update(around)
    return edges


def _whole_first(pages, edges):
    """The pages of a route, those that are a part of another one last: a handler may send a part alone to a script."""
    if len(pages) < 2:
        return pages
    held = {page: _held(page, edges) for page in pages}
    return sorted(pages, key=lambda page: any(page in held[p] and p not in held[page] for p in pages if p != page))


def _held(page, edges):
    """Every file that a page leads to, over the edges."""
    seen, todo = set(), [page]
    while todo:
        new = edges.get(todo.pop(), set()) - seen
        seen |= new
        todo += new
    return seen


def _templates(app, livewire, inertia, route):
    """(the templates and the pages of Inertia a route shows, the files that its handler puts into them or around them,
    the reasons why some are not read), or None for a route that shows no page."""
    handler = route.handler
    if handler == routing.LEADS_AWAY:
        return None
    if isinstance(handler, filament.Screen):
        return livewire.screen(handler)
    if handler and route.verb in ("livewire", "route"):
        return livewire.pages(handler.scope.values(handler.view))
    if isinstance(handler, routing.Shows):
        shown = views.Shown(component([handler.view], handler.scope) if route.verb == "inertia" else
                            handler.scope.values(handler.view), views.NOTHING)
    else:
        body = handler.body if isinstance(handler, routing.Closure) else handler and routing.find(app, handler)
        if not body:
            cls = isinstance(handler, routing.MethodRef) and routing.first(app, handler.classes)
            if cls and handler.name == "__invoke" and livewire.is_component(cls):
                return livewire.pages(Values((cls.name,), True))
            return [], [], ["handler not found"]
        shown = views.shown(app, body, livewire.view, of_error=route.verb == "fallback")
    if shown is None:
        return None
    pages, reasons = {}, {} if shown.pages.whole else {"dynamic page": None}  # dicts for their order
    for name in shown.pages.strings:
        file, reason = inertia.page(name[len(COMPONENT):]) if name.startswith(COMPONENT) else \
            (livewire.view(name), "page not found")
        if file:
            pages[file] = None
        else:
            reasons[reason] = None
    beside = [livewire.view(name) for name in shown.parts.strings]
    return list(pages), [f for f in beside if f and f not in pages], list(reasons)
