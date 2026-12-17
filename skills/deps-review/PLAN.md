# plan

Orders the ledger's open findings into batches that can each be applied and tested on their own. Writes only the ledger: `plan.json`, `plan.md`, the statuses in `findings.json` and `findings.md`, and `STATUS.md`.

1. **Plan.** Run `python "${CLAUDE_SKILL_DIR}/scripts/deps.py" plan`. No findings yet: it names `/deps-review audit`; run nothing else. Done when the script exits 0.
2. **Read the batches**, in the order the script printed them, which is the order to work them:
   - **security**: per manifest, the advisories fixed within the installed major line, together; then each upgrade whose fix needs a new major, alone; the most severe advisory first. A fix goes on to the latest version of its line when the package is outdated too, and closes that finding as well.
   - **patch-minor**: per manifest, every other upgrade within its major line, together.
   - **major**: each other major upgrade alone.
   - Packages released together (one npm scope or Composer vendor, or a name and its `name-` companions such as react and react-dom) that go to the same version stay in one batch, whatever its kind. So does an upgrade whose target version requires another upgraded package at a version its installed one does not meet (a plugin's peer dependency on its host, read from the registry): the batch title then names each package's own versions.
   - `Depends-on` names the earlier batch that moves the same package; `Left out` lists the advisories no version fixes yet, which stay `open`.
3. **Re-plan.** A batch that has an issue is kept as it was, minus the findings no longer open, and is `done` when none is left; the other batches are rebuilt, and one whose upgrades did not change keeps its ID. IDs are never reused.
4. **Report** the batches in order: ID, kind, title, upgrades with from and to, findings, depends-on, and the left-out advisories with their reason. Ask with options: keep the plan (recommended), or drop findings by ID with a reason: set each to `rejected:<reason>` in `.deps-review/findings.json` and run step 1 again.

**Completion.** Every finding that was `open` or `planned` is in exactly one batch, left out with its reason, or `rejected:<reason>`; `git status --short` shows the same changes as before the run.

**Next step.** Start from the script's last line, `Next: …`, which `STATUS.md` also holds.
