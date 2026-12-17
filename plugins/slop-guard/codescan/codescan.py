#!/usr/bin/env python3
"""Deterministic scanner for mechanical AI slop in Python, JavaScript/TypeScript and PHP. Stdlib only.

  codescan.py [--json] [--keep FILE] FILE...
      List every catalogued pattern with line, rule, category and tier.
      Exit 0 when nothing is left to resolve (no open S or M hit), else 1. A FILE that does not
      exist or cannot be read is one line on stderr, the others are still scanned and reported,
      and the exit is 2, which wins over 1 (look at the report for hits). A directory is scanned
      file by file; a file that is not UTF-8 is read with replacement characters.
  codescan.py rules
      Print every rule with category, tier and languages.
  codescan.py verdict --judged FILE [--source model|human]
      Record an audit's judgments of scanner hits, one TSV line each: label (tell: it became a
      finding; fp: the falsification disproved it), file, line, rule. A line already recorded
      is not recorded twice. Prints each rule's progress toward the 30 verdicts that move a tier.
  codescan.py learn | audit [--fraction F] [--rule RULE] | label FILE | export [--out FILE]
      Rebuild the learned model and print each rule's precision; sample the model's fp verdicts
      (one rule's with --rule) for a human to confirm; record that confirmed file; write per-rule counts (no code) to
      attach to an issue. The model lives in SUPAH_CODE_HOME (default: the user config folder,
      supah-skills/code); --no-learn ignores it in a scan (ADR 0018).

Python is read with ast and tokenize, so comments, strings and structure are exact; a file
whose syntax this interpreter cannot parse is reported as skipped. JavaScript and TypeScript
are read by a small lexer (comments, strings, template and regex literals, JSX text) and regular
expressions, so their rules are narrower. PHP is read by PHP's own tokenizer when a php binary is on
PATH (one call per scan), else by the same lexer and patterns, without the rules that need a
function's structure; Blade templates (.blade.php) get the comment rules only, in {{-- --}} and @php. Every hit and file names its reader: ast, tokenizer or line-patterns (ADR 0022).

Tiers: S = one hit is enough; M = fix unless there is a keep reason; W = review only.
Keep file: TSV lines `rule<TAB>matched text<TAB>reason`; matching hits count as resolved.
The scanner finds candidates; whether a hit is slop is decided by reading it (ADR 0003).
"""
import argparse
import ast
import bisect
import io
import json
import os
import re
import subprocess
import sys
import tokenize
import warnings

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import learn  # noqa: E402  (a copy of ai-slop-prose's learn.py, kept equal by release.py --sync)

CALIBRATION_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "codescan-calibration.json")
PY = (".py",)
JS = (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts")
PHP = (".php",)

# rule -> (category, designed tier, languages)
RULES = {
    "placeholder": ("residue", "S", "py js php"),
    "changelog-comment": ("comment-noise", "M", "py js php"),
    "step-comment": ("comment-noise", "M", "py js php"),
    "restating-comment": ("comment-noise", "M", "py js php"),
    "restating-docstring": ("comment-noise", "M", "py"),
    "restating-docblock": ("comment-noise", "M", "php"),
    "docblock-type-echo": ("comment-noise", "M", "php"),
    "emoji-output": ("residue", "M", "py js php"),
    "catch-rethrow": ("defensive-check", "M", "py js php"),
    "swallowed-exception": ("defensive-check", "M", "py js php"),
    "annotated-isinstance": ("defensive-check", "M", "py"),
    "annotated-type-check": ("defensive-check", "M", "php"),
    "forwarding-wrapper": ("wrapper", "M", "py js php"),
    "bool-return": ("verbose-logic", "W", "py js php"),
    "async-without-await": ("verbose-logic", "M", "py js"),
    "unused-parameter": ("dead-code", "W", "py js php"),
}

VERBS = ("open|load|return|call|create|get|set|initiali[sz]e|init|check|loop|iterate|increment|import|define|"
         "print|save|read|write|parse|add|update|append|convert|calculate|compute|send|fetch|close|raise|throw|"
         "log|validate|instantiate|declare|assign|export")
RESTATING = re.compile(r"^\s*(%s)s?\b(\s+\w+){0,4}\s*\.?\s*$" % VERBS, re.I)
# an edit narrated to a reviewer, not a fact about the code: "Fixed header" and "Modified BSD License" stay out
CHANGELOG = re.compile(r"^\s*((Updated|Changed|Modified|Refactored|Moved|Switched) (to|from|so|for)\b|"
                       r"Now (uses|handles|returns|supports|calls)\b|(Fixed|Fix) (the|a) (bug|issue|problem)\b|"
                       r"Replaced \S+( \S+)? with\b|Added (to|for) (handle|handling|support|fix)\b)")
STEP = re.compile(r"^\s*(Step\s+\d+|\d+\.)\s*[:.)-]?\s+[A-Za-z]")
PLACEHOLDER = re.compile(r"(\bTODO:?\s*implement\b|(\.\.\.|…)\s*(rest|existing|remaining|other)\b|"
                         r"\byour (code|implementation|logic) (goes )?here|\bimplementation (goes )?here|"
                         r"\badd (your )?(logic|code) here)", re.I)
EMOJI = re.compile("[✅❌⚠✨⭐\U0001F300-\U0001FAFF]")
OUTPUT_CALL = re.compile(r"\b(print|console\.(log|info|warn|error)|logger\.\w+|logging\.\w+|log\.\w+)\s*\(")
WORD = re.compile(r"[A-Za-z][a-z]*|[A-Z]+(?![a-z])")
STOPWORDS = {"the", "a", "an", "of", "to", "this", "that", "it", "and", "for", "from", "with"}


def name_words(name):
    return {w.lower() for part in name.split("_") for w in WORD.findall(part)}


def tier_of(rule, lang):
    """The calibrated tier of the rule in this language (ADR 0010), else the designed tier."""
    tier = RULES[rule][1]
    if os.path.exists(CALIBRATION_FILE) and not os.environ.get("SUPAH_CODE_NO_CALIBRATION"):
        with open(CALIBRATION_FILE, encoding="utf-8") as f:
            tier = json.load(f).get("rules", {}).get("%s/%s" % (rule, lang), {}).get("tier", tier)
    return tier


def next_code_line(lines, i, is_comment):
    """The first line from lines[i] on that is neither blank nor a comment, stripped; "" when none is left."""
    return next((l.strip() for l in lines[i:] if l.strip() and not is_comment(l.strip())), "")


def comment_hits(text, line, next_code):
    """Rules that judge one comment's text; next_code is the source line it sits above."""
    found = []
    if PLACEHOLDER.search(text):
        found.append(("placeholder", text))
    elif CHANGELOG.match(text):
        found.append(("changelog-comment", text))
    elif STEP.match(text):
        found.append(("step-comment", text))
    else:
        m = RESTATING.match(text)
        if m and next_code and m.group(1).lower()[:4] in next_code.lower():
            found.append(("restating-comment", text))
    return [(rule, line, match) for rule, match in found]


# ---------- Python ----------

def py_comments(source):
    lines = source.split("\n")
    out = []
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except (tokenize.TokenError, SyntaxError, IndentationError):
        return out
    for tok in tokens:
        if tok.type != tokenize.COMMENT:
            continue
        row = tok.start[0]
        own_line = lines[row - 1][:tok.start[1]].strip() == ""
        text = tok.string.lstrip("#").strip()
        nxt = next_code_line(lines, row, lambda l: l.startswith("#")) if own_line else ""
        if own_line or PLACEHOLDER.search(text):
            out += comment_hits(text, row, nxt)
    return out


def is_raise_of(stmt, name):
    return isinstance(stmt, ast.Raise) and stmt.cause is None and (
        stmt.exc is None or (name and isinstance(stmt.exc, ast.Name) and stmt.exc.id == name))


def broad(handler):
    t = handler.type
    return t is None or (isinstance(t, ast.Name) and t.id in ("Exception", "BaseException"))


def returns_const(stmts, value):
    return (len(stmts) == 1 and isinstance(stmts[0], ast.Return) and isinstance(stmts[0].value, ast.Constant)
            and stmts[0].value.value is value)


def forwards(fn):
    """def f(a, b): return g(a, b), with nothing added: no decorator, default, or transformation."""
    if fn.decorator_list or fn.name.startswith("__"):
        return False
    body = fn.body[1:] if (fn.body and isinstance(fn.body[0], ast.Expr)
                           and isinstance(fn.body[0].value, ast.Constant)
                           and isinstance(fn.body[0].value.value, str)) else fn.body
    if len(body) != 1 or not isinstance(body[0], ast.Return):
        return False
    call = body[0].value
    if isinstance(call, ast.Await):
        call = call.value
    if not isinstance(call, ast.Call) or call.keywords:
        return False
    a = fn.args
    if a.defaults or a.kw_defaults or a.vararg or a.kwarg or a.kwonlyargs:
        return False
    params = [p.arg for p in a.posonlyargs + a.args]
    if params and params[0] in ("self", "cls"):
        return False
    target = call.func
    if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and target.value.id in ("self", "cls"):
        return False
    args = [x.id if isinstance(x, ast.Name) else None for x in call.args]
    return bool(params) and args == params


def stub(body):
    """A body that only documents or refuses: docstrings, pass, ..., raise NotImplementedError."""
    for s in body:
        if isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) or isinstance(s, ast.Pass):
            continue
        exc = s.exc.func if isinstance(s, ast.Raise) and isinstance(s.exc, ast.Call) else getattr(s, "exc", None)
        if not (isinstance(s, ast.Raise) and isinstance(exc, ast.Name) and exc.id == "NotImplementedError"):
            return False
    return True


