"""Decide what a scheduled ai-slop-audit run does (SCHEDULED.md step 3, ADR 0027), from the report body's
`Last run` line and the repository it runs in.

  python schedule.py decide --body <file>

Prints one line, its first word the decision:
  first        no `Last run` line: audit every row
  unresolved   the last commit is missing from a shallow clone: `git fetch --unshallow`, then decide again
  rewritten    the last commit is missing from a full clone: audit as a first run and say so
  stop         the last run was COMPLETE and no code changed since: write nothing
  resume       the last run was PARTIAL: audit what its `Left:` line names, plus any code changed since
  audit        the last run was COMPLETE and code changed since: audit the change

Only a `COMPLETE: N/N modules` status stops a run; any other status, a PARTIAL one or one this script cannot read,
resumes. Python 3.10+, standard library only."""
import argparse
import re
import subprocess
import sys

from codescan import find_exe  # git by its full path: the cloned repository could plant a git.exe

LAST = re.compile(r"^Last run: @([0-9a-fA-F]{7,40})\b(.*)$", re.M)
COMPLETE = re.compile(r"\bCOMPLETE: (\d+)/(\d+) modules\b")
LEFT = re.compile(r"\r?\nLeft: (.*)")  # the line right after `Last run`


def parse(body):
    """The report body's state: None without a `Last run` line, else the last commit, whether that run was
    complete, and the items its `Left:` line names (empty when it names none)."""
    last = LAST.search(body)
    if not last:
        return None
    done = COMPLETE.search(last.group(2))
    left = LEFT.match(body, last.end())
    items = [item.strip() for item in left.group(1).split(";") if item.strip()] if left else []
    return {"sha": last.group(1), "complete": bool(done and done.group(1) == done.group(2)), "left": items}


def git(*args):
    return subprocess.run([find_exe("git"), *args], capture_output=True, text=True)


def decide(body):
    state = parse(body)
    if state is None:
        return "first: no `Last run` line in the report body; audit every row"
    sha = state["sha"]
    if git("cat-file", "-e", sha + "^{commit}").returncode:
        if git("rev-parse", "--is-shallow-repository").stdout.strip() == "true":
            return "unresolved @%s: run `git fetch --unshallow`, then decide again" % sha
        return "rewritten @%s: the history no longer holds it; audit as a first run and say so in the comment" % sha
    changed = git("diff", "--quiet", sha, "HEAD").returncode != 0
    if not state["complete"]:
        left = "; ".join(state["left"]) if state["left"] else "every row and pass (no `Left:` line)"
        return "resume @%s: left %s%s" % (sha, left, "; code changed since" if changed else "")
    if changed:
        return "audit @%s: code changed since the last complete run" % sha
    return "stop @%s: No change since @%s" % (sha, sha)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    sub = parser.add_subparsers(dest="command", required=True)
    cmd = sub.add_parser("decide", help="stop, resume or audit, from the report body")
    cmd.add_argument("--body", required=True, help="file holding the report issue's body (or the local report.md)")
    args = parser.parse_args(argv)
    with open(args.body, encoding="utf-8") as f:
        print(decide(f.read()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
