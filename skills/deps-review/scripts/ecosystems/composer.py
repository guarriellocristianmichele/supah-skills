"""Composer projects (Laravel, Symfony, plain PHP): composer.json with composer.lock. composer's own outdated
and audit commands come first, run against the lockfile with plugins and scripts off; Packagist fills in
repository links (and latest versions when composer cannot be run), OSV the advisories composer misses
and the first fixed versions. Stdlib only."""
import json
import os
import re
import shlex
import urllib.parse

import osv
import versions
from ecosystems import report as empty_report

NAME = "composer"
MANIFESTS = ("composer.json",)
COMMANDS = ("composer outdated --direct --format=json", "composer audit --format=json")
HOSTS = ("repo.packagist.org",)
PURL = "composer"  # package URL type: frameworks are matched against endoflife.date's pkg:composer/ identifiers
CONSTRAINTS = "composer"  # how versions.py reads the constraints this ecosystem declares


def purl(name):
    """The package URL of name: the vendor is the namespace, and Composer names are case-insensitive."""
    return "pkg:composer/" + "/".join(urllib.parse.quote(part) for part in name.lower().split("/", 1))


PACKAGIST ="https://repo.packagist.org"
PACKAGIST_DOWNLOADS = "https://packagist.org/downloads/"
PUBLIC_REPOSITORIES = ("https://packagist.org", "https://repo.packagist.org", "http://packagist.org",
                       "http://repo.packagist.org")
CODE_HOSTS = ("github.com", "api.github.com", "codeload.github.com", "gitlab.com", "bitbucket.org")
REMOTE = re.compile(r"^(https?|ssh|git|svn|git\+ssh)://|^[\w.-]+@[\w.-]+:", re.I)
PLATFORM = re.compile(r"^(php(-64bit|-ipv6|-zts|-debug)?|hhvm|composer(-plugin-api|-runtime-api)?|ext-.+|lib-.+)$", re.I)
NAME_RE = re.compile(r"^[a-z0-9]([_.-]?[a-z0-9]+)*/[a-z0-9](([_.]|-{1,2})?[a-z0-9]+)*$")  # Packagist's grammar
VERSION_RE = re.compile(r"^\d+(\.\d+){0,3}(-?(alpha|beta|RC|patch|pl|p)\.?\d*)?$", re.I)
VCS = ("git", "hg", "svn", "fossil", "perforce")
AUTH_KEYS = ("http-basic", "bearer", "gitlab-token", "gitlab-oauth", "github-oauth", "bitbucket-oauth",
             "forgejo-token", "custom-headers", "client-certificate")
# with these, composer reads no project code: plugins and scripts off, no root version guessed with git, and
# a fresh home and cache, so neither the user's global config nor a cache the project points at is read
FLAGS = ["--no-plugins", "--no-scripts", "--no-interaction"]
ENV = {"COMPOSER_ROOT_VERSION": "dev-main"}
FRESH = ("COMPOSER_HOME", "COMPOSER_CACHE_DIR")
# composer.json config keys that only shape installs, autoloading or version resolution: none changes where
# composer reads, writes or fetches from, what it trusts, or what it runs. Any other key skips composer.
CONFIG_ALLOWED = {"allow-plugins", "apcu-autoloader", "audit", "autoloader-suffix", "bump-after-update",
                  "classmap-authoritative", "discard-changes", "lock", "notify-on-install", "optimize-autoloader",
                  "platform", "platform-check", "policy", "preferred-install", "prepend-autoloader",
                  "process-timeout", "sort-packages"}


def upgrade_command(manager, name, version):
    """The command, or None when name or version falls outside Composer's grammar: both come from
    command output and lockfiles the project controls, and the command is shown to be run."""
    version = str(version or "")
    version = version[1:] if version[:1] in "vV" else version
    if not NAME_RE.match(str(name or "")) or not VERSION_RE.match(version):
        return None
    return "composer require %s --with-all-dependencies" % shlex.quote("%s:^%s" % (name, version))


def runtimes(manifest, root):
    """The PHP version the project declares: composer.json require.php."""
    try:
        php = (read_json(manifest).get("require") or {}).get("php")
    except (OSError, ValueError, AttributeError):
        return []
    if isinstance(php, str) and re.search(r"\d", php):
        where = os.path.relpath(manifest, root).replace(os.sep, "/")
        return [{"product": "php", "version": php.strip(), "declared_in": "%s require.php" % where}]
    return []


