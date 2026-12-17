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
  codescan.py learn | audit [--fraction F] | label FILE | export [--out FILE]
      Rebuild the learned model and print each rule's precision; sample the model's fp verdicts
      for a human to confirm; record that confirmed file; write per-rule counts (no code) to
      attach to an issue. The model lives in SUPAH_CODE_HOME (default: the user config folder,
      supah-skills/code); --no-learn ignores it in a scan (ADR 0018).

Python is read with ast and tokenize, so comments, strings and structure are exact; a file
whose syntax this interpreter cannot parse is reported as skipped. JavaScript and TypeScript
are read line by line with regular expressions, so their rules are narrower. PHP is read by
PHP's own tokenizer when a php binary is on PATH (one call per scan), else line by line like
JavaScript; Blade templates (.blade.php) get the comment rules only. Every hit and file names its
reader: ast, tokenizer or line-patterns (ADR 0022).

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
    "emoji-output": ("residue", "M", "py js php"),
    "catch-rethrow": ("defensive-check", "M", "py js"),
    "swallowed-exception": ("defensive-check", "M", "py js"),
    "annotated-isinstance": ("defensive-check", "M", "py"),
    "forwarding-wrapper": ("wrapper", "M", "py js"),
    "bool-return": ("verbose-logic", "W", "py js"),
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
    lines = source.splitlines()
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
        nxt = ""
        if own_line:
            for later in lines[row:]:
                if later.strip() and not later.strip().startswith("#"):
                    nxt = later.strip()
                    break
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


def unused_params(fn):
    """Named parameters the body never reads; *args, **kwargs, self, cls and _names are left out, and so
    are test functions (pytest passes fixtures by name) and bodies that read locals() or vars()."""
    if fn.name.startswith("test"):
        return []
    a = fn.args
    params = [p.arg for p in a.posonlyargs + a.args + a.kwonlyargs if p.arg not in ("self", "cls")
              and not p.arg.startswith("_")]
    read = {n.id for s in fn.body for n in ast.walk(s) if isinstance(n, ast.Name)}
    if read & {"locals", "vars"}:
        return []
    return [p for p in params if p not in read]


def py_hits(source):
    with warnings.catch_warnings():  # invalid escapes in the scanned code are not our report
        warnings.simplefilter("ignore")
        tree = ast.parse(source)
    lines = source.splitlines()
    hits = py_comments(source)
    owner = {id(f): c for c in ast.walk(tree) if isinstance(c, ast.ClassDef) for f in c.body}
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
            if forwards(node):
                hits.append(("forwarding-wrapper", node.lineno, "def %s" % node.name))
            if free_signature(node, owner.get(id(node))):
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
JS_FORWARD = re.compile(r"(?:export\s+)?(?:async\s+)?function\s+(\w+)\s*\(([^)]*)\)\s*(?::\s*[^{]+)?\{\s*"
                        r"return\s+(?:await\s+)?([\w.]+)\s*\(([^)]*)\)\s*;?\s*\}")


JS_ASYNC = re.compile(r"\basync\s+(?:function\b\s*(?P<gen>\*)?\s*(?P<fn>[\w$]*)\s*\(|(?P<mgen>\*)?\s*"
                      r"(?P<method>[\w$]+)\s*\(|(?P<arrow>\()|(?P<single>[\w$]+)\s*=>)")
JS_FUNCTION = re.compile(r"\bfunction\b\s*\*?\s*([\w$]+)\s*\(")
JS_SUBCLASS = re.compile(r"\bclass\b[^{;]*\b(?:extends|implements)\b[^{]*\{")
JS_BOOL_RETURN = re.compile(r"\s*(?P<b1>\{\s*)?return\s+(?P<v1>true|false)\s*;?\s*(?(b1)\})\s*else\s*"
                            r"(?P<b2>\{\s*)?return\s+(?P<v2>true|false)\s*(?:;\s*(?(b2)\})|(?(b2)\}|(?=\n)))")


def js_code(source):
    """The source with comments and the text of strings blanked, newlines kept, so patterns see code
    only. The expressions in a template literal's ${...} stay code. A quote ends at the line's end, so a
    regex literal holding one blanks no more than the rest of its line."""
    out, i, n, depth, templates = list(source), 0, len(source), 0, []

    def blank(a, b):
        for k in range(a, min(b, n)):
            if out[k] != "\n":
                out[k] = " "

    while i < n:
        c = source[i]
        if source.startswith("//", i):
            j = source.find("\n", i)
            j = n if j < 0 else j
        elif source.startswith("/*", i):
            j = source.find("*/", i + 2)
            j = n if j < 0 else j + 2
        elif c in "'\"":
            j = i + 1
            while j < n and source[j] not in (c, "\n"):
                j += 2 if source[j] == "\\" else 1
            blank(i + 1, j)
            i = j + 1
            continue
        elif c == "`" or c == "}" and templates and templates[-1] == depth:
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
        else:
            depth += {"{": 1, "}": -1}.get(c, 0)
            i += 1
            continue
        blank(i, j)
        i = j
    return "".join(out)


