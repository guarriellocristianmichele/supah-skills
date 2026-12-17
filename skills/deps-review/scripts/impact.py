"""Upgrade impact, shared by every ecosystem: what each upgrade brings and what it costs this code, and how
long the runtime and the frameworks keep their support. Every claim carries the link it comes from; a line
of a changelog that names no source is left out, so the report never invents a reason to upgrade.

  benefits   security fixes, bug fixes, measured performance and runtime support, quoted from the GitHub
             releases between the installed and the target version (read through `gh api`), plus the
             advisories the audit found that the target fixes
  breaking   the removed, deprecated and breaking changes those releases announce
  evidence   each API a breaking line names, found in the manifest's own code: file and line
  support    end-of-life dates of the runtime (from the ecosystem module's runtimes()) and of the
             frameworks among the dependencies (matched by package URL), from endoflife.date

Only public names reach a request: a private package gets no changelog, and the repository path and the
product names pass the same privacy guard as every other request (transport.py).

Release notes are third-party text. A link counts as a source only on an exact trusted host with a path of
a known shape (safe_link), quotes lose control and format characters and stay short, and every regex
runs on a capped body and capped lines, written so it cannot backtrack. Stdlib only."""
import json
import os
import re
import stat
import unicodedata
import urllib.parse

import versions

EOL_API = "https://endoflife.date/api/v1"
PAGE = 30  # releases per gh api page
PAGES = 3  # at most this many pages per repository
RELEASES_JQ = "[.[] | {tag_name, html_url, body, prerelease, draft}]"
SKIP_DIRS = {"node_modules", "vendor", "__pycache__", "venv", "bower_components", "dist", "build", "coverage"}
CODE = {".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts", ".cts", ".tsx", ".vue", ".svelte", ".astro",
        ".php", ".phtml", ".twig", ".py", ".pyi"}
MAX_FILE = 512 * 1024
MAX_EVIDENCE = 100  # per package; a longer list says so in a note
FILE_EXT = {"js", "mjs", "cjs", "ts", "json", "md", "yml", "yaml", "lock", "html", "css", "php", "py", "txt", "log",
            "io", "com", "org", "dev", "net", "toml", "cfg", "ini", "xml", "sh", "map"}
STOP = {"true", "false", "null", "none", "undefined", "this", "self", "default", "options", "string", "number",
        "object", "array", "function", "return", "import", "export", "require", "module", "exports", "value",
        "values", "name", "type", "data", "error", "main", "index", "class", "async", "await", "event"}

MAX_BODY = 100_000  # characters of one release's notes that are read
MAX_LINE = 1_000  # characters of one line that are read
HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.*)$")
BOLD_HEADING = re.compile(r"^\s*\*\*([^*]+)\*\*:?\s*$")
ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
MD_LINK = re.compile(r"\[([^\]]*)\]\(([^)\s]+)\)")
URL = re.compile(r"https?://[^\s)\]>\"'`]+")
RUNTIME = re.compile(r"\b(node(?:\.?js)?|deno|bun|php|python|ruby)\s*v?\d", re.I)
MEASURED = re.compile(r"(?<![\d.])\d+(?:\.\d+)?\s?(?:%|x\b|×|times\b|ms\b|µs\b|seconds?\b)", re.I)
IDENT = r"[A-Za-z_$\\][\w$\\]*"
SEP = r"(?:\.|::|->)"
API = re.compile(r"^%s?%s(?:%s%s)*$" % (SEP, IDENT, SEP, IDENT))
DOTTED = re.compile(r"(?<![\w$./\\-])[A-Za-z_$][\w$]*(?:(?:\.|::|->)[A-Za-z_$][\w$]*)+")
GHSA = r"GHSA(?:-[23456789cfghjmpqrvwx]{4}){3}"
SEGMENT = r"(?!\.{1,2}/)[\w.-]+"
TRUSTED = {  # host: the path shapes a source link may have there
    "github.com": [re.compile(p % {"s": SEGMENT, "ghsa": GHSA}) for p in (
        r"/%(s)s/%(s)s/(?:issues|pull)/\d+", r"/%(s)s/%(s)s/commit/[0-9a-f]{7,40}",
        r"/%(s)s/%(s)s/security/advisories/%(ghsa)s", r"/advisories/%(ghsa)s",
        r"/%(s)s/%(s)s/releases/tag/[\w.@%%+-]+")],
    "nvd.nist.gov": [re.compile(r"/vuln/detail/CVE-\d{4}-\d{4,}")],
    "osv.dev": [re.compile(r"/vulnerability/[\w.:-]+")],
}
BENEFITS = ("security", "fix", "performance", "runtime")
COSTS = ("removed", "deprecated", "breaking")


