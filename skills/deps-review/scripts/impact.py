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
product names pass the same privacy guard as every other request (transport.py). Stdlib only."""
import json
import os
import re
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

HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$")
BOLD_HEADING = re.compile(r"^\s*\*\*([^*]+)\*\*:?\s*$")
ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
MD_LINK = re.compile(r"\[([^\]]*)\]\(([^)\s]+)\)")
URL = re.compile(r"https?://[^\s)\]>\"'`]+")
RUNTIME = re.compile(r"\b(node(?:\.?js)?|deno|bun|php|python|ruby)\s*v?\d", re.I)
MEASURED = re.compile(r"\d+(?:\.\d+)?\s*(?:%|x\b|×|times\b|ms\b|µs\b|seconds?\b)", re.I)
IDENT = r"[A-Za-z_$\\][\w$\\]*"
SEP = r"(?:\.|::|->)"
API = re.compile(r"^%s?%s(?:%s%s)*$" % (SEP, IDENT, SEP, IDENT))
DOTTED = re.compile(r"(?<![\w$./\\-])[A-Za-z_$][\w$]*(?:(?:\.|::|->)[A-Za-z_$][\w$]*)+")
BENEFITS = ("security", "fix", "performance", "runtime")
COSTS = ("removed", "deprecated", "breaking")


# -- the changelog ---------------------------------------------------------------------------------------

def github(url):
    """(owner, repo) of a GitHub repository URL, or None."""
    match = re.match(r"https?://(?:www\.)?github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?(?:[/#?]|$)", url or "")
    return (match.group(1), match.group(2)) if match else None


def tag_version(tag, name):
    """The version a release tag names, or None when the tag belongs to another package of a monorepo."""
    match = re.search(r"(\d+(?:\.\d+)+(?:[-+][\w.-]+)?)$", tag or "")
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
        url = url.rstrip(".,;:")
        if re.search(r"/security/advisories/GHSA-|/advisories/GHSA-|nvd\.nist\.gov/vuln|osv\.dev/vulnerability", url):
            found.append((0, position, url))
        elif re.search(r"github\.com/[\w.-]+/[\w.-]+/(issues|pull)/\d+", url):
            found.append((1, position, url))
        elif re.search(r"github\.com/[\w.-]+/[\w.-]+/commit/[0-9a-f]{7,40}", url):
            found.append((2, position, url))

    masked = text
    for match in MD_LINK.finditer(text):
        keep(match.start(), match.group(2))
        masked = masked[:match.start()] + " " * (match.end() - match.start()) + masked[match.end():]
    for match in URL.finditer(masked):
        keep(match.start(), match.group(0))
    masked = URL.sub(lambda m: " " * len(m.group(0)), masked)
    for match in re.finditer(r"\bGHSA(?:-[23456789cfghjmpqrvwx]{4}){3}\b", masked):
        found.append((0, match.start(), "https://github.com/advisories/" + match.group(0)))
    for match in re.finditer(r"\bCVE-\d{4}-\d{4,}\b", masked):
        found.append((0, match.start(), "https://nvd.nist.gov/vuln/detail/" + match.group(0)))
    for match in re.finditer(r"(?<![\w/&#])#(\d+)\b", masked):
        found.append((1, match.start(), "%s/issues/%s" % (base, match.group(1))))
    for match in re.finditer(r"(?<![\w/#-])[0-9a-f]{7,40}(?![\w/-])", masked):
        if re.search(r"\d", match.group(0)) and re.search(r"[a-f]", match.group(0)):
            found.append((2, match.start(), "%s/commit/%s" % (base, match.group(0))))
    return [url for _, _, url in sorted(found)]


def clean(text):
    """A changelog line as a quote: markdown links reduced to their text, commit hashes around it dropped."""
    text = MD_LINK.sub(lambda m: m.group(1), text).replace("**", "")
    text = re.sub(r"^(?:`?[0-9a-f]{7,40}`?\s+|#\d+\s+)+", "", text.strip())
    text = re.sub(r"(?:\s+`?[0-9a-f]{7,40}`?)+$", "", text)
    text = " ".join(text.split())
    return text if len(text) <= 240 else text[:237].rsplit(" ", 1)[0] + "..."


def section_of(title):
    title = title.lower()
    if "breaking" in title:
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
    if section == "security" or re.search(r"\bsecurity\b|vulnerab|\bcve-\d|\bghsa-|prototype pollution|\bredos\b|"
                                          r"\bxss\b|injection", low):
        return "security"
    if section == "removed" or re.match(r"(remove[ds]?|drop(?:ped|s)?|delete[ds]?)\b", low):
        return "removed"
    if section == "deprecated" or re.search(r"(?<!non-)deprecat", low):
        return "deprecated"
    if section == "breaking" or re.search(r"\bbreaking\b", low):
        return "breaking"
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


def read_release(release, version, base):
    """(benefits, costs) of one release's notes."""
    benefits, costs = [], []
    section, fenced = None, False
    for raw in (release.get("body") or "").splitlines():
        if raw.strip().startswith("```"):
            fenced = not fenced
            continue
        heading = HEADING.match(raw) or (BOLD_HEADING.match(raw) if not ITEM.match(raw) else None)
        if fenced or not raw.strip():
            continue
        if heading:
            section = section_of(heading.group(1))
            continue
        text = ITEM.sub("", raw).strip()
        kind = classify(text, section)
        if kind is None:
            continue
        links = refs(text, base)
        quote = clean(text)
        if kind in COSTS:
            costs.append({"kind": kind, "version": version, "quote": quote,
                          "link": links[0] if links else release["html_url"], "apis": apis(text, "")})
            continue
        if kind in ("security", "fix") and not links:
            continue  # a fix with no issue, commit or advisory behind it
        if kind == "performance" and not MEASURED.search(text):
            continue  # a speed-up with no measurement
        benefits.append({"kind": kind, "version": version, "quote": quote,
                         "link": links[0] if links else release["html_url"], "source": release["html_url"]})
    return benefits, costs


