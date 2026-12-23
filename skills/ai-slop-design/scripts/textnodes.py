"""Text nodes of markup and JSX for designscan.py, with the values between them. Stdlib only.

A text node is what a reader sees between two tags. An interpolation is part of it: `{a} · {b}` is one
node that shows a value, a middot and a value. read() finds the nodes of a file; a rule matches on
Text.shown and reports Text.source, so a hit prints what the file says.

Two grammars: braces (JSX, Svelte, Astro), where `{…}` holds an expression, and mustache (HTML, Vue, Angular
and markup inside a script's strings), where `{{ … }}` and `${ … }` do. In a script only elements and
strings with a tag in them are read, so comparisons, arrow functions and generics are never text.
"""
import html
import re
from collections import namedtuple

MAX_DEPTH = 150  # nested expressions; each one is up to four Python frames
VALUE = "\ufffc"  # stands for an interpolation in Text.shown: the value is unknown, its place is not

# pos: offset of source in the file. source: the node as written, without HTML comments. shown: the node as
# displayed, entities decoded and each value as VALUE. tag: the element that opens right before the node,
# None after any other tag. plain: the (start, end) spans of literal text, values left out.
Text = namedtuple("Text", "pos source shown tag plain")

BRACES = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".svelte", ".astro"}
SCRIPTS = {".js", ".jsx", ".ts", ".tsx", ".mjs"}
JSX = {".js", ".jsx", ".tsx", ".mjs", ".astro"}  # in .ts, `<Name>` is a type
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

FRONTMATTER = re.compile(r"\A\s*---[ \t]*\n.*?\n---[ \t]*(?:\n|\Z)", re.S)
COMMENT = re.compile(r"<!--.*?-->", re.S)
OPAQUE = re.compile(r"<(script|style)\b[^>]*(?<!/)>.*?</\1\s*>", re.S | re.I)
DECLARATION = re.compile(r"<\?.*?\?>|<![^>]*>", re.S)
TAG = re.compile(r"<(/?)([A-Za-z][\w.:-]*)")
FRAGMENT = re.compile(r"<(/?)()(?=>)")
TYPE_ARGUMENTS = re.compile(r"<[^<>(){}]*(?:<[^<>(){}]*>[^<>(){}]*)*>")  # <Select<string> value=…>
BRACES_ATTRIBUTE = re.compile(r"""=\s*(?:"[^"]*"|'[^']*')|/\*.*?\*/|[`{]|/?>""", re.S)
MUSTACHE = re.compile(r"""\{\{(?:"[^"\n]*"|'[^'\n]*'|`[^`]*`|[^"'`])*?\}\}\}?|\{\{.*?\}\}""", re.S)
MUSTACHE_ATTRIBUTE = re.compile(r"""=\s*(?:"[^"]*"|'[^']*')|%s|/?>""" % MUSTACHE.pattern, re.S)
ONE_BRACE = re.compile(r"\{[^{}<>]*\}")
TEMPLATE_TAG = re.compile(r"\{%.*?%\}|\{#.*?#\}", re.S)  # Jinja, Twig and Liquid
ANGULAR_BLOCK = re.compile(  # @if (count > 0) {   @else {   @let total = a + b;
    r"@(?:if|else(?:\s+if)?|for|empty|switch|case|default|defer|placeholder|loading|error)\b\s*"
    r"(?:\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)\s*)?\{|@let\s[^;<]*;")
ENTITY = re.compile(r"&(?:#\d+|#[xX][0-9a-fA-F]+|[A-Za-z]\w*);")
CODE = re.compile(
    r'''"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`|/\*.*?\*/|//[^\n]*'''
    r'''|(?:(?<=[(,=:?\[!&|;])|(?<=return))\s*/(?![*/])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\[\n])+/'''  # a regex
    r'''|[{}]|(?<![\w$)\]])<(?=[A-Za-z>])''', re.S)
