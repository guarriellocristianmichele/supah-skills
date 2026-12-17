"""Version ordering shared by the ecosystems: numeric release parts compared as numbers, a pre-release
(`1.2.0-beta.1`, `1.2.0rc1`) before its release. Loose on purpose: npm semver, PEP 440 and Composer
versions all sort correctly for the comparisons deps-review makes (is A older than B, which part moved).
Stdlib only."""
import re

_RELEASE = re.compile(r"^[vV=]?(\d+(?:\.\d+)*)(.*)$")


def key(version):
    """A sort key; an unparseable version sorts first."""
    match = _RELEASE.match((version or "").strip())
    if not match:
        return ((-1,), 0, ())
    release = tuple(int(p) for p in match.group(1).split("."))
    release += (0,) * (3 - len(release))
    rest = match.group(2).split("+", 1)[0].lstrip("-.")
    tag = tuple((0, int(p)) if p.isdigit() else (1, p) for p in re.findall(r"\d+|[A-Za-z]+", rest))
    if rest.lower().startswith(("post", "rev", "r")) and not rest.lower().startswith("rc"):
        return (release, 2, tag)  # a PEP 440 post-release (`2.0.post1`) comes after its release
    return (release, 0 if rest else 1, tag)


def older(a, b):
    return key(a) < key(b)


def update(installed, latest):
    """`major`, `minor` or `patch`: the biggest part that moves from installed to latest. Below 1.0.0 a
    minor move counts as major, as semver's caret ranges treat 0.x."""
    a, b = key(installed)[0], key(latest)[0]
    if a[0] != b[0] or (a[0] == 0 and a[1] != b[1]):
        return "major"
    return "minor" if a[1] != b[1] else "patch"
