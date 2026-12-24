"""What an Angular project declares with @Component, @Directive and @NgModule: the files of a component, and the
components its template uses, found by their selectors. Not a reader itself. Stdlib only.

A template names a component by its selector, and what that means depends on what the component can see: the classes in
its own `imports`, or those of the module that declares it. Two components may share a selector, so only the ones in sight
are taken. A tag that no component in sight answers to is given to the only component of the project that has it.
"""
import re
from collections import namedtuple

from frontend import split_ext
from jscode import EXTS, Array, At, Call, Function, Member, Missing, Name, Other
from routes._code import HELPER

CORE, ROUTER = "@angular/core", "@angular/router"
KINDS = ("Component", "Directive", "NgModule")
MAX_LISTS = 20  # lists of classes in one another
# key: (file, start), which tells it from another class. options: what its decorator is given
Declared = namedtuple("Declared", "key kind options")

COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.S)
TAG = re.compile(r"<([A-Za-z][\w:.-]*)")
ATTRIBUTE = re.compile(r"""[\s/]*([^\s=<>/"'][^\s=<>/]*)(?:\s*=\s*("[^"]*(?:"|\Z)|'[^']*(?:'|\Z)|[^\s<>"']+))?""")
SELECTOR = re.compile(r"""\s*(?:(?P<comma>,)|:not\((?P<no>[^()]*)\)|\[\s*(?P<attr>[^\]=\s]+)\s*(?:=(?P<value>[^\]]*))?\]"""
                      r"""|\.(?P<cls>[\w-]+)|(?P<tag>\*|[\w-]+))""")


class Selector:
    """One alternative of a selector: an element, attributes and classes it needs, and what it must not be."""

    def __init__(self):
        self.tag, self.attributes, self.classes, self.excluded = None, [], [], []

    def index(self):
        """What to look an element up by: its tag, an attribute or a class of it."""
        if self.tag:
            return self.tag
        return "[" + self.attributes[0][0] if self.attributes else "." + self.classes[0] if self.classes else None

    def matches(self, tag, attributes, classes):
        return (self.tag in (None, tag) and all(name in attributes and value in (None, attributes[name])
                                                for name, value in self.attributes)
                and classes.issuperset(self.classes) and not any(s.matches(tag, attributes, classes) for s in self.excluded))


def selectors(text):
    """The alternatives of a selector as written: `app-card, button[appCard]:not([plain])`."""
    found, pos = [Selector()], 0
    while m := SELECTOR.match(text, pos):
        pos, last = m.end(), found[-1]
        if m.group("comma"):
            found.append(Selector())
        elif m.group("no") is not None:
            last.excluded += selectors(m.group("no"))
        elif m.group("attr"):
            value = m.group("value")
            last.attributes.append((m.group("attr"), value.strip().strip("\"'") or None if value else None))
        elif m.group("cls"):
            last.classes.append(m.group("cls"))
        elif m.group("tag") != "*":
            last.tag = m.group("tag")
    return found


def elements(template):
    """[(tag, {attribute: value}, its classes)] of a template, each kind once. A bound attribute has its plain name:
    `[item]`, `(saved)`, `[(open)]`, `*appIf`."""
    template, found, pos = COMMENT.sub(" ", template), {}, 0
    while m := TAG.search(template, pos):
        attributes, pos = {}, m.end()
        while a := ATTRIBUTE.match(template, pos):
            pos = a.end()
            value = a.group(2) or ""
            attributes[a.group(1).strip("[]()*")] = value.strip("\"'") if value[:1] in "\"'" else value
        found[m.group(1), tuple(attributes.items())] = m.group(1), attributes, set(attributes.get("class", "").split())
    return list(found.values())


