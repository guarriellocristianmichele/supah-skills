"""Blade and PHP templates for designscan.py: where their values, directives and PHP are. Stdlib only.

PHP inside markup holds `->`, `=>`, comparisons and quotes, which read as the end of a tag or of an attribute.
read() finds each construct (an echo, a directive with its arguments, a PHP block) and gives the template's
shape: the same text at the same offsets with every construct filled in, so a pattern for markup runs on the
shape and what it found is sliced from the text. textnodes.py reads the nodes of the shape and asks the
constructs what each one shows; phpcode.py reads the PHP in them. In a plain PHP file only the PHP tags are
constructs, so a class is one construct and has no markup.
"""
import re
from collections import namedtuple

import phpcode
from phpcode import VALUE

EXT = ".blade.php"
PHP_EXT = ".php"
START, FILL = "\u16a0", "\u16a1"  # a construct in the shape: letters, so it is a word in a tag, a class or a script

# start, end: its place. name: a directive's name in lower case, "" for an echo or a PHP tag. shown: what it puts on
# the page, VALUE, a string's text or "". code: the (start, end) of its PHP, None without. boundary: what follows
# goes elsewhere on the page. title: a block that holds the document's title. unseen: it holds the title itself.
Construct = namedtuple("Construct", "start end name shown code boundary title unseen",
                       defaults=(False,) * 3)

# text: the template with its comments blanked. shape: the text with each construct filled. constructs: by start.
Template = namedtuple("Template", "text shape constructs")

OPENER = re.compile(r"@?(?:\{\{\{|\{\{(?!--)|\{!!)|\{\{--|<\?(?:php\b|=)|@@\w+|(?<!\w)@\w+(?:::\w+)?")
PHP_TAG = re.compile(r"<\?(?:php\b|=|(?=\s))", re.I)
PRINTS = re.compile(r"(?<![\w$>:\\])(?:echo|print|printf|the_\w+|_ex?|esc_\w+_e)\b")  # the_title() and _e() of WordPress
ARGUMENTS = re.compile(r"[ \t]*\(")
CLOSER = {"{{{": "}}}", "{{": "}}", "{!!": "!!}"}
# each alternative goes on to the end when it never closes, so no text is read twice
PHP_STRING = r"""'(?:[^'\\]|\\.)*(?:'|\\?\Z)|"(?:[^"\\]|\\.)*(?:"|\\?\Z)"""
PHP_COMMENT = r"/\*(?:.*?\*/|.*)|//[^\n]*|#(?!\[)[^\n]*"
PHP = re.compile("%s|%s" % (PHP_STRING, PHP_COMMENT), re.S)
PARENTHESES = re.compile("%s|[()]" % PHP.pattern, re.S)
CLASS_LIST = re.compile(r"%s|[()\[\]{},]|=>" % PHP.pattern, re.S)
ONE_STRING = re.compile(r"""\s*(?:'([^'\\]*)'|"([^"\\$]*)")\s*""")
TITLE = re.compile(r"""\(\s*(['"])title\1\s*([,)])""")
UNCLOSED = 50  # directives whose parenthesis never closes, after which a template's arguments are not read

# directives that show nothing themselves; so do @else…, @end… and any @name with an @endname. Another directive
# with arguments (@lang, @json, @include, one of the project) shows a value, and without them it is text (@handle).
SILENT = set("""if unless isset empty auth guest env production hassection sectionmissing session error can cannot
    canany switch case break default for foreach forelse while continue once php verbatim props aware use inject
    extends extendsfirst parent show stop append overwrite section push pushonce pushif prepend prependonce slot
    component componentfirst fragment script assets teleport persist csrf method class style checked selected
    disabled readonly required vite vitereactrefresh livewirestyles livewirescripts dd dump unset""".split())
BOUNDARY = {"extends", "section", "show", "stop", "append", "overwrite", "push", "pushonce", "pushif", "prepend",
            "prependonce", "slot", "component", "componentfirst"}


def read(text, ext=EXT):
    """The Template of a Blade file, or of a PHP file."""
    return _Reader(text, OPENER if ext == EXT else PHP_TAG).template()


