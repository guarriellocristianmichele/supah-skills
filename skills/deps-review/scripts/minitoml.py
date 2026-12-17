"""TOML for the files deps-review reads (pyproject.toml, uv.lock, poetry.lock, uv.toml). Python 3.11+ has
tomllib and loads() uses it; Python 3.10 has none, so parse() reads the same documents: tables, arrays of
tables, dotted and quoted keys, strings of all four kinds, numbers, booleans, arrays and inline tables.
Dates and times stay strings, the one place parse() and tomllib differ. Stdlib only."""
import re

try:
    import tomllib
except ImportError:  # Python 3.10
    tomllib = None


class TOMLError(ValueError):
    pass


def loads(text):
    return tomllib.loads(text) if tomllib else parse(text)


def load(path):
    with open(path, encoding="utf-8") as f:
        return loads(f.read())


def parse(text):
    return _Parser(text).document()


_BARE = re.compile(r"[A-Za-z0-9_-]+")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}(?:[Tt ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:[Zz]|[+-]\d{2}:\d{2})?)?"
                   r"|\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?")
_NUMBER = re.compile(r"[+-]?(?:inf|nan)|0x[0-9A-Fa-f_]+|0o[0-7_]+|0b[01_]+"
                     r"|[+-]?[0-9_]+(?:\.[0-9_]+)?(?:[eE][+-]?[0-9_]+)?")
_ESCAPES = {"b": "\b", "t": "\t", "n": "\n", "f": "\f", "r": "\r", '"': '"', "\\": "\\", "e": "\x1b"}


