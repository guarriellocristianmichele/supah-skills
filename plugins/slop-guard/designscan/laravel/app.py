"""A Laravel project: its files, its classes by name, and what an expression in its code says. Stdlib only."""
import json
import os
import posixpath
import re
from collections import namedtuple
from functools import lru_cache

from inside import below, inside
from laravel.php import MEMBER_OF, Expr, Source

# strings: what an expression can be, in the order written. whole: False when it can be something else too.
Values = namedtuple("Values", "strings whole")
UNKNOWN = Values((), False)
ROOT = "\0"  # stands for the project's folder at the start of a path that an expression builds
# How far code is followed, so that a file made to never end does: strings one expression can be, characters of one of
# them, and expressions, calls or groups in one another
MOST_VALUES, LONGEST, DEEPEST = 50, 10000, 20
FOLDERS = {"base_path": "", "app_path": "app", "resource_path": "resources", "config_path": "config",
           "database_path": "database", "public_path": "public", "storage_path": "storage"}
INTERPOLATED = re.compile(r"\{?\$\{?(\w+)(?:->(\w+))?\}?")
# a version in a constraint, with the sign that leaves it out: `<4.0` allows 3, `<4.5` allows 4
VERSION = re.compile(r"(!=|<(?!=))?\s{0,9}(?<![\w.])v?(\d{1,3})((?:\.\d+)*)")
STATEFUL = re.compile(r"(?:^|\\)(?:Livewire|Filament)")  # in the name of a parent that makes a class a component
CASTS = ("string", "int", "array", "bool")


class Budget:
    """How much code is followed: up to most steps for one statement, and up to ten times that in all. So a statement made
    to never end leaves the others their own."""

    def __init__(self, most):
        self.most, self.left, self.whole = most, most, 10 * most

    def spend(self):
        """Take a step, False when none is left."""
        self.left, self.whole = self.left - 1, self.whole - 1
        return self.left >= 0 and self.whole >= 0

    def renew(self):
        """Begin another statement."""
        self.left = self.most


