"""Version ordering shared by the ecosystems: numeric release parts compared as numbers, a pre-release
(`1.2.0-beta.1`, `1.2.0rc1`) before its release. Loose on purpose: PEP 440 and Composer versions sort
correctly for the comparisons deps-review makes (is A older than B, which part moved). npm's pre-release
labels follow SemVer 2.0.0 precedence instead: pass the flavor "npm" (the npm module's CONSTRAINTS).
Stdlib only."""
import re

_RELEASE = re.compile(r"^[vV=]?(?:(\d+)!)?(\d+(?:\.\d+)*)(.*)$")  # a PEP 440 epoch (`1!2.0`) first
_POST = re.compile(r"(post|rev|patch|pl|p|r)(?![a-z])")  # PEP 440 post-releases, Composer's patch releases
_LABEL = {"a": "alpha", "b": "beta", "c": "rc", "pre": "rc", "preview": "rc"}  # PEP 440's spellings


def key(version, flavor=None):
    """A sort key (epoch, release, rank, label); an unparseable version sorts first. Release parts past the
    third that are zero do not count (Composer's `2.0.0.0` is 2.0.0); labels compare without case, PEP 440's
    short forms as their long ones, and `dev` before any other. With flavor "npm" every label is a
    pre-release compared by SemVer 2.0.0 precedence (semver.org, item 11): dot-separated identifiers,
    numeric ones as numbers and below the others, the others in ASCII order, a shorter set first."""
    match = _RELEASE.match((version or "").strip())
    if not match:
        return (-1, (0, 0, 0), 0, ())
    release = tuple(int(p) for p in match.group(2).split("."))
    while len(release) > 3 and not release[-1]:
        release = release[:-1]
    release += (0,) * (3 - len(release))
    rest = match.group(3).split("+", 1)[0].lstrip("-.")
    if flavor == "npm":
        tag = tuple((0, int(p)) if p.isdigit() else (1, p) for p in rest.split(".")) if rest else ()
        return (int(match.group(1) or 0), release, 0 if rest else 1, tag)
    rest = rest.lower()
    tag = tuple((0, int(p)) if p.isdigit() else (1, 0 if p == "dev" else 1, _LABEL.get(p, p))
                for p in re.findall(r"\d+|[a-z]+", rest))
    if _POST.match(rest):
        return (int(match.group(1) or 0), release, 2, tag)  # `2.0.post1`, `1.2.3-p1` come after their release
    return (int(match.group(1) or 0), release, 0 if rest else 1, tag)


def older(a, b, flavor=None):
    return key(a, flavor) < key(b, flavor)


def update(installed, latest):
    """`major`, `minor` or `patch`: the biggest part that moves from installed to latest. Below 1.0.0 a
    minor move counts as major, as semver's caret ranges treat 0.x."""
    (epoch_a, a), (epoch_b, b) = key(installed)[:2], key(latest)[:2]
    if epoch_a != epoch_b or a[0] != b[0] or (a[0] == 0 and a[1] != b[1]):
        return "major"
    return "minor" if a[1] != b[1] else "patch"


# -- constraints ------------------------------------------------------------------------------------------
# A declared constraint as each ecosystem writes it, read into alternatives (`||`, Composer's `|`) of terms
# that must all hold (npm and Composer separate them with spaces, PEP 440 and Composer with commas). Flavors:
#   npm       semver ranges: ^ ~ >= <= > < =, x and * wildcards, `1.2` meaning 1.2.x, `a - b` ranges
#   composer  the same operators, except that ~1.2 allows 1.x from 1.2 on; `1.2.*` wildcards, `@dev` flags
#   pep440    PEP 440 specifiers (~= == != >= <= > < ===, `==1.2.*`), and Poetry's ^ and ~ for pyproject
# A constraint none of these reads (a URL, a path, a tag name) is None: nothing satisfies it as far as the
# caller can tell, and the caller says "unknown".

