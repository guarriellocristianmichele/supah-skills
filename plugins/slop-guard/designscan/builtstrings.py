"""Strings that code builds with a middot in them, for designscan.py's middot-meta. Stdlib only.

A separator between values is often not in the page's markup but in its code: passed to join or implode, or
between the values of a template literal, a concatenation or a sprintf format. read() finds those strings in code that a reader
of the language has cut into atoms, and the spans of code whose text the page does not show: exceptions,
logs, console output, the document's title and what a framework puts in the page's <head>.

A language gives its atoms and its concatenation operator (Code); the rest is common to the C-like grammars,
so `->` and `::` are member access and `Arr::join(` is a call to join. PHP adds its own calls for developers: the
output of a console command and of a class that formats for the console, the log and dump helpers, the message an
exception class builds and the title of a Livewire view. A string of Markdown and a script that runs in a terminal give
nothing: no page shows them.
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
FORMATS = {"sprintf", "vsprintf", "printf", "vprintf"}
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
LOGGER = re.compile(r"(?:(?:await|void)\s+)?\\?(?:[\w$#]+(?:\(\))?\s*(?:\??\.|\??->|::)\s*)*?"
                    r"(?:(console|process\s*\.\s*std(?:out|err))|(?:[\w$#]*(?:Log|Logger|_log|_logger)|[_$#]*(?:log|logger|winston|pino|consola)))"
                    r"(?:\(\))?\s*(?:\??\.|\??->|::)")
EXCEPTION = re.compile(r"(?:[A-Z]\w*)?(?:Error|Exception)")
# PHP only
CONCAT_PHP = "."
HELPERS = {"logger", "info", "error_log", "syslog", "trigger_error", "user_error", "dump", "dd", "ddd", "ray",
           "var_dump", "print_r"}  # called by name alone: Laravel's info() logs
COMMAND = re.compile(r"\bextends\s+[\w\\]*Command\b|\bArtisan::command\s*\(")
CONSOLE = LEVELS | {"line", "comment", "question", "table", "ask", "anticipate", "confirm", "choice", "secret",
                    "writeln", "note", "caution", "text", "title", "section", "listing", "definitionlist", "block",
                    "intro", "outro", "spin", "task", "twocolumndetail", "bulletlist", "setmessage", "select",
                    "multiselect", "suggest", "search", "progress"}
CONSOLE_OUTPUT = re.compile(r"\$(?:this\s*->\s*)?(?:command|output|io|components)\s*->")
THIS = re.compile(r"\$this\s*->")
VIEW = re.compile(r"(?:\$this\s*->\s*)?view\s*\(")  # a Livewire page: view(…)->title(…) names the document
# a class that prints in a terminal: a console command, or one that uses the console's formatter, helpers or style
TERMINAL_PHP = re.compile(r"^[ \t]*use\s+(?:Illuminate\\Console\\Command|Symfony\\Component\\Console\\(?:Command|Formatter|Helper|Style))\b",
                      re.M)
EXCEPTION_CLASS = re.compile(r"\bclass\s+\w+\s+extends\s+[\w\\]*(?:Exception|Error)\b")
OWN_MESSAGE = re.compile(r"parent\s*::\s*__construct|new\s+(?:self|static)")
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
    php = middots and any(code.concat == CONCAT_PHP for code in codes)
    command, exception = php and COMMAND.search(text), php and EXCEPTION_CLASS.search(text)
    if middots and (TERMINAL_PHP if php else TERMINAL).search(text):
        unseen.append((0, len(text)))
    for code in codes:
        i = bisect.bisect_left(middots, code.start)
        if i < len(middots) and middots[i] < code.end:
            parser = _Parser(text, code, command, exception)
            built += parser.built
            unseen += parser.unseen
    return built, unseen


def separators(text, spans):
    """The offsets of the middots written in these spans."""
    return {m.start() for a, b in spans for m in SEPARATOR.finditer(text, a, b)}


def conversions(text, start, end):
    """The pieces of a sprintf format: VALUE for each conversion."""
    values = [m.span() for m in CONVERSION.finditer(text, start, end)]
    ends = [start] + [i for span in values for i in span] + [end]
    return [(a, b, VALUE if i % 2 else None) for i, (a, b) in enumerate(zip(ends, ends[1:]))]


def literal(source):
    """A string's source as it is shown, without its tags."""
    source = ESCAPE.sub(lambda m: " " if m.group(4) else chr(int(m.group(1) or m.group(2) or m.group(3), 16)), source)
    return html.unescape(MARKUP.sub("", source))