class App:
    """root: its folder. Every path is relative to it, and one that leads out of it is of nothing (inside.py). The classes come from Composer's PSR-4 map, so a class of a package is not found."""

    def __init__(self, root):
        self.root = root
        self._folders, self._sources = {}, {}
        self._classes, self._bases, self._changes = {}, {}, {}
        self.providers = None  # once routing.providers() was asked for them
        self.constants = {}  # (the class asked, the one that holds it, name) -> the Values it was read as
        composer = self._json("composer.json")
        self.packages = _object(composer, "require")  # {name: version} of those the project depends on
        self.psr4 = self._psr4(_object(_object(composer, "autoload"), "psr-4").items())
        self.namespaces = [name for name, folders in self.psr4 if "app" in folders] or ["App\\"]  # those of app/

    def _json(self, path):
        try:
            return json.loads(self._read(path))
        except (ValueError, RecursionError):
            return {}

    def _read(self, path):
        """The text of a file, "" when there is none."""
        try:
            full = inside(self.root, path)
            if full:
                with open(full, encoding="utf-8-sig", errors="replace") as f:
                    return f.read()
        except OSError:
            pass
        return ""

    def _psr4(self, declared):
        """[(namespace, its folders)], the longest namespace first."""
        found = [(name, [below(f) for f in (folders if isinstance(folders, list) else [folders])
                         if isinstance(f, str) and below(f)]) for name, folders in declared]
        return sorted(found, key=lambda item: -len(item[0]))

    def listing(self, folder):
        """The names in a folder, none when there is no such folder."""
        if folder not in self._folders:
            full = inside(self.root, folder)
            try:
                self._folders[folder] = set(os.listdir(full) if full else ())
            except OSError:
                self._folders[folder] = set()
        return self._folders[folder]

    def has(self, path):
        """True for a file or folder of the project in the letter case it is written in, so that every machine finds
        the same ones."""
        if path in ("", "."):
            return True
        folder, name = posixpath.split(path)
        return name not in ("", "..") and name in self.listing(folder) and self.has(folder)

    def source(self, path):
        """The Source of a PHP file, or None when there is none."""
        if path not in self._sources:
            text = self._read(path) if self.has(path) else ""
            self._sources[path] = Source(text, path) if text else None
        return self._sources[path]

    def files(self, folder, ending):
        """The files below a folder whose name ends so, hidden folders and packages left out, in order."""
        out = []
        for name in sorted(self.listing(folder)):
            path = posixpath.join("" if folder == "." else folder, name)
            if name.endswith(ending):
                out.append(path)
            elif "." not in name and name not in ("vendor", "node_modules"):
                out += self.files(path, ending)
        return out

    def find(self, name):
        """The Class of a full name, or None when it is not one of the project."""
        if name not in self._classes:
            self._classes[name] = self._find(name)
        return self._classes[name]

    def _find(self, name):
        for namespace, folders in self.psr4:
            if not name.startswith(namespace):
                continue
            for folder in folders:
                path = below(posixpath.join(folder, name[len(namespace):].replace("\\", "/") + ".php"))
                source = path and self.source(path)
                cls = source and source.classes.get(name.rpartition("\\")[2].lower())
                if cls and cls.name == name:
                    return cls
        return None

    def lineage(self, cls):
        """The class, its traits, then its parent with the same, as far as the project holds them."""
        todo, seen = [cls], set()
        while todo:
            cls = todo.pop(0)
            if cls and cls.name not in seen:
                seen.add(cls.name)
                yield cls
                todo = [self.find(t) for t in cls.traits] + [cls.parent and self.find(cls.parent)] + todo

    def method(self, cls, name):
        """The Method of a class, its own or inherited, or None."""
        return next((c.methods[name.lower()] for c in self.lineage(cls) if name.lower() in c.methods), None)

    def property(self, cls, name):
        """(the Scope it is read in, its Expr or None without a value) of a property of a class, its own or inherited, or
        None."""
        for owner in self.lineage(cls):
            if name in owner.properties:
                default = owner.properties[name]
                return Scope(self, owner.source, default, cls, owner), default
        return None

    def changes(self, cls, name):
        """True for a property whose default is one value of several: a method sets it, or the browser can, as it can
        each public one of a component of Livewire."""
        if (cls, name) not in self._changes:
            stateful = STATEFUL.search(self.base(cls) or "")
            self._changes[cls, name] = any(name in each.source.assigned or stateful and name in each.public
                                           for each in self.lineage(cls))
        return self._changes[cls, name]

    def base(self, cls):
        """The full name of the nearest ancestor that is not in the project, or None."""
        below = []
        while cls and cls not in self._bases:
            self._bases[cls] = None  # for one that extends itself
            below.append(cls)
            parent = cls.parent and self.find(cls.parent)
            if not parent:
                self._bases[cls] = cls.parent
            cls = parent
        name = self._bases[cls or below[-1]]
        self._bases.update(dict.fromkeys(below, name))
        return name

    def version(self, package):
        """The major version of a package the project depends on, the one it is locked to first, or None."""
        locked = _object(self._json("composer.lock"), "packages", list)
        written = next((p.get("version") for p in locked if isinstance(p, dict) and p.get("name") == package), None)
        majors = [int(major) - (sign == "<" and not rest.strip(".0")) for sign, major, rest in
                  VERSION.findall(str(written or self.packages.get(package, ""))) if sign != "!="]
        return max(majors, default=None)


