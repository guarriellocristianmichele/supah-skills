"""JavaScript and TypeScript values for the route readers: literals, calls, imports and exports. Stdlib only.

A reader asks two things. A Module is one file: uses() finds the calls it makes to a function of a package, drawn() the
JSX elements of a component of one, calls() the calls to a function or a method by its name, decorated() and of_type()
what a decorator or a type is given to, and imports() the files it names. Sources is the project: it follows a node to
the value it stands for, through constants, enums, object literals, functions that only return a value (its parameters
are the arguments of the call), imports and re-exports. Nothing is run and nothing is guessed: what cannot be told from
the source stays a node that is no string, no array and no object. No framework is known here.

A file that is not valid JavaScript is read as far as it goes. Reading is bounded: nested expressions by MAX_DEPTH, the
whole project by MAX_STEPS, so a hostile file ends in a value that is not known, not in a crash or a long wait.
"""
import bisect
import heapq
import html
import posixpath
import re
from collections import namedtuple

EXTS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".mts"}
MAX_DEPTH = 80  # nested expressions, or values that lead to one another; each one is up to seven Python frames
# values followed in one project. Past it each part that calls fresh() has LATE_STEPS of its own, up to twice the limit
MAX_STEPS, LATE_STEPS = 500000, 5000
MAX_REBUILT = 50  # values of a variable that is made again out of itself
MAX_FILLED = 60  # nodes inside one another that a call's arguments are put in

# Every node starts with its first and last position in the text of its file.
String = namedtuple("String", "start end value")
Concat = namedtuple("Concat", "start end parts")  # a template string, or strings joined with +
Array = namedtuple("Array", "start end items")
Object = namedtuple("Object", "start end members")  # Property and Spread, in order; an enum is one too
Property = namedtuple("Property", "start end key value")  # key: a string, or the node of a computed key
Spread = namedtuple("Spread", "start end value")
Name = namedtuple("Name", "start end name")
Member = namedtuple("Member", "start end object key")  # key: as in Property
Call = namedtuple("Call", "start end callee args")
Function = namedtuple("Function", "start end params body scope")  # params: [Param]. scope: where its body starts
# key: what a pattern takes it from, `({ key: name })`, or None. place: its argument's, None when that cannot be told.
# after: the token after its name, where a default may be
Param = namedtuple("Param", "name key place after")
Block = namedtuple("Block", "first last")  # the body of a function that is no expression, as its two brace tokens
Choice = namedtuple("Choice", "start end options")  # one of these at run time: a ? b : c, a || b, a && b
Imported = namedtuple("Imported", "start end source name")  # name: an export, or "*" for the module, as import() gives
# <a b={c}>…</a>. name: the node of a component, the String "a" of a tag in lower case, None for a fragment <>…</>.
# props: an Object, where an attribute alone holds the Name `true`. children: nodes and Spread, without the text.
Element = namedtuple("Element", "start end name props children")
Missing = namedtuple("Missing", "start end source")  # an import that leads to no file or export of the project
Other = namedtuple("Other", "start end")  # anything else

# a node and the file it is in. node None: the file as a whole, one that is no script or exports nothing.
# call: the At of the call of a project's function that made it, for a value that options() or items() gives
At = namedtuple("At", "path node call", defaults=(None,))


class Given(namedtuple("Given", "start end at")):
    """A parameter's name in what a call gives back. at: the At of the argument. Calls inside one another nest these, so
    two are equal only when they are one."""
    __slots__ = ()
    __eq__, __ne__, __hash__ = object.__eq__, object.__ne__, object.__hash__


Token = namedtuple("Token", "kind text start end")

SPACE = re.compile(r"(?:\s+|//[^\n]*|/\*(?:[^*]|\*(?!/))*(?:\*/|\*?\Z))+")
TOKEN = re.compile(
    r"""(?P<name>(?:[^\W\d]|\$)[\w$]*)|(?P<number>\.?\d[\w.]*)"""
    r"""|(?P<string>'(?:[^'\\\n]|\\.)*(?:'|(?=\n)|\\?\Z)|"(?:[^"\\\n]|\\.)*(?:"|(?=\n)|\\?\Z))"""
    r"""|(?P<punct>=>|\.\.\.|\?\.(?!\d)|(?:\?\?|&&|\|\|)=?|[=!]==?|<=|\+\+|--|[-+*/%&|^]=|.)""", re.S)
REGEX = re.compile(r"/(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\[\n])+/\w*")
CHUNK = re.compile(r"(?:[^`\\$]|\\.|\$(?!\{))+", re.S)
TAG = re.compile(r"<\s*(?:(?=>)|(?P<name>[^\W\d][\w$.:-]*|\$[\w$.]*)"  # and not the type parameters of `<T,>(a: T) => a`
                 r"(?:<[^<>]{0,500}(?:<[^<>]{0,500}>[^<>]{0,500}){0,9}>)?(?!\s*[,=]|\s+extends\s)(?=[\s/>{]))")
ATTRIBUTE = re.compile(r"""(?P<attribute>[\w$][\w$:.-]*)|(?P<text>"[^"]*"|'[^']*')|(?P<punct>[={])|(?P<ends>/>|>)""")
TEXT = re.compile(r"[^<{]+")
ALONE = set("()[]{},;:~@#")  # characters that are a token whatever follows
WORDS = {"name", "punct"}
CLOSING = re.compile(r"</\s*([\w$][\w$.:-]*)?")  # its `>` is looked for apart: no two parts here can match one character
ESCAPE = re.compile(r"\\(?:u\{([0-9a-fA-F]{1,6})\}|u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2})|(\r\n|.))", re.S)
ESCAPED = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0", "\n": "", "\r\n": ""}
ASSIGNS = re.compile(r"[^=!<>]*=")
CLOSES = {"(": ")", "[": "]", "{": "}", "${": "}", "<": "</"}
BEFORE_REGEX = {"return", "typeof", "case", "in", "of", "delete", "void", "throw", "new", "else", "do", "await",
                "yield", "default"}
PREFIXES = {"!", "-", "+", "~", "++", "--", "typeof", "void", "delete"}
STATEMENTS = {"if", "for", "while", "switch", "catch", "with"}
OPERATORS = {"*", "/", "%", "-", "<", ">", "<=", "==", "===", "!=", "!==", "&", "|", "^", "=", "in", "instanceof"}
DECLARES = {"=>", ")", "import", "export", "const", "let", "var", "function", "class", "enum"}  # what may bind a name
MODIFIERS = {"public", "private", "protected", "readonly"}  # of a constructor's parameter
BEFORE_TYPE = {"|", "&", "-", "keyof", "typeof", "readonly", "unique", "infer", "asserts", "new", "abstract"}
FALSY = {"undefined", "null", "false"}


def unescape(text):
    """The characters a string's text stands for. Half a surrogate pair, which no file can hold, becomes U+FFFD."""
    def character(m):
        code = m.group(1) or m.group(2) or m.group(3)
        if code:
            return chr(int(code, 16)) if int(code, 16) < 0x110000 else ""
        return ESCAPED.get(m.group(4), m.group(4))
    if "\\" not in text:
        return text
    return ESCAPE.sub(character, text).encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def _innermost(scopes):
    """(positions, scopes): from each position up to the next one, the scope that starts last of those around it, the first
    in the list when several do, or None."""
    starts, found, around = [], [], []  # around: a heap, the innermost on top
    order = sorted(range(len(scopes)), key=lambda i: scopes[i][0], reverse=True)
    for pos in sorted({edge for scope in scopes for edge in scope[:2]}):
        while order and scopes[order[-1]][0] == pos:
            heapq.heappush(around, (-pos, order.pop()))
        while around and scopes[around[0][1]][1] <= pos:
            heapq.heappop(around)
        starts.append(pos)
        found.append(scopes[around[0][1]] if around else None)
    return starts, found


