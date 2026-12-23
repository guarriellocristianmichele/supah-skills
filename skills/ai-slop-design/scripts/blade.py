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
from pieces import VALUE, conditional, literal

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
CLASS_LIST = re.compile(r"%s|[()\[\]{},?]|=>" % phpcode.SKIPPED, re.S)
BAG = re.compile(r"%s|(?P<bag>(?:\$|->)attributes\b)" % phpcode.SKIPPED, re.S)  # not in a string or a comment
CALL = re.compile(r"\s*\??->\s*(\w+)\s*(?=\()")
PASSED_ON = re.compile(r"""(?<![\w:-]):attributes\s*=\s*(?:"([^"]*)"|'([^']*)')""")
ONE_STRING = re.compile(r"""\s*(?:'([^'\\]*)'|"([^"\\$]*)")\s*""")
TITLE = re.compile(r"""\(\s*(['"])title\1\s*([,)])""")
UNCLOSED = 50  # directives whose parenthesis never closes, after which a template's arguments are not read

# directives that show nothing themselves; so do @else…, @end… and any @name with an @endname. Another directive
# with arguments (@lang, @json, @include, one of the project) shows a value, and without them it is text (@handle).
SILENT = set("""if unless isset empty auth guest env production hassection sectionmissing session error can cannot
    canany switch case break default for foreach forelse while continue once php verbatim props aware use inject
    extends extendsfirst parent show stop append overwrite section push pushonce pushif prepend prependonce slot
    component componentfirst fragment script assets teleport persist csrf method class style checked selected
    disabled readonly required vite vitereactrefresh livewirestyles livewirescripts dd dump""".split())
BOUNDARY = {"extends", "section", "show", "stop", "append", "overwrite", "push", "pushonce", "pushif", "prepend",
            "prependonce", "slot", "component", "componentfirst"}


def read(text, ext=EXT):
    """The Template of a Blade file, or of a PHP file."""
    return _Reader(text, OPENER if ext == EXT else PHP_TAG).template()


def class_strings(template):
    """(offset, string, certain) of every class string in the arguments of @class, and of merge() and class() on an
    attribute bag, printed or passed on: `{{ $attributes->merge([…]) }}`, `{{ $slot->attributes->class([…]) }}`,
    `:attributes="$attributes->class([…])"`. certain: no condition decides whether the element has it."""
    text = template.text
    for construct in template.constructs.values():
        if not construct.code:
            continue
        if construct.name == "class":
            yield from _class_list(text, *construct.code)
        elif not text.startswith("@{", construct.start):  # `@{{ … }}` shows its code
            yield from _bag(text, *construct.code)
    for m in PASSED_ON.finditer(template.shape):
        yield from _bag(text, *m.span(m.lastindex))


def _class_list(text, start, end):
    """The strings of a list of classes: its elements, and the keys of the ones with a condition."""
    for before, after in _entries(text, start, end):
        for offset, string, certain in before:
            yield offset, string, certain and after is None


def _merged(text, start, end):
    """The strings of the `class` in the attributes given to merge()."""
    for before, after in _entries(text, start, end):
        if [string for _, string, _ in before] == ["class"]:
            yield from after or ()


BAG_CALLS = {"class": _class_list, "merge": _merged}


def _bag(text, start, end):
    """The class strings given to the attribute bags of the PHP between start and end, through every chained call."""
    i = start
    while True:
        m = BAG.search(text, i, end)
        if not m:
            return
        i = m.end()
        call = m.group("bag") and CALL.match(text, i, end)
        while call:
            close = phpcode.closing(text, call.end(), end)
            if not close:
                return
            read = BAG_CALLS.get(call.group(1))
            if read:
                yield from read(text, call.end() + 1, close - 1)
            i = close
            call = CALL.match(text, i, end)


def _entries(text, start, end):
    """(before, after) for each entry of the array between start and end, or for an argument that is not one: its
    strings before the `=>`, and the ones after it or None without. A string is (offset, string, certain): one after
    a `?` or in the brackets of a call, a match or an array is one of several."""
    depth, before, after, choice = 0, [], None, False
    for m in CLASS_LIST.finditer(text, start, end):
        token = m.group(0)
        if token in "([{":
            depth += 1
        elif token in ")]}":
            depth -= 1
        elif token == "?":
            choice = True
        elif token in (",", "=>"):
            if depth <= 1 and token == ",":
                yield before, after
                before, after, choice = [], None, False
            elif depth <= 1:
                after, choice = [], False
        elif token[0] in "'\"":
            (before if after is None else after).append((m.start(), token[1:-1], depth <= 1 and not choice))
    yield before, after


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
            shown = self.shown(i, stop) if opener == "<?=" else VALUE if prints else ""
            return Construct(start, php.end, "", shown, (i, stop))
        if opener.startswith("@@"):
            return None
        closer = CLOSER.get(opener.lstrip("@"))
        if closer:
            end = self.after(closer, i)
            if not end:
                return None
            stop = end - len(closer)
            return Construct(start, end, "", self.shown(i, stop), (i, stop))
        return self.directive(start, i, opener[1:].lower())

    def shown(self, start, end):
        """What an echo of the PHP between start and end puts on the page."""
        code = self.text[start:end]
        string = ONE_STRING.fullmatch(code)
        if string:
            return string.group(1) or string.group(2) or ""
        separator = conditional(self.text, start, end)
        return literal(self.text[slice(*separator)]) if separator else VALUE if code.strip() else ""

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
        end = phpcode.closing(self.text, i) if self.unclosed < UNCLOSED else None
        self.unclosed += end is None
        return end