# -- the changelog ---------------------------------------------------------------------------------------

def safe_link(url):
    """url as https://host/path when its host is trusted and its path has a known shape, else None. Query,
    fragment, credentials and ports are refused or dropped, so a link cannot point anywhere else."""
    try:
        parts = urllib.parse.urlsplit((url or "").strip()[:MAX_LINE])
    except ValueError:
        return None
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("https", "http") or parts.netloc.lower() != host:
        return None  # credentials or a port in the URL
    host = host[4:] if host.startswith("www.") else host
    path = parts.path.rstrip("/")
    if any(p.fullmatch(path) for p in TRUSTED.get(host, [])):
        return "https://%s%s" % (host, path)
    return None


def github(url):
    """(owner, repo) of a GitHub repository URL, or None."""
    try:
        parts = urllib.parse.urlsplit((url or "").strip()[:MAX_LINE])
    except ValueError:
        return None
    if parts.scheme not in ("https", "http") or (parts.netloc or "").lower() not in ("github.com", "www.github.com"):
        return None
    segments = parts.path.strip("/").split("/")
    if len(segments) < 2:
        return None
    owner, repo = segments[0], segments[1][:-4] if segments[1].endswith(".git") else segments[1]
    if not all(re.fullmatch(r"[\w.-]+", p) and p.strip(".") for p in (owner, repo)):
        return None
    return owner, repo


def tag_version(tag, name):
    """The version a release tag names, or None when the tag belongs to another package of a monorepo."""
    tag = (tag or "")[:200]
    match = re.search(r"(\d+(?:\.\d+)+(?:[-+][\w.-]+)?)$", tag)
    if not match:
        return None
    prefix = re.sub(r"(^|[@/_-])[vV]$", r"\1", tag[:match.start()]).rstrip("@/-_").lower()
    if prefix and prefix not in (name.lower(), name.lower().split("/")[-1], "release", "version"):
        return None
    return match.group(1)


def prerelease(version):
    return bool(re.search(r"[A-Za-z]", version.split("+")[0]))


def releases(transport, owner, repo, name, installed, cache):
    """The repository's GitHub releases, newest first, read page by page until the installed version's
    release appears: (releases, problem or None, complete)."""
    key = (owner, repo, installed)
    if key in cache:
        return cache[key]
    found, problem, complete = [], None, False
    for page in range(1, PAGES + 1):
        answer = transport.gh_api("repos/%s/%s/releases?per_page=%d&page=%d" % (owner, repo, PAGE, page), RELEASES_JQ)
        if answer is None:
            problem = "gh is not installed"
            break
        code, out = answer
        try:
            items = json.loads(out or "null")
        except ValueError:
            items = None
        if code != 0 or not isinstance(items, list):
            problem = "gh api failed (exit %s): %s" % (code, " ".join((out or "").split())[:160])
            break
        found += items
        if len(items) < PAGE or any(tag_version(r.get("tag_name"), name) == installed for r in items):
            complete = True
            break
    cache[key] = (found, problem, complete)
    return cache[key]


