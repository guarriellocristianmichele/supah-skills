"""Python projects: pyproject.toml (PEP 621, PEP 735 dependency groups, uv, Poetry), requirements files,
uv.lock and poetry.lock. pip comes first: `pip list --outdated` reads the project's virtual environment from
disk (`--path`), and `pip-audit`, when installed, checks the public pinned versions with no resolution.
PyPI fills in latest versions and repository links, OSV the advisories pip-audit missed, or all of them
when it is not installed.

Never runs the project's own interpreter: pip and pip-audit come from PATH outside the repository, and the
virtual environment is only read. Private packages stay home: the project's own name, path, editable, VCS
and URL requirements, packages pinned to or locked from an index other than PyPI, every package when a
default index other than PyPI is configured (requirements files, pyproject.toml, uv.toml, pip.conf or
pip.ini, PIP_* and UV_* variables) or a configuration file cannot be read, and every package no lockfile
locks from PyPI when an extra index is configured. Stdlib only."""
import glob
import json
import os
import re

import minitoml
import osv
import versions
from ecosystems import report as empty_report
from ecosystems._common import Unreadable, config_lines, json_doc, read_lines, rel
from ledger import FOLDER

NAME = "python"
MANIFESTS = ("pyproject.toml", "requirements.txt", "requirements-dev.txt", "dev-requirements.txt",
             "requirements-test.txt", "requirements.in")
COMMANDS = ("pip list --outdated --format=json", "pip-audit -f json (when installed)")
HOSTS = ("pypi.org",)
LOCKFILES = {"uv.lock": re.compile(r'^name\s*=\s*"([^"]+)"'),  # with the line that opens one package's entry
             "poetry.lock": re.compile(r'^name\s*=\s*"([^"]+)"')}
PURL = "pypi"  # package URL type: frameworks are matched against endoflife.date's pkg:pypi/ identifiers
CONSTRAINTS = "pep440"  # how versions.py reads the constraints this ecosystem declares


def purl(name):
    """The package URL of name, normalised as PEP 503 names are."""
    return "pkg:pypi/" + re.sub(r"[-_.]+", "-", name).lower()
PYPI = "https://pypi.org/pypi"
PUBLIC = ("https://pypi.org/simple", "https://pypi.python.org/simple", "https://files.pythonhosted.org",
          "https://pypi.org/pypi")
VCS = ("git+", "hg+", "svn+", "bzr+", "git://", "git@", "ssh://")
VENVS = (".venv", "venv", "env")
DEV_WORDS = ("dev", "test", "lint", "doc", "typing")
REPO_KEYS = ("source", "source code", "repository", "code", "github", "gitlab", "homepage", "home")
NAME_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?")  # PEP 508
VERSION_RE = re.compile(r"(?:\d+!)?\d+(?:\.\d+)*(?:(?:a|b|rc)\d+)?(?:\.post\d+)?(?:\.dev\d+)?"
                        r"(?:\+[a-z0-9]+(?:\.[a-z0-9]+)*)?")  # PEP 440, normalized
# a dependency line: Poetry's `name = "spec"` or `name = { version = "spec", ... }`, else a PEP 508 string
# (requirements files, PEP 621 lists) with optional extras, marker and comment
POETRY_PIN = re.compile(r'\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*=\s*(?:\{[^}"]*?\bversion\s*=\s*)?"([^"]*)"[^#]*?(?:#.*)?')
PEP508_PIN = re.compile(r'\s*("?)([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]"]*\])?\s*([^";#\s][^";#]*?)\s*(?:;[^"#]*)?\1\s*,?\s*(?:#.*)?')


def upgrade_argv(manager, name, version):
    """The command that moves name to version, as an argument list, or None when either is not a plain PEP 508
    name and PEP 440 version: both come from files and answers the review does not control."""
    if not (isinstance(name, str) and NAME_RE.fullmatch(name) and isinstance(version, str) and VERSION_RE.fullmatch(version)):
        return None
    if manager == "uv":
        return ["uv", "lock", "--upgrade-package", "%s==%s" % (name, version)]
    if manager == "poetry":
        return ["poetry", "add", "%s>=%s" % (name, version)]
    return ["pip", "install", "%s==%s" % (name, version)]


