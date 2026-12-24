# Plan

Group the ledger's open findings into ordered batches that `sweep B<n>`, `craft <surface>` and `publish` can each take on their own. Like the audit, this mode never changes a source file: it writes `.slop-design/plan.md`, the statuses in `findings.md` and `STATUS.md`, nothing else (SKILL.md, Ledger).

1. **Load**: read `STATUS.md`, `inventory.md`, `findings.md` and, on a re-plan, `plan.md`. Read each usability rule's `Status:` and `Cure:` in `USABILITY.md` (in this folder): `grep -E '^(## |- (Status|Cure|Render):)'` on it prints them. Without `findings.md` there is nothing to plan: say so and name `/ai-slop-design audit`. When `inventory.md` still has `pending` rows, ask with options: plan the scanned surfaces now (recommended; the plan's header names the pending ones) or resume the audit first. Nothing is read from `.slop-audit/`: the frontend duplication ai-slop-audit marks `handoff:ai-slop-design` is already in this ledger as the design audit's own findings, and this plan owns it.
2. **Freshness**: stale findings are marked before anything is batched.
   - Rescan: `designscan.py --surfaces .slop-design/surfaces.json --out .slop-design/hits.json --keep .slop-design/keep.tsv`, then `designscan.py reconcile .slop-design/findings.md .slop-design/hits.json --keep .slop-design/keep.tsv --write`. The whole inventory goes in one run, so duplication still counts across the platform; files unchanged since their surface's `scanned@<sha>` give the same hits as before, and the reconcile settles the changed ones: a scanner finding whose hit is gone becomes `fixed`, one a keep line now covers `rejected:kept`, a `fixed` or `stale` one whose hit is back `open`. Read only the summary it prints.
   - Judgment, copy, lane and usability findings are `unchecked` by the reconcile (no pattern can tell). For each one whose `Where:` files appear in `git diff --name-only <its Scanned sha>` (a `Scanned: <sha>-dirty` one was read in uncommitted changes, so read it again whatever the diff says), read the finding again in the file as it is now: when it no longer reproduces, set its status to `stale`; when it does, set `Scanned:` to the current commit. A usability finding only an open page can show (`Render:` in USABILITY.md) keeps its status and its `Scanned:`, for the next audit. The rest stay as they are.
   - New hits the reconcile lists are not judged here: the plan's header counts them as unjudged, for a re-run of `/ai-slop-design audit`, and no batch holds them. Routes and files added since the audit also come in through that re-run; the plan does not rebuild the inventory.
3. **Sort** every `open` finding, and every `planned` one whose batch has no issue. First set aside the **report-only** ones: a finding of category `usability` whose `Hit:` names a rule with `Status: report-only`, as `usability · <rule>` or, for a scanner hit, as the bare `<rule>`. Each stays `open` (a `planned` one goes back to `open`), is counted in the plan's header and is in no batch, handoff batches included. Every other finding goes into one kind, testing in this order:
   - **behaviour**: a usability finding whose cure changes what the page does; one with a presentation cure goes on to the kinds below. Its `Fix:` opens with the answer; without one, take the rule's `Cure:`, and when that says `either` apply the test in USABILITY.md, Findings. `table-as-cards` is always behaviour, since column headings are new words.
   - **handoff**: a `Hit: lane · <lane>` finding, and every other finding left on a surface that has one. The restyle gives the page a new direction and its own sweep fixes what is left, so a patch made first would be undone.
   - **token/component**: a finding of `repeated-class-string`, `duplicate-css-block`, `untokened-colour` or `role-split`, and any finding whose `Fix:` needs one new token, component or component variant on more than one surface. They are grouped by what they introduce: one **group** per token set (a palette, a type scale, a radius scale) or per component, named `T1` upward.
   - **surface**: everything else, by its `Surface:` unit (a route, `shared`, or a directory in the fallback): that unit's scanner reflexes, judgment-only finds, copy and presentation defects.

   A finding that fits no batch is rejected with a reason in its status, never left out: its unit is `skipped:<reason>` in `inventory.md` (`rejected:<reason>`), its file is vendored or generated (`rejected:generated`), or the user drops it in step 6 (`rejected:<their reason>`).
4. **Batch**, token/component first, so the surface fixes and restyles already use the new tokens and components:
   - **token/component**, per group, in three steps that keep the platform working batch to batch. One **expand** batch adds the token or component (theme file, `@theme` block, CSS custom properties, the component file) and changes no caller. Then **migrate** batches replace the copies with it, one per set of at most 5 surfaces or 40 frontend files that carry copies (inventory order, `shared` first), each depending on the expand. Last, one **contract** batch removes what the copies leave behind (the old CSS block, the class string nothing uses any more, an alias kept while migrating) and depends on every migrate batch of its group; when nothing is left behind, it is the platform rescan that closes the group. The group's findings are in the contract batch, which closes them; expand and migrate batches name them under `Serves:`.

     Before writing a contract batch, grep its **reach** over every file of `surfaces.json`, not only the files the findings name: the spelling its guard will refuse and each use of a variant it removes. Every file in the reach that the contract's own `Files:` does not hold goes into a migrate batch of the group (one with room under the limit, else a new one), so the contract lands on a platform with no copy left. When it flips a default, the files that use the component or token without setting that value take the new one: their surfaces join the contract's `Surfaces:`, so its render check covers every page the flip restyles.

     A `role-split` group's expand batch creates the role's component in the shared folder (`designscan.py system` names it; `components/ui/` when there is none) with one value per property. Before writing that batch, ask with options which value it takes: the values from the finding's counts, the most used first, each naming the surfaces it changes. The most used value is never taken without asking, because the minority can be the new direction (ADR 0021).
   - **behaviour**: one batch per unit with such findings, depending on the migrate batches whose files it shares, so the new markup is written with the new tokens and components. It is a request for development work: no sweep or restyle may change what a page does. Batches of other surfaces do not wait for it, the ones that share its files included.
   - **surface**: one batch per unit with findings, depending on the migrate batches whose files it shares and on the behaviour batch of its unit, which rewrites the markup this one would polish.
   - **handoff**: one batch per lane, holding every surface that sits in it, depending on the migrate batches whose files they share and on the behaviour batch of each of its surfaces. It is worked with `/ai-slop-design craft <surface>`, one surface after another: the first sets the direction and the next ones reuse it (CRAFT.md, Restyle).

   IDs are `B<n>` in plan order: every token/component batch, then the behaviour batches, then the surface batches (both `shared` first, then inventory order), then the handoff batches. They are never reused: a re-plan keeps each batch that has an issue as it is, minus the findings no longer `open` or `planned` and with the units its findings now name in place of any in its `Surfaces:` that the inventory no longer has, and numbers new batches from the plan's `Next:` line. A kept surface or handoff batch that is not `done` adds a new behaviour batch of its surfaces to its `Depends-on:`.
5. **Checks**, written on every batch, the ones its issue and its sweep run. A behaviour batch has `usability` in place of `rescan`:
   - **rescan**: for surface and handoff batches, `designscan.py --keep .slop-design/keep.tsv <files>` exits 0; files in an unread format stay out of the command, which exits 2 on them, and the line asks instead that the text their findings name is gone. A token/component batch's files can still hold later batches' findings, so for those the platform rescan and `designscan.py reconcile .slop-design/findings.md .slop-design/hits.json --keep .slop-design/keep.tsv --json` show no new hit in the batch's files (expand), no copy of the group left in them (migrate), or the group's findings `fixed` (contract).
   - **usability** (behaviour batches only): for each finding, what a person can now do or see on the surface that makes its rule answer `pass` (USABILITY.md), its API change included.
   - **content**: every visible string, link, form field, handler and accessible name in the batch's files is unchanged against a snapshot taken before the batch, except the words a finding's `Fix:` removes once what they told the reader is in the text that stays (SWEEP.md step 5). For a behaviour batch: every fact, link, action and accessible name the surface had can still be reached, and what is new is what `Change:` asks for.
   - **render**: where the user allows a browser, no horizontal scroll (`document.documentElement.scrollWidth` not above `clientWidth`) at 390, 768 and 1440 pixels on each of the batch's surfaces; without one, the batch is reported as render not checked. A behaviour batch also names the layout its `Change:` gives a phone.
6. **Write** `plan.md` in the format below, set every batched finding to `planned`, rewrite `STATUS.md` (finding counts, next action `/ai-slop-design publish`, or `/ai-slop-design sweep all` when more than one batch qualifies for it (SWEEP.md, Several batches), else the `Work:` line of the first batch no other blocks; with no batch at all, say that the plan is empty and why), and show the batches in order: ID, kind, title, files, findings, depends-on. Ask with options: keep the plan (recommended), drop findings by ID with a reason (they become `rejected:<reason>` and the plan is rewritten), or split a batch named by ID.

**Completion.** Every finding that was `open` after step 2 is report-only, still `open` and counted in the header, or in the `Findings:` of exactly one batch or `rejected:<reason>`; every token/component group has one expand batch, at least one migrate batch depending on it and one contract batch depending on every migrate batch; every behaviour batch has its `API:` line, and the surface and handoff batches of its unit name it in `Depends-on:`; every handoff batch names its lane and surfaces; every batch has files, checks and a `Work:` line; and no source file changed (`git status --short` shows what it showed before the run).

## plan.md

The batch format is the contract with `sweep B<n>`, `craft <surface>` and `publish`: one `## B<n>` block per batch, then one `Key: value` field per line, in this order, lists comma-separated, `none` when empty.

```markdown
# Design plan @a3f8d70

Coverage: COMPLETE 12/12 surfaces
Findings: 41 planned, 2 rejected, 3 stale; 0 unjudged new hits
Report-only: lost-state 3, flat-hierarchy 2; in no batch
Next: B9

## B1 · token/component:expand · `--color-brand` for `#6d28d9`
Group: T1 · token `--color-brand` replaces `#6d28d9`
Surfaces: shared
Files: app/globals.css
Findings: none
Serves: DS-004
Depends-on: none
Change: add `--color-brand: #6d28d9` to the `@theme` block; no caller changes.
Checks:
- rescan: the platform rescan and `reconcile --json` show no new hit in app/globals.css
- content: app/globals.css keeps every rule it had
- render: none, no caller changes
Work: /ai-slop-design sweep B1
Status: planned
Issue: none

## B4 · behaviour · a table that sorts on /orders
Surfaces: /orders
Files: app/orders/page.tsx, components/orders/OrderCard.tsx, lib/api/orders.ts
Findings: DS-034, DS-035
Depends-on: B2
Change: orders are rows of a table with the columns number, customer, date, amount and state, newest first; date and amount sort from their headers, which show the current order; on a phone each order is a list row with its number and amount.
API: DS-034 none needed; DS-035 needs `sort` and `direction` on `GET /api/orders`
Checks:
- usability: two orders can be compared by amount in one column (DS-034); the oldest order comes first in one click, and the header says so (DS-035)
- content: every fact and link of the order card is in its row or one step from it
- render: no horizontal scroll at 390, 768 and 1440 on /orders; at 390 the list rows replace the table
Work: development outside this skill: /to-spec, or /implement once the batch is published
Status: planned
Issue: none

## B7 · handoff · cream and clay on /about, /team
Lane: Cream ground, high-contrast serif display, terracotta or clay accent.
Surfaces: /about, /team
Files: app/about/page.tsx, app/team/page.tsx, components/about/Hero.tsx
Findings: DS-021, DS-022, DS-030
Depends-on: B3
Change: a new direction for both pages, away from the lane; DS-021 and DS-022 are fixed by the restyle's sweep.
Checks:
- rescan: `designscan.py --keep .slop-design/keep.tsv <the files above>` exits 0
- content: the restyle's inventory of strings, links, fields, handlers and accessible names matches
- render: no horizontal scroll at 390, 768 and 1440 on /about and /team
Work: /ai-slop-design craft /about, then /ai-slop-design craft /team
Status: planned
Issue: none
```

In the example DS-034 is a finding of `table-as-cards` and DS-035 one of `missing-sort`.

- **Report-only**: the header's count of the findings step 3 set aside, per rule, `none` when there are none.
- **Heading**: `## B<n> · <kind> · <title>`. `<kind>` is one of `token/component:expand`, `token/component:migrate`, `token/component:contract`, `behaviour`, `surface` or `handoff`.
- **Reach**: contract batches only, after `Serves:`: the reach of step 4, as `git grep -E` patterns separated by ` · `, each one that no file outside the batch's `Files:` matches once its migrate batches are done.
- **Group** and **Serves**: token/component batches only. `Serves:` lists the group's findings that the expand or migrate step works toward; on the contract batch they are in `Findings:` and `Serves:` is `none`.
- **Lane**: handoff batches only, the lane as REFLEXES.md names it.
- **Surfaces**: the units the batch touches. **Files**: the files it may edit; for a surface or token/component batch, the files its findings and the group's copies name, for a handoff batch every file of its surfaces in `surfaces.json`, for a behaviour batch the files its findings name and the data calls behind them, where the work starts: it may need files outside them.
- **Findings**: the IDs this batch closes; every planned finding is in exactly one batch.
- **Depends-on**: the batch IDs that must be `done` first.
- **Change**: one paragraph of what the batch changes and what stays; for a behaviour batch, what the interface must do, in terms a developer can estimate: columns, orders, page size, states and their words, the phone layout.
- **API**: behaviour batches only, after `Change:`: per finding, what its data call allows, `supports it` with the parameter, `needs <change>`, `not read, <where the call is>` for a call outside the repository, or `none needed` when the cure uses what the page already loads. A finding whose `Fix:` has no `API:` gets it from the data call, read now.
- **Checks**: the lines of step 5, with the batch's own files and surfaces.
- **Work**: the command that works the batch: `/ai-slop-design sweep B<n>`, or `craft <surface>` for each surface of a handoff, in order. A behaviour batch's line is `development outside this skill`, followed by `/to-spec`, or `/implement` once the batch is published, where those skills are installed (`docs/agents/issue-tracker.md` exists, or the session lists them); it runs nothing.
- **Status**: `planned` until the batch is worked; `done` once every ID in `Findings:` is `fixed`, `stale` or `rejected:<reason>`, and for an expand or migrate batch once its checks pass. A behaviour batch gets there through its closed issue (PUBLISH.md, Sync), or unpublished through the next `audit` and `plan`.
- **Issue**: `none` until publish writes `#<n>` or the local file path.
