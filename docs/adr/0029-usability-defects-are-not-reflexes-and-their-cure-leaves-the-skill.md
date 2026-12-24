# Usability defects are not reflexes, and a cure that changes behaviour leaves the skill

An internal admin console that its owner called unusable passed the design scan with 9 hits, all tier W and all on one class string (issue #104). Its lists were stacks of cards nobody could sort, compare or page through. The catalogue looks for reflexes, and a reflex is wrong only when nothing chose it, so it has no word for a page that fails at its task. ai-slop-design now checks usability as well, under a term, a file and a route to the fix of its own.

## Decisions

- A usability defect is wrong even when it was chosen. A list of 4,000 records with no sort order stays hard to use when the brand asked for it. The keep reasons are `content` (content that does not need the remedy, such as a list short enough to read whole), `a11y`, `vendor` and an explicit line in the brief; `brand` is not one. The rules live in `USABILITY.md`, because the same verdict word would mean two things in `REFLEXES.md`.
- Every rule gets one of four answers on every surface (`pass`, `defect`, `n/a`, `not judged`), with its evidence and the commit it was read at, kept in `.slop-design/usability.md`. What only a rendered page shows is `not judged` without a browser, never `pass`. An unanswered rule must not read as a clean one, which is how the console passed.
- `not judged` does not make an audit `PARTIAL`. `PARTIAL` speaks of files nothing read (ADR 0028); an unopened page is already reported as render not checked (ADR 0015). The usability line stands right under the report's first line and counts the answers nobody could give.
- The scanner takes two rules, `nested-cards` and `table-as-cards`, at tier W and within one file. Size, weight and spacing usually sit inside components a file scan does not follow, so those rules are measured in the browser and judged.
- A number is a threshold only when a source gives it. No source read for this decision gives a spacing ratio, a minimum step between type sizes or a record count at which cards fail. Those rules report the measure as evidence and the judgment decides. The three short values that make `table-as-cards` a candidate are this project's choice, and the rule says so. So is the point where a list has too little data to judge: it only withholds an answer, and never makes a defect.
- A cure that needs new words, props, state or a data call goes into a behaviour batch, one per surface, which names the API change and is worked outside the skill. Sweep and restyle keep their promise that content and behaviour come out unchanged; their content check rests on it. The surface and handoff batches of the same surface depend on its behaviour batch, since it will rewrite the markup they would polish.
- A rule enters `plan` on judged precision, 70% of at least 8 findings on public applications, the bar of ADR 0024. Below it the rule is report-only.
- What each mode fixes follows from what it already changes. A sweep patches a page that otherwise stays as it was, so it fixes presentation defects of planned rules only and lists the rest. A restyle (`craft <surface>`) sets the whole look anew, so it fixes every presentation defect, whatever the rule's status, and lists the behaviour ones. A build (`craft <brief>`) owns its page, so it fixes every defect there, whatever the status or the cure, unless an explicit line in the brief asks for the trait.
- In craft, usability is a step before the direction, not one of its axes. Every axis must differ from the reflex answer, and a sortable table is the obvious answer because it works. Convention wins there.

## Considered options

- Widening "reflex" to cover usability: rejected. `chosen: brand` would excuse an unusable list, and the term would lose the test that makes it useful.
- Letting sweep add sorting and pages: rejected. They often need an API that does not support them, and a sweep that may change behaviour has no content check left to pass.
- All rules in `plan` from the first release: rejected, for the reason ADR 0024 gives: a noisy model-judged category floods the batches.
- A scanner rule for `flat-hierarchy`, as issue #104 suggested: rejected. A file of components shows no sizes, so most hits would be wrong and most defects missed.
- Counting `not judged` as `PARTIAL`: rejected. Every audit without a browser would be partial, and the word would stop pointing at unread files.

## Consequences

- A usability finding read by judgment is written `Hit: usability · <rule> · <what was seen>`; one read from a scanner hit keeps the scanner's form, `Hit: <rule> · <match>`, so the reconcile follows it, and one defect never gets two findings. For a judged finding, under a bare scanner rule name the reconcile would look for a scanner hit, find none and mark a defect still on the page as `fixed`.
- An audit answers a surface's checklist again when its files changed since the answer's commit, when an answer is missing (a ledger older than this decision) or when a browser can now settle a `not judged`. Reflexes already judged stay as they are.
- A box that holds one control and its label is a field, so `nested-cards` passes over it. The rule rests on thin evidence: a few companies' design systems forbid it, one calls it useful, and the general guidelines read for it do not mention it. The rule says this, and the judged sample decides whether it is planned.
- The first judged sample (`docs/research/2026-12-usability-precision.md`) made `missing-pagination`, `missing-sort`, `table-as-cards` and `type-scale` `planned`. `nested-cards` stays report-only at 19 real findings of 32: seven more were boxes around one control and its label, which the judge called cards and the rule now calls fields. The other six had fewer than 8 findings and stay report-only. The two scanner rules keep tier W: in the last of three scans, after the last fix, 12 of 18 and 11 of 16 hits were real.
- A project whose routes the inventory cannot read has directories for units, so the audit asks for up to five addresses to open; without them only the rules the source can settle are answered.