class Scope:
    """Where an expression stands: in a file, maybe in a method of the class cls written in owner, among variables
    whose values are known. names: {variable: Values}, the parameters a caller has filled. assigned: {variable: the
    Expr of each value it is given, None for one that is not read}."""

    def __init__(self, app, source, body=None, cls=None, owner=None, names=None):
        self.app, self.source, self.cls, self.owner = app, source, cls, owner or cls
        body = body or Expr(source, 0, len(source.tokens))
        self.assigned = _assignments(source, body.start, body.end)
        self.names, self._variables = dict(names or {}), {}

    def class_named(self, name):
        """The full name of a class as the code names it, self, static and parent included."""
        word = name.lower()
        if word in ("self", "static", "parent"):
            cls = self.cls if word == "static" else self.owner
            return "" if cls is None else (cls.parent or "") if word == "parent" else cls.name
        return self.source.resolve(name)

    def one(self, expr):
        """The one string an expression is, or None."""
        values = self.values(expr) if expr else UNKNOWN
        return values.strings[0] if values.whole and len(set(values.strings)) == 1 else None

    def path(self, expr):
        """The file of the project an expression names in full, relative to its root, or None."""
        value = self.one(expr)
        if value is None or not value.startswith(ROOT):
            return None
        return below(value[len(ROOT):].replace("\\", "/").lstrip("/"))

    def held(self, expr):
        """What a variable holds when it is given one value, else the expression itself."""
        for _ in range(DEEPEST):
            source, a, b = bare(expr)
            values = self.assigned.get(source.text(a), ()) if b - a == 1 else ()
            if len(values) != 1 or not values[0]:
                break
            expr = values[0]
        return expr

    def items(self, expr):
        """[(key Expr or None, value Expr)] of an array literal or of a variable that holds one, else None."""
        source, a, b = bare(self.held(expr))
        a += source.text(a).lower() == "array" and source.text(a + 1) == "("
        if source.text(a) not in ("[", "(") or source.closer.get(a) != b - 1:
            return None
        out = []
        for part in source.arguments(a):
            arrow = source.find(part.start, part.end, "=>")
            if arrow < part.end and not source.is_closure(part.start):
                out.append((Expr(source, part.start, arrow), Expr(source, arrow + 1, part.end)))
            else:
                out.append((None, part))
        return out

    def option(self, items, key):
        """The Expr an array literal holds under key, or None."""
        return next((value for name, value in reversed(items or ()) if name and self.one(name) == key), None)

    def strings(self, expr):
        """The Values of the strings in an array, or of the one string there is without an array."""
        items = self.items(expr)
        return self.values(expr) if items is None else union(self.values(value) for _, value in items)

    def values(self, expr, depth=0):
        """The Values an expression can be: a string, or null as "", and each branch of a condition."""
        source, a, b = bare(expr)
        if a >= b or depth > DEEPEST or source.is_closure(a) or source.text(a).lower() == "new":
            return UNKNOWN
        either = branches(expr)
        if either:
            return union(self.values(each, depth + 1) for each in either)
        out = Values(("",), True)
        for part in source.split(a, b, "."):
            more = self._operand(part, depth + 1)
            out = _joined(out, more)
        return out

    def _operand(self, expr, depth):
        """The Values of a part of an expression that no operator joins."""
        source, a, b = bare(expr)
        if a >= b:
            return UNKNOWN
        token = source.tokens[a]
        if b - a == 1:
            if token.kind == "string":
                return self._string(token, depth)
            if token.kind == "var":
                return self._variable(token.text, depth)
            word = token.text.lower()
            if word == "__dir__":
                return Values(("%s/%s" % (ROOT, posixpath.dirname(source.path)),), True)
            return Values((token.text,), True) if token.kind == "number" else Values(("",), True) if word == "null" \
                else UNKNOWN
        if (a, b) != tuple(expr[1:]):  # an operand in parentheses
            return self.values(Expr(source, a, b), depth)
        words = [source.text(i) for i in range(a, min(b, a + 5))]
        if len(words) == 3 and words[0] == "$this" and words[1] == "->":
            return self._property(words[2], depth)
        if words[1] == "::" and (len(words) == 3 or b - a == 5 and words[3:] == ["->", "value"]):
            return self._constant(words[0], words[2], depth)
        if source.opener.get(b - 1, -1) > a:
            return self._call(source, source.opener[b - 1], a, depth)
        return UNKNOWN

    def _string(self, token, depth):
        out = Values(("",), token.pieces is not None)
        for text, value in token.pieces or ():
            more = Values((text,), True)
            if value:
                name = INTERPOLATED.fullmatch(text)
                more = UNKNOWN if not name else self._variable("$" + name.group(1), depth) if not name.group(2) else \
                    self._property(name.group(2), depth) if name.group(1) == "this" else UNKNOWN
            out = _joined(out, more)
        return out if token.pieces is not None else UNKNOWN

    def _variable(self, name, depth):
        if name not in self._variables:
            self._variables[name] = UNKNOWN  # for a value made of the variable itself
            known = [self.names[name]] if name in self.names else []
            self._variables[name] = union(known + [self.values(e, depth + 1) if e else UNKNOWN
                                                   for e in self.assigned.get(name, ())])
        return self._variables[name]

    def _property(self, name, depth):
        scope, default = self.cls and self.app.property(self.cls, name) or (None, None)
        if not default:
            return UNKNOWN
        values = scope.values(default, depth)
        return values._replace(whole=False) if self.app.changes(self.cls, name) else values

    def _constant(self, name, constant, depth):
        name = self.class_named(name)
        if constant.lower() == "class":
            return Values((name,), True) if name else UNKNOWN
        found = self.cls if self.cls and self.cls.name == name else self.app.find(name)
        for cls in self.app.lineage(found) if found else ():
            if cls.constants.get(constant):
                key, value = (found.name, cls.name, constant), cls.constants[constant]
                if key not in self.app.constants:
                    self.app.constants[key] = UNKNOWN  # for one made of itself
                    self.app.constants[key] = Scope(self.app, cls.source, value, found, cls).values(value, depth)
                return self.app.constants[key]
        return UNKNOWN

    def _call(self, source, paren, start, depth):
        """The path a helper of Laravel or PHP gives: base_path('x'), app()->basePath('x'), dirname(__DIR__)."""
        name, arguments = source.text(paren - 1).lstrip("\\").lower(), source.arguments(paren)
        values = [self.values(e, depth + 1) for e in arguments]
        if name in ("realpath", "dirname") and values and paren - 1 == start:
            levels = int(values[1].strings[0]) if len(values) > 1 and values[1].strings and \
                values[1].strings[0].isdigit() else 1
            strings = values[0].strings
            for _ in range(levels if name == "dirname" else 0):
                strings = tuple(posixpath.dirname(s.rstrip("/")) for s in strings)
            return Values(strings, values[0].whole)
        if name in FOLDERS and paren - 1 == start:
            folder = FOLDERS[name]
        elif name == "basepath" and source.text(paren - 2) in MEMBER_OF:
            folder = ""
        else:
            return UNKNOWN
        below = values[0] if values else Values(("",), True)
        return Values(tuple("%s/%s/%s" % (ROOT, folder, s.lstrip("/")) for s in below.strings), below.whole)


