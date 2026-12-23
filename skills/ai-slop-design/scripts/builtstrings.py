"""Strings that code builds with a middot in them, for designscan.py's middot-meta. Stdlib only.

A separator between values is often not in the page's markup but in its code: passed to join or implode, or
between the values of a template literal or a concatenation. read() finds those strings in code that a reader
of the language has cut into atoms, and the spans of code whose text the page does not show: exceptions,
logs, console output and the document's title.

A language gives its atoms and its concatenation operator (Code); the rest is common to the C-like grammars,
so `->` and `::` are member access and `Arr::join(` is a call to join.
"""
import bisect
import html
import re
from collections import namedtuple

from textnodes import MARKUP, VALUE, Text

# start, end: a stretch of code without unbalanced brackets. concat: the operator that joins strings, "+" or ".".
# atoms: its strings, templates, regexes, comments and elements in order, each (start, end, pieces). pieces: what
# the atom shows, each (start, end, None for literal text or VALUE for a value), and nothing for a comment.
Code = namedtuple("Code", "start end atoms concat")

# the ways to write a middot in a string
SEPARATOR = re.compile(r"·|\\u00b7|\\xb7|\\u\{0*b7\}|&(?:middot|centerdot|#0*183|#x0*b7);", re.I)
ESCAPE = re.compile(r"\\(?:u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2})|u\{([0-9a-fA-F]{1,5})\}|([nrt]))")

TOKEN = re.compile(r"(?:[^\W\d]|\$)[\w$]*|\d+(?:\.\d+)?\w*|\?\?=?|\?\.(?!\d)|\?->|->|=>|::|\+\+|--|\.\.\.|[=!<>]=+|[-+*/%.]=?|\S")
TITLE = re.compile(r"<title\b", re.I)
MAX_SOURCE = 1000  # characters of a built string's source; a hit prints 120, and `x.join().join()` repeats itself
JOINS = {"join", "implode"}
# words that start or cut a statement, so no value before them belongs to the string after them
STATEMENT = {"return", "case", "const", "let", "var", "else", "do", "in", "of", "instanceof", "throw", "yield",
             "default", "export", "echo", "print"}
PREFIX = {"new", "await", "typeof", "void", "delete", "async", "clone"}
MEMBER = {".", "?.", "->", "?->", "::", "\\"}
SIGNS = {"!", "++", "--", "@", "#", "+", "-", "*", "/", "%"}

LEVELS = {"trace", "debug", "verbose", "info", "notice", "log", "warn", "warning", "error", "fatal", "critical",
          "alert", "emergency", "success", "silly", "write"}
LOGGER = re.compile(r"(?:(?:await|void)\s+)?\\?(?:[\w$#]+(?:\(\))?\s*(?:\??\.|\??->|::)\s*)*?"
                    r"(?:(console|process\s*\.\s*std(?:out|err))|(?:[\w$#]*(?:Log|Logger|_log|_logger)|[_$#]*(?:log|logger|winston|pino|consola)))"
                    r"(?:\(\))?\s*(?:\??\.|\??->|::)")
EXCEPTION = re.compile(r"(?:[A-Z]\w*)?(?:Error|Exception)")
DOCUMENT_TITLE = re.compile(r"(?:window\s*\.\s*)?document\s*\.\s*title\s*")


def read(text, codes):
    """(built, unseen): each built string with a middot as a Text, which shows VALUE for each value, and the
    spans whose text the page does not show. A built string in such a span is still in built."""
    built, unseen = [], []
    middots = [m.start() for m in SEPARATOR.finditer(text)]
    for code in codes:
        i = bisect.bisect_left(middots, code.start)
        if i < len(middots) and middots[i] < code.end:
            parser = _Parser(text, code)
            built += parser.built
            unseen += parser.unseen
    return built, unseen


def separators(text, spans):
    """The offsets of the middots written in these spans."""
    return {m.start() for a, b in spans for m in SEPARATOR.finditer(text, a, b)}


def literal(source):
    """A string's source as it is shown, without its tags."""
    source = ESCAPE.sub(lambda m: " " if m.group(4) else chr(int(m.group(1) or m.group(2) or m.group(3), 16)), source)
    return html.unescape(MARKUP.sub("", source))


class _Frame:
    """What is open between two brackets: the operand being read, the chain it belongs to and the call that
    opened the bracket."""

    def __init__(self, start=0, joins=False, unseen=False):
        self.opened, self.joins, self.unseen = start, joins, unseen
        self.chain = []  # finished operands: (start, end, pieces or None)
        self.start = self.end = self.pieces = None  # the operand being read
        self.after = "operator"  # what the last token was: operator, member, prefix, word, value
        self.word = ""  # the last word, a call's name when a bracket follows
        self.hidden = None  # start of a statement whose text the page does not show
        self.separator = None  # pieces of the first separator given to join


