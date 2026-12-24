"""What the readers of route tables written in JavaScript or TypeScript share: where the tables are, and the Found they
make. Not a reader itself. Stdlib only."""
import re

from jscode import EXTS, Sources, String
from frontend import split_ext
from routes import Found, Route, Unread

# where a table is a test's or a story's, not the app's
HELPER = re.compile(r"(?:^|/)(?:__)?(?:tests?|testing|test[-_]?(?:utils?|helpers?|support)|mocks?|fixtures|stories|e2e|cypress"
                    r"|playwright)(?:__)?/|\.(?:test|spec|stories|story|e2e|cy)\.\w+$|(?:^|/)tests?[-_.]?utils?\.\w+$", re.I)
MAX_SOURCE = 2000  # characters of the source that are looked at for it
WRITTEN = 100  # characters of a route's own text in the inventory
# of a project, read and unread: functions that call one another can make a table without end. Past it each record of a
# table's first level has LATE_ROUTES of its own, up to twice the limit, so that the plain ones after such a table are read
MAX_ROUTES, LATE_ROUTES = 5000, 100


def told_apart(parts):
    """(the files, why others cannot be read) of [(file, None) or (None, why)], each once."""
    return tuple(list(dict.fromkeys(part[i] for part in parts if part[i])) for i in (0, 1))


class Tables:
    """The route tables of a project, gathered into a Found. sources follows the values in them (jscode.py)."""

    def __init__(self, project):
        self.project = project
        self.sources = Sources(project.read, project.resolve)
        self.routes, self.layouts, self.unread = [], {}, {}  # unread: a dict for its order
        self._files, self._listed = set(), set()
        self._count, self._limit = 0, MAX_ROUTES

    def scripts(self, *words):
        """The scripts that hold one of these words, so that no other is parsed. Those of tests and stories are left
        out: a table there is not the app's."""
        return [f for f in self.project.files if split_ext(f)[1] in EXTS and not HELPER.search(f)
                and any(word in self.project.read(f) for word in words)]

    def fresh(self):
        """Before each record of a table's first level: one that went past the limits costs itself, not those after it."""
        self._limit = min(max(self._limit, self._count + LATE_ROUTES), 2 * MAX_ROUTES)
        self.sources.fresh()

    def count(self, routes=1):
        self._count += routes

    def full(self):
        """True past a limit: a record reached now is listed as unread, and what is in it is not looked at."""
        return self._count >= self._limit or self.spent()

    def spent(self):
        """True when values are not followed any more, so that what a record holds, or lacks, is not known."""
        return self.sources.steps > self.sources.limit

    def mark(self, file):
        """Say that file holds a table, or a part of one."""
        self._files.add(file)

    def listed(self, read, at):
        """read(at), for a page in a table: the imports it follows are what the table lists, not what its file reaches."""
        self.sources.crossed = set()
        result = read(at)
        self._listed |= self.sources.crossed
        return result

    def route(self, names, pages, at, layouts, index):
        """Add the route that has these names and pages, declared at `at` and drawn inside layouts. index: its place among
        the routes, for one read after those below it."""
        self.routes[index:index] = [Route(name, pages, at.path, self.line(at)) for name in names]
        self.around(layouts, names)

    def around(self, files, names):
        """Say that files are drawn around the routes with these names."""
        for f in files:
            self.layouts.setdefault(f, set()).update(names)

    def settle(self, names, pages, reasons, at, layouts, index, below=()):
        """Add what one record comes to: a route when it has a name and a page, and an unread one for each reason or for
        having no name. Nothing when a child answers at its address. below: the addresses the routes below it answer at,
        None among them for this one's own when that is not known."""
        if (names[0] if names else None) in below:
            return
        if names and pages:
            self.route(names, pages, at, layouts, index)
        for reason in reasons if names else ["dynamic path"] if pages or reasons else ():
            self.miss(at, reason, names[0] if names else None)

    def miss(self, at, reason, route=None):
        """Add a route that cannot be read, declared at `at`. route: its name, when it has one."""
        if len(self.unread) < 2 * MAX_ROUTES:
            self.unread[Unread(route or self.written(at), at.path, self.line(at), reason)] = None

    def line(self, at):
        return self.sources.module(at.path).line(at.node.start)

    def written(self, at):
        text = at.node.value if isinstance(at.node, String) else self.sources.module(at.path).source(at.node)
        short = " ".join(text[:MAX_SOURCE].split())
        return short if len(short) <= WRITTEN and len(text) <= MAX_SOURCE else short[:WRITTEN - 1] + "…"

    def imported(self, file):
        """The files of the project that a script imports, those a table in it lists too."""
        return {self.project.resolve(spec, file) for spec in self.sources.module(file).imports()} - {None, file}

    def found(self):
        tables = {f: {t for t in self.imported(f) if (f, t) not in self._listed}
                  for f in self._files | {f for f, _ in self._listed}}
        return Found(self.routes, self.layouts, {}, list(self.unread), tables)
