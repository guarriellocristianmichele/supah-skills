"""PHP code for designscan.py: its strings with the values in them, its comments, and where it ends. Stdlib only.

read() goes through the code once and never runs a `php` binary, so a scan gives the same hits on every machine.
It cuts the code into the atoms builtstrings.py reads, and gives the strings that hold markup to textnodes.py,
which reads their text nodes. A string or comment that never closes goes on to the end, so no text is read twice.
"""
import re
from collections import namedtuple

from pieces import MARKUP, VALUE, Atom, Code, Piece, divided

# end: the position after the code and the `?>` that closes it. codes: the Code of the code inside its strings, then its
# own. markup: the strings that hold a tag, each (start, end, values) with the (start, end) of every value in it.
Php = namedtuple("Php", "end codes markup")

# the grammar of strings and comments, in one place: what never closes goes on to the end, so no text is read twice
SINGLE_BODY = r"[^'\\]*(?:\\.[^'\\]*)*"
LINE_BODY = r"(?:(?!\?>)[^\n])*"
HEREDOC = r"""<<<[ \t]*(?P<quote>['"]?)(?P<name>[^\W\d]\w*)(?P=quote)[ \t]*\n"""
SKIPPED = "|".join((
    r"""'%s(?:'|\\?\Z)""" % SINGLE_BODY, r'''"[^"\\]*(?:\\.[^"\\]*)*(?:"|\\?\Z)''', r"/\*(?:.*?\*/|.*)",
    r"(?://|\#(?!\[))%s" % LINE_BODY, r"%s(?:.*?\n[ \t]*(?P=name)\b|.*)" % HEREDOC))
PARENTHESES = re.compile("%s|[()]" % SKIPPED, re.S)
TOKEN = re.compile(r"""['"`{}]|/\*|//|\#(?!\[)|\?>|%s""" % HEREDOC)
SINGLE = re.compile(SINGLE_BODY, re.S)
LINE_COMMENT = re.compile(LINE_BODY)
# what ends the text of a string with values: an escape, the closing quote, or a value
IN_STRING = re.compile(r"""\\.|["`]|\{(?=\$)|\$\{|\$[^\W\d]\w*(?:\[[^\[\]\n"']*\]|\??->[^\W\d]\w*)?""", re.S)


def read(text, start, end, tag=True):
    """The Php that starts at start; with tag, a `?>` ends it before end."""
    return _Lexer(text, end, tag).read(start)


def closing(text, i, end=None):
    """The position after the parenthesis that closes the one at i, or None when it does not close before end."""
    depth = 0
    for m in PARENTHESES.finditer(text, i, len(text) if end is None else end):
        depth += {"(": 1, ")": -1}.get(m.group(0), 0)
        if not depth:
            return m.end()
    return None


class _Open:
    """Code that is being read; value is where it starts as a value of a string, at the `{` or the `$`."""

    def __init__(self, start, value=None):
        self.start, self.value, self.atoms, self.braces = start, value, [], 0


class _String:
    """A string that is being read: start is its opening quote and body its text. A heredoc has no quote, and is
    known to stop there and to end with its closing line."""

    def __init__(self, start, body, quote, stop=None, end=None):
        self.start, self.body, self.quote, self.stop, self.end = start, body, quote, stop, end
        self.values = []