class Module:
    """One file. text and line() place a node; the values a node leads to come from Sources."""

    def __init__(self, text, typed=False):
        self.text, self.typed = text, typed  # typed: `<T>` opens a type here, not an element
        self.tokens, self.pair, self.block = [], {}, []
        self.depth, self.parsed, self.called, self.placed, self.elements = 0, {}, {}, {}, {}
        self._lex()
        self.words = [t.text if t.kind in WORDS else "" for t in self.tokens]  # what word() gives, asked for all the time
        self.names = {}  # name -> [(start of its scope, end, what it holds)]: a token index, a node or None
        self.newlines = None  # where they are, once line() is asked
        self.scopes = {}  # name -> its _innermost(), once all is declared
        self.exports, self.stars = {}, []  # name -> a token index or a node; the modules of `export * from`
        self.functions = {}  # the first token of each function's block -> its last
        self.assigned = {}  # name -> the places where it is given a value
        self.first = {}  # (name, scope) -> the first value of a variable that is given one again
        self.remade, self.defaults, self.returns = {}, {}, {}  # what rebuilt(), default() and returned() found
        self._declare()

    def line(self, pos):
        if self.newlines is None:
            self.newlines = [m.start() for m in re.finditer("\n", self.text)]
        return bisect.bisect_left(self.newlines, pos) + 1

    def source(self, node):
        return self.text[node.start:node.end]

    def calls(self, name):
        """The calls to a function or a method of this name, in order: `name(…)` and `x.name(…)`."""
        if name not in self.called:
            self.called[name] = [node for i in self._places(name) if self.word(i - 1) != "function"
                                 for node in self._called(i)]
        return self.called[name]

    def _places(self, name):
        """The tokens that are this name."""
        if not self.placed:
            for i, token in enumerate(self.tokens):
                if token.kind == "name":
                    self.placed.setdefault(token.text, []).append(i)
        return self.placed.get(name, ())

    def _called(self, i):
        """The Call whose function is named by token i, in a list, or an empty one."""
        first = i
        while self.word(first - 1) in (".", "?.") and self.kind(first - 2) == "name":
            first -= 2
        node = self._chain(first, len(self.tokens))[0]
        while isinstance(node, (Call, Member)):
            if isinstance(node, Call) and node.callee.end == self.tokens[i].end:
                return [node]
            node = node.callee if isinstance(node, Call) else node.object
        return []

    def uses(self, name, *packages):
        """The calls to what one of these packages exports as name, under any name this file gives it. A name the file
        does not bind counts too: a build tool may import it."""
        given = [local for local, scopes in self.names.items() if any(self._gives(s[2], name, packages) for s in scopes)]
        if given:  # else no call can have it among its arguments
            given = [local for local, scopes in self.names.items()
                     if local in given or any(self._wraps(s[2], name, packages) for s in scopes)]
        found = [c for local in {name, *given} for c in self.calls(local) if self.means(c.callee, name, *packages)]
        return sorted(found, key=lambda c: c.start)

    def drawn(self, name, *packages):
        """The JSX elements of what one of these packages exports as name, in order, as uses() finds its calls."""
        found = [self._element(i) for i, token in enumerate(self.tokens) if i in self.pair and token.text == "<"]
        return [e for e in found if isinstance(e, Element) and self.means(e.name, name, *packages)]

    def means(self, node, name, *packages):
        """True for a name, or a member of a module, that stands for what one of these packages exports as name, or for
        what a call made of it: `const SentryRoutes = wrap(Routes)`."""
        named, wanted = (node.object, "*") if isinstance(node, Member) and node.key == name else (node, name)
        if not isinstance(named, Name):
            return False
        scope = self._bound(named.name, named.start)
        if not scope:
            return named == node and named.name == name
        return self._gives(scope[2], wanted, packages) or named == node and self._wraps(scope[2], name, packages)

    def _gives(self, held, name, packages):
        return isinstance(held, Imported) and held.source in packages and held.name == name

    def _wraps(self, held, name, packages):
        """True for a call with what the packages export as name among its arguments."""
        node = self._node(held) if self.kind(held if isinstance(held, int) else -1) == "name" else None
        args = [arg for arg in node.args if isinstance(arg, Name)] if isinstance(node, Call) else []
        return any(self._gives(scope[2], name, packages) for arg in args for scope in [self._bound(arg.name, arg.start)] if scope)

    def imports(self):
        """What the file imports, exports from or requires, as written, comments left out."""
        found = []
        for i, token in enumerate(self.tokens):
            before = i - 1 - (self.word(i - 1) == "(" and self.word(i - 2) in ("import", "require"))
            if token.kind == "string" and self.word(before) in ("from", "import", "require"):
                found.append(self._string(token))
        return found

    def texts(self, start, end):
        """The strings in the code between two positions, in order: a String, or a Concat for one put together."""
        i, last = (bisect.bisect_left(self.tokens, pos, key=lambda t: t.start) for pos in (start, end))
        found = []
        while i < last:
            if self.kind(i) != "string" and self.word(i) != "`":
                i += 1
                continue
            node, i = self._primary(i, last)
            parts = [node]
            while i < last and self.word(i) == "+":
                node, i = self._operand(i + 1, last)
                parts.append(node)
            found.append(parts[0] if len(parts) == 1 else Concat(parts[0].start, node.end, parts))
        return [node for node in found if isinstance(node, (String, Concat))]

    def decorated(self, call):
        """The class that a decorator stands before, `@Component({…}) export class A {}`, or None. call: the decorator's."""
        i = bisect.bisect_left(self.tokens, call.end, key=lambda token: token.start)
        while self.word(i) == "@":
            i = self._chain(i + 1, len(self.tokens))[1]
        while self.word(i) in ("export", "default", "declare", "abstract"):
            i += 1
        return self._node(i) if self.word(i) == "class" else None

    def of_type(self, name):
        """The values this file declares with the type name or an array of it, or gives it with `as` or `satisfies`."""
        found = []
        for i in self._places(name):
            before, after = i - 1, i + 1
            while self.word(before) in ("<", "Array", "ReadonlyArray", "readonly"):
                before -= 1
            while self.word(after) in ("[", "]", ">"):
                after += 1
            if self.word(before) == ":" and self.word(after) == "=":
                found.append(self._node(after + 1))
            elif self.word(before) in ("as", "satisfies"):
                before -= 2 * (self.word(before - 1) == "const")
                if self.word(before - 1) in ("]", "}") and before - 1 in self.pair:
                    found.append(self._node(self.pair[before - 1]))
        return found

    def value(self, name, pos):
        """What a name used at pos holds: a node, or None when the file does not say."""
        scope = self._bound(name, pos)
        return self._node(scope[2]) if scope else None

    def _bound(self, name, pos):
        """The innermost scope that binds a name used at pos, or None."""
        if name not in self.scopes:
            self.scopes[name] = _innermost(self.names.get(name, ()))
        starts, scopes = self.scopes[name]
        i = bisect.bisect_right(starts, pos)
        return scopes[i - 1] if i else None

    def export(self, name):
        return self._node(self.exports.get(name))

    def returned(self, function):
        """The node a function gives back: its only one, a Choice between several, or None."""
        if not isinstance(function.body, Block):
            return function.body
        if function.body.first not in self.returns:
            self.returns[function.body.first] = self._returned(function)
        return self.returns[function.body.first]

    def _returned(self, function):
        found, i = [], function.body.first + 1
        while i < function.body.last:
            if i in self.functions:  # a function inside this one
                i = self.functions[i]
            elif self.word(i) == "return" and self.word(i - 1) not in (".", "?."):
                if self.word(i + 1) not in (";", "}", ":"):
                    found.append(self._node(i + 1))
            i += 1
        return found[0] if len(found) == 1 else Choice(function.start, function.end, found) if found else None

    # --- tokens ---

    def word(self, i):
        """The text of a token that is a name or punctuation, or "" for any other one."""
        return self.words[i] if 0 <= i < len(self.words) else ""

    def kind(self, i):
        return self.tokens[i].kind if 0 <= i < len(self.tokens) else ""

    def _lex(self):
        """Cut the text into tokens. pair joins each bracket and backtick with its other half, both ways; block is
        the brace a token is in, or None at the top. A bracket that never closes has no pair and holds nothing."""
        text, tokens, opened, i = self.text, self.tokens, [], 0
        inside = []  # the bracket each token is in
        waiting = {")": 0, "]": 0, "}": 0, "`": 0, "</": 0}
        filled = set()  # the elements whose opening tag has ended: what follows is their children
        ends = {m.group(1) or "": m.start() for m in CLOSING.finditer(text)} if not self.typed else {}

        # code: the text at i is in no template string and no element, as almost all is; first: the bracket it is in then
        new, code, first = tuple.__new__, False, None

        def add(kind, start, end):
            tokens.append(new(Token, (kind, text[start:end], start, end)))
            inside.append(opened[-1] if opened else None)

        def close(sign):
            if not waiting[sign]:
                return
            while opened:
                first = opened.pop()
                its = CLOSES.get(tokens[first].text, "`")
                waiting[its] -= 1
                if its == sign:
                    self.pair[first], self.pair[len(tokens)] = len(tokens), first
                    return

        while i < len(text):
            if not code:
                first = opened[-1] if opened else None
                code = first is None or tokens[first].text != "`" and tokens[first].kind != "tag"
            if code:
                sign = text[i]
                if sign in ALONE:
                    if sign in CLOSES:
                        opened.append(len(tokens))
                        waiting[CLOSES[sign]] += 1
                    elif sign in waiting:
                        close(sign)
                        first, code = opened[-1] if opened else None, False
                    tokens.append(new(Token, ("punct", sign, i, i + 1)))
                    inside.append(first)
                    if sign in CLOSES:
                        first = opened[-1]
                    i += 1
                    continue
                m = SPACE.match(text, i) if sign <= " " or sign == "/" or sign > "~" else None
                if m:
                    i = m.end()
                    continue
                if sign not in "/<`":  # no regex, no tag, no template string
                    m = TOKEN.match(text, i)
                    end = m.end()
                    tokens.append(new(Token, (m.lastgroup, m.group(), i, end)))
                    inside.append(first)
                    i = end
                    continue
                code = False
            if opened and tokens[opened[-1]].text == "`":  # the text of a template string
                m = CHUNK.match(text, i)
                if m:
                    add("chunk", i, m.end())
                    i = m.end()
                elif text[i] == "`":
                    close("`")
                    add("punct", i, i + 1)
                    i += 1
                elif text.startswith("${", i):
                    add("punct", i, i + 2)
                    opened.append(len(tokens) - 1)
                    waiting["}"] += 1
                    i += 2
                else:  # a backslash at the end of the file
                    i += 1
                continue
            tag = opened[-1] if opened and tokens[opened[-1]].kind == "tag" else None
            among = tag in filled  # among the children of an element, where all but tags and braces is text
            m = (TEXT if among else SPACE).match(text, i)
            if m:
                i = m.end()
                continue
            if tag is not None and not (among and text[i] == "{"):
                m = (CLOSING if among else ATTRIBUTE).match(text, i)
                end = m.end() if m else i
                if among and m:
                    end = text.find(">", end, end + 200) + 1
                    m = m if end else None
                if among and m or m and m.group("ends") == "/>":
                    close("</")
                    add("tag", i, end)
                elif m and m.group("ends"):
                    if ends.get(tokens[tag + 1].text if tokens[tag + 1:] else "", -1) < i:
                        m = None  # nothing closes it: a type parameter
                    else:
                        add("tag", i, m.end())
                        filled.add(tag)
                elif m:
                    add(m.lastgroup, i, m.end())
                    if m.group(0) == "{":
                        opened.append(len(tokens) - 1)
                        waiting["}"] += 1
                if m:
                    i = end
                    continue
                if not among:  # no element after all
                    opened.pop()
                    waiting["</"] -= 1
                    tokens[tag] = tokens[tag]._replace(kind="punct")
                    if len(tokens) > tag + 1 and tokens[tag + 1].kind == "tagname":
                        tokens[tag + 1] = tokens[tag + 1]._replace(kind="name")
                    continue
            if text[i] == "<" and not self.typed and (among or self._regex_here()):
                m = TAG.match(text, i)
                if m:
                    add("tag", i, i + 1)
                    opened.append(len(tokens) - 1)
                    waiting["</"] += 1
                    if m.group("name"):
                        add("tagname", *m.span("name"))
                    i = m.end()
                    continue
            m = TOKEN.match(text, i)
            kind, sign = m.lastgroup, m.group(0)
            if sign in ("/", "/=") and self._regex_here():
                regex = REGEX.match(text, i)
                if regex:
                    m, kind, sign = regex, "regex", ""
            if kind == "punct" and sign in waiting and sign != "`":
                close(sign)
            add(kind, i, m.end())
            if kind == "punct" and sign in ("(", "[", "{", "`"):
                opened.append(len(tokens) - 1)
                waiting[CLOSES.get(sign, "`")] += 1
            i = m.end()
        braces = {None: None}  # bracket -> the brace it is in, or itself
        for bracket in inside:
            if bracket not in braces:
                whole = bracket in self.pair and tokens[bracket].text == "{"
                braces[bracket] = bracket if whole else self.block[bracket]
            self.block.append(braces[bracket])

    def _regex_here(self):
        if not self.tokens:
            return True
        last = self.tokens[-1]
        if last.kind == "punct":
            return last.text not in (")", "]", "}", "`", "++", "--")
        return last.kind == "name" and last.text in BEFORE_REGEX

    # --- declarations ---

    def _declare(self):
        changed = {self.words[i - 1] for i, word in enumerate(self.words)
                   if word[-1:] == "=" and self.kind(i - 1) == "name" and self._assigns(i - 1)}
        for i, word in enumerate(self.words):
            if word not in DECLARES:
                continue
            if word in ("=>", ")"):
                self._function_scope(i)
                continue
            if self.word(i - 1) in (".", "?.", "as"):  # `x as const` declares nothing
                continue
            top = self.block[i] is None
            if word == "import" and top:
                self._import(i)
            elif word == "export" and top:
                self._export(i)
            elif word in ("const", "let", "var"):
                self._variables(i, set() if word == "const" else changed)
            elif word in ("function", "class", "enum"):
                name = i + 1 + (self.word(i + 1) == "*")
                if self.kind(name) == "name" and self.word(name) != "extends" and self.word(i + 1) != ":":
                    self._bind(self.word(name), self._scope(i), i)

    def _assigns(self, i):
        """True when the name at i is given a value there, and not where a variable is declared."""
        after = self.word(i + 1)
        return after[-1:] == "=" and ASSIGNS.fullmatch(after) is not None \
            and self.word(i - 1) not in ("const", "let", "var", "type", ".")

    def _assignments(self, name):
        """The tokens that are this name where it is given a value."""
        if name not in self.assigned:
            self.assigned[name] = [i for i in self._places(name) if self._assigns(i)]
        return self.assigned[name]

    def kept(self, param):
        """True for a parameter that nothing in the file gives another value."""
        places = self._assignments(param.name)
        return not places or len(places) == 1 and places[0] + 1 == param.after

    def is_parameter(self, node):
        """True for a name that a function gets when it is called: what it stands for is not in the function."""
        bound = self._bound(node.name, node.start) if isinstance(node, Name) else None
        return bound is not None and bound[0] > 0 and bound[2] is None

    def _scope(self, i):
        """The (start, end) positions a name declared at token i is known in."""
        block = self.block[i]
        if block is None:
            return 0, len(self.text) + 1
        return self.tokens[block].start, self.tokens[self.pair[block]].end

    def _bind(self, name, scope, held):
        self.names.setdefault(name, []).append((*scope, held))
        kept = self.names[name]
        if len(kept) > 1 and kept[-2][:2] == scope:  # overloads of one function
            del kept[-2]

    def _function_scope(self, i):
        """Bind the parameters of a function to nothing in its body, where they hide a constant of the same name."""
        body = i + 1
        if self.word(i) == "=>":
            close = self._parameters_end(i)
            if close is not None:
                params = self._params(self.pair[close])
            elif self.kind(i - 1) == "name":
                params = [Param(self.word(i - 1), None, 0, i)]
            else:
                return
        else:
            first = self.pair.get(i)
            if first is None or self.word(first - 1) in STATEMENTS:
                return
            if self.kind(first - 1) != "name" and self.word(first - 1) != ">":
                return
            if self.word(body) == ":":
                body = self._type(body + 1, len(self.tokens))
            if self.word(body) != "{":
                return
            params = self._params(first)
        if self.word(body) == "{":
            if body not in self.pair:
                return
            self.functions[body] = self.pair[body]
            last = self.pair[body]
        else:
            last = self._expression(body, len(self.tokens))[1] - 1
        if last < body:
            return
        for name, *_ in params:
            self._bind(name, (self.tokens[body].start, self.tokens[last].end), None)

    def _parameters_end(self, arrow):
        """The parenthesis that closes the parameters of an arrow function, before a return type when it has one."""
        i = arrow - 1
        while i >= 0 and self.tokens[i].start > self.tokens[arrow].start - 300:
            word = self.word(i)
            if word == ")" and i in self.pair and (
                    i + 1 == arrow or self.word(i + 1) == ":" and self._type(i + 2, arrow) == arrow):
                return i
            if word in ("(", "[", "{", ";", "=>"):
                return None
            i = self.pair.get(i, i) - 1
        return None

    def _params(self, first):
        """The Param of each name in the parentheses at first."""
        found, i, last, place = [], first + 1, self.pair[first], 0
        while i < last:
            rest = self.word(i) == "..."
            while self.word(i) == "..." or self.word(i) in MODIFIERS and self.kind(i + 1) == "name":
                i += 1
            if self.kind(i) == "name":
                found.append(Param(self.word(i), None, None if rest else place, i + 1))
            elif self.word(i) in ("{", "[") and i in self.pair:
                found += [Param(name, key, None if rest or key is None else place, None) for name, key in self._pattern(i)]
            i, place = self._skip(i, last, (",",)) + 1, place + 1
        return found

    def default(self, param):
        """The value a parameter has when its argument is left out, or None."""
        if param.after is not None and param.after not in self.defaults:
            i = param.after + (self.word(param.after) == "?")
            if self.word(i) == ":":
                i = self._type(i + 1, len(self.tokens))
            self.defaults[param.after] = self._node(i + 1) if self.word(i) == "=" else None
        return self.defaults.get(param.after)

    def rebuilt(self, name, pos):
        """(start of its scope, [its values]) of a variable at pos that is given one again: its first value and those
        written after, as in `x = x.concat(y)`. None for any other, and for one given more than MAX_REBUILT."""
        scope = self._bound(name, pos)
        key = scope and (name, scope[:2])
        if self.first.get(key) is None:
            return None
        if key not in self.remade:
            places = self._assignments(name)
            first, last = (bisect.bisect_left(places, edge, key=self._at) for edge in scope[:2])
            self.remade[key] = None if last - first > MAX_REBUILT else (scope[0], [self._node(i) for i in (
                self.first[key], *(i + 2 for i in places[first:last] if self.word(i + 1) == "="
                                   and self._bound(name, self._at(i)) == scope))])
        return self.remade[key]

    def _pattern(self, first, depth=0):
        """(name, key or None) of each name in the pattern at first: `{ a, b: c }`; nested ones have no key."""
        found, i, last, keyed = [], first + 1, self.pair[first], self.word(first) == "{"
        while i < last:
            rest = self.word(i) == "..."
            i += rest
            key = self._key(self.tokens[i]) if keyed and not rest and i < last else None
            if key is not None and self.word(i + 1) == ":":
                i += 2
            if self.kind(i) == "name":
                found.append((self.word(i), None if self.word(i + 1) == "=" else key))
            elif self.word(i) in ("{", "[") and i in self.pair and depth < MAX_DEPTH:
                found += [(name, None) for name, _ in self._pattern(i, depth + 1)]
            i = self._skip(i, last, (",",)) + 1
        return found

    def _declarators(self, i):
        """(the token of the name or pattern, the token of its value or None) for each variable of the declaration
        whose names start at i."""
        end = len(self.tokens)
        while self.kind(i) == "name" or self.word(i) in ("{", "[") and i in self.pair:
            first = i
            i = self.pair.get(i, i) + 1
            i += self.word(i) == "!"
            if self.word(i) == ":":
                i = self._type(i + 1, end)
            yield first, i + 1 if self.word(i) == "=" else None
            i = self._skip(i, end, (",", ";"))
            # a comma between type arguments is followed by no `=`
            if self.word(i) != "," or self.kind(i + 1) == "name" and self.word(i + 2) not in ("=", ":", ",", ";", "!"):
                return
            i += 1

    def _variables(self, i, changed):
        """Bind the names after a `const`, `let` or `var` at i. One that is given a value again is bound to nothing."""
        if self.word(i + 1) == "enum":
            return
        scope = self._scope(i)
        for first, held in self._declarators(i + 1):
            if self.kind(first) == "name":
                self._bind(self.word(first), scope, None if self.word(first) in changed else held)
                if self.word(first) in changed:
                    self.first[self.word(first), scope] = held
                continue
            whole, start, end = self._node(held), self._at(first), self.tokens[self.pair[first]].end
            for name, key in self._pattern(first):
                known = whole and key is not None and name not in changed
                self._bind(name, scope, Member(start, end, whole, key) if known else None)

    def _import(self, i):
        """`import a, { b as c } from "…"`, with `* as d`; an import() is an expression."""
        start, i = self.tokens[i].start, i + 1
        if self.word(i) == "type" and self.word(i + 1) not in ("from", ","):
            i += 1
        names = []
        if self.kind(i) == "name":
            names.append((self.word(i), "default"))
            i += 1 + (self.word(i + 1) == ",")
        if self.word(i) == "*":
            names.append((self.word(i + 2), "*"))
            i += 3
        elif self.word(i) == "{" and i in self.pair:
            names += [(local, name) for name, local in self._listed(i)]
            i = self.pair[i] + 1
        if self.word(i) == "from" and self.kind(i + 1) == "string":
            token = self.tokens[i + 1]
            for local, name in names:
                self._bind(local, (0, len(self.text) + 1), Imported(start, token.end, self._string(token), name))

    def _listed(self, first):
        """(name, the name after `as`) in the braces of an import or export."""
        found, i, last = [], first + 1, self.pair[first]
        while i < last:
            if self.word(i) == "type" and self.word(i + 1) not in (",", "as", "}"):
                i += 1
            stop = self._skip(i, last, (",",))
            if stop > i:
                given = self.tokens[stop - 1 if self.word(i + 1) == "as" else i]
                found.append((self._key(self.tokens[i]), self._key(given)))
            i = stop + 1
        return found

    def _export(self, i):
        start, i = self.tokens[i].start, i + 1
        word = self.word(i)
        if word == "default":
            self.exports["default"] = i + 1
        elif word == "{" and i in self.pair:
            listed, after = self._listed(i), self.pair[i] + 1
            source = self.tokens[after + 1] if self.word(after) == "from" and self.kind(after + 1) == "string" else None
            for name, given in listed:
                self.exports[given] = Imported(start, source.end, self._string(source), name) if source else \
                    Name(start, self.tokens[after - 1].end, name)
        elif word == "*":
            named = self.word(i + 1) == "as"
            source = i + (4 if named else 2)
            if self.kind(source) == "string":
                node = Imported(start, self.tokens[source].end, self._string(self.tokens[source]), "*")
                if named:
                    self.exports[self.word(i + 2)] = node
                else:
                    self.stars.append(node)
        else:
            while self.word(i) in ("declare", "async", "abstract"):
                i += 1
            word = self.word(i)
            if word in ("const", "let", "var") and self.word(i + 1) != "enum":
                for first, _ in self._declarators(i + 1):
                    end = self.tokens[first].end
                    names = [self.word(first)] if self.kind(first) == "name" else [n for n, _ in self._pattern(first)]
                    self.exports.update((name, Name(start, end, name)) for name in names)
            elif word in ("function", "class", "enum", "const"):
                name = i + 1 + (word == "const") + (self.word(i + 1) == "*")
                self.exports[self.word(name)] = Name(start, self.tokens[i].end, self.word(name))

    # --- expressions: each method reads from token i, stops before end, and gives (node, where to go on) ---

    def _node(self, held):
        return self._expression(held, len(self.tokens))[0] if isinstance(held, int) else held

    def _skip(self, i, end, stops):
        """The first token from i that is one of stops, outside brackets, or end. The bracket that closes around i, and
        a statement that starts on a line of its own, stop it too."""
        while i < end:
            word = self.word(i)
            if word in stops or word in (")", "]", "}"):
                return i
            if word in ("const", "let", "var", "export", "import", "function", "class") and self._new_line(i) \
                    and self.word(i - 1) not in ("=", "=>", "(", ",", "?", ":", "export"):
                return i
            i = self.pair[i] + 1 if self.pair.get(i, -1) > i else i + 1
        return end

    def _new_line(self, i):
        return i == 0 or "\n" in self.text[self.tokens[i - 1].end:self.tokens[i].start]

    def _other(self, i, end):
        """An Other from i to the end of its expression."""
        stop = max(self._skip(i, end, (",", ";")), min(i + 1, end))
        return Other(self._at(i), self.tokens[stop - 1].end if stop > i else self._at(i)), stop

    def _at(self, i):
        return self.tokens[i].start if i < len(self.tokens) else len(self.text)

    def _expression(self, i, end):
        if i in self.parsed:  # a function's body is read for its parameters' scope too
            return self.parsed[i]
        if self.depth >= MAX_DEPTH or i >= end:
            return self._other(i, end)
        first = i
        self.depth += 1
        try:
            node, i = self._logic(i, end)
            if i < end and self.word(i) == "?":
                yes, i = self._expression(i + 1, end)
                if self.word(i) == ":":
                    no, i = self._expression(i + 1, end)
                    node = self._choice(node.start, no.end, [yes, no])
                else:
                    node = Other(node.start, yes.end)
            self.parsed[first] = node, i
            return node, i
        finally:
            self.depth -= 1

    def _choice(self, start, end, options):
        flat = [o for option in options for o in (option.options if isinstance(option, Choice) else [option])]
        return Choice(start, end, [o for o in flat if not (isinstance(o, Name) and o.name in FALSY)])

    def _logic(self, i, end):
        node, i = self._sum(i, end)
        options = [node]
        while i < end and self.word(i) in ("&&", "||", "??"):
            both = self.word(i) == "&&"
            right, i = self._sum(i + 1, end)
            options = (options[:-1] if both else options) + [right]
            node = self._choice(node.start, right.end, options)
        return node, i

    def _sum(self, i, end):
        """An operand, or several joined by + or by an operator that gives no string."""
        node, i = self._operand(i, end)
        parts = [node]
        while i < end:
            word = self.word(i)
            if word in ("as", "satisfies") and not self._new_line(i):
                i = self._type(i + 1, end)
            elif word == "+":
                right, i = self._operand(i + 1, end)
                parts.append(right)
                node = Concat(node.start, right.end, list(parts))
            elif word in OPERATORS or word.endswith("=") and word != "=":
                right, i = self._operand(i + 1, end)
                node = Other(node.start, right.end)
                parts = [node]
            else:
                break
        return node, i

    def _operand(self, i, end):
        start, plain = self._at(i), True
        while i < end and (self.word(i) in PREFIXES or self.word(i) in ("await", "new", "yield")):
            if self.word(i + 1) in (":", ",", ")", "}", "=>"):  # used as a name
                break
            plain = plain and self.word(i) not in PREFIXES
            i += 1
        node, i = self._chain(i, end)
        return (node if plain else Other(start, node.end)), i

    def _chain(self, i, end):
        """A value and the members and calls after it."""
        node, i = self._primary(i, end)
        while i < end:
            word = self.word(i)
            if word in (".", "?.") and self.word(i + 1) == "#":
                node, i = Other(node.start, self._at(i + 2)), i + 3
            elif word in (".", "?.") and self.kind(i + 1) == "name":
                node, i = Member(node.start, self.tokens[i + 1].end, node, self.word(i + 1)), i + 2
            elif word == "?." and self.word(i + 1) in ("(", "["):
                i += 1
            elif word == "[" and i in self.pair:
                key, _ = self._expression(i + 1, self.pair[i])
                close = self.pair[i]
                node = Member(node.start, self.tokens[close].end, node, key.value if isinstance(key, String) else key)
                i = close + 1
            elif word == "(" and i in self.pair:
                close = self.pair[i]
                args = self._items(i)
                if isinstance(node, Name) and node.name == "require" and len(args) == 1 and isinstance(args[0], String):
                    node, i = Imported(node.start, self.tokens[close].end, args[0].value, "*"), close + 1
                    continue
                node, i = Call(node.start, self.tokens[close].end, node, args), close + 1
            elif word == "<" and (after := self._type_arguments(i, end)) and self.word(after) == "(":
                i = after
            elif word == "!" and not self._new_line(i):
                i += 1
            elif word == "`" and i in self.pair:  # a tagged template is a call
                node, i = Other(node.start, self.tokens[self.pair[i]].end), self.pair[i] + 1
            else:
                break
        return node, i

    def _primary(self, i, end):
        if i >= end:
            return self._other(i, end)
        token, word = self.tokens[i], self.word(i)
        if token.kind == "string":
            return String(token.start, token.end, self._string(token)), i + 1
        if token.kind == "tag" and i in self.pair:
            return self._element(i), self.pair[i] + 1
        if token.kind in ("number", "regex"):
            return Other(token.start, token.end), i + 1
        if word in ("(", "[", "{", "`") and i not in self.pair:
            return self._other(i, end)
        if word == "async" and (self.word(i + 1) in ("function", "(", "<") or self.kind(i + 1) == "name"):
            node, after = self._nested(i + 1, end)
            if isinstance(node, Function):
                return node._replace(start=token.start), after
        if word == "(":
            close = self.pair[i]
            after = self._type(close + 2, end) if self.word(close + 1) == ":" else close + 1
            if self.word(after) == "=>":
                return self._function(token.start, self._params(i), after + 1, end)
            node, stop = self._expression(i + 1, close)
            return (node if stop == close else Other(token.start, self.tokens[close].end)), close + 1
        if word == "[":
            return Array(token.start, self.tokens[self.pair[i]].end, self._items(i)), self.pair[i] + 1
        if word == "{":
            return self._object(i), self.pair[i] + 1
        if word == "`":
            return self._template(i), self.pair[i] + 1
        if word == "<":
            after = self._type_arguments(i, end)
            if after and (self.typed or self.word(after) == "("):
                return self._nested(after, end)
            return self._other(i, end)
        if word == "function":
            first = self._skip(i + 1, end, ("(",))
            body = self.pair.get(first, end) + 1
            if self.word(body) == ":":
                body = self._type(body + 1, end)
            if self.word(first) == "(" and self.word(body) == "{" and body in self.pair:
                return self._function(token.start, self._params(first), body, end)
            return self._other(i, end)
        if word == "class":
            body = self._skip(i + 1, end, ("{",))
            stop = self.pair.get(body, body)
            return Other(token.start, self.tokens[min(stop, len(self.tokens) - 1)].end), min(stop + 1, end)
        if word == "enum" or word == "const" and self.word(i + 1) == "enum":
            return self._enum(i + 1 + (word == "const"), end)
        if word == "import" and self.word(i + 1) == "(" and i + 1 in self.pair:
            close = self.pair[i + 1]
            source = self._expression(i + 2, close)[0]
            return Imported(token.start, self.tokens[close].end,
                            source.value if isinstance(source, String) else None, "*"), close + 1
        if token.kind == "name":
            if self.word(i + 1) == "=>":
                return self._function(token.start, [Param(word, None, 0, i + 1)], i + 2, end)
            return Name(token.start, token.end, word), i + 1
        return self._other(i, end)

    def _nested(self, i, end):
        """The value after an `async` or a `<T>`, which a hostile file repeats without end."""
        if self.depth >= MAX_DEPTH - 5 or i >= end:  # short of the depth at which no type is read, or each would be skipped
            return Other(self._at(i), self._at(i)), i
        self.depth += 1
        try:
            return self._primary(i, end)
        finally:
            self.depth -= 1

    def _function(self, start, params, body, end):
        if self.word(body) == "{" and body in self.pair:
            close = self.pair[body]
            return Function(start, self.tokens[close].end, params, Block(body, close), self._at(body)), close + 1
        node, i = self._expression(body, end)
        return Function(start, node.end, params, node, self._at(body)), i

    def _items(self, first):
        """The nodes between two brackets, a Spread for `...x`."""
        found, i, last = [], first + 1, self.pair[first]
        while i < last:
            if self.word(i) == ",":
                i += 1
                continue
            spread = self.word(i) == "..."
            start = self._at(i)
            node, stop = self._expression(i + spread, last)
            if stop < last and self.word(stop) != ",":  # something this module does not read
                stop = max(self._skip(stop, last, (",",)), stop + 1)
                node = Other(node.start, self.tokens[stop - 1].end)
            found.append(Spread(start, node.end, node) if spread else node)
            i = stop
        return found

    def _object(self, first):
        found, i, last = [], first + 1, self.pair[first]
        while i < last:
            if self.word(i) == ",":
                i += 1
                continue
            start = self._at(i)
            if self.word(i) == "...":
                node, stop = self._expression(i + 1, last)
                found.append(Spread(start, node.end, node))
                i = max(self._skip(stop, last, (",",)), i + 1)
                continue
            while self.word(i) in ("async", "get", "set", "*") and self.word(i + 1) not in (":", ",", "(", "}"):
                i += 1
            token = self.tokens[i]
            if self.word(i) == "[" and i in self.pair:
                node, after = self._expression(i + 1, self.pair[i])[0], self.pair[i] + 1
                key = node.value if isinstance(node, String) else node
            else:
                key, after = self._key(token), i + 1
            value = Other(start, token.end)
            if self.word(after) == ":":
                value, stop = self._expression(after + 1, last)
                if stop < last and self.word(stop) != ",":
                    stop = self._skip(stop, last, (",",))
                    value = Other(value.start, self.tokens[stop - 1].end)
            elif self.word(after) in ("(", "<"):  # a method
                first_param = after if self.word(after) == "(" else self._type_arguments(after, last) or after
                body = self.pair.get(first_param, last) + 1
                if self.word(body) == ":":
                    body = self._type(body + 1, last)
                stop = after
                if self.word(first_param) == "(" and self.word(body) == "{" and body in self.pair:
                    value, stop = self._function(start, self._params(first_param), body, last)
            else:
                stop = after
                if token.kind == "name" and self.word(after) in (",", "}"):
                    value = Name(token.start, token.end, token.text)
            found.append(Property(start, value.end, key, value))
            i = max(self._skip(stop, last, (",",)), i + 1)
        return Object(self.tokens[first].start, self.tokens[last].end, found)

    def _element(self, first):
        if first in self.elements:
            return self.elements[first]
        last, i = self.pair[first], first + 1
        start, end = self.tokens[first].start, self.tokens[last].end
        if self.depth >= MAX_DEPTH:
            return Other(start, end)
        name = None
        if self.kind(i) == "tagname":
            name = self._tag(self.tokens[i])
            i += 1
        props, children = [], []
        self.depth += 1
        try:
            while i < last and self.kind(i) != "tag":  # the end of the opening tag
                token = self.tokens[i]
                if self.word(i) == "{":
                    props += [item for item in self._items(i) if isinstance(item, Spread)]
                elif token.kind == "attribute":
                    value = Name(token.start, token.end, "true")
                    if self.word(i + 1) == "=":
                        i += 2
                        value = self._attribute(i)
                    props.append(Property(token.start, value.end, token.text, value))
                i = self.pair.get(i, i) + 1
            i += 1
            while i < last:
                if i in self.pair:
                    children += self._items(i) if self.word(i) == "{" else [self._element(i)]
                i = max(self.pair.get(i, i), i) + 1
        finally:
            self.depth -= 1
        self.elements[first] = Element(start, end, name, Object(start, end, props), children)
        return self.elements[first]

    def _attribute(self, i):
        token = self.tokens[i]
        if token.kind == "text":
            return String(token.start, token.end, html.unescape(token.text[1:-1]))
        if self.word(i) == "{" and i in self.pair:
            return next(iter(self._items(i)), Other(token.start, token.end))
        return Other(token.start, token.end)

    def _tag(self, token):
        first, *rest = token.text.split(".")
        if not rest and (first[0].islower() or not first.replace("$", "").isidentifier()):
            return String(token.start, token.end, first)
        node = Name(token.start, token.start + len(first), first)
        for key in rest:
            node = Member(token.start, token.end, node, key)
        return node

    def _enum(self, i, end):
        body = i + 1
        if self.word(body) != "{" or body not in self.pair:
            return self._other(i, end)
        found, last, i = [], self.pair[body], body + 1
        while i < last:
            token = self.tokens[i]
            value = Other(token.start, token.end)
            if self.word(i + 1) == "=":
                value, _ = self._expression(i + 2, last)
            found.append(Property(token.start, value.end, self._key(token), value))
            i = self._skip(i, last, (",",)) + 1
        return Object(self.tokens[body].start, self.tokens[last].end, found), last + 1

    def _template(self, first):
        parts, i, last = [], first + 1, self.pair[first]
        while i < last:
            token = self.tokens[i]
            if token.kind == "chunk":
                parts.append(String(token.start, token.end, unescape(token.text)))
                i += 1
            elif i in self.pair:
                parts.append(self._expression(i + 1, self.pair[i])[0])
                i = self.pair[i] + 1
            else:
                parts.append(Other(token.start, token.end))
                i += 1
        start, end = self.tokens[first].start, self.tokens[last].end
        if all(isinstance(p, String) for p in parts):
            return String(start, end, "".join(p.value for p in parts))
        return Concat(start, end, parts)

    def _string(self, token):
        text = token.text
        return unescape(text[1:-1] if len(text) > 1 and text[-1] == text[0] else text[1:])

    def _key(self, token):
        return self._string(token) if token.kind == "string" else token.text

    # --- types, which are only passed over ---

    def _type(self, i, end):
        """Where the type at i ends."""
        if self.depth >= MAX_DEPTH:
            return i
        self.depth += 1
        try:
            while i < end:
                while self.word(i) in BEFORE_TYPE:
                    i += 1
                if self.word(i) in ("{", "[", "(", "`") and i in self.pair:
                    call = self.word(i) == "("
                    i = self.pair[i] + 1
                    if call and self.word(i) == "=>":
                        i += 1
                        continue
                elif self.kind(i) in ("name", "string", "number"):
                    i += 1
                else:
                    return i
                while i < end:
                    if self.word(i) == "." and self.kind(i + 1) == "name":
                        i += 2
                    elif self.word(i) == "[" and i in self.pair and not self._new_line(i):
                        i = self.pair[i] + 1
                    elif self.word(i) == "<" and (after := self._type_arguments(i, end)):
                        i = after
                    else:
                        break
                if self.word(i) == "is" and not self._new_line(i):
                    i += 1
                elif self.word(i) not in ("|", "&"):
                    return i
            return end
        finally:
            self.depth -= 1

    def _type_arguments(self, i, end):
        """The token after the `<…>` at i, or None when it is a comparison or an element."""
        i += 1
        while i < end:
            stop = self._type(i, end)
            if self.word(stop) in ("extends", "="):
                stop = self._type(stop + 1, end)
            if self.word(stop) == ">":
                return stop + 1
            if self.word(stop) != "," or stop == i:
                return None
            i = stop + 1
        return None


