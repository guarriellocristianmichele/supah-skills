"""The components of Livewire in a project, by the names and the classes that routes and templates give. Stdlib only.

A component is a class with a template, which its render() names or else Livewire's convention; one file that holds
both; a folder with a file for each; or a file of Volt. Where Livewire looks for them is in config/livewire.php and in
the calls that service providers make, with the defaults of its version for the rest. A route shows a component inside
a layout, which its template does not name.
"""
import itertools
import posixpath
import re
from collections import namedtuple

from frontend import pascal
from laravel import routing, views
from laravel.app import Scope, union
from laravel.filament import Screen
from laravel.handlers import argument, of_method
from laravel.php import MEMBER_OF
from laravel.returns import returned_exprs
from laravel.views import Answer, together
from laravel.words import kebab

# cls: its Class, or None for functions of Volt. template: the one it is written with, None when its class names one.
# files: the frontend files that it is written in.
Component = namedtuple("Component", "cls template files")

NEWEST = 4  # the version whose rules hold when the project does not tell its own
BROUGHT = {2: 2, 3: 3, 4: 3, 5: 4}  # version of Filament -> that of Livewire which it requires
CLASSES = {2: "App\\Http\\Livewire"}  # version -> the namespace of the classes, when it is not App\Livewire
LAYOUTS = {2: "layouts.app", 3: "components.layouts.app"}  # version -> the layout, when it is not layouts::app
VIEWS = "resources/views/"
VOLT = "Livewire\\Volt\\"
FACADES = ("Livewire", "Livewire\\Livewire", VOLT + "Volt")
LAYOUT = "Livewire\\Attributes\\Layout"
BOLT = "\u26a1"  # Livewire marks its files with it, and no name holds it
BOLTS = (BOLT, BOLT + "\ufe0e", BOLT + "\ufe0f", "")
BOLTED = re.compile(BOLT + "[\ufe0e\ufe0f]?")
OWN = re.compile(r"(?:^|\\)Livewire")  # in the name of a parent that makes a class a component
KEYS = ("class_namespace", "view_path", "component_locations", "component_namespaces", "component_layout", "layout")
# what service providers call -> its parameters
PARAMETERS = {"component": ("name", "class"), "addcomponent": ("name", "viewPath", "class"), "mount": ("paths",),
              "addlocation": ("viewPath", "classNamespace"), "addnamespace": ("namespace", "viewPath", "classNamespace")}
PARTS = (".php", ".js", ".css", ".global.css")  # beside the template in a folder
MOST_PLACES = 50  # folders and namespaces, each of which a name is looked up in


