"""The elements of a page as a tree, for the usability rules of designscan.py: which holds which, which one a loop
repeats and which values it shows. Stdlib only.

textnodes.py finds the tags and the values; read() pairs the tags into Nodes and gives each its values. A loop is read
from the code between an element and what comes before it, `{orders.map((order) => (`, `{#each orders as order}` or
`@foreach ($orders as $order)`, or from the element's own `v-for`.
"""
import bisect
import re

from pieces import VALUE

OPTIONAL_END = {"li", "p", "tr", "td", "dt", "dd", "option"}  # HTML: the next one closes it
COMPARED = re.compile(r"""[=!]=\s*["'`]?\Z""")  # before a string that code compares with: variant === "card"
MAX_UP = 200  # elements above in which a closing tag looks for its own, so stray tags are read in linear time
MAX_OPEN = 50  # brackets and blocks around an element in which its loop is looked for
LITERAL = "[]"  # Node.loop of a list written where it is looped over, [{…}, {…}].map(
MAX_LABEL = 40  # characters of text around the values of a text node; more is a sentence

# what opens and closes in the code between two elements, strings and comments read over
CODE = re.compile(
    r"""'(?:\\.|[^'\\\n]){0,300}'|"(?:\\.|[^"\\\n]){0,300}"|/\*(?:.*?\*/|.*)|(?<!:)//[^\n]*"""
    r"""|(?:(?<![\w$.])(?P<list>[\w$]+)\s*|(?<=[},])\s*(?P<literal>\])\s*)?\??\.\s*(?P<map>(?:map|flatMap)\s*\()|(?P<bracket>[()])"""
    r"""|\{#each\s+(?P<each>[\w$.]*)|@fore(?:ach|lse)\s*(?=\(\s*(?P<foreach>\$?[\w$]*))|(?P<block>\{#\w+)"""
    r"""|(?P<end>\{/\w+|@endfore(?:ach|lse)\b)|(?P<without>\{:else\s*\}|@empty\b(?!\s*\())""", re.S)
V_FOR = re.compile(r"""(?<![\w:.-])v-for\s*=\s*["'][^"']*?\s(?:in|of)\s+([\w$.]*)""")


class Node:
    """An element. start, open_end: its opening tag. end: where it closes, None when it does not. parent: the element
    around it. slot: it sits in the opening tag of its parent, as an attribute's value. classes: its class strings.
    values: the (start, end) of each value it shows itself, not in an element it holds. loop: what the loop that
    repeats it goes through, LITERAL for a list written there, "" when it has no name, None without a loop."""

    __slots__ = ("name", "start", "open_end", "end", "parent", "slot", "classes", "values", "loop", "read", "opened")

    def __init__(self, name="", start=0, open_end=0, parent=None):
        self.name, self.start, self.open_end, self.parent = name, start, open_end, parent
        self.end, self.classes, self.values, self.loop = None, [], [], None
        self.slot = parent is not None and start < parent.open_end
        self.read, self.opened = open_end, []  # where the code between its elements is read from; what is open there

    def above(self, limit=MAX_UP):
        """The element and those around it, from the inside out, without the page itself."""
        node = self
        while node.parent and limit:
            yield node
            node, limit = node.parent, limit - 1

    def loop_at(self, text, pos):
        """The loop around what the element holds at pos, as Node.loop. The positions asked for go up."""
        for m in CODE.finditer(text, self.read, pos):
            kind, token = m.lastgroup, m.group(0)
            if m.group("map"):
                self.opened.append(("(", LITERAL if m.group("literal") else m.group("list") or ""))
            elif kind in ("each", "foreach"):
                self.opened.append(("{", m.group(kind)))
            elif kind == "block" or token == "(":
                self.opened.append((token[0], None))
            elif token == ")":
                if self.opened and self.opened[-1][0] == "(":
                    self.opened.pop()
            elif kind == "end":
                while self.opened and self.opened.pop()[0] != "{":
                    pass
            elif kind == "without" and self.opened:  # what an empty list shows instead
                self.opened[-1] = (self.opened[-1][0], None)
        self.read = max(self.read, pos)
        return next((name for _, name in reversed(self.opened[-MAX_OPEN:]) if name is not None), None)


def read(page, text, classes, constructs=()):
    """The Nodes of a textnodes.Page, in order. classes: every (pos, value) of a class string. constructs: those of a
    Blade template, whose @if … @else opens one of two tags."""
    nodes, root = [], Node()
    current, scopes, branches, tag_end = root, [], [], 0
    ends = {c.name for c in constructs if c.name.startswith("end")}
    for pos, _, event, what in sorted(_events(page, constructs), key=lambda e: e[:2]):
        if event == "scope":
            scopes.append(current)
        elif event == "leave":
            current = scopes.pop()
            current.read = max(current.read, pos)
        elif event == "value":
            current.values.append(what)
        elif event == "construct":
            if pos < tag_end:  # it decides on an attribute
                continue
            if what.name.startswith("end"):
                if branches:
                    branches.pop()
            elif what.name.startswith("else") or what.name in ("case", "default") or what.name == "empty" and not what.code:
                current = branches[-1] if branches else current
            elif "end" + what.name in ends:
                branches.append(current)
        elif what.kind == "close":
            for node in current.above():
                if node.name == what.name:
                    node.end, current = what.end, node.parent
                    current.read = max(current.read, what.end)
                    break
        else:
            tag_end = max(tag_end, what.end)
            if what.name in OPTIONAL_END and current.name == what.name:
                current.end, current = pos, current.parent
            node = Node(what.name, pos, what.end, current)
            nodes.append(node)
            if not node.slot:
                own = V_FOR.search(text, pos, what.end)
                node.loop = own.group(1) if own else current.loop_at(text, pos)
            if what.kind == "open":
                current = node
            else:
                node.end = current.read = what.end
    _give_classes(nodes, [(pos, value) for pos, value in classes if not COMPARED.search(text, max(0, pos - 12), pos)])
    return nodes


def _events(page, constructs):
    """(offset, order at that offset, what happens, its subject) for all that read() goes through."""
    for a, b in page.scopes:
        if a < b:
            yield from ((a, 1, "scope", None), (b, 0, "leave", None))
    starts = [t.start for t in page.tags]
    yield from ((t.start, 2, "tag", t) for t in page.tags)
    yield from ((c.start, 2, "construct", c) for c in constructs if c.name)
    for t in page.texts:
        if len(t.shown) - t.shown.count(VALUE) <= MAX_LABEL:
            for a, b in t.values:
                if bisect.bisect_left(starts, a) == bisect.bisect_left(starts, b):  # not an element in an expression
                    yield a, 3, "value", (a, b)


def _give_classes(nodes, classes):
    """Give each class string to the element whose opening tag holds it."""
    i = 0
    for pos, value in sorted(classes):
        while i < len(nodes) and nodes[i].start <= pos:
            i += 1
        for node in nodes[i - 1].above(20) if i else ():
            if pos < node.open_end:
                node.classes.append(value)
                break
