# publish [B<n>…]

Turns the plan's batches into issues, one per batch plus one map issue, so the upgrades can be worked from the tracker by a person or any agent. Arguments: batch IDs (`B1 B4`); by default every `planned` batch without an issue. The ledger stays in this clone, so each issue carries what the work needs: the upgrades, the commands, the advisories and benefits with their links, the evidence in this code, and its Done-when list.

1. **Route.** When `docs/agents/issue-tracker.md` exists (the mattpocock skills' setup writes it), read it: a GitHub tracker through `gh` is the `github` route; for any other tracker, draft with `--route local`, create each issue by following that file, and record them in step 5. Otherwise the script picks: `github` when `origin` is on GitHub and `gh auth status` passes, else `local`, one file per issue in `.deps-review/issues/`. Read `docs/agents/`, never write it.
2. **Draft.** Run `python "${CLAUDE_SKILL_DIR}/scripts/deps.py" publish [B<n>…] [--route <route>]`. It first syncs the published batches (an issue closed as completed, or a local file with `State: done`, sets its findings `fixed`; closed as not planned, the `wontfix` label or `State: wontfix`, `rejected:wontfix (<issue>)`), then writes the drafts to `.deps-review/drafts/` and lists them numbered. Nothing reaches the tracker in this step. Report every `sync:` line and every issue the script says to close.
3. **Approve.** Show the numbered drafts: title, route, the map it joins and what blocks it, with the full body of the first batch draft. Ask with options: publish all (recommended), publish some by number, or change a draft. A change goes into the draft's file in `.deps-review/drafts/`, keeping its `{{map}}` and `{{B<n>}}` placeholders and its last line, the issue marker; show it again and iterate until the user approves.
4. **Publish.** Run `deps.py publish --approve`, or `--approve B<n>…` for the batches the user picked. It publishes the map first, then the batches in plan order with their `Part of` and `Blocked by` lines filled in, and finally rewrites the map's batch list with the issue numbers. Before each create it searches the issue marker (`<!-- deps-review batch B<n> · … -->`, `<!-- deps-review map -->`) and reuses a match, so a batch never gets a second issue.
5. **Record.** The script records each issue in `plan.json` and the map in `STATUS.md`. For issues created by hand on another tracker, run `deps.py publish --record map=<ref> B1=<ref> …`.

**Completion.** Every approved batch has exactly one issue, which its marker finds; `plan.json` names each one and `STATUS.md` the map; `git status --short` shows the same changes as before the run.

**Next step.** Start from the script's last line, `Next: …`; after the drafts, it is the approval in this conversation.

## Local issues

On the local route the issue is the file `.deps-review/issues/B<n>.md` (the map `.deps-review/issues/map.md`), and its path stands wherever a tracker would use `#<n>`: in `plan.json`, `Part of`, `Blocked by` and the map's list. Its first line is its state: `State: open` when published, `State: done` or `State: wontfix` set by whoever closes it; a re-publish rewrites the body and keeps that line.