def refs(text, base):
    """The links a changelog line gives as its source, best first: an advisory or CVE, then an issue or a
    pull request, then a commit. base is the repository URL, for `#123` and bare commit hashes."""
    found = []

    def keep(position, url):
        url = safe_link(url.rstrip(".,;:"))
        if not url or "/releases/tag/" in url:
            return
        rank = 0 if "/advisories/" in url or "nist.gov" in url or "osv.dev" in url else 1 if "/commit/" not in url else 2
        found.append((rank, position, url))

    masked = text
    for match in MD_LINK.finditer(text):
        keep(match.start(), match.group(2))
        masked = masked[:match.start()] + " " * (match.end() - match.start()) + masked[match.end():]
    for match in URL.finditer(masked):
        keep(match.start(), match.group(0))
    masked = URL.sub(lambda m: " " * len(m.group(0)), masked)
    for match in re.finditer(r"\b%s\b" % GHSA, masked):
        keep(match.start(), "https://github.com/advisories/" + match.group(0))
    for match in re.finditer(r"\bCVE-\d{4}-\d{4,7}\b", masked):
        keep(match.start(), "https://nvd.nist.gov/vuln/detail/" + match.group(0))
    for match in re.finditer(r"(?<![\w/&#])#(\d{1,9})\b", masked):
        keep(match.start(), "%s/issues/%s" % (base, match.group(1)))
    for match in re.finditer(r"(?<![\w/#-])[0-9a-f]{7,40}(?![\w/-])", masked):
        if re.search(r"\d", match.group(0)) and re.search(r"[a-f]", match.group(0)):
            keep(match.start(), "%s/commit/%s" % (base, match.group(0)))
    return [url for _, _, url in sorted(found)]


def plain(text, limit=240):
    """Third-party text made safe to print: whitespace collapsed, control and format characters (terminal
    escapes, bidirectional overrides, zero-width marks) removed, at most limit characters."""
    text = " ".join((text or "")[:MAX_LINE].split())
    text = "".join(c for c in text if unicodedata.category(c) not in ("Cc", "Cf"))
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 3].rsplit(" ", 1)[0] + "..."


def clean(text):
    """A changelog line as a quote: markdown links reduced to their text, commit hashes around it dropped."""
    words = MD_LINK.sub(lambda m: m.group(1), text).replace("**", "").split()
    hashes = re.compile(r"`?[0-9a-f]{7,40}`?|#\d+")
    while words and hashes.fullmatch(words[0]):
        words.pop(0)
    while words and re.fullmatch(r"`?[0-9a-f]{7,40}`?", words[-1]):
        words.pop()
    return plain(" ".join(words))


def section_of(title):
    title = title.lower()
    if re.search(r"\bbreak(?:ing|s)?\b|\bbc\b", title):  # "Breaking changes", "BC breaks"
        return "breaking"
    if "remov" in title:
        return "removed"
    if re.search(r"(?<!non-)deprecat", title):
        return "deprecated"
    if re.search(r"secur|vulnerab|\bcve", title):
        return "security"
    if "perf" in title:
        return "performance"
    if re.search(r"\bfix|\bbug", title):
        return "fix"
    if re.search(r"\b(docs?|documentation|chores?|tests?|testing|build|ci|dependenc\w*|deps|refactor\w*|internal|"
                 r"maintenance|misc\w*|tooling|style|releases?)\b", title):
        return "skip"
    return None


def classify(text, section):
    """The kind of a changelog line, or None for lines that are neither a benefit nor a cost."""
    low = text.lower()
    if section == "skip":
        return None
    if section in COSTS or re.search(r"\bbreaking\b|\bbc break", low):  # a breaking change is never a benefit
        if re.match(r"(remove[ds]?|drop(?:ped|s)?|delete[ds]?)\b", low):
            return "removed"
        return "deprecated" if re.search(r"(?<!non-)deprecat", low) else section if section in COSTS else "breaking"
    if section == "security" or re.search(r"\bsecurity\b|vulnerab|\bcve-\d|\bghsa-|prototype pollution|\bredos\b|"
                                          r"\bxss\b|injection", low):
        return "security"
    if re.match(r"(remove[ds]?|drop(?:ped|s)?|delete[ds]?)\b", low):
        return "removed"
    if re.search(r"(?<!non-)deprecat", low):
        return "deprecated"
    if section == "performance" or re.search(r"\bperf\b|performance|faster|speed|optimi[sz]", low):
        return "performance"
    if RUNTIME.search(text):
        return "runtime"
    if section == "fix" or re.search(r"\bfix(?:e[sd])?\b|\bbug\b", low):
        return "fix"
    return None