class _Parser:
    def __init__(self, text, code):
        self.text = text
        self.concat = code.concat
        self.built, self.unseen = [], []
        self.frames = [_Frame()]
        i = code.start
        for start, end, pieces in code.atoms:
            self.gap(i, start)
            if pieces:
                self.value(start, end, pieces)
            i = end
        self.gap(i, code.end)
        while self.frames:
            self.statement(self.frames.pop(), code.end)

    def gap(self, i, end):
        for m in TOKEN.finditer(self.text, i, end):
            self.token(m.group(0), m.start(), m.end())

    def token(self, token, start, end):
        frame = self.frames[-1]
        if token[0].isalnum() or token[0] in "_$":
            if frame.after == "member" or token not in STATEMENT:
                self.value(start, end, word=token)
                return
            self.statement(frame, start)
            if token == "throw":
                frame.hidden = start
        elif token in "([{":
            self.open(frame, token, start)
        elif token in ")]}":
            self.close(start, end)
        elif token in (self.concat, self.concat + "="):
            self.operand(frame)
            frame.after = "operator"
        elif token in MEMBER:
            self.extend(frame, start, end)
            frame.after = "member"
        elif token in SIGNS:
            self.extend(frame, start, end)
            if frame.after not in ("word", "value") or token in "+-*/%":
                frame.after = "operator"
        elif token == "=" and frame.start is not None and DOCUMENT_TITLE.fullmatch(self.text, frame.start, start):
            self.statement(frame, start)
            frame.hidden = start
        elif token == ";":
            self.statement(frame, start)
        else:
            self.finish(frame)

    def value(self, start, end, pieces=None, word=""):
        frame = self.frames[-1]
        if frame.after in ("word", "value"):  # two values in a row: a new statement, or the body of an `if`
            self.statement(frame, start)
        self.extend(frame, start, end, pieces)
        frame.after = "prefix" if word in PREFIX and frame.after != "member" else "word" if word else "value"
        frame.word = word

    def extend(self, frame, start, end, pieces=None):
        if frame.start is None:
            frame.start, frame.pieces = start, pieces
        else:
            frame.pieces = None
        frame.end = end

    def open(self, frame, bracket, start):
        if bracket == "{" and frame.after in ("word", "value"):  # a block
            self.statement(frame, start)
        call = bracket == "(" and frame.after == "word"
        self.frames.append(_Frame(start, call and frame.word.lower() in JOINS, call and self.for_developers(frame, start)))

    def close(self, start, end):
        if len(self.frames) == 1:
            return
        inner = self.frames.pop()
        self.statement(inner, start)
        frame = self.frames[-1]
        self.extend(frame, inner.opened, end)
        frame.after = "value"
        if inner.separator:
            value = [(start, start, VALUE)]
            self.add(frame.start, end, value + inner.separator + value)
        if inner.unseen:
            self.unseen.append((inner.opened, end))

    def for_developers(self, frame, end):
        """True for a call that raises, logs or prints."""
        if frame.word in ("log", "debug") or EXCEPTION.fullmatch(frame.word):
            return True
        logger = LOGGER.match(self.text, frame.start, min(end, frame.start + 200))
        return bool(logger) and (logger.group(1) is not None or frame.word in LEVELS)

    def operand(self, frame):
        if frame.start is not None:
            frame.chain.append((frame.start, frame.end, frame.pieces))
        frame.start = frame.pieces = None

    def statement(self, frame, end):
        self.finish(frame)
        if frame.hidden is not None:
            self.unseen.append((frame.hidden, end))
            frame.hidden = None

    def finish(self, frame):
        """End the chain of operands: it is a built string when it holds a middot and more than one literal."""
        self.operand(frame)
        chain, frame.chain, frame.after = frame.chain, [], "operator"
        if not any(pieces for _, _, pieces in chain):
            return
        pieces = [p for start, end, pieces in chain for p in pieces or [(start, end, VALUE)]]
        start, end = chain[0][0], chain[-1][1]
        if len(pieces) == 1:
            if frame.joins and not frame.separator and separators(self.text, [pieces[0][:2]]):
                frame.separator = pieces
        elif len(chain) > 1 or not MARKUP.search(self.text, start, end):  # textnodes reads a template with tags
            self.add(start, end, pieces)

    def add(self, start, end, pieces):
        plain = [(a, b) for a, b, value in pieces if value is None]
        if separators(self.text, plain):
            shown = "".join(literal(self.text[a:b]) if value is None else value for a, b, value in pieces)
            tag = "title" if any(TITLE.search(self.text, a, b) for a, b in plain) else None
            self.built.append(Text(start, self.text[start:min(end, start + MAX_SOURCE)], shown, tag, plain))
