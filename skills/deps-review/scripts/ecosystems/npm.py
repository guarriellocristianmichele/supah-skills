"""npm, pnpm and yarn projects: package.json with package-lock.json, npm-shrinkwrap.json, pnpm-lock.yaml or
yarn.lock. The package manager's own outdated and audit commands come first; the npm registry fills in
repository links (and latest versions when the manager cannot say), OSV the advisories it misses and the
first fixed versions. Stdlib only."""
import json
import os
import re
import urllib.parse

import osv
import versions
from ecosystems import report as empty_report

NAME = "npm"
MANIFESTS = ("package.json",)
COMMANDS = ("npm outdated --json", "npm audit --json", "or the pnpm and yarn equivalents")
HOSTS = ("registry.npmjs.org",)
REGISTRY = "https://registry.npmjs.org"
PUBLIC = ("https://registry.npmjs.org/", "https://registry.yarnpkg.com/", "https://registry.npmjs.com/")
LOCKS = (("package-lock.json", "npm"), ("npm-shrinkwrap.json", "npm"), ("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"))
SECTIONS = (("dependencies", False), ("optionalDependencies", False), ("devDependencies", True))
VCS = ("git+", "git:", "git://", "github:", "gitlab:", "bitbucket:", "gist:")


def upgrade_command(manager, name, version):
    return {"pnpm": "pnpm add %s@%s", "yarn": "yarn add %s@%s"}.get(manager, "npm install %s@%s") % (name, version)


# -- reading the project ----------------------------------------------------------------------------------

def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def find_lock(folder, stop):
    """The nearest lockfile at or above folder, up to stop (the repository root): (path, manager)."""
    while True:
        for name, manager in LOCKS:
            if os.path.isfile(os.path.join(folder, name)):
                return os.path.join(folder, name), manager
        if os.path.normcase(folder) == os.path.normcase(stop) or os.path.dirname(folder) == folder:
            return None, "npm"
        folder = os.path.dirname(folder)