def apis(text, package):
    """The API names a breaking line names: code spans and qualified names, the left side of a rename."""
    left = re.split(r"\s(?:→|->|=>)\s", MD_LINK.sub(lambda m: m.group(1), text))[0]
    names = [(t, True) for t in re.findall(r"`([^`]+)`", left)]
    plain = URL.sub(" ", re.sub(r"`[^`]*`", " ", left))
    names += [(t, False) for t in DOTTED.findall(plain)]
    found = []
    for name, quoted in names:
        name = re.sub(r"[\[(].*$", "", name.strip()).rstrip(".:")
        if not API.match(name):
            continue
        parts = [p for p in re.split(SEP, name) if p]
        if len(parts) > 1 and parts[-1].lower() in FILE_EXT:
            continue
        if not quoted and min(len(p) for p in parts) < 2:
            continue
        if len(parts) == 1 and not re.match(SEP, name) and (len(name) < 4 or name.lower() in STOP):
            continue
        if name.lower() in (package.lower(), package.lower().split("/")[-1]):
            continue
        if name not in found:
            found.append(name)
    return found


LABEL = re.compile(r"^\s*([^\s:][^:]{0,60}):\s*$")  # a line of its own like "Noteworthy BC Breaks:"


def units(body):
    """The release notes as (heading title or None, text): each heading, and each bullet or paragraph with
    its wrapped lines joined, so a sentence is classified whole and never from a continuation line. A
    paragraph of one short line ending in a colon heads what follows, as a heading does. Fenced code is
    skipped; a joined unit is capped like a line."""
    found, current, fenced = [], None, False

    def close():
        if current is not None:
            text = " ".join(current[1])[:MAX_LINE]
            label = LABEL.match(text) if not current[0] and len(current[1]) == 1 else None
            found.append((label.group(1), None) if label else (None, text))

    for raw in (body or "")[:MAX_BODY].splitlines():
        raw = raw[:MAX_LINE]
        if raw.strip().startswith("```"):
            fenced = not fenced
            close()
            current = None
            continue
        if fenced:
            continue
        if not raw.strip():
            close()
            current = None
            continue
        item = ITEM.match(raw)
        heading = HEADING.match(raw) or (BOLD_HEADING.match(raw) if not item else None)
        if heading:
            close()
            current = None
            found.append((heading.group(1).rstrip("# \t"), None))
        elif item or current is None:
            close()
            current = (bool(item), [ITEM.sub("", raw).strip()])
        else:  # a wrapped line of the bullet or paragraph above
            current[1].append(raw.strip())
    close()
    return found


def read_release(release, version, base):
    """(benefits, costs) of one release's notes, read bullet by bullet and paragraph by paragraph."""
    benefits, costs = [], []
    page = safe_link(release.get("html_url")) or base + "/releases"
    section = None
    for title, text in units(release.get("body")):
        if title is not None:
            section = section_of(title)
            continue
        kind = classify(text, section)
        if kind is None:
            continue
        links = refs(text, base)
        quote = clean(text)
        if kind in COSTS:
            costs.append({"kind": kind, "version": version, "quote": quote,
                          "link": links[0] if links else page, "apis": apis(text, "")})
            continue
        if kind in ("security", "fix") and not links:
            continue  # a fix with no issue, commit or advisory behind it
        if kind == "performance" and not MEASURED.search(text):
            continue  # a speed-up with no measurement
        benefits.append({"kind": kind, "version": version, "quote": quote,
                         "link": links[0] if links else page, "source": page})
    return benefits, costs


# -- the code --------------------------------------------------------------------------------------------

def linked(path):
    """Whether path is a symlink or, on Windows, a junction (os.path.isjunction is Python 3.12+)."""
    if os.path.islink(path):
        return True
    if hasattr(os.path, "isjunction"):
        return os.path.isjunction(path)
    try:
        return bool(getattr(os.lstat(path), "st_reparse_tag", 0) == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", -1))
    except OSError:
        return True


def inside(path, top):
    real = os.path.normcase(os.path.realpath(path))
    return real == top or real.startswith(top.rstrip(os.sep) + os.sep)


def code_files(folder, module, root):
    """(path relative to root, lines) of every code file under folder, leaving out dependency and build
    folders, dot-folders and folders that hold a manifest of their own. Never follows a link: a linked
    file or folder, or any path that resolves outside root, is skipped, so the search reads nothing
    the project points at elsewhere on the machine."""
    top = os.path.normcase(os.path.realpath(root))
    if linked(folder) or not inside(folder, top):
        return
    for here, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")
                         and not linked(os.path.join(here, d)) and inside(os.path.join(here, d), top)
                         and not any(os.path.isfile(os.path.join(here, d, m)) for m in module.MANIFESTS))
        for name in sorted(files):
            path = os.path.join(here, name)
            if os.path.splitext(name)[1].lower() not in CODE or linked(path) or not inside(path, top) \
                    or os.path.getsize(path) > MAX_FILE:
                continue
            with open(path, encoding="utf-8", errors="replace") as f:
                yield os.path.relpath(path, root).replace(os.sep, "/"), f.read().splitlines()


