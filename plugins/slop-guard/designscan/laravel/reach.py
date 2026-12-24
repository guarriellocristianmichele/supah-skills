"""What a Blade template and a class of the project lead to without an import: the templates, components, classes and
entry files they name. Stdlib only.

of_template() and of_class() answer for one of each and follow nothing further: the import graph goes on from every file
they give. A name that the code computes, and one that is not of the project, leads nowhere."""
import posixpath
import re

import blade
from frontend import pascal
from inside import below
from laravel.app import Scope
from laravel.filament import is_linked, kind
from laravel.handlers import Body, argument, of_method
from laravel.php import MEMBER_OF, Expr, Source
from laravel.returns import returned_exprs, views_of
from laravel.views import drawn, named, shown
from laravel.words import kebab

# a directive -> the places of its arguments that name a view
VIEW_AT = {"extends": (0,), "component": (0,), "include": (0,), "includeif": (0,), "includeisolated": (0,),
           "includewhen": (1,), "includeunless": (1,), "each": (0, 3)}
FIRST_OF = ("extendsfirst", "componentfirst", "includefirst")  # a list, of which Laravel takes the first that exists
TAG = re.compile(r"<\s*(x|livewire)[-:]([^\s/>\"'=]+)")
# a tag that holds the name of a component of Livewire in an attribute, its attributes read as one run
NAMED_TAG = re.compile(r"""<\s*livewire[-:](?:is|dynamic-component)(?=[\s/>])((?:[^>"']|"[^"]*"|'[^']*')*)""")
NAMING = re.compile(r"""(?<![\w:-])(?:component|is)=(?:"([^"]*)"|'([^']*)')""")
NAME = re.compile(r"[\w\-:.]+", re.A)  # a tag with a value in its name has another letter
NO_COMPONENT = re.compile(r"x (?:slot(?::.*)?)|livewire (?:slot|styles|scripts|is|dynamic-component)")
INLINE = re.compile(r"<\s*(?:x|livewire)[-:]|@\w")  # in a string of code that holds a template
VITE_CONFIG = re.compile(r"vite\.config\.\w+")


