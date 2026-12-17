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
PURL = "npm"  # package URL type: frameworks are matched against endoflife.date's pkg:npm/ identifiers
REGISTRY = "https://registry.npmjs.org"
PUBLIC = ("https://registry.npmjs.org/", "https://registry.yarnpkg.com/", "https://registry.npmjs.com/")
LOCKS = (("package-lock.json", "npm"), ("npm-shrinkwrap.json", "npm"), ("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"))
SECTIONS = (("dependencies", False), ("optionalDependencies", False), ("devDependencies", True))
VCS = ("git+", "git:", "git://", "github:", "gitlab:", "bitbucket:", "gist:")


def upgrade_command(manager, name, version):
    return {"pnpm": "pnpm add %s@%s", "yarn": "yarn add %s@%s"}.get(manager, "npm install %s@%s") % (name, version)


def runtimes(manifest, root):
    """The Node.js version the project declares: package.json engines.node, else .nvmrc or .node-version in
    the manifest's folder or a folder above it, up to root."""
    package = read_json(manifest)
    node = (package.get("engines") or {}).get("node") if isinstance(package.get("engines"), dict) else None
    if isinstance(node, str) and re.search(r"\d", node):
        return [{"product": "nodejs", "version": node.strip(), "declared_in": "%s engines.node" % rel(manifest, root)}]
    for here in list(folders(os.path.dirname(manifest), root))[:-1]:
        for name in (".nvmrc", ".node-version"):
            lines = [line.strip() for line in read_lines(os.path.join(here, name)) if line.strip()]
            if lines and re.match(r"v?\d", lines[0]):
                return [{"product": "nodejs", "version": lines[0], "declared_in": rel(os.path.join(here, name), root)}]
    return []


def rel(path, root):
    return os.path.relpath(path, root).replace(os.sep, "/")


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


def folders(folder, stop):
    """folder and each folder above it up to stop (the repository root), then the user's home."""
    while True:
        yield folder
        if os.path.normcase(folder) == os.path.normcase(stop) or os.path.dirname(folder) == folder:
            break
        folder = os.path.dirname(folder)
    yield os.path.expanduser("~")


def is_public(url):
    url = url.strip().strip("'\"").rstrip("/") + "/"
    return url.startswith(PUBLIC) or url.replace("http://", "https://", 1).startswith(PUBLIC)


def registry_config(folder, stop):
    """Scopes sent to a registry other than the public one, and whether the default registry is private:
    and whether every scoped package must stay home: ({scope}, bool, bool). Read from .npmrc (npm, pnpm),
    .yarnrc (yarn 1) and .yarnrc.yml (yarn 2+) in folder, every folder above it up to stop and the user's
    home, and from npm_config_registry. An npmScopes in .yarnrc.yml is never parsed: its presence alone
    keeps every scoped package home, so a layout this reader does not know cannot leak a name."""
    scopes, private_default, all_scoped = set(), False, False
    default = os.environ.get("npm_config_registry") or os.environ.get("NPM_CONFIG_REGISTRY")
    if default and not is_public(default):
        private_default = True
    for here in folders(folder, stop):
        for name, pattern in ((".npmrc", r"\s*(@[\w.-]+:)?registry\s*=\s*(\S+)"),
                              (".yarnrc", r'\s*"?(@[\w.-]+:)?registry"?\s+"?([^"\s]+)')):
            for line in read_lines(os.path.join(here, name)):
                match = re.match(pattern, line)
                if match and not is_public(match.group(2)):
                    if match.group(1):
                        scopes.add(match.group(1)[:-1])
                    else:
                        private_default = True
        yml = read_lines(os.path.join(here, ".yarnrc.yml"))
        scoped = any("npmScopes" in line for line in yml)
        all_scoped = all_scoped or scoped  # scopes there are not parsed: every scoped package stays home
        for line in yml:  # a server outside npmScopes, wherever it sits on the line, sets the default
            server = re.search(r"""npmRegistryServer["']?\s*:\s*["']?([^"'\s,}]+)""", line)
            nested = line[:1].isspace() or "{" in line
            if server and not is_public(server.group(1)) and not (scoped and nested):
                private_default = True
    return scopes, private_default, all_scoped