# -- reading the project ----------------------------------------------------------------------------------

def read_json(path):
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, dict) else {}


def read_config(path):
    """A configuration file that may name private sources: its JSON, {} when absent, None when it exists
    but cannot be read, which the callers count as a private source."""
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def composer_homes():
    """Every folder composer may take as its home: COMPOSER_HOME, else each default for this platform."""
    if os.environ.get("COMPOSER_HOME"):
        return [os.environ["COMPOSER_HOME"]]
    homes = []
    if os.environ.get("APPDATA"):
        homes.append(os.path.join(os.environ["APPDATA"], "Composer"))
    config = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return homes + [os.path.join(config, "composer"), os.path.join(os.path.expanduser("~"), ".composer")]


def repositories(data):
    """The repositories of a composer.json or config.json as a list of dicts; `"packagist.org": false`
    becomes {"disabled": "packagist.org"}. A shape this reader does not know becomes {"type": "unknown"},
    which counts as private and local."""
    found = data.get("repositories") or []
    if not isinstance(found, (dict, list)):
        return [{"type": "unknown"}]
    items = list(found.items()) if isinstance(found, dict) else [(None, r) for r in found]
    out = []
    for key, repo in items:
        if repo is False:
            out.append({"disabled": key})
        elif not isinstance(repo, dict):
            out.append({"type": "unknown"})
        else:
            for name, value in repo.items():
                if value is False:
                    out.append({"disabled": name})
            if "type" in repo or "url" in repo or not any(v is False for v in repo.values()):
                out.append(repo)
    return out


def is_packagist(repo):
    url = str(repo.get("url") or "").rstrip("/")
    return repo.get("type") == "composer" and url in PUBLIC_REPOSITORIES


def auth_hosts(folder):
    """Hosts with credentials in the project's auth.json, the home's auth.json and COMPOSER_AUTH: each
    one names a private repository. A GitHub, GitLab or Bitbucket token is often only there for rate
    limits, so those hosts do not count."""
    paths = [os.path.join(folder, "auth.json")] + [os.path.join(home, "auth.json") for home in composer_homes()]
    sources = [(path, read_config(path)) for path in paths]
    try:
        sources.append(("COMPOSER_AUTH", json.loads(os.environ.get("COMPOSER_AUTH") or "{}")))
    except ValueError:
        sources.append(("COMPOSER_AUTH", None))
    hosts = set()
    for where, data in sources:
        if data is None or not isinstance(data, dict):
            hosts.add("%s (unreadable)" % where)
            continue
        for key in AUTH_KEYS:
            section = data.get(key) if isinstance(data, dict) else None
            if isinstance(section, dict):
                hosts.update(h.lower() for h in section if h.lower() not in CODE_HOSTS)
    return hosts


def private_sources(folder, package):
    """What could serve a package from somewhere other than Packagist: the project's repositories, the
    home's config.json repositories, Packagist turned off, hosts with credentials."""
    found = []
    for where, data in [("composer.json", package)] + [(os.path.join(h, "config.json"), read_config(os.path.join(h, "config.json")))
                                                       for h in composer_homes()]:
        if data is None:
            found.append("%s unreadable" % where)
            continue
        for repo in repositories(data):
            if repo.get("disabled"):
                found.append("%s off in %s" % (repo["disabled"], where))
            elif not is_packagist(repo):
                found.append("%s repository %s in %s" % (repo.get("type", "?"), repo.get("url", "?"), where))
    found += ["credentials for %s" % host for host in sorted(auth_hosts(folder))]
    return found


def runs_project_code(package):
    """The repository that would make composer read the project's own folders, or None. Fails closed: a
    path or artifact repository, or any repository whose url is not a remote one, keeps composer from
    running, since composer runs git (and hg, svn) inside a local repository with that folder's own
    configuration. A package repository holds its definitions inline, and composer fetches its sources
    only on install."""
    for repo in repositories(package):
        if repo.get("disabled") or is_packagist(repo) or repo.get("type") == "package":
            continue
        kind, url = str(repo.get("type") or "?"), str(repo.get("url") or "")
        if kind in ("path", "artifact") or not REMOTE.match(url):
            return "a %s repository (%s) in composer.json would make it run git in a folder the project controls" % (
                kind, url or "no url")
    config = package.get("config", {})
    if not isinstance(config, dict):
        return "a config in composer.json this reader does not know"
    other = sorted(set(config) - CONFIG_ALLOWED)
    if other:
        return "config %s in composer.json could change where composer reads, fetches or writes" % ", ".join(other)
    return None


