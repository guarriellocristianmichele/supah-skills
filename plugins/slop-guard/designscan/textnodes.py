"""Text nodes of markup and JSX for designscan.py, with the values between them. Stdlib only.

A text node is what a reader sees between two tags. An interpolation is part of it: `{a} · {b}` is one
node that shows a value, a middot and a value. read() finds the nodes of a file; a rule matches on
Text.shown and reports Text.source, so a hit prints what the file says.

Two grammars: braces (JSX, Svelte, Astro), where `{…}` holds an expression, and mustache (HTML, Vue, Angular
and markup inside a script's strings), where `{{ … }}` and `${ … }` do. A Blade template or a PHP file is read by
the second, on the shape blade.py gives it. In a script and in PHP code only elements and
strings with a tag in them are read, so comparisons, arrow functions and generics are never text. The code
itself (a script, the script block of a component, the inside of an interpolation) is cut into atoms on the
way, which builtstrings.py reads.
"""
import bisect
import html
import re
from collections import Counter, namedtuple

import blade
import phpcode
from pieces import MARKUP, VALUE, Atom, Code, Piece, Text, around, conditional, divided, literal

MAX_DEPTH = 150  # nested expressions; each one is up to four Python frames
MAX_LEVEL = 5  # markup in a PHP string that holds PHP with markup in a string

# texts: every Text, in order of position. codes: every Code read. unseen: spans of values no reader sees, in a <title>
# or in an attribute. tags: every Tag of the page's own markup, in order; a PHP string's are left out. scopes: the
# (start, end) of the document and of each string with markup: an element that opens in one closes in it.
Page = namedtuple("Page", "texts codes unseen tags scopes")
Tag = namedtuple("Tag", "start end name kind")  # kind: "open", "close", or "empty" without a closing tag

BRACES = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".svelte", ".astro"}
SCRIPTS = {".js", ".jsx", ".ts", ".tsx", ".mjs"}
JSX = {".js", ".jsx", ".tsx", ".mjs", ".astro"}  # in .ts, `<Name>` is a type
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

FRONTMATTER = re.compile(r"\A\s*---[ \t]*\n.*?\n---[ \t]*(?:\n|\Z)", re.S)
COMMENT = re.compile(r"<!--.*?-->", re.S)
OPAQUE = re.compile(r"<(script|style)\b[^>]*(?<!/)>", re.I)
OPAQUE_END = {name: re.compile(r"</%s\s*>" % name, re.I) for name in ("script", "style")}
INSTRUCTION = re.compile(r"<\?.*?\?>", re.S)
DECLARATION = re.compile(r"<![^>]*>")
TAG = re.compile(r"<(/?)([A-Za-z][\w.:-]*)")
FRAGMENT = re.compile(r"<(/?)()(?=>)")
TYPE_ARGUMENTS = re.compile(r"<[^<>(){}]{0,200}(?:<[^<>(){}]{0,200}>[^<>(){}]{0,200}){0,9}>")  # <Select<string> value=…>
BRACES_ATTRIBUTE = re.compile(r"""=\s*(?:"[^"]*"|'[^']*')|/\*.*?(?:\*/|\Z)|[`{]|/?>""", re.S)
# in code `<` is also an operator: a character no JSX tag holds ends the reading, so `i <n; i++` is read no further
JSX_ATTRIBUTE = re.compile(r"""%s|//[^\n]*|[^\w\s$:.=@-]""" % BRACES_ATTRIBUTE.pattern, re.S)
MUSTACHE = re.compile(r"""\{\{(?:"[^"\n]*"|'[^'\n]*'|`[^`]*`|[^"'`])*?\}\}\}?""", re.S)
MAX_MUSTACHE = 2000  # characters in which a `}}` in a string is told from the end; a longer value stops at the first one
MUSTACHE_ATTRIBUTE = re.compile(r"""=\s*(?:"[^"]*"|'[^']*')|\$\{|\{\{|/?>""")
ONE_BRACE = re.compile(r"\{[^{}<>]*\}")
TEMPLATE_TAG = {"{%": "%}", "{#": "#}"}  # Jinja, Twig and Liquid
ANGULAR_BLOCK = re.compile(  # @if (count > 0) {   @else {   @let total = a + b;
    r"@(?:if|else(?:\s+if)?|for|empty|switch|case|default|defer|placeholder|loading|error)\b\s*"
    r"(?:\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)\s*)?\{|@let\s[^;<]{0,1000};")
