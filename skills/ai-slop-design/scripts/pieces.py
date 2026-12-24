"""What the readers of the design scanner share: the parts of a text and of the code that builds it. Stdlib only."""
import html
import re
from collections import namedtuple


class Piece(namedtuple("Piece", "start end shows")):
    """A part of a text. shows: None for literal text, VALUE for a value, else the text shown in its place."""

    def shift(self, offset):
        return self._replace(start=self.start + offset, end=self.end + offset)


class Atom(namedtuple("Atom", "start end pieces")):
    """A string, template, regex, comment or element in code. pieces: what it shows, empty for a comment."""

    def shift(self, offset):
        return Atom(self.start + offset, self.end + offset, [p.shift(offset) for p in self.pieces])


class Code(namedtuple("Code", "start end atoms concat")):
    """A stretch of code without unbalanced brackets, with its atoms in order. concat: the operator that joins
    strings, "+" or "."."""

    def shift(self, offset):
        return Code(self.start + offset, self.end + offset, [a.shift(offset) for a in self.atoms], self.concat)


class Text(namedtuple("Text", "pos source shown tag plain end values", defaults=((),))):
    """A text node or a built string. pos, end: its place in the file. source: it as written, without comments.
    shown: it as displayed, entities decoded and each value as VALUE. tag: the element that opens right before the node,
    None after any other tag. plain: the (start, end) spans of literal text, values left out. values: the spans of the
    values in a text node, one for each VALUE."""

    def shift(self, offset):
        return self._replace(pos=self.pos + offset, end=self.end + offset,
                             plain=[(a + offset, b + offset) for a, b in self.plain],
                             values=[(a + offset, b + offset) for a, b in self.values])


VALUE = "\ufffc"  # stands for a value in what a text shows: the value is unknown, its place is not
MARKUP = re.compile(r"</?[A-Za-z][\w:-]*(?:\s[^<>]*)?/?>")

# the ways to write a middot in a string
SEPARATOR = re.compile(r"·|\\u00b7|\\xb7|\\u\{0*b7\}|&(?:middot|centerdot|#0*183|#x0*b7);", re.I)
ESCAPE = re.compile(r"\\(?:u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2})|u\{([0-9a-fA-F]{1,5})\}|([nrt]))")

# `last ? '' : ' · '` and `i > 0 && ' · '`, the end of an expression that shows one of its strings or nothing
LITERAL = r"""('(?:[^'\\\n]|\\.)*'|"(?:[^"\\\n]|\\.)*"|`(?:[^`\\$]|\\.)*`|null|NULL|undefined|false)"""
CONDITIONAL = re.compile(r"(?:(?<!\?)\?\s*%s\s*:|&&)\s*%s\s*\Z" % (LITERAL, LITERAL))
MAX_CONDITIONAL = 200  # characters at the end of an expression


def literal(source):
    """A string's source as it is shown, without its tags."""
    source = ESCAPE.sub(lambda m: " " if m.group(4) else chr(int(m.group(1) or m.group(2) or m.group(3), 16)), source)
    return html.unescape(MARKUP.sub("", source))


def conditional(text, start, end):
    """The (start, end) of the separator that the expression between start and end shows under a condition, or None:
    a conditional with only strings in its branches, one of them with a middot."""
    m = CONDITIONAL.search(text, max(start, end - MAX_CONDITIONAL), end)
    for group in (1, 2) if m else ():
        if m.group(group) and SEPARATOR.search(m.group(group)):
            return m.start(group) + 1, m.end(group) - 1
    return None


def around(start, end, shown):
    """The pieces of code between start and end that shows only the string at the span shown."""
    return [Piece(start, shown[0], ""), Piece(shown[0], shown[1], None), Piece(shown[1], end, "")]


def divided(start, end, values):
    """The pieces of the text between start and end: literal text, and VALUE at each (start, end) of values."""
    out = []
    for a, b in values:
        out += [Piece(start, a, None), Piece(a, b, VALUE)]
        start = b
    return out + [Piece(start, end, None)]