def host(url):
    return (urllib.parse.urlsplit(url).hostname or "").lower() if REMOTE.match(url or "") else ""


def lock_reason(entry, credentials):
    """Why a composer.lock entry did not come from Packagist, or None. Anything without Packagist's
    notification url is kept home."""
    dist, source = entry.get("dist") or {}, entry.get("source") or {}
    urls = [str(dist.get("url") or ""), str(source.get("url") or "")]
    if "path" in (dist.get("type"), source.get("type")):
        return "path"
    if any(u and not REMOTE.match(u) for u in urls):
        return "artifact" if dist.get("type") in ("zip", "tar") else "path"
    if any(host(u) in credentials for u in urls if u):
        return "private repository"
    if entry.get("notification-url") == PACKAGIST_DOWNLOADS:
        return None
    dist_host = host(urls[0])
    if source.get("type") in VCS and (not dist_host or dist_host in CODE_HOSTS):
        return "vcs"
    return "private repository"


# -- composer output --------------------------------------------------------------------------------------

def json_doc(text):
    """The JSON document in composer's stdout; composer may print a warning line before it."""
    try:
        return json.loads(text)
    except ValueError:
        start = text.find("{")
        try:
            return json.loads(text[start:]) if start >= 0 else None
        except ValueError:
            return None


def satisfies(version, constraint):
    """Whether version meets one Composer comparison like `>=5.4.0` or `<5.4.46`."""
    match = re.fullmatch(r"(>=|<=|>|<|==|=|!=)?\s*v?([0-9][^\s]*)", constraint.strip())
    if not match:
        return False
    op, bound = match.group(1) or "=", versions.key(match.group(2))
    have = versions.key(version)
    return {">=": have >= bound, "<=": have <= bound, ">": have > bound, "<": have < bound,
            "!=": have != bound}.get(op, have == bound)


def fixed_from_ranges(affected, installed):
    """The first fixed version for installed from a Composer advisory range like
    `>=7,<7.4.5|>=4,<6.5.8`: the exclusive upper bound of the alternative installed falls in."""
    if not installed:
        return None
    for alternative in re.split(r"\s*\|\|?\s*", affected or ""):
        parts = [p for p in re.split(r"\s*,\s*|\s+(?=[<>=!])", alternative.strip()) if p]
        if parts and all(satisfies(installed, p) for p in parts):
            upper = [p for p in parts if re.match(r"<\s*v?\d", p) and not p.startswith("<=")]
            if upper:
                return re.sub(r"^<\s*v?", "", upper[0])
    return None


def audit_entries(doc, locked):
    found = []
    for name, items in ((doc or {}).get("advisories") or {}).items():
        for item in items.values() if isinstance(items, dict) else items or []:
            remote = [s.get("remoteId") or "" for s in item.get("sources") or []]
            ghsa = next((r for r in remote if r.startswith("GHSA-")), None)
            match = re.search(r"GHSA-[\w-]+", item.get("link") or "")
            advisory = ghsa or (match.group(0) if match else None) or item.get("advisoryId")
            aliases = {a for a in (item.get("cve"), item.get("advisoryId")) if a and a != advisory}
            installed = locked.get(name, (None, None))[0]
            level = str(item.get("severity") or "unknown").lower()
            found.append({"package": name, "installed": installed, "advisory": advisory, "aliases": sorted(aliases),
                          "title": item.get("title") or "", "url": item.get("link") or "",
                          "severity": {"medium": "moderate"}.get(level, level if level in osv.SEVERITIES else "unknown"),
                          "first_fixed": fixed_from_ranges(item.get("affectedVersions"), installed),
                          "sources": ["composer audit"]})
    return found


# -- Packagist --------------------------------------------------------------------------------------------

def expand(entries):
    """Packagist's minified metadata (composer/2.0): each entry lists only what changed from the one before."""
    full, current = [], {}
    for entry in entries or []:
        current = dict(current)
        for key, value in entry.items():
            if value == "__unset":
                current.pop(key, None)
            else:
                current[key] = value
        full.append(current)
    return full


