"""deps-review scheduled: one report issue that a weekly run keeps up to date. Stdlib only.

  deps.py report [--route github|local] [--repo OWNER/NAME] [--json]

Run after an audit closed its run (run.json complete). The tracker is the state, so a fresh clone needs no
ledger from an earlier week:
  report issue  the signed-in user's issue whose body holds the line <!-- deps-review report -->; its body
                lists the open advisories and outdated packages outside the batches, one table row each
  batch issues  the user's issues with a batch marker (tracker.py): a row whose package, installed version
                and update (an advisory: its id) an open batch names, or one closed as not planned or
                labelled wontfix, stays out of the report
  map issue     the user's newest open issue with <!-- deps-review map -->, named in the body
Advisories appear without any change to the repository, so every run queries again and compares rows by
their key: (manifest, package, installed, advisory id) or (manifest, package, installed, update kind),
plus the set of partial manifests. Equal keys: nothing is written. Otherwise the first run creates the
issue; a later run adds one comment with the new and gone rows and rewrites the body. A manifest whose
audit failed, was offline or could not reach a host keeps its rows from the last body instead of
reporting them gone.

Routes: `github` through `gh api` REST calls only (the GitHub proxy of Claude Code's cloud sessions refuses
GraphQL, which `gh issue` uses), or `local`: the file .deps-review/issues/report.md, its runs appended
after the marker. As in tracker.py, an issue counts only when the signed-in user opened it and the marker
line matches exactly; third-party values (advisory ids, severities, versions) are cleaned with
impact.plain and links kept only through tracker.link."""
import datetime
import json
import os
import re
import sys

import impact
import tracker
from ledger import FOLDER, SEVERITY_ORDER, git

TITLE = "deps-review report"
MARKER = "<!-- deps-review report -->"
BATCH = re.compile(r"<!-- deps-review batch (B\d+) · [^\n]* -->")
LIMIT = 65536  # GitHub's issue body limit
ORIGIN = re.compile(r"(?:github\.com[:/]|/git/)([\w.-]+)/([\w.-]+?)(?:\.git)?/?$")
REPO_PART = re.compile(r"[\w.-]+")
ADVISORIES = "## Advisories outside the batches"
OUTDATED = "## Outdated outside the batches"
ADVISORY_COLUMNS = ("manifest", "package", "installed", "advisory", "severity", "first_fixed", "link")
OUTDATED_COLUMNS = ("manifest", "package", "installed", "update", "latest")
UPDATES = ("major", "minor", "patch")
LOCAL = "%s/issues/report.md" % FOLDER


def cell(value, limit=120):
    """A table cell: third-party text cleaned, with nothing that could end the cell or the row, or open an HTML
    comment that would hide the rest of the body."""
    return impact.plain(str(value or ""), limit).replace("|", "/").replace("`", "'").replace("<", "&lt;").strip() or "?"


def split_marker(text):
    """(text up to and including the marker line, the rest); the marker counts only as a line of its own."""
    match = re.search(r"^%s$" % re.escape(MARKER), text, re.M)
    return (text[:match.end()], text[match.end():]) if match else (text, "")


def key(row):
    return (row["kind"], row["manifest"], row["package"], row["installed"],
            row["advisory"] if row["kind"] == "advisory" else row["update"])


# -- this run --------------------------------------------------------------------------------------------

def current_rows(findings):
    rows = []
    for f in findings:
        if f.get("status") not in ("open", "planned"):
            continue
        base = {"manifest": cell(f.get("manifest")), "installed": cell(f.get("installed"), 60)}
        if f.get("finding") == "advisory":
            rows.append(dict(base, kind="advisory", package=cell(f.get("package"), 80), advisory=cell(f.get("advisory"), 80),
                             severity=cell(f.get("severity"), 20), first_fixed=cell(f.get("first_fixed") or "unknown", 60),
                             link=cell(tracker.link(f.get("url"), f.get("advisory")), 200)))
        elif f.get("finding") == "outdated":
            rows.append(dict(base, kind="outdated", package=cell(f.get("name"), 80), update=cell(f.get("update"), 20),
                             latest=cell(f.get("latest"), 60)))
    return rows