def dependency_line(line):
    """(name, start, end) of a pyproject.toml or requirements line declaring one dependency, line[start:end]
    its version specifier, or None."""
    match = POETRY_PIN.fullmatch(line)
    if match:
        return match.group(1), match.start(2), match.end(2)
    match = PEP508_PIN.fullmatch(line)
    return (match.group(2), match.start(3), match.end(3)) if match else None


def checkable(pairs):
    """(name, version) pairs split into those plain enough to send and to write one per line in pip-audit's
    requirements file, where anything else could carry an option, and the names of the rest."""
    good = sorted({(n, v) for n, v in pairs if isinstance(n, str) and isinstance(v, str)
                   and NAME_RE.fullmatch(n) and VERSION_RE.fullmatch(v)})
    return good, sorted({n for n, v in pairs if (n, v) not in good})


def canonical(name):
    return re.sub(r"[-_.]+", "-", (name or "").strip()).lower()


def is_public(url):
    url = url.strip().strip("'\"").rstrip("/").replace("http://", "https://", 1).lower() + "/"
    return any(url.startswith(base + "/") for base in PUBLIC)


def url_reason(url):
    """path, vcs or url for a requirement that names a location instead of an index."""
    url = url.strip()
    if url.startswith(VCS) or re.match(r"[\w.-]+@[\w.-]+:", url):
        return "vcs"
    if url.startswith(("http:", "https:")):
        return "url"
    return "path"


# -- index configuration ----------------------------------------------------------------------------------

class Indexes:
    """Where packages may come from besides PyPI. default: why every package is private (a default index
    other than PyPI, or a configuration that could not be read); extra: why a package no lockfile locks
    from PyPI is private (an extra index, find-links); named: private indexes a package is pinned to by name."""

    def __init__(self):
        self.default, self.extra, self.named = None, None, set()

    def add(self, kind, url, where):
        if url is True or (isinstance(url, str) and url.strip() and not is_public(url)):
            if kind == "default":
                self.default = self.default or where
            else:
                self.extra = self.extra or where


def pip_config_files(venv):
    home = os.path.expanduser("~")
    folders = [os.path.join(os.environ.get("APPDATA") or os.path.join(home, "AppData", "Roaming"), "pip"),
               os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config"), "pip"),
               os.path.join(home, ".pip"), os.path.join(home, "pip"),
               os.path.join(home, "Library", "Application Support", "pip"),
               os.path.join(os.environ.get("ProgramData") or os.path.join("C:" + os.sep, "ProgramData"), "pip"),
               os.path.join(os.sep, "etc"), os.path.join(os.sep, "etc", "xdg", "pip")]
    if venv:
        folders.append(venv)
    files = [os.path.join(f, n) for f in folders for n in ("pip.ini", "pip.conf")]
    if os.environ.get("PIP_CONFIG_FILE") and os.environ["PIP_CONFIG_FILE"] != os.devnull:
        files.append(os.environ["PIP_CONFIG_FILE"])
    return files


def pip_config(indexes, venv):
    """pip.conf and pip.ini wherever pip reads them, and the PIP_ and UV_ variables. Read line by line,
    failing closed: a URL other than PyPI on an index-url line makes it the default index, anywhere else
    in the file (extra-index-url, find-links, a continuation line) an extra one; a file that exists and
    cannot be read makes every package private. The venv's own pip.conf counts too: packages in it may
    have come through it."""
    for path in pip_config_files(venv):
        where = os.path.basename(path)
        try:
            lines = config_lines(path)
        except Unreadable:
            indexes.add("default", True, "an unreadable %s" % where)
            continue
        key = None
        for line in lines:
            match = re.match(r"\s*([\w-]+)\s*[=:]\s*(.*)$", line)
            if match:
                key, rest = match.group(1).lower().replace("_", "-"), match.group(2)
            elif line[:1].isspace():
                rest = line
            else:
                continue
            for url in re.findall(r"(?:https?|file)://\S+|(?<![\w-])/\S+", rest):
                indexes.add("default" if key == "index-url" else "extra", url, where)
            if key == "no-index" and rest.strip().lower() in ("1", "true", "yes", "on"):
                indexes.add("default", True, where)
    for var, kind in (("PIP_INDEX_URL", "default"), ("UV_INDEX_URL", "default"), ("UV_DEFAULT_INDEX", "default"),
                      ("PIP_EXTRA_INDEX_URL", "extra"), ("PIP_FIND_LINKS", "extra"), ("UV_EXTRA_INDEX_URL", "extra"),
                      ("UV_INDEX", "extra"), ("UV_FIND_LINKS", "extra")):
        for url in (os.environ.get(var) or "").split():
            url = url.split("=", 1)[1] if re.match(r"[\w-]+=", url) else url  # UV_INDEX takes name=url
            indexes.add(kind, url, var)
    if os.environ.get("PIP_NO_INDEX", "").lower() in ("1", "true", "yes", "on"):
        indexes.add("default", True, "PIP_NO_INDEX")