def pattern(api):
    if re.match(SEP, api):
        return re.compile(re.escape(api) + r"(?![\w$])")
    before = r"(?<![\w$.\\])" if re.search(SEP, api) else r"(?<![\w$\\])"
    return re.compile(before + re.escape(api) + r"(?![\w$])")


def search(costs, files):
    """One evidence entry per API, file and line."""
    evidence, seen = [], set()
    for cost in costs:
        for api in cost["apis"]:
            regex = pattern(api)
            for path, lines in files:
                for number, line in enumerate(lines, 1):
                    if (api, path, number) not in seen and regex.search(line):
                        seen.add((api, path, number))
                        evidence.append({"api": api, "change": cost["kind"], "version": cost["version"], "file": path,
                                         "line": number, "text": plain(line, 200), "quote": cost["quote"],
                                         "link": cost["link"]})
    return evidence


# -- end of life -----------------------------------------------------------------------------------------

def purl_index(transport, cache):
    """{package URL, lower case: endoflife.date product} for every package endoflife.date tracks."""
    if "purl" not in cache:
        answer = transport.get_json(EOL_API + "/identifiers/purl/") or {}
        index = {}
        for entry in answer.get("result") or []:
            identifier = re.sub(r"[?@#].*$", "", entry.get("identifier", ""))
            index.setdefault(identifier.lower(), (entry.get("product") or {}).get("name"))
        cache["purl"] = index
    return cache["purl"]


def product(transport, name, cache):
    key = "product:" + name
    if key not in cache:
        cache[key] = (transport.get_json("%s/products/%s/" % (EOL_API, urllib.parse.quote(name))) or {}).get("result")
    return cache[key]


def cycle_of(data, version):
    """The release cycle of data that version belongs to: the longest cycle name it starts with."""
    match = re.search(r"\d+(?:\.\d+)*", version or "")
    if not match:
        return None
    number = match.group(0)
    fits = [r for r in data.get("releases") or [] if number == r["name"] or number.startswith(r["name"] + ".")]
    return max(fits, key=lambda r: len(r["name"]), default=None)


def support(report, module, manifest, transport, cache):
    runtimes = getattr(module, "runtimes", None)
    wanted = [dict(r, kind="runtime") for r in (runtimes(manifest, transport.root) if runtimes else [])]
    hidden = {p["name"] for p in report["not_sent"]}
    public = [d for d in report["dependencies"]
              if d["name"] not in hidden and not transport.is_private(d["name"]) and d.get("installed")]
    if getattr(module, "PURL", None) and public:  # nothing public, no request at all
        index = purl_index(transport, cache)
        for dep in public:
            purl = getattr(module, "purl", None)
            name = purl(dep["name"]) if purl else "pkg:%s/%s" % (module.PURL, urllib.parse.quote(dep["name"], safe="/"))
            if index.get(name.lower()):
                wanted.append({"product": index[name.lower()], "kind": "framework", "version": dep["installed"],
                               "declared_in": os.path.relpath(manifest, transport.root).replace(os.sep, "/")})
    found = []
    for entry in wanted:
        data = product(transport, entry["product"], cache)
        release = cycle_of(data or {}, entry["version"])
        if not release:
            report["notes"].append("endoflife.date has no %s release cycle for %s" % (entry["product"], entry["version"]))
            continue
        latest = data["releases"][0]
        found.append(dict(entry, cycle=release["name"], released=release.get("releaseDate"),
                          support_until=release.get("eoasFrom"), eol=release.get("eolFrom"), ended=bool(release.get("isEol")),
                          latest_cycle=latest["name"], latest=(latest.get("latest") or {}).get("name"),
                          link=(data.get("links") or {}).get("html") or "https://endoflife.date/" + entry["product"],
                          source="endoflife.date"))
    return found


