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

# a class attribute, or a string of classes in code. certain: no condition decides whether the element has it
ClassString = namedtuple("ClassString", "pos value certain", defaults=(True,))

OPENER = re.compile(r"@?(?:\{\{\{|\{\{(?!--)|\{!!)|\{\{--|<\?(?:php\b|=)|@@\w+|(?<!\w)@\w+(?:::\w+)?")
PHP_TAG = re.compile(r"<\?(?:php\b|=|(?=\s))", re.I)
PRINTS = re.compile(r"(?<![\w$>:\\])(?:echo|print|printf|the_\w+|_ex?|esc_\w+_e)\b")  # the_title() and _e() of WordPress
ARGUMENTS = re.compile(r"[ \t]*\(")
CLOSER = {"{{{": "}}}", "{{": "}}", "{!!": "!!}"}
TOKEN = re.compile(r"%s|(?<![\w$>:])(?:match|array)\s*\(|\?(?:\??->|\?|:)?|[()\[\]{},]|=>" % phpcode.SKIPPED, re.S)
BAG = re.compile(r"%s|(?P<bag>(?:\$|->)attributes\b)" % phpcode.SKIPPED, re.S)  # not in a string or a comment
CALL = re.compile(r"\s*\??->\s*(\w+)\s*(?=\()")
PASSED_ON = re.compile(r"""(?<![\w:-]):attributes\s*=\s*(?:"([^"]*)"|'([^']*)')""")
ONE_STRING = re.compile(r"""\s*(?:'([^'\\]*)'|"([^"\\$]*)")\s*""")
TITLE = re.compile(r"""\(\s*(['"])title\1\s*([,)])""")
DEEPEST = 20  # brackets in brackets that the arguments of a call are read through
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
    """The ClassStrings in the arguments of @class, and of merge() and class() on an attribute bag, printed or passed
    on: `{{ $attributes->merge([…]) }}`, `{{ $slot->attributes->class([…]) }}`,
    `:attributes="$attributes->class([…])"`."""
    text = template.text
    for construct in template.constructs.values():
        if not construct.code:
            continue
        if construct.name == "class":
            yield from _Arguments(text, *construct.code).classes()
        elif not text.startswith("@{", construct.start):  # `@{{ … }}` shows its code
            yield from _bag(text, *construct.code)
    for m in PASSED_ON.finditer(template.shape):
        yield from _bag(text, *m.span(m.lastindex))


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
            if call.group(1) == "class":
                yield from _Arguments(text, call.end() + 1, close - 1).classes()
            elif call.group(1) == "merge":
                yield from _Arguments(text, call.end() + 1, close - 1).merged()
            i = close
            call = CALL.match(text, i, end)


class _Arguments:
    """The arguments of a call, cut into tokens: strings, brackets, commas, `=>` and the marks of a condition.

    An array is a list of classes, `['p-4', 'mt-2' => $a]`, whose keys are classes; a map read by its key,
    `['sm' => 'p-2', 'lg' => 'p-4'][$size]`, or the arms of a match, whose values are; or an index, `$sizes['sm']`,
    which holds none. A string that a condition picks, or in the brackets of a call, is not certain."""

    def __init__(self, text, start, end):
        self.text, self.tokens, self.closes, opened = text, [], {}, []
        for m in TOKEN.finditer(text, start, end):
            token = m.group(0)
            if token[0] in "/#<" or token.endswith("->"):  # a comment, a heredoc, `?->`
                continue
            if token[0] not in "'\"":
                if token[-1] in "([{":
                    opened.append(len(self.tokens))
                elif token in ")]}" and opened:
                    self.closes[opened.pop()] = len(self.tokens)
            self.tokens.append((m.start(), token))

    def classes(self):
        """The strings of a list of classes, or of the string given in its place."""
        return [c for _, _, i, stop in self.entries(0, len(self.tokens)) for c in self.strings(i, stop)]

    def merged(self):
        """The strings of the `class` in the attributes given to merge()."""
        return self.attributes(0, len(self.tokens), True)

    def entries(self, i, stop):
        """(key, arrow, start, end) for each entry between two tokens: where its key starts and the `=>` after it, both
        None without a key, then where its value starts and ends."""
        key, arrow, start = None, None, i
        while i < stop:
            token = self.tokens[i][1]
            if token == ",":
                yield key, arrow, start, i
                key, arrow, start = None, None, i + 1
            elif token == "=>" and arrow is None:
                key, arrow, start = start, i, i + 1
            i = self.closes.get(i, i) + 1
        yield key, arrow, start, stop

    def is_index(self, i):
        """True when the bracket at i holds an index, `$sizes['sm']`."""
        return i < len(self.tokens) and self.tokens[i][1] == "[" and \
            re.search(r"[\w\])}'\"]\s*\Z", self.text[max(0, self.tokens[i][0] - 20):self.tokens[i][0]]) is not None

    def strings(self, i, stop, certain=True, depth=0):
        """The class strings of the value between two tokens."""
        found = []
        while i < stop:
            pos, token = self.tokens[i]
            close = self.closes.get(i, i)
            if token[0] in "'\"":
                found.append(ClassString(pos, token[1:-1], certain))
            elif token == "?":  # what comes before it is the condition
                found, certain = [], False
            elif token in ("??", "?:"):
                certain = False
            elif close > i and depth < DEEPEST and not token.startswith("match") and not self.is_index(i):
                array, arms = token == "[" or token.startswith("array"), token == "{"
                keyed = arms or array and self.is_index(close + 1)
                for key, arrow, start, end in self.entries(i + 1, close):
                    if arrow is None and not arms:
                        found += self.strings(start, end, certain and array and not keyed, depth + 1)
                    elif arrow is not None and keyed:
                        found += self.strings(start, end, False, depth + 1)
                    elif array:
                        found += self.strings(key, arrow, False, depth + 1)
            i = close + 1
        return found

    def attributes(self, i, stop, certain, depth=0):
        """The strings of the `class` in each array between two tokens: one array, those that a condition, a match or a
        key picks from, or those joined with `+` or array_merge()."""
        found = []
        while i < stop:
            token = self.tokens[i][1]
            close = self.closes.get(i, i)
            if token in ("?", "??", "?:"):
                certain = False
            elif close > i and depth < DEEPEST and token[0] not in "'\"" and not token.startswith("match") \
                    and not self.is_index(i):
                keyed = token == "{" or self.is_index(close + 1)
                for key, arrow, start, end in self.entries(i + 1, close):
                    if keyed or token == "(":
                        found += self.attributes(start, end, certain and not keyed, depth + 1)
                    elif arrow is not None and arrow == key + 1 and self.tokens[key][1][1:-1] == "class":
                        found += self.strings(start, end, certain)
            i = close + 1
        return found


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
