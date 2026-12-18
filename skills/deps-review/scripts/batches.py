"""deps-review plan: the ledger's open findings ordered into batches that can each be applied and tested on
their own. Reads and writes only the ledger (findings.json, plan.json, plan.md). Stdlib only.

An upgrade moves one package of one manifest to one version and closes the findings that version settles:
- a package with advisories gets a security upgrade to the highest first fixed version within its installed
  major line, and when some advisory is fixed only in a later major, a second one to that version; either
  goes on to the latest version when the package is outdated and latest is in the same line, and then
  closes the outdated finding too;
- every outdated finding left gets an upgrade to its latest version.
Upgrades of one manifest that belong to one family (an npm scope, a Composer vendor, or one name and its
`name-` companions, such as react and react-dom) and go to the same version move together: a group. So do
two upgrades of one manifest when one's target version requires the other at versions its installed one
falls outside (the `requires` the audit read from the registry: a plugin's peer dependency on its host).

Batches, in this order:
1. security: per manifest, every group with a security upgrade that stays within its major line; then each
   group that needs a new major for its fix, alone; the most severe advisory first;
2. patch-minor: per manifest (so per ecosystem), every other group within its major line;
3. major: each other group with a major upgrade, alone.
A batch depends on the earlier batches that move one of its packages in the same manifest.

plan.json: {"next": <n>, "head", "date", "map": <issue ref or null>, "batches": [...], "left_out": [...]}.
A batch: id B<n> (never reused), kind, update, title, manifest, ecosystem, manager, audited (sha), severity,
upgrades [{package, from, to, update, findings}], findings, commands [{package, cwd, command}] (only those
safe_commands passes, here and whenever plan.json is read back), depends_on, status
(planned, done, failed: set by upgrade.py), issue (null, `#<n>` or the local file's path), issue_created (true only when deps-review
opened that issue itself, the one case where its state may settle findings). A re-plan keeps every batch with an issue
as it is, minus the findings no longer open or planned; an unpublished batch whose upgrades are unchanged
keeps its id."""
import datetime
import json
import os
import re
import shlex

import ecosystems
import versions
from ledger import SEVERITY_ORDER

KINDS = ("security", "patch-minor", "major")
UPDATES = ("patch", "minor", "major")
BATCHABLE = ("open", "planned")
SHELL_WORD = re.compile(r"[A-Za-z0-9@%+=:,./^<>~!_-]+")
CWD = re.compile(r"\.|[\w@.+~-]+(/[\w@.+~-]+)*")


def shell_safe(command):
    """Whether command is plain words a shell passes on unchanged: each word made of the characters names
    and versions use, written exactly as shlex.quote writes it. Checked whatever ecosystem built the
    command, since its package name and version come from files and answers the review does not control."""
    if not isinstance(command, str) or not command.isprintable():
        return False
    try:
        words = shlex.split(command)
    except ValueError:
        return False
    return bool(words) and all(SHELL_WORD.fullmatch(w) for w in words) and " ".join(map(shlex.quote, words)) == command


def safe_commands(commands):
    """The commands that may be shown to be run: shell-safe, in a plain relative folder. plan.json is a file
    on disk, so this runs again wherever stored commands are read back or printed."""
    return [c for c in commands if isinstance(c, dict) and isinstance(c.get("package"), str)
            and isinstance(c.get("cwd"), str) and CWD.fullmatch(c["cwd"]) and ".." not in c["cwd"].split("/")
            and shell_safe(c.get("command"))] if isinstance(commands, list) else []


def same(a, b):
    return versions.key(a) == versions.key(b)


def newer(a, b):
    """The newer of two versions."""
    return b if versions.older(a, b) else a


def update_kind(installed, target):
    return versions.update(installed, target) if not same(installed, target) else "patch"


def together(a, b):
    """Whether two packages of one manifest are released together, judged by name: one npm scope or
    Composer vendor, or a name and its `name-` companion."""
    if "/" in a and "/" in b:
        return a.split("/", 1)[0] == b.split("/", 1)[0]
    return "/" not in a + b and (a.startswith(b + "-") or b.startswith(a + "-"))