def own_scope(fn):
    """The nodes of fn's body, without the bodies of the functions, lambdas and classes nested in it."""
    todo = list(fn.body)
    while todo:
        node = todo.pop()
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            todo.extend(ast.iter_child_nodes(node))


def free_signature(fn, cls):
    """False when something outside fn may fix its signature or its async: a decorator other than
    staticmethod or classmethod (a framework registers it), a class with bases (an override or an
    interface), a dunder (a protocol), a stub (an abstract method)."""
    if any(not (isinstance(d, ast.Name) and d.id in ("staticmethod", "classmethod")) for d in fn.decorator_list):
        return False
    if cls is not None and (cls.keywords or any(not (isinstance(b, ast.Name) and b.id == "object")
                                                for b in cls.bases)):
        return False
    return not fn.name.startswith("__") and not stub(fn.body)


def never_awaits(fn):
    return not any(isinstance(n, (ast.Await, ast.AsyncFor, ast.AsyncWith, ast.Yield, ast.YieldFrom))
                   or isinstance(n, ast.comprehension) and n.is_async for n in own_scope(fn))


def trailing_unused(names, used):
    """unused-parameter in every language: the parameters after the last one read, in order, since a
    caller fills the earlier ones by position. A None name (self, _x, a variadic) holds its place too."""
    unused = []
    for name, read in zip(reversed(names), reversed(used)):
        if name is None or read:
            break
        unused.insert(0, name)
    return unused


def unused_params(fn):
    """The trailing parameters the body never reads; self, cls, _names and *args hold their place,
    **kwargs is left out, and so are test functions (pytest passes fixtures by name) and bodies that
    read locals() or vars()."""
    if fn.name.startswith("test"):
        return []
    a = fn.args
    names = [None if p.arg in ("self", "cls") or p.arg.startswith("_") else p.arg
             for p in a.posonlyargs + a.args + ([a.vararg] if a.vararg else []) + a.kwonlyargs]
    if a.vararg:
        names[len(a.posonlyargs) + len(a.args)] = None
    read = {n.id for s in fn.body for n in ast.walk(s) if isinstance(n, ast.Name)}
    if read & {"locals", "vars"}:
        return []
    return trailing_unused(names, [n in read for n in names])


def py_hits(source):
    with warnings.catch_warnings():  # invalid escapes in the scanned code are not our report
        warnings.simplefilter("ignore")
        tree = ast.parse(source)
    lines = source.split("\n")
    hits = py_comments(source)
    owner = {id(f): c for c in ast.walk(tree) if isinstance(c, ast.ClassDef) for f in c.body}
    overloaded = {f.name for f in ast.walk(tree) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))
                  and any((d.id if isinstance(d, ast.Name) else getattr(d, "attr", "")) == "overload"
                          for d in f.decorator_list)}  # the implementation's signature covers its overloads
    nested = {id(n) for f in ast.walk(tree) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))
              for n in own_scope(f) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}  # callbacks, mostly
    for node in ast.walk(tree):
        if isinstance(node, ast.Try) or type(node).__name__ == "TryStar":
            for i, handler in enumerate(node.handlers):
                last = i == len(node.handlers) - 1  # an earlier bare raise lets some errors past a later handler
                if last and len(handler.body) == 1 and is_raise_of(handler.body[0], handler.name):
                    hits.append(("catch-rethrow", handler.lineno, lines[handler.lineno - 1].strip()))
                elif broad(handler) and len(handler.body) == 1 and isinstance(handler.body[0], ast.Pass) \
                        and "#" not in lines[handler.body[0].lineno - 1]:
                    hits.append(("swallowed-exception", handler.lineno, lines[handler.lineno - 1].strip()))
        elif isinstance(node, ast.If):
            if (returns_const(node.body, True) and returns_const(node.orelse, False)) or \
                    (returns_const(node.body, False) and returns_const(node.orelse, True)):
                hits.append(("bool-return", node.lineno, lines[node.lineno - 1].strip()))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if forwards(node) and node.name not in overloaded:
                hits.append(("forwarding-wrapper", node.lineno, "def %s" % node.name))
            if free_signature(node, owner.get(id(node))) and node.name not in overloaded:
                if isinstance(node, ast.AsyncFunctionDef) and never_awaits(node):
                    hits.append(("async-without-await", node.lineno, "async def %s" % node.name))
                unused = [] if id(node) in nested else unused_params(node)
                if unused:
                    hits.append(("unused-parameter", node.lineno, "%s: unused %s" % (node.name, ", ".join(unused))))
            doc = ast.get_docstring(node)
            if doc and "\n" not in doc.strip() and len(doc.split()) >= 2 and "(" not in doc:
                words = {w.lower() for w in WORD.findall(doc)} - STOPWORDS
                if words and words <= name_words(node.name) | {"returns", "gets", "sets"}:
                    hits.append(("restating-docstring", node.body[0].lineno, doc.strip()))
            annotated = {p.arg: p.annotation.id for p in node.args.args
                         if isinstance(p.annotation, ast.Name)}
            for sub in ast.walk(node):
                if isinstance(sub, ast.If) and any(isinstance(s, ast.Raise) for s in sub.body):
                    for call in ast.walk(sub.test):
                        if (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                                and call.func.id == "isinstance" and len(call.args) == 2
                                and isinstance(call.args[0], ast.Name) and isinstance(call.args[1], ast.Name)
                                and annotated.get(call.args[0].id) == call.args[1].id):
                            hits.append(("annotated-isinstance", sub.lineno, lines[sub.lineno - 1].strip()))
        elif isinstance(node, ast.Call) and isinstance(node.func, (ast.Name, ast.Attribute)):
            src = lines[node.lineno - 1]
            if OUTPUT_CALL.search(src) and any(isinstance(a, (ast.Constant, ast.JoinedStr)) and EMOJI.search(
                    ast.get_source_segment(source, a) or "") for a in node.args):
                hits.append(("emoji-output", node.lineno, src.strip()))
    return hits


# ---------- JavaScript / TypeScript ----------

JS_CATCH_RETHROW = re.compile(r"catch\s*\(\s*(\w+)\s*\)\s*\{\s*throw\s+\1\s*;?\s*\}")
JS_EMPTY_CATCH = re.compile(r"catch\s*(\(\s*\w*\s*\))?\s*\{\s*\}")
# a return type stops at the statement's end, so a declaration with no body costs no scan to the file's end
JS_FORWARD = re.compile(r"(?:export\s+)?(?:async\s+)?function\s+(\w+)\s*\(([^)]*)\)\s*(?::\s*[^{;]+)?\{\s*"
                        r"return\s+(?:await\s+)?([\w.]+)\s*\(([^)]*)\)\s*;?\s*\}")


# a TypeScript generic between a function's name and its parameters, one level of nesting: <K, V extends Map<K>>
JS_GENERIC = r"(?:<[^()<>]*(?:<[^()<>]*>[^()<>]*)*>\s*)?"
JS_ASYNC = re.compile(r"\basync(?:\s+(?:function\b\s*(?P<gen>\*)?\s*(?P<fn>[\w$]*)\s*%s\(|(?P<mgen>\*)?\s*"
                      r"(?P<method>[\w$]+)\s*%s\(|(?P<single>[\w$]+)\s*=>)|\s*(?P<arrow>\())" % (JS_GENERIC, JS_GENERIC))
JS_FUNCTION = re.compile(r"\bfunction\b\s*\*?\s*([\w$]+)\s*%s\(" % JS_GENERIC)
JS_SUBCLASS = re.compile(r"\bclass\b[^{;]*\b(?:extends|implements)\b[^{]*\{")
JS_BOOL_RETURN = re.compile(r"\s*(?P<b1>\{\s*)?return\s+(?P<v1>true|false)\s*;?\s*(?(b1)\})\s*else\s*"
                            r"(?P<b2>\{\s*)?return\s+(?P<v2>true|false)\s*(?:;\s*(?(b2)\})|(?(b2)\}|(?=\n)))")
# the code before a `/` that makes it a regex literal, and before a `<` that makes it JSX
JS_REGEX_AFTER = set("(,=:[!&|?{};+-*%<>~^")
JS_EXPRESSION_WORDS = {"return", "typeof", "instanceof", "in", "of", "new", "delete", "void", "throw", "case", "do",
                       "else", "yield", "await"}
