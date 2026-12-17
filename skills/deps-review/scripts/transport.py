"""Every call deps-review makes outside the machine goes through Transport: package manager commands and
HTTP alike. Three things happen here and nowhere else:

- the network choice: `allow` runs package manager commands and direct HTTP, `package-manager` runs only
  the commands, `offline` runs neither (ADR 0023);
- the privacy guard: a request that carries a name or scope marked private is refused, a last line behind
  each ecosystem's own filter;
- the test seam: with DEPS_REVIEW_REPLAY set to a folder, every call is answered from the recordings in it
  and nothing runs or leaves the machine; a call with no recording raises ReplayMiss. With
  DEPS_REVIEW_RECORD set to a folder, real calls are made and each one is saved there as a recording.
  With both set to the same folder, recorded calls replay and only the missing ones run for real and are
  saved: the way to extend a fixture when the script starts making a new call.

A recording is one JSON file: {"request": ..., "response": ...}.
  command: request {"command": [argv], "cwd": "<dir relative to the root>"}, plus "env": {...} when the
           ecosystem sets variables for the command (a fresh folder recorded as "<fresh folder>"),
           response {"exit": 0, "stdout": "<text, or any JSON value>"} or {"missing": true} (not on PATH)
  HTTP:    request {"method": "GET", "url": ...} or {"method": "POST", "url": ..., "body": <JSON>},
           response {"status": 200, "body": <JSON>}
Requests match exactly, so callers send lists in a stable order. Stdlib only."""
import glob
import hashlib
import json
import os
import re
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request

CHOICES = ("allow", "package-manager", "offline")
# every child gets these, after the caller's own: cmd.exe does not look in the project for an executable,
# and Corepack neither writes a packageManager field into the project nor loads the project's .corepack.env
SAFE_ENV = {"NoDefaultCurrentDirectoryInExePath": "1", "COREPACK_ENABLE_AUTO_PIN": "0", "COREPACK_ENV_FILE": "0"}
USER_AGENT = "deps-review (supah-skills)"
TIMEOUT = 30


class ReplayMiss(Exception):
    """A call the recordings do not answer."""


class PrivacyError(Exception):
    """A request that would carry a private package name."""


def find_exe(name, avoid=()):
    """The full path of name on PATH, searching absolute entries only. On Windows, CreateProcess and
    shutil.which (Python 3.10) look in the current folder first, where a reviewed project could plant
    an npm.cmd; a relative entry, an empty one or the current folder itself is skipped for the same
    reason, and so is any entry inside a folder of avoid (the reviewed repository).
    FileNotFoundError when name is on no such entry."""
    here = os.path.normcase(os.path.abspath(os.getcwd()))
    avoid = [os.path.normcase(os.path.realpath(a)) for a in avoid]
    exts = [""]
    if os.name == "nt":
        exts = [e for e in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(os.pathsep) if e]
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        folder = folder.strip().strip('"')
        if not folder or not os.path.isabs(folder) or os.path.normcase(os.path.abspath(folder)) == here:
            continue
        real = os.path.normcase(os.path.realpath(folder))
        if any(real == a or real.startswith(a.rstrip(os.sep) + os.sep) for a in avoid):
            continue
        for ext in exts:
            candidate = os.path.join(folder, name + ext)
            if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                return candidate
    raise FileNotFoundError("%s: not found on PATH" % name)


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)