def uv_indexes(indexes, uv, where):
    """[tool.uv] in pyproject.toml, or the top level of uv.toml."""
    for index in uv.get("index") or []:
        url = index.get("url") or ""
        if url and is_public(url):
            continue
        indexes.named.add(index.get("name"))
        if not index.get("explicit"):
            indexes.add("default" if index.get("default") else "extra", url or True, where)
    indexes.add("default", uv.get("index-url") or "", where)
    for key in ("extra-index-url", "find-links"):
        for url in uv.get(key) or []:
            indexes.add("extra", url, where)
    if uv.get("no-index"):
        indexes.add("default", True, where)


def uv_config(indexes, folder, root):
    """uv.toml in the project and every folder above it up to the root, then the user's and the system's.
    One that cannot be read makes every package private."""
    home = os.path.expanduser("~")
    paths = []
    while True:
        paths.append(os.path.join(folder, "uv.toml"))
        if os.path.normcase(folder) == os.path.normcase(root) or os.path.dirname(folder) == folder:
            break
        folder = os.path.dirname(folder)
    paths += [os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config"), "uv", "uv.toml"),
              os.path.join(os.environ.get("APPDATA") or os.path.join(home, "AppData", "Roaming"), "uv", "uv.toml"),
              os.path.join(os.environ.get("ProgramData") or os.path.join("C:" + os.sep, "ProgramData"), "uv", "uv.toml"),
              os.path.join(os.sep, "etc", "uv", "uv.toml")]
    for path in paths:
        if os.path.isfile(path):
            try:
                uv_indexes(indexes, minitoml.load(path), "uv.toml")
            except (ValueError, OSError):
                indexes.add("default", True, "an unreadable uv.toml")


# -- declarations -----------------------------------------------------------------------------------------

def requirement(text):
    """A PEP 508 requirement or a requirements-file line: (name, spec, reason) or None."""
    text = text.split(";", 1)[0].strip()
    egg = re.search(r"[#&]egg=([\w.-]+)", text)
    if re.match(r"(\w+\+)?\w+://|[./~]|[A-Za-z]:[\\/]|git@", text):  # a bare URL or path
        # the last part split on both separators: os.path.basename on Linux keeps a Windows path whole
        last = re.split(r"[\\/]", text.split("#")[0].rstrip("/\\"))[-1]
        name = egg.group(1) if egg else last.split("-")[0]
        return canonical(name), text, url_reason(text)
    match = re.match(r"([A-Za-z0-9][A-Za-z0-9._-]*)(?=[\s\[(<>=!~@]|$)\s*(\[[^\]]*\])?\s*(.*)$", text)  # a whole PEP 508 name
    if not match:
        return None
    name, rest = canonical(match.group(1)), match.group(3).strip()
    if rest.startswith("@"):
        return name, rest, url_reason(rest[1:])
    return name, rest, None


def pin(spec):
    match = re.fullmatch(r"\(?\s*===?\s*([0-9][^\s,;*)]*)\s*\)?", spec or "")
    return match.group(1) if match else None