class Classes:
    def __init__(self, project, sources):
        self.project, self.sources = project, sources
        self._files, self._listed, self._brought = {}, {}, {}

    def of(self, file):
        """{start: Declared} of the classes a file declares."""
        if file not in self._files:
            self._files[file] = found = {}
            if split_ext(file)[1] in EXTS and CORE in self.project.read(file):
                module = self.sources.module(file)
                for kind in KINDS:
                    for call in module.uses(kind, CORE):
                        node = module.decorated(call)
                        if node:
                            options = At(file, call.args[0]) if call.args else None
                            found[node.start] = Declared((file, node.start), kind, options)
        return self._files[file]

    def all(self, *kinds):
        """The classes of the project, but for those of its tests and stories."""
        return [d for f in self.project.files if not HELPER.search(f) for d in self.of(f).values() if d.kind in kinds]

    def declared(self, at):
        """The Declared of a class that sources.follow led to, or None when it is something else."""
        return self.of(at.path).get(at.node.start) if isinstance(at.node, Other) else None

    def option(self, declared, key):
        return declared.options and self.sources.member(declared.options, key)

    def parts(self, at, depth=0):
        """[(the item as written, its value)] of a list of classes, with those of the lists in it."""
        found = []
        for item in self.sources.items(at) if at and depth < MAX_LISTS else ():
            value = self.sources.follow(item)
            found += self.parts(value, depth + 1) if isinstance(value.node, Array) else [(item, value)]
        return found

    def listed(self, declared, key):
        """The classes in a list of a decorator, `imports` for one."""
        asked = declared.key, key
        if asked not in self._listed:
            self._listed[asked] = [d for _, value in self.parts(self.option(declared, key))
                                   if (d := self.declared(self._inner(value)))]
        return self._listed[asked]

    def _inner(self, at):
        """The class in `UiModule.forRoot()` or `forwardRef(() => Card)`."""
        node = at.node
        if isinstance(node, Call) and isinstance(node.callee, Member):
            return self.sources.follow(At(at.path, node.callee.object))
        if isinstance(node, Call) and isinstance(node.callee, Name) and node.args and isinstance(node.args[0], Function):
            value = self.sources.module(at.path).returned(node.args[0])
            return self.sources.follow(At(at.path, value)) if value else at
        return at

    def router_call(self, at):
        """The table given to RouterModule.forRoot() or forChild() in the call at `at`, or None when it is another call."""
        node = at.node
        if isinstance(node, Call) and node.args and isinstance(node.callee, Member) and node.callee.key in ("forRoot", "forChild"):
            to = self.sources.follow(At(at.path, node.callee.object)).node
            if isinstance(to, Missing) and to.source == ROUTER:
                return At(at.path, node.args[0])
        return None

    def tables(self, module):
        """The route tables a module brings: its own and those of the modules it imports, in order."""
        found, seen, todo = [], set(), [module]
        while todo:
            item = todo.pop()
            if isinstance(item, At):
                found.append(item)
            elif item.key not in seen:
                seen.add(item.key)
                if item.key not in self._brought:
                    parts = [self.router_call(value) or self.declared(self._inner(value))
                             for _, value in self.parts(self.option(item, "imports"))]
                    self._brought[item.key] = [p for p in parts if isinstance(p, At) or p and p.kind == "NgModule"]
                todo += reversed(self._brought[item.key])
        return found

    def _visible(self, listed):
        """{key} of the components and directives in a list, with those that the modules in it export."""
        found, seen, todo = set(), set(), list(listed)
        while todo:
            item = todo.pop()
            if item.kind != "NgModule":
                found.add(item.key)
            elif item.key not in seen:
                seen.add(item.key)
                todo += self.listed(item, "exports")
        return found

    def edges(self):
        """{file: {files}} from each component to its template, its styles, and the components its template uses."""
        shown = self.all("Component", "Directive")
        self.index, self.around = {}, {}
        for d in shown:
            self.sources.fresh()
            text = self.sources.string(at) if (at := self.option(d, "selector")) else None
            for selector in selectors(text or ""):
                self.index.setdefault(selector.index(), []).append((selector, d.key))
        self.index.pop(None, None)
        for module in self.all("NgModule"):
            declared = self.listed(module, "declarations")
            visible = self._visible(declared + self.listed(module, "imports")) if declared else ()
            for d in declared:
                self.around.setdefault(d.key, set()).update(visible)
        found = {}
        for d in shown:
            if d.kind == "Component":
                self.sources.fresh()
                found.setdefault(d.key[0], set()).update(self._reached(d))
        return found

    def _reached(self, component):
        file = component.key[0]
        urls = {key: self._files_at(component, key) for key in ("templateUrl", "styleUrl", "styleUrls")}
        used = [key[0] for template in self._templates(component, urls["templateUrl"])
                for key in self._used(component, elements(template))]
        return {f for f in [*sum(urls.values(), []), *used] if f != file}

    def _files_at(self, component, key):
        """The files a decorator names, relative to its own with or without `./`."""
        at = self.option(component, key)
        specs = [s for item in self.sources.items(at) if (s := self.sources.string(item))] if at else []
        files = [self.project.resolve(s if s.startswith((".", "/")) else "./" + s, at.path) for s in specs]
        return [f for f in files if f]

    def _templates(self, component, files):
        inline = self.option(component, "template")
        if not inline:
            return [self.project.read(f) for f in files]
        value = self.sources.follow(inline)
        text = self.sources.string(value)
        return [self.sources.module(value.path).source(value.node) if text is None else text]

    def _used(self, component, elements):
        """The keys of the components and directives that these elements stand for."""
        visible = self._visible(self.listed(component, "imports")) | self.around.get(component.key, set())
        found = set()
        for tag, attributes, classes in elements:
            looked = [tag, *("[" + a for a in attributes), *("." + c for c in classes)]
            fit = {key: selector.tag for by in looked for selector, key in self.index.get(by, ())
                   if selector.matches(tag, attributes, classes)}
            seen = visible.intersection(fit)
            named = {key for key, its in fit.items() if its == tag}
            found |= seen or (named if "-" in tag and len(named) == 1 else set())
        return found
