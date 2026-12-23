"""Strings that code builds with a middot in them, for designscan.py's middot-meta. Stdlib only.

A separator between values is often not in the page's markup but in its code: passed to join or implode, or
between the values of a template literal, a concatenation or a sprintf format. read() finds those strings in code that
a reader of the language has cut into atoms, and the spans of code whose text the page does not show: exceptions,
logs, console output, the document's title and what a framework puts in the page's <head>.

A language gives its atoms and its concatenation operator (Code); the rest is common to the C-like grammars,
so `->` and `::` are member access and `Arr::join(` is a call to join. PHP adds its own calls for developers
(phpoutput.py). A string of Markdown and a script that runs in a terminal give nothing: no page shows them.
"""
import bisect
import re

import phpoutput
from pieces import MARKUP, SEPARATOR, VALUE, Atom, Piece, Text, around, conditional, divided, literal

TOKEN = re.compile(r"(?:[^\W\d]|\$)[\w$]*|\d+(?:\.\d+)?\w*|\?\?=?|\?\.(?!\d)|\?->|->|=>|::|\+\+|--|\.\.\.|[=!<>]=+|[-+*/%.]=?|\S")
TITLE = re.compile(r"<title\b", re.I)
MAX_SOURCE = 1000  # characters of a built string's source; a hit prints 120, and `x.join().join()` repeats itself
JOINS = {"join", "implode"}
FORMATS = {"sprintf", "vsprintf", "printf", "vprintf"}
TRANSLATIONS = {"__", "_", "_x", "esc_html__", "esc_attr__", "esc_html_x", "esc_attr_x", "trans", "t", "$t", "translate",
                "gettext", "i18n"}  # a call whose first argument is the format it returns
CONVERSION = re.compile(r"%(?:\d+\$)?(?:[-+ 0]|'.)*\d*(?:\.\d+)?[bcdeEfFgGosuxX]")
# words that start or cut a statement, so no value before them belongs to the string after them
STATEMENT = {"return", "case", "const", "let", "var", "else", "do", "in", "of", "instanceof", "throw", "yield",
             "default", "export", "echo", "print"}
PREFIX = {"new", "await", "typeof", "void", "delete", "async", "clone"}
MEMBER = {".", "?.", "->", "?->", "::", "\\"}
SIGNS = {"!", "++", "--", "@", "#", "+", "-", "*", "/", "%"}

# a script that runs in a terminal: its first line, or a library for command lines
TERMINAL = re.compile(r"""\A#!|(?:\bfrom|\bimport|\brequire\s*\()\s*['"](?:ink|commander|yargs|chalk|picocolors|kleur|colorette|"""
                      r"""ansi-colors|@clack/prompts|(?:@inquirer/)?prompts|inquirer|enquirer|ora|boxen|cli-table3?|@oclif/core|"""
                      r"""blessed|terminal-kit|(?:node:)?readline)(?:/[\w./-]+)?['"]""")
# Markdown: a report, a document or a chat message, not text of the page
MARKDOWN = re.compile(r"\*\*|`")
MARKDOWN_LINE = re.compile(r"(?:\\n)*(?:#{1,6}|[-*>])\s")

LEVELS = {"trace", "debug", "verbose", "info", "notice", "log", "warn", "warning", "error", "fatal", "critical",
          "alert", "emergency", "success", "silly", "write"}
LOGGER = re.compile(r"(?:(?:await|void)\s+)?\\?(?:\w+\\)*(?:[\w$#]+(?:\(\))?\s*(?:\??\.|\??->|::)\s*)*?"
                    r"(?:(console|process\s*\.\s*std(?:out|err))|(?:[\w$#]*(?:Log|Logger|_log|_logger)|[_$#]*(?:log|logger|winston|pino|consola))"
                    r"|(?:app|resolve|make|get)\(\s*(?:['\"]log(?:ger)?['\"]|[\w\\]*Log\w*::class)\s*\)|\w+\[\s*['\"]log(?:ger)?['\"]\s*\])"
                    r"(?:\(\))?\s*(?:\??\.|\??->|::)")
EXCEPTION = re.compile(r"(?:[A-Z]\w*)?(?:Error|Exception)")
CONCAT_PHP = "."
# what a framework puts in the page's <head>: the exports of a Next.js page and of a React Router route, the head of a
# TanStack route, and Nuxt's calls
HEAD = {"metadata", "generateMetadata", "meta", "head"}
HEAD_EXPORT = re.compile(r"\bexport\s+(?:const|(?:async\s+)?function)\s+\Z")
HEAD_FUNCTION = re.compile(r"head\s*:\s*(?:\([^()]*\)|\w+)\s*=>")
HEAD_CALLS = {"useHead", "useSeoMeta", "useServerHead", "useServerSeoMeta"}
DOCUMENT_TITLE = re.compile(r"(?:window\s*\.\s*)?document\s*\.\s*title\s*")


def read(text, codes):
    """(built, unseen): each built string with a middot as a Text, which shows VALUE for each value, and the
    spans whose text the page does not show. A built string in such a span is still in built."""
    built, unseen = [], []
    middots = [m.start() for m in SEPARATOR.finditer(text)]
    if not middots:
        return built, unseen
    php = phpoutput.Output(text) if any(code.concat == CONCAT_PHP for code in codes) else None
    if php.terminal if php else TERMINAL.search(text):
        unseen.append((0, len(text)))
    for code in codes:
        i = bisect.bisect_left(middots, code.start)
        if i < len(middots) and middots[i] < code.end:
            parser = _Parser(text, code, php)
            built += parser.built
            unseen += parser.unseen
    return built, unseen


