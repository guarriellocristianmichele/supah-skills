# Usability

A **usability defect** is a trait of a surface that gets in the way of the task it exists for. It is wrong even when the brand chose it, where a reflex is wrong only when nothing did. A cleaner look is no answer to one: judge each rule by whether someone can finish the task.

## Answers

Every rule gets one answer on every surface, with evidence someone else can check:

- `pass`: the surface meets the rule, or a keep reason excuses it. Evidence: file and line, a measure or a screenshot; for a kept trait, the reason and what it rests on.
- `defect`: the surface breaks the rule. Evidence as for `pass`. It is also a finding. A rule met at one width and broken at another is a `defect`, and the evidence names the width that breaks it.
- `n/a`: the rule does not reach this surface (its **Applies** line, or the category's line under Usability exceptions in `CATEGORIES.md`). Evidence: which of the two.
- `not judged`: nobody could tell. Evidence: one of the reasons below, word for word, then ` · ` and any detail (`page did not open · sign-in`).

| reason | when | what can settle it |
|---|---|---|
| `render not checked` | the rule needs the page and nobody opened it: no browser, no address, or outside the sample | a browser |
| `page did not open` | it was tried and showed a sign-in, an error or another page | a browser, once the page opens |
| `page did not show it` | the page was open and its part still could not be seen | a person, or a change to the page |
| `too little data` | the list was empty or nearly so (Too little data, below) | an environment with realistic data |
| `source did not show it` | the code that decides is outside the repository, such as a packaged component or another team's API | the owner of that code |
| `worker failed` | the surface was not judged at all | the next audit |

**Render** decides what source alone may answer:

- `no`: source settles the rule.
- `yes`: without the page open, the answer is `not judged`.
- `part`: the line says what the page has to show. A defect proven in source stands without it; a `pass` waits until the page has shown its part, and is `not judged` until then.

The `shared` unit has no page: there a `yes` or `part` rule is `n/a` unless source proves a defect, and the surfaces that show its components answer it.

**Keep** reasons are `content`, `a11y`, `vendor`, and `brief` for an explicit line in the brief. `brand` is never one.

**Threshold** holds a number only where a source gives it as a limit. Under `none`, report what you measured as evidence and judge it.

## Too little data

A list in a development environment is often empty, and a page without records cannot show how it works with them. No source gives the number of records a judgment needs, so the cut is this project's choice and only withholds answers:

- **Empty** (`records` in `MEASURE.md` is 0 and the screenshot shows none): every rule whose **Render** line is `yes` or `part` is `not judged` with `too little data`.
- **Nearly empty** (`endsInFirstScreen` is true at 1440x900 and there is no further page): `lost-state`, `missing-state` and `unclear-page` are `not judged` with `too little data`, since the place to return to, the time and what needs attention only show with more. The other rules are answered from the records there are.

A defect that the page or the source already shows stands in both cases. The short list is no ground for `n/a` or for a `content` keep reason: those rest on a limit the source shows.

Once the pages of the run have been opened, ask once with options about every such list together: the address of an environment with realistic data (recommended: the rules that wait are answered there, in this run); the user fills this one and says when (the same, on these pages); or go on without (those rules stay `not judged`, and the report says why). With one of the first two, open those pages again and measure them. The data is the user's to make: create, edit or delete no record, and run no seeder.

## Findings

A `defect` is a finding of category `usability`, one per rule and surface, its `Where:` naming every place:

- `Hit: usability · <rule> · <what was seen>`. The prefix is what keeps the reconcile from closing it.
- `Fix:` opens with the cure, `presentation:` or `behaviour:`. The test is the same for every rule: new words, props, state or a data call mean behaviour, anything else is presentation. When one rule needs both cures on a surface, write one finding per cure.
- For `missing-sort` and `missing-pagination`, `Fix:` ends with what the data call allows: `API: supports it`, naming the parameter, or `API: needs <change>`. Read the call (loader, query, client function, controller) before writing it. When it is outside the repository and nobody could read it, write `API: not read, <where the call is>`.

## Scanner hits

`nested-cards` and `table-as-cards` also arrive as scanner hits, category `usability`. Judge each hit once, by its rule below and that rule's **Keep** reasons:

- It breaks the rule: write the finding in the scanner's form, `Hit: <rule> · <match>`, so the reconcile follows it, with a `Fix:` as under Findings. The rule's answer is `defect` and names every such finding; write no `usability ·` finding for the same place.
- A keep reason holds, or the hit is `fp`: write a keep line that ends with the file, `<rule><TAB><match><TAB><reason><TAB><file>`, as the scan printed it. These matches say what the boxes look like, `<Card> in <Card>`, so a line without the file would keep the same nesting on every surface. It is the evidence for a `pass` once you have read the rest of the surface.
- Hits with one match in one file get different verdicts: write no keep line, since it would keep them all. Each is a finding, the kept ones with status `rejected:<reason>`.

The scanner reads one file at a time, so no hit is no `pass`. Look yourself for a card whose box, contents or loop is in another file; for the values it does not count, those a card takes as props (`<Card title={o.number} extra={o.total}/>`, `<Row value={o.number}/>`) and those of a card component written in the same file (`<OrderCard order={o}/>`); and for the sections and repeated entries a Filament class builds in PHP; what you find there is a `usability ·` finding.

## Status

**Status** says where a rule's findings may go: `planned` rules enter a plan's batches; `report-only` ones stay in the report and the ledger. A rule becomes `planned` once at least 70% of 8 or more judged findings were real (ADR 0024, ADR 0029). The counts behind each line are in `docs/research/2026-12-usability-precision.md` in the supah-skills repository.

The sources, their quotes and their dates are in `docs/research/2026-12-design-usability.md` there, under the rule's name.

# Rules

## missing-pagination

- Status: planned
- Cure: behaviour
- Render: no
- Matches: a list that can grow and is not split, or is split but does not show the total and the position in it. The total is the number of records; a number of pages alone does not give it. Pages, load more and infinite scroll all split a list; the fault is a missing total or position, whichever is used.
- Hurts: nobody can tell how much there is, how far they are, or reach a record they know is further on.
- Applies: every surface with a list that can grow with use.
- Keep: `content` for a list with a known limit or shorter than the threshold; `vendor`; `brief`.
- Threshold: 3 to 4 screens; a collection shorter than that can be shown whole (USWDS).
- Evidence: the line that renders the list, and the data call with the limit it asks for or the lack of one.
- Fix: split the list and show the range and the total ("41 to 60 of 1,204"), with a size the data call can serve.
- Source: NN/g, Alternatives to Pagination on Product-Listing Pages; Carbon, Pagination; MOJ Design System, Pagination; USWDS, Pagination

## missing-sort

- Status: planned
- Cure: behaviour
- Render: no
- Matches: records carrying a date, an amount, a name or a state that cannot be ordered by it; or a list that can be ordered and does not show the current column and direction.
- Hurts: the oldest, the largest or the late one is found by reading every record, and an order nobody states cannot be trusted.
- Applies: every surface with a list of records that can grow with use.
- Keep: `content` for a list short enough to read whole, or one whose fixed order is its meaning (a queue, a ranking, a timeline); `vendor`; `brief`.
- Threshold: none; name the fields users would order by.
- Evidence: the line that renders the list or its header, and the data call with the order it asks for.
- Fix: sortable headers, or a sort control where there is no header, on the fields that matter; a stated initial order; the active column and direction shown and exposed with `aria-sort`.
- Source: NN/g, Data Tables; Carbon, Data table; Primer DataTable; Baymard, Product List UX · that every list of records needs sorting rests on judgment

## table-as-cards

- Status: planned
- Cure: behaviour
- Render: no
- Matches: records with the same fields drawn as a stack or grid of cards, where users compare or look up rather than browse. Cards of unlike things, a dashboard's panels, long text and a product grid with images are not this.
- Hurts: the eye starts again on every card, so two records cannot be compared field by field.
- Applies: every surface with a list of records that can grow with use.
- Keep: `content` for records people browse by picture or read as prose; `vendor`; `brief`.
- Threshold: none; report the number of fields each card repeats and the number of records. The scanner's hits start at three short values: that number is this project's choice, no source gives one.
- Evidence: the loop and the card it repeats, with the fields named.
- Fix: a table; name its columns in order, the one that identifies the record first, and say what it becomes on a phone (a list with the two facts that matter, or a scrolling table with its first column fixed).
- Source: NN/g, Cards; NN/g, Data Tables; USWDS, Card; Material Design 1, Cards

## heavy-filters

- Status: report-only
- Cure: either; presentation when moving or tightening the panel is enough, behaviour when it needs a list of active filters, a way to remove one, or a panel that opens
- Render: part; the page shows whether the panel pushes the results down
- Matches: a filter panel that pushes the results out of sight; or active filters that are not listed, or cannot be removed one by one. Filters above a list are not a fault in themselves.
- Hurts: users scroll past the controls to see what they did, and forget a filter that still hides records.
- Applies: every surface whose list can be filtered.
- Keep: `content` for a surface where setting the filters is the task (an advanced search); `vendor`; `brief`.
- Threshold: none; report how far down the first result starts and how many inputs come before it.
- Evidence: where active filters are rendered and cleared in source; the first result's position on the page.
- Fix: the few filters people use most in view and the rest behind one control; each active filter listed beside the results with its own remove, plus one to clear all.
- Source: Baymard, Display "Applied Filters" in an Overview; NN/g, Data Tables; Carbon, Filtering; NN/g, Mobile Faceted Search with a Tray · that a panel pushing results down is a defect rests on judgment

## lost-state

- Status: report-only
- Cure: behaviour
- Render: part; the page shows whether going back lands on the same place in a list that grows as it is read
- Matches: going back from a record loses the filters, the order, the page or the place in the list; or, on the web, filters, order and page are not in the URL. A list that starts clean on a new visit is sound.
- Hurts: working through a queue starts over at every record, and a view cannot be shared or bookmarked.
- Applies: every surface with a list that opens records, or that can be filtered, ordered or paged.
- Keep: `content` for state that must not be in a URL (personal data in a search); `vendor`; `brief`.
- Threshold: none; name the state that is lost.
- Evidence: where the state is kept (URL parameters, memory, a store) and what the link back does.
- Fix: read and write filters, order and page as URL parameters, and restore the position on the way back.
- Source: Primer, Filter; Primer, Pagination; W3C TAG, Identifying Application State; Baymard, Back Button; Baymard, Return Users to the Same Place

## flat-hierarchy

- Status: report-only
- Cure: presentation
- Render: yes
- Matches: neighbouring elements of different importance that share size, weight and colour, so nothing leads; or bold used so widely that it marks nothing. Siblings of equal rank, such as the rows of a table, should look equal.
- Hurts: every fact has to be read to find the one that matters.
- Applies: every surface.
- Keep: `content` for elements that really are of equal rank; `a11y`; `vendor`; `brief`.
- Threshold: none; report the size, weight and colour the neighbours share.
- Evidence: a screenshot, with those values for the elements named.
- Fix: say which fact leads, then set it apart by size, weight or colour and quieten the others; `low-contrast` still holds for what is quietened.
- Source: NN/g, Visual Hierarchy; Atlassian, Spacing; NN/g, Pairing Typefaces; Atlassian, Applying typography; Carbon, Typography

## type-scale

- Status: planned
- Cure: presentation
- Render: yes
- Matches: more text sizes on one page than it has levels, or sizes too close to tell apart. Text that is too small is `tiny-text`.
- Hurts: sizes stop saying which text is a title, which is content and which is a detail.
- Applies: every surface; an editorial page carries a wider range than a product screen.
- Keep: `content` for a page that really has that many levels; `a11y`; `vendor`; `brief`.
- Threshold: none; design systems ship more sizes than the general advice allows, so list every size in use and what it marks.
- Evidence: the computed sizes on the page, each with an element that has it.
- Fix: name the sizes to drop and the size that takes over each one's text, from the project's own scale.
- Source: NN/g, Visual Hierarchy; NN/g, 5 Principles; Atlassian, Applying typography

## nested-cards

- Status: report-only
- Cure: presentation
- Render: no
- Matches: a card inside a card. A card is a component named so, or a box with rounded corners, a border or shadow, and padding. Fields, buttons, badges, alerts, code blocks, dialogs, menus and a card's own header, body and footer are not cards. A box that holds one control and its label is a field.
- Hurts: each box says "separate thing", so boxes in boxes hide what belongs together and cost width.
- Applies: every surface.
- Keep: `content` when the inner box is an object of its own that is moved, picked or opened; `a11y`; `vendor`; `brief`.
- Threshold: none; report how many boxes surround the content.
- Evidence: both containers, with file and line.
- Fix: name the container to remove, the inner one unless the outer holds nothing else, and let a heading, space or a divider do its work.
- Source: ServiceTitan Anvil, Card; Equinor EDS, Card; Persona, Card · the evidence is thin: a few companies' design systems forbid it, one calls it useful (Genesys Spark), and the general guidelines do not mention it

## spacing

- Status: report-only
- Cure: presentation
- Render: yes
- Matches: gaps inside a group as large as, or larger than, the gaps between groups. A group that a border or a background already holds is not this.
- Hurts: a label seems to belong to the wrong field, and a page reads as one undivided run.
- Applies: every surface; forms suffer most.
- Keep: `content` for items that form one even series; `a11y`; `vendor`; `brief`.
- Threshold: none; report both gaps.
- Evidence: the gap inside the group and the gap to the next, measured between named elements.
- Fix: name the gap to close or open and the step of the project's spacing scale it takes.
- Source: NN/g, Proximity; Atlassian, Spacing; Carbon, Spacing

## unclear-page

- Status: report-only
- Cure: either; presentation when an element already there has to lead or step back, behaviour when a title, a label or a count is missing
- Render: part; the page shows whether purpose, urgency and next step can be seen on arrival
- Matches: a page that does not show what it is for, what needs attention or what to do next; or primary actions that compete. An action repeated on every item of a list (Add to cart) is one action. Wording counts only when it hides the purpose or the action; its style is for ai-slop-prose.
- Hurts: a new user cannot start, and a returning one cannot see what is waiting.
- Applies: every surface.
- Keep: `content` for a page whose one content is its purpose (an article); `a11y`; `vendor`; `brief`.
- Threshold: one primary action per page, outside the header, dialogs and side panels (GOV.UK, Carbon, Primer, Atlassian; Apple allows one or two).
- Evidence: the page's title, the actions styled as primary with file and line, and a screenshot of the first screen.
- Fix: a title that names the page's job, what needs attention first, one action styled as primary and the others as secondary.
- Source: GOV.UK, Button; Carbon, Button; Primer, Button; W3C, Making Content Usable; WCAG 2.4.6

## missing-state

- Status: report-only
- Cure: behaviour
- Render: part; the page shows how long the content takes, which decides whether a loading view is missing
- Matches: data shown without a view for one of its states: loading, empty, no results after a search or filter, error. "No records" shown while data is still on its way is this too.
- Hurts: a blank area leaves users unable to tell a slow page from a broken one or an empty list from a failed one.
- Applies: every surface that shows data fetched, searched, filtered or submitted; a page of fixed content has no such states.
- Keep: `content` for a state that cannot happen (a list never empty by design); `vendor`; `brief`.
- Threshold: 1 second for the loading view; content that reliably arrives sooner needs none (Primer, NN/g). The other states have no number.
- Evidence: the branch for each state, or the place it is missing; the time the content took.
- Fix: name each missing state and what it says: what is happening or went wrong, and the way on (clear the filters, retry, create the first one).
- Source: Primer, Loading; NN/g, Empty States; NN/g, No Results Pages; Carbon, Empty states; Primer, Degraded experiences
