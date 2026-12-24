"""One PHP file: its tokens, the names it imports, and its classes. Stdlib only."""
import bisect
import re
from collections import namedtuple
from functools import cached_property

import phpcode
from pieces import VALUE

# kind: "name", "var", "string", "number" or "op". pieces: of a string, its (text, is a value) parts; None for one
# whose text is not read, a heredoc or a command. pos: its place in the file.
Token = namedtuple("Token", "kind text pos pieces", defaults=(None,))
# A stretch of tokens, from start up to end, in one file.
Expr = namedtuple("Expr", "source start end")
# name: without its $. default: an Expr, or None. types: as of a Method.
Param = namedtuple("Param", "name default types")
# Where a token stands. first: the start of its statement. question, colon, logic: the last `?`, `:` and `&&`, `||` or `??`
# in it before the token, -1 for none. outer: the `{` around it, or -1. branch: the token before its `case`, or before its
# arm of a `match`; None outside them.
Level = namedtuple("Level", "first question colon logic outer branch", defaults=(-1, -1, -1, -1, None))
# params: its Params. body: its Expr, None for an abstract one. owner: the Class it is written in. types: what it
# returns, [the full name of a class, or a built-in type in lower case].
Method = namedtuple("Method", "name params body owner types")

OPEN_TAG = re.compile(r"<\?(?:php\b|=)", re.I)
TOKEN = re.compile(r"\$\w+|\\?[^\W\d]\w*(?:\\[^\W\d]\w*)*|\d\w*(?:\.\d\w*)?|\?->|->|::|=>|\?\?=?|\.{3}|\.=|"
                   r"[=!]==?|<=>|[<>]=|&&|\|\||[-+*/%]=|\S")
PAIRS = {"(": ")", "[": "]", "{": "}"}
ESCAPE = re.compile(r"\\([\\'])")
ESCAPE_DOUBLE = re.compile(r'\\([\\"$])')
KINDS = ("class", "trait", "interface", "enum")
MEMBER_OF = ("->", "?->", "::")
MOST_CONDITIONS = 50  # that a token stands under, and blocks around it
ASSIGNS = ("=", ".=", "??=", "+=", "-=", "*=", "/=", "%=")
MODIFIERS = ("public", "protected", "private", "readonly", "var", "final", "abstract")
BUILT_IN = ("void", "never", "null", "bool", "false", "true", "int", "float", "string", "array", "iterable", "callable",
            "object", "mixed", "self", "static", "parent")


class Class:
    """A class, trait, interface or enum. name: in full. parent: the class it extends, in full, or None. traits: in
    full. constants, properties: {name: its Expr, None without a value}, enum cases with the constants. public: the
    names of the properties that anyone can set, those of the class itself left out. types: {the
    name of a property: what it holds, as the types of a Method}. methods: {name in lower case: Method}. at: the index of
    its name in the tokens of source, of the word `class` when it has none."""

    def __init__(self, name, source, parent, at, abstract):
        self.name, self.source, self.parent, self.at, self.abstract = name, source, parent, at, abstract
        self.traits, self.constants, self.properties, self.types, self.methods = [], {}, {}, {}, {}
        self.public = set()


