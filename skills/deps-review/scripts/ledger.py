"""The deps-review ledger: `.deps-review/` at the repository root, kept out of git through the local
exclude file. findings.json is the source of truth; findings.md, inventory.md and STATUS.md are written
from it for people and agents to read.

  network.json    the network choice: {"choice", "date"}
  inventory.md    | manifest | ecosystem | manager | status |, status audited@<sha>, failed:<reason> or pending
  findings.json   {"next": <n>, "findings": [...]}: every finding with id DEP-<nnn> (never reused), key,
                  finding (outdated or advisory), status (open, planned, fixed) and the report's fields
  findings.md     the same findings, one block each
  STATUS.md       at most 15 lines: last mode and HEAD, network choice, coverage, counts, next action
Stdlib only."""
import datetime
import json
import os
import subprocess

from transport import find_exe

FOLDER = ".deps-review"
ICASE = ":(icase)%s" % FOLDER  # .Deps-Review/ is the same folder on a case-insensitive checkout
SEVERITY_ORDER = ("critical", "high", "moderate", "low", "info", "unknown")


def git(root, *args):
    try:
        done = subprocess.run([find_exe("git"), *args], cwd=root, capture_output=True, text=True, encoding="utf-8")
    except FileNotFoundError:
        return None
    return done.stdout.strip() if done.returncode == 0 else None