def separators(text, spans):
    """The offsets of the middots written in these spans."""
    return {m.start() for a, b in spans for m in SEPARATOR.finditer(text, a, b)}


def conversions(text, start, end):
    """The pieces of a sprintf format: VALUE for each conversion."""
    return divided(start, end, [m.span() for m in CONVERSION.finditer(text, start, end)])


class _Frame:
    """What is open between two brackets: the operand being read, the chain it belongs to and the call that
    opened the bracket."""

    def __init__(self, start=0, call="", unseen=False, formats=False):
        self.opened, self.joins, self.unseen = start, call in JOINS, unseen
        self.formats = call in FORMATS or formats and call in TRANSLATIONS  # its string is a sprintf format
        self.group = not call  # brackets around an operand, no call's
        self.chain = []  # finished operands, each an Atom; pieces is None for a value
        self.start = self.end = self.pieces = None  # the operand being read
        self.after = "operator"  # what the last token was: operator, member, prefix, word, value
        self.word = ""  # the last word, a call's name when a bracket follows
        self.hidden = None  # start of a statement whose text the page does not show
        self.head = False  # in what a framework puts in <head>: no text in its brackets is on the page
        self.separator = None  # pieces of the first separator given to join


class _Parser:
    def __init__(self, text, code, php=None):
        self.text = text
        self.concat = code.concat
        self.php = php if code.concat == CONCAT_PHP else None  # the phpoutput.Output of a PHP file
        self.built, self.unseen = [], []
        self.frames = [_Frame()]
        i = code.start
        for atom in code.atoms:
            self.gap(i, atom.start)
            if atom.pieces:
                self.value(atom.start, atom.end, atom.pieces)
            i = atom.end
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
            frame.head = False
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
            frame.head = False
        else:
            self.finish(frame)
            if token == ",":
                frame.head = False

    def value(self, start, end, pieces=None, word=""):
        frame = self.frames[-1]
        if frame.after in ("word", "value"):  # two values in a row: a new statement, or the body of an `if`
            self.statement(frame, start)
            frame.head = False
        if word in HEAD and (word != "head" and HEAD_EXPORT.search(self.text, max(0, start - 60), start) or
                             HEAD_FUNCTION.match(self.text, start, start + 200)):
            frame.head = True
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
        self.frames.append(_Frame(start, frame.word.lower() if call else "",
                                  frame.head or call and self.off_page(frame, start), frame.formats))

    def close(self, start, end):
        if len(self.frames) == 1:
            return
        inner = self.frames.pop()
        self.statement(inner, start)
        frame = self.frames[-1]
        separator = conditional(self.text, inner.opened + 1, start) if inner.group and frame.start is None else None
        self.extend(frame, inner.opened, end, around(inner.opened, end, separator) if separator else None)
        frame.after = "value"
        if inner.separator:
            value = [Piece(start, start, VALUE)]
            self.add(frame.start, end, value + inner.separator + value)
        if inner.unseen:
            self.unseen.append((inner.opened, end))
            if self.text[start] == "}":
                frame.head = False

    def off_page(self, frame, end):
        """True for a call whose text is not on the page: it raises, logs, prints or fills the <head>."""
        if frame.word in ("log", "debug") or frame.word in HEAD_CALLS or EXCEPTION.fullmatch(frame.word):
            return True
        if self.php and self.php.hides(frame.start, end, frame.word):
            return True
        logger = LOGGER.match(self.text, frame.start, min(end, frame.start + 200))
        return bool(logger) and (logger.group(1) is not None or frame.word in LEVELS)

    def operand(self, frame):
        if frame.start is not None:
            frame.chain.append(Atom(frame.start, frame.end, frame.pieces))
        frame.start = frame.pieces = None

    def statement(self, frame, end):
        self.finish(frame)
        if frame.hidden is not None:
            self.unseen.append((frame.hidden, end))
            frame.hidden = None

    def finish(self, frame):
        """End the chain of operands: it is a built string when it holds a middot and more than one literal. A separator
        under a condition with no value around it is a constant, as one without a condition."""
        self.operand(frame)
        chain, frame.chain, frame.after = frame.chain, [], "operator"
        if not any(operand.pieces for operand in chain):
            return
        pieces = [p for operand in chain for p in operand.pieces or [Piece(operand.start, operand.end, VALUE)]]
        start, end = chain[0].start, chain[-1].end
        if len(pieces) == 1 and frame.formats and pieces[0].shows is None:
            pieces = conversions(self.text, pieces[0].start, pieces[0].end)
        if len(pieces) == 1:
            if frame.joins and not frame.separator and separators(self.text, [(pieces[0].start, pieces[0].end)]):
                frame.separator = pieces
        elif len(chain) == 1 and all(piece.shows in (None, "") for piece in pieces):
            return
        elif len(chain) > 1 or not MARKUP.search(self.text, start, end):  # textnodes reads a template with tags
            self.add(start, end, pieces)

    def add(self, start, end, pieces):
        plain = [(piece.start, piece.end) for piece in pieces if piece.shows is None]
        if separators(self.text, plain) and not self.markdown(pieces):
            shown = "".join(literal(self.text[a:b]) if value is None else value for a, b, value in pieces)
            tag = "title" if any(TITLE.search(self.text, a, b) for a, b in plain) else None
            self.built.append(Text(start, self.text[start:min(end, start + MAX_SOURCE)], shown, tag, plain, end))

    def markdown(self, pieces):
        """True when the string starts as a line of Markdown, or has bold or code in it."""
        start, end, shows = pieces[0]
        return shows is None and MARKDOWN_LINE.match(self.text, start, end) or \
            any(MARKDOWN.search(self.text, a, b) for a, b, shows in pieces if shows is None)