class Reach:
    """files: the project's frontend files. livewire: its Livewire. What a method gives is a set of files."""

    def __init__(self, app, files, livewire):
        self.app, self.files, self.livewire = app, set(files), livewire
        folders = [posixpath.dirname(f) for f in files if VITE_CONFIG.fullmatch(posixpath.basename(f))]
        self._vite_roots = ["", *folders]
        self._components = app.namespaces[0] + "View\\Components\\"

    def edges(self, read):
        """{file: the files it leads to} for each template and PHP file. read(file): its text."""
        found = {f: self.of_template(read(f)) for f in self.files if f.endswith(blade.EXT)}
        for f, source in ((f, self.livewire.code(f)) for f in found if "<?php" in read(f)):
            if source:
                found[f] |= self._of_php(source) | self._classes(source)
        found.update((f, self._of_php(self.app.source(f))) for f in self.files.difference(found)
                     if f.endswith(blade.PHP_EXT))
        return found

    def of_template(self, text):
        """The files that the text of a Blade template leads to: the views of its directives, its components, and the
        files it gives to @vite."""
        read, found = blade.read(text), set()
        shape, at, verbatim = [], 0, False
        for construct in read.constructs.values():  # by their place
            if not verbatim:
                shape.append(read.shape[at:construct.end])
                if construct.code:
                    found |= self._directive(construct.name, read.text[slice(*construct.code)])
            verbatim = construct.name == "verbatim" or verbatim and construct.name != "endverbatim"
            at = construct.end
        shape.append("" if verbatim else read.shape[at:])
        shape = "".join(shape)
        tags = {m.groups() for m in TAG.finditer(shape)}
        tags.update(("livewire", a or b) for m in NAMED_TAG.finditer(shape) for a, b in NAMING.findall(m.group(1)))
        for kind, name in tags:
            if NAME.fullmatch(name) and not NO_COMPONENT.fullmatch(kind + " " + name):
                found |= self.component(name) if kind == "x" else self.embedded(name)
        return found

    def of_class(self, cls):
        """The files that a class leads to: the views it names, its own methods and those it inherits read, the one its
        render() gives or Laravel's convention gives a view component, what the templates in its strings lead to, and
        the classes it uses."""
        found, seen, family = set(), set(), list(self.app.lineage(cls))
        if not self.app.method(cls, "render"):  # by a class of Filament, which every page, widget and field extends
            found |= self._views([drawn(self.app, cls, "getView", "view")])
            if kind(self.app, cls):
                found |= self._views([drawn(self.app, cls, "getLayout", "layout")])
        for name in {name for each in family for name in each.methods}:
            body = of_method(self.app, cls, name)
            if body:
                found |= self._views(named(self.app, body, self.livewire.view, seen))
                found |= self._rendered(body) if name == "render" else set()
        if not found and cls.name.startswith(self._components):
            words = cls.name[len(self._components):].split("\\")
            found |= self.view("components." + ".".join(map(kebab, words)))
        found.add(self.livewire.by_convention(cls))
        for each in family:
            if each is cls or each.source.path not in self.files:
                for text in filter(INLINE.search, each.source.strings()):
                    found |= self.of_template(text)
                found |= self._classes(each.source)
            else:
                found.add(each.source.path)
        return found - {cls.source.path, None}

    def view(self, name):
        """The template of a view."""
        return {self.livewire.view(name)} - {None}

    def embedded(self, name):
        """The files of the Livewire component that a template embeds by its name or its class."""
        component = self.livewire.component(name)
        return component.files if component else set()

    def component(self, name):
        """The class of the component that a tag names, or its template when it has none."""
        placed = {self.livewire.anonymous(name)} - {None}
        if "::" in name:
            return placed
        last = name.rpartition(".")[2]
        cls = self._components + "\\".join(map(pascal, name.split(".")))
        view = "components." + name
        return self.class_named(cls) or self.class_named(cls + "\\" + pascal(last)) or \
            self.view(view) or self.view(view + ".index") or self.view(view + "." + last) or placed

    def class_named(self, name):
        """The file of a class by its full name."""
        cls = self.app.find(name)
        return {cls.source.path} & self.files if cls else set()

    def _of_php(self, source):
        """What a PHP file leads to: what its classes do, or the views named in one that has none."""
        if not source:
            return set()
        classes = [*source.classes.values(), *filter(None, [source.anonymous])]
        if classes:
            return set().union(*map(self.of_class, classes))
        code = Expr(source, 0, len(source.tokens))
        return self._views(named(self.app, Body(Scope(self.app, source, code), code, ()), self.livewire.view))

    def _views(self, values):
        """The templates of several Values."""
        return set().union(*(self.view(name) for each in values for name in each.strings))

    def _rendered(self, body):
        """The templates that a render() gives: a view, or its name as a string."""
        page = shown(self.app, body, self.livewire.view, of_error=True)
        return self._views([*(page or ()), *map(body.scope.values, returned_exprs(body.code))])

    def _directive(self, name, code):
        """The files that a directive with these arguments leads to."""
        if name not in VIEW_AT and name not in FIRST_OF and name not in ("vite", "livewire"):
            return set()
        source = Source("<?php [%s\n];" % code, "")
        given, scope = source.arguments(0), Scope(self.app, source)
        if name in VIEW_AT:
            exprs = [argument(given, place, "view" if place < 2 else "empty") for place in VIEW_AT[name]]
            names = [n for e in exprs if e for n in scope.values(e).strings]
            return set().union(*(self.view(n) or self.class_named(n) for n in names))
        if not given:
            return set()
        if name == "livewire":
            return set().union(*map(self.embedded, scope.values(given[0]).strings))
        if name == "vite":
            return set().union(*map(self._entry, scope.strings(given[0]).strings))
        return self._views([views_of(scope, given[0], self.livewire.view)])

    def _entry(self, path):
        """The file that @vite names, from the root of Vite: the project, or a folder with a config of its own."""
        places = (below(posixpath.join(root, path)) for root in self._vite_roots)
        return {next((p for p in places if p in self.files), None)} - {None}

    def _classes(self, source):
        """The files of the classes that the code of a file uses. An import alone is no use. A controller, a component
        that is a page, and a page or resource of Filament are named to link to them."""
        names, i = set(), 0
        while i < len(source.tokens):
            word, before = source.text(i), source.text(i - 1)
            if word.lower() == "use" and before != ")":  # an import, or a trait, which is in the lineage
                i = source.skip(source.find(i, len(source.tokens), ";", "{"))
                continue
            if source.tokens[i].kind == "name" and before not in MEMBER_OF and \
                    (source.text(i + 1) != "(" or before.lower() == "new"):
                names.add(source.resolve(word))
            i += 1
        used = {name for name in names - self.livewire.shown if "\\Controllers\\" not in name}
        return set().union(*(self.class_named(name) for name in used if not is_linked(self.app, name)))