class _Lexer:
    def __init__(self, text, end, tag):
        self.text, self.end, self.tag = text, end, tag
        self.codes, self.markup = [], []
        self.closers = {}  # a heredoc's name -> its next closing line, so nested ones are not searched twice

    def read(self, start):
        stack, i = [_Open(start)], start
        while True:
            top = stack[-1]
            i, stop = self.code(stack, top, i) if isinstance(top, _Open) else (self.string(stack, top, i), None)
            if stop is not None:
                self.codes.append(Code(start, stop, stack[0].atoms, "."))
                return Php(i, self.codes, self.markup)

    def code(self, stack, code, i):
        """Read one token of code from i: (where to go on, where the whole code ends or None)."""
        m = TOKEN.search(self.text, i, self.end)
        if not m:
            return self.end, self.end
        token, start, i = m.group(0), m.start(), m.end()
        if token == "{":
            code.braces += 1
        elif token == "}":
            if code.braces:
                code.braces -= 1
            elif len(stack) > 1:  # the end of a value in a string
                stack.pop()
                if code.atoms:
                    self.codes.append(Code(code.start, start, code.atoms, "."))
                stack[-1].values.append((code.value, i))
        elif token == "?>":
            if self.tag and len(stack) == 1:
                return i, start
        elif token == "'":
            body = i
            stop = SINGLE.match(self.text, i, self.end).end()
            i = min(stop + 1, self.end)
            self.close(code, _String(start, body, token), stop, i)
        elif token[0] == "<":
            closer = self.closer(m.group("name"), i - 1)
            if not closer:
                i = self.end
            elif m.group("quote") == "'":
                self.close(code, _String(start, i, "'"), max(i, closer.start()), closer.end())
                i = closer.end()
            else:
                stack.append(_String(start, i, "", max(i, closer.start()), closer.end()))
        elif token in ('"', "`"):
            stack.append(_String(start, i, token))
        else:
            if token == "/*":
                close = self.text.find("*/", i, self.end)
                i = close + 2 if close >= 0 else self.end
            else:
                i = LINE_COMMENT.match(self.text, i, self.end).end()
            code.atoms.append(Atom(start, i, []))
        return i, None

    def string(self, stack, string, i):
        """Read a string with values up to its next value or its end: where to go on."""
        stop = self.end if string.stop is None else string.stop
        for m in IN_STRING.finditer(self.text, i, stop):
            token = m.group(0)
            if token[0] == "\\" or token in ('"', "`") and token != string.quote:
                continue
            if token == string.quote:
                stack.pop()
                self.close(stack[-1], string, m.start(), m.end())
                return m.end()
            if token in ("{", "${"):
                stack.append(_Open(m.end(), m.start()))
                return m.end()
            string.values.append(m.span())
        stack.pop()
        if string.stop is None:  # it never closes
            return self.end
        if i > string.stop:  # a value of the heredoc closes after it: broken code, not read twice
            return i
        self.close(stack[-1], string, string.stop, string.end)
        return string.end

    def closer(self, name, i):
        """The line that closes the heredoc `name`, from the newline before it."""
        found = self.closers.get(name)
        if found is None or found and found.start() < i:
            found = self.closers[name] = re.compile(r"\n[ \t]*%s\b" % name).search(self.text, i, self.end) or False
        return found

    def close(self, code, string, stop, end):
        """Add the string whose text stops at stop to the atoms of its code."""
        body, markup = string.body, MARKUP.search(self.text, string.body, stop)
        if string.quote == "`":  # the output of a command
            code.atoms.append(Atom(string.start, end, [Piece(string.start, end, VALUE)]))
            return
        if markup:
            self.markup.append((body, stop, string.values))
        if string.quote:
            code.atoms.append(Atom(string.start, end, divided(body, stop, string.values)))
        elif markup:  # its text nodes are read, not its lines
            code.atoms.append(Atom(string.start, end, [Piece(string.start, end, VALUE)]))
        else:
            code.atoms += [Atom(string.start, body, []), *self.lines(divided(body, stop, string.values)), Atom(stop, end, [])]

    def lines(self, parts):
        """An atom for each line of a heredoc, as a reader sees them."""
        lines = [[]]
        for a, b, value in parts:
            if value is None:
                for m in re.finditer(r"\n|[^\n]+", self.text[a:b]):
                    if m.group(0) == "\n":
                        lines.append([])
                    elif lines[-1] or m.group(0).strip():
                        start = m.end() - len(m.group(0).lstrip()) if not lines[-1] else m.start()
                        lines[-1].append(Piece(a + start, a + m.end(), None))
            else:
                lines[-1].append(Piece(a, b, value))
        return [Atom(line[0].start, line[-1].end, line) for line in lines if line]