def partial_manifests(run, choice):
    """{manifest: reason} for the manifests this run could not query whole: failed, offline, unreachable."""
    out = {}
    for row in run.get("manifests") or []:
        if not isinstance(row, dict) or not isinstance(row.get("path"), str):
            continue
        report = row.get("report") if isinstance(row.get("report"), dict) else {}
        notes = " ".join(n for n in report.get("notes") or [] if isinstance(n, str))
        if report.get("failed") or not str(row.get("status", "")).startswith("audited@"):
            out[cell(row["path"])] = "failed"
        elif choice == "offline" or "network choice offline" in notes:
            out[cell(row["path"])] = "offline"
        elif "unreachable" in notes or " failed" in notes:
            out[cell(row["path"])] = "unreachable"
    return out


# -- the tracker as state --------------------------------------------------------------------------------

def table(body, heading, columns):
    """The rows of the table under heading, as dicts of columns."""
    if heading not in body:
        return []
    section = re.split(r"\n## ", body.split(heading, 1)[1], maxsplit=1)[0]
    rows = []
    for line in section.splitlines():
        cells = [c.strip() for c in line.strip()[2:-2].split(" | ")] if line.startswith("| ") and line.endswith(" |") else []
        if len(cells) == len(columns) and cells[0] not in ("manifest", "---") and not cells[0].startswith("---"):
            rows.append(dict(zip(columns, cells)))
    return rows


def parse_report(body):
    body = split_marker(body)[0]
    rows = [dict(r, kind="advisory") for r in table(body, ADVISORIES, ADVISORY_COLUMNS)]
    rows += [dict(r, kind="outdated") for r in table(body, OUTDATED, OUTDATED_COLUMNS)]
    line = next((l for l in body.splitlines() if l.startswith("Partial: ")), "")
    return rows, dict(re.findall(r"`([^`]+)` \((\w+)\)", line))


def covers(batch):
    """(manifest, package, from, update) of each upgrade in a batch issue's table, and its whole text."""
    manifest = re.search(r"^Manifest: `([^`]+)`", batch["body"], re.M)
    if not manifest:
        return []
    upgrade = batch["body"].split("## Upgrade", 1)[-1].split("\n## ", 1)[0]
    out = []
    for line in upgrade.splitlines():
        cells = [c.strip() for c in line.strip()[2:-2].split(" | ")] if line.startswith("| ") and line.endswith(" |") else []
        if len(cells) == 5 and cells[0] not in ("package",) and not cells[0].startswith("---"):
            out.append((manifest.group(1), cells[0], cells[1], cells[3]))
    return out


def covered_by(row, batches):
    """The batch issue (id, ref) that holds row, or None."""
    for batch in batches:
        for manifest, package, start, update in covers(batch):
            if (manifest, package) != (row["manifest"], row["package"]) or start not in ("?", row["installed"]):
                continue
            if row["kind"] == "outdated" and update == row["update"]:
                return batch
            if row["kind"] == "advisory" and re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(row["advisory"]), batch["body"]):
                return batch
    return None


def classify(issues):
    """(report candidates, map, covering batches) among the user's own issues."""
    reports = [i for i in issues if MARKER in i["body"].splitlines()]
    maps = [i for i in issues if tracker.MAP_MARKER in i["body"].splitlines() and i["state"] == "open"]
    batches = []
    for issue in issues:
        found = [m for m in (BATCH.fullmatch(l) for l in issue["body"].splitlines()) if m]
        if not found:
            continue
        rejected = issue["reason"] == "not_planned" or "wontfix" in issue["labels"]
        if issue["state"] == "open" or rejected:
            batches.append(dict(issue, id=found[-1].group(1)))
    return reports, (max(maps, key=lambda i: i["order"]) if maps else None), batches