def stable(entry):
    normalized = str(entry.get("version_normalized") or entry.get("version") or "")
    return not normalized.startswith("dev-") and not re.search(r"-(dev|alpha|beta|rc|a|b)\d*", normalized, re.I)


def packagist_latest(transport, name):
    """The newest stable release on Packagist and its repository link: (version, url), or None."""
    meta = transport.get_json("%s/p2/%s.json" % (PACKAGIST, name))
    entries = expand(((meta or {}).get("packages") or {}).get(name))
    releases = sorted((e for e in entries if stable(e)), key=lambda e: versions.key(e.get("version")), reverse=True)
    if not releases:
        return None
    url = ((releases[0].get("source") or {}).get("url") or "").strip()
    url = re.sub(r"\.git$", "", re.sub(r"^git@([^:]+):", r"https://\1/", url)) if url.startswith(("https://", "git@")) else None
    zipball = re.match(r"https://api\.github\.com/repos/([\w.-]+)/([\w.-]+)/zipball/",
                       (releases[0].get("dist") or {}).get("url") or "")
    if not url and zipball:  # a release published as a zip only names its repository in the zip's url
        url = "https://github.com/%s/%s" % zipball.groups()
    return releases[0]["version"], url


def packagist_releases(transport, name):
    """(every version Packagist publishes for name, {package: constraint} the newest stable release
    requires of other packages, platform packages such as php left out), or None. Reads the metadata
    packagist_latest fetched: the transport asks for a url once per run."""
    meta = transport.get_json("%s/p2/%s.json" % (PACKAGIST, name))
    entries = expand(((meta or {}).get("packages") or {}).get(name))
    if not entries:
        return None
    published = [str(e["version"]) for e in entries if e.get("version")]
    releases = sorted((e for e in entries if stable(e)), key=lambda e: versions.key(e.get("version")), reverse=True)
    require = (releases[0].get("require") if releases else None) or {}
    requires = {k.lower(): v for k, v in require.items() if isinstance(v, str) and not PLATFORM.match(k)} \
        if isinstance(require, dict) else {}
    return published, requires


# -- the audit --------------------------------------------------------------------------------------------