_OPERATOR = re.compile(r"^(===|~=|==|!=|>=|<=|\^|~|>|<|=)?\s*v?(.*)$")
_PARTIAL = re.compile(r"^(\d+|[xX*])(?:\.(\d+|[xX*]))?(?:\.(\d+|[xX*]))?(?:\.(\d+|[xX*]))?([-+.]?[0-9A-Za-z][0-9A-Za-z.+-]*)?$")


def _partial(text):
    """(numbers given, wildcard seen, pre-release suffix) of `1.2`, `1.2.x`, `1.2.*`, `1.2.3-beta.1`;
    None when text is not a version."""
    match = _PARTIAL.match(text)
    if not match:
        return None
    numbers, wild = [], False
    for part in match.groups()[:4]:
        if part is None:
            break
        if part in ("x", "X", "*"):
            wild = True
            break
        numbers.append(int(part))
    suffix = match.group(5) or ""
    if wild and suffix:
        return None
    return numbers, wild, suffix


def _bound(numbers, suffix="", flavor=None):
    return key(".".join(str(n) for n in (numbers or [0])) + (("-" + suffix.lstrip("-.")) if suffix else ""), flavor)


def _bump(numbers, index, flavor=None):
    """The lowest version above every version that starts with numbers[:index + 1]."""
    return key(".".join(str(n) for n in numbers[:index] + [numbers[index] + 1]) + "-0", flavor)


def _term(text, flavor):
    """One term as [(comparison, bound key)], every one of which must hold; None when unreadable."""
    text = re.sub(r"@(dev|alpha|beta|rc|RC|stable)$", "", text.strip())
    if text in ("", "*", "x", "X") or (flavor == "npm" and text == "latest"):
        return []
    match = _OPERATOR.match(text)
    op, rest = match.group(1) or "", match.group(2).strip()
    if op == "===":
        return [("===", rest)]
    parsed = _partial(rest)
    if parsed is None:
        return None
    numbers, wild, suffix = parsed
    if not numbers:  # `*`, `x`, `>=*`
        return [] if op in ("", "=", "==", ">=", "^", "~") else None
    loose = wild or (flavor == "npm" and len(numbers) < 3)  # npm reads `1.2` as 1.2.x
    low = _bound(numbers, suffix, flavor)
    if op in ("", "=", "=="):
        return [(">=", low), ("<", _bump(numbers, len(numbers) - 1, flavor))] if loose else [("==", low)]
    if op == "!=":
        return [("not-in", (low, _bump(numbers, len(numbers) - 1, flavor)))] if loose else [("!=", low)]
    if op == "^":
        first = next((i for i, n in enumerate(numbers) if n), len(numbers) - 1)
        return [(">=", low), ("<", _bump(numbers, first, flavor))]
    if op == "~" and flavor != "composer":  # npm and Poetry: ~1.2.3 and ~1.2 stay in 1.2, ~1 in 1
        return [(">=", low), ("<", _bump(numbers, min(1, len(numbers) - 1), flavor))]
    if op in ("~", "~="):  # Composer's ~ and PEP 440's ~=: the last number given may move
        if op == "~=" and len(numbers) < 2:
            return None
        return [(">=", low), ("<", _bump(numbers, max(0, len(numbers) - 2), flavor))]
    if op == ">":
        return [(">=", _bump(numbers, len(numbers) - 1, flavor))] if loose else [(">", low)]
    if op == "<=":
        return [("<", _bump(numbers, len(numbers) - 1, flavor))] if loose else [("<=", low)]
    if op == "<":  # `<2` leaves out 2.0.0's pre-releases too (semver, PEP 440)
        return [("<", low if suffix else _bound(numbers, "0", flavor))]
    if op == ">=":
        return [(">=", low)]
    return None