class LocalTracker:
    name = "local"

    def __init__(self, ledger):
        self.ledger = ledger
        self.folder = ledger.path("issues")

    def issues(self):
        out = []
        for name in sorted(os.listdir(self.folder)) if os.path.isdir(self.folder) else []:
            path = os.path.join(self.folder, name)
            if not name.endswith(".md") or os.path.islink(path) or not os.path.isfile(path):
                continue
            with open(path, encoding="utf-8") as f:
                first, _, rest = f.read().partition("\n")
            state = {"State: done": "done", "State: wontfix": "wontfix"}.get(first.strip(), "open")
            body = rest.lstrip("\n")
            body = body.split("\n", 1)[1].lstrip("\n") if body.startswith("# ") else body
            out.append({"ref": "%s/issues/%s" % (FOLDER, name), "state": "open" if state == "open" else "closed",
                        "reason": "not_planned" if state == "wontfix" else None,
                        "labels": ["wontfix"] if state == "wontfix" else [], "body": body,
                        "order": os.path.getmtime(path), "number": name})
        return out

    def create(self, title, body):
        os.makedirs(self.folder, exist_ok=True)
        with open(self.ledger.path(os.path.join("issues", "report.md")), "w", encoding="utf-8", newline="\n") as f:
            f.write("State: open\n\n# %s\n\n%s\n" % (title, body))
        return LOCAL

    def update(self, ref, body, comment):
        path = self.ledger.path(os.path.join("issues", "report.md"))
        with open(path, encoding="utf-8") as f:
            text = f.read()
        head, _, rest = text.partition("\n\n# %s\n\n" % TITLE)
        runs = split_marker(rest)[1] or "\n"
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("%s\n\n# %s\n\n%s%s\n%s\n" % (head or "State: open", TITLE, body, runs.rstrip("\n") + "\n", comment))


class GitHubTracker:
    name = "github"

    def __init__(self, ledger, repo, login):
        self.ledger, self.repo, self.login = ledger, repo, login
        self.root = ledger.root

    def call(self, method, path, payload=None, query=None):
        args = ["api", "-X", method, path]
        request = None
        if payload is not None:
            request = self.ledger.path("_request.json")
            with open(request, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)
            args += ["--input", request]
        if method == "GET":  # query fields, never `?a=1&b=2`: a .cmd shim on Windows splits on the &
            args = ["api", "--paginate", "-X", "GET", path] + [a for k, v in (query or {}).items() for a in ("-f", "%s=%s" % (k, v))]
        try:
            answer = tracker.gh(self.root, *args)
        finally:
            if request and os.path.exists(request):
                os.remove(request)
        if not answer or answer[0] != 0:
            raise RuntimeError("gh api %s %s failed" % (method, path.split("?")[0]))
        return answer[1]

    def issues(self):
        text, items, at = self.call("GET", "repos/%s/issues" % self.repo, query={
            "state": "all", "creator": self.login, "per_page": 100}), [], 0
        decoder = json.JSONDecoder()
        while text[at:].strip():
            at += len(text[at:]) - len(text[at:].lstrip())
            page, at = decoder.raw_decode(text, at)
            items += page if isinstance(page, list) else [page]
        out = []
        for i in items:
            if not isinstance(i, dict) or i.get("pull_request") or (i.get("user") or {}).get("login") != self.login:
                continue  # somebody else's issue is never read as state
            out.append({"ref": "#%d" % i["number"], "number": i["number"], "order": i["number"],
                        "state": "open" if i.get("state") == "open" else "closed", "reason": i.get("state_reason"),
                        "labels": [l.get("name") for l in i.get("labels") or [] if isinstance(l, dict)],
                        "body": i.get("body") or ""})
        return out

    def create(self, title, body):
        answer = json.loads(self.call("POST", "repos/%s/issues" % self.repo, {"title": title, "body": body}))
        return "#%d" % answer["number"]

    def update(self, ref, body, comment):
        number = ref.lstrip("#")
        self.call("POST", "repos/%s/issues/%s/comments" % (self.repo, number), {"body": comment})
        self.call("PATCH", "repos/%s/issues/%s" % (self.repo, number), {"body": body})


def safe_repo(owner, name):
    """owner/name when both are plain GitHub names, else None: a segment of dots only (`.`, `..`) would walk
    the REST path `repos/<owner>/<name>/issues` somewhere else."""
    if all(REPO_PART.fullmatch(p) and p.strip(".") for p in (owner, name)):
        return "%s/%s" % (owner, name)
    return None


def github_repo(root, given):
    if given:
        return safe_repo(*given.split("/", 1)) if given.count("/") == 1 else None
    match = ORIGIN.search(git(root, "remote", "get-url", "origin") or "")
    return safe_repo(*match.groups()) if match else None


def signed_in(root):
    answer = tracker.gh(root, "api", "user", "--jq", ".login")
    return answer[1].strip() if answer and answer[0] == 0 and answer[1].strip() else None


# -- text ------------------------------------------------------------------------------------------------

