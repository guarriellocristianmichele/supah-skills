"""deps-review upgrade: apply one planned batch with the package manager, with the project's tests run before
and after, or list several batches as a job for orchestrate. Stdlib only.

  upgrade --baseline --test CMD [--install CMD]   run the tests at HEAD and record the result in checks.json
  upgrade B<n> [--worker]                          apply one batch: tests before, the batch's commands, the
                                                   install command, tests after; worse -> files restored
  upgrade B<n> B<m> ... | all | #<map>             list the job: each batch with its blockers inside the job
                                                   and its files; runs nothing
  upgrade --record B<n>=done|failed ...            write a job's results into the ledger (the coordinator)

checks.json (the baseline, recorded once before the first upgrade): {command, install, commit, date, exit,
failed [test names], tail}. A test is named from its runner's output (unittest, pytest, Jest, Vitest, Mocha
and node --test through TAP, PHPUnit, Pest); a run whose output names no test compares by exit code.

Tests get worse when a test fails after the batch that did not fail before it; a test failing in the baseline
is pre-existing and never blamed on a batch. When the output names no test, a green run turning red is worse,
and a red run that stays red cannot be compared, which counts as worse too: the batch never lands unproven.

The package manager runs from argv built here from the batch's ecosystem, manager, package and version, each
checked against the ecosystem's grammar; plan.json is a file on disk, and a name or version outside the
grammar stops the batch before any command runs. --worker runs in a linked worktree (an orchestrate unit):
it reads the ledger of the main checkout and writes nothing there; the coordinator records the result."""
import datetime
import json
import os
import re
import shlex
import subprocess

import batches
import tracker
from ledger import FOLDER, Ledger, git
from transport import find_exe

TEST_TIMEOUT = 3600  # seconds; a suite still running after an hour counts as failed
TAIL = 25  # output lines kept for the report