class Transport:
    def __init__(self, root, choice):
        self.root = root
        self.choice = choice
        self.private_names, self.private_scopes = set(), set()
        self.commands, self.requests = [], []  # what this run ran and sent, for the report
        self.answers = {}  # (url, accept): the body a GET returned in this run
        self.replay = os.environ.get("DEPS_REVIEW_REPLAY") or None
        self.record = os.environ.get("DEPS_REVIEW_RECORD") or None
        self.recordings = self._load(self.replay) if self.replay else []

    @property
    def commands_allowed(self):
        return self.choice in ("allow", "package-manager")

    @property
    def http_allowed(self):
        return self.choice == "allow"

    # -- privacy ---------------------------------------------------------------------------------------

    def mark_private(self, names=(), scopes=()):
        self.private_names.update(names)
        self.private_scopes.update(scopes)

    def is_private(self, name):
        return name in self.private_names or any(name.startswith(scope + "/") for scope in self.private_scopes)

    def carried_private(self, url, body=None):
        """The private name or scope a request to url with body would carry, or None."""
        path = "/" + urllib.parse.unquote(urllib.parse.urlsplit(url).path).lstrip("/")
        carried = list(strings(body)) + [path]
        for name in sorted(self.private_names):
            # a path segment, with or without a suffix: Packagist asks for /p2/<vendor>/<name>.json
            if any(s == name for s in carried) or re.search("/%s(?=$|[/.~@])" % re.escape(name), path):
                return name
        for scope in sorted(self.private_scopes):
            if any(s.startswith(scope + "/") for s in carried) or ("/" + scope + "/") in path:
                return scope
        return None

    def _guard(self, url, body):
        carried = self.carried_private(url, body)
        if carried:
            raise PrivacyError("refused to send the private %s %s to %s" % (
                "scope" if carried in self.private_scopes else "package", carried, url))

    # -- recordings ------------------------------------------------------------------------------------

    @staticmethod
    def _load(folder):
        found = []
        for path in sorted(glob.glob(os.path.join(folder, "*.json"))):
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            found.append((canonical(data["request"]), data["response"]))
        return found

    def _replayed(self, request):
        """The recorded response, or None when filling a fixture (DEPS_REVIEW_RECORD set too) and the
        call has no recording yet."""
        key = canonical(request)
        for recorded, response in self.recordings:
            if recorded == key:
                return response
        if self.record:
            return None
        raise ReplayMiss("no recording in %s for %s" % (self.replay, key))

    def _save(self, request, response):
        os.makedirs(self.record, exist_ok=True)
        if "command" in request:
            slug = "-".join(request["command"][:2])
        else:
            parts = urllib.parse.urlsplit(request["url"])
            slug = parts.netloc + "-" + parts.path.split("/")[-1]
        slug = re.sub(r"[^A-Za-z0-9.@-]+", "-", slug).strip("-")[:60]
        digest = hashlib.sha1(canonical(request).encode("utf-8")).hexdigest()[:8]
        with open(os.path.join(self.record, "%s-%s.json" % (slug, digest)), "w", encoding="utf-8", newline="\n") as f:
            json.dump({"request": request, "response": response}, f, indent=2, ensure_ascii=False)
            f.write("\n")

    # -- calls -----------------------------------------------------------------------------------------

    def run(self, argv, cwd, env=None, fresh=()):
        """Run a package manager command in cwd, with env added to the environment, and each variable named
        in fresh pointed at a new empty folder outside the repository, removed when the command ends (a
        home or cache the user's and the project's settings cannot reach). Returns (exit code, stdout
        text), or None when the program is not installed. The program comes from PATH's absolute entries
        outside the repository, and the child gets SAFE_ENV: NoDefaultCurrentDirectoryInExePath=1, so on
        Windows cmd.exe does not pick up a node.exe the project plants, and COREPACK_ENABLE_AUTO_PIN=0 and
        COREPACK_ENV_FILE=0.
        Never called when the choice is offline."""
        assert self.commands_allowed, "a command under the offline choice"
        rel = os.path.relpath(cwd, self.root).replace(os.sep, "/")
        self.commands.append(" ".join(argv) if rel == "." else "%s (in %s)" % (" ".join(argv), rel))
        return self._command(argv, cwd, env, fresh)

    def _command(self, argv, cwd, env=None, fresh=()):
        rel = os.path.relpath(cwd, self.root).replace(os.sep, "/")
        request = {"command": list(argv), "cwd": rel}
        if env or fresh:
            request["env"] = dict(env or {}, **{name: "<fresh folder>" for name in fresh})
        response = self._replayed(request) if self.replay else None
        if response is None:
            try:
                exe = find_exe(argv[0], avoid=[self.root])
            except FileNotFoundError:
                response = {"missing": True}
            else:
                with tempfile.TemporaryDirectory(prefix="deps-review-", ignore_cleanup_errors=True) as scratch:
                    real = os.path.normcase(os.path.realpath(scratch))
                    root = os.path.normcase(os.path.realpath(self.root))
                    assert not real.startswith(root.rstrip(os.sep) + os.sep), "a fresh folder inside the repository"
                    folders = {name: os.path.join(scratch, name.lower()) for name in fresh}
                    for folder in folders.values():
                        os.makedirs(folder)
                    child = {**os.environ, **(env or {}), **folders, **SAFE_ENV}
                    done = subprocess.run([exe, *argv[1:]], cwd=cwd, env=child, capture_output=True, text=True,
                                          encoding="utf-8", errors="replace", timeout=600)
                response = {"exit": done.returncode, "stdout": done.stdout}
                if done.stderr.strip() and not done.stdout.strip():
                    response["stderr"] = done.stderr[-2000:]
            if self.record:
                saved = dict(response)
                try:  # JSON output is kept as JSON, so a recording reads and edits like the real thing
                    saved["stdout"] = json.loads(saved.get("stdout") or "")
                except ValueError:
                    pass
                self._save(request, saved)
        if response.get("missing"):
            return None
        stdout = response.get("stdout", "")
        return response.get("exit", 0), stdout if isinstance(stdout, str) else json.dumps(stdout)

    def gh_api(self, path, jq=None):
        """GET path from the GitHub API through `gh api` (the user's own GitHub login), filtered by the jq
        expression when given: (exit code, stdout text), or None when gh is not installed. Under the allow
        choice only, and refused like an HTTP request when the path carries a private name."""
        assert self.http_allowed, "gh api under the %s choice" % self.choice
        url = "https://api.github.com/" + path
        self._guard(url, None)
        self.requests.append("GET %s (gh api)" % url)
        return self._command(["gh", "api", path] + (["--jq", jq] if jq else []), self.root)

    def get_json(self, url, accept=None):
        """GET url, once per run; accept replaces the Accept header (npm's abbreviated metadata) and stays
        out of the recording, which matches on method and url alone."""
        if (url, accept) not in self.answers:  # a run asks each url once: two readers of one answer share it
            self.answers[url, accept] = self._http({"method": "GET", "url": url}, accept)
        return self.answers[url, accept]

    def post_json(self, url, body):
        return self._http({"method": "POST", "url": url, "body": body})

    def _http(self, request, accept=None):
        """The JSON body of a 200 answer; None on any other status. Raises OSError when the host cannot
        be reached, PrivacyError before a private name would leave."""
        assert self.http_allowed, "an HTTP request under the %s choice" % self.choice
        self._guard(request["url"], request.get("body"))
        self.requests.append("%s %s" % (request["method"], request["url"]))
        response = self._replayed(request) if self.replay else None
        if response is None:
            data = None
            headers = {"User-Agent": USER_AGENT, "Accept": accept or "application/json"}
            if "body" in request:
                data = json.dumps(request["body"]).encode("utf-8")
                headers["Content-Type"] = "application/json"
            req = urllib.request.Request(request["url"], data=data, headers=headers, method=request["method"])
            try:
                with urllib.request.urlopen(req, timeout=TIMEOUT) as answer:
                    response = {"status": answer.status, "body": json.loads(answer.read().decode("utf-8"))}
            except urllib.error.HTTPError as e:
                response = {"status": e.code, "body": None}
            if self.record:
                self._save(request, response)
        return response.get("body") if response.get("status") == 200 else None