def constraint(text, flavor):
    """text read as alternatives of terms, or None when it is not a version constraint."""
    if not isinstance(text, str) or len(text) > 500:
        return None
    if flavor == "pep440":  # an old-style `(>=2.0)`
        text = text.replace("(", " ").replace(")", " ")
    alternatives = []
    for alternative in re.split(r"\s*\|\|?\s*", text.strip()):
        alternative = re.sub(r"(===|~=|==|!=|>=|<=|\^|~|>|<|=)\s+", r"\1", alternative)  # `>= 1.2` is one term
        hyphen = re.fullmatch(r"(\S+)\s+-\s+(\S+)", alternative)
        if hyphen and flavor in ("npm", "composer"):
            low, high = _term(">=" + hyphen.group(1), flavor), _partial(hyphen.group(2))
            if low is None or high is None or high[1] or not high[0]:
                return None
            numbers = high[0]
            full = len(numbers) >= 3  # a partial upper bound is a wildcard: `1.0 - 2.0` means <2.1 (npm, Composer)
            alternatives.append(low + [("<=", _bound(numbers, high[2], flavor)) if full else ("<", _bump(numbers, len(numbers) - 1, flavor))])
            continue
        terms = []
        for word in (w for w in re.split(r"[\s,]+", alternative) if w):
            term = _term(word, flavor)
            if term is None:
                return None
            terms += term
        alternatives.append(terms)
    return alternatives or None


def _holds(version, comparison, bound, flavor=None):
    if comparison == "===":
        return version.strip() == bound
    have = key(version, flavor)
    if comparison == "not-in":
        return not (bound[0] <= have < bound[1])
    return {">=": have >= bound, "<=": have <= bound, ">": have > bound, "<": have < bound,
            "==": have == bound, "!=": have != bound}[comparison]


def satisfies(version, text, flavor):
    """Whether version meets the constraint text, read the way flavor writes it; None when the
    constraint cannot be read."""
    parsed = constraint(text, flavor)
    if parsed is None:
        return None
    return any(all(_holds(version, c, b, flavor) for c, b in terms) for terms in parsed)


_BRANCH = re.compile(r"dev-\S|[vV]?\d+(\.\d+)*\.x-dev(\s|$)", re.I)


def branch(version):
    """Whether version names a branch instead of a release: Composer's `dev-main` and its numbered branches
    (`2.x-dev`), with or without the commit composer prints after them. A branch has no version to compare,
    so it is never outdated and never upgraded."""
    return isinstance(version, str) and bool(_BRANCH.match(version.strip()))


def prerelease(version, flavor=None):
    """Whether version is a pre-release or a development build (`2.0.0-beta.1`, `2.0rc1`, `dev-main`).
    With flavor "npm" every label is one, `1.2.3-p1` included (SemVer)."""
    release = re.sub(r"^[vV=]", "", (version or "").strip()).split("+", 1)[0]
    if not _RELEASE.match(release):
        return True
    rest = _RELEASE.match(release).group(3).lstrip("-.").lower()
    return bool(rest) and (flavor == "npm" or not re.match(r"(post|rev|r)\d*$|p(atch|l)?\d*$", rest))


def wanted(published, text, flavor):
    """The highest version in published that meets the constraint text, leaving out pre-releases unless
    the constraint names one; None when the constraint cannot be read or nothing meets it."""
    parsed = constraint(text, flavor)
    if parsed is None:
        return None
    allow_pre = bool(re.search(r"\d[-.]?(alpha|beta|rc|a|b|pre|dev)", text or "", re.I))
    fits = [v for v in published if isinstance(v, str) and (allow_pre or not prerelease(v, flavor))
            and any(all(_holds(v, c, b, flavor) for c, b in terms) for terms in parsed)]
    return max(fits, key=lambda v: key(v, flavor), default=None)


def resolve_wanted(text, flavor, latest, published):
    """wanted for an outdated entry whose package manager named none: latest when it meets the
    constraint, else the highest published version that does, asking published() (a zero-argument call
    to the registry, returning a list of versions or None) only then. None when neither tells."""
    if constraint(text, flavor) is None:
        return None
    if latest and not prerelease(latest, flavor) and satisfies(latest, text, flavor):
        return latest
    found = published()
    return wanted(found, text, flavor) if found else None