JSX_AFTER = set("(,=:?&|!{[;")
JSX_DEPTH = 40
PHP_HEREDOC = re.compile(r"<<<[ \t]*(['\"]?)([A-Za-z_]\w*)\1[ \t]*\n")


class _NoJSX(Exception):
    """Reading JSX went over its budget (text that only looked like JSX): read the file again without it."""


def js_scan(source, jsx=False, php=False):
    """The source with comments and the text of strings, regex literals and JSX blanked, newlines kept, so
    patterns see code only and offsets equal the source's; and each comment as (start, end, "line" or
    "block"). The expressions in a template literal's ${...} and a JSX {...} stay code. A JavaScript quote
    ends at the line's end. php=True reads PHP: # comments, strings across lines, heredoc and nowdoc
    bodies, and the HTML outside <?php ... ?> blanked as text."""
    try:
        return _lex(source, jsx, php)
    except (_NoJSX, RecursionError):
        return _lex(source, False, php)


def js_code(source, jsx=False, php=False):
    return js_scan(source, jsx, php)[0]


def _lex(source, jsx, php):
    out, n, comments = list(source), len(source), []
    journal = [None]  # (index, character) of each blanked character while a JSX element is tried
    budget = [4 * n + 10000]
    unclosed = [-1]  # the end of the last line where a regex literal was tried and never closed

    def blank(a, b):
        log = journal[0]
        for k in range(a, min(b, n)):
            if out[k] != "\n":
                if log is not None:
                    log.append((k, out[k]))
                out[k] = " "

    def tick():
        if journal[0] is not None:
            budget[0] -= 1
            if budget[0] < 0:
                raise _NoJSX

    def before(i):
        """The last code character before i, the character before that, and the word it ends."""
        k = i - 1
        while k >= 0 and out[k].isspace():
            k -= 1
        if k < 0:
            return "", "", ""
        w = k
        while w >= 0 and (out[w].isalnum() or out[w] in "_$"):
            w -= 1
        return out[k], out[k - 1] if k else "", "".join(out[w + 1:k + 1])

    def html(i):
        """PHP: the index of the next <?php, <?= or <?, with the text before it blanked."""
        j = source.find("<?", i)
        j = n if j < 0 else j
        blank(i, j)
        return j

    def element(i, level):
        """A JSX element from the < at i: its attribute strings and child text blanked, the index after it;
        None when it is not JSX after all (a TSX generic) or never closes."""
        if level > JSX_DEPTH:
            return None
        j = i + 1
        if source[j] == ">":
            j += 1
        else:
            k = j
            while k < n and (source[k].isalnum() or source[k] in "_$.:-"):
                k += 1
            rest = source[k:k + 8].lstrip(" \t")
            if k == j or rest.startswith((",", "extends ")):
                return None
            j = k
            while True:
                tick()
                if j >= n:
                    return None
                ch = source[j]
                if ch == ">":
                    j += 1
                    break
                if source.startswith("/>", j):
                    return j + 2
                if ch in "'\"":
                    e = source.find(ch, j + 1)
                    if e < 0:
                        return None
                    blank(j + 1, e)
                    j = e + 1
                elif ch == "{":
                    j = code(j + 1, True, level)
                elif ch in "<;":
                    return None
                else:
                    j += 1
        while j < n:
            tick()
            if source.startswith("</", j):
                e = source.find(">", j)
                return None if e < 0 else e + 1
            ch = source[j]
            if ch == "<":
                e = element(j, level + 1)
                if e is None:
                    return None
                j = e
            elif ch == "{":
                j = code(j + 1, True, level)
            else:
                blank(j, j + 1)
                j += 1
        return None

    def code(i, until_brace, level):
        depth, templates = 0, []
        while i < n:
            tick()
            c = source[i]
            if source.startswith("//", i) or php and c == "#" and not source.startswith("#[", i):
                j = source.find("\n", i)
                j = n if j < 0 else j
                if php:  # a PHP line comment also ends at ?>
                    close = source.find("?>", i, j)
                    j = j if close < 0 else close
                comments.append((i, j, "line"))
                blank(i, j)
                i = j
                continue
            if source.startswith("/*", i):
                j = source.find("*/", i + 2)
                j = n if j < 0 else j + 2
                comments.append((i, j, "block"))
                blank(i, j)
                i = j
                continue
            if php and source.startswith("?>", i):
                i = html(i + 2)
                continue
            if php and source.startswith("<<<", i):
                m = PHP_HEREDOC.match(source, i)
                if m:
                    end = re.compile(r"^[ \t]*%s\b" % m.group(2), re.M).search(source, m.end())
                    j = end.start() if end else n
                    blank(m.end(), j)
                    i = j
                    continue
            if c in "'\"":
                j = i + 1
                while j < n and source[j] != c and (php or source[j] != "\n"):
                    j += 2 if source[j] == "\\" else 1
                blank(i + 1, j)
                i = j + 1
                continue
            if not php and (c == "`" or c == "}" and templates and templates[-1] == depth):
                if c == "}":
                    templates.pop()
                j = i + 1
                while j < n and source[j] != "`" and not source.startswith("${", j):
                    j += 2 if source[j] == "\\" else 1
                blank(i + 1, j)
                if source.startswith("${", j):
                    templates.append(depth)
                    i = j + 2
                else:
                    i = j + 1
                continue
            if not php and c == "/" and i > unclosed[0]:
                prev, _, word = before(i)
                if prev in JS_REGEX_AFTER or not prev or word in JS_EXPRESSION_WORDS:
                    j, in_class = i + 1, False
                    while j < n and source[j] != "\n" and (in_class or source[j] != "/"):
                        in_class = (in_class or source[j] == "[") and source[j] != "]"
                        j += 2 if source[j] == "\\" else 1
                    if j < n and source[j] == "/":
                        blank(i + 1, j)
                        i = j + 1
                        continue
                    unclosed[0] = j  # no regex closes on the rest of this line: a division, read once
            if jsx and c == "<" and i + 1 < n and (source[i + 1].isalpha() or source[i + 1] == ">"):
                prev, prev2, word = before(i)
                if prev in JSX_AFTER or not prev or word in ("return", "yield", "default") or prev + prev2 == ">=":
                    top = journal[0] is None
                    if top:
                        journal[0] = []
                    mark, marked = len(journal[0]), len(comments)
                    e = element(i, level + 1)
                    if e is None:
                        for k, ch in reversed(journal[0][mark:]):
                            out[k] = ch
                        del journal[0][mark:]
                        del comments[marked:]
                    if top:
                        journal[0] = None
                    if e is not None:
                        i = e
                        continue
            if c == "{":
                depth += 1
            elif c == "}":
                if depth == 0 and until_brace:
                    return i + 1
                depth -= 1
            i += 1
        return n

    code(html(0) if php else 0, False, 0)
    return "".join(out), comments


def line_starts(text):
    """Offsets where each line starts, for line_at."""
    return [0] + [m.end() for m in re.finditer("\n", text)]


def line_at(starts, at):
    return bisect.bisect_right(starts, at)


def span_comment_hits(source, comments, lines, starts, is_comment, own_block=False):
    """Comment rules on the comments a lexer found: an own-line line comment is judged whole, a trailing
    one for placeholders only (its match is the line in JavaScript, the comment's text in PHP); a block
    comment for placeholders on each line, or whole when own_block and it is one line on its own, not a
    docblock (PHP)."""
    hits = []
    for start, end, kind in comments:
        row = line_at(starts, start)
        text = source[start:end]
        own = source[starts[row - 1]:start].strip() == ""
        eol = source.find("\n", end)
        alone = own and source[end:len(source) if eol < 0 else eol].strip() == ""
        if kind == "line":
            body = php_comment_text(text)
            if own:
                hits += comment_hits(body, row, next_code_line(lines, row, is_comment))
            elif PLACEHOLDER.search(body):
                hits.append(("placeholder", row, body if own_block else lines[row - 1].strip()))
        elif own_block and alone and "\n" not in text and not text.startswith("/**"):
            hits += comment_hits(php_comment_text(text), row, next_code_line(lines, row, is_comment))
        else:
            for k, part in enumerate(text.split("\n")):
                if PLACEHOLDER.search(part):
                    hits.append(("placeholder", row + k, php_comment_text(part)))
    return hits


def js_body(code, i, arrow, pairs):
    """The index of the { that opens a body after a parameter list closed at i, past a type annotation
    (whose own parentheses, object types and => are skipped); None for a declaration with no body or an
    arrow with an expression body."""
    angle = 0
    while i < len(code):
        if code.startswith("=>", i):
            if not arrow or angle > 0:  # a function type inside the annotation
                i += 2
                continue
            j = i + 2
            while j < len(code) and code[j].isspace():
                j += 1
            return j if code[j:j + 1] == "{" else None
        c = code[i]
        if c in "([" or c == "{" and not arrow and prior(code, i) in (":", "|", "&", "<", ","):
            close = pairs.get(i)
            if close is None:
                return None
            i = close + 1
            continue
        angle += {"<": 1, ">": -1}.get(c, 0)
        if angle <= 0:
            if c == "{":
                return None if arrow else i
            if c in ";)}=,":
                return None
        i += 1
    return None