# package grammars: a name or version outside them never reaches a command line
NAMES = {
    "npm": re.compile(r"(?:@[a-z0-9][a-z0-9._~-]*/)?[a-z0-9][a-z0-9._~-]*"),
    "composer": re.compile(r"[a-z0-9](?:[_.-]?[a-z0-9]+)*/[a-z0-9](?:(?:[_.]|-{1,2})?[a-z0-9]+)*"),
    "python": re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?"),  # PEP 508
}
VERSION = re.compile(r"[vV]?\d{1,9}(?:\.\d{1,9}){0,3}(?:[-+.]?[0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*)?")
LOCKFILES = {"npm": ("package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "yarn.lock"),
             "composer": ("composer.lock",), "python": ("uv.lock", "poetry.lock")}

# test names in a runner's output, one pattern per runner
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
FAILURES = (
    re.compile(r"^(?:FAIL|ERROR): (\S.*?)\s*$"),  # unittest
    re.compile(r"^(?:FAILED|ERROR) (\S+::\S+)"),  # pytest's summary
    re.compile(r"^\s*FAILED\s+(\S+ > \S.*?)\s*$"),  # Pest
    re.compile(r"^\s*FAIL\s+(\S+ > \S.*?)\s*$"),  # Vitest
    re.compile(r"^\s*● (\S.*?)\s*$"),  # Jest
    re.compile(r"^\s*not ok \d+ - (\S.*?)(?:\s+#.*)?$"),  # TAP: node --test, Mocha's tap reporter
    re.compile(r"^\s*\d+\) (\S+::\S+)"),  # PHPUnit
)
NOT_TESTS = {"Console"}  # Jest prints console output under a `● Console` heading
LOCAL_ISSUE = re.compile(re.escape(FOLDER) + r"/issues/B\d+\.md")
EXIT_WORSE, EXIT_REFUSED = 7, 8


# -- the package manager -----------------------------------------------------------------------------------

def argv(ecosystem, manager, name, version):
    """The command that moves name to version, as an argument list, or None when the ecosystem is unknown or
    name or version falls outside its grammar."""
    grammar = NAMES.get(ecosystem)
    if not (grammar and isinstance(name, str) and isinstance(version, str) and grammar.fullmatch(name)
            and VERSION.fullmatch(version) and len(name) <= 214):
        return None
    if ecosystem == "npm":
        verb = {"pnpm": ["pnpm", "add"], "yarn": ["yarn", "add"]}.get(manager, ["npm", "install"])
        return verb + ["%s@%s" % (name, version)]
    if ecosystem == "composer":
        return ["composer", "require", "%s:^%s" % (name, version.lstrip("vV")), "--with-all-dependencies"]
    if manager == "uv":
        return ["uv", "lock", "--upgrade-package", "%s==%s" % (name, version)]
    if manager == "poetry":
        return ["poetry", "add", "%s>=%s" % (name, version)]
    return ["pip", "install", "%s==%s" % (name, version)]


def shown(args):
    return " ".join(shlex.quote(a) for a in args)


def run_manager(args, cwd, root):
    """(exit code, output) of one package manager command, from PATH outside the repository."""
    try:
        exe = find_exe(args[0], avoid=[root])
    except FileNotFoundError:
        return None, "%s: not found on PATH" % args[0]
    rest = args[1:]
    if exe.lower().endswith((".bat", ".cmd")):  # cmd.exe reads ^ as its escape character
        rest = [a.replace("^", "^^") for a in rest]
    done = subprocess.run([exe, *rest], cwd=cwd, env=dict(os.environ, NoDefaultCurrentDirectoryInExePath="1"),
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                          errors="replace", timeout=TEST_TIMEOUT)
    return done.returncode, done.stdout


# -- tests -------------------------------------------------------------------------------------------------

def failures(output):
    """The failing tests the output names, sorted."""
    found = set()
    for line in ANSI.sub("", output).splitlines():
        for pattern in FAILURES:
            match = pattern.match(line)
            if match and match.group(1) not in NOT_TESTS:
                found.add(match.group(1))
                break
    return sorted(found)


def shell(command, cwd):
    """(exit code or None on timeout, output) of a command line the user gave (the tests, the install)."""
    try:
        done = subprocess.run(command, shell=True, cwd=cwd, env=dict(os.environ, NoDefaultCurrentDirectoryInExePath="1"),
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                              errors="replace", timeout=TEST_TIMEOUT)
        return done.returncode, done.stdout
    except subprocess.TimeoutExpired as e:
        out = e.output or ""
        return None, (out.decode("utf-8", "replace") if isinstance(out, bytes) else out) + "\n(timed out)"


def run_tests(command, cwd):
    code, output = shell(command, cwd)
    return {"exit": code, "failed": failures(output), "tail": output.splitlines()[-TAIL:]}


def compare(baseline, before, after):
    """What the batch changed in the tests: worse or not, and why."""
    regressions = sorted(set(after["failed"]) - set(before["failed"]))
    red = lambda run: run["exit"] != 0
    if regressions:
        reason = "%d test%s fail%s since the upgrade" % (len(regressions), "" if len(regressions) == 1 else "s",
                                                         "s" if len(regressions) == 1 else "")
    elif red(after) and not after["failed"] and not red(before):
        reason = "the tests passed before and fail after (exit %s); the output names no test" % after["exit"]
    elif red(after) and not after["failed"]:
        reason = ("the tests failed before and after, and the output names no test, so the two runs cannot be "
                  "compared")
    else:
        reason = None
    return {"worse": reason is not None, "reason": reason, "regressions": regressions,
            "pre_existing": sorted(set(after["failed"]) & set(baseline["failed"])),
            "failing_before": sorted(set(after["failed"]) & set(before["failed"]) - set(baseline["failed"])),
            "now_passing": sorted(set(before["failed"]) - set(after["failed"]))}


# -- the repository ----------------------------------------------------------------------------------------

def roots():
    """(the checkout the commands run in, the main checkout whose ledger holds the plan). They differ in a
    linked worktree, where the untracked ledger is absent."""
    start = os.path.realpath(os.path.abspath("."))
    root = os.path.realpath(git(start, "rev-parse", "--show-toplevel") or start)
    common = git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    main = root
    if common and os.path.basename(os.path.normpath(common)) == ".git":
        main = os.path.realpath(os.path.dirname(os.path.normpath(common)))
    return root, main


def dirty(root):
    return git(root, "status", "--porcelain", "--untracked-files=no") != ""


def untracked(root):
    return set((git(root, "ls-files", "--others", "--exclude-standard") or "").splitlines())


def changed(root):
    return [p for p in (git(root, "diff", "--name-only") or "").splitlines() if p]


def files(root, batch):
    """The batch's manifest and the lockfiles beside it."""
    folder = os.path.dirname(batch["manifest"])
    found = [batch["manifest"]]
    for name in LOCKFILES.get(batch["ecosystem"], ()):
        rel = "/".join(p for p in (folder, name) if p)
        if os.path.isfile(os.path.join(root, rel)):
            found.append(rel)
    return found


# -- the ledger --------------------------------------------------------------------------------------------

def resolve(plan, words):
    """The batch ids the arguments name (B<n>, all, a batch's or the map's issue), and the words naming none."""
    ids, unknown = [], []
    by_issue = {b["issue"]: b["id"] for b in plan["batches"] if b.get("issue")}
    for word in words:
        word = word.replace("\\", "/")
        if word == "all":
            ids += [b["id"] for b in plan["batches"] if b["status"] == "planned"]
        elif plan.get("map") and word == plan["map"]:
            ids += [b["id"] for b in plan["batches"] if b.get("issue")]
        elif word in by_issue:
            ids.append(by_issue[word])
        elif any(b["id"] == word for b in plan["batches"]):
            ids.append(word)
        else:
            unknown.append(word)
    return list(dict.fromkeys(ids)), unknown


def settle(ledger, batch_id, result):
    """Write one batch's result: done sets its findings fixed and its local issue file State: done; failed
    keeps its findings planned for a retry or a re-plan."""
    with ledger.lock():
        plan = ledger.read_json("plan.json", None)
        data = ledger.read_json("findings.json", None)
        batch = next(b for b in plan["batches"] if b["id"] == batch_id)
        batch["status"] = result
        if result == "done":
            for f in data["findings"]:
                if f["id"] in batch["findings"] and f["status"] in batches.BATCHABLE:
                    f["status"] = "fixed"
            issue = batch.get("issue") or ""
            if LOCAL_ISSUE.fullmatch(issue) and os.path.isfile(os.path.join(ledger.root, issue)):
                path = os.path.join(ledger.root, issue)
                with open(path, encoding="utf-8") as f:
                    lines = f.read().split("\n")
                lines[0] = "State: done"
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write("\n".join(lines))
        ledger.write_json("findings.json", data)
        batches.save(ledger, plan)
    return plan, data


def after_step(plan):
    first = tracker.next_batch(plan)
    return ("`/clear`, then `/deps-review upgrade %s`" % first["id"] if first else
            "`/clear`, then `/deps-review audit` (confirms the upgraded packages and closed advisories)")


# -- modes -------------------------------------------------------------------------------------------------

def refuse(message, as_json, step):
    if as_json:
        print(json.dumps({"refused": message, "next": step}, indent=2, ensure_ascii=False))
    else:
        print("deps.py upgrade: %s\nNext: %s" % (message, step))
    return EXIT_REFUSED


def baseline(ledger, root, args):
    if dirty(root):
        return refuse("the working tree has uncommitted changes: a baseline is taken on a clean HEAD", args.json,
                      "commit or stash the changes, then run the baseline again")
    run = run_tests(args.test, root)
    checks = dict(command=args.test, install=args.install, commit=git(root, "rev-parse", "HEAD"),
                  date=datetime.date.today().isoformat(), **run)
    ledger.write_json("checks.json", checks)
    step = "`/deps-review upgrade B<n>` for one batch, or `/deps-review upgrade all`"
    if args.json:
        print(json.dumps(dict(checks, next=step), indent=2, ensure_ascii=False))
    else:
        print("deps-review baseline @%s: `%s` exit %s, %d failing%s\nNext: %s" % (
            checks["commit"][:7], args.test, run["exit"], len(run["failed"]),
            "".join("\n  pre-existing: " + t for t in run["failed"]), step))
    return 0


def job(plan, ids, args):
    """The batches as orchestrate units: plan order, blockers inside the job, files; blockers outside."""
    inside = set(ids)
    by_id = {b["id"]: b for b in plan["batches"]}
    units, outside, skipped = [], [], []
    for b in plan["batches"]:
        if b["id"] not in inside:
            continue
        if b["status"] == "done":
            skipped.append(b["id"])
            continue
        units.append({"id": b["id"], "title": b["title"], "blocked_by": [d for d in b["depends_on"] if d in inside],
                      "files": files(args.root, b), "issue": b.get("issue")})
        outside += [{"batch": b["id"], "needs": d, "status": by_id[d]["status"] if d in by_id else "unknown"}
                    for d in b["depends_on"] if d not in inside and by_id.get(d, {}).get("status") != "done"]
    step = ("run the batches through orchestrate as a graph job (UPGRADE.md, Several batches), or one by one "
            "in this order: %s" % ", ".join("`/deps-review upgrade %s`" % u["id"] for u in units)
            if units else "nothing to upgrade: every batch named is done")
    if args.json:
        print(json.dumps({"units": units, "outside": outside, "done": skipped, "next": step}, indent=2,
                         ensure_ascii=False))
    else:
        out = ["deps-review upgrade job · %d batch%s" % (len(units), "" if len(units) == 1 else "es")]
        out += ["  %s  %s  blocked by %s  files %s" % (u["id"], u["title"], ", ".join(u["blocked_by"]) or "none",
                                                       ", ".join(u["files"])) for u in units]
        out += ["  outside the job: %s needs %s (%s)" % (o["batch"], o["needs"], o["status"]) for o in outside]
        out += ["  already done: " + ", ".join(skipped)] if skipped else []
        print("\n".join(out + ["Next: " + step]))
    return 0


def one(ledger, plan, batch, args):
    root = args.root
    retry = "`/deps-review upgrade %s`" % batch["id"]
    if batch["status"] == "done":
        return refuse("%s is done already" % batch["id"], args.json, after_step(plan))
    by_id = {b["id"]: b for b in plan["batches"]}
    waiting = [d for d in batch["depends_on"] if by_id.get(d, {}).get("status") != "done"]
    if waiting:
        return refuse("%s depends on %s, not done yet" % (batch["id"], ", ".join(waiting)), args.json,
                      "`/deps-review upgrade %s` first" % waiting[0])
    if dirty(root):
        return refuse("the working tree has uncommitted changes: each batch starts from a clean HEAD", args.json,
                      "commit or stash the changes, then " + retry)
    checks = ledger.read_json("checks.json", None)
    if not isinstance(checks, dict) or not isinstance(checks.get("command"), str):
        return refuse("no test baseline yet: record one before the first upgrade", args.json,
                      "find the project's test command (and the install command a fresh checkout needs), then "
                      "`deps.py upgrade --baseline --test \"<command>\" --install \"<command>\"`")
    module = args.modules.get(batch["ecosystem"])  # its upgrade_command validates too: both must accept
    commands = [argv(batch["ecosystem"], batch["manager"], u["package"], u["to"])
                if module and module.upgrade_command(batch["manager"], u["package"], u["to"]) else None
                for u in batch["upgrades"]]
    bad = [u["package"] for u, c in zip(batch["upgrades"], commands) if c is None]
    if bad:
        return refuse("%s: a name or version outside the %s grammar; no command ran" % (
            ", ".join(repr(b) for b in bad), batch["ecosystem"]), args.json, "`/deps-review audit`, then `/deps-review plan`")
    if not args.safe_manifest(root, batch["manifest"], args.modules.get(batch["ecosystem"])):
        return refuse("%r is not a manifest of this checkout" % batch["manifest"], args.json, "`/deps-review plan`")
    cwd = os.path.join(root, os.path.dirname(batch["manifest"]))

    head = git(root, "rev-parse", "HEAD")
    base = {k: checks.get(k) for k in ("exit", "failed", "tail")}
    base["failed"] = [t for t in base["failed"] or [] if isinstance(t, str)]
    before = dict(base) if head == checks.get("commit") else run_tests(checks["command"], root)
    new_before = untracked(root)
    ran, problem = [], None
    for command in commands:
        code, output = run_manager(command, cwd, root)
        ran.append({"command": shown(command), "exit": code, "tail": output.splitlines()[-TAIL:]})
        if code != 0:
            problem = "`%s` failed (exit %s)" % (shown(command), code)
            break
    if not problem and checks.get("install"):
        code, output = shell(checks["install"], root)
        ran.append({"command": checks["install"], "exit": code, "tail": output.splitlines()[-TAIL:]})
        if code != 0:
            problem = "the install command failed (exit %s)" % code
    touched = changed(root)
    added = sorted(untracked(root) - new_before)
    after = run_tests(checks["command"], root) if not problem else None
    verdict = compare(base, before, after) if after else {"worse": True, "reason": problem, "regressions": [],
                                                          "pre_existing": [], "failing_before": [], "now_passing": []}
    stat = git(root, "diff", "--stat") or ""
    restored = []
    if verdict["worse"]:
        if touched:
            git(root, "checkout", "--", *touched)
            restored = touched
        if checks.get("install"):
            shell(checks["install"], root)
    result = "worse" if verdict["worse"] else "done"
    if not args.worker:
        plan, _ = settle(ledger, batch["id"], "failed" if verdict["worse"] else "done")
    if args.worker:
        step = "reply with this report; the coordinator records it: `deps.py upgrade --record %s=%s`" % (
            batch["id"], "failed" if verdict["worse"] else "done")
    elif verdict["worse"]:
        step = ("adapt the code the failing tests point at (findings.md holds the batch's evidence), commit, then "
                "%s again; or set its findings `rejected:<reason>` and `/deps-review plan`" % retry)
    else:
        closes = " with `Closes %s` in the pull request" % batch["issue"] if (batch.get("issue") or "").startswith("#") else ""
        step = "commit it as `%s · %s`%s, then %s" % (batch["id"], batch["title"], closes, after_step(plan))
    report = {"batch": batch["id"], "kind": batch["kind"], "title": batch["title"], "result": result,
              "upgrades": [{k: u[k] for k in ("package", "from", "to")} for u in batch["upgrades"]],
              "tests": checks["command"], "baseline": {"commit": checks.get("commit"), "exit": base["exit"],
                                                       "failed": base["failed"]},
              "before": before, "after": after, "ran": ran, "changed": touched, "added": added, "diff": stat,
              "restored": restored, **verdict, "next": step}
    if not args.worker:
        args.status(ledger, plan, step)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(text(report))
    return EXIT_WORSE if verdict["worse"] else 0


def text(r):
    out = ["deps-review upgrade %s · %s · %s" % (r["batch"], r["kind"], r["title"]),
           "upgrades: " + ", ".join("%s %s -> %s" % (u["package"], u["from"] or "?", u["to"]) for u in r["upgrades"]),
           "tests: `%s` · baseline @%s exit %s, %d failing" % (r["tests"], (r["baseline"]["commit"] or "?")[:7],
                                                              r["baseline"]["exit"], len(r["baseline"]["failed"]))]
    out += ["ran: `%s` exit %s" % (c["command"], c["exit"]) for c in r["ran"]]
    out.append("before: exit %s, %d failing" % (r["before"]["exit"], len(r["before"]["failed"])))
    if r["after"]:
        out.append("after: exit %s, %d failing" % (r["after"]["exit"], len(r["after"]["failed"])))
    if r["worse"]:
        out.append("WORSE: %s; the batch is not applied" % r["reason"])
        out += ["  fails since the upgrade: " + t for t in r["regressions"]]
    else:
        out.append("result: done, no test worse than before")
    out += ["  pre-existing (failing in the baseline, not blamed on this batch): " + t for t in r["pre_existing"]]
    out += ["  failing before this batch: " + t for t in r["failing_before"]]
    out += ["  passes now: " + t for t in r["now_passing"]]
    if r["diff"]:
        out += ["changes:"] + ["  " + line for line in r["diff"].splitlines()]
    out += ["  new file: " + p for p in r["added"]]
    if r["restored"]:
        out.append("restored: " + ", ".join(r["restored"]))
    if r["worse"]:
        tail = (r["after"] or {}).get("tail") or (r["ran"][-1]["tail"] if r["ran"] else [])
        out += ["output (last lines):"] + ["  | " + line for line in tail]
    out.append("Next: " + r["next"])
    return "\n".join(out)


def record(ledger, plan, pairs, args):
    results = {}
    for pair in pairs:
        batch_id, _, result = pair.partition("=")
        if result not in ("done", "failed") or not any(b["id"] == batch_id for b in plan["batches"]):
            print("deps.py: --record takes B<n>=done or B<n>=failed for batches of plan.json: %s" % pair)
            return 2
        results[batch_id] = result
    for batch_id, result in results.items():
        plan, _ = settle(ledger, batch_id, result)
    step = after_step(plan)
    args.status(ledger, plan, step)
    print("recorded: %s\nNext: %s" % (", ".join("%s %s" % kv for kv in results.items()), step))
    return 0


def main(args, status):
    """status(ledger, plan, step) writes STATUS.md and findings.md (deps.py)."""
    root, main_root = roots()
    ledger = Ledger(main_root)
    problem = ledger.untrusted()
    if problem:
        print("deps.py: refused: %s. Remove it from the repository and run again.\nNext: remove %s/ from the "
              "repository, then `/deps-review audit`" % (problem, FOLDER))
        return 6
    plan = ledger.read_json("plan.json", None)
    if args.baseline:
        if not args.test:
            print("deps.py: --baseline needs --test \"<the project's test command>\"")
            return 2
        ledger.create()
        return baseline(ledger, root, args)
    if not isinstance(plan, dict) or not os.path.isfile(ledger.path("findings.json")):
        print("deps.py: no plan in %s/ yet, so nothing to upgrade.\nNext: `/deps-review plan`" % FOLDER)
        return 0
    args.root, args.status = root, status
    if args.record:
        return record(ledger, plan, args.record, args)
    ids, unknown = resolve(plan, args.batches)
    if unknown or not args.batches:
        print("deps.py: %s: not a batch, its issue, the map or `all` (plan.md lists the batches)"
              % (", ".join(unknown) or "nothing named"))
        return 2
    single = len(args.batches) == 1 and args.batches[0] != "all" and args.batches[0] != plan.get("map")
    if single:
        return one(ledger, plan, next(b for b in plan["batches"] if b["id"] == ids[0]), args)
    return job(plan, ids, args)
