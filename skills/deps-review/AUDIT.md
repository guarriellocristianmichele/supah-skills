# audit [path]

Lists every outdated dependency and every known advisory under `path` (default: the repository root), each with its source. Changes no tracked file.

1. **Status.** Read `.deps-review/STATUS.md` when it exists: its network choice and its last next action.
2. **Network choice.** Run `python "${CLAUDE_SKILL_DIR}/scripts/deps.py" audit [path]`. Exit 4 means no choice is recorded and nothing was sent: ask with options, using the three choices the script printed (`allow` first, recommended), then run again with `--network <choice>`. A user who names a choice up front, or asks to change it, gets it passed the same way. Done when the script exits 0.
3. **Read the report.** For each manifest: advisories by severity, each with its package, installed version, advisory id and link, first fixed version and sources; outdated packages grouped by `major`, `minor`, `patch`, each with installed, wanted and latest and the repository link; the packages under `not sent` with their reason; every `note` (a missing tool, a failed command, an unreachable host), which makes that manifest's result partial. Done when every manifest's lines are accounted for.
4. **Report to the user.** Advisories first, the most severe on top, then outdated packages, then what was not sent and why, then the partial notes. Quote only what the script printed: a benefit, a breaking change or a reason to upgrade that the report does not carry stays out. An advisory with first fixed `unknown` says so and links the advisory.

**Completion.** Every manifest in `.deps-review/inventory.md` is `audited@<sha>`, or `failed:<reason>` and named in the report; every advisory and outdated package of the report reached the user with its source; `git status --short` shows the same changes as before the run.

**Next step.** Start from the script's last line, `Next: …`, which `STATUS.md` also holds; put `/clear` before a command that reads the ledger.