def closing(code, at):
    """The index of the bracket closing the one at code[at], or None."""
    pairs = {"(": ")", "{": "}", "[": "]"}
    stack = []
    for i in range(at, len(code)):
        c = code[i]
        if c in pairs:
            stack.append(pairs[c])
        elif c in ")}]":
            if not stack or stack.pop() != c:
                return None
            if not stack:
                return i
    return None


def js_body(code, i, arrow):
    """The index of the { that opens a body after a parameter list closed at i, past a type annotation;
    None for a declaration with no body or an arrow with an expression body."""
    angle = 0
    while i < len(code):
        if code.startswith("=>", i):
            if not arrow or angle > 0:
                return None
            j = i + 2
            while j < len(code) and code[j].isspace():
                j += 1
            return j if code[j:j + 1] == "{" else None
        c = code[i]
        angle += {"<": 1, ">": -1}.get(c, 0)
        if angle <= 0:
            if c == "{":
                return None if arrow else i
            if c in ";)}=,":
                return None
        i += 1
    return None


def js_split(params):
    """Parameters split at top-level commas, so a generic type's comma stays inside its parameter."""
    parts, depth, start = [], 0, 0
    for i, c in enumerate(params):
        depth += {"(": 1, "[": 1, "{": 1, "<": 1, ")": -1, "]": -1, "}": -1, ">": -1}.get(c, 0)
        if c == "," and depth == 0:
            parts.append(params[start:i])
            start = i + 1
    return parts + [params[start:]]


def js_line(code, at):
    return code.count("\n", 0, at) + 1


def js_async_hits(code):
    """async functions, arrows and methods whose braced body never awaits; generators, empty bodies and
    methods of a class that extends or implements another (an override keeps its async) are left out."""
    subclass = []
    for m in JS_SUBCLASS.finditer(code):
        end = closing(code, m.end() - 1)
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
            close = closing(code, m.end() - 1)
            if close is None:
                continue
            start = close + 1
        body = js_body(code, start, arrow=not (m.group("fn") is not None or m.group("method")))
        end = closing(code, body) if body is not None else None
        if end is None or not code[body + 1:end].strip() or re.search(r"\bawait\b", code[body:end]):
            continue
        name = m.group("fn") or m.group("method")
        if not name:
            before = re.search(r"([\w$]+)\s*[:=]\s*$", code[:m.start()].rsplit("\n", 1)[-1])
            name = before.group(1) if before else "arrow"
        hits.append(("async-without-await", js_line(code, m.start()), "async %s" % name))
    return hits


def js_unused_hits(code):
    """Named function declarations only (arrows and anonymous functions are mostly callbacks, methods may
    be overrides); only the parameters after the last one read, since earlier ones hold a position."""
    hits = []
    for m in JS_FUNCTION.finditer(code):
        close = closing(code, m.end() - 1)
        body = js_body(code, close + 1, arrow=False) if close is not None else None
        end = closing(code, body) if body is not None else None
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
        unused = []
        for k in range(len(names) - 1, -1, -1):
            if used[k]:
                break
            unused.insert(0, names[k])
        if unused:
            hits.append(("unused-parameter", js_line(code, m.start()),
                         "%s: unused %s" % (m.group(1), ", ".join(unused))))
    return hits