class Ledger:
    def __init__(self, root):
        self.root = root
        self.dir = os.path.join(root, FOLDER)

    def path(self, name):
        return os.path.join(self.dir, name)

    def verified(self):
        """Whether git confirmed that the ledger is untracked. Without git, or outside a repository, it
        cannot, and a stored network choice is not used."""
        if not hasattr(self, "_verified"):
            self._verified = git(self.root, "ls-files", "--", ICASE) == ""
        return self._verified

    def untrusted(self):
        """Why the ledger cannot be trusted, or None. A ledger the repository tracks, or one that is a
        link, could carry a network choice the user never made, or send writes outside the repository."""
        real = os.path.normcase(os.path.realpath(self.dir))  # resolves symlinks and Windows junctions alike
        if os.path.lexists(self.dir) and real != os.path.normcase(os.path.join(os.path.realpath(self.root), FOLDER)):
            return "%s/ is a link" % FOLDER
        if os.path.isdir(self.dir):
            for name in os.listdir(self.dir):
                if os.path.islink(self.path(name)):
                    return "%s/%s is a link" % (FOLDER, name)
        if git(self.root, "ls-files", "--", ICASE):
            return "%s/ is tracked by git" % FOLDER
        return None

    def create(self):
        """Make the folder and keep it out of git without touching .gitignore."""
        os.makedirs(self.dir, exist_ok=True)
        exclude = git(self.root, "rev-parse", "--git-path", "info/exclude")
        if not exclude:
            return
        exclude = os.path.join(self.root, exclude)
        lines = []
        if os.path.exists(exclude):
            with open(exclude, encoding="utf-8") as f:
                lines = f.read().splitlines()
        if FOLDER + "/" not in lines:
            os.makedirs(os.path.dirname(exclude), exist_ok=True)
            with open(exclude, "a", encoding="utf-8", newline="\n") as f:
                if lines and lines[-1] != "":
                    f.write("\n")
                f.write(FOLDER + "/\n")

    def head(self):
        return git(self.root, "rev-parse", "--short", "HEAD") or "-"

    # -- files -----------------------------------------------------------------------------------------

    def read_json(self, name, default):
        try:
            with open(self.path(name), encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return default

    def write(self, name, text):
        with open(self.path(name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def write_json(self, name, data):
        self.write(name, json.dumps(data, indent=2, ensure_ascii=False) + "\n")

    # -- network choice --------------------------------------------------------------------------------

    def network(self):
        """The stored network choice, used only when git confirms the ledger is untracked."""
        return self.read_json("network.json", {}).get("choice") if self.verified() else None

    def set_network(self, choice):
        self.write_json("network.json", {"choice": choice, "date": datetime.date.today().isoformat()})

    # -- findings --------------------------------------------------------------------------------------

    def record(self, reports):
        """Merge this run's manifest reports into findings.json. A finding keeps its id and status across
        runs; one this run no longer sees in an audited manifest becomes fixed; a fixed one seen again is
        open. Adds id, finding and status to every outdated entry and advisory of the reports."""
        data = self.read_json("findings.json", {"next": 1, "findings": []})
        by_key = {f["key"]: f for f in data["findings"]}
        seen = set()
        for report in reports:
            if report.get("failed"):
                continue
            for kind, items in (("advisory", report["advisories"]), ("outdated", report["outdated"])):
                for item in items:
                    name = item.get("package") or item.get("name")
                    key = "|".join([report["path"], kind, name] + ([item["advisory"]] if kind == "advisory" else []))
                    old = by_key.get(key)
                    if old is None:
                        old = by_key[key] = {"id": "DEP-%03d" % data["next"], "key": key, "status": "open"}
                        data["next"] += 1
                        data["findings"].append(old)
                    elif old["status"] == "fixed":
                        old["status"] = "open"
                    finding_id, status = old["id"], old["status"]
                    old.clear()
                    old.update(item, id=finding_id, key=key, finding=kind, status=status,
                               manifest=report["path"], ecosystem=report["ecosystem"], manager=report["manager"])
                    item.update(id=finding_id, finding=kind, status=status)
                    seen.add(key)
        audited = {r["path"] for r in reports if not r.get("failed")}
        for finding in data["findings"]:
            if finding["manifest"] in audited and finding["key"] not in seen:
                finding["status"] = "fixed"
        self.write_json("findings.json", data)
        self.write("findings.md", render_findings(data["findings"]))
        return data["findings"]

    def write_inventory(self, rows):
        lines = ["| manifest | ecosystem | manager | status |", "|---|---|---|---|"]
        lines += ["| %s | %s | %s | %s |" % row for row in rows]
        self.write("inventory.md", "\n".join(lines) + "\n")

    def write_status(self, mode, choice, coverage, findings, next_step):
        open_ = [f for f in findings if f["status"] != "fixed"]
        adv = [f for f in open_ if f["finding"] == "advisory"]
        out = [f for f in open_ if f["finding"] == "outdated"]
        by_level = ", ".join("%d %s" % (sum(f["severity"] == s for f in adv), s) for s in SEVERITY_ORDER
                             if any(f["severity"] == s for f in adv))
        by_update = ", ".join("%d %s" % (sum(f["update"] == u for f in out), u) for u in ("major", "minor", "patch")
                              if any(f["update"] == u for f in out))
        lines = [
            "# deps-review",
            "",
            "Last mode: %s · HEAD %s · %s" % (mode, self.head(), datetime.date.today().isoformat()),
            "Network: %s" % (choice or "not chosen yet"),
            "Coverage: %s" % coverage,
            "Advisories open: %d%s" % (len(adv), " (%s)" % by_level if by_level else ""),
            "Outdated open: %d%s" % (len(out), " (%s)" % by_update if by_update else ""),
            "Fixed: %d" % sum(f["status"] == "fixed" for f in findings),
            "Next: %s" % next_step,
        ]
        self.write("STATUS.md", "\n".join(lines) + "\n")


def render_findings(findings):
    blocks = ["# deps-review findings", ""]
    for f in findings:
        if f["finding"] == "advisory":
            blocks += [
                "### %s · advisory · %s · status: %s" % (f["id"], f["severity"], f["status"]),
                "Manifest: %s (%s)" % (f["manifest"], f["manager"]),
                "Package: %s %s, first fixed %s" % (f["package"], f["installed"] or "?", f["first_fixed"] or "unknown"),
                "Advisory: %s%s, %s, %s" % (f["advisory"],
                                            " (%s)" % ", ".join(f["aliases"]) if f.get("aliases") else "",
                                            f["title"], f["url"]),
                "Sources: %s" % ", ".join(f["sources"]),
                "",
            ]
        else:
            blocks += [
                "### %s · outdated · %s · status: %s" % (f["id"], f["update"], f["status"]),
                "Manifest: %s (%s)" % (f["manifest"], f["manager"]),
                "Package: %s%s installed %s, wanted %s, latest %s" % (f["name"], " (dev)" if f.get("dev") else "",
                                                                    f["installed"], f.get("wanted") or "unknown", f["latest"]),
                "Repository: %s" % (f.get("repository") or "unknown"),
                "Sources: %s" % ", ".join(f["sources"]),
                "",
            ]
    return "\n".join(blocks)