def prior(code, i):
    """The last character before i that is not blank, or ""."""
    k = i - 1
    while k >= 0 and code[k].isspace():
        k -= 1
    return code[k] if k >= 0 else ""


def js_split(params):
    """Parameters split at top-level commas, so a generic type's comma stays inside its parameter."""
    parts, depth, start = [], 0, 0
    for i, c in enumerate(params):
        if c == ">" and params[i - 1:i] == "=":  # the arrow of a function type
            continue
        depth += {"(": 1, "[": 1, "{": 1, "<": 1, ")": -1, "]": -1, "}": -1, ">": -1}.get(c, 0)
        if c == "," and depth == 0:
            parts.append(params[start:i])
            start = i + 1
    return parts + [params[start:]]


def js_async_hits(code, pairs, starts):
    """async functions, arrows and methods whose braced body never awaits; generators, empty bodies and
    methods of a class that extends or implements another (an override keeps its async) are left out."""
    subclass = []
    for m in JS_SUBCLASS.finditer(code):
        end = pairs.get(m.end() - 1)
        subclass.append((m.end(), end if end is not None else len(code)))
    hits = []
    for m in JS_ASYNC.finditer(code):
        if m.group("gen") or m.group("mgen"):
            continue
        if m.group("method") and any(a <= m.start() < b for a, b in subclass):
            continue
        if m.group("single"):
            start = m.end() - 2
        else:
            close = pairs.get(m.end() - 1)
            if close is None:
                continue
            start = close + 1
        body = js_body(code, start, not (m.group("fn") is not None or m.group("method")), pairs)
        end = pairs.get(body) if body is not None else None
        if end is None or not code[body + 1:end].strip() or re.search(r"\bawait\b", code[body:end]):
            continue
        name = m.group("fn") or m.group("method")
        if not name:
            line = code[max(code.rfind("\n", 0, m.start()) + 1, m.start() - 200):m.start()]
            before = re.search(r"([\w$]+)\s*[:=]\s*$", line)
            name = before.group(1) if before else "arrow"
        hits.append(("async-without-await", line_at(starts, m.start()), "async %s" % name))
    return hits


def js_unused_hits(code, pairs, starts):
    """Named function declarations only (arrows and anonymous functions are mostly callbacks, methods may
    be overrides); only the parameters after the last one read, since earlier ones hold a position."""
    hits = []
    for m in JS_FUNCTION.finditer(code):
        close = pairs.get(m.end() - 1)
        body = js_body(code, close + 1, False, pairs) if close is not None else None
        end = pairs.get(body) if body is not None else None
        if end is None or not code[body + 1:end].strip() or re.search(r"\b(arguments|eval)\b", code[body:end]):
            continue
        params, names, later = js_split(code[m.end():close]), [], []
        for k, part in enumerate(params):
            name = re.match(r"\s*([\w$]+)\s*\??\s*(?:[:=]|$)", part)
            names.append(name.group(1) if name and name.group(1) != "this" else None)
            later.append(",".join(params[k + 1:]))
        used = [n is None or n.startswith("_") or re.search(r"(?<![\w$])%s(?![\w$])" % re.escape(n),
                                                             later[k] + code[body:end])
                for k, n in enumerate(names)]
        unused = trailing_unused(names, used)
        if unused:
            hits.append(("unused-parameter", line_at(starts, m.start()),
                         "%s: unused %s" % (m.group(1), ", ".join(unused))))
    return hits


def js_bool_return_hits(code, source, pairs, starts):
    hits = []
    for m in re.finditer(r"\bif\s*\(", code):
        close = pairs.get(m.end() - 1)
        tail = JS_BOOL_RETURN.match(code, close + 1) if close is not None else None
        if tail and tail.group("v1") != tail.group("v2"):
            hits.append(("bool-return", line_at(starts, m.start()),
                         re.sub(r"\s+", " ", source[m.start():tail.end()]).strip()))
    return hits


def js_params(text):
    names = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "=" in part or part.startswith(("...", "{", "[")):
            return None
        names.append(part.split(":")[0].strip().rstrip("?"))
    return names


def without_comments(source, comments):
    out = list(source)
    for start, end, _ in comments:
        for k in range(start, end):
            if out[k] != "\n":
                out[k] = " "
    return "".join(out)


def js_hits(source, jsx=True):
    """jsx=False for TypeScript's .ts files, where <T> is a type, not an element."""
    code, comments = js_scan(source, jsx=jsx)
    lines, starts, pairs = source.split("\n"), line_starts(source), bracket_pairs(code)
    hits = span_comment_hits(source, comments, lines, starts, lambda l: l.startswith("//"))
    plain = without_comments(source, comments).split("\n")
    for i, (raw, code_line) in enumerate(zip(lines, code.split("\n")), 1):
        if OUTPUT_CALL.search(code_line) and EMOJI.search(plain[i - 1]):
            hits.append(("emoji-output", i, raw.strip()))
    for pattern, rule in ((JS_CATCH_RETHROW, "catch-rethrow"), (JS_EMPTY_CATCH, "swallowed-exception")):
        for m in pattern.finditer(code):
            if rule == "swallowed-exception" and source[code.rfind("{", m.start(), m.end()) + 1:m.end() - 1].strip():
                continue  # a comment inside says why the error is dropped
            hits.append((rule, line_at(starts, m.start()), re.sub(r"\s+", " ", source[m.start():m.end()])))
    for m in JS_FORWARD.finditer(code):
        params, args = js_params(m.group(2)), js_params(m.group(4))
        if params and params == args:
            hits.append(("forwarding-wrapper", line_at(starts, m.start()), "function %s" % m.group(1)))
    return hits + js_async_hits(code, pairs, starts) + js_unused_hits(code, pairs, starts) + \
        js_bool_return_hits(code, source, pairs, starts)


# ---------- PHP ----------
# Two readers (ADR 0022): PHP's own tokenizer when a php binary is on PATH, one call per scan for every
# PHP file; line patterns otherwise. Blade templates get the comment rules only, always by line patterns.

TOKENIZER, LINES = "tokenizer", "line-patterns"
# reads a JSON list of sources on stdin, prints a marker line, then one JSON token list per source;
# a token is [name, text] or a one-character string. Single quotes only: the code goes through argv.
PHP_TOKENIZE = (
    "if (!function_exists('token_get_all')) { exit(3); }"
    "$in = json_decode(stream_get_contents(STDIN), true);"
    "echo PHP_EOL, '--supah-tokens--', PHP_EOL;"
    "foreach ($in as $src) {"
    " $out = [];"
    " foreach (token_get_all($src) as $t) { $out[] = is_array($t) ? [token_name($t[0]), $t[1]] : $t; }"
    " echo json_encode($out, JSON_INVALID_UTF8_SUBSTITUTE), PHP_EOL;"
    "}")
PHP_OUTPUT_NAMES = {"printf", "vprintf", "fprintf", "fwrite", "fputs", "error_log", "print_r", "var_dump", "dump",
                    "dd", "writeln", "write", "info", "line", "comment", "error", "warn", "warning", "success",
                    "note", "notice", "debug", "alert", "critical", "emergency", "log", "caution"}
PHP_OUTPUT = re.compile(r"(?<![\w$>:\\])(echo|print|exit|die)\b|\b(%s)\s*\(" % "|".join(sorted(PHP_OUTPUT_NAMES)), re.I)
PHP_BLANK = ("T_WHITESPACE", "T_COMMENT", "T_DOC_COMMENT")
PHP_STRINGS = {"T_CONSTANT_ENCAPSED_STRING", "T_ENCAPSED_AND_WHITESPACE"}
PHP_STATEMENT_START = {";", "{", "}", "T_OPEN_TAG", "T_OPEN_TAG_WITH_ECHO", "T_CLOSE_TAG"}
BLADE_COMMENT = re.compile(r"\{\{--(.*?)--\}\}")
# the last catch of a try that only rethrows its own exception, and an empty catch (its types judged broad or not)
# (explicit tokens, no two adjacent parts that can match the same text: slop-guard runs these on every save)
PHP_CATCH_TYPES = r"\bcatch\s*\(\s*([\w\\]+(?:\s*\|\s*[\w\\]+)*)\s*"
PHP_CATCH_RETHROW = re.compile(PHP_CATCH_TYPES + r"\$(\w+)\s*\)\s*\{\s*throw\s+\$\2\s*;\s*\}(?!\s*catch\b)", re.I)
PHP_EMPTY_CATCH = re.compile(PHP_CATCH_TYPES + r"(?:\$\w+\s*)?\)\s*\{\s*\}", re.I)
# line patterns for the two function rules JavaScript also reads by pattern, run on the source with comments
# and strings blanked: function f($a) { return g($a); }, and if (...) return true; else return false;
PHP_FORWARD = re.compile(r"\bfunction\s+(?:&\s*)?(?P<name>\w+)\s*\((?P<params>[^()]*)\)\s*(?::\s*\??[\w\\|]+\s*)?"
                         r"\{\s*return\s+(?P<callee>[\w$\\:>?-]+)\s*\((?P<args>[^()]*)\)\s*;\s*\}", re.I)
