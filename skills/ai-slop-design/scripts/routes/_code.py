"""What the readers of route tables written in JavaScript or TypeScript share: where the tables are, and the Found they
make. Not a reader itself. Stdlib only."""
import re

from jscode import EXTS, Sources, String
from frontend import split_ext
from routes import Found, Route, Unread

# where a table is a test's or a story's, not the app's
HELPER = re.compile(r"(?:^|/)(?:__)?(?:tests?|testing|test[-_]?(?:utils?|helpers?|support)|mocks?|fixtures|stories|e2e|cypress"
                    r"|playwright)(?:__)?/|\.(?:test|spec|stories|story|e2e|cy)\.\w+$|(?:^|/)tests?[-_.]?utils?\.\w+$", re.I)
WRITTEN = 100  # characters of a route's own text in the inventory
MAX_ROUTES = 5000  # of a project, read and unread: functions that call one another can make a table without end


class Tables:
    """The route tables of a project, gathered into a Found. sources follows the values in them (jscode.py)."""

    def __init__(self, project):
        self.project = project
        self.sources = Sources(project.read, project.resolve)
        self.routes, self.layouts, self.unread = [], {}, {}  # unread: a dict for its order
        self._files, self._listed = set(), set()

    def scripts(self, *words):
        """The scripts that hold one of these words, so that no other is parsed. Those of tests and stories are left
        out: a table there is not the app's."""
        return [f for f in self.project.files if split_ext(f)[1] in EXTS and not HELPER.search(f)
                and any(word in self.project.read(f) for word in words)]

    def table(self, file):
        """Say that file holds a table, or a part of one."""
        self._files.add(file)

    def listed(self, read, at):
        """read(at), for a page in a table: the imports it follows are what the table lists, not what its file reaches."""
        self.sources.crossed = set()
        result = read(at)
        self._listed |= self.sources.crossed
        return result

    def route(self, names, pages, at, layouts, index=None):
        """Add the route that has these names and pages, declared at `at` and drawn inside layouts. index: its place among
        the routes, for one read after those below it."""
        routes = [Route(name, pages, at.path, self.line(at)) for name in names]
        index = len(self.routes) if index is None else index
        self.routes[index:index] = routes
        for f in layouts:
            self.layouts.setdefault(f, set()).update(names)

    def miss(self, at, reason, route=None):
        """Add a route that cannot be read, declared at `at`. route: its name, when it has one."""
        if len(self.unread) < MAX_ROUTES:
            self.unread[Unread(route or self.written(at), at.path, self.line(at), reason)] = None

    def full(self):
        return len(self.routes) + len(self.unread) >= MAX_ROUTES

    def line(self, at):
        return self.sources.module(at.path).line(at.node.start)

    def written(self, at):
        text = at.node.value if isinstance(at.node, String) else self.sources.module(at.path).source(at.node)
        text = " ".join(text.split())
        return text if len(text) <= WRITTEN else text[:WRITTEN - 1] + "…"

    def found(self):
        tables = {}
        for f in self._files | {f for f, _ in self._listed}:
            reached = {self.project.resolve(spec, f) for spec in self.sources.module(f).imports()} - {None, f}
            tables[f] = {t for t in reached if (f, t) not in self._listed}
        return Found(self.routes, self.layouts, {}, list(self.unread), tables)