def ordered(rows):
    def rank(row):
        if row["kind"] == "advisory":
            level = row["severity"] if row["severity"] in SEVERITY_ORDER else "unknown"
            return (0, SEVERITY_ORDER.index(level), row["manifest"], row["package"], row["advisory"])
        update = UPDATES.index(row["update"]) if row["update"] in UPDATES else len(UPDATES)
        return (1, update, row["manifest"], row["package"], "")
    return sorted(rows, key=rank)


def describe(row):
    if row["kind"] == "advisory":
        return "advisory %s (%s) in %s %s, %s, first fixed %s: %s" % (
            row["advisory"], row["severity"], row["package"], row["installed"], row["manifest"], row["first_fixed"], row["link"])
    return "outdated: %s %s, latest %s (%s), %s" % (row["package"], row["installed"], row["latest"], row["update"], row["manifest"])


def coverage(run, partial):
    total = len([r for r in run.get("manifests") or [] if isinstance(r, dict)])
    line = "Coverage: %d/%d manifests complete" % (total - len(partial), total)
    return [line] + (["Partial: " + "; ".join("`%s` (%s)" % p for p in sorted(partial.items()))] if partial else [])


def question(choice):
    if choice != "offline":
        return []
    return ["## Questions", "",
            "- Network `offline`: no advisory or outdated version was queried, so this report cannot change. Name a "
            "choice in the schedule's prompt: `/deps-review scheduled allow` (recommended: the package manager plus "
            "OSV, the public registry, GitHub releases and endoflife.date, for public packages only), "
            "`/deps-review scheduled package-manager` (the package manager's commands only), or keep `offline`.", ""]


def render_body(rows, run, partial, choice, head, today, map_ref, batches):
    lines = ["> Kept by `/deps-review scheduled`. Every run queries the advisories and outdated versions again; a run "
             "that finds a change adds one comment and rewrites this body, the state the next run reads. A package an "
             "open batch issue upgrades, or one closed as not planned, is left out here.", "",
             "Last change: @%s · %s · network: %s" % (head, today, choice or "none")]
    lines += coverage(run, partial)
    lines += ["Map: %s" % (map_ref or "none"),
              "Batches: %s" % (", ".join("%s %s" % (b["id"], b["ref"]) for b in batches) or "none"), ""]
    advisories = [r for r in ordered(rows) if r["kind"] == "advisory"]
    outdated = [r for r in ordered(rows) if r["kind"] == "outdated"]
    lines += [ADVISORIES, ""]
    if advisories:
        lines += ["| " + " | ".join(c.replace("_", " ") for c in ADVISORY_COLUMNS) + " |", "|---" * len(ADVISORY_COLUMNS) + "|"]
        lines += ["| " + " | ".join(r[c] for c in ADVISORY_COLUMNS) + " |" for r in advisories]
    else:
        lines.append("None.")
    lines += ["", OUTDATED, ""]
    if outdated:
        lines += ["| " + " | ".join(OUTDATED_COLUMNS) + " |", "|---" * len(OUTDATED_COLUMNS) + "|"]
        lines += ["| " + " | ".join(r[c] for c in OUTDATED_COLUMNS) + " |" for r in outdated]
    else:
        lines.append("None.")
    lines += [""] + question(choice) + [MARKER]
    return "\n".join(lines)


def render_comment(new, gone, run, partial, choice, head, today, step, local):
    level = "###" if local else "##"
    title = "Run @%s · %s · %d new, %d gone · network: %s · %s" % (
        head, today, len(new), len(gone), choice or "none", coverage(run, partial)[0][len("Coverage: "):])
    lines = [("## " if local else "") + title, ""]
    if new:
        lines += ["%s New" % level, ""] + ["- " + describe(r) for r in ordered(new)] + [""]
    if gone:
        lines += ["%s Gone" % level, ""] + ["- %s: %s" % (describe(r), r["reason"]) for r in ordered(gone)] + [""]
    if partial:
        lines += ["%s Partial" % level, ""] + ["- `%s` (%s): its rows stay as the last run left them" % p
                                                for p in sorted(partial.items())] + [""]
    lines.append("Next: " + step)
    return "\n".join(lines)