def constrains(a, b, flavors):
    """Whether upgrade a's target version needs upgrade b with it: the registry says a's target requires
    b's package (a peer dependency, a Composer require) at versions its installed one falls outside and
    b's target meets. A constraint that cannot be read counts as needing it."""
    requires = a.get("requires")
    spec = requires.get(b["package"]) if isinstance(requires, dict) else None
    if a["manifest"] != b["manifest"] or not isinstance(spec, str):
        return False
    flavor = flavors.get(a["first"].get("ecosystem"), "npm")
    return (not b["from"] or versions.satisfies(b["from"], spec, flavor) is not True) \
        and versions.satisfies(b["to"], spec, flavor) is not False


def worst(severities):
    known = [s for s in severities if s in SEVERITY_ORDER]
    return min(known, key=SEVERITY_ORDER.index) if known else None


# -- upgrades --------------------------------------------------------------------------------------------

def upgrades(findings):
    """Every upgrade the batchable findings ask for, and the advisories no version fixes yet."""
    advisories, outdated, left_out = {}, {}, []
    for f in findings:
        if versions.branch(f.get("installed")):
            left_out.append({"id": f["id"], "reason": "%s: installed from a branch, no version to upgrade from"
                             % (f.get("package") or f.get("name"))})
        elif f["finding"] == "advisory":
            if f["first_fixed"]:
                advisories.setdefault((f["manifest"], f["package"]), []).append(f)
            else:
                left_out.append({"id": f["id"], "reason": "%s: no fixed version yet" % f["package"]})
        else:
            outdated[(f["manifest"], f["name"])] = f
    found = []
    for (manifest, package), items in advisories.items():
        installed = items[0]["installed"] or "0"
        line = [a for a in items if versions.update(installed, a["first_fixed"]) != "major"]
        later = [a for a in items if a not in line]
        for part in (line, later):
            if not part:
                continue
            target = part[0]["first_fixed"]
            for a in part[1:]:
                target = newer(target, a["first_fixed"])
            unit = {"manifest": manifest, "package": package, "from": items[0]["installed"], "to": target,
                    "findings": [a["id"] for a in part], "security": True,
                    "severity": worst(a["severity"] for a in part), "first": items[0]}
            out = outdated.get((manifest, package))
            if out and not versions.older(out["latest"], target) and update_kind(target, out["latest"]) != "major":
                unit["to"] = out["latest"]
                unit["requires"] = out.get("requires")  # what the latest version asks of other packages
                unit["findings"].append(out["id"])
                del outdated[(manifest, package)]
            found.append(unit)
    for (manifest, package), out in outdated.items():
        found.append({"manifest": manifest, "package": package, "from": out["installed"], "to": out["latest"],
                      "findings": [out["id"]], "security": False, "severity": None, "first": out,
                      "requires": out.get("requires")})
    for unit in found:
        unit["update"] = update_kind(unit["from"] or "0", unit["to"])
    return found, left_out