class Source:
    """path: the file, relative to the project. tokens: of its code, without comments. closer: {the index of an opening
    bracket: that of the one that closes it}, opener the other way round. imports, functions: {short name in lower case:
    full name} of the classes and of the functions it imports. classes: {short name in lower case: Class}.
    anonymous: the first Class without a name that is no part of another one (`new class extends Component`), or None.
    """

    def __init__(self, text, path):
        self.path, self._text = path, text
        self.tokens, self._heredocs = _tokens(text)
        self._lines = [m.start() for m in re.finditer("\n", text)]
        self.closer, self.opener = _pairs(self.tokens)
        self.namespace, self.imports, self.functions = "", {}, {}
        self.classes, self.anonymous = {}, None
        self._read()

    @cached_property
    def assigned(self):
        """The names of the properties that the code of the file sets: `$this->step++`, `static::$pages = […]`."""
        found = set()
        for i in range(2, len(self.tokens)):
            if self.text(i - 1) in MEMBER_OF and self.text(i - 2).lower() in ("$this", "self", "static"):
                after, before = (self.text(i + 1), self.text(i + 2)), (self.text(i - 4), self.text(i - 3))
                if after[0] in ASSIGNS or not {after, before}.isdisjoint((("+", "+"), ("-", "-"))):
                    found.add(self.text(i).lstrip("$"))
        return found

    def line(self, index):
        """The line of a token."""
        return bisect.bisect_left(self._lines, self.tokens[index].pos) + 1

    def written(self, start, end):
        """The code between two tokens as the file has it, on one line."""
        return " ".join(self._text[self.tokens[start].pos:self.tokens[end - 1].pos + len(self.text(end - 1))].split())

    def text(self, index):
        """What the token at index reads, "" outside the file."""
        return self.tokens[index].text if 0 <= index < len(self.tokens) else ""

    def strings(self):
        """The text of every string, a value in it as the code writes it."""
        return ["".join(text for text, _ in t.pieces) for t in self.tokens if t.pieces] + self._heredocs

    def skip(self, index):
        """The index after the token, or after the brackets it opens."""
        return self.closer.get(index, index) + 1

    def is_closure(self, index):
        """True when a function or an arrow function starts at index."""
        return self.text(index + (self.text(index).lower() == "static")).lower() in ("fn", "function")

    def find(self, start, end, *texts):
        """The first token between start and end, outside brackets, that reads one of texts; end without one."""
        while start < end:
            if self.tokens[start].kind != "string" and self.tokens[start].text in texts:
                return start
            start = self.skip(start)
        return end

    def expression(self, start, end):
        """The expression that starts at start and ends before end, a comma or a bracket opened before it."""
        stop = self.find(start, end, ";", ",")
        return Expr(self, start, next((i for i in range(start, stop) if self.opener.get(i, start) < start), stop))

    def chain(self, i):
        """The calls from the `::` or `->` at i on: [(index of the name, name in lower case, arguments)], and where the
        code goes on."""
        out = []
        while self.text(i) in MEMBER_OF and self.text(i + 2) == "(":
            out.append((i + 1, self.text(i + 1).lower(), self.arguments(i + 2)))
            i = self.skip(i + 2)
        return out, max(i, 1) if out else i + 1

    def conditions(self, start, i):
        """The conditions that the token at i stands under in a body that starts at start, the outermost first: [(the
        place of its branch, True for a branch that is taken when no other is)]. None for more than MOST_CONDITIONS."""
        out = []
        for _ in range(MOST_CONDITIONS):
            if i < start:
                return out[::-1]
            level = self._levels[i]
            first = max(level.first, start)
            word = self.text(first).lower()
            if level.question >= first:
                out.append((max(level.question, level.colon), level.colon > level.question))
            elif level.logic >= first:
                out.append((level.logic, False))
            if word in ("if", "elseif", "else", "for", "foreach", "while", "catch"):
                out.append((first, word == "else" and self.text(first + 1).lower() != "if"))
            if level.branch is not None and level.outer >= start:
                out.append((level.branch, self.text(level.branch + 1).lower() == "default"))
            i = level.outer
        return None

    @cached_property
    def _levels(self):
        """[the Level of each token]."""
        def head(i):  # the word before the parentheses before a `{`
            return self.text(self.opener.get(i - 1, 0) - 1).lower()

        found, level, open_ = [], Level(0), [(-1, None)]  # open_: the brackets around, each with the Level outside it
        for i, token in enumerate(self.tokens):
            text = token.text.lower() if token.kind in ("op", "name") else ""
            if i in self.opener:
                level = open_.pop()[1]
            direct = level.branch is not None and open_[-1][0] == level.outer  # in no other bracket of a branch
            if direct and text in ("case", "default"):
                level = level._replace(branch=i - 1)
            found.append(level)
            if i in self.closer:
                open_.append((i, level))
                if text == "{":
                    level = Level(i + 1, outer=i, branch=i if head(i) in ("match", "switch") else None)
            elif text in (";", "}"):
                level = Level(i + 1, outer=level.outer, branch=level.branch)
            elif direct and text == "," and head(level.outer) == "match":
                level = Level(i + 1, outer=level.outer, branch=i)
            elif text in ("?", ":", "&&", "||", "??"):
                level = level._replace(**{{"?": "question", ":": "colon"}.get(text, "logic"): i})
        return found

    @cached_property
    def indexed(self):
        """{the name of a variable: the places where the code goes on with a `[`}."""
        found = {}
        for i, token in enumerate(self.tokens):
            if token.kind == "var" and self.text(i + 1) == "[":
                found.setdefault(token.text, []).append(i)
        return found

    def split(self, start, end, separator=","):
        """The stretches between start and end that the separator divides, outside brackets; none that is empty."""
        out = []
        while start < end:
            stop = self.find(start, end, separator)
            if stop > start:
                out.append(Expr(self, start, stop))
            start = stop + 1
        return out

    def arguments(self, index):
        """The arguments between the parenthesis at index and the one that closes it."""
        return self.split(index + 1, self.closer[index])

    def resolve(self, name):
        """The full name of a class as this file writes it, without the first backslash."""
        if name.startswith("\\"):
            return name[1:]
        first, _, rest = name.partition("\\")
        if first.lower() == "namespace":
            return self._inside(rest)
        known = self.imports.get(first.lower())
        return known + name[len(first):] if known else self._inside(name)

    def _inside(self, name):
        return self.namespace + "\\" + name if self.namespace else name

    def _read(self):
        i, tokens = 0, self.tokens
        while i < len(tokens):
            word = tokens[i].text.lower() if tokens[i].kind == "name" and self.text(i - 1) not in MEMBER_OF else ""
            named = i + 1 < len(tokens) and tokens[i + 1].kind == "name"
            if word == "namespace" and named:
                self.namespace = tokens[i + 1].text
            elif word == "use" and self.text(i + 1) != "(":
                i = self._imports(i + 1)
            elif word == "class" and self._is_new(i):
                cls, i = self._class(i, "class@anonymous " + self.path)
                self.anonymous = self.anonymous or cls
            elif word in KINDS and named:
                cls, i = self._class(i + 1, self._inside(tokens[i + 1].text))
                self.classes[cls.name.rpartition("\\")[2].lower()] = cls
            i += 1

    def _imports(self, i):
        """Read a `use`, which starts at i: the index of its end."""
        end = self.find(i, len(self.tokens), ";")
        word, known = self.text(i).lower(), self.imports
        if word == "const":
            return end
        if word == "function":
            i, known = i + 1, self.functions
        for a, b in ((e.start, e.end) for e in self.split(i, end)):
            brace = next((k for k in range(a, b) if self.text(k) == "{"), None)
            if brace is None:
                self._import(known, "", a, b)
            else:
                prefix = self.text(a) + "\\"
                for part in self.arguments(brace):
                    self._import(known, prefix, part.start, part.end)
        return end

    def _import(self, known, prefix, a, b):
        name = (prefix + self.text(a)).lstrip("\\")
        alias = self.text(b - 1) if b - a == 3 and self.text(a + 1).lower() == "as" else name.rpartition("\\")[2]
        known[alias.lower()] = name

    def _is_new(self, i):
        """True when `new` stands before the word at i, attributes and `readonly` between them."""
        i -= 1
        while self.text(i) == "]" or self.text(i).lower() == "readonly":
            i = self.opener.get(i, 0) - 2 if self.text(i) == "]" else i - 1  # `#[…]`
        return self.text(i).lower() == "new"

    def _class(self, i, name):
        """(the class whose head starts at i, the index of its closing brace)."""
        body = self.find(i, len(self.tokens), "{")
        extends = next((k for k in range(i, body) if self.text(k).lower() == "extends"), None)
        abstract = "abstract" in (self.text(i - 2).lower(), self.text(i - 3).lower())
        cls = Class(name, self, self.resolve(self.text(extends + 1)) if extends else None, i, abstract)
        end = self.closer.get(body, len(self.tokens))
        j = body + 1
        while j < end:
            j = self._member(cls, j, end)
        return cls, end

    def _member(self, cls, j, end):
        """Read what starts at j in the body of a class: where to go on."""
        token, word = self.tokens[j], self.text(j).lower()
        if token.kind == "var":
            valued = self.text(j + 1) == "="
            stop = self.find(j, end, ";", ",", "{")
            before = next((k for k in range(j - 1, -1, -1) if self.tokens[k].kind != "name"
                           and self.text(k) not in "?|&"), -1)
            types = [t for t in self._types(before + 1, j) if t != "static"]
            if types:
                cls.types[token.text[1:]] = types
            cls.properties[token.text[1:]] = Expr(self, j + 2, stop) if valued else None
            words = {self.text(k).lower() for k in range(before + 1, j)}
            if "static" not in words and not words.isdisjoint(("public", "var")):
                cls.public.add(token.text[1:])
            return stop if self.text(stop) == "{" else stop + 1
        if token.kind != "name":
            return self.skip(j)
        if word == "function":
            return self._method(cls, j + 1, end)
        if word not in ("use", "const", "case"):
            return j + 1
        stop = self.find(j, end, ";", "{")
        if word == "use":
            cls.traits += [self.resolve(self.text(e.start)) for e in self.split(j + 1, stop)]
            return self.skip(stop)
        for part in self.split(j + 1, stop):
            equals = self.find(part.start, part.end, "=")
            cls.constants[self.text(equals - 1)] = Expr(self, equals + 1, part.end) if equals < part.end else None
        return stop + 1

    def _method(self, cls, j, end):
        j += self.text(j) == "&"
        name, params = self.text(j), j + 1
        after = self.skip(params)
        body = self.find(after, end, "{", ";")
        found = self.text(body) == "{"
        method = Method(name, self.parameters(params), Expr(self, body + 1, self.closer[body]) if found else None, cls,
                        self._types(after, body))
        cls.methods[name.lower()] = method
        if name.lower() == "__construct":  # which gives a property without a type the parameter of its name
            for param in method.params:
                cls.types.setdefault(param.name, param.types)
        return self.skip(body)

    def parameters(self, index):
        """The Params of the parenthesis at index."""
        out = []
        for part in self.arguments(index) if index in self.closer else ():
            equals = self.find(part.start, part.end, "=")
            at = next((i for i in range(part.start, equals) if self.tokens[i].kind == "var"), None)
            if at is not None:
                out.append(Param(self.text(at)[1:], Expr(self, equals + 1, part.end) if equals < part.end else None,
                                 self._types(part.start, at)))
        return tuple(out)

    def _types(self, start, end):
        """The types written between two tokens, modifiers and attributes left out."""
        out = []
        while start < end:
            word = self.text(start).lower()
            if self.tokens[start].kind == "name" and word not in MODIFIERS:
                out.append(word if word in BUILT_IN else self.resolve(self.text(start)))
            start = self.skip(start)
        return out