def next_step(rows, choice, ref):
    if choice == "offline":
        return "name a network choice in the schedule's prompt: `/deps-review scheduled allow` (recommended)"
    if rows:
        return ("in a clone, `/deps-review audit`, then `/clear` and `/deps-review plan` and `publish` to batch "
                "the findings in the report (%s)" % ref)
    return "nothing: no open advisory or outdated package outside the batches; the next weekly run checks again"


# -- the run ---------------------------------------------------------------------------------------------

def report(ledger, args, status):
    run = ledger.read_json("run.json", None)
    if not isinstance(run, dict) or run.get("complete") is not True:
        print("deps.py: the audit run is not finished, so there is nothing to report: run `deps.py audit` "
              "until it closes the run, then `deps.py report`.", file=sys.stderr)
        return 2
    choice = ledger.network()
    data = ledger.read_json("findings.json", {"findings": []})
    root = ledger.root
    repo = login = None
    route = args.route
    if route != "local":
        repo = github_repo(root, args.repo)
        login = signed_in(root) if repo else None
        if route == "github" and not (repo and login):
            print("deps.py: the github route needs a GitHub repository (origin or --repo OWNER/NAME) and a "
                  "signed-in gh (`gh api user`).", file=sys.stderr)
            return 2
        route = "github" if repo and login else "local"
    where = GitHubTracker(ledger, repo, login) if route == "github" else LocalTracker(ledger)
    try:
        return write(ledger, args, status, run, choice, data, where)
    except (RuntimeError, ValueError, KeyError) as e:
        print("deps.py: %s; nothing more was written." % e, file=sys.stderr)
        return 1


def write(ledger, args, status, run, choice, data, where):
    head, today = ledger.head(), datetime.date.today().isoformat()
    reports, map_issue, batches = classify(where.issues())
    open_reports = sorted((i for i in reports if i["state"] == "open"), key=lambda i: i["order"])
    issue = open_reports[0] if open_reports else (max(reports, key=lambda i: i["order"]) if reports else None)
    duplicates = [i["ref"] for i in open_reports[1:]]
    partial = partial_manifests(run, choice)
    rows = []
    for row in current_rows(data["findings"]):
        if not covered_by(row, batches):
            rows.append(row)
    before, before_partial = parse_report(issue["body"]) if issue else ([], {})
    keys = {key(r) for r in rows}
    for row in before:  # a manifest not queried whole keeps its rows
        if row["manifest"] in partial and key(row) not in keys and not covered_by(row, batches):
            rows.append(row)
            keys.add(key(row))
    old = {key(r): r for r in before}
    new = [r for r in rows if key(r) not in old]
    gone = []
    for k, row in old.items():
        if k in keys:
            continue
        batch = covered_by(row, batches)
        gone.append(dict(row, reason="in %s (%s)" % (batch["id"], batch["ref"]) if batch else "no longer reported"))
    ref = issue["ref"] if issue else (LOCAL if where.name == "local" else "the report issue")
    step = next_step(rows, choice, ref)
    body = render_body(rows, run, partial, choice, head, today, map_issue["ref"] if map_issue else None, batches)
    if len(body) > LIMIT:
        raise RuntimeError("the report body would pass GitHub's %d-character limit: run `/deps-review plan` and "
                           "`publish` so batch issues hold part of it" % LIMIT)
    if issue is None:
        ref, action = where.create(TITLE, body), "created"
    elif new or gone or partial != before_partial:
        where.update(issue["ref"], body, render_comment(new, gone, run, partial, choice, head, today, step,
                                                        where.name == "local"))
        action = "updated"
    else:
        action = "unchanged"
    status(ledger, "scheduled", data, step)
    if args.json:
        print(json.dumps({"route": where.name, "issue": ref, "action": action, "new": ordered(new), "gone": ordered(gone),
                          "partial": sorted(partial), "duplicates": duplicates, "next_step": step},
                         indent=2, ensure_ascii=False))
        return 0
    if action == "unchanged":
        print("deps-review report · %s %s · No change since @%s: nothing written" % (
            where.name, ref, re.search(r"Last change: @(\S+)", issue["body"]).group(1)
            if re.search(r"Last change: @(\S+)", issue["body"]) else "?"))
    else:
        print("deps-review report · %s · %s %s · %d new, %d gone" % (where.name, action, ref, len(new), len(gone)))
    for dup in duplicates:
        print("  duplicate report issue %s: a person closes it" % dup)
    print("Next: " + step)
    return 0
