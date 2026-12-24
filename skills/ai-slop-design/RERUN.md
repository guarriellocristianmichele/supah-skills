# Usability on a re-run

Brings `usability.md` up to date with the code and the browser without judging the platform again. The steps are those of `AUDIT.md`. Work out the triggers after step 4's reconcile, for every row of `inventory.md` that is `scanned@<sha>`, `unread:` rows included; a `pending` row is judged whole in step 5. First copy `usability.md` to the scratchpad: the report compares with it.

**Moved.** The unit of a `skipped:removed` row moved or was deleted, and step 4's reconcile tells which, finding by finding:

- **Moved**: other units hold its files now, as when the directories of an older ledger became routes, or a route was renamed. The summary shows `resources/views -> /orders` with the IDs: `Surface:` is already rewritten, and ID, status and keep lines stand. The units that took the files over are `pending` and judged whole, from what is already known (**Judge**).
- **Deleted**: the summary names the finding under `no unit holds a file of`, and its files are gone from disk (**Findings**, Surface deleted).

Either way the row's answers leave `usability.md`. A new unit whose files all sat in a directory that was `skipped:<reason>` takes that status. An open `design-audit` job over directories is not continued: move its state dir aside, since its units are gone.

**Triggers.** Three, and no other. A surface that meets none keeps its rows as they are, commits included.

| trigger | holds when | answer again |
|---|---|---|
| `changed` | a file of the surface changed since the commit of one of its rows, or a row says `defect` and its finding is `fixed` or `stale` | every rule |
| `missing` | a rule has no row (a ledger older than the usability rules has none), its row says `worker failed`, or a `usability ·` finding moved here and no row names it | those rules |
| `browser` | a row is `not judged` for a reason a browser can settle in this run | those rules, on the page (step 8) |

- **Files of a surface**: the ones `surfaces.json` lists for it (for an `unread:` row, the row's own), plus every file named by its rows' evidence and by the `Where:` of the findings those rows name. That way a change in a shared component reaches each surface it was read on.
- **`changed`** holds when `git diff --name-only <sha>`, run once per distinct commit in `usability.md`, names one of those files, or `dirty` in `hits.json` does (`git status --short` for an unread format). It also holds for a row written `<sha>-dirty`, whose commit does not hold what was read, and for a commit git no longer knows. A `defect` whose finding was closed counts as changed whatever the files say: a sync or a batch closed it, and nobody has looked since.
- **`browser`** holds for `render not checked` and `page did not open` once the browser is allowed. It holds for `too little data` only when the user names an environment with realistic data, or says this one was filled. `page did not show it` and `source did not show it` wait for `changed`: opening the same page again shows the same.

**Judge.** The surfaces with `changed` or `missing` are the units of one more orchestrate job, `design-usability-<commit>` with step 4's commit, otherwise set up as in step 5; when an ended job of that name exists, move its state dir aside first, since its checkpoints would pass for this run's answers. The brief is the Usability paragraph of the unit brief alone (for an `unread:` row, the one in UNREAD.md), opened by its first sentence (read-only) and closed by:

> Answer these rules only: `<rules>`; judge no reflex. For the scanner's hits, take the ones of category `usability` that `python <skill dir>/scripts/designscan.py hits .slop-design/hits.json "<unit name>"` prints. Usability findings this unit already has: `<ID · status · Hit · Where, one per line, or none>`. Give each whose rule you answer one line: `<ID> · still there · <file>:<line> · <what is seen now>`, `<ID> · gone · <evidence>`, or `<ID> · not settled · <reason>` when only the open page can tell. Write a finding line only for a defect none of them names.

A `pending` row that already has usability findings (an `unread:` row whose files changed) gets it from "Usability findings this unit already has" on, at the end of its whole brief. So does a row that took over the files of another unit, after this:

> Already judged in this unit's files: findings `<ID · status · Hit · Where, one per line, or none>`; keep lines `<rule · match · reason, one per line, or none>`. These verdicts stand: write no reflex and no keep line for a hit or trait they name. Give each `judgment`, `copy` and `lane` finding among them one of the three lines below, as for a usability finding.

Its findings are those of `findings.md` whose `Where:` names one of its files, wherever `Surface:` puts them; its keep lines, the ones of the hits marked `kept` in what `hits` prints for it.

**Page.** Step 8 on a re-run opens pages for `browser` rows, as they stand once the job above is merged. Ask only when there is one; when some say `too little data`, the same question asks for the address of an environment with realistic data. The sample takes the same draws, from the surfaces with such a row only, so each run reaches pages the last one left; a surface with a finding that waits for the page comes first in its draw. For a waiting row of `shared`, open a route that shows the component. In the directory fallback the addresses asked for are pages of those directories. Judge a page against REFLEXES.md and DIRECTION.md only when no earlier run opened it (`report.md` lists the renders checked); on the others take the measures and answer the waiting rules.

**Findings.** Settle the findings already written before adding one, from the workers' lines and again after step 8. In the scanner's form the reconcile has settled them, and the answer of their rule follows it. A `usability ·` finding moves by what the answer saw, and so does a `judgment`, `copy` or `lane` one that a worker answered:

| status was | defect still there | defect gone |
|---|---|---|
| `open`, `planned` | as it was | `fixed` |
| `fixed`, `stale` | `open` | `fixed` |
| `rejected:<reason>` | as it was | as it was |

- **Still there**: it keeps its ID and its row names it, a rejected one included, so no second finding is written. `Scanned:` takes the commit of this run, as step 7 writes it; `Where:`, what was seen and `Fix:` are rewritten where they changed. The same defect is told by its rule, surface and cure, however the words differ. One that now shows in the scanner's form, or no longer does because a card moved to another file, is still that finding: rewrite its `Hit:`.
- **Read on a directory, in files of several units**: it is gone only when gone in all of them. Otherwise it stays on the first unit where it stands, `Where:` cut to the places there, and each other one gets a finding of its own.
- **Gone**: the code or the page shows the trait is no longer there, or the rule is now `n/a`. A finding several surfaces name is gone when none of their rows answers `defect` with it.
- **Not settled**: only a page can tell, or the worker failed. On `shared` this comes before the rule's `n/a`: a finding that moved there waits for a page that shows the component. The row becomes `not judged` and names its ID after the reason (`render not checked · DS-034`); the finding keeps its status and `Scanned:` as they were, for a run that opens the page.
- **Surface deleted** (**Moved**): a finding no pattern can match (`usability ·`, `judgment`, `copy`, `lane`) is gone with it; one another row still names takes that row's surface. A finding whose surface moved never closes for that: it is answered on the unit that holds its file.