ENTITY = re.compile(r"&(?:#\d+|#[xX][0-9a-fA-F]+|[A-Za-z]\w*);")
# an attribute's name, and the part of it that names what is set: `title` in `v-bind:title.sync`, `[attr.title]`, `:title`
ATTRIBUTE_NAME = re.compile(r"""([^\s"'`<>/={}]+)\s*=\s*\Z""")
PROPERTY = re.compile(r"(?:(?:v-bind|x-bind|bind)?:+|[@*#.(\[]+)?(?:attr\.)?([\w-]+)")
CODE_ATTRIBUTE = re.compile(r"[:@*#.(\[]|[vx]-")  # its quoted value is code: Vue, Angular and Alpine
# an attribute whose value is not text on the page. A component may show its title, an element does not, and a layout
# or a component for the page's <head> gives it to the document (ADR 0028)
UNSEEN_ATTRIBUTE = re.compile(r"(?:aria-[\w-]+|data-[\w-]+|alt|key|id|class|className|href|src|content|name)\Z")
ELEMENT = re.compile(r"[a-z][^:-]*\Z")
HEAD_COMPONENT = re.compile(r"(?:App|Base|Common|Default|Document|Main|Next|Page|Seo|SEO|Site)?"
                            r"(?:Head|Meta)(?:Data|Tags?|Seo|SEO)?\Z")
HEAD_SUFFIXES = ("Layout", "Helmet", "Seo", "SEO")
HEAD_NAMES = {"head", "seo", "meta", "meta-tags"}
HEAD_PREFIX = re.compile(r"(?:x-)?(?:(?:app|base|page|site)-)?")
BLADE_COMPONENT = re.compile(r"x-|[\w-]+:")  # <x-card>, <livewire:cart>, <flux:heading>: `:size` is PHP there
OPENS_VALUE = re.compile(r"\$?\{|%s" % blade.START)
CODE = re.compile(
    r'''(?<!\\)"(?:\\.|[^"\\\n])*"|(?<!\\)'(?:\\.|[^'\\\n])*'|`|/\*(?:.*?\*/|.*)|//[^\n]*'''
    r'''|(?:(?<=[(,=:?\[!&|;])|(?<=return))\s*/(?![*/])(?:\\.|\[(?:\\.|[^\]\\\n]){0,300}\]|[^/\\\[\n]){1,2000}/'''  # a regex
    r'''|[{}]|%s|(?<![\w$)\]])<(?=[A-Za-z>])''' % blade.START, re.S)
IN_TEMPLATE = re.compile(r"\\.|`|\$\{", re.S)
# a comment ends at its first */ and matches in one way only: `.*?` here is exponential in adjacent comments
JS_COMMENTS = re.compile(r"(?:\s|/\*(?:[^*]|\*(?!/))*\*/|//[^\n]*(?:\n|\Z))*")
ONE_STRING = re.compile(r"""\s*(?:"([^"\\]*)"|'([^'\\]*)'|`([^`\\$]*)`)\s*""")
# a block tag, a declaration or a comment shows nothing: {#if x} {:else} {/if} {@const y} {{#if}} {{else}} {{! … }}
CONTROL = re.compile(r"~?(?:[#:^!]|/[\w.-]+\s*(?:~\s*)?\Z|else\b|@(?:const|debug)\b)")