def read_requirements(path, root, indexes, dev, found, pins, seen):
    """A requirements file and the files it includes: entries into found {name: (spec, dev, reason)},
    constraint pins into pins, index options into indexes."""
    real = os.path.normcase(os.path.realpath(path))
    if real in seen or not os.path.isfile(path):
        return
    if not real.startswith(os.path.normcase(os.path.realpath(root)) + os.sep):
        return  # an include outside the repository is not read
    seen.add(real)
    where = rel(path, root)
    text = re.sub(r"\\\n", " ", "\n".join(read_lines(path)))
    for line in text.splitlines():
        line = re.sub(r"(^|\s)#.*$", "", line).strip()
        if not line:
            continue
        if line.startswith("-"):
            option = re.match(r"(--[\w-]+|-[a-zA-Z])(?:\s*=\s*|\s*)(\S*)", line)
            flag, value = option.group(1), option.group(2)
            here = os.path.join(os.path.dirname(path), value)
            if flag in ("-r", "--requirement"):
                read_requirements(here, root, indexes, dev, found, pins, seen)
            elif flag in ("-c", "--constraint"):
                constraints = {}
                read_requirements(here, root, indexes, dev, constraints, pins, seen)
                pins.update({n: pin(s) for n, (s, _, r) in constraints.items() if pin(s) and not r})
            elif flag in ("-e", "--editable"):
                parsed = requirement(value)
                if parsed:
                    name = editable_name(here) or parsed[0]
                    found[name] = (value, dev, "vcs" if parsed[2] == "vcs" else "path")
            elif flag in ("-i", "--index-url"):
                indexes.add("default", value or True, where)
            elif flag in ("--extra-index-url", "-f", "--find-links"):
                indexes.add("extra", value if "://" in value else True, where)
            elif flag == "--no-index":
                indexes.add("default", True, where)
            continue
        parsed = requirement(re.split(r"\s--?[a-zA-Z]", " " + line, 1)[0])
        if parsed:
            found[parsed[0]] = (parsed[1], dev, parsed[2])


def editable_name(folder):
    """The project name of a local editable requirement, from its pyproject.toml."""
    path = os.path.join(folder, "pyproject.toml")
    try:
        data = minitoml.load(path) if os.path.isfile(path) else {}
    except (ValueError, OSError):
        return None
    name = (data.get("project") or {}).get("name") or ((data.get("tool") or {}).get("poetry") or {}).get("name")
    return canonical(name) if name else None


def requirements_files(folder):
    names = sorted(os.listdir(folder))
    files = [n for n in names if re.fullmatch(r"(.*[-_.])?requirements([-_.].*)?\.(txt|in)", n, re.I)
             and os.path.isfile(os.path.join(folder, n))]
    files = [f for f in files if not (f.endswith(".in") and f[:-3] + ".txt" in files)]  # pip-compile's output wins
    paths = [os.path.join(folder, f) for f in files]
    nested = os.path.join(folder, "requirements")
    if os.path.isdir(nested):
        paths += sorted(glob.glob(os.path.join(nested, "*.txt")))
    return paths


def is_dev(label):
    return any(word in label.lower() for word in DEV_WORDS)


def poetry_reason(value, sources):
    """Why a Poetry dependency points outside PyPI: path, vcs, url or private index."""
    for item in value if isinstance(value, list) else [value]:
        if not isinstance(item, dict):
            continue
        if item.get("path"):
            return "path"
        if any(item.get(k) for k in ("git", "hg", "svn")):
            return "vcs"
        if item.get("url"):
            return "url"
        if item.get("source") and item["source"] in sources:
            return "private index"
    return None


def poetry_spec(value):
    if isinstance(value, str):
        return value
    items = value if isinstance(value, list) else [value]
    return ", ".join(str(i.get("version") or i.get("path") or i.get("git") or i.get("url") or "")
                     for i in items if isinstance(i, dict))