IN_TEMPLATE = re.compile(r"\\.|`|\$\{", re.S)
MARKUP = re.compile(r"</?[A-Za-z][\w:-]*(?:\s[^<>]*)?/?>")
# a comment ends at its first */ and matches in one way only: `.*?` here is exponential in adjacent comments
JS_COMMENTS = re.compile(r"(?:\s|/\*(?:[^*]|\*(?!/))*\*/|//[^\n]*(?:\n|\Z))*")
ONE_STRING = re.compile(r"""\s*(?:"([^"\\]*)"|'([^'\\]*)'|`([^`\\$]*)`)\s*""")
# a block tag, a declaration or a comment shows nothing: {#if x} {:else} {/if} {@const y} {{#if}} {{else}} {{! … }}
CONTROL = re.compile(r"~?(?:[#:^!]|/[\w.-]+\s*~?\s*\Z|else\b|@(?:const|debug)\b)")


def read(text, ext):
    """The text nodes of a file with this extension, in order of position."""
    reader = _Reader(text, ext in JSX)
    if ext in SCRIPTS:
        reader.code(0, len(text), whole=True)
    else:
        front = FRONTMATTER.match(text)
        reader.nodes(front.end() if front else 0, len(text), ext in BRACES)
    return [reader.found[pos] for pos in sorted(reader.found)]


def shown(expression):
    """What an interpolation puts on the page: VALUE, its text when it is one string, nothing for a comment
    or a block tag."""
    expression = expression[JS_COMMENTS.match(expression).end():]
    if not expression or CONTROL.match(expression):
        return ""
    string = ONE_STRING.fullmatch(expression)
    return next(g for g in string.groups() if g is not None) if string else VALUE