def npmrc_scopes(folder, stop):
    """Scopes .npmrc sends to a registry other than the public one, and whether the default registry is
    private: ({scope}, bool). Read from folder up to stop."""
    scopes, private_default = set(), False
    while True:
        path = os.path.join(folder, ".npmrc")
        if os.path.isfile(path):
            with open(path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    match = re.match(r"\s*(@[\w.-]+:)?registry\s*=\s*(\S+)", line)
                    if match and not match.group(2).rstrip("/").startswith(tuple(p.rstrip("/") for p in PUBLIC)):
                        if match.group(1):
                            scopes.add(match.group(1)[:-1])
                        else:
                            private_default = True
        if os.path.normcase(folder) == os.path.normcase(stop) or os.path.dirname(folder) == folder:
            return scopes, private_default
        folder = os.path.dirname(folder)


def spec_reason(spec):
    """Why a declared version spec points outside the public registry, or None."""
    spec = (spec or "").strip()
    if spec.startswith(("file:", "link:", "portal:", "./", "../", "/", "~/")):
        return "path"
    if spec.startswith("workspace:"):
        return "workspace"
    if spec.startswith(VCS) or re.fullmatch(r"[\w.-]+/[\w.-]+(#\S*)?", spec):
        return "vcs"
    if spec.startswith(("http:", "https:")):
        return "url"
    if spec.startswith("npm:"):
        return "alias"
    return None


def resolved_reason(entry):
    if entry.get("link"):
        return "path"
    resolved = entry.get("resolved") or ""
    if not resolved or resolved.startswith(PUBLIC):
        return None
    if resolved.startswith(VCS) or resolved.startswith(("ssh:", "git@")):
        return "vcs"
    if resolved.startswith("file:") or not re.match(r"\w+:", resolved):
        return "path"
    return "private registry"


def locked_npm(lock):
    """package-lock.json or npm-shrinkwrap.json: {name: [(version, reason)]} over the whole tree."""
    found = {}
    for key, entry in (lock.get("packages") or {}).items():
        if "node_modules/" not in key:
            continue
        name = entry.get("name") or key.rsplit("node_modules/", 1)[1]
        found.setdefault(name, []).append((entry.get("version"), resolved_reason(entry)))
    if not found:  # lockfileVersion 1

        def walk(deps):
            for name, entry in (deps or {}).items():
                version = entry.get("version") or ""
                reason = resolved_reason(entry) or spec_reason(version)
                found.setdefault(name, []).append((None if reason else version, reason))
                walk(entry.get("dependencies"))

        walk(lock.get("dependencies"))
    return found


def locked_text(path, manager):
    """pnpm-lock.yaml or yarn.lock, read line by line: {name: [(version, reason)]}."""
    found = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    if manager == "pnpm":
        section = text.split("\npackages:", 1)[1] if "\npackages:" in text else ""
        for match in re.finditer(r"^  '?/?(@?[^@\s/']+(?:/[^@\s/']+)?)[@/](\d[^:(\s']*)", section, re.M):
            found.setdefault(match.group(1), []).append((match.group(2), None))
        return found
    for block in re.split(r"\n(?=\S)", text):
        header, _, body = block.partition("\n")
        first = header.split(",")[0].strip().strip('"').rstrip(":")
        name = first[:first.rfind("@")] if first.rfind("@") > 0 else ""
        version = re.search(r'^\s+version:?\s+"?([^"\s]+)', body, re.M)
        if not name or not version:
            continue
        resolved = re.search(r'^\s+resolved\s+"?([^"\s]+)', body, re.M)
        found.setdefault(name, []).append((version.group(1), resolved_reason({"resolved": resolved.group(1)}) if resolved else None))
    return found


# -- package manager output -------------------------------------------------------------------------------

def json_lines(text):
    """Parse output that is one JSON document, or one per line (yarn)."""
    try:
        return [json.loads(text)]
    except ValueError:
        out = []
        for line in text.splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
        return out


def outdated_entries(manager, docs):
    """(name, current, wanted, latest) from npm, pnpm or yarn classic outdated output."""
    for doc in docs:
        if not isinstance(doc, dict):
            continue
        if doc.get("type") == "table":  # yarn classic
            head = [h.lower() for h in doc["data"]["head"]]
            for row in doc["data"]["body"]:
                cells = dict(zip(head, row))
                yield cells.get("package"), cells.get("current"), cells.get("wanted"), cells.get("latest")
            continue
        if "error" in doc:
            continue
        for name, entry in doc.items():
            for item in entry if isinstance(entry, list) else [entry]:
                if isinstance(item, dict):
                    yield name, item.get("current"), item.get("wanted"), item.get("latest")


def audit_entries(manager, docs, locked):
    """Advisories from npm audit (report version 2), npm 6 and pnpm audit, yarn classic audit."""
    found = []

    def legacy(adv):  # npm 6, pnpm, yarn classic
        name = adv.get("module_name")
        url = adv.get("url") or ""
        ghsa = adv.get("github_advisory_id") or re.search(r"GHSA-[\w-]+", url)
        installed = [f.get("version") for f in adv.get("findings") or [] if f.get("version")]
        for version in sorted(set(installed)) or [first_version(locked, name)]:
            found.append(entry(name, version, ghsa if isinstance(ghsa, str) else ghsa.group(0) if ghsa else
                               "npm-%s" % adv.get("id"), adv.get("cves") or [], adv.get("title"), url,
                               adv.get("severity"), osv.fixed_from_range(adv.get("patched_versions"))))

    def entry(name, installed, adv_id, aliases, title, url, level, fixed):
        return {"package": name, "installed": installed, "advisory": adv_id, "aliases": sorted(aliases),
                "title": title or "", "url": url or "", "severity": (level or "unknown").lower(),
                "first_fixed": fixed, "sources": ["%s audit" % manager]}

    for doc in docs:
        if not isinstance(doc, dict):
            continue
        if doc.get("type") == "auditAdvisory":
            legacy(doc["data"]["advisory"])
        for adv in (doc.get("advisories") or {}).values():
            legacy(adv)
        for vuln in (doc.get("vulnerabilities") or {}).values() if doc.get("auditReportVersion") == 2 else []:
            for via in vuln.get("via") or []:
                if not isinstance(via, dict):
                    continue  # a package that is vulnerable only through another one
                match = re.search(r"GHSA-[\w-]+", via.get("url") or "")
                name = via.get("name") or vuln["name"]
                found.append(entry(name, first_version(locked, name), match.group(0) if match else "npm-%s" % via.get("source"),
                                   [], via.get("title"), via.get("url"), via.get("severity"), osv.fixed_from_range(via.get("range"))))
    return found


def first_version(locked, name):
    return next((v for v, _ in locked.get(name, []) if v), None)


def error_of(docs, code):
    for doc in docs:
        if isinstance(doc, dict) and isinstance(doc.get("error"), dict):
            return ("%s %s" % (doc["error"].get("code", ""), doc["error"].get("summary", ""))).strip()
    return "exit %s with no JSON output" % code if not docs else None


def repository(meta):
    repo = (meta or {}).get("repository")
    url = repo.get("url") if isinstance(repo, dict) else repo
    if not url:
        return None
    url = re.sub(r"^git\+", "", url.strip())
    url = re.sub(r"^(ssh://git@|git://|git@)", "https://", url)
    url = re.sub(r"^github:", "https://github.com/", url)
    if re.fullmatch(r"[\w.-]+/[\w.-]+", url):
        url = "https://github.com/" + url
    url = url.replace("github.com:", "github.com/")
    return re.sub(r"\.git$", "", url.split("#")[0])


def registry_latest(transport, name):
    return transport.get_json("%s/%s/latest" % (REGISTRY, urllib.parse.quote(name, safe="@")))


# -- the audit --------------------------------------------------------------------------------------------

def audit(manifest, transport):
    folder = os.path.dirname(manifest)
    root = transport.root
    package = read_json(manifest)
    lock_path, manager = find_lock(folder, root)
    result = empty_report(manager)
    notes = result["notes"]

    declared = {}
    for section, dev in SECTIONS:
        for name, spec in (package.get(section) or {}).items():
            declared[name] = (spec, dev)
    if not declared:
        notes.append("no dependencies declared")
        return result

    locked = {}
    if lock_path is None:
        notes.append("no lockfile: installed versions come from the package manager alone")
    elif lock_path.endswith(".json"):
        locked = locked_npm(read_json(lock_path))
    else:
        locked = locked_text(lock_path, manager)
    with open(lock_path, encoding="utf-8", errors="replace") if lock_path else open(os.devnull) as f:
        berry = manager == "yarn" and "__metadata:" in f.read(4096)

    # privacy: what never leaves the machine
    own = {n.split("/")[0] for n in [package.get("name") or ""] if n.startswith("@")}
    npmrc, private_default = npmrc_scopes(folder, root)
    reasons = {}
    for name in sorted(set(declared) | set(locked)):
        scope = name.split("/")[0] if name.startswith("@") else None
        spec = declared.get(name, (None, False))[0]
        reason = ("own scope" if scope in own else "private registry" if scope in npmrc
                  else spec_reason(spec) or next((r for _, r in locked.get(name, []) if r), None)
                  or ("private registry" if private_default else None))
        if reason:
            reasons[name] = reason
    transport.mark_private(reasons, own | npmrc)
    result["not_sent"] = [{"name": n, "reason": r} for n, r in sorted(reasons.items())]
    public = lambda name: name not in reasons and not transport.is_private(name)

    for name, (spec, dev) in sorted(declared.items()):
        result["dependencies"].append({"name": name, "declared": spec, "installed": first_version(locked, name), "dev": dev})

    # the package manager first
    outdated, advisories = {}, []
    if transport.commands_allowed:
        commands = {"npm": (["npm", "outdated", "--json"], ["npm", "audit", "--json"]),
                    "pnpm": (["pnpm", "outdated", "--format", "json"], ["pnpm", "audit", "--json"]),
                    "yarn": (["yarn", "outdated", "--json"], ["yarn", "audit", "--json"])}[manager]
        if berry:
            commands = (None, ["yarn", "npm", "audit", "--json"])
            notes.append("yarn 2+ has no outdated command: latest versions come from the registry")
        if commands[0]:
            answer = transport.run(commands[0], folder)
            if answer is None:
                notes.append("%s is not installed: latest versions come from the registry" % manager)
            else:
                docs = json_lines(answer[1])
                problem = error_of(docs, answer[0])
                if problem:
                    notes.append("%s failed: %s" % (" ".join(commands[0]), problem))
                for name, current, wanted, latest in outdated_entries(manager, docs):
                    current = current or first_version(locked, name)
                    if name and current and latest and versions.older(current, latest):
                        outdated[name] = {"name": name, "installed": current, "wanted": wanted, "latest": latest,
                                          "sources": ["%s outdated" % manager]}
        answer = transport.run(commands[1], folder)
        if answer is None:
            notes.append("%s is not installed: advisories come from OSV alone" % manager)
        else:
            docs = json_lines(answer[1])
            advisories = audit_entries(manager, docs, locked)
            problem = None if advisories else error_of(docs, answer[0])
            if problem:
                notes.append("%s failed: %s" % (" ".join(commands[1]), problem))
    else:
        notes.append("network choice offline: no package manager command, no request; dependencies listed as declared")

    # then the direct calls, for public packages only
    if transport.http_allowed:
        missing_latest = transport.commands_allowed is False or any("latest versions come from the registry" in n for n in notes)
        try:
            for name, (spec, dev) in sorted(declared.items()):
                if not public(name):
                    continue
                if name in outdated or missing_latest:
                    meta = registry_latest(transport, name)
                    if not meta:
                        continue
                    installed = first_version(locked, name)
                    if name not in outdated and installed and versions.older(installed, meta.get("version", "")):
                        outdated[name] = {"name": name, "installed": installed, "wanted": None,
                                          "latest": meta["version"], "sources": ["registry.npmjs.org"]}
                    if name in outdated:
                        outdated[name]["repository"] = repository(meta)
                        if "registry.npmjs.org" not in outdated[name]["sources"]:
                            outdated[name]["sources"].append("registry.npmjs.org")
        except OSError as e:
            notes.append("registry.npmjs.org unreachable: %s" % e)
        try:
            pairs = [(n, v) for n, entries in locked.items() if public(n) for v, _ in entries if v]
            from_osv = osv.query(transport, "npm", pairs)
            for item in advisories:  # an advisory OSV did not return for this version still gets its fix
                if not item["first_fixed"] and public(item["package"]) and item["advisory"].startswith("GHSA-") \
                        and not any(o["advisory"] == item["advisory"] for o in from_osv):
                    details = osv.vuln_details(transport, item["advisory"])
                    if details:
                        item["first_fixed"] = osv.first_fixed(details, "npm", item["package"], item["installed"])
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