def read_pyproject(path, indexes, found):
    """pyproject.toml: declarations into found, index settings into indexes; returns (own name, manager)."""
    data = minitoml.load(path)
    project, tool = data.get("project") or {}, data.get("tool") or {}
    uv, poetry = tool.get("uv") or {}, tool.get("poetry") or {}

    for spec in project.get("dependencies") or []:
        parsed = requirement(spec)
        if parsed:
            found[parsed[0]] = (parsed[1], False, parsed[2])
    for extra, specs in (project.get("optional-dependencies") or {}).items():
        for spec in specs or []:
            parsed = requirement(spec)
            if parsed and parsed[0] not in found:
                found[parsed[0]] = (parsed[1], is_dev(extra), parsed[2])
    groups = list((data.get("dependency-groups") or {}).values()) + [uv.get("dev-dependencies") or []]
    for specs in groups:
        for spec in specs or []:
            parsed = requirement(spec) if isinstance(spec, str) else None  # {include-group = ...} adds no name
            if parsed and parsed[0] not in found:
                found[parsed[0]] = (parsed[1], True, parsed[2])

    # uv: indexes, then the sources that move a package off PyPI
    uv_indexes(indexes, uv, "pyproject.toml")
    public_indexes = {i.get("name") for i in uv.get("index") or [] if i.get("url") and is_public(i["url"])}
    for name, source in (uv.get("sources") or {}).items():
        reason = None
        for item in source if isinstance(source, list) else [source]:
            item = item if isinstance(item, dict) else {}
            reason = reason or ("path" if item.get("path") else "vcs" if item.get("git") else "url" if item.get("url")
                                else "workspace" if item.get("workspace")
                                else "private index" if item.get("index") and item["index"] not in public_indexes else None)
        name = canonical(name)
        spec, dev, old = found.get(name, ("", False, None))
        found[name] = (spec, dev, old or reason)

    # Poetry: sources, then its own dependency tables
    private_sources = set()
    for source in poetry.get("source") or []:
        url = source.get("url") or ""
        if url and is_public(url):
            continue
        private_sources.add(source.get("name"))
        priority = (source.get("priority") or "").lower()
        if priority == "explicit":
            continue
        primary = priority in ("primary", "default") or source.get("default") or not (priority or source.get("secondary"))
        indexes.add("default" if primary else "extra", url or True, "pyproject.toml")
    tables = [(poetry.get("dependencies") or {}, False), (poetry.get("dev-dependencies") or {}, True)]
    tables += [((g or {}).get("dependencies") or {}, True) for g in (poetry.get("group") or {}).values()]
    for table, dev in tables:
        for name, value in table.items():
            if name.lower() != "python":
                found.setdefault(canonical(name), (poetry_spec(value), dev, poetry_reason(value, private_sources)))

    own = project.get("name") or poetry.get("name")
    manager = "poetry" if any(poetry.get(k) for k in ("dependencies", "group", "dev-dependencies")) else None
    return (canonical(own) if own else None), manager


# -- lockfiles and the virtual environment ----------------------------------------------------------------

def nearest(folder, root, name):
    while True:
        if os.path.isfile(os.path.join(folder, name)):
            return os.path.join(folder, name)
        if os.path.normcase(folder) == os.path.normcase(root) or os.path.dirname(folder) == folder:
            return None
        folder = os.path.dirname(folder)


def locked_uv(path):
    """uv.lock: {name: [(version, reason)]}, reason None for a package locked from PyPI."""
    found = {}
    for package in minitoml.load(path).get("package") or []:
        source = package.get("source") or {}
        if "registry" in source:
            reason = None if is_public(source["registry"]) else "private index"
        elif "git" in source:
            reason = "vcs"
        elif "url" in source:
            reason = "url"
        else:  # path, directory, editable, virtual: the project, its workspace members, local packages
            reason = "path"
        found.setdefault(canonical(package.get("name")), []).append((package.get("version"), reason))
    return found


def locked_poetry(path):
    """poetry.lock: {name: [(version, reason)]}; a package with no source came from PyPI."""
    found = {}
    for package in minitoml.load(path).get("package") or []:
        source = package.get("source") or {}
        kind = (source.get("type") or "").lower()
        reason = (None if not source or (kind in ("legacy", "pypi") and is_public(source.get("url") or ""))
                  else "vcs" if kind in ("git", "hg") else "url" if kind == "url"
                  else "path" if kind in ("directory", "file") else "private index")
        found.setdefault(canonical(package.get("name")), []).append((package.get("version"), reason))
    return found


def find_venv(folders):
    for folder in folders:
        for name in VENVS:
            if os.path.isfile(os.path.join(folder, name, "pyvenv.cfg")):
                return os.path.join(folder, name)
    return None


def site_packages(venv):
    found = [os.path.join(venv, "Lib", "site-packages")] + sorted(glob.glob(os.path.join(venv, "lib", "python*", "site-packages")))
    return next((p for p in found if os.path.isdir(p)), None)


