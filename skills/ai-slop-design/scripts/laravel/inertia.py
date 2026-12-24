"""The pages of Inertia: the component of the frontend that `Inertia::render('Orders/Index')` shows. Stdlib only.

The script that calls createInertiaApp says where a name leads: `resolve` puts the path together or takes it from a
glob, `pages` names the folder. Without either it is `pages/` or `Pages/` beside that script, as Inertia's Vite plugin has it.
"""
import re
from functools import cached_property

from jscode import At, Function, Object, String
from laravel import views
from laravel.app import Scope
from routes._code import Tables

CLIENT = "createInertiaApp"
FOLDERS = ("./pages/", "./Pages/")
USUAL = "resources/js/app.js"  # where the client is, for a project that calls it out of sight
MIDDLEWARE = "Http\\Middleware\\HandleInertiaRequests"
ENDINGS = (".vue", ".tsx", ".jsx", ".svelte", ".ts", ".js", ".mjs")
MOST_CLIENTS, MOST_FORMS = 20, 10  # scripts that call createInertiaApp, and places where each looks for a page
LONGEST = 500  # characters of a path, or of a glob
PLACE = re.compile(r"(?:\.\.?|[@~])?/")  # what the path of a page starts with
GLOB = re.compile(r"([^*{}]*/)(?:\*\*/)?\*([\w.]*)(?:\{([^*{}]*)\}([\w.]*))?")


class Pages:
    """Where the names of pages lead in a project. A name is looked up as written: what `resolve` changes in it first
    is not seen."""

    def __init__(self, app, project):
        self.app, self.project = app, project
        self.code = Tables(project)
        self.shown = {}  # page -> the scripts that show it
        self._answers = {}

    def page(self, name):
        """(the file of a page, None), or (None, why it has none)."""
        if name not in self._answers:
            self._answers[name] = self._page(name)
        return self._answers[name]

    def _page(self, name):
        found = {}
        if len(name) > LONGEST:
            return None, "page not found"
        for client, forms in self._clients.items():
            file = forms and self._file(name, forms)
            if file:
                found.setdefault(file, set()).add(client)
        if len(found) == 1:
            self.shown.update(found)
            return next(iter(found)), None
        # two apps have a page of this name, or an app changes the name
        return None, "dynamic page" if found or None in self._clients.values() else "page not found"

    def edges(self):
        """{page: the files around it}: the scripts that show it and the template they start in."""
        shell = views.template(self._root_view(), set(self.project.files)) if self.shown else None
        return {page: {*clients, shell}.intersection(self.project.files) for page, clients in self.shown.items()}

    def tables(self):
        """{script: what it imports without the pages}, for one that names each page it can show."""
        if not self.shown:
            return {}
        out, clients = {}, {f for f in self._clients if f in self.project.files}
        for script in clients | {script for forms in self._clients.values() for script, *_ in forms or ()} - {USUAL}:
            module = self.code.sources.module(script)
            reached = {self.project.resolve(spec, script) for spec in module.imports()} - {None, script}
            if not self.shown.keys().isdisjoint(reached):
                out[script] = reached - self.shown.keys()
        return out

    def _root_view(self):
        """The name of the template that every page is drawn in, "" when the project does not say it."""
        cls = next(filter(None, (self.app.find(namespace + MIDDLEWARE) for namespace, folders in self.app.psr4
                                 if "app" in folders)), None)
        value = cls and cls.properties.get("rootView")
        return Scope(self.app, cls.source, value, cls).one(value) or "" if value else "app"

    @cached_property
    def _clients(self):
        """{script that calls createInertiaApp: its forms}, None for forms that cannot be told. A form is (script, text
        before, text after): a name between the two is a path as that script imports it."""
        found = {}
        for f in self.code.scripts(CLIENT):
            calls = self.code.sources.module(f).calls(CLIENT)
            if calls and len(found) < MOST_CLIENTS:
                found[f] = self._forms(At(f, calls[0].args[0]) if calls[0].args else None, f)
        return found or {USUAL: self._folders(USUAL)}

    def _file(self, name, forms):
        for script, before, after in forms:
            for ending in ("",) if after.endswith(ENDINGS) else ENDINGS:
                file = self.project.resolve(before + name + after + ending, script)
                if file and file.endswith(ENDINGS):
                    return file
        return None

    def _folders(self, script, folders=FOLDERS, endings=("",)):
        """The forms of pages that lie in folders, up to MOST_FORMS."""
        return [(script, folder, ending) for folder in folders for ending in endings[:MOST_FORMS // len(folders)]
                if len(folder) + len(ending) <= LONGEST]

    def _forms(self, options, client):
        sources = self.code.sources
        resolve, pages = (options and sources.member(options, key) for key in ("resolve", "pages"))
        if resolve:
            return self._resolved(sources.follow(resolve), client)
        if not pages:
            return self._folders(client)
        path = pages
        endings = [""]
        if isinstance(sources.follow(pages).node, Object):
            if sources.member(pages, "transform"):
                return None
            path, extension = (sources.member(pages, key) for key in ("path", "extension"))
            endings = [sources.string(item) for item in sources.items(extension)] if extension else endings
        folder = sources.string(path) if path else None
        if path and folder is None or None in endings:
            return None
        return self._folders(client, FOLDERS if folder is None else [folder.rstrip("/") + "/"], endings)

    def _resolved(self, resolve, client):
        """The forms of a `resolve`: those in the function itself, else those in the file of what it calls or in the
        client's own, where any string may be about something else, with the usual folders after them."""
        sources, files = self.code.sources, [client]
        if isinstance(resolve.node, Function):
            forms = self._written(resolve.path, resolve.node.start, resolve.node.end)
            if forms:
                return forms
            value = sources.module(resolve.path).returned(resolve.node)
            files = [sources.follow(At(resolve.path, value)).path, client] if value else files
        forms = next(filter(None, (self._written(f, 0, None) for f in files)), [])
        return forms[:MOST_FORMS - len(FOLDERS)] + self._folders(client)

    def _written(self, path, start, end):
        """The forms that the strings between two positions of a file give: paths with one gap, or else globs. No
        more than MOST_FORMS, and none of a string too long to be a path: a list of endings multiplies what is around it."""
        module, gaps, globs = self.code.sources.module(path), [], []
        for node in module.texts(start, len(module.text) if end is None else end) if module else ():
            if len(gaps) == MOST_FORMS:
                break
            if isinstance(node, String):
                glob = GLOB.fullmatch(node.value) if len(node.value) <= LONGEST and PLACE.match(node.value) else None
                if glob:
                    folder, before, among, after = glob.groups()
                    globs += [(path, folder, before + each.strip() + (after or ""))
                              for each in (among or "").split(",")[:MOST_FORMS - len(globs)]]
                continue
            parts = [self.code.sources.string(At(path, part)) for part in node.parts]
            if parts.count(None) == 1 and PLACE.match(parts[0] or "") and sum(map(len, filter(None, parts))) <= LONGEST:
                gap = parts.index(None)
                gaps.append((path, "".join(parts[:gap]), "".join(parts[gap + 1:])))
        return gaps or globs