def audit(manifest, transport):
    folder = os.path.dirname(manifest)
    package = read_json(manifest)
    result = empty_report("composer")
    notes = result["notes"]

    declared = {}
    for section, dev in (("require", False), ("require-dev", True)):
        for name, spec in (package.get(section) or {}).items():
            if not PLATFORM.match(name):
                declared[name.lower()] = (spec, dev)
    if not declared:
        notes.append("no dependencies declared")
        return result

    lock_path = os.path.join(folder, "composer.lock")
    lock = read_json(lock_path)
    if not lock:
        notes.append("no composer.lock: installed versions come from composer alone")
    credentials = auth_hosts(folder)
    locked = {}  # name: (version, reason)
    for entry in (lock.get("packages") or []) + (lock.get("packages-dev") or []):
        if isinstance(entry, dict) and entry.get("name"):
            locked[entry["name"].lower()] = (entry.get("version"), lock_reason(entry, credentials))

    # privacy: what never leaves the machine
    own_name = str(package.get("name") or "").lower()
    own_vendor = own_name.split("/")[0] if "/" in own_name else None
    elsewhere = private_sources(folder, package)
    reasons = {}
    for name in sorted(set(declared) | set(locked)):
        version, reason = locked.get(name, (None, None))
        from_packagist = name in locked and reason is None
        if own_vendor and name.split("/")[0] == own_vendor and not from_packagist:
            reasons[name] = "own vendor"
        elif reason:
            reasons[name] = reason
        elif name not in locked and (elsewhere or not NAME_RE.match(name)):
            reasons[name] = "private repository"
    transport.mark_private(set(reasons) | ({own_name} if own_name else set()))
    result["not_sent"] = [{"name": n, "reason": r} for n, r in sorted(reasons.items())]
    public = lambda name: name not in reasons and not transport.is_private(name) and NAME_RE.match(name)

    for name, (spec, dev) in sorted(declared.items()):
        result["dependencies"].append({"name": name, "declared": spec, "installed": locked.get(name, (None,))[0], "dev": dev})

    # composer first, unless the project would make it read folders of its own
    outdated, advisories = {}, []
    from_registry = not transport.commands_allowed
    project_code = runs_project_code(package) if transport.commands_allowed else None
    if not project_code and reasons and transport.commands_allowed:
        # composer audit sends every locked name to Packagist, composer outdated any name an earlier
        # repository does not answer
        project_code = "%d private package%s, whose names composer audit and outdated would send to Packagist" % (
            len(reasons), "" if len(reasons) == 1 else "s")
    if project_code:
        from_registry = True
        notes.append("composer not run: %s; latest versions come from Packagist and advisories from OSV" % project_code)
    elif transport.commands_allowed:
        locked_flag = ["--locked"] if lock else []
        commands = (["composer", "outdated", "--direct", *locked_flag, "--format=json", *FLAGS],
                    ["composer", "audit", *locked_flag, "--format=json", *FLAGS])
        answer = transport.run(commands[0], folder, ENV, FRESH)
        if answer is None:
            from_registry = True
            notes.append("composer is not installed: latest versions come from Packagist and advisories from OSV")
        else:
            doc = json_doc(answer[1])
            if not isinstance(doc, dict):
                notes.append("%s failed: exit %s with no JSON output" % (" ".join(commands[0]), answer[0]))
            for item in (doc or {}).get("locked") or (doc or {}).get("installed") or []:
                name = str(item.get("name") or "").lower()
                current = item.get("version") or locked.get(name, (None,))[0]
                latest = item.get("latest")
                if name and current and latest and versions.older(current, latest):
                    outdated[name] = {"name": name, "installed": current, "latest": latest,
                                      "wanted": latest if item.get("latest-status") == "semver-safe-update" else None,
                                      "sources": ["composer outdated"]}
            answer = transport.run(commands[1], folder, ENV, FRESH)
            doc = json_doc(answer[1]) if answer else None
            if isinstance(doc, dict):
                advisories = audit_entries(doc, locked)
            elif answer:
                notes.append("%s failed: exit %s with no JSON output" % (" ".join(commands[1]), answer[0]))
    else:
        notes.append("network choice offline: no composer command, no request; dependencies listed as declared")

    # then the direct calls, for public packages only
    if transport.http_allowed:
        try:
            for name, (spec, dev) in sorted(declared.items()):
                if not public(name) or not (name in outdated or from_registry):
                    continue
                found = packagist_latest(transport, name)
                if not found:
                    continue
                latest, repository = found
                installed = locked.get(name, (None,))[0]
                if name not in outdated and installed and versions.older(installed, latest):
                    outdated[name] = {"name": name, "installed": installed, "wanted": None, "latest": latest,
                                      "sources": ["repo.packagist.org"]}
                if name in outdated:
                    item = outdated[name]
                    item["repository"] = repository
                    published, requires = packagist_releases(transport, name) or (None, {})
                    if versions.key(latest) == versions.key(item["latest"]):
                        item["requires"] = requires
                    if not item.get("wanted"):  # composer names none beyond a semver-safe update
                        item["wanted"] = versions.resolve_wanted(spec, CONSTRAINTS, item["latest"], lambda: published)
                    if "repo.packagist.org" not in item["sources"]:
                        item["sources"].append("repo.packagist.org")
        except OSError as e:
            notes.append("repo.packagist.org unreachable: %s" % e)
        try:
            pairs = [(n, v) for n, (v, _) in locked.items() if public(n) and v]
            from_osv = osv.query(transport, "Packagist", pairs)
            for item in advisories:  # an advisory OSV did not return for this version still gets its fix
                if not item["first_fixed"] and public(item["package"]) and str(item["advisory"]).startswith("GHSA-") \
                        and not any(o["advisory"] == item["advisory"] for o in from_osv):
                    details = osv.vuln_details(transport, item["advisory"])
                    if details:
                        item["first_fixed"] = osv.first_fixed(details, "Packagist", item["package"], item["installed"])
            advisories = osv.merge(advisories, from_osv)
        except OSError as e:
            notes.append("api.osv.dev unreachable: %s" % e)
            advisories = osv.merge(advisories, [])
    else:
        advisories = osv.merge(advisories, [])

    for name, item in sorted(outdated.items()):
        item.setdefault("repository", None)
        item["update"] = versions.update(item["installed"], item["latest"])
        item["dev"] = declared.get(name, (None, False))[1]
        result["outdated"].append(item)
    result["advisories"] = advisories
    return result