def read(text, ext, template=None, level=0):
    """The Page of a file with this extension; template is the blade.Template of a Blade or PHP file."""
    reader = _Reader(text, ext in JSX, template, level)
    if ext in SCRIPTS:
        reader.code(0, len(text), whole=True)
    else:
        front = FRONTMATTER.match(text)
        if front and ext == ".astro":
            reader.code(0, front.end(), whole=True)
        reader.nodes(front.end() if front else 0, len(text), ext in BRACES)
    return Page([reader.found[pos] for pos in sorted(reader.found)], reader.codes, reader.unseen,
                [reader.tags[start] for start in sorted(reader.tags)], sorted(reader.scopes))


def titles_document(tag):
    """True for a component that gives its title to the document: a layout or one for the page's <head>. A name in
    lower case is cut into its parts: `x-app-layout`, `x-layouts.app`, `x-seo::meta`, `app-head`."""
    if tag[:1].isupper():
        return tag.endswith(HEAD_SUFFIXES) or HEAD_COMPONENT.match(tag) is not None
    names = re.split(r"[.:]+", tag)
    return any(name.split("-")[-1] in ("layout", "layouts") for name in names) or \
        names[0][HEAD_PREFIX.match(tag).end():] in HEAD_NAMES


def shown(expression):
    """What an interpolation puts on the page: VALUE, its text when it is one string, nothing for a comment
    or a block tag. A separator under a condition shows: the values around it make it one."""
    expression = expression[JS_COMMENTS.match(expression).end():]
    if not expression or CONTROL.match(expression):
        return ""
    string = ONE_STRING.fullmatch(expression)
    if string:
        return next(g for g in string.groups() if g is not None)
    separator = conditional(expression, 0, len(expression))
    return literal(expression[slice(*separator)]) if separator else VALUE