def closure_of(expr):
    """(parameters, the Expr of its body) of a function or an arrow function, or None."""
    source, a, b = expr
    if not source.is_closure(a):
        return None
    a += source.text(a).lower() == "static"
    word = source.text(a).lower()
    a += 2 if source.text(a + 1) == "&" else 1
    start = source.find(a, b, "=>" if word == "fn" else "{")
    return source.parameters(a), Expr(source, start + 1, b if word == "fn" else source.closer.get(start, b))


def as_written(expr):
    """An expression as the code has it, a string without its quotes, a function without its body."""
    source, a, b = expr
    if b - a == 1 and source.tokens[a].kind == "string" and source.tokens[a].pieces is not None:
        return "".join(text for text, _ in source.tokens[a].pieces)
    body = next((i for i in range(a, b) if source.text(i) == "{" and source.tokens[i].kind == "op"), b)
    return source.written(a, body if body > a else b)


def _tokens(text):
    """The Tokens of the code in a file, and the text of its heredocs with their first and last line."""
    tokens, heredocs, at = [], [], 0
    while True:
        tag = OPEN_TAG.search(text, at)
        if not tag:
            return tokens, heredocs
        php = phpcode.read(text, tag.end(), len(text))
        code, at = php.codes[-1], php.end
        i, heredoc = code.start, False
        for atom in code.atoms:
            tokens += _plain(text, i, atom.start)
            i, opening = atom.end, text[atom.start]
            if heredoc:  # its lines, up to the atom of its closing name, which shows nothing
                heredoc = bool(atom.pieces)
                heredocs[-1] += text[atom.start:atom.end]
            elif opening == "<":
                tokens.append(Token("string", "<<<", atom.start))
                heredocs.append(text[atom.start:atom.end])
                heredoc = not atom.pieces
            elif opening == "`":
                tokens.append(Token("string", "`", atom.start))
            elif opening in "'\"":
                escape = ESCAPE if opening == "'" else ESCAPE_DOUBLE
                parts = [(text[p.start:p.end], True) if p.shows == VALUE else
                         (escape.sub(r"\1", text[p.start:p.end]), False) for p in atom.pieces if p.end > p.start]
                tokens.append(Token("string", text[atom.start:atom.end], atom.start, parts))
        tokens += _plain(text, i, code.end)


def _plain(text, start, end):
    """The tokens of code without strings and comments."""
    for m in TOKEN.finditer(text, start, end):
        word = m.group(0)
        kind = "var" if word[0] == "$" and len(word) > 1 else "number" if word[0].isdigit() else \
            "name" if word[-1].isalnum() or word[-1] == "_" else "op"
        yield Token(kind, word, m.start())


def _pairs(tokens):
    """{opening bracket: closing one} and the reverse, by index. One that never closes goes on to the end."""
    closer, opener, stack = {}, {}, []
    for i, token in enumerate(tokens):
        if token.kind != "op":
            continue
        if token.text in PAIRS:
            stack.append(i)
        elif stack and token.text == PAIRS[tokens[stack[-1]].text]:
            opener[i] = stack.pop()
            closer[opener[i]] = i
    for i in stack:
        closer[i] = len(tokens)
    return closer, opener
