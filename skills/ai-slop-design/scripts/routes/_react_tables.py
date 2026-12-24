"""What the two readers of React Router's tables share: the walk through a table to its routes, and what a route shows.
Not a reader itself. Stdlib only."""
from collections import namedtuple

from jscode import At, Choice, Element, Function, Name
from routes._code import Tables

PACKAGES = "react-router", "react-router-dom", "react-router/dom"
NOTHING = "null", "undefined", "false", "true"
FIRST = 4  # values around a record of a table's first level: a call, a fragment, an array, and one inside them
MAX_DEPTH = 80  # routes inside one another, and elements around a page

# at: where the route is written. own: its path there or the call that makes it, or None. path: a string, None when it has
# none, or DYNAMIC
Node = namedtuple("Node", "at own path index shown children")
DYNAMIC = object()
# pages: the files of the innermost components. around: the other files on screen. reasons: why a page cannot be read.
# empty: there is an outlet or a redirect, which is no page
Shown = namedtuple("Shown", "pages around reasons empty", defaults=((), (), (), False))
UNKNOWN = Shown(reasons=("dynamic page",))


def is_from(sources, path, node, name):
    return sources.module(path).means(node, name, *PACKAGES)


def passes_on(sources, at):
    """True for a component that only redirects or only shows the routes below it."""
    returned = sources.module(at.path).returned(at.node) if isinstance(at.node, Function) else None
    values = sources.options(At(at.path, returned)) if returned else []
    drawn = [v for v in values if isinstance(v.node, Element)]
    return bool(drawn) and all(any(is_from(sources, v.path, v.node.name, name) for name in ("Navigate", "Outlet"))
                               for v in drawn) and all(v in drawn or getattr(v.node, "name", None) in NOTHING for v in values)


class Walker:
    """Reads tables into Nodes. A reader adds entry(value, inside): the Nodes of an object, an element or a call in a table,
    or None for one that is no route."""

    def __init__(self, project):
        self.project, self.tables = project, Tables(project)
        self.sources = self.tables.sources
        self.nested = 0  # routes around the place that is read

    def nodes(self, at, inside=()):
        """The routes a value stands for. inside: the values around it, so that a loop ends."""
        if not self.nested and len(inside) <= FIRST:
            self.tables.fresh()
        value = self.sources.follow(at)
        if value in inside or len(inside) > MAX_DEPTH or self.tables.full():
            return [self.unknown(at)]
        inside = (*inside, value)
        if isinstance(value.node, Choice):
            return [n for option in value.node.options for n in self.nodes(At(value.path, option), inside)]
        items = self.sources.items(value)
        if items != [value]:
            return [n for item in items for n in self.nodes(item, inside)]
        found = self.entry(value, inside)
        if found is None:
            return [] if isinstance(value.node, Name) and value.node.name in NOTHING else [self.unknown(at)]
        made = self.sources.called(at)  # a route that a function makes is written where that is called
        return [n._replace(own=made[0]) if made and n.at == value else n for n in found]

    def unknown(self, at):
        """A part of a table that cannot be read: a route whose path is not known."""
        self.tables.mark(at.path)
        self.tables.count()
        return Node(at, None, DYNAMIC, False, UNKNOWN, [])

    def route(self, at, own, path, index, shown, children, inside):
        """The Node of a route. children: the values that hold the routes below it. shown: a function that gives its Shown."""
        self.tables.mark(at.path)
        self.tables.count()
        node = Node(at, own, path, index, shown(), [])
        if self.tables.spent():
            return self.unknown(at)
        self.nested += 1
        try:
            return node._replace(children=[n for child in children for n in self.nodes(child, inside)])
        finally:
            self.nested -= 1