class _Reader:
    def __init__(self, text, jsx):
        self.text = text
        self.jsx = jsx
        self.found = {}  # pos -> Text
        self.ends = {}  # start of an expression or element -> its end, so nothing is read twice
        self.depth = 0
        self.last = {closer: text.rfind(closer) for closer in ("-->", "</", "}}", ">")}

    def match(self, pattern, closer, i, end):
        """pattern at i, tried only while its closer is still ahead: an unclosed opener costs no second read."""
        return pattern.match(self.text, i, end) if i < self.last[closer] else None

    def nodes(self, i, end, braces, element=False):
        """Read text nodes from i. A document goes on to end; an element stops after its closing tag, and
        returns None, with nothing kept, when it never closes."""
        text, pieces, found, stack, tag = self.text, [], [], [], None
        special = re.compile(r"[<{}]" if braces else r"[<{}@]")
        while True:
            m = special.search(text, i, end)
            j = m.start() if m else end
            if j > i:
                pieces.append((i, j, None))
            if not m:
                break
            i, blank = j + 1, None
            if text[j] == "<":
                blank = self.match(COMMENT, "-->", j, end)
                skipped = None if blank else self.match(OPAQUE, "</", j, end) or self.match(DECLARATION, ">", j, end)
                opened = None if blank or skipped else self.tag(j, end, braces)
                if skipped or opened:
                    self.keep(pieces, tag, found)
                    pieces, tag = [], None
                if opened:
                    closing, name, closed, i = opened
                    if closing:
                        if element and name not in [n for n, _ in stack]:
                            return self.unclosed(stack)
                        while element and stack.pop()[0] != name:
                            pass
                    elif not closed:
                        tag = name
                        if name not in VOID:
                            stack.append((name, j))
                elif skipped:
                    i = skipped.end()
                if (skipped or opened) and element and not stack:
                    self.found.update((t.pos, t) for t in found)
                    return i
                if skipped or opened:
                    continue
            elif text[j] == "@":
                blank = ANGULAR_BLOCK.match(text, j, end)
            elif text[j] == "}":
                if element:
                    return self.unclosed(stack)
                if not braces:  # it closes an Angular block
                    pieces.append((j, i, ""))
                    continue
            else:
                value = self.value(j, end, braces)
                if value:
                    pieces.append((j,) + value)
                    i = value[0]
                    continue
                if element:
                    return self.unclosed(stack)
            if blank:
                i = blank.end()
            pieces.append((j, i, "" if blank else None))
        if element:
            return self.unclosed(stack)
        self.keep(pieces, tag, found)
        self.found.update((t.pos, t) for t in found)
        return end

    def unclosed(self, stack):
        """None, once every open element of the stack is noted as one that never closes."""
        self.ends.update((("<", start), None) for _, start in stack)

    def value(self, j, end, braces):
        """(end, what it shows) of the interpolation at the brace j, or None when the brace is text."""
        if braces or self.text[j - 1:j] == "$":
            stop = self.code(j + 1, end)
            return stop and (stop, shown(self.text[j + 1:stop - 1]))
        m = TEMPLATE_TAG.match(self.text, j, end)
        if m:
            return m.end(), ""
        m = self.match(MUSTACHE, "}}", j, end)
        if m:
            return m.end(), shown(m.group(0).strip("{}"))
        m = ONE_BRACE.match(self.text, j, end)
        return m and (m.end(), VALUE)

    def tag(self, i, end, braces):
        """(closing, name, self-closed, end) of the tag at i, or None when `<` is text."""
        m = TAG.match(self.text, i, end) or (FRAGMENT.match(self.text, i, end) if braces else None)
        if not m or i > self.last[">"]:
            return None
        i = m.end()
        if braces:
            generic = TYPE_ARGUMENTS.match(self.text, i, end)
            i = generic.end() if generic else i
        attribute = BRACES_ATTRIBUTE if braces else MUSTACHE_ATTRIBUTE
        while i is not None:
            a = attribute.search(self.text, i, end)
            if not a:
                return None
            token, i = a.group(0), a.end()
            if token in (">", "/>"):
                return bool(m.group(1)), m.group(2), token == "/>", i
            if token == "{":
                i = self.code(i, end)
            elif token == "`":
                i = self.template(i, end)
        return None

    def code(self, i, end, whole=False):
        """Read the elements and the strings with markup in an expression that starts at i. Returns the
        position after the `}` that closes it, None when nothing does; whole reads a script to its end."""
        if i not in self.ends:
            self.ends[i] = None
            if self.depth < MAX_DEPTH:
                self.depth += 1
                self.ends[i] = self.expression(i, end, whole)
                self.depth -= 1
        return self.ends[i]

    def expression(self, i, end, whole):
        """code() without its memory of what was read."""
        opened = []
        while True:
            m = CODE.search(self.text, i, end)
            if not m:
                self.ends.update((brace, None) for brace in opened)  # as this one, they never close
                return None
            token, i = m.group(0), m.end()
            if token == "{":
                opened.append(i)
            elif token == "}":
                if not opened and not whole:
                    return i
                if opened:
                    opened.pop()
            elif token == "<":
                i = (self.element(m.start(), end) if self.jsx else None) or i
            elif token == "`":
                i = self.template(i, end) or i
            elif token[0] in "\"'" and MARKUP.search(token):
                self.nodes(m.start() + 1, i - 1, False)

    def element(self, i, end):
        """The end of the JSX element at i, or None when `<` is an operator or a type."""
        if ("<", i) not in self.ends:
            self.ends["<", i] = None
            self.ends["<", i] = self.nodes(i, end, True, element=True)
        return self.ends["<", i]

    def template(self, i, end):
        """The end of the template literal whose text starts at i, or None when it never closes."""
        start = i
        while True:
            m = IN_TEMPLATE.search(self.text, i, end)
            if not m:
                return None
            i = m.end()
            if m.group(0) == "`":
                break
            if m.group(0) == "${":
                i = self.code(i, end)
                if i is None:
                    return None
        if MARKUP.search(self.text, start, i - 1):
            self.nodes(start, i - 1, False)
        return i

    def keep(self, pieces, tag, found):
        """Add the text node made of pieces, (start, end, what it shows or None for literal text), without
        the space, comments and block tags around it."""
        parts = [(a, b, ENTITY.sub(lambda m: html.unescape(m.group(0)), self.text[a:b]) if s is None else s, s is None)
                 for a, b, s in pieces]
        while parts and not parts[0][2].strip():
            parts.pop(0)
        while parts and not parts[-1][2].strip():
            parts.pop()
        if not parts:
            return
        (first, first_end, _, first_plain), (last, last_end, _, last_plain) = parts[0], parts[-1]
        if first_plain:
            first = first_end - len(self.text[first:first_end].lstrip())
        if last_plain:
            last_end = last + len(self.text[last:last_end].rstrip())
        source = self.text[first:last_end]
        if first < self.last["-->"]:
            source = COMMENT.sub(" ", source)
        found.append(Text(first, source, "".join(s for _, _, s, _ in parts).strip(), tag,
                          [(max(a, first), min(b, last_end)) for a, b, _, plain in parts if plain]))