class _Frame:
    """What is open between two brackets: the operand being read, the chain it belongs to and the call that
    opened the bracket."""

    def __init__(self, start=0, call="", unseen=False):
        self.opened, self.joins, self.formats, self.unseen = start, call in JOINS, call in FORMATS, unseen
        self.chain = []  # finished operands: (start, end, pieces or None)
        self.start = self.end = self.pieces = None  # the operand being read
        self.after = "operator"  # what the last token was: operator, member, prefix, word, value
        self.word = ""  # the last word, a call's name when a bracket follows
        self.hidden = None  # start of a statement whose text the page does not show
        self.head = False  # in what a framework puts in <head>: no text in its brackets is on the page
        self.separator = None  # pieces of the first separator given to join


class _Parser:
    def __init__(self, text, code, command=False, exception=False):
        self.text = text
        self.concat = code.concat
        self.command, self.exception = command, exception  # PHP: the file's class is a console command, an exception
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
                                  frame.head or call and self.off_page(frame, start)))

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
            if self.text[start] == "}":
                frame.head = False

    def off_page(self, frame, end):
        """True for a call whose text is not on the page: it raises, logs, prints or fills the <head>."""
        if frame.word in ("log", "debug") or frame.word in HEAD_CALLS or EXCEPTION.fullmatch(frame.word):
            return True
        if self.concat == CONCAT_PHP and self.php_off_page(frame, end):
            return True
        logger = LOGGER.match(self.text, frame.start, min(end, frame.start + 200))
        return bool(logger) and (logger.group(1) is not None or frame.word in LEVELS)

    def php_off_page(self, frame, end):
        """True for a PHP helper that logs or dumps, a console command's output, an exception's own message and the
        document's title that a view is given."""
        word, alone = frame.word.lower(), self.text[frame.start:end].strip().lstrip("\\") == frame.word
        if alone and word in HELPERS or self.exception and OWN_MESSAGE.fullmatch(self.text[frame.start:end].strip()):
            return True
        if word == "title" and VIEW.match(self.text, frame.start):
            return True
        return word in CONSOLE and bool(CONSOLE_OUTPUT.match(self.text, frame.start) or self.command and (
            alone or THIS.match(self.text, frame.start)))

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
        if len(pieces) == 1 and frame.formats and pieces[0][2] is None:
            pieces = conversions(self.text, *pieces[0][:2])
        if len(pieces) == 1:
            if frame.joins and not frame.separator and separators(self.text, [pieces[0][:2]]):
                frame.separator = pieces
        elif len(chain) > 1 or not MARKUP.search(self.text, start, end):  # textnodes reads a template with tags
            self.add(start, end, pieces)

    def add(self, start, end, pieces):
        plain = [(a, b) for a, b, value in pieces if value is None]
        if separators(self.text, plain) and not self.markdown(pieces):
            shown = "".join(literal(self.text[a:b]) if value is None else value for a, b, value in pieces)
            tag = "title" if any(TITLE.search(self.text, a, b) for a, b in plain) else None
            self.built.append(Text(start, self.text[start:min(end, start + MAX_SOURCE)], shown, tag, plain))

    def markdown(self, pieces):
        """True when the string starts as a line of Markdown, or has bold or code in it."""
        start, end, value = pieces[0]
        return value is None and MARKDOWN_LINE.match(self.text, start, end) or \
            any(MARKDOWN.search(self.text, a, b) for a, b, value in pieces if value is None)
