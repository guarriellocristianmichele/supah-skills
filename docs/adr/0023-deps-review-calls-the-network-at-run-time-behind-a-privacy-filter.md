# deps-review calls the network at run time, package managers first, behind a privacy filter

Until deps-review, no skill script talked to the network while it ran: the calibration scripts download corpora once, on a maintainer's machine, and every user-facing script reads only the repository. A dependency review cannot work that way. Whether a version is outdated and whether an advisory affects it are facts about the world that change every day, so `skills/deps-review/scripts/deps.py` asks for them on every run.

## Decisions

- Package managers come first. The script runs the project's own JSON commands (`npm outdated --json` and `npm audit --json`, or the pnpm and yarn equivalents) before any call of its own. Their answers are what the developer sees when they run the same tools, they already apply the project's registry configuration and resolution rules, and the developer can rerun them to check the report. The script's own calls fill what those commands leave out: OSV for the first fixed version (`npm audit` gives a vulnerable range, not a version) and for advisories the package manager misses, and the public registry for repository links, and for latest versions where the package manager has no outdated command (yarn 2 and later).
- Every command and every request goes through `skills/deps-review/scripts/transport.py`. That module alone enforces the network choice, applies the privacy guard and holds the test seam, so a new ecosystem cannot reach the network around them.
- The user chooses once, before the first call. With no choice recorded, `deps.py audit` runs nothing, sends nothing and exits 4 with three options: `allow` (package manager commands, plus OSV and the public registry for public packages), `package-manager` (only the package manager's commands) and `offline` (nothing). The skill asks with options (ADR 0013), and the answer is kept in `.deps-review/network.json` until the user changes it.
- Only public names and versions leave the machine. Each ecosystem filters its packages before any request it makes: for npm, the project's own scope, scopes and default registries that `.npmrc` points away from the public registry, lockfile entries resolved anywhere else, and path, workspace, VCS, URL and alias dependencies. The report lists each filtered package under `not sent` with its reason. The transport then refuses any request whose URL or body still carries a filtered name or scope (exit 5), as a second line behind the filter.
- The package manager's commands reach the registries the project already configures, the same ones its installs reach; the filter governs the script's direct calls. A developer who wants no direct calls picks `package-manager`, and one who wants no traffic at all picks `offline`.
- In tests, recordings replace the network. With `DEPS_REVIEW_REPLAY` set to a folder, every command and request is answered from recorded files and nothing runs; a call with no recording stops the run (exit 3). The fixtures in `tests/fixtures/deps/` were recorded from the real tools with `DEPS_REVIEW_RECORD`, and the test environment puts shims of every package manager first on `PATH` and a dead proxy in front of HTTP, so a real call fails the test. Each fixture holds a private package, and a test checks that its name appears in no recorded request.
- Standard library only (ADR 0002): `urllib` for HTTP, `subprocess` for the package managers, found on PATH's absolute entries only, as the other scripts find `git`.

## Considered options

- Direct calls only (OSV and the registries, no package manager): rejected. The results would differ from what the developer's own tools say, and the script would have to reimplement each manager's resolution and registry configuration.
- Package manager commands only: rejected as the default. `npm audit` gives no first fixed version, yarn 2 has no outdated command, and some registries answer no audit request; it stays available as the `package-manager` choice.
- Asking on every run: rejected. The answer does not change between runs, and a question every time teaches people to click through it.
- Sending private names to OSV, which only answers for public packages: rejected. A name the OSV log never needed is a leak with no benefit.
- Mocking `urllib` and `subprocess` inside the tests: rejected. The tests run the CLI as a user would (the mutation-check precedent), so the seam has to sit at the process boundary, in an environment variable.

## Consequences

- An ecosystem is one module in `skills/deps-review/scripts/ecosystems/` (its interface is in that package's docstring), with a fixture project and recordings under `tests/fixtures/deps/<name>/`, including a private package that never reaches a recorded request.
- Recordings age: an advisory published after recording is absent from the fixtures. The fixtures test the script's reading of real formats, never the state of the world.
- A run with no network, or with a host that cannot be reached, still ends with a report: the affected manifest carries a note saying which source was missing, so a partial result is never shown as complete.