def _object(value, key, kind=dict):
    """The object, or the list, that JSON holds under key, empty when there is none."""
    found = value.get(key) if isinstance(value, dict) else None
    return found if isinstance(found, kind) else kind()


def union(parts):
    """The Values that several Values are together; unknown when there are none."""
    strings, whole, some = {}, True, False  # strings: a dict for its order
    for part in parts:
        some = True
        strings.update(dict.fromkeys(part.strings))
        whole = whole and part.whole
    return Values(tuple(strings), whole and some)


def _joined(first, then):
    """The Values of two parts of one string."""
    if len(first.strings) * len(then.strings) > MOST_VALUES:
        return UNKNOWN
    strings = tuple(x + y for x in first.strings for y in then.strings)
    return UNKNOWN if any(len(s) > LONGEST for s in strings) else Values(strings, first.whole and then.whole)


def branches(expr):
    """The Exprs of which a condition gives one: `a ? b : c`, `a ?: b`, `a ?? b`, `match`. None for the rest."""
    source, a, b = bare(expr)
    question = source.find(a, b, "?")
    if question < b:
        colon = _colon(source, question + 1, b)
        first = Expr(source, a, question) if colon == question + 1 else Expr(source, question + 1, colon)
        return [first, Expr(source, colon + 1, b)]
    other = source.find(a, b, "??")
    if other < b:
        return [Expr(source, a, other), Expr(source, other + 1, b)]
    if source.text(a).lower() == "match" and source.text(a + 1) == "(":
        arms = source.closer[a + 1] + 1
        if source.closer.get(arms) == b - 1:
            arrows = [(source.find(arm.start, arm.end, "=>") + 1, arm.end) for arm in source.arguments(arms)]
            return [Expr(source, start, end) for start, end in arrows if start < end]
    return None


def bare(expr):
    """An expression without the parentheses around it and the cast before it."""
    source, a, b = expr
    while a < b and source.text(a) == "(":
        if source.closer[a] == b - 1:
            a, b = a + 1, b - 1
        elif source.closer[a] == a + 2 and source.text(a + 1).lower() in CASTS:
            a += 3
        else:
            break
    return Expr(source, a, b)


def _colon(source, start, end):
    """The colon of the condition whose question mark is before start."""
    depth = 0
    while start < end:
        text = source.text(start) if source.tokens[start].kind == "op" else ""
        if text == ":" and not depth:
            return start
        depth += {"?": 1, ":": -1}.get(text, 0)
        start = source.skip(start)
    return end


@lru_cache(None)
def _assignments(source, start, end):
    """{variable: the Expr of each value it is given between start and end, None for one that is not read}."""
    out = {}
    for i in range(start, min(end, len(source.tokens))):
        token = source.tokens[i]
        if token.kind != "var":
            continue
        after = source.text(i + 1)
        if after == "=" and source.text(i - 1) not in MEMBER_OF:
            out.setdefault(token.text, []).append(source.expression(i + 2, end))
        elif after in (".=", "??=") or source.text(i - 1).lower() in ("as", "&") or \
                source.text(i - 1) == "=>" and source.text(i - 3).lower() == "as":
            out.setdefault(token.text, []).append(None)
    return out