def installed(site):
    """{name: (version, reason, editable)} for every distribution in site, read from its metadata on disk;
    direct_url.json (PEP 610) says when it came from a path, VCS or URL."""
    found = {}
    for info in sorted(glob.glob(os.path.join(site, "*.dist-info")) + glob.glob(os.path.join(site, "*.egg-info"))):
        meta = {}
        for line in read_lines(os.path.join(info, "METADATA")) or read_lines(os.path.join(info, "PKG-INFO")):
            if not line.strip():
                break
            key, _, value = line.partition(":")
            meta.setdefault(key.strip().lower(), value.strip())
        stem = os.path.basename(info).rsplit(".", 1)[0]
        name = canonical(meta.get("name") or stem.split("-")[0])
        version = meta.get("version") or (stem.split("-")[1] if "-" in stem else None)
        reason, editable = None, False
        try:
            with open(os.path.join(info, "direct_url.json"), encoding="utf-8") as f:
                direct = json.load(f)
        except (OSError, ValueError):
            direct = None
        if isinstance(direct, dict):
            editable = editable or bool((direct.get("dir_info") or {}).get("editable"))
            url = direct.get("url") or ""
            reason = "vcs" if "vcs_info" in direct else "path" if "dir_info" in direct or url.startswith("file:") else "url"
        found[name] = (version, reason, editable)
    # editable only with proof tied to the distribution: its direct_url.json above, or a develop install's
    # .egg-link; an .egg-info or an __editable__ .pth alone proves nothing
    linked = {canonical(os.path.basename(p)[:-len(".egg-link")]) for p in glob.glob(os.path.join(site, "*.egg-link"))}
    for name in linked:
        version, reason, _ = found.get(name, (None, None, False))
        found[name] = (version, reason or "path", True)
    return found


# -- package manager output -------------------------------------------------------------------------------

def audit_entries(doc, pinned):
    """pip-audit -f json: {"dependencies": [{name, version, vulns: [{id, fix_versions, aliases,
    description}]}]} in 2.x, the bare list in 1.x."""
    found = []
    deps = doc.get("dependencies") if isinstance(doc, dict) else doc
    for dep in deps if isinstance(deps, list) else []:
        if not isinstance(dep, dict):
            continue
        name = canonical(dep.get("name"))
        version = dep.get("version") or pinned.get(name)
        for vuln in dep.get("vulns") or []:
            fixes = [v for v in vuln.get("fix_versions") or [] if not version or versions.older(version, v)]
            found.append({"package": name, "installed": version, "advisory": vuln.get("id"),
                          "aliases": sorted(vuln.get("aliases") or []),
                          "title": "",  # OSV's summary when OSV answers; else the description's first line
                          "description": (vuln.get("description") or "").strip().split("\n", 1)[0][:120],
                          "url": "https://osv.dev/vulnerability/%s" % vuln.get("id"),
                          "severity": "unknown", "first_fixed": min(fixes, key=versions.key) if fixes else None,
                          "sources": ["pip-audit"]})
    return found


def repository(info):
    urls = {k.lower(): v for k, v in ((info or {}).get("project_urls") or {}).items() if isinstance(v, str)}
    if info and info.get("home_page"):
        urls.setdefault("home", info["home_page"])
    for key in REPO_KEYS:
        url = urls.get(key)
        if url and (key not in ("homepage", "home") or re.search(r"github\.com|gitlab\.com|bitbucket\.org|codeberg\.org", url)):
            return re.sub(r"(\.git)?/?$", "", url.split("#")[0])
    return None


def runtimes(manifest, root):
    """The Python version the project declares: pyproject.toml requires-python, else Poetry's python
    dependency."""
    path = os.path.join(os.path.dirname(manifest), "pyproject.toml")
    try:
        data = minitoml.load(path) if os.path.isfile(path) else {}
    except (ValueError, OSError):
        return []
    where = rel(path, root)
    for value, key in (((data.get("project") or {}).get("requires-python"), "requires-python"),
                       ((((data.get("tool") or {}).get("poetry") or {}).get("dependencies") or {}).get("python"),
                        "tool.poetry.dependencies.python")):
        if isinstance(value, str) and re.search(r"\d", value):
            return [{"product": "python", "version": value.strip(), "declared_in": "%s %s" % (where, key)}]
    return []