PHP_IF = re.compile(r"\b(?:elseif|if)\s*\(", re.I)
PHP_BOOL_RETURN = re.compile(JS_BOOL_RETURN.pattern, re.I)


def php_tokens(sources):
    """One php call tokenizes every source: a list of [(kind, text, line)] per source, None for a source
    whose tokens do not add up to it, or None for all when php is missing or fails."""
    try:
        php = find_exe("php")
        out = subprocess.run([php, "-d", "display_errors=0", "-d", "error_reporting=0", "-d", "xdebug.mode=off",
                              "-d", "memory_limit=1G", "-r", PHP_TOKENIZE],
                             input=json.dumps(sources).encode("utf-8"), capture_output=True, timeout=300)
    except (OSError, subprocess.SubprocessError):
        return None
    text = out.stdout.decode("utf-8", "replace")
    if out.returncode != 0 or "--supah-tokens--" not in text:
        return None
    rows = text.split("--supah-tokens--", 1)[1].split("\n")[1:]
    if len(rows) < len(sources):
        return None
    result = []
    for source, row in zip(sources, rows):
        try:
            raw = json.loads(row)
        except ValueError:
            result.append(None)
            continue
        tokens, line = [], 1
        for t in raw:
            kind, txt = (t[0], t[1]) if isinstance(t, list) else (t, t)
            tokens.append((kind, txt, line))
            line += txt.count("\n")
        result.append(tokens if "".join(t[1] for t in tokens) == source else None)
    return result


def php_comment_text(line):
    return re.sub(r"^\s*(/\*+|\*+/?|//|#)", "", line).replace("*/", "").strip()


def php_token_hits(source, tokens):
    lines = source.split("\n")
    hits = []
    significant = [i for i, t in enumerate(tokens) if t[0] not in PHP_BLANK]
    for i, (kind, text, row) in enumerate(tokens):
        if kind in ("T_COMMENT", "T_DOC_COMMENT"):
            before, j = "", i - 1
            while j >= 0 and "\n" not in tokens[j][1]:
                before, j = tokens[j][1] + before, j - 1
            own_line = (before + (tokens[j][1].rsplit("\n", 1)[1] if j >= 0 else "")).strip() == ""
            at = bisect.bisect_right(significant, i)
            next_code = lines[tokens[significant[at]][2] - 1].strip() if at < len(significant) else ""
            body = text.rstrip("\n").split("\n")
            if kind == "T_COMMENT" and len(body) == 1 and own_line:
                hits += comment_hits(php_comment_text(body[0]), row, next_code)
                continue
            for k, part in enumerate(body):  # docblocks and multi-line comments: placeholders only
                if PLACEHOLDER.search(part):
                    hits.append(("placeholder", row + k, php_comment_text(part)))
        elif kind in PHP_STRINGS and EMOJI.search(text):
            j = i
            while j > 0 and tokens[j - 1][0] not in PHP_STATEMENT_START:
                j -= 1
            statement = tokens[j:i]
            if any(t[0] in ("T_ECHO", "T_PRINT", "T_EXIT") or t[0] == "T_STRING" and t[1].lower() in PHP_OUTPUT_NAMES
                   for t in statement):
                start = next((t[2] for t in statement if t[0] not in PHP_BLANK), row)
                hits.append(("emoji-output", start, lines[start - 1].strip()))
    return hits + php_structure_hits(tokens, lines)


# Structural PHP rules read the tokens: catch blocks, functions with their parameters, return types and
# docblocks, if/else pairs. The two catch rules, forwarding-wrapper and bool-return also have a line pattern
# (php_line_hits); the docblock and type-check rules and unused-parameter do not.

PHP_MODIFIERS = {"T_PUBLIC", "T_PROTECTED", "T_PRIVATE", "T_STATIC", "T_FINAL", "T_ABSTRACT", "T_READONLY"}
PHP_BROAD = {"throwable", "exception", "error"}
PHP_CALLEE = {"T_VARIABLE", "T_OBJECT_OPERATOR", "T_NULLSAFE_OBJECT_OPERATOR", "T_STRING", "T_NAME_QUALIFIED",
              "T_NAME_FULLY_QUALIFIED", "T_NAME_RELATIVE", "T_NS_SEPARATOR", "T_DOUBLE_COLON", "T_STATIC"}
PHP_COMPARE = {"T_IS_EQUAL", "T_IS_NOT_EQUAL", "T_IS_IDENTICAL", "T_IS_NOT_IDENTICAL", "T_IS_SMALLER_OR_EQUAL",
               "T_IS_GREATER_OR_EQUAL"}
PHP_IS_TYPE = {"is_string": "string", "is_int": "int", "is_integer": "int", "is_long": "int", "is_float": "float",
               "is_double": "float", "is_bool": "bool", "is_array": "array", "is_object": "object",
               "is_callable": "callable", "is_iterable": "iterable"}
PHP_SCALARS = set(PHP_IS_TYPE.values()) | {"mixed", "void", "null", "never", "self", "static", "parent"}
PHP_INTERFACE_METHODS = {"offsetget", "offsetset", "offsetexists", "offsetunset", "getiterator", "count",
                         "jsonserialize", "current", "key", "next", "rewind", "valid"}
# a docblock that ties a method to something outside it: a Doctrine annotation such as @Route(...), the
# implementation of an inherited signature, a deprecated alias kept for callers
PHP_IMPOSED_DOC = re.compile(r"@[A-Z]\w*(\\\w+)*\s*\(|\{?@inheritdoc\b|@deprecated\b", re.I)
DOC_VAR = re.compile(r"&?(?:\.\.\.)?\$(\w+)")
DOC_RETURN = re.compile(r"@return\s+(.*)$")


def php_type_set(text):
    """A type as a comparable set: ?T is T|null, a class is its last name segment, case ignored."""
    text = text.replace(" ", "")
    if text.startswith("?"):
        text = text[1:] + "|null"
    return frozenset(part.lstrip("\\").rsplit("\\", 1)[-1].lower() for part in text.split("|") if part)


def split_doc_type(text):
    """`int<0, max> The count` -> ("int<0, max>", "The count"): the type ends at the first space outside <>, {}, ()."""
    depth = 0
    for k, ch in enumerate(text):
        depth += ch in "<{(" and 1 or ch in ">})" and -1 or 0
        if ch.isspace() and depth == 0:
            return text[:k], text[k:].strip()
    return text, ""


PHP_OPENERS = {"(", "{", "[", "T_CURLY_OPEN", "T_DOLLAR_OPEN_CURLY_BRACES", "T_ATTRIBUTE"}


def php_brackets(sig):
    """Each opening bracket's index in sig -> the index of the bracket that closes it, in one pass."""
    pairs, stack = {}, []
    for j, t in enumerate(sig):
        if t[0] in PHP_OPENERS:
            stack.append(j)
        elif t[0] in (")", "}", "]") and stack:
            pairs[stack.pop()] = j
    return pairs


def php_closing(sig, i, pairs=None):
    """Index of the bracket that closes sig[i], or the last index when none does. A caller that looks up
    many brackets of one file passes php_brackets(sig), so an unclosed one costs no scan to the end."""
    if pairs is None:
        pairs = php_brackets(sig[i:])
        return pairs[0] + i if 0 in pairs else len(sig) - 1
    return pairs.get(i, len(sig) - 1)


def php_params(sig, start, end):
    """Parameters between the brackets sig[start] and sig[end]: [(name, type, default text or None, variadic)]."""
    params, part, depth = [], [], 0
    for t in sig[start + 1:end] + [(",", ",", 0)]:
        if t[0] in ("(", "[", "T_ATTRIBUTE"):
            depth += 1
        elif t[0] in (")", "]"):
            depth -= 1
        if t[0] == "," and depth == 0:
            var = next((k for k, p in enumerate(part) if p[0] == "T_VARIABLE"), None)
            if var is not None:
                head = part[:var]
                attr_end = max((k for k, p in enumerate(head) if p[0] == "]"), default=-1)
                type_ = "".join(p[1] for p in head[attr_end + 1:] if p[0] not in PHP_MODIFIERS and p[0] not in (
                    "&", "T_ELLIPSIS", "T_AMPERSAND_FOLLOWED_BY_VAR_OR_VARARG"))
                default = "".join(p[1] for p in part[var + 2:]) if var + 1 < len(part) and part[var + 1][0] == "=" \
                    else None
                params.append((part[var][1][1:], type_, default, any(p[0] == "T_ELLIPSIS" for p in head)))
            part = []
        else:
            part.append(t)
    return params