# -- the whole manifest ----------------------------------------------------------------------------------

def upgrade(item, target, report, module, manifest, transport, cache):
    """The impact of moving item (an outdated entry or a dependency with its repository) from its installed
    version to target: benefits, announced breaking changes, the evidence of those in the manifest's code."""
    impact = {"target": target, "benefits": [], "breaking": [], "evidence": [], "changelog": None, "notes": []}
    for adv in report["advisories"]:
        link = safe_link(adv["url"])
        if adv["package"] == item["name"] and adv["first_fixed"] and link \
                and not versions.older(target, adv["first_fixed"]):
            impact["benefits"].append({"kind": "security", "version": adv["first_fixed"],
                                       "quote": plain(adv["title"] or adv["advisory"]), "link": link,
                                       "source": ", ".join(adv["sources"])})
    if not transport.http_allowed or transport.is_private(item["name"]):
        return impact
    repo = github(item.get("repository"))
    if not repo:
        impact["notes"].append("changelog not read: %s" % ("%s is not on GitHub, read its changelog there" % item["repository"]
                                                           if item.get("repository") else "the registry gives no repository link"))
        return impact
    base = "https://github.com/%s/%s" % repo
    if transport.carried_private("https://api.github.com/repos/%s/%s/releases" % repo):
        impact["notes"].append("changelog not read: the repository path carries a private name")
        return impact
    found, problem, complete = releases(transport, repo[0], repo[1], item["name"], item["installed"], cache)
    if problem:
        impact["notes"].append("changelog not read: %s; the releases are at %s/releases" % (problem, base))
        return impact
    target_pre = prerelease(target)
    chosen = []
    for release in found:
        version = tag_version(release.get("tag_name"), item["name"])
        if not version or release.get("draft") or ((release.get("prerelease") or prerelease(version)) and not target_pre):
            continue
        if versions.older(item["installed"], version) and not versions.older(target, version):
            chosen.append((versions.key(version), version, release))
    chosen.sort(key=lambda c: c[0])
    impact["changelog"] = {"source": "GitHub releases (gh api)", "link": base + "/releases",
                           "read": [version for _, version, _ in chosen], "complete": bool(chosen) and complete}
    if not chosen:
        impact["notes"].append("no GitHub release between %s and %s: read the changelog in %s"
                               % (item["installed"], target, base))
    elif not complete:
        impact["notes"].append("changelog read back to %s only (%d pages of releases); the rest is at %s/releases"
                               % (chosen[0][1], PAGES, base))
    for _, version, release in chosen:
        benefits, costs = read_release(release, version, base)
        impact["benefits"] += benefits
        for cost in costs:
            cost["apis"] = [a for a in cost["apis"] if a.lower() not in (item["name"].lower(), item["name"].lower().split("/")[-1])]
        impact["breaking"] += costs
    if any(c["apis"] for c in impact["breaking"]):
        if ("files", manifest) not in cache:  # read once per manifest and run
            cache["files", manifest] = list(code_files(os.path.dirname(manifest), module, transport.root))
        evidence = search(impact["breaking"], cache["files", manifest])
        if len(evidence) > MAX_EVIDENCE:
            impact["notes"].append("%d uses of changed APIs found; the first %d are listed" % (len(evidence), MAX_EVIDENCE))
        impact["evidence"] = evidence[:MAX_EVIDENCE]
    return impact


def annotate(report, module, manifest, transport, cache):
    """Add impact to every outdated entry of report and support to report. cache lives for one run."""
    for item in report["outdated"]:
        item["impact"] = upgrade(item, item["latest"], report, module, manifest, transport, cache)
    report["support"] = []
    if not report["dependencies"]:
        return
    if transport.http_allowed:
        report["support"] = support(report, module, manifest, transport, cache)
    else:
        report["notes"].append("no changelog and no end-of-life dates: gh api and endoflife.date need the allow choice")
