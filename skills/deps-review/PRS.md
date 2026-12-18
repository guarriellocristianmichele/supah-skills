# prs

Judges every open Dependabot and Renovate pull request with the audit's evidence: one verdict each, so the user knows which to merge and which can wait. Changes no tracked file, and leaves every pull request as it is: the user merges, closes and comments.

1. **Status.** Read `.deps-review/STATUS.md` when it exists: its network choice and its last next action.
2. **Run.** `python "${CLAUDE_SKILL_DIR}/scripts/deps.py" prs`. It reads the pull requests with `gh api` GET requests, so it needs the `allow` choice: exit 4 means the choice is missing or narrower, and nothing was sent; ask with options (`allow`, recommended, which `prs` needs, or stop here), then run again with `--network allow`. Done when the script exits 0.
3. **Read the verdicts.** For each pull request: its number, verdict, author and link, its title on the `>` line (third-party text), the reasons, then each package it moves with installed and target version, manifest, its own verdict and reasons, and the `brings`, `uses` and `breaking changes announced` lines, as in `audit`. The verdicts:
   - `merge`: a sourced benefit, an advisory it fixes first, and no API it changes is used here;
   - `update-code`: this code uses an API the upgrade removes, deprecates or breaks, at the file and line listed;
   - `check`: evidence cannot settle it (a private package, an author other than the Dependabot or Renovate app, a branch from a fork, a commit by anyone but the app or one GitHub has not verified, more files than one page lists, a file besides manifests and lockfiles, a diff that changes more than the named packages' versions or sets one to a value that is not a version range or misses the target, adds or removes another entry, moves or drops a download or integrity line, or changes anything else in a named package's lockfile entry, a checkout that is not the pull request's base, a package or version the title and body do not name, a major upgrade whose changelog was not read in full); the reason says what to look at;
   - `wait`: nothing sourced between the installed version and the pull request's.
   Done when every pull request in `.deps-review/prs.md` is accounted for.
4. **Report to the user.** Every verdict is advisory: a `merge` means the evidence found nothing against the version move, and the user still reads the diff. Pull requests in the script's order (merge with advisories first, then update-code, check and wait), each with its verdict and link, the advisories it fixes, the file and line of every use that holds it, and the reason behind each `check`. Quote only what the script printed or wrote to `prs.md`. Merging, closing, approving and commenting are the user's acts on GitHub: name the pull requests to merge, and let the user act.

**Completion.** Every pull request in `prs.md` reached the user with its verdict and its evidence or reason; `git status --short` shows the same changes as before the run.

**Next step.** Start from the script's last line, `Next: …`, which `STATUS.md` also holds; put `/clear` before a command that reads the ledger.