class _Parser:
    def __init__(self, text):
        self.s = text.replace("\r\n", "\n")
        self.i = 0

    def error(self, message):
        raise TOMLError("%s at line %d" % (message, self.s.count("\n", 0, self.i) + 1))

    def peek(self):
        return self.s[self.i] if self.i < len(self.s) else ""

    def expect(self, token):
        if not self.s.startswith(token, self.i):
            self.error("expected %r" % token)
        self.i += len(token)

    def spaces(self):
        while self.peek() in (" ", "\t") and self.peek():
            self.i += 1

    def blank(self):
        """Spaces, newlines and comments, as between the items of an array."""
        while True:
            c = self.peek()
            if c and c in " \t\n":
                self.i += 1
            elif c == "#":
                end = self.s.find("\n", self.i)
                self.i = len(self.s) if end < 0 else end
            else:
                return

    def end_of_line(self):
        self.spaces()
        if self.peek() == "#":
            end = self.s.find("\n", self.i)
            self.i = len(self.s) if end < 0 else end
        if self.peek() not in ("\n", ""):
            self.error("expected the end of the line")

    @staticmethod
    def walk(table, keys):
        for key in keys:
            table = table.setdefault(key, {})
            if isinstance(table, list):
                table = table[-1]
            if not isinstance(table, dict):
                raise TOMLError("%s is not a table" % key)
        return table

    def document(self):
        root = {}
        current = root
        while True:
            self.blank()
            if self.i >= len(self.s):
                return root
            if self.s.startswith("[[", self.i):
                self.i += 2
                keys = self.key()
                self.expect("]]")
                array = self.walk(root, keys[:-1]).setdefault(keys[-1], [])
                if not isinstance(array, list):
                    self.error("%s is not an array of tables" % ".".join(keys))
                current = {}
                array.append(current)
            elif self.peek() == "[":
                self.i += 1
                keys = self.key()
                self.expect("]")
                current = self.walk(root, keys)
            else:
                self.assign(current)
            self.end_of_line()

    def assign(self, table):
        keys = self.key()
        self.expect("=")
        self.spaces()
        value = self.value()
        target = self.walk(table, keys[:-1])
        if keys[-1] in target:
            self.error("%s is defined twice" % ".".join(keys))
        target[keys[-1]] = value

    def key(self):
        parts = []
        while True:
            self.spaces()
            c = self.peek()
            if c == '"':
                parts.append(self.basic())
            elif c == "'":
                parts.append(self.literal())
            else:
                match = _BARE.match(self.s, self.i)
                if not match:
                    self.error("expected a key")
                parts.append(match.group(0))
                self.i = match.end()
            self.spaces()
            if self.peek() != ".":
                return parts
            self.i += 1

    def value(self):
        s, i, c = self.s, self.i, self.peek()
        if s.startswith('"""', i):
            return self.multiline('"""')
        if s.startswith("'''", i):
            return self.multiline("'''")
        if c == '"':
            return self.basic()
        if c == "'":
            return self.literal()
        if c == "[":
            return self.array()
        if c == "{":
            return self.inline()
        for word, value in (("true", True), ("false", False)):
            if s.startswith(word, i):
                self.i += len(word)
                return value
        match = _DATE.match(s, i)
        if match and (match.end() - i) >= 5 and (":" in match.group(0) or match.group(0).count("-") == 2):
            self.i = match.end()
            return match.group(0)
        match = _NUMBER.match(s, i)
        if not match:
            self.error("expected a value")
        self.i = match.end()
        token = match.group(0).replace("_", "")
        if token.lstrip("+-") in ("inf", "nan"):
            return float(token)
        if token[:2] in ("0x", "0o", "0b"):
            return int(token, {"x": 16, "o": 8, "b": 2}[token[1]])
        return float(token) if any(ch in token for ch in ".eE") else int(token)

    def escape(self):
        self.i += 1
        c = self.peek()
        if c in _ESCAPES:
            self.i += 1
            return _ESCAPES[c]
        if c in ("u", "U"):
            size = 4 if c == "u" else 8
            code = self.s[self.i + 1:self.i + 1 + size]
            self.i += 1 + size
            return chr(int(code, 16))
        self.error("bad escape")

    def basic(self):
        self.i += 1
        out = []
        while True:
            c = self.peek()
            if c == '"':
                self.i += 1
                return "".join(out)
            if c in ("", "\n"):
                self.error("unterminated string")
            if c == "\\":
                out.append(self.escape())
            else:
                out.append(c)
                self.i += 1

    def literal(self):
        end = self.s.find("'", self.i + 1)
        if end < 0 or "\n" in self.s[self.i:end]:
            self.error("unterminated string")
        value = self.s[self.i + 1:end]
        self.i = end + 1
        return value

    def multiline(self, quote):
        self.i += 3
        if self.peek() == "\n":
            self.i += 1
        out = []
        while True:
            if self.i >= len(self.s):
                self.error("unterminated string")
            if self.s.startswith(quote, self.i):
                run = len(self.s[self.i:]) - len(self.s[self.i:].lstrip(quote[0]))
                out.append(quote[0] * min(run - 3, 2))
                self.i += min(run, 5)
                return "".join(out)
            c = self.peek()
            if quote == '"""' and c == "\\":
                rest = self.s[self.i + 1:]
                stripped = rest.lstrip(" \t")
                if stripped.startswith("\n"):  # a line-ending backslash trims up to the next text
                    self.i = len(self.s) - len(stripped.lstrip(" \t\n"))
                    continue
                out.append(self.escape())
                continue
            out.append(c)
            self.i += 1

    def array(self):
        self.i += 1
        items = []
        while True:
            self.blank()
            if self.peek() == "]":
                self.i += 1
                return items
            items.append(self.value())
            self.blank()
            if self.peek() == ",":
                self.i += 1
            elif self.peek() != "]":
                self.error("expected , or ] in an array")

    def inline(self):
        self.i += 1
        table = {}
        while True:
            self.blank()
            if self.peek() == "}":
                self.i += 1
                return table
            self.assign(table)
            self.blank()
            if self.peek() == ",":
                self.i += 1
            elif self.peek() != "}":
                self.error("expected , or } in an inline table")