def php_functions(tokens, sig, pairs):
    """Every function, method, closure and arrow function, with its docblock, attributes, parameters,
    return type and body (indices into sig of its braces, None when abstract or an arrow function)."""
    out = []
    for k, t in enumerate(sig):
        if t[0] not in ("T_FUNCTION", "T_FN"):
            continue
        j = k + 1
        if j < len(sig) and sig[j][0] in ("&", "T_AMPERSAND_FOLLOWED_BY_VAR_OR_VARARG",
                                          "T_AMPERSAND_NOT_FOLLOWED_BY_VAR_OR_VARARG"):
            j += 1
        name = sig[j][1] if j < len(sig) and sig[j][0] != "(" else None  # a keyword such as print may name a method
        j += name is not None
        if j >= len(sig) or sig[j][0] != "(":
            continue
        close = php_closing(sig, j, pairs)
        fn = {"name": name, "line": t[2], "at": k, "params": php_params(sig, j, close), "returns": "",
              "body": None, "doc": None, "attributed": False}
        j = close + 1
        if j < len(sig) and sig[j][0] == "T_USE":
            j = php_closing(sig, j + 1, pairs) + 1
        if j < len(sig) and sig[j][0] == ":":
            r = j + 1
            while r < len(sig) and sig[r][0] not in ("{", ";", "T_DOUBLE_ARROW"):
                r += 1
            fn["returns"] = "".join(x[1] for x in sig[j + 1:r])
            j = r
        if j < len(sig) and sig[j][0] == "{" and t[0] == "T_FUNCTION" and j in pairs:  # unclosed: not guessed
            fn["body"] = (j, pairs[j])
        out.append(fn)
    # docblock and attributes: walk back from `function` over modifiers, attributes, whitespace and comments
    index = {id(t): n for n, t in enumerate(tokens)}
    for fn in out:
        n, depth = index[id(sig[fn["at"]])] - 1, 0
        while n >= 0:
            kind, text = tokens[n][0], tokens[n][1]
            if depth:
                depth += (kind == "]") - (kind in ("[", "T_ATTRIBUTE"))
            elif kind == "]":
                fn["attributed"], depth = True, 1
            elif kind == "T_COMMENT" and text.startswith("#["):  # an attribute before PHP 8
                fn["attributed"] = True
            elif kind == "T_DOC_COMMENT":
                fn["doc"] = tokens[n]
                break
            elif kind not in PHP_MODIFIERS and kind not in ("T_WHITESPACE", "T_COMMENT"):
                break
            n -= 1
    return out


def php_imposed(name, doc, attributed):
    """True when something else imposes the signature: a magic method, an ArrayAccess, Iterator, Countable
    or JsonSerializable method, an attribute, or a docblock with an annotation, {@inheritdoc} or @deprecated."""
    return not name or name.startswith("__") or name.lower() in PHP_INTERFACE_METHODS or attributed or \
        bool(doc and PHP_IMPOSED_DOC.search(doc))


def php_forwards(fn, sig):
    """function f($a, $b) { return g($a, $b); } with nothing added: no default, variadic, parent:: call or
    `new`, and no signature something else imposes (php_imposed)."""
    if php_imposed(fn["name"], fn["doc"] and fn["doc"][1], fn["attributed"]) or not fn["params"] or not fn["body"]:
        return False
    if any(p[2] is not None or p[3] for p in fn["params"]):
        return False
    start, end = fn["body"]
    body = sig[start + 1:end]
    if len(body) < 5 or body[0][0] != "T_RETURN" or body[-1][0] != ";" or body[-2][0] != ")":
        return False
    paren = next((k for k, t in enumerate(body) if t[0] == "("), None)
    if paren is None or paren < 2 or php_closing(body, paren) != len(body) - 2:
        return False
    callee = body[1:paren]
    if any(t[0] not in PHP_CALLEE for t in callee) or callee[0][1].lower() == "parent":
        return False
    args = body[paren + 1:-2]
    if args and args[-1][0] == ",":
        args = args[:-1]
    names = [t[1][1:] if t[0] == "T_VARIABLE" else None for t in args[0::2]]
    return all(t[0] == "," for t in args[1::2]) and names == [p[0] for p in fn["params"]]


def php_docblock_hits(fn):
    """restating-docblock: the summary only repeats the function name, or a @param/@return description only
    repeats the name or type; one hit per docblock. docblock-type-echo: a @param or @return with no
    description whose type is the native declaration's (what php-cs-fixer's no_superfluous_phpdoc_tags drops)."""
    kind, text, row = fn["doc"]
    native = {p[0]: p[1] for p in fn["params"]}
    summary, tags = [], []  # tags: [line number, tag line, the lines that continue its description]
    for k, raw in enumerate(text.split("\n")):
        line = php_comment_text(raw)
        if line.startswith("@"):
            tags.append([row + k, line, ""])
        elif line and tags:
            tags[-1][2] += " " + line
        elif line:
            summary.append((row + k, line))
    hits, restating = [], []
    for at, line, more in tags:
        m = DOC_VAR.search(line) if re.match(r"@param\s", line) else None  # @param TYPE $name description
        if m and line[6:m.start()].strip():
            type_, desc = line[6:m.start()].strip(), line[m.end():]
            words, declared = name_words(m.group(1)) | name_words(type_), native.get(m.group(1), "")
        elif DOC_RETURN.match(line):
            type_, desc = split_doc_type(DOC_RETURN.match(line).group(1).strip())
            words, declared = name_words(type_) | name_words(fn["name"] or ""), fn["returns"]
        else:
            continue
        desc = (desc + more).strip()
        if not desc and declared and php_type_set(type_) == php_type_set(declared):
            hits.append(("docblock-type-echo", at, line))
        said = {w.lower() for w in WORD.findall(desc)} - STOPWORDS - {"or"}
        if said and said <= words:
            restating.append((at, line))
    if len(summary) == 1 and fn["name"]:
        at, line = summary[0]
        said = {w.lower() for w in WORD.findall(line)} - STOPWORDS
        if len(line.split()) >= 2 and "(" not in line and said and \
                said <= name_words(fn["name"]) | {"returns", "gets", "sets"}:
            restating.insert(0, (at, line))
    if restating:
        hits.append(("restating-docblock",) + min(restating))
    return hits


def php_type_check_hits(fn, sig, functions, lines):
    """is_string($x) or $x instanceof T where $x is declared with that one non-nullable type and never reassigned."""
    if not fn["body"]:
        return []
    start, end = fn["body"]
    nested = {p[0] for other in functions if start < other["at"] < end for p in other["params"]}
    typed = {}
    for name, type_, default, variadic in fn["params"]:
        if type_ and not variadic and not any(c in type_ for c in "?|&(") and (default or "").lower() != "null" \
                and name not in nested:
            typed[name] = type_.lstrip("\\").rsplit("\\", 1)[-1].lower()
    hits = []
    for k in range(start + 1, end):
        kind, text, row = sig[k]
        if kind == "T_VARIABLE" and text[1:] in typed:
            after, before = sig[k + 1][0], sig[k - 1][0]
            if after == "=" or after.endswith("_EQUAL") and after not in PHP_COMPARE or \
                    before in ("T_AS", "T_DOUBLE_ARROW", "&", "T_AMPERSAND_FOLLOWED_BY_VAR_OR_VARARG"):
                typed.pop(text[1:])
    for k in range(start + 1, end - 2):
        kind, text, row = sig[k]
        if kind == "T_STRING" and sig[k + 1][0] == "(" and sig[k + 2][0] == "T_VARIABLE" and sig[k + 3][0] == ")":
            name = sig[k + 2][1][1:]
            if name in typed and PHP_IS_TYPE.get(text.lower()) == typed[name]:
                hits.append(("annotated-type-check", row, lines[row - 1].strip()))
        elif kind == "T_VARIABLE" and text[1:] in typed and sig[k + 1][0] == "T_INSTANCEOF" and \
                typed[text[1:]] not in PHP_SCALARS and \
                sig[k + 2][1].lstrip("\\").rsplit("\\", 1)[-1].lower() == typed[text[1:]]:
            hits.append(("annotated-type-check", row, lines[row - 1].strip()))
    return hits


PHP_READS_ALL = {"compact", "func_get_args", "func_get_arg", "get_defined_vars", "extract"}


def php_unused_hits(sig, functions, pairs):
    """Named functions and methods whose trailing parameters the body never reads. Left out: closures and
    arrow functions (callbacks), methods of a class that extends or implements another and of traits
    (overrides, interfaces), magic methods (so promoted constructor parameters), bodies that are empty or
    only throw, and bodies that read variables by name ($$x, compact, func_get_args). A variadic holds its place."""
    kinds = [t[0] for t in sig]
    fixed = []  # (start, end) of class bodies whose methods another type may fix
    for k, kind in enumerate(kinds):
        if kind in ("T_CLASS", "T_TRAIT", "T_ENUM") and (k == 0 or kinds[k - 1] not in ("T_DOUBLE_COLON",
                                                                                     "T_PAAMAYIM_NEKUDOTAYIM")):
            open_at = next((j for j in range(k, len(sig)) if kinds[j] in ("{", ";")), None)
            if open_at is None or kinds[open_at] != "{":
                continue
            if kind == "T_TRAIT" or {"T_EXTENDS", "T_IMPLEMENTS"} & set(kinds[k:open_at]):
                fixed.append((open_at, php_closing(sig, open_at, pairs)))
    hits = []
    for fn in functions:
        name, at = fn["name"], fn["at"]
        if not name or not fn["body"] or name.startswith("__") or any(a < at < b for a, b in fixed):
            continue
        start, end = fn["body"]
        inner = sig[start + 1:end]
        if not inner or inner[0][0] == "T_THROW" and sum(t[0] == ";" for t in inner) == 1:
            continue
        if any(t[0] == "$" or t[0] in ("T_STRING", "T_NAME_FULLY_QUALIFIED")
               and t[1].lower().lstrip("\\") in PHP_READS_ALL for t in inner):
            continue
        read = {t[1][1:] for t in inner if t[0] == "T_VARIABLE"}
        names = [None if p[3] else p[0] for p in fn["params"]]
        unused = trailing_unused(names, [n in read for n in names])
        if unused:
            hits.append(("unused-parameter", fn["line"], "%s: unused %s" % (name, ", ".join("$" + n for n in unused))))
    return hits