def groups(units, flavors=None):
    """Upgrades that must move together, merged: same manifest, and either the same family and target
    version, or one's target constraining the other (flavors: ecosystem name -> its CONSTRAINTS)."""
    parent = list(range(len(units)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, a in enumerate(units):
        for j in range(i + 1, len(units)):
            b = units[j]
            if a["manifest"] == b["manifest"] and same(a["to"], b["to"]) and together(a["package"], b["package"]):
                parent[root(j)] = root(i)
    if flavors is not None:  # then the constraints, never joining two upgrades of one package in a group
        for i, a in enumerate(units):
            for j in range(len(units)):
                b = units[j]
                if i != j and root(i) != root(j) and constrains(a, b, flavors) and not (
                        {u["package"] for k, u in enumerate(units) if root(k) == root(i)}
                        & {u["package"] for k, u in enumerate(units) if root(k) == root(j)}):
                    parent[root(j)] = root(i)
    merged = {}
    for i, unit in enumerate(units):
        merged.setdefault(root(i), []).append(unit)
    return [sorted(g, key=lambda u: u["package"]) for g in merged.values()]


def draft_batches(units, manifests, flavors=None):
    """Batches without ids, in plan order."""
    order = {m: i for i, m in enumerate(manifests)}
    security_line, security_major, patch_minor, major = {}, [], {}, []
    for group in groups(units, flavors):
        secure = any(u["security"] for u in group)
        is_major = any(u["update"] == "major" for u in group)
        manifest = group[0]["manifest"]
        if secure and not is_major:
            security_line.setdefault(manifest, []).extend(group)
        elif secure:
            security_major.append(group)
        elif not is_major:
            patch_minor.setdefault(manifest, []).extend(group)
        else:
            major.append(group)
    rank = lambda group: (SEVERITY_ORDER.index(worst(u["severity"] for u in group) or "unknown"),
                          order.get(group[0]["manifest"], len(order)))
    security = [sorted(g, key=lambda u: u["package"]) for g in security_line.values()] + security_major
    out = [("security", g) for g in sorted(security, key=rank)]
    out += [("patch-minor", sorted(patch_minor[m], key=lambda u: u["package"]))
            for m in sorted(patch_minor, key=lambda m: order.get(m, len(order)))]
    out += [("major", g) for g in sorted(major, key=lambda g: (order.get(g[0]["manifest"], len(order)), g[0]["package"]))]
    return out


def describe(kind, group, modules):
    first = group[0]["first"]
    manifest, manager, ecosystem = first["manifest"], first["manager"], first["ecosystem"]
    update = max((u["update"] for u in group), key=UPDATES.index)
    if kind == "patch-minor":
        title = "patch and minor upgrades in %s" % manifest
    elif kind == "security" and update != "major":
        title = "security fixes in %s" % manifest
    elif len({(u["from"], u["to"]) for u in group}) > 1:  # moved together because one constrains the other
        title = "%s in %s" % (", ".join("%s %s -> %s" % (u["package"], u["from"] or "?", u["to"]) for u in group), manifest)
    else:
        title = "%s %s -> %s in %s" % (", ".join(u["package"] for u in group), group[0]["from"] or "?",
                                       group[0]["to"], manifest)
    module = modules.get(ecosystem)
    where = os.path.dirname(manifest) or "."
    commands = []
    for u in group:
        command = ecosystems.upgrade_command(module, manager, u["package"], u["to"]) if module else None
        if command:
            commands.append({"package": u["package"], "cwd": where, "command": command})
    commands = safe_commands(commands)
    return {"kind": kind, "update": update, "title": title, "manifest": manifest, "ecosystem": ecosystem,
            "manager": manager, "severity": worst(u["severity"] for u in group),
            "upgrades": [{"package": u["package"], "from": u["from"], "to": u["to"], "update": u["update"],
                          "findings": sorted(u["findings"])} for u in group],
            "findings": sorted(i for u in group for i in u["findings"]), "commands": commands}


def blockers(batch, earlier):
    """The earlier planned batches that move one of this batch's packages in its manifest, minus those
    another of them already depends on."""
    moved = {u["package"] for u in batch["upgrades"]}
    found = [b for b in earlier if b["status"] == "planned" and b["manifest"] == batch["manifest"]
             and moved & {u["package"] for u in b["upgrades"]}]
    reached = {d for b in found for d in b["depends_on"]}
    return [b["id"] for b in found if b["id"] not in reached]


def signature(batch):
    return json.dumps([batch["kind"], batch["manifest"], [(u["package"], u["to"]) for u in batch["upgrades"]]])


def number(batch_id):
    return int(batch_id[1:])


# -- the plan --------------------------------------------------------------------------------------------

def audited_shas(ledger):
    """manifest -> the commit its last audit read, from inventory.md."""
    shas = {}
    try:
        with open(ledger.path("inventory.md"), encoding="utf-8") as f:
            for line in f:
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                match = re.search(r"audited@(\w+)", line)
                if match and cells:
                    shas[cells[0]] = match.group(1)
    except FileNotFoundError:
        pass
    return shas


def make(ledger):
    """Write plan.json and plan.md from findings.json, set batched findings planned and the others open,
    and return the plan."""
    data = ledger.read_json("findings.json", None)
    old = ledger.read_json("plan.json", {"next": 1, "batches": [], "map": None})
    by_id = {f["id"]: f for f in data["findings"]}
    kept = []
    for batch in old["batches"]:
        if not batch.get("issue"):
            continue
        batch["findings"] = [i for i in batch["findings"] if by_id.get(i, {}).get("status") in BATCHABLE]
        for u in batch["upgrades"]:
            u["findings"] = [i for i in u["findings"] if i in batch["findings"]]
        gone = {u["package"] for u in batch["upgrades"] if not u["findings"]}
        if batch["findings"]:  # a done batch keeps its upgrades, for the map and the issue's history
            batch["upgrades"] = [u for u in batch["upgrades"] if u["package"] not in gone]
            batch["commands"] = [c for c in safe_commands(batch.get("commands")) if c["package"] not in gone]
        if not batch["findings"]:
            batch["status"] = "done"
        batch["commands"] = safe_commands(batch.get("commands"))
        kept.append(batch)
    held = {i for b in kept for i in b["findings"]}
    pending = [f for f in data["findings"] if f["status"] in BATCHABLE and f["id"] not in held]
    manifests = sorted({f["manifest"] for f in data["findings"]})
    units, left_out = upgrades(pending)
    modules = {m.NAME: m for m in ecosystems.load()}
    shas = audited_shas(ledger)
    reusable = {signature(b): b["id"] for b in old["batches"] if not b.get("issue")}
    next_id = old["next"]
    fresh = []
    flavors = {name: getattr(m, "CONSTRAINTS", "npm") for name, m in modules.items()}
    for kind, group in draft_batches(units, manifests, flavors):
        batch = describe(kind, group, modules)
        batch_id = reusable.pop(signature(batch), None)
        if batch_id is None:
            batch_id = "B%d" % next_id
            next_id += 1
        batch.update(id=batch_id, audited=shas.get(batch["manifest"]), depends_on=[], status="planned", issue=None)
        fresh.append(batch)
    batches = sorted(kept, key=lambda b: number(b["id"])) + fresh
    for i, batch in enumerate(batches):
        if batch in fresh:
            batch["depends_on"] = blockers(batch, batches[:i])
    planned = {i for b in batches if b["status"] == "planned" for i in b["findings"]}
    for f in data["findings"]:
        if f["id"] in planned:
            f["status"] = "planned"
        elif f["status"] == "planned":
            f["status"] = "open"
    plan = {"next": next_id, "head": ledger.head(), "date": datetime.date.today().isoformat(),
            "map": old.get("map"), "batches": batches, "left_out": left_out}
    ledger.write_json("findings.json", data)
    save(ledger, plan)
    return plan, data


def save(ledger, plan):
    ledger.write_json("plan.json", plan)
    ledger.write("plan.md", render(plan))


def render(plan):
    planned = [b for b in plan["batches"] if b["status"] == "planned"]
    failed = sum(b["status"] == "failed" for b in plan["batches"])
    lines = ["# deps-review plan @%s" % plan["head"], "",
             "Batches: %d planned, %d done, %s%d published; %d finding%s left out" % (
                 len(planned), sum(b["status"] == "done" for b in plan["batches"]),
                 "%d failed, " % failed if failed else "", sum(bool(b["issue"]) for b in plan["batches"]),
                 len(plan["left_out"]), "" if len(plan["left_out"]) == 1 else "s"),
             "Map: %s" % (plan.get("map") or "none"),
             "Next: B%d" % plan["next"], ""]
    for b in plan["batches"]:
        lines += ["## %s · %s · %s" % (b["id"], b["kind"], b["title"]),
                  "Manifest: %s (%s, %s), audited at %s" % (b["manifest"], b["ecosystem"], b["manager"], b["audited"] or "?"),
                  "Update: %s%s" % (b["update"], ", worst advisory %s" % b["severity"] if b["severity"] else ""),
                  "Upgrades:"]
        lines += ["- %s %s -> %s (%s): %s" % (u["package"], u["from"] or "?", u["to"], u["update"],
                                              ", ".join(u["findings"]) or "none left") for u in b["upgrades"]]
        lines += ["Findings: %s" % (", ".join(b["findings"]) or "none"),
                  "Commands: %s" % (" · ".join("`%s`%s" % (c["command"], "" if c["cwd"] == "." else " in " + c["cwd"])
                                               for c in safe_commands(b["commands"])) or "none"),
                  "Depends-on: %s" % (", ".join(b["depends_on"]) or "none"),
                  "Status: %s" % b["status"],
                  "Issue: %s" % (b["issue"] or "none"), ""]
    if plan["left_out"]:
        lines += ["## Left out", ""] + ["- %s: %s" % (x["id"], x["reason"]) for x in plan["left_out"]] + [""]
    return "\n".join(lines)