# -- the code --------------------------------------------------------------------------------------------

def code_files(folder, module, root):
    """(path relative to root, lines) of every code file under folder, leaving out dependency and build
    folders, dot-folders and folders that hold a manifest of their own."""
    for here, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")
                         and not any(os.path.isfile(os.path.join(here, d, m)) for m in module.MANIFESTS))
        for name in sorted(files):
            path = os.path.join(here, name)
            if os.path.splitext(name)[1].lower() not in CODE or os.path.getsize(path) > MAX_FILE:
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
                                         "line": number, "text": line.strip()[:200], "quote": cost["quote"],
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
    if getattr(module, "PURL", None):
        hidden = {p["name"] for p in report["not_sent"]}
        index = purl_index(transport, cache)
        for dep in report["dependencies"]:
            if dep["name"] in hidden or transport.is_private(dep["name"]) or not dep.get("installed"):
                continue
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

def annotate(report, module, manifest, transport, cache):
    """Add impact to every outdated entry of report and support to report. cache lives for one run."""
    files = None
    for item in report["outdated"]:
        impact = item["impact"] = {"target": item["latest"], "benefits": [], "breaking": [], "evidence": [],
                                   "changelog": None, "notes": []}
        for adv in report["advisories"]:
            if adv["package"] == item["name"] and adv["first_fixed"] and adv["url"] \
                    and not versions.older(item["latest"], adv["first_fixed"]):
                impact["benefits"].append({"kind": "security", "version": adv["first_fixed"], "quote": adv["title"] or adv["advisory"],
                                           "link": adv["url"], "source": ", ".join(adv["sources"])})
        if not transport.http_allowed or transport.is_private(item["name"]):
            continue
        repo = github(item.get("repository"))
        if not repo:
            impact["notes"].append("changelog not read: %s" % ("%s is not on GitHub, read its changelog there" % item["repository"]
                                                               if item.get("repository") else "the registry gives no repository link"))
            continue
        base = "https://github.com/%s/%s" % repo
        if transport.carried_private("https://api.github.com/repos/%s/%s/releases" % repo):
            impact["notes"].append("changelog not read: the repository path carries a private name")
            continue
        found, problem, complete = releases(transport, repo[0], repo[1], item["name"], item["installed"], cache)
        if problem:
            impact["notes"].append("changelog not read: %s; the releases are at %s/releases" % (problem, base))
            continue
        target_pre = prerelease(item["latest"])
        chosen = []
        for release in found:
            version = tag_version(release.get("tag_name"), item["name"])
            if not version or release.get("draft") or ((release.get("prerelease") or prerelease(version)) and not target_pre):
                continue
            if versions.older(item["installed"], version) and not versions.older(item["latest"], version):
                chosen.append((versions.key(version), version, release))
        chosen.sort(key=lambda c: c[0])
        impact["changelog"] = {"source": "GitHub releases (gh api)", "link": base + "/releases",
                               "read": [version for _, version, _ in chosen]}
        if not chosen:
            impact["notes"].append("no GitHub release between %s and %s: read the changelog in %s"
                                   % (item["installed"], item["latest"], base))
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
            if files is None:
                files = list(code_files(os.path.dirname(manifest), module, transport.root))
            evidence = search(impact["breaking"], files)
            if len(evidence) > MAX_EVIDENCE:
                impact["notes"].append("%d uses of changed APIs found; the first %d are listed" % (len(evidence), MAX_EVIDENCE))
            impact["evidence"] = evidence[:MAX_EVIDENCE]
    report["support"] = []
    if not report["dependencies"]:
        return
    if transport.http_allowed:
        report["support"] = support(report, module, manifest, transport, cache)
    else:
        report["notes"].append("no changelog and no end-of-life dates: gh api and endoflife.date need the allow choice")