def php_returns_bool(sig, k):
    """The index after `{ return true; }` or `return false;` at sig[k] and the constant, else (None, None)."""
    braced = k < len(sig) and sig[k][0] == "{"
    j = k + braced
    if j + 2 < len(sig) and sig[j][0] == "T_RETURN" and sig[j + 1][0] == "T_STRING" and \
            sig[j + 1][1].lower() in ("true", "false") and sig[j + 2][0] == ";":
        j += 3
        if not braced:
            return j, sig[j - 2][1].lower()
        if j < len(sig) and sig[j][0] == "}":
            return j + 1, sig[j - 2][1].lower()
    return None, None


def php_structure_hits(tokens, lines):
    sig = [t for t in tokens if t[0] not in PHP_BLANK]
    pairs = php_brackets(sig)
    index = {id(t): n for n, t in enumerate(tokens)}
    hits = []
    for k, (kind, text, row) in enumerate(sig):
        if kind == "T_CATCH" and k + 1 < len(sig) and sig[k + 1][0] == "(":
            close = php_closing(sig, k + 1, pairs)
            inside = sig[k + 2:close]
            var = inside[-1][1] if inside and inside[-1][0] == "T_VARIABLE" else None
            types = php_type_set("".join(t[1] for t in inside if t[0] != "T_VARIABLE"))
            body = sig[close + 1:close + 6]
            if var and [t[0] for t in body] == ["{", "T_THROW", "T_VARIABLE", ";", "}"] and body[2][1] == var and \
                    (close + 6 >= len(sig) or sig[close + 6][0] != "T_CATCH"):
                hits.append(("catch-rethrow", row, lines[row - 1].strip()))
            elif types & PHP_BROAD and [t[0] for t in body[:2]] == ["{", "}"] and all(
                    tokens[n][0] == "T_WHITESPACE" for n in range(index[id(body[0])] + 1, index[id(body[1])])):
                hits.append(("swallowed-exception", row, lines[row - 1].strip()))
        elif kind in ("T_IF", "T_ELSEIF") and k + 1 < len(sig) and sig[k + 1][0] == "(":
            after, first = php_returns_bool(sig, php_closing(sig, k + 1, pairs) + 1)
            if after is not None and after < len(sig) and sig[after][0] == "T_ELSE":
                _, second = php_returns_bool(sig, after + 1)
                if second is not None and second != first:
                    hits.append(("bool-return", row, lines[row - 1].strip()))
    functions = php_functions(tokens, sig, pairs)
    for fn in functions:
        if php_forwards(fn, sig):
            hits.append(("forwarding-wrapper", fn["line"], "function %s" % fn["name"]))
        if fn["doc"]:
            hits += php_docblock_hits(fn)
        hits += php_type_check_hits(fn, sig, functions, lines)
    return hits + php_unused_hits(sig, functions, pairs)


def bracket_pairs(code):
    """Each opening bracket's index -> its closing bracket's, in one pass; a bracket closed by the wrong
    kind gets none, and neither does any bracket still open around it."""
    pairs, stack, want = {}, [], {"(": ")", "{": "}", "[": "]"}
    for i, c in enumerate(code):
        if c in want:
            stack.append(i)
        elif c in ")}]":
            if stack and want[code[stack[-1]]] == c:
                pairs[stack.pop()] = i
            else:
                stack.clear()
    return pairs


def php_line_functions(source, lines, code):
    """forwarding-wrapper and bool-return by pattern, as JavaScript is read, with the tokenizer's filters:
    the text since the previous statement holds the function's docblock and attributes."""
    hits, starts = [], line_starts(code)
    for m in PHP_FORWARD.finditer(code):
        start = max(code.rfind(c, 0, m.start()) for c in ";{}") + 1
        head = source[start:m.start()]
        params = m.group("params").split(",")
        if len(params) > 1 and not params[-1].strip():  # a trailing comma after the last parameter
            params.pop()
        params = [re.fullmatch(r"[^$=]*?\$(\w+)\s*", p) for p in params]
        args = [a.strip() for a in m.group("args").split(",")]
        if args and not args[-1]:
            args.pop()
        if php_imposed(m.group("name"), head, "#[" in head) or not all(params) or "..." in m.group("params") or \
                m.group("callee").lower().startswith("parent:"):
            continue
        if ["$" + p.group(1) for p in params] == args:
            hits.append(("forwarding-wrapper", line_at(starts, m.start()), "function %s" % m.group("name")))
    pairs = bracket_pairs(code)
    for m in PHP_IF.finditer(code):
        close = pairs.get(m.end() - 1)
        tail = PHP_BOOL_RETURN.match(code, close + 1) if close is not None else None
        if tail and tail.group("v1").lower() != tail.group("v2").lower():
            row = line_at(starts, m.start())
            hits.append(("bool-return", row, lines[row - 1].strip()))
    return hits


def php_is_comment(s):
    return s.startswith(("//", "/*", "*")) or s.startswith("#") and not s.startswith("#[")


def php_line_hits(source):
    """Line patterns on PHP read by a small lexer (strings across lines, heredoc and nowdoc, the HTML
    outside <?php ... ?>, # and // comments): own-line comments, placeholders in any comment, output with
    an emoji, the two catch rules, forwarding-wrapper and bool-return."""
    code, comments = js_scan(source, php=True)
    lines, starts = source.split("\n"), line_starts(source)
    hits = span_comment_hits(source, comments, lines, starts, php_is_comment, own_block=True)
    plain = without_comments(source, comments).split("\n")
    for i, code_line in enumerate(code.split("\n"), 1):
        if PHP_OUTPUT.search(code_line) and EMOJI.search(plain[i - 1]):
            hits.append(("emoji-output", i, lines[i - 1].strip()))
    for m in PHP_CATCH_RETHROW.finditer(code):
        row = line_at(starts, m.start())
        hits.append(("catch-rethrow", row, lines[row - 1].strip()))
    for m in PHP_EMPTY_CATCH.finditer(code):
        if php_type_set(m.group(1)) & PHP_BROAD and \
                not source[code.rfind("{", m.start(), m.end()) + 1:m.end() - 1].strip():
            row = line_at(starts, m.start())
            hits.append(("swallowed-exception", row, lines[row - 1].strip()))
    return hits + php_line_functions(source, lines, code)


def blade_hits(source):
    """Blade templates: {{-- comments --}}, judged like a code comment above the next line, and the //
    and # comments of @php ... @endphp blocks."""
    lines = source.split("\n")
    hits, open_at, in_php = [], None, False
    for i, raw in enumerate(lines, 1):
        s = raw.strip()
        if open_at is not None:
            if PLACEHOLDER.search(s):
                hits.append(("placeholder", i, s.replace("--}}", "").strip()))
            if "--}}" in s:
                open_at = None
            continue
        if in_php:
            if s.startswith("@endphp"):
                in_php = False
            elif s.startswith("//") or s.startswith("#") and not s.startswith("#["):
                hits += comment_hits(php_comment_text(s), i, next_code_line(lines, i, php_is_comment))
            continue
        if s == "@php":
            in_php = True
            continue
        for m in BLADE_COMMENT.finditer(s):
            own = s.startswith("{{--") and s.endswith("--}}") and m.end() == len(s)
            text = m.group(1).strip()
            if own:
                hits += comment_hits(text, i, next_code_line(lines, i, lambda l: l.startswith("{{--")))
            elif PLACEHOLDER.search(text):
                hits.append(("placeholder", i, text))
        tail = BLADE_COMMENT.sub("", s)
        if "{{--" in tail:
            open_at = i
            if PLACEHOLDER.search(tail.split("{{--", 1)[1]):
                hits.append(("placeholder", i, tail.split("{{--", 1)[1].strip()))
    return hits


def find_exe(name):
    """The full path of name on PATH, searching absolute entries only. On Windows, CreateProcess and
    shutil.which (Python 3.10) look in the current folder first, where a scanned repository could plant
    a php.exe; a relative entry, an empty one or the current folder itself is skipped for the same
    reason. FileNotFoundError when name is on no such entry."""
    here = os.path.normcase(os.path.abspath(os.getcwd()))
    exts = [""]
    if os.name == "nt":
        exts = [e for e in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(os.pathsep) if e]
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        folder = folder.strip().strip('"')
        if not folder or not os.path.isabs(folder) or os.path.normcase(os.path.abspath(folder)) == here:
            continue
        for ext in exts:
            candidate = os.path.join(folder, name + ext)
            if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                return candidate
    raise FileNotFoundError("%s: not found on PATH" % name)