def js_bool_return_hits(code, source):
    hits = []
    for m in re.finditer(r"\bif\s*\(", code):
        close = closing(code, m.end() - 1)
        tail = JS_BOOL_RETURN.match(code, close + 1) if close is not None else None
        if tail and tail.group("v1") != tail.group("v2"):
            hits.append(("bool-return", js_line(code, m.start()),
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


def js_hits(source):
    lines = source.splitlines()
    hits = []
    for i, raw in enumerate(lines, 1):
        s = raw.strip()
        if s.startswith("//"):
            nxt = next((l.strip() for l in lines[i:] if l.strip() and not l.strip().startswith("//")), "")
            hits += comment_hits(s[2:].strip(), i, nxt)
        elif "//" in s and PLACEHOLDER.search(s.split("//", 1)[1]):
            hits.append(("placeholder", i, s))
        if OUTPUT_CALL.search(s) and EMOJI.search(s):
            hits.append(("emoji-output", i, s))
    flat = source
    for pattern, rule in ((JS_CATCH_RETHROW, "catch-rethrow"), (JS_EMPTY_CATCH, "swallowed-exception")):
        for m in pattern.finditer(flat):
            hits.append((rule, flat.count("\n", 0, m.start()) + 1, re.sub(r"\s+", " ", m.group(0))))
    for m in JS_FORWARD.finditer(flat):
        params, args = js_params(m.group(2)), js_params(m.group(4))
        if params and params == args:
            hits.append(("forwarding-wrapper", flat.count("\n", 0, m.start()) + 1, "function %s" % m.group(1)))
    code = js_code(source)
    return hits + js_async_hits(code) + js_unused_hits(code) + js_bool_return_hits(code, source)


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
PHP_OUTPUT = re.compile(r"^\s*(echo|print|exit|die)\b|\b(%s)\s*\(" % "|".join(sorted(PHP_OUTPUT_NAMES)), re.I)
PHP_BLANK = ("T_WHITESPACE", "T_COMMENT", "T_DOC_COMMENT")
PHP_STRINGS = {"T_CONSTANT_ENCAPSED_STRING", "T_ENCAPSED_AND_WHITESPACE"}
PHP_STATEMENT_START = {";", "{", "}", "T_OPEN_TAG", "T_OPEN_TAG_WITH_ECHO", "T_CLOSE_TAG"}
HEREDOC = re.compile(r"<<<\s*['\"]?(\w+)['\"]?\s*$")
BLADE_COMMENT = re.compile(r"\{\{--(.*?)--\}\}")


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


PHP_PROMOTED = {"T_PUBLIC", "T_PROTECTED", "T_PRIVATE", "T_READONLY", "T_PUBLIC_SET", "T_PROTECTED_SET",
                "T_PRIVATE_SET"}
PHP_READS_ALL = {"compact", "func_get_args", "func_get_arg", "get_defined_vars", "extract"}


def php_unused_hits(tokens):
    """Named functions and methods whose trailing parameters the body never reads. Left out: closures and
    arrow functions (callbacks), methods of a class that extends or implements another and of traits
    (overrides, interfaces), magic methods, bodies that are empty or only throw, promoted constructor
    parameters, variadics, and bodies that read variables by name ($$x, compact, func_get_args)."""
    sig = [t for t in tokens if t[0] not in PHP_BLANK]
    kinds = [t[0] for t in sig]

    def close(at):
        depth = 0
        for k in range(at, len(sig)):
            depth += {"(": 1, "{": 1, "T_CURLY_OPEN": 1, "T_DOLLAR_OPEN_CURLY_BRACES": 1, ")": -1, "}": -1}.get(kinds[k], 0)
            if depth == 0:
                return k
        return None

    fixed = []  # (start, end) of class bodies whose methods another type may fix
    for k, kind in enumerate(kinds):
        if kind in ("T_CLASS", "T_TRAIT", "T_ENUM") and (k == 0 or kinds[k - 1] not in ("T_DOUBLE_COLON",
                                                                                     "T_PAAMAYIM_NEKUDOTAYIM")):
            open_at = next((j for j in range(k, len(sig)) if kinds[j] in ("{", ";")), None)
            if open_at is None or kinds[open_at] != "{":
                continue
            if kind == "T_TRAIT" or {"T_EXTENDS", "T_IMPLEMENTS"} & set(kinds[k:open_at]):
                fixed.append((open_at, close(open_at) or len(sig)))
    hits = []
    for k, kind in enumerate(kinds):
        if kind != "T_FUNCTION":
            continue
        j = k + 1
        while j < len(sig) and kinds[j] in ("&", "T_AMPERSAND_NOT_FOLLOWED_BY_VAR_OR_VARARG",
                                            "T_AMPERSAND_FOLLOWED_BY_VAR_OR_VARARG"):
            j += 1
        if j + 1 >= len(sig) or kinds[j] == "(" or kinds[j + 1] != "(":
            continue  # a closure, or not a declaration
        name = sig[j][1]
        if name.startswith("__") or any(a < k < b for a, b in fixed):
            continue
        end = close(j + 1)
        body = next((b for b in range(end or len(sig), len(sig)) if kinds[b] in ("{", ";")), None) if end else None
        if body is None or kinds[body] != "{":
            continue  # abstract or interface method
        body_end = close(body) or len(sig)
        inner = sig[body + 1:body_end]
        if not inner or inner[0][0] == "T_THROW" and sum(t[0] == ";" for t in inner) == 1:
            continue
        if any(t[0] == "$" or t[0] in ("T_STRING", "T_NAME_FULLY_QUALIFIED")
               and t[1].lower().lstrip("\\") in PHP_READS_ALL for t in inner):
            continue
        params, depth, start = [], 0, j + 2
        for p in range(j + 1, end + 1):
            depth += {"(": 1, ")": -1, "[": 1, "]": -1}.get(kinds[p], 0)
            if kinds[p] == "T_VARIABLE" and depth == 1:
                before = set(kinds[start:p])
                params.append(None if before & (PHP_PROMOTED | {"T_ELLIPSIS"}) else sig[p][1])
            if kinds[p] == "," and depth == 1:
                start = p + 1
        read = {t[1] for t in inner if t[0] == "T_VARIABLE"}
        unused = []
        for p in reversed(params):
            if p is None or p in read:
                break
            unused.insert(0, p)
        if unused:
            hits.append(("unused-parameter", sig[k][2], "%s: unused %s" % (name, ", ".join(unused))))
    return hits


def php_token_hits(source, tokens):
    lines = source.splitlines()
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
    return hits + php_unused_hits(tokens)


def php_line_hits(source):
    """Line patterns: own-line // and # comments, placeholders in any comment, output with an emoji;
    heredoc bodies and #[attributes] are skipped."""
    lines = source.splitlines()
    hits, block, heredoc = [], False, None

    def is_comment(s):
        return s.startswith(("//", "/*", "*")) or s.startswith("#") and not s.startswith("#[")

    for i, raw in enumerate(lines, 1):
        s = raw.strip()
        if heredoc:
            if re.match(r"%s\b" % re.escape(heredoc), s):
                heredoc = None
            continue
        if block or s.startswith("/*"):
            block = "*/" not in s
            single = s.startswith("/*") and not block and not s.startswith("/**")
            if single and s.endswith("*/"):
                nxt = next((l.strip() for l in lines[i:] if l.strip() and not is_comment(l.strip())), "")
                hits += comment_hits(php_comment_text(s), i, nxt)
            elif PLACEHOLDER.search(s):
                hits.append(("placeholder", i, php_comment_text(s)))
            continue
        if s.startswith("//") or s.startswith("#") and not s.startswith("#["):
            nxt = next((l.strip() for l in lines[i:] if l.strip() and not is_comment(l.strip())), "")
            hits += comment_hits(php_comment_text(s), i, nxt)
            continue
        m = HEREDOC.search(s)
        if m:
            heredoc = m.group(1)
        trailing = re.split(r"//|#(?!\[)", s, maxsplit=1)
        if len(trailing) == 2 and PLACEHOLDER.search(trailing[1]):
            hits.append(("placeholder", i, trailing[1].strip()))
        if PHP_OUTPUT.search(s) and EMOJI.search(s):
            hits.append(("emoji-output", i, s))
    return hits


def blade_hits(source):
    """Blade templates: {{-- comments --}} only, judged like a code comment above the next line."""
    lines = source.splitlines()
    hits, open_at = [], None
    for i, raw in enumerate(lines, 1):
        s = raw.strip()
        if open_at is not None:
            if PLACEHOLDER.search(s):
                hits.append(("placeholder", i, s.replace("--}}", "").strip()))
            if "--}}" in s:
                open_at = None
            continue
        for m in BLADE_COMMENT.finditer(s):
            own = s.startswith("{{--") and s.endswith("--}}") and m.end() == len(s)
            nxt = next((l.strip() for l in lines[i:] if l.strip() and not l.strip().startswith("{{--")), "")
            text = m.group(1).strip()
            if own:
                hits += comment_hits(text, i, nxt)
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


def scan_many(items, keep=None, model=None):
    """Scan (source, path) pairs; every PHP file outside Blade is tokenized by one php call."""
    php = [i for i, (_, path) in enumerate(items) if language(path) == "php" and not is_blade(path)]
    tokens = (php_tokens([items[i][0] for i in php]) if php else None) or [None] * len(php)
    by_item = {i: t or False for i, t in zip(php, tokens)}  # False: tried, read by line patterns
    return [scan_text(source, path, keep, model, tokens=by_item.get(i)) for i, (source, path) in enumerate(items)]


def scan_text(source, path, keep=None, model=None, tokens=None):
    """One file. A PHP file is tokenized here when tokens is None; False means scan_many tried and failed."""
    lang = language(path)
    result = {"file": path, "lang": lang, "reader": None, "skipped": None, "hits": []}
    if lang is None:
        result["skipped"] = "not Python, JavaScript, TypeScript or PHP"
        return result
    try:
        if lang == "py":
            result["reader"], raw = "ast", py_hits(source)
        elif lang == "js":
            result["reader"], raw = LINES, js_hits(source)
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
    lines = source.splitlines()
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