class _Reader:
    def __init__(self, text, jsx, template, level=0):
        self.level = level
        self.source = text  # what a hit prints; the grammar is read from text
        self.text = text = template.shape if template else text
        self.constructs = template.constructs if template else None  # of Blade and PHP: start -> blade.Construct
        self.jsx = jsx
        self.found = {}  # pos -> Text
        self.codes = []  # the Code of each expression that closes
        self.unseen = []  # (start, end)
        self.tags, self.scopes = {}, set()  # start -> Tag; (start, end)
        self.ends = {}  # start of an expression or element -> its end, so nothing is read twice
        self.depth = 0
        self.closers = {}  # a closer -> its positions
        self.searched = {}  # (a pattern for attributes, the end of its search) -> the last search: where from, what
        self.open_tags = set()  # the pieces of attributes that no `>` follows: (the pattern, that end, where it starts)

    def following(self, closer, i, end):
        """The position of the next closer (a string or a pattern) from i on, before end, or None. Each closer is
        looked for once in the file, so an opener that never closes costs no reading."""
        if closer not in self.closers:
            pattern = re.compile(re.escape(closer)) if isinstance(closer, str) else closer
            self.closers[closer] = [m.start() for m in pattern.finditer(self.text)]
        places = self.closers[closer]
        at = bisect.bisect_left(places, i)
        return places[at] if at < len(places) and places[at] < end else None

    def match(self, pattern, closer, i, end):
        """pattern at i, tried only while its closer is still ahead."""
        return pattern.match(self.text, i, end) if self.following(closer, i, end) is not None else None

    def nodes(self, i, end, braces, element=False):
        """Read text nodes from i. A document goes on to end; an element stops after its closing tag, and
        returns None, with nothing kept, when it never closes."""
        text, pieces, found, stack, tag = self.text, [], [], [], None
        begin, tags = i, []
        names = Counter()  # of the elements in stack
        special = re.compile(r"[<{}]" if braces else r"[<{}@%s]" % blade.START)
        while True:
            m = special.search(text, i, end)
            j = m.start() if m else end
            if j > i:
                pieces.append(Piece(i, j, None))
            if not m:
                break
            i, blank = j + 1, None
            if text[j] == "<":
                blank = self.match(COMMENT, "-->", j, end)
                skipped = None if blank else self.skipped(j, end)
                opened = None if blank or skipped else self.tag(j, end, braces, element)
                if element and not (blank or skipped or opened):  # an operator or a type, not JSX
                    return self.unclosed(stack)
                if skipped or opened:
                    self.keep(pieces, tag, found)
                    pieces, tag = [], None
                if opened:
                    closing, name, closed, i = opened
                    tags.append(Tag(j, i, name, "close" if closing else "empty" if closed or name in VOID else "open"))
                    if closing:
                        if element and not names[name]:
                            return self.unclosed(stack)
                        while element:
                            last = stack.pop()[0]
                            names[last] -= 1
                            if last == name:
                                break
                    elif not closed:
                        tag = name
                        if name not in VOID:
                            stack.append((name, j))
                            names[name] += 1
                elif skipped:
                    i = skipped
                if (skipped or opened) and element and not stack:
                    self.found.update((t.pos, t) for t in found)
                    self.tags.update((t.start, t) for t in tags)
                    return i
                if skipped or opened:
                    continue
            elif text[j] == blade.START:
                construct = (self.constructs or {}).get(j)
                if construct:
                    i = construct.end
                    if construct.boundary:
                        self.keep(pieces, tag, found)
                        pieces, tag = [], "title" if construct.title else None
                    else:
                        pieces.append(Piece(j, i, construct.shown))
                    if construct.unseen or tag and tag.lower() == "title":
                        self.unseen.append((j, i))
                    if construct.code:
                        self.php(*construct.code)
                    continue
            elif text[j] == "@":
                blank = ANGULAR_BLOCK.match(text, j, end)
            elif text[j] == "}":
                if element:
                    return self.unclosed(stack)
                if not braces:  # it closes an Angular block
                    pieces.append(Piece(j, i, ""))
                    continue
            else:
                value = self.value(j, end, braces)
                if value:
                    pieces.append(Piece(j, *value))
                    if tag and tag.lower() == "title":
                        self.unseen.append((j, value[0]))
                    i = value[0]
                    continue
                if element:
                    return self.unclosed(stack)
            if blank:
                i = blank.end()
            pieces.append(Piece(j, i, "" if blank else None))
        if element:
            return self.unclosed(stack)
        self.keep(pieces, tag, found)
        self.found.update((t.pos, t) for t in found)
        self.tags.update((t.start, t) for t in tags)
        self.scopes.add((begin, end))
        return end

    def skipped(self, j, end):
        """The end of what holds no text node: a script, whose code is read, a stylesheet, a declaration."""
        opened = self.match(OPAQUE, ">", j, end)
        closer = opened and OPAQUE_END[opened.group(1).lower()]
        close = self.following(closer, opened.end(), end) if closer else None
        if close is not None:
            if opened.group(1).lower() == "script":
                self.code(opened.end(), close, whole=True)
            return closer.match(self.text, close).end()
        m = self.match(INSTRUCTION, "?>", j, end) or self.match(DECLARATION, ">", j, end)
        return m and m.end()

    def unclosed(self, stack):
        """None, once every open element of the stack is noted as one that never closes."""
        self.ends.update((("<", start), None) for _, start in stack)

    def value(self, j, end, braces):
        """(end, what it shows) of the interpolation at the brace j, or None when the brace is text."""
        if braces or self.text[j - 1:j] == "$":
            stop = self.code(j + 1, end)
            return stop and (stop, shown(self.text[j + 1:stop - 1]))
        tag = TEMPLATE_TAG.get(self.text[j:j + 2])
        close = self.following(tag, j + 2, end) if tag else None
        if close is not None:
            return close + 2, ""
        stop = self.mustache(j, end)
        if stop:
            value = shown(self.text[j:stop].strip("{}"))
            if value == VALUE:
                self.code(j + 2, stop - 2, whole=True)
            return stop, value
        m = ONE_BRACE.match(self.text, j, end)
        return m and (m.end(), VALUE)

    def mustache(self, j, end):
        """The end of the `{{ … }}` at j, or None."""
        close = self.following("}}", j + 2, end) if self.text.startswith("{{", j) else None
        if close is None:
            return None
        m = MUSTACHE.match(self.text, j, min(end, j + MAX_MUSTACHE))
        return m.end() if m else close + 2

    def php(self, start, end):
        """Take the PHP code between start and end, and read the text nodes of its strings that hold markup."""
        code = phpcode.read(self.source, start, end, tag=False)
        self.codes += code.codes
        for a, b, values in code.markup if self.level < MAX_LEVEL else ():
            page = self.php_string(self.source[a:b], [(x - a, y - a) for x, y in values])
            self.found.update((t.pos + a, t.shift(a)) for t in page.texts)
            self.codes += [code.shift(a) for code in page.codes]
            self.unseen += [(x + a, y + a) for x, y in page.unseen]

    def php_string(self, source, values):
        """The Page of a PHP string's text. Without values it can be a Blade template, as in a Livewire class."""
        if values:
            constructs = {a: blade.Construct(a, b, "", VALUE, None) for a, b in values}
            parts = divided(0, len(source), values)
            shape = "".join(source[a:b] if shows is None else blade.START + blade.FILL * (b - a - 1)
                            for a, b, shows in parts)
            template = blade.Template(source, shape, constructs)
        else:
            template = blade.read(source)
        return read(template.text, blade.EXT, template, self.level + 1)

    def tag(self, i, end, braces, element=False):
        """(closing, name, self-closed, end) of the tag at i, or None when `<` is text."""
        m = TAG.match(self.text, i, end) or (FRAGMENT.match(self.text, i, end) if braces else None)
        if not m or self.following(">", i, end) is None:
            return None
        start, i, read = i, m.end(), []
        if braces:
            generic = TYPE_ARGUMENTS.match(self.text, i, end)
            i = generic.end() if generic else i
        pattern = JSX_ATTRIBUTE if element else BRACES_ATTRIBUTE if braces else MUSTACHE_ATTRIBUTE
        while i is not None:
            a = self.attribute(pattern, i, end)
            place = a and (pattern, end, a.start())
            if not a or place in self.open_tags:
                break
            read.append(place)
            token, i = a.group(0), a.end()
            if token in (">", "/>"):
                return bool(m.group(1)), m.group(2), token == "/>", i
            name = ATTRIBUTE_NAME.search(self.text, max(start, a.start() - 60), a.start() + (token[0] == "="))
            name = name.group(1) if name else ""
            if token[0] == "=":
                quote = a.end() - 1
                begin = self.text.index(self.text[quote], a.start()) + 1
                if not self.unseen_attribute(m.group(2), name, a.start(), i):
                    self.quoted(m.group(2), name, begin, quote, braces)
                continue
            if token in ("{", "${"):
                i = self.code(i, end)
            elif token == "`":
                i = self.template_attribute(i, end)
            elif token == "{{":
                i = (self.value(a.start(), end, braces) or (i,))[0]
            elif token[0] != "/" or len(token) == 1:  # no comment
                break
            if i:
                self.unseen_attribute(m.group(2), name, a.start(), i)
        self.open_tags.update(read)
        return None

    def template_attribute(self, i, end):
        """The end of the template literal, Astro's value without braces, whose text starts at i, or None."""
        template = self.template(i, end)
        if template and i not in self.ends:
            self.ends[i] = None
            self.codes.append(Code(i - 1, template[0], [Atom(i - 1, *template)], "+"))
        return template and template[0]

    def attribute(self, pattern, i, end):
        """The next match of pattern from i on. The last one is kept, so openers in a row do not all look for it."""
        start, found = self.searched.get((pattern, end), (end + 1, None))
        if i < start or found and i > found.start():
            found = pattern.search(self.text, i, end)
            self.searched[pattern, end] = i, found
        return found

    def unseen_attribute(self, tag, name, start, end):
        """True when no reader sees the attribute's value as text on the page; its place is noted."""
        name = PROPERTY.match(name)
        name = name.group(1) if name else ""
        unseen = UNSEEN_ATTRIBUTE.match(name) or name == "title" and (ELEMENT.match(tag) or titles_document(tag))
        if unseen:
            self.unseen.append((start, end))
        return bool(unseen)

    def quoted(self, tag, name, start, end, braces):
        """Read an attribute's quoted value: code in a binding, else text with values in it, as a template literal."""
        if CODE_ATTRIBUTE.match(name):
            if self.constructs is not None and re.match(r":(?!:)", name) and BLADE_COMPONENT.match(tag):
                self.php(start, end)
            else:
                self.code(start, end, whole=True)
            return
        if braces and self.jsx:  # a plain string there
            return
        pieces, plain, i = [], start, start
        while True:
            m = OPENS_VALUE.search(self.text, i, end)
            if not m:
                break
            j, i = m.start(), m.end()
            construct = (self.constructs or {}).get(j)
            if construct:
                value = construct.end, construct.shown
                if construct.code:
                    self.php(*construct.code)
            else:
                value = self.value(i - 1, end, braces) if m.group(0) != blade.START else None
            if value:
                pieces += [Piece(plain, j, None), Piece(j, *value)]
                plain = i = value[0]
        if pieces and start not in self.ends:
            self.ends[start] = None
            pieces.append(Piece(plain, end, None))
            self.codes.append(Code(start, end, [Atom(start, end, pieces)], "+"))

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
        start, opened, atoms = i, [], []
        while True:
            m = CODE.search(self.text, i, end)
            if not m:
                self.ends.update((brace, None) for brace in opened)  # as this one, they never close
                if whole:
                    self.codes.append(Code(start, end, atoms, "+"))
                return None
            token, i = m.group(0), m.end()
            if token == "{":
                opened.append(i)
            elif token == "}":
                if not opened and not whole:
                    self.codes.append(Code(start, i - 1, atoms, "+"))
                    return i
                if opened:
                    opened.pop()
            elif token == "<":
                stop = self.element(m.start(), end) if self.jsx else None
                if stop:
                    i = stop
                    atoms.append(Atom(m.start(), i, [Piece(m.start(), i, VALUE)]))
            elif token == "`":
                template = self.template(i, end)
                if template:
                    i = template[0]
                    atoms.append(Atom(m.start(), *template))
            elif token == blade.START:
                construct = (self.constructs or {}).get(m.start())
                if construct:
                    i = construct.end
                    atoms.append(Atom(m.start(), i, [Piece(m.start(), i, VALUE)] if construct.shown else []))
            elif token[0] in "\"'":
                atoms.append(Atom(m.start(), i, [Piece(m.start() + 1, i - 1, None)]))
                if MARKUP.search(token):
                    self.nodes(m.start() + 1, i - 1, False)
            else:  # a comment shows nothing, a regex is a value
                comment = token[:2] in ("//", "/*")
                atoms.append(Atom(m.start(), i, [] if comment else [Piece(m.start(), i, VALUE)]))

    def element(self, i, end):
        """The end of the JSX element at i, or None when `<` is an operator or a type."""
        if ("<", i) not in self.ends:
            self.ends["<", i] = None
            self.ends["<", i] = self.nodes(i, end, True, element=True)
        return self.ends["<", i]

    def template(self, i, end):
        """(end, pieces) of the template literal whose text starts at i, or None when it never closes."""
        start = plain = i
        pieces = []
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
                separator = conditional(self.text, m.end(), i - 1)
                value = around(m.start(), i, separator) if separator else [Piece(m.start(), i, VALUE)]
                pieces += [Piece(plain, m.start(), None)] + value
                plain = i
        if MARKUP.search(self.text, start, i - 1):
            self.nodes(start, i - 1, False)
        return i, pieces + [Piece(plain, i - 1, None)]

    def keep(self, pieces, tag, found):
        """Add the text node made of pieces, without the space, comments and block tags around it."""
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
        source = self.source[first:last_end]
        if self.following("-->", first, last_end) is not None:
            source = COMMENT.sub(" ", source)
        found.append(Text(first, source, "".join(s for _, _, s, _ in parts).strip(), tag,
                          [(max(a, first), min(b, last_end)) for a, b, _, plain in parts if plain], last_end,
                          [(a, b) for a, b, shows, plain in parts if shows == VALUE and not plain]))