# ---------- driver ----------

def language(path):
    ext = os.path.splitext(path)[1].lower()
    return "py" if ext in PY else "js" if ext in JS else "php" if ext in PHP else None


def is_blade(path):
    return path.lower().endswith(".blade.php")


def normalize(source):
    """One newline, \\n, as the readers count lines, and no byte order mark, which ast rejects."""
    source = source.replace("\r\n", "\n").replace("\r", "\n")
    return source[1:] if source.startswith("\ufeff") else source


def scan_many(items, keep=None, model=None):
    """Scan (source, path) pairs; every PHP file outside Blade is tokenized by one php call."""
    items = [(normalize(source), path) for source, path in items]
    php = [i for i, (_, path) in enumerate(items) if language(path) == "php" and not is_blade(path)]
    tokens = (php_tokens([items[i][0] for i in php]) if php else None) or [None] * len(php)
    by_item = {i: t or False for i, t in zip(php, tokens)}  # False: tried, read by line patterns
    return [scan_text(source, path, keep, model, tokens=by_item.get(i)) for i, (source, path) in enumerate(items)]


def scan_text(source, path, keep=None, model=None, tokens=None):
    """One file. A PHP file is tokenized here when tokens is None; False means scan_many tried and failed."""
    lang, source = language(path), normalize(source)
    result = {"file": path, "lang": lang, "reader": None, "skipped": None, "hits": []}
    if lang is None:
        result["skipped"] = "not Python, JavaScript, TypeScript or PHP"
        return result
    try:
        if lang == "py":
            result["reader"], raw = "ast", py_hits(source)
        elif lang == "js":
            result["reader"], raw = LINES, js_hits(source, jsx=not path.lower().endswith((".ts", ".mts", ".cts")))
        elif is_blade(path):
            result["reader"], raw = LINES, blade_hits(source)
        else:
            if tokens is None:
                tokens = (php_tokens([source]) or [None])[0]
            result["reader"] = TOKENIZER if tokens else LINES
            raw = php_token_hits(source, tokens) if tokens else php_line_hits(source)
    except SyntaxError as e:
        result["skipped"] = "syntax this Python %d.%d cannot parse (line %s)" % (
            sys.version_info[0], sys.version_info[1], e.lineno)
        return result
    keep = keep or {}
    seen = set()
    lines = source.split("\n")
    for rule, line, match in sorted(raw, key=lambda h: (h[1], h[0])):
        if (rule, line) in seen:
            continue
        seen.add((rule, line))
        category = RULES[rule][0]
        hit = {"line": line, "rule": rule, "category": category, "tier": tier_of(rule, lang),
               "match": match[:120], "context": lines[line - 1].strip()[:160] if 0 < line <= len(lines) else "",
               "reader": result["reader"], "kept": keep.get((rule, match[:120]))}
        if model:
            hit["tier"], learned = learn.apply(model, hit, lang)
            hit["kept"] = hit["kept"] or learned
        result["hits"].append(hit)
    return result


def judged_place(path, line):
    """`<repo id>:<path from the repo root>:<line>`, so the same file named relatively or absolutely
    is one place, and the same path in another project is another."""
    full, top = os.path.abspath(path), learn.repo_root(path)
    rel = (os.path.relpath(full, top) if top else full).replace("\\", "/")
    return "%s:%s:%s" % (learn.repo_id(path), rel, line)


def cmd_verdict(argv):
    """Turn an audit's judged hits into verdicts, once per file, line, rule and source line."""
    p = argparse.ArgumentParser(prog="codescan.py verdict")
    p.add_argument("--judged", required=True, metavar="FILE", help="TSV: label, file, line, rule")
    p.add_argument("--source", choices=("model", "human"), default="model")
    a = p.parse_args(argv)
    def key(rule, reason, lang, match, context):
        return rule, reason, learn.context_key(rule, lang, match, context)

    seen = learn.recorded(lambda r: key(r["rule"], r["reason"], r["lang"], r["match"], r["context"]))
    scans, rows, touched, skipped = {}, [], set(), 0
    with open(a.judged, encoding="utf-8") as f:
        for raw in f:
            parts = raw.rstrip("\n").split("\t")
            if raw.startswith("#") or len(parts) < 4 or parts[0] not in ("tell", "fp"):
                continue
            label, path, line, rule = parts[:4]
            if path not in scans:
                try:
                    with open(path, encoding="utf-8", errors="replace") as src:
                        scans[path] = scan_text(src.read(), path)
                except OSError as e:
                    scans[path] = None
                    print("%s: cannot read (%s), skipped" % (path, e.strerror or e), file=sys.stderr)
            if scans[path] is None:
                continue
            hit = next((h for h in scans[path]["hits"] if h["rule"] == rule and str(h["line"]) == line), None)
            if hit is None:
                print("no %s hit at %s:%s, skipped" % (rule, path, line), file=sys.stderr)
                continue
            lang = scans[path]["lang"]
            touched.add("%s/%s" % (rule, lang))
            reason = "judged:" + judged_place(path, line)
            k = key(rule, reason, lang, hit["match"], hit["context"])
            if k in seen:
                skipped += 1
                continue
            seen.add(k)
            rows.append({"lang": lang, "rule": rule, "category": hit["category"], "tier": hit["tier"],
                         "label": label, "reason": reason, "source": a.source, "match": hit["match"],
                         "context": hit["context"]})
    learn.record(rows)
    counts = {}
    for r in rows:
        counts[r["label"]] = counts.get(r["label"], 0) + 1
    print("recorded %d verdicts (%s), %d already recorded, in %s" % (
        len(rows), ", ".join("%s %d" % kv for kv in sorted(counts.items())) or "none", skipped, learn.paths()[0]))
    model = learn.rebuild()
    for line in learn.progress(model, sorted(touched), "codescan.py audit"):
        print("  " + line)
    return 0


def load_keep(path):
    keep = {}
    if path:
        with open(path, encoding="utf-8") as f:
            for line in f:
                parts = line.rstrip("\n").split("\t")
                if len(parts) >= 3 and not line.startswith("#"):
                    keep[(parts[0], parts[1])] = parts[2]
    return keep


SOURCE = PY + JS + PHP
SKIP_DIRS = {"node_modules", "__pycache__", "venv", "dist", "build", "vendor"}


def expand(paths):
    """Files as given; a directory becomes its source files, skipping hidden, vendored and built folders."""
    for path in paths:
        if not os.path.isdir(path):
            yield path
            continue
        for folder, dirs, names in os.walk(path):
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS)
            for name in sorted(names):
                if name.endswith(SOURCE):
                    yield os.path.join(folder, name)


def open_hits(result):
    return [h for h in result["hits"] if not h["kept"] and h["tier"] in ("S", "M")]


def main():
    learn.configure("code")
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    if sys.argv[1:2] == ["verdict"]:
        return cmd_verdict(sys.argv[2:])
    if sys.argv[1:2] and sys.argv[1] in learn.COMMANDS:
        return learn.COMMANDS[sys.argv[1]](sys.argv[2:], "codescan.py")
    if sys.argv[1:2] == ["rules"]:
        print("| rule | category | tier | languages |\n|---|---|---|---|")
        for rule, (cat, tier, langs) in RULES.items():
            print("| %s | %s | %s | %s |" % (rule, cat, "/".join(tier_of(rule, l) for l in langs.split()), langs))
        return 0
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="+")
    p.add_argument("--json", action="store_true")
    p.add_argument("--keep")
    p.add_argument("--no-learn", action="store_true", help="ignore the learned model (tiers, suppressions)")
    a = p.parse_args()
    if a.keep and not os.path.isfile(a.keep):
        p.error("keep file not found: %s" % a.keep)
    keep = load_keep(a.keep)
    model = learn.model_for(a.no_learn)
    items, failed = [], False
    for path in expand(a.files):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                items.append((f.read(), path))
        except OSError as e:
            reason = "no such file" if isinstance(e, FileNotFoundError) else "cannot be read (%s)" % (e.strerror or e)
            print("codescan.py: %s: %s" % (path, reason), file=sys.stderr, flush=True)
            failed = True
    results = scan_many(items, keep, model)
    if a.json:
        print(json.dumps(results, ensure_ascii=False, indent=1))
    else:
        for r in results:
            if r["skipped"]:
                print("%s: skipped, %s" % (r["file"], r["skipped"]))
            for h in r["hits"]:
                print("%s:%d  %s %-20s %s  (%s)%s" % (r["file"], h["line"], h["tier"], h["rule"], h["match"],
                                                     h["reader"], "  [kept: %s]" % h["kept"] if h["kept"] else ""))
    return 2 if failed else 1 if any(open_hits(r) for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
