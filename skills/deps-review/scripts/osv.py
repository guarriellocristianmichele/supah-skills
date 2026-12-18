"""OSV (https://osv.dev), shared by every ecosystem: the advisories for exact package versions, and the
details of one advisory (first fixed version, link, severity). Only names and versions the caller has
already filtered as public reach this module; Transport refuses the rest. Stdlib only."""
import re

import versions

API = "https://api.osv.dev/v1"
BATCH = 1000  # OSV's limit of queries per querybatch request
SEVERITIES = ("critical", "high", "moderate", "low", "info", "unknown")


def query(transport, ecosystem, packages, cache):
    """Advisories for (name, version) pairs, one per pair and advisory, each with sources ["OSV"].
    ecosystem is OSV's name for it: npm, Packagist, PyPI. cache is the run's (see vuln_details)."""
    pairs = sorted({(n, v) for n, v in packages if n and v})
    found = []
    for start in range(0, len(pairs), BATCH):
        chunk = pairs[start:start + BATCH]
        body = {"queries": [{"package": {"name": n, "ecosystem": ecosystem}, "version": v} for n, v in chunk]}
        answer = transport.post_json(API + "/querybatch", body) or {}
        for (name, version), result in zip(chunk, answer.get("results", [])):
            for vuln in result.get("vulns") or []:
                details = vuln_details(transport, vuln["id"], cache)
                if details:
                    found.append(advisory(details, ecosystem, name, version))
    return found


def vuln_details(transport, vuln_id, cache):
    """The OSV record of one advisory, fetched once per run: cache is the dict the run passes to every audit."""
    key = ("osv", vuln_id)
    if key not in cache:
        cache[key] = transport.get_json("%s/vulns/%s" % (API, vuln_id))
    return cache[key]


def advisory(vuln, ecosystem, name, installed):
    return {
        "package": name,
        "installed": installed,
        "advisory": vuln["id"],
        "aliases": sorted(vuln.get("aliases") or []),
        "title": vuln.get("summary") or (vuln.get("details") or "").split("\n", 1)[0][:120],
        "url": link(vuln),
        "severity": severity(vuln),
        "first_fixed": first_fixed(vuln, ecosystem, name, installed),
        "sources": ["OSV"],
    }


def link(vuln):
    for ref in vuln.get("references") or []:
        if ref.get("type") == "ADVISORY" and "/advisories/" + vuln["id"] in ref.get("url", ""):
            return ref["url"]
    if vuln["id"].startswith("GHSA-"):
        return "https://github.com/advisories/" + vuln["id"]
    return "https://osv.dev/vulnerability/" + vuln["id"]


def severity(vuln):
    level = str((vuln.get("database_specific") or {}).get("severity") or "").lower()
    return {"medium": "moderate"}.get(level, level) if level in SEVERITIES + ("medium",) else "unknown"


def first_fixed(vuln, ecosystem, name, installed):
    """The lowest version that fixes the advisory and is newer than installed, from the affected ranges
    of this package; None when OSV names no fix."""
    fixed = []
    for affected in vuln.get("affected") or []:
        package = affected.get("package") or {}
        if package.get("ecosystem") != ecosystem or not same_name(ecosystem, package.get("name"), name):
            continue
        for rng in affected.get("ranges") or []:
            fixed += [e["fixed"] for e in rng.get("events") or [] if "fixed" in e]
    flavor = "npm" if ecosystem == "npm" else None  # npm's pre-releases follow SemVer precedence
    newer = [v for v in fixed if versions.older(installed, v, flavor)] if installed else fixed
    return min(newer, key=lambda v: versions.key(v, flavor)) if newer else None


def same_name(ecosystem, a, b):
    """PyPI names match after PEP 503 normalization (`PyJWT` is `pyjwt`); other ecosystems match exactly."""
    if ecosystem == "PyPI":
        a, b = (re.sub(r"[-_.]+", "-", n or "").lower() for n in (a, b))
    return a == b


def merge(first, second):
    """One advisory per package and advisory, whichever source reported it: matched by id or alias,
    sources joined in order, a missing field filled from the other."""
    merged = []
    for item in first + second:
        names = {item["advisory"], *item.get("aliases", [])}
        same = next((m for m in merged if m["package"] == item["package"]
                     and names & {m["advisory"], *m.get("aliases", [])}), None)
        if same is None:
            merged.append(dict(item, sources=list(item["sources"]), aliases=list(item.get("aliases", []))))
            continue
        same["sources"] += [s for s in item["sources"] if s not in same["sources"]]
        same["aliases"] = sorted(set(same["aliases"]) | (names - {same["advisory"]}))
        for field, value in item.items():
            if not same.get(field) or same.get(field) == "unknown":
                same[field] = value
    return sorted(merged, key=lambda a: (SEVERITIES.index(a["severity"]) if a["severity"] in SEVERITIES else 9,
                                         a["package"], a["advisory"]))


def fixed_from_range(text):
    """The first fixed version a vulnerable range implies: `<4.17.21` and `>=1.0.0 <4.17.21` give 4.17.21;
    `>=4.17.21` as a patched range gives the same. None when the range names no exclusive upper bound."""
    text = (text or "").strip()
    match = re.fullmatch(r"(?:.*\s)?<\s*([0-9][^\s|]*)", text) or re.fullmatch(r">=\s*([0-9][^\s|]*)", text)
    return match.group(1) if match else None