def read_lines(path):
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def runs_project_code(manager, folder, stop):
    """The project file that could make the package manager run the project's own code, or None. Fails
    closed: any pnpmfile, or the word pnpmfile in .npmrc, pnpm-workspace.yaml or package.json (pnpm 10
    has no --ignore-pnpmfile for outdated and audit); yarnPath or plugins anywhere in .yarnrc.yml, or
    yarn-path anywhere in .yarnrc."""
    for here in list(folders(folder, stop))[:-1]:
        if manager == "pnpm":
            for name in sorted(os.listdir(here)):
                if name.lower().startswith(".pnpmfile"):
                    return os.path.relpath(os.path.join(here, name), stop).replace(os.sep, "/")
            for name in (".npmrc", "pnpm-workspace.yaml", "package.json"):
                if any("pnpmfile" in line.lower() for line in read_lines(os.path.join(here, name))):
                    return "pnpmfile in %s" % name
        if manager == "yarn":
            for name, keys in ((".yarnrc.yml", ("yarnPath", "plugins")), (".yarnrc", ("yarn-path",))):
                text = "\n".join(read_lines(os.path.join(here, name))).lower()
                for key in keys:
                    if key.lower() in text:
                        return "%s in %s" % (key, name)
    return None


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
    if not resolved or is_public(resolved):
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
        section = re.split(r"\n(?=\S)", section, 1)[0]
        for block in re.split(r"\n(?=  \S)", section):
            header = block.strip().split("\n", 1)[0].rstrip(":").strip("'\"")
            match = re.match(r"/?(@?[^@/\s]+(?:/[^@/\s]+)?)[@/](.+)$", header)
            if not match:
                continue
            name, rest = match.group(1), match.group(2).split("(")[0]
            tarball = re.search(r"tarball:\s*([^,}\s]+)", block)
            reason = (resolved_reason({"resolved": tarball.group(1)}) if tarball
                      else "path" if re.search(r"directory:", block) or rest.startswith(("file:", "link:"))
                      else "vcs" if re.search(r"type: git|repo:", block)
                      else resolved_reason({"resolved": rest}) if rest.startswith(("http:", "https:")) else None)
            version = rest if re.match(r"\d", rest) and not reason else None
            found.setdefault(name, []).append((version, reason))
        return found
    for block in re.split(r"\n(?=\S)", text):
        header, _, body = block.partition("\n")
        first = header.split(",")[0].strip().strip('"').rstrip(":")
        name = first[:first.rfind("@")] if first.rfind("@") > 0 else ""
        version = re.search(r'^\s+version:?\s+"?([^"\s]+)', body, re.M)
        if not name or not version:
            continue
        resolved = re.search(r'^\s+resolved\s+"?([^"\s]+)', body, re.M)  # yarn 1
        resolution = re.search(r'^\s+resolution:\s+"?[^"\s]*?@(\w+:)?([^"\s]*)', body, re.M)  # yarn 2+
        reason = resolved_reason({"resolved": resolved.group(1)}) if resolved else None
        if resolution and resolution.group(1) not in (None, "npm:"):
            protocol = resolution.group(1)
            reason = ("workspace" if protocol == "workspace:" else "path" if protocol in ("file:", "portal:", "link:")
                      else "vcs" if protocol.startswith("git") or "#commit=" in resolution.group(2)
                      else resolved_reason({"resolved": protocol + resolution.group(2)}))
        found.setdefault(name, []).append((None if reason else version.group(1), reason))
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
    npmrc, private_default, all_scoped = registry_config(folder, root)
    reasons = {}
    for name in sorted(set(declared) | set(locked)):
        scope = name.split("/")[0] if name.startswith("@") else None
        spec = declared.get(name, (None, False))[0]
        reason = ("own scope" if scope in own else "private registry" if scope in npmrc
                  else "npmScopes in .yarnrc.yml" if scope and all_scoped
                  else spec_reason(spec) or next((r for _, r in locked.get(name, []) if r), None)
                  or ("private registry" if private_default else None))
        if reason:
            reasons[name] = reason
    transport.mark_private(reasons, own | npmrc)
    result["not_sent"] = [{"name": n, "reason": r} for n, r in sorted(reasons.items())]
    public = lambda name: name not in reasons and not transport.is_private(name)

    for name, (spec, dev) in sorted(declared.items()):
        result["dependencies"].append({"name": name, "declared": spec, "installed": first_version(locked, name), "dev": dev})

    # the package manager first, unless the project would make it run code of its own
    outdated, advisories = {}, []
    from_registry = not transport.commands_allowed  # latest versions from the registry instead
    project_code = runs_project_code(manager, folder, root) if transport.commands_allowed else None
    if project_code:
        from_registry = True
        notes.append("%s not run: %s would run the project's own code; latest versions come from the registry "
                     "and advisories from OSV" % (manager, project_code))
    elif transport.commands_allowed:
        commands = {"npm": (["npm", "outdated", "--json"], ["npm", "audit", "--json"]),
                    "pnpm": (["pnpm", "outdated", "--format", "json"], ["pnpm", "audit", "--json"]),
                    "yarn": (["yarn", "outdated", "--json"], ["yarn", "audit", "--json"])}[manager]
        env = {"YARN_IGNORE_PATH": "1"} if manager == "yarn" else None  # yarn 1 skips a yarn-path in .yarnrc
        if berry:
            commands = (None, ["yarn", "npm", "audit", "--json"])
            from_registry = True
            notes.append("yarn 2+ has no outdated command: latest versions come from the registry")
        if commands[0]:
            answer = transport.run(commands[0], folder, env)
            if answer is None:
                from_registry = True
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
        answer = transport.run(commands[1], folder, env)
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
        try:
            for name, (spec, dev) in sorted(declared.items()):
                if not public(name):
                    continue
                if name in outdated or from_registry:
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