def published(data):
    """Every version PyPI lists for a project, leaving out releases whose every file was yanked."""
    found = (data or {}).get("releases")
    if not isinstance(found, dict):
        return None
    return [v for v, files in found.items() if isinstance(v, str)
            and not (isinstance(files, list) and files and all(isinstance(f, dict) and f.get("yanked") for f in files))]


def requires(info):
    """{name: specifier} of what a release requires (PyPI's requires_dist), leaving out what only an
    extra asks for."""
    found = {}
    for line in (info or {}).get("requires_dist") or []:
        if not isinstance(line, str) or re.search(r"\bextra\s*==", line):
            continue
        parsed = requirement(line)
        if parsed and not parsed[2]:
            found[parsed[0]] = parsed[1]
    return found


# -- the audit --------------------------------------------------------------------------------------------

def audit(manifest, transport, cache):
    folder = os.path.dirname(manifest)
    root = transport.root
    indexes = Indexes()
    declared, pins = {}, {}  # declared: {name: (spec, dev, reason)}
    own, manager, lock_path = None, None, None
    if os.path.isfile(os.path.join(folder, "pyproject.toml")):
        own, manager = read_pyproject(os.path.join(folder, "pyproject.toml"), indexes, declared)
        poetry_lock = os.path.join(folder, "poetry.lock")
        lock_path = poetry_lock if os.path.isfile(poetry_lock) else nearest(folder, root, "uv.lock")
    seen = set()
    for path in requirements_files(folder):
        read_requirements(path, root, indexes, is_dev(os.path.basename(path)), declared, pins, seen)
    declared.pop(own, None)

    locked = {}
    if lock_path:
        manager = "poetry" if lock_path.endswith("poetry.lock") else "uv"
        locked = locked_poetry(lock_path) if manager == "poetry" else locked_uv(lock_path)
    result = empty_report(manager or "pip")
    notes = result["notes"]
    if not declared:
        notes.append("no dependencies declared")
        return result

    venv = find_venv([folder] + ([os.path.dirname(lock_path)] if lock_path else []))
    site = site_packages(venv) if venv else None
    dists = installed(site) if site else {}
    pip_config(indexes, venv)
    uv_config(indexes, folder, root)

    def version_of(name):
        return (next((v for v, _ in locked.get(name, []) if v), None) or pins.get(name)
                or pin(declared.get(name, ("",))[0]) or (dists.get(name) or (None,))[0])

    # privacy: what never leaves the machine
    reasons = {}
    for name in sorted(set(declared) | set(locked) | set(dists) | ({own} if own else set())):
        lock_reasons = [r for _, r in locked.get(name, [])]
        from_pypi = bool(lock_reasons) and not any(lock_reasons)
        reason = ("own package" if name == own else "not a PEP 508 name" if not NAME_RE.fullmatch(name)
                  else declared.get(name, (None, None, None))[2]
                  or next((r for r in lock_reasons if r), None) or (dists.get(name) or (None, None))[1]
                  or ("private index (%s)" % indexes.default if indexes.default else None)
                  or ("private index (%s)" % indexes.extra if indexes.extra and not from_pypi else None))
        if reason:
            reasons[name] = reason
    transport.mark_private(reasons)
    result["not_sent"] = [{"name": n, "reason": r} for n, r in sorted(reasons.items())
                          if n in declared or n in locked or n in dists]
    public = lambda name: name not in reasons and not transport.is_private(name)

    for name, (spec, dev, _) in sorted(declared.items()):
        result["dependencies"].append({"name": name, "declared": spec, "installed": version_of(name), "dev": dev})
    if not lock_path:
        notes.append("no lockfile: installed versions come from the pins%s, and only direct dependencies are checked"
                     % (" and %s" % rel(venv, root) if venv else ""))

    # pip first, on the project's environment read from disk; pip-audit on the public pinned versions
    outdated, advisories = {}, []
    from_registry = True
    pairs, unusual = checkable({(n, v) for n in (set(locked) or set(declared)) if public(n)
                                for v in ([v for v, _ in locked.get(n, []) if v] or [version_of(n)]) if v})
    if unusual:
        notes.append("no advisory check for %s: the version is not a plain PEP 440 version" % ", ".join(unusual))
    if transport.commands_allowed:
        leaking = sorted(n for n, (_, _, editable) in dists.items() if n in reasons and not editable)
        if not site:
            notes.append("pip list not run: no virtual environment (%s) in %s; latest versions come from PyPI"
                         % (", ".join(VENVS), rel(folder, root)))
        elif leaking:
            notes.append("pip list not run: it would ask its index about %s (%s), installed in %s; latest versions come "
                         "from PyPI for public packages" % (leaking[0], reasons[leaking[0]], rel(venv, root)))
        else:
            argv = ["pip", "list", "--outdated", "--format=json", "--exclude-editable", "--disable-pip-version-check",
                    "--path", rel(site, folder)]
            answer = transport.run(argv, folder)
            doc = json_doc(answer[1], list) if answer else None
            if answer is None:
                notes.append("pip is not installed: latest versions come from PyPI")
            elif not isinstance(doc, list):
                notes.append("pip list --outdated failed: exit %s with no JSON output" % answer[0])
            else:
                from_registry = False
                for item in (i for i in doc if isinstance(i, dict)):
                    name = canonical(item.get("name"))
                    current, latest = version_of(name) or item.get("version"), item.get("latest_version")
                    if name in declared and public(name) and current and latest and versions.older(current, latest):
                        outdated[name] = {"name": name, "installed": current, "wanted": None, "latest": latest,
                                          "sources": ["pip list"]}
        if pairs:
            # pip-audit reads the public pinned versions from a file in the ledger: no resolution, no build
            listing = os.path.join(root, FOLDER, "pip-audit-%s.txt" % (re.sub(r"[^\w.-]+", "-", rel(folder, root)).strip("-.") or "root"))
            with open(listing, "w", encoding="utf-8", newline="\n") as f:
                f.write("".join("%s==%s\n" % pair for pair in pairs))
            argv = ["pip-audit", "-f", "json", "--progress-spinner", "off", "--no-deps", "--disable-pip", "-r", rel(listing, folder)]
            answer = transport.run(argv, folder)
            doc = json_doc(answer[1], (dict, list)) if answer else None
            if answer is None:
                notes.append("pip-audit is not installed: advisories come from OSV alone")
            elif doc is None:
                notes.append("pip-audit failed: exit %s with no JSON output" % answer[0])
            else:
                advisories = audit_entries(doc, dict(pairs))
    else:
        notes.append("network choice offline: no package manager command, no request; dependencies listed as declared")

    # then PyPI and OSV, for public packages only
    if transport.http_allowed:
        try:
            for name in sorted(declared):
                if not public(name) or not (name in outdated or from_registry):
                    continue
                data = transport.get_json("%s/%s/json" % (PYPI, name)) or {}
                info = data.get("info") or {}
                current = version_of(name)
                if name not in outdated and current and info.get("version") and versions.older(current, info["version"]):
                    outdated[name] = {"name": name, "installed": current, "wanted": None, "latest": info["version"],
                                      "sources": ["pypi.org"]}
                if name in outdated:
                    item = outdated[name]
                    item["repository"] = repository(info)
                    if versions.key(info.get("version", "")) == versions.key(item["latest"]):
                        item["requires"] = requires(info)
                    if not item.get("wanted"):  # pip names none: the newest version the declared specifier allows
                        spec = pins.get(name) and "==" + pins[name] or declared[name][0]
                        item["wanted"] = versions.resolve_wanted(spec, CONSTRAINTS, item["latest"], lambda: published(data))
                    if "pypi.org" not in outdated[name]["sources"]:
                        outdated[name]["sources"].append("pypi.org")
        except OSError as e:
            notes.append("pypi.org unreachable: %s" % e)
        try:
            advisories = osv.merge(advisories, osv.query(transport, "PyPI", pairs, cache))
        except OSError as e:
            notes.append("api.osv.dev unreachable: %s" % e)
            advisories = osv.merge(advisories, [])
    else:
        advisories = osv.merge(advisories, [])

    for item in advisories:
        description = item.pop("description", "")
        item["title"] = item["title"] or description
    for name, item in sorted(outdated.items()):
        item.setdefault("repository", None)
        item["update"] = versions.update(item["installed"], item["latest"])
        item["dev"] = declared[name][1]
        result["outdated"].append(item)
    result["advisories"] = advisories
    return result