def class_strings(text, start, end):
    """(offset, string) of every class string in the arguments of @class: the elements of its array, and the keys
    of the ones with a condition."""
    depth, condition = 0, False
    for m in CLASS_LIST.finditer(text, start, end):
        token = m.group(0)
        if token in "([{":
            depth += 1
        elif token in ")]}":
            depth -= 1
        elif token in (",", "=>"):
            if depth <= 1:
                condition = token == "=>"
        elif token[0] in "'\"" and not condition:
            yield m.start(), token[1:-1]


class _Reader:
    def __init__(self, text, opener):
        self.text, self.opener = text, opener
        self.last = {closer: text.rfind(closer) for closer in ("--}}", "}}}", "}}", "!!}", "@endphp")}
        self.blocks = {name.lower() for name in re.findall(r"@end(\w+)", text)}
        self.unclosed = 0

    def template(self):
        text, shape, constructs, i, copied = [], [], {}, 0, 0
        while True:
            m = self.opener.search(self.text, i)
            if not m:
                break
            i = m.end()
            if m.group(0) == "{{--":
                end = self.after("--}}", i)
                if end:
                    blank = re.sub(r"[^\n]", " ", self.text[m.start():end])
                    text += [self.text[copied:m.start()], blank]
                    shape += [self.text[copied:m.start()], blank]
                    i = copied = end
                continue
            found = self.construct(m)
            if found:
                start, i = found[:2]
                constructs[start] = found
                text += [self.text[copied:start], self.text[start:i]]
                # `<{{ $tag }} class="…">` opens an element, whose name starts with a letter
                first = "x" if re.search(r"</?\Z", self.text[max(0, start - 2):start]) else START
                shape += [self.text[copied:start], first + FILL * (i - start - 1)]
                copied = i
        rest = self.text[copied:]
        return Template("".join(text) + rest, "".join(shape) + rest, constructs)

    def after(self, closer, i):
        """The end of the next closer at or after i, or None."""
        return self.text.index(closer, i) + len(closer) if i <= self.last[closer] else None

    def construct(self, m):
        """The Construct that m opens, or None when it is text."""
        start, i, opener = m.start(), m.end(), m.group(0)
        if opener.startswith("<?"):
            php = phpcode.read(self.text, i, len(self.text))
            stop = php.codes[-1][1]
            prints = opener == "<?=" or PRINTS.search(self.text, i, stop)
            return Construct(start, php.end, "", VALUE if prints else "", (i, stop))
        if opener.startswith("@@"):
            return None
        closer = CLOSER.get(opener.lstrip("@"))
        if closer:
            end = self.after(closer, i)
            if not end:
                return None
            code = self.text[i:end - len(closer)]
            string = ONE_STRING.fullmatch(code)
            shown = (string.group(1) or string.group(2) or "") if string else VALUE if code.strip() else ""
            return Construct(start, end, "", shown, (i, i + len(code)))
        return self.directive(start, i, opener[1:].lower())

    def directive(self, start, i, name):
        arguments = ARGUMENTS.match(self.text, i)
        end = self.closing(arguments.end() - 1) if arguments else None
        if name == "php" and not end:
            end = self.after("@endphp", i)
            return end and Construct(start, end, name, "", (i, end - len("@endphp")))
        silent = name in SILENT or name in self.blocks or name.startswith(("else", "end"))
        if not end and not silent:
            return None
        title = TITLE.match(self.text, arguments.end() - 1) if end and name in ("section", "yield") else None
        return Construct(start, end or i, name, "" if silent else VALUE, end and (arguments.end(), end - 1),
                         name in BOUNDARY or name.startswith("end") and name[3:] in BOUNDARY,
                         bool(title) and name == "section" and title.group(2) == ")", bool(title))

    def closing(self, i):
        """The position after the parenthesis that closes the one at i, or None."""
        depth = 0
        if self.unclosed < UNCLOSED:
            for m in PARENTHESES.finditer(self.text, i):
                depth += {"(": 1, ")": -1}.get(m.group(0), 0)
                if not depth:
                    return m.end()
            self.unclosed += 1
        return None