class Livewire:
    """files: the project's frontend files. panels: the handlers of the pages of Filament's panels, which are components
    too. shown: the names of the classes that a route shows as a page, once pages() was asked for them."""

    def __init__(self, app, files, panels):
        self.app, self.files, self.shown = app, files, set()
        self._screens = {each.files[-1]: each for each in panels if isinstance(each, Screen) and each.files}
        self.version = app.version("livewire/livewire") or next(filter(None, (
            BROUGHT.get(app.version(name)) for name in app.packages if name.startswith("filament/"))), NEWEST)
        self._found = {}
        new = self.version >= NEWEST
        self.view_path = VIEWS + "livewire"
        self._namespaces = [CLASSES.get(self.version, "App\\Livewire")]
        self._places = [VIEWS + "components", VIEWS + "livewire"] if new else []
        self._spaces = {"layouts": VIEWS + "layouts", "pages": VIEWS + "pages"} if new else {}
        self._class_spaces, self._aliases, self._registered, self._volt = {}, {}, {}, []
        self._layouts = [LAYOUTS.get(self.version, "layouts::app")]
        self._configured(app.source("config/livewire.php"))
        self._views = dict(self._spaces), self._places[:MOST_PLACES]  # what a provider adds is no place for views
        for source in routing.providers(app):
            self._provided(source)
        if "livewire/volt" in app.packages and not self._volt:
            self._volt = [self.view_path, VIEWS + "pages"]
        self._names = {cls: name for name, cls in reversed(self._aliases.items())}
        del self._places[MOST_PLACES:], self._namespaces[MOST_PLACES:], self._volt[MOST_PLACES:]

    # Where Livewire looks

    def _configured(self, source):
        """Read the project's configuration, whose keys replace the defaults."""
        end = len(source.tokens) if source else 0
        code = source.find(0, end, "return") if source else 0
        if code == end:
            return
        scope = Scope(self.app, source)
        items = scope.items(source.expression(code + 1, end))
        given = {name: scope.option(items, name) for name in KEYS}
        namespace = scope.one(given["class_namespace"])
        self._namespaces = [namespace.strip("\\")] if namespace else self._namespaces
        self.view_path = given["view_path"] and scope.path(given["view_path"]) or self.view_path
        places, spaces = (scope.items(given[key]) if given[key] else None for key in (
            "component_locations", "component_namespaces"))
        if places is not None:
            self._places = [p for p in (scope.path(value) for _, value in places) if p]
        if spaces is not None:
            pairs = [(scope.one(key), scope.path(value)) for key, value in spaces if key]
            self._spaces = {name: path for name, path in pairs if name and path}
        named = [scope.one(given[key]) for key in ("component_layout", "layout")]
        self._layouts = [n for n in (*(named if self.version >= NEWEST else named[1:]), *self._layouts) if n]

    def _provided(self, source):
        """Read what a service provider registers."""
        scope = Scope(self.app, source, cls=next(iter(source.classes.values()), None))
        for i, token in enumerate(source.tokens):
            method = source.text(i + 2).lower()
            if token.kind != "name" or source.text(i + 1) != "::" or source.text(i + 3) != "(" or \
                    method not in PARAMETERS or source.resolve(token.text) not in FACADES:
                continue
            arguments = source.arguments(i + 3)
            given = {name: expr for place, name in enumerate(PARAMETERS[method])
                     for expr in [argument(arguments, place, name)] if expr}
            if method == "mount":
                paths = scope.items(given["paths"]) or [(None, given["paths"])] if given else ()
                self._volt += filter(None, (self._mounted(scope, value) for _, value in paths))
                continue
            spaces = method == "addnamespace"
            name, cls, namespace = ((scope.one(given[key]) or "").strip("\\") if key in given else ""
                                    for key in ("namespace" if spaces else "name", "class", "classNamespace"))
            folder = scope.path(given["viewPath"]) if "viewPath" in given else None
            if method == "addlocation":
                self._places += filter(None, [folder])
                self._namespaces += filter(None, [namespace])
            for known, value in ((self._spaces if spaces else self._registered, folder),
                                 (self._class_spaces if spaces else self._aliases, namespace if spaces else cls)):
                if name and value:
                    known[name] = value

    def _mounted(self, scope, expr):
        """A folder that Volt::mount is given: a path, or that of the configuration."""
        return scope.path(expr) or \
            (self.view_path if "livewire.view_path" in expr.source.written(expr.start, expr.end) else None)

    # From a name to its files

    def component(self, name):
        """The Component of a name or of the full name of a class, or None when the project has none."""
        if name not in self._found:
            cls = self.app.find(name.lstrip("\\")) if "\\" in name else None
            self._found[name] = self._of_class(cls) if cls else None if "\\" in name else \
                self._named(BOLTED.sub("", name).replace("/", "."))
        return self._found[name]

    def _of_class(self, cls):
        return Component(cls, None, {cls.source.path} & self.files)

    def _named(self, name):
        space, _, inner = name.rpartition("::")
        if space:
            classes, places = (each.get(space) for each in (self._class_spaces, self._spaces))
            classes, places = [classes] if classes else [], [places] if places else []
        else:
            classes, places = self._namespaces, self._places
            if name in self._aliases:
                cls = self.app.find(self._aliases[name])
                return self._of_class(cls) if cls else None
        words = list(map(pascal, inner.split(".")))
        for namespace, more in itertools.product(classes, ([], ["Index"], words[-1:])):
            cls = self.app.find("\\".join([namespace, *words, *more]))
            if cls:
                return self._of_class(cls)
        registered = self._registered.get(name)
        if registered:
            return self._in_folder(registered) or self._in_file(registered)
        folder, _, last = inner.replace(".", "/").rpartition("/")
        forms = [prefix + bolt + base for prefix, base in (("", last), (last + "/", "index"), (last + "/", last))
                 for bolt in BOLTS]
        paths = [posixpath.join(place, folder, form) for place in places for form in forms]
        volt = [] if space else [posixpath.join(place, folder, last) for place in self._volt]
        return next(filter(None, itertools.chain(
            map(self._in_folder, paths), (self._in_file(path + ".blade.php") for path in paths),
            (self._of_volt(path + ".blade.php") for path in volt))), None)

    def _in_folder(self, folder):
        """The Component whose files lie in a folder, or None."""
        base = posixpath.join(folder, BOLTED.sub("", posixpath.basename(folder)))
        if base + ".blade.php" not in self.files or not self.app.has(base + ".php"):
            return None
        source = self.app.source(base + ".php")
        files = {base + ending for ending in (".blade.php", *PARTS)}
        return Component(source and source.anonymous, base + ".blade.php", files & self.files)

    def _in_file(self, path):
        """The Component that a template holds together with its class, or None."""
        source = self.app.source(path) if path in self.files else None
        return Component(source.anonymous, path, {path}) if source and source.anonymous else None

    def _of_volt(self, path):
        """The Component of a file of Volt, which holds a class or functions, or None."""
        return self._in_file(path) or (Component(None, path, {path}) if path in self.files else None)

    def code(self, file):
        """The Source of the PHP in a template that is a component, or None for another template."""
        source = self.app.source(file)
        if not source:
            return None
        volt = any(name.startswith(VOLT) for name in source.functions.values())
        return source if source.anonymous or volt else None

    # Views

    def view(self, name):
        """The template of a view, those included that lie where Livewire looks for components, or None."""
        return views.template(name, self.files) or self._located(name)

    def _located(self, name):
        space, _, inner = name.rpartition("::")
        spaces, places = self._views
        places = [spaces[space]] if space in spaces else [] if space else places
        return next(filter(None, (views.template(inner, self.files, place + "/") for place in places)), None)

    def anonymous(self, name):
        """The template of the Blade component that a tag names, where Livewire has Blade look for them, or None."""
        last = name.rpartition("::")[2].rpartition(".")[2]
        return next(filter(None, (self._located(name + more) for more in ("", ".index", "." + last))), None)

    def by_convention(self, cls):
        """The template of a component's class that has no render(), or None for another class."""
        if self.app.method(cls, "render") or not self._is_own(cls):
            return None
        name = self._names.get(cls.name)
        if name is None:
            name = cls.name
            for namespace in (*self._class_spaces.values(), *self._namespaces):
                if name.startswith(namespace + "\\"):
                    name = name[len(namespace) + 1:]
                    break
            words = [kebab(word) for word in name.split("\\")]
            name = ".".join(words[:-1] if self.version > 2 and words[1:] and words[-1] == "index" else words)
        path = self.view_path + "/" + name.replace(".", "/") + ".blade.php"
        return path if path in self.files else None

    # Pages

    def is_component(self, cls):
        """True for a class that Livewire can show as a page, one built on Filament's too."""
        return self._is_own(cls) or cls.name.startswith(tuple(n + "\\" for n in self._namespaces)) or \
            any((each.parent or "").startswith("Filament\\") for each in self.app.lineage(cls))

    def _is_own(self, cls):
        """True for a class whose parents end in one of Livewire, or of a package that has its name."""
        return any(OWN.search(each.parent or "") for each in self.app.lineage(cls))

    def pages(self, names):
        """The Answer of a route, for the Values of the component that it is given."""
        return together([Answer(reasons=() if names.whole else ("dynamic page",)), *map(self._page, names.strings)])

    def screen(self, screen):
        """The Answer for a page of a Filament panel."""
        pages = [f for f in dict.fromkeys(screen.files) if f in self.files]
        return Answer(pages, [f for f in screen.beside if f in self.files],
                      [] if pages else [screen.reason or "page not found"])

    def _page(self, name):
        found = self.component(name)
        if not found:
            return Answer(reasons=["handler not found" if "\\" in name else "page not found"])
        screen = found.cls and self._screens.get(found.cls.source.path)
        if screen:  # a route of its own leads to a page of a panel: one surface with two addresses
            return self.screen(screen)
        if found.template:
            templates, reasons = [found.template], []
        else:
            self.shown.add(found.cls.name)
            templates, reasons = self._templates(found.cls)
        return Answer(templates, sorted(found.files | self._layout(found)), reasons)

    def _templates(self, cls):
        """(the templates of a component's class, the reasons why some are not read)."""
        body = of_method(self.app, cls, "render")
        if not body:
            views_ = views.drawn(self.app, cls, "getView", "view").strings  # which a package's parent shows
            found = self.by_convention(cls) or next(filter(None, map(self.view, views_)), None)
            return ([found], []) if found else ([], ["page not found"])
        exprs = list(returned_exprs(body.code))
        shown = views.shown(self.app, body, self.view, of_error=True)
        values = shown.pages if shown else union(map(body.scope.values, exprs))
        found = [self.view(name) for name in values.strings]
        if not any(found) and any(e.source.tokens[e.start].kind == "string" and "<" in e.source.text(e.start)
                                  for e in exprs if e.start < e.end):  # the template is in the class
            found, values = list({cls.source.path} & self.files), values._replace(whole=True)
        reasons = ([] if values.whole else ["dynamic page"]) + (["page not found"] if None in found else [])
        found = list(dict.fromkeys(filter(None, found)))
        return found, reasons if found or reasons else ["dynamic page"]

    def _layout(self, component):
        """The files that a component is drawn in as a page: those of the layout it names, else of the usual one."""
        sources = [component.template and self.app.source(component.template)]
        if component.cls:
            sources = [each.source for each in self.app.lineage(component.cls)]
        given = [found for source in sources if source for found in self._given(source, component.cls)]
        given.sort(key=lambda item: not item[0])  # an attribute wins over a call
        usual = self._layouts if not component.cls or self._is_own(component.cls) else ()  # Filament has its own
        names = union(values for _, values in given[:1]).strings if given else usual
        files = filter(None, map(self._drawn, names))
        return set(files if given else itertools.islice(files, 1))

    def _given(self, source, cls):
        """[(True for an attribute, the Values of the layout)] that a file names: `#[Layout('…')]`, `->layout('…')`,
        `->extends('…')`, and `layout('…')` of Volt."""
        scope = Scope(self.app, source, cls=cls)
        for i, token in enumerate(source.tokens):
            if token.kind != "name" or source.text(i + 1) != "(":
                continue
            attribute = source.resolve(token.text) == LAYOUT and source.text(i - 1) in ("[", ",")
            called = source.text(i - 1) in MEMBER_OF and token.text.lower() in ("layout", "extends")
            if attribute or called or source.functions.get(token.text.lower()) == VOLT + "layout":
                name = argument(source.arguments(i + 1), 0, "name" if attribute else "view")
                if name:
                    yield attribute, scope.values(name)

    def _drawn(self, name):
        """The file of a layout: a view, or the class of a Blade component."""
        cls = self.app.find(name.lstrip("\\"))
        return self.view(name) or (cls.source.path if cls and cls.source.path in self.files else None)