def bounded(method):
    """A method of Sources that calls itself: past the limits, or for a value that leads to itself, the value is not
    known."""
    def call(self, at, *rest):
        self.steps += 1
        node = at.node
        asked = method, at.path, node and (type(node), node.start, node.end), rest
        if node and (self.steps > self.limit or len(self.asked) >= MAX_DEPTH or asked in self.asked):
            return method(self, At(at.path, Other(node.start, node.end)), *rest)
        self.asked.append(asked)
        try:
            return method(self, at, *rest)
        finally:
            self.asked.pop()
    return call


def _once(items):
    """The items without those that are one node: arrays spread into one another twice double at each step."""
    return list({(at.path, id(at.node), id(at.call and at.call.node)): at for at in items}.values())


class Sources:
    """The scripts of a project. read(path) gives a file's text, resolve(source, importer) the path of the file an
    import leads to, or None when it is not one of the project's."""

    def __init__(self, read, resolve):
        self.read, self.resolve = read, resolve
        self.modules, self.steps, self.limit, self.asked = {}, 0, MAX_STEPS, []
        self.results = {}  # id of a call -> (the call, what it gives back)
        self.barrels, self.holders = {}, {}  # file -> what _starred() found, (file, export) -> what _holder() found
        self.pushes, self.pushers = {}, set()  # the _variable() a push adds to -> the values it adds; the files read for it
        self.crossed = set()  # (file, the file an import of it led to) for each import followed

    def fresh(self):
        """Before each part of a project that does not depend on the ones before: what those used up is not its cost."""
        self.limit = min(max(self.limit, self.steps + LATE_STEPS), 2 * MAX_STEPS)

    def module(self, path):
        """The Module of a script, or None for a file of another type."""
        if path not in self.modules:
            ext = posixpath.splitext(path)[1]
            self.modules[path] = Module(self.read(path), ext in (".ts", ".mts")) if ext in EXTS else None
        return self.modules[path]

    @bounded
    def follow(self, at, whole=True):
        """The value a node stands for, in the file that holds it. A node that leads nowhere is given back as it is,
        an import that leads to no file as a Missing, a module as an Imported with name "*". whole=False stops in the
        file a component is known by: at a call, since what `wrap(Page)` gives back is written in the file of wrap, and
        at the `export default View` of a file that imports View, unless it is an index file."""
        seen = set()
        while at.node is not None:
            node, found = at.node, None
            place = (at.path, type(node), node.start, node.end)
            self.steps += 1
            if place in seen or self.steps > self.limit:
                return At(at.path, Other(node.start, node.end))
            seen.add(place)
            if not whole and self._renames(at):
                return at
            if isinstance(node, Name):
                value = self.module(at.path).value(node.name, node.start)
                found = value and At(at.path, value)
            elif isinstance(node, Given):
                found = node.at
            elif isinstance(node, Imported) and node.name != "*":
                found = self._exported(at)
            elif isinstance(node, Member):
                found = self.member(At(at.path, node.object), node.key)
            elif isinstance(node, Call) and whole:
                found = self._result(at)
            if not found:
                return at
            at = found
        return at

    def given(self, at):
        """The argument a parameter stands for, in the file of the call, and any other node as it is."""
        while isinstance(at.node, Given):
            at = at.node.at
        return at

    def _renames(self, at):
        """True for the `export default X` of a file that is no index and takes X from another."""
        module = self.module(at.path) if isinstance(at.node, Name) else None
        return module and isinstance(module.exports.get("default"), int) \
            and at.node == module.export("default") and isinstance(module.value(at.node.name, at.node.start), Imported) \
            and not posixpath.basename(at.path).startswith("index.")

    def _exported(self, at):
        """The At an import leads to: the export's node, or the whole file."""
        node = at.node
        path = self.resolve(node.source, at.path) if node.source else None
        module = path and self.module(path)
        if path and (module is None or not module.exports and not module.stars):
            self.crossed.add((at.path, path))
            return At(path, None)
        file = path and self._holder(path, node.name)
        if not file:
            return At(at.path, Missing(node.start, node.end, node.source))
        found = At(file, self.module(file).export(node.name))
        while file != path:
            self.crossed.add((self.barrels[path][file], file))
            file = self.barrels[path][file]
        self.crossed.add((at.path, path))
        return found

    def _holder(self, path, name):
        """The file that holds an export of path: itself, or one it gives on with `export *`. None when none does."""
        if (path, name) not in self.holders:
            files = [path] if name == "default" else self._starred(path)
            self.holders[path, name] = next((f for f in files if (m := self.module(f)) and m.export(name)), None)
        return self.holders[path, name]

    def _starred(self, path):
        """{file: the one that gives on its exports with `export *`} of a barrel and all it gives on, itself first."""
        if path not in self.barrels:
            found, todo = {}, [(path, None)]
            while todo:
                file, by = todo.pop()
                if file not in found:
                    found[file], module = by, self.module(file)
                    targets = [self.resolve(star.source, file) for star in module.stars] if module else []
                    todo += [(target, file) for target in reversed(targets) if target]
            self.barrels[path] = found
        return self.barrels[path]

    def _result(self, at):
        """What a call gives back, when the source of the function says so, with its arguments in place of the parameters."""
        if id(at.node) in self.results:
            return self.results[id(at.node)][1]
        callee, args = at.node.callee, at.node.args
        if isinstance(callee, Member) and callee.key == "freeze" and isinstance(callee.object, Name) \
                and callee.object.name == "Object" and args:
            return At(at.path, args[0])
        function = self.follow(At(at.path, callee))
        if not isinstance(function.node, Function):
            return None
        module, params, given = self.module(function.path), function.node.params, {}
        value = module.returned(function.node)
        spread = next((i for i, arg in enumerate(args) if isinstance(arg, Spread)), None)  # what follows has no known place
        self.steps += len(params)
        for param in params if value and self.steps <= self.limit else ():
            if param.place is None or spread is not None and param.place >= spread:
                continue
            if param.place < len(args):
                arg = args[param.place]
                arg = At(at.path, arg if param.key is None else Member(arg.start, arg.end, arg, param.key))
            else:
                arg = At(function.path, module.default(param))
            if arg.node and module.kept(param):
                given[param.name] = arg
        value = value and At(function.path, self._fill(module, value, function.node.scope, given) if given else value)
        self.results[id(at.node)] = at.node, value
        return value

    def _fill(self, module, node, scope, given, inside=(), depth=0):
        """node with a Given for each name in given that is bound in scope, where the body of a function starts, and with
        the constants of that body written out when they hold one. inside: the constants around it, so that a loop ends;
        None leaves them as they are."""
        self.steps += 1
        if depth > MAX_FILLED or self.steps > self.limit:
            return node
        if isinstance(node, Name):
            bound = module._bound(node.name, node.start)
            if bound and bound[0] == scope and node.name in given:
                return Given(node.start, node.end, given[node.name])
            if inside is None or not bound or bound[0] < scope or bound[2] is None or bound in inside:
                return node
            held = module._node(bound[2])
            filled = self._fill(module, held, scope, given, (*inside, bound), depth + 1)
            return node if filled is held else filled
        if isinstance(node, Function) and isinstance(node.body, Block):
            body = module.returned(node)
            filled = self._fill(module, body, scope, given, inside, depth + 1) if body else body
            return node if filled is body else node._replace(body=filled)
        if not isinstance(node, tuple) or isinstance(node, Given):
            return node
        parts = []
        for part in node:
            if isinstance(part, list):
                new = []
                for item in part:
                    new.append(self._fill(module, item, scope, given, inside, depth + 1))
                part = part if all(a is b for a, b in zip(part, new)) else new
            elif isinstance(part, tuple):
                part = self._fill(module, part, scope, given, inside, depth + 1)
            parts.append(part)
        return node if all(a is b for a, b in zip(node, parts)) else type(node)(*parts)

    def called(self, at):
        """(the At of a call, the At of the function of the project that it calls) of a value that is one, or None."""
        if at.call:
            at = at.call
        at = self.follow(at, False)
        function = self.follow(At(at.path, at.node.callee)) if isinstance(at.node, Call) else None
        return (at, function) if function and isinstance(function.node, Function) else None

    @bounded
    def member(self, at, key):
        """The value under key, a string or a node, of an object, an enum or a module, or None when it has none. A Spread
        stands for one that cannot be told: something spread into the object, or a computed key, may set it."""
        if key is not None and not isinstance(key, str):
            key = self.string(At(at.path, key))
        at = self.follow(at)
        if key is None:
            return None
        if isinstance(at.node, Imported):
            return self._exported(At(at.path, at.node._replace(name=key)))
        if not isinstance(at.node, Object):
            return None
        for entry in reversed(at.node.members):
            if isinstance(entry, Spread):
                inner = self.follow(At(at.path, entry.value))
                if not isinstance(inner.node, Object):
                    options = inner.node.options if isinstance(inner.node, Choice) else [None]
                    if all(o is not None and self._lacks(At(inner.path, o), key) for o in options):
                        continue
                    return At(at.path, entry)
                found = self.member(inner, key)
            else:
                name = entry.key if isinstance(entry.key, str) else self.string(At(at.path, entry.key))
                if name is None:
                    return At(at.path, Spread(*entry[:2], entry.value))
                found = self.given(At(at.path, entry.value)) if name == key else None
            if found:
                return found
        return None

    def known(self, at, key):
        """The value member() gives, or None when it has none or something spread into the object may set it."""
        value = self.member(at, key)
        return None if value and isinstance(value.node, Spread) else value

    @bounded
    def entries(self, at):
        """[(key, value)] of an object, in order, with those of the objects spread into it. A key is None when it, or what
        is spread, cannot be told."""
        at = self.follow(at)
        found = []
        for entry in at.node.members if isinstance(at.node, Object) else ():
            value = self.given(At(at.path, entry.value))
            if isinstance(entry, Spread):
                found += self.entries(value) if isinstance(self.follow(value).node, Object) else [(None, value)]
            else:
                found.append((entry.key if isinstance(entry.key, str) else self.string(At(at.path, entry.key)), value))
        return found

    def _lacks(self, at, key):
        at = self.follow(at)
        return isinstance(at.node, Object) and self.member(at, key) is None

    @bounded
    def string(self, at):
        """The string a node stands for, or None when it is not one the source tells in full."""
        at = self.follow(at)
        if isinstance(at.node, String):
            return at.node.value
        if isinstance(at.node, Concat):
            parts = [self.string(At(at.path, part)) for part in at.node.parts]
            if None not in parts and sum(map(len, parts)) < 5000:
                return "".join(parts)
        return None

    @bounded
    def items(self, at):
        """The values in an array, followed, with those of the arrays spread into it, joined to it, chosen between or
        pushed to it by a file read so far, whatever filter() leaves out. A part that cannot be read is in the list as it
        is written there."""
        written, at = at, self.follow(at)
        node = at.node
        if isinstance(node, Array):
            return _once(value for part in [At(at.path, item) for item in node.items] + self._pushed(at) for value in (
                self.items(At(part.path, part.node.value)) if isinstance(part.node, Spread) else self._item(part)))
        if isinstance(node, Choice):
            return [item for option in node.options for item in self.items(At(at.path, option))]
        if isinstance(node, Call) and isinstance(node.callee, Member) and node.callee.key == "concat":
            return _once(item for part in [node.callee.object, *node.args] for item in self.items(At(at.path, part)))
        if isinstance(node, Call) and isinstance(node.callee, Member) and node.callee.key == "filter":
            return self.items(At(at.path, node.callee.object))
        rebuilt = self._rebuilt(at) if isinstance(node, Name) else None
        if rebuilt:
            return self.items(rebuilt) + [value for part in self._pushed(at) for value in self._item(part)]
        return [written]

    def _rebuilt(self, at):
        """The last value of a variable made again out of itself, `x = x.concat(y)`, or None when it is made of anything
        else. Every line that does so counts, one under a condition too."""
        module = self.module(at.path)
        scope, values = module.rebuilt(at.node.name, at.node.start) or (None, [None])
        made = values[0]
        for value in values[1:]:
            filled = self._fill(module, value, scope, {at.node.name: At(at.path, made)}, None)
            made = None if filled is value else filled
            if not made:
                break
        return made and At(at.path, made)

    def _item(self, at):
        return [at if isinstance(value.node, (Missing, Name, Member, Other)) else value for value in self.options(at)]

    def _pushed(self, array):
        """What `x.push(…)` and `x.unshift(…)` add to an array, in the files read so far."""
        for path, module in list(self.modules.items()):
            if path not in self.pushers:
                self.pushers.add(path)
                for call in module.calls("push") + module.calls("unshift") if module else ():
                    if isinstance(call.callee, Member):
                        to = self._variable(self.follow(At(path, call.callee.object)))
                        self.pushes.setdefault(to, []).extend(At(path, arg) for arg in call.args)
        return self.pushes.get(self._variable(array), [])

    def _variable(self, at):
        """What two uses of one variable have in common when it was not followed to a value, and any other node's place."""
        node = at.node
        bound = self.module(at.path)._bound(node.name, node.start) if isinstance(node, Name) else None
        return (at.path, node.name, bound[:2]) if bound else (at.path, node and node[:2])

    @bounded
    def options(self, at):
        """The values a node may stand for, followed: one, or those a condition chooses between. Each has the call that
        made it, the outer one when a function calls another."""
        made, at = self.called(at), self.follow(at)
        values = [value for option in at.node.options for value in self.options(At(at.path, option))] \
            if isinstance(at.node, Choice) else [at]
        return [value._replace(call=made[0]) for value in values] if made else values

    @bounded
    def loaded(self, at, names=("default",)):
        """What an import() inside a node leads to, as follow(whole=False) gives it: for `() => import("./a")` the
        default export, for `import("./a").then((m) => m.B)` the export B. names: the exports, and the keys of an
        object given back, the first there is wins. Empty when the node loads nothing."""
        at = self.follow(at)
        node = at.node
        if isinstance(node, Imported):
            wanted = [At(at.path, node._replace(name=name)) for name in names]
            return [self.follow(next((w for w in wanted if not isinstance(self._exported(w).node, Missing)), wanted[0]), False)]
        if isinstance(node, Choice):
            return [value for option in node.options for value in self.loaded(At(at.path, option), names)]
        if isinstance(node, Function):
            value = self._under(self.module(at.path).returned(node), names)
            if not value:
                return []
            target = At(at.path, value)
            found = self.loaded(target, names)
            # `const m = await import("./a"); return m.B` leads to B itself, in another file
            return found or [t for t in [self.follow(target, False)] if t.path != at.path]
        if isinstance(node, Call) and isinstance(node.callee, Member) and node.callee.key == "then":
            module = self.follow(At(at.path, node.callee.object))
            if isinstance(module.node, Imported):
                return self.loaded(module, self._picked(at.path, node.args, names))
        return []

    def _under(self, value, names):
        """The value under the first of names in an object literal, any other value as it is."""
        if not isinstance(value, Object):
            return value
        under = {m.key: m.value for m in value.members if isinstance(m, Property) and isinstance(m.key, str)}
        return next((under[name] for name in names if name in under), None)

    def _picked(self, path, args, names):
        """The export that the function given to then() takes from the module, or names when it takes none."""
        function = args[0] if args else None
        value = self.module(path).returned(function) if isinstance(function, Function) else None
        value = self._under(value, names)  # (m) => ({ default: m.B })
        params = {param.name: param.key for param in function.params} if value else {}
        if isinstance(value, Member) and isinstance(value.object, Name) and value.object.name in params \
                and isinstance(value.key, str):
            return value.key,
        return (params[value.name],) if isinstance(value, Name) and params.get(value.name) else names
