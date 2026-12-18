# Skills reach each other through their files, fan out through orchestrate, and call in one direction

The skills work as one set: a sweep hands its copy to ai-slop-prose, an audit asks mutation-check for evidence, large jobs run on parallel agents. Most of them are user-invoked, so they have no description another skill can fire (see the `writing-for-agents` skill mechanics). A skill therefore reaches another in one of three ways:

1. **Model-invoked target** (ai-slop-prose, mutation-check, orchestrate): name the skill in the step, and the agent loads it.
2. **User-invoked target** (ai-slop-design, ai-slop-audit, doc-truth): read the target's mode file or script from where it is installed, `${CLAUDE_SKILL_DIR}/../<skill>/` when the set is installed together, otherwise wherever the agent finds it, and follow it.
3. **Fan-out**: a step over more than three independent units hands them to orchestrate as a job (name, units, profile, unit brief, writable paths). orchestrate sizes the workers to free memory, checkpoints each unit, and goes inline for small jobs. Work that needs every unit at once (duplication counted across files) stays with the caller, before the fan-out or after the merge.

Every companion is optional: each step says what to do when the target is not installed, so a single-skill install still works (ADR 0005).

## Call graph

Calls go one way; no skill calls back into its caller. One row per edge: the caller, the target, what the caller hands it, and what the caller does when the target is not installed.

| caller | target | for | without the target |
|---|---|---|---|
| buyer-panel | orchestrate | interviews in batches of buyers (RUN.md step 9, and the rounds of `fix`, `compare`, `competitor`, `price`, `pitch`) | interviews one buyer at a time, each answer written before the next buyer is read; the round records `interviews: inline` and the report says independence was partial |
| buyer-panel | ai-slop-prose | the report, the pitch, the test kit | each file goes out unswept and says so |
| buyer-panel | ai-slop-design | the smoke-test page in `test` (its `craft` mode, read from its folder) | the landing brief is saved and the user is told to run `/ai-slop-design craft` with it |
| ai-slop-design | ai-slop-prose | visible copy; an audit runs only its scanner script, `scripts/scan.py --json`, from where it is installed: read-only JSON, no rewrite | lists the visible strings that read as copy reflexes |
| ai-slop-design | orchestrate | sweeps of more than 3 files, craft variants, an audit's surfaces, the batches of a `sweep` over several batches, as a graph job (ADR 0016) | files, variants and surfaces one after another; batches in plan order, each committed on the integration branch |
| ai-slop-audit | mutation-check | tautological tests and unguarded behaviour | mutates in memory, never on disk |
| ai-slop-audit | ai-slop-design's scanner | frontend duplication (`designscan.py --json`) | duplication is found by comparing the files, as in any other module |
| ai-slop-audit | ai-slop-design's ledger | reads `.slop-design/findings.md` and `.slop-design/surfaces.json`: when the findings exist and every file of the group is in `.slop-design/surfaces.json`, frontend duplication is marked `handoff:ai-slop-design` | with no ledger, the group is filed as any other duplication finding |
| ai-slop-audit | orchestrate | module scan, also the rows a scheduled run owes or a PARTIAL one left; the batches of a `fix` over several batches, as a graph job (ADR 0016) | rows scanned in inventory order with the same checkpoints; batches in plan order, each committed on the integration branch |
| ai-slop-prose | orchestrate | sweeps of more than 3 files | files swept in sequence |
| doc-truth | orchestrate | more than 3 files | files worked in sequence |
| deps-review | orchestrate | the batches of an `upgrade` over several batches, as a graph job (ADR 0016), one `deps.py upgrade B<n> --worker` per unit, which reads the main checkout's ledger and writes nothing there, the coordinator recording each result with `deps.py upgrade --record`; an audit's pending manifests, more than 3, one `deps.py audit --manifest` per unit, the script checkpointing each manifest into `.deps-review/` under a lock, and a final `deps.py audit` printing the whole run | `deps.py audit` audits the pending manifests one after another with the same checkpoints, and an interrupted run resumes at the next pending one; an `upgrade` over several batches works them one by one in the listed order, each committed before the next |

supah-help reads every SKILL.md and calls none. context-audit, mutation-check, orchestrate and perf-check call no other skill; mutation-check names ai-slop-audit only as a caller whose evidence it supplies.

Not edges: ai-slop-design never calls ai-slop-audit nor reads `.slop-audit/`; cross-module component work stays in its own audit as a token/component batch, and only work outside the frontend files is listed for the user to run with `/ai-slop-audit`, so the code audit's use of the design scanner and ledger stays one-way. mutation-check does not fan out, because it changes the file under test in place and two runs on one checkout would see each other's mutants. context-audit reads one set of transcripts and settings, which is one unit. perf-check does not fan out: benchmarks run in parallel load the machine and skew each other's timings (ADR 0026). buyer-panel's judge runs in its own subagent context, not as a skill.

## Considered options

- Making every skill model-invoked so the Skill tool can fire it: rejected; each description costs context in every session, and the user-invoked skills are heavy, deliberate jobs.
- A shared library imported across skills: rejected; per-skill installs cannot reach files outside their folder, which is why slop-guard carries copies (ADR 0008).
- Two-way calls (ai-slop-prose asking ai-slop-design to sweep a page it is editing): rejected; a cycle can loop, and each pair has one natural owner of the hand-over.

## Consequences

- A new skill that calls another adds its edge to the graph above, says what happens when the target is absent, and gets a supah-help row.
- A skill that fans out names its job, profile and unit brief in the step, as ai-slop-prose and ai-slop-design do.
