# Usability guidance: what the sources say about eleven UI rules

Read on 2026-12-23. Every page cited here was fetched and read as page text, not through search summaries. Quotes are verbatim. Dates are the ones the page or its metadata shows; "no date shown" means none was found. Page kinds marked "stated" are named by the source; "inferred" is a judgement made for this note.

The sections follow the rules of `USABILITY.md` in ai-slop-design (ADR 0029). The sources were read against the twelve rules issue #104 proposed; its `weak-emphasis` is now the weight part of `flat-hierarchy`.

Verdicts: **supported** (a source says it), **partly** (a source covers part of it, or only a neighbouring claim), **no source found**.

| Rule | Verdict | Numeric threshold | Contradiction |
|---|---|---|---|
| 1 missing-pagination | supported | several page sizes, no single one | yes: pages, load more and infinite scroll are disputed |
| 2 missing-sort | supported (tables, shop listings) | four sort types (shops) | none found |
| 3 table-as-cards | supported | none | mild: small screens, browsing |
| 4 heavy-filters | supported on listing and removal; partly on pushing down and count | 20+ too many, 5-10 to prioritise | yes, on the count, inside one Baymard article |
| 5 lost-state | supported | none | yes: MOJ default |
| 6 flat-hierarchy | supported on size and contrast; partly on weight | up to 2 big elements, up to 3 contrast variations; 2-4 weights available (USWDS) | none found |
| 7 type-scale | supported | up to 3 sizes (NN/g) | yes: design-system scales are larger |
| 8 nested-cards | partly: product design systems only | none | yes: Genesys |
| 9 spacing | supported as a principle | none (no ratio) | none found |
| 10 unclear-page | supported | 1 primary action (Apple: 1-2); 10 seconds; 1-4 tasks | mild, on scope |
| 11 missing-state | supported | 1 s, 3 s, 10 s | mild, on the bands |

## 1. missing-pagination

Verdict: **supported**. A growing list needs a way to be split, a total and a position. Which mechanism is disputed.

- NN/g, Alternatives to Pagination on Product-Listing Pages (2022-03-06), https://www.nngroup.com/articles/alternatives-pagination-listing-pages/ : "It is important to display the total number of products available when implementing infinite loading." With Show More, communicate "The total number of items in the set", "How many products have been loaded", "How many products remain to be loaded in the set". The page is about shop listings (stated).
- NN/g, Infinite Scrolling (2022-09-04), https://www.nngroup.com/articles/infinite-scrolling-tips/ : "Infinite scrolling results in a lack of landmarks to help users orient themselves." Not recommended when users want to find something specific, compare items in a long list, or inspect only a few top items.
- Carbon, Pagination (updated 2026-09-30), https://carbondesignsystem.com/components/pagination/usage/ : use it "When there is too much data to display on one page or within one view of a component". Anatomy includes "Shows the current range of items and lists the total amount of items." Its context is data tools (stated).
- Primer, DataTable (no date shown), https://primer.style/product/components/data-table/guidelines/ : "The pagination footer shows the user where they are in relation to the total number of rows and provides controls for navigating all rows."
- MOJ Design System, Pagination (updated December 2025), https://design-patterns.service.justice.gov.uk/components/pagination/ : lets users "identify how many results there are" and "know where they are in the results". The system serves case-working tools.
- USWDS, Pagination (2026-10-20 in metadata), https://designsystem.digital.gov/components/pagination/ : "Show the size of the paginated set", because users want to know how long it is.

Thresholds:
- Primer: "20 rows is a good place to start", after saying an ideal size is difficult to recommend.
- USWDS: "If the length of the entire collection is less than 3-4 screen lengths long, consider showing all the items at once instead of paginating."
- NN/g: infinite loading suits "A relatively small number of products (typically fewer than 40 per page)".
- Baymard, Number of Products to Load (2020-01-07), https://baymard.com/blog/number-of-items-loaded-by-default : desktop "loading between 50 and 150 products into the product list at once" (100-150 visual, 50-100 spec-driven); "load only 15–30 products on mobile devices". These numbers hold for shop listings only.

Contradictions:
- Against infinite scroll: GOV.UK Pagination (no date shown), https://design-system.service.gov.uk/components/pagination/ : "Avoid using the ‘infinite scroll’ technique to automatically load content when the user approaches the bottom of the page." The MOJ pagination page gives the same advice, citing the unreachable footer.
- For infinite scroll in some cases: NN/g says it "typically works best for situations where users will want to scroll through homogeneous items with no particular task or goal in mind — for example, entertainment, news, or social media."
- Against page numbers in shops: Baymard, Ecommerce UX Best Practices (2021-12-09, modified 2026-06-11), https://baymard.com/blog/ecommerce-ux-best-practices : "avoid “Pagination” and “Endless Scrolling” on both desktop and mobile sites." Softened by Baymard's own 2024 update (2024-09-17), https://baymard.com/blog/product-finding-2024-launch : "“load more” is still preferred, though pagination can work okay, but there are many details to get right".
- Against paging for its own sake: GOV.UK, "Only break up content onto separate pages if it improves the performance or usability of your service."

Applies to: admin/data tools, shop listings, mobile lists (load more, smaller batches), archives. Feeds may have no pages or total, and a bounded short list is exempt.

## 2. missing-sort

Verdict: **supported** for data tables and shop listings. No source says that every list of records with a date, amount or name must be sortable.

- NN/g, Data Tables (2022-04-03), https://www.nngroup.com/articles/data-tables/ : "Hiding or reordering records and sorting after a particular variable should also be easy to accomplish." Stated scope: "large data tables used in the workplace rather than with product-comparison tables".
- Current sort shown. Carbon, Data table (updated 2026-09-30), https://carbondesignsystem.com/components/data-table/usage/ : "The icon indicates the current sorted state and is shown only when the sorting is activated."
- Current sort shown. Material Design 1, Data tables (archived version), https://m1.material.io/components/data-tables.html : "sort the most important data by default and display a sorted state in the column header."
- Current sort exposed to assistive technology. APG sortable table example (updated 2025-08-12), https://www.w3.org/WAI/ARIA/apg/patterns/table/examples/sortable-table/ : aria-sort is "Set on the currently sorted column." An illustrative example, not a requirement to offer sorting. It also shows a legitimately unsortable column (Address).
- Apple HIG, Lists and tables (no date read), https://developer.apple.com/design/human-interface-guidelines/lists-and-tables , macOS section: "When it provides value, let people click a column heading to sort a table view based on that column."
- Sensible initial order. Primer DataTable: "Data should be initially rendered in an intuitive order. For example, starting with the most recently created items."
- Shops. Baymard, Product List UX (2024-08-22, modified 2025-09-09), https://baymard.com/blog/current-state-product-list-and-filtering : "Always Provide These 4 Essential Sorting Types (69% Don’t)": Price, User Rating, Best Selling, Newest.

Threshold: four sort types, shops only. Contradiction: none found, although Apple's "When it provides value" limits the rule. Applies to: admin/data tools and shop listings, with no source for marketing/editorial.

## 3. table-as-cards

Verdict: **supported**, by several independent sources.

- NN/g, Cards (2016-11-06, modified 2024-02-01), https://www.nngroup.com/articles/cards-component/ : "When presenting very homogenous items (such as a list of similar blog posts, products, or news stories), consider using a standard vertical list of items". Also "Card layouts are less scannable than lists." and "Cards are also a poor choice when users need to compare between multiple options".
- NN/g, Data Tables: "A card-based presentation of multivariate data requires users to spatially reorient each time they move their eyes from one card to another, making comparison tasks cognitively effortful and slow."
- USWDS, Card (2026-10-20 in metadata), https://designsystem.digital.gov/components/card/ : "Tabular data. Don’t use a card as a substitute for a table row."
- Material Design 1, Cards (archived version), https://m1.material.io/components/cards.html : "A quickly scannable list, instead of cards, is an appropriate way to represent homogeneous content that doesn't have many actions."
- Shopify, Layout (no date shown), https://shopify.dev/docs/apps/design/layout : "Tables are helpful for summarizing many object instances."
- Persona design system, Card (no date shown), https://design.withpersona.com/components/card : "For structured, comparative data use a Table rather than forcing rows into cards."

Threshold: none. No source gives a record count at which cards become wrong.

Limits and mild contradictions:
- NN/g Cards: "Cards are better suited when users browse for information than when they search." Cards are fine for heterogeneous items and dashboards.
- Primer: use something other than a table "For data with longform content such as paragraphs or long lists".
- Material 3, Cards (no date shown), https://m3.material.io/components/cards/guidelines : allows card collections as grid or vertical list, yet on small screens says "consider swapping cards for lists".

Applies to: admin/data tools strongly. For shop listings NN/g names products among homogeneous items, but also allows grids of images for narrowly defined categories, so do not flag a product grid on this evidence alone. Weak for marketing/editorial.

## 4. heavy-filters

Verdict: **supported** for active filters not listed and not removable singly; **partly** for filters that push results down and for too many inputs.

Listed and removable:
- Baymard, Display "Applied Filters" in an Overview (2020-10-06, modified 2026-05-13), https://baymard.com/blog/how-to-design-applied-filters : without an overview, "removing filters that have already been applied becomes more difficult." The article gives 28% of benchmarked sites without an overview; the later Product List article gives 20%.
- NN/g, Data Tables: "there should be a clear visual indication that filters are active".
- Carbon, Filtering (updated 2026-08-11), https://carbondesignsystem.com/patterns/filtering/ : for filters hidden in a drawer or menu, "At a minimum, the indicator should include the number of filters applied and have the option to clear filters without re-opening the filter container." Weaker than Baymard: a count is enough, whereas Baymard says "When sites just show the number of filters that have been applied but not the filter options selected, there’s no applied filters overview."
- MOJ, Filter (June 2021, status "To be reviewed"), https://design-patterns.service.justice.gov.uk/components/filter/ : the example shows a "Selected filters" block, one removal link per filter, and "Clear filters". It is an example with no written rule behind it.

Pushing results down (partly). No source states a rule about the space a filter panel takes above results. Nearest text:
- Baymard, same article, about the applied-filter list and not the inputs: "products will be pushed further down the page when many filters are applied." It suggests truncating after 1 or 2 rows.
- Baymard, Product List UX: "Generally, therefore, horizontal filtering toolbars can only work with a limited number of filter types." The reason given there is that people overlook hidden filters.
- NN/g, Mobile Faceted Search with a Tray (2015-07-26), https://www.nngroup.com/articles/mobile-faceted-search/ : it names "Simultaneous display of the facet controls and the results" as critical, which supports keeping results visible.
- Counter-position: Primer, Filter (no date shown), https://primer.style/product/scenario-patterns/filter/ : "Put filters at the top of the content they govern and let the input use the full width available". So filters on top of a list are not a fault in themselves.

Too many inputs (partly):
- Baymard, Ecommerce Filter UI (2026-04-17), https://baymard.com/blog/ecommerce-filter-ui : "Presenting 20+ filter categories at once overwhelms users. Prioritize the 5–10 attributes most relevant to that category, and collapse or hide the rest."
- The same article, further down: "There isn’t a single “too many filters” number."
- Baymard, Product List UX: many apparel sites provide "no more than 8 or so filters, and horizontal toolbars accommodate them comfortably."

NN/g, User Intent Affects Filter Design (2016-02-07, modified 2025-03-26), https://www.nngroup.com/articles/applying-filters/ : about when to apply filters and scroll jumps. It does not support any part of this rule.

Applies to: shop listings (most evidence), data tools (NN/g, Carbon, MOJ, Primer). The numbers come from e-commerce only.

## 5. lost-state

Verdict: **supported**.

State in the URL:
- Primer, Filter: "Reflect page-level filters in the URL by default, and reserve server-side persistence for cross-session user preferences that don't need to be shared."
- Primer, Pagination (no date shown), https://primer.style/product/components/pagination/guidelines/ : "Every page should have a URL."
- Baymard, Ecommerce Filter UI: "ensure filter state is reflected in the URL (query parameters) so it survives navigation."
- W3C TAG, Identifying Application State (TAG Finding, 2011-12-01; not a standard), https://www.w3.org/2001/tag/doc/IdentifyingApplicationState : "Create URIs for intermediate states or documents in a Web application and manage the browser history so that states/documents can be bookmarked and the back button does the right thing".
- Google Search Central, Pagination (updated 2025-12-10), https://developers.google.com/search/docs/specialty/ecommerce/pagination-and-incremental-page-loading : "Give each page a unique URL", so that crawlers can reach it.

Back keeps the place:
- Baymard, Back Button (2020-07-20), https://baymard.com/blog/back-button-expectations : filtering and sorting "should therefore support that users flick back through each list state by using the browser “Back” button". Baymard's benchmark puts the sites that fail at 27%.
- Baymard, Return Users to the Same Place (2020-11-17), https://baymard.com/blog/return-same-place : refinding the place "is observed to be a direct cause of site abandonments during Baymard’s large-scale usability testing." The benchmark puts the sites that fail at 13%.
- NN/g, Alternatives to Pagination: "ensure that your listing pages support pogo sticking".

No source found naming the sort order in the URL explicitly; Baymard covers sort through Back.

Contradiction: MOJ, Filter a list (June 2021, "To be reviewed"), https://design-patterns.service.justice.gov.uk/patterns/filter-a-list/ : "By default, filters should not persist across sessions or navigation. Where there’s a clear user need, you can specify which filters should persist and for how long." Google also advises against indexing URLs with filters or alternative sort orders; that concerns indexing, not whether the URL should exist.

Threshold: none. Applies to: web shop listings and web data tools. For native mobile apps only the "back keeps the place" half carries over (inferred).

## 6. flat-hierarchy

Two parts of one rule: a screenshot of a page where every fact looks alike shows both.

### Equal size and colour

Verdict: **supported**.

- NN/g, Visual Hierarchy (2021-01-17, modified 2024-01-30), https://www.nngroup.com/articles/visual-hierarchy-ux-definition/ : on a failing example, "the elements on this page are all relatively equal in size and color and lack breathing room."
- NN/g, 5 Principles of Visual Design (2020-03-01, last reviewed 2026-09-01), https://www.nngroup.com/articles/principles-visual-design/ : "If you have a hard time figuring out where to look on a page, it’s more than likely that its layout is missing a clear visual hierarchy."
- Atlassian, Spacing (no date shown), https://atlassian.design/foundations/spacing : listed as a don't, "Give every element the same visual importance."
- Shopify, Visual design (no date shown), https://shopify.dev/docs/apps/design/visual-design : "Make headings visually distinct from the rest of the text, by being bolder, larger in size, or both."
- Apple HIG, Typography, https://developer.apple.com/design/human-interface-guidelines/typography : "Adjust font weight, size, and color as needed to emphasize important information and help people visualize hierarchy."
- W3C, Making Content Usable (2021, Working Group Note, not a standard), https://www.w3.org/TR/coga-usable/ : "Create an obvious visual hierarchy in the page."

Thresholds (NN/g, Visual Hierarchy): "Limit how many elements are big to a maximum of 2"; "Use no more than 3 contrast variations for complex designs." NN/g, Anatomy of a Good Design (2023-03-05), https://www.nngroup.com/articles/why-does-a-design-look-good-part2/ : make the most important component "30–50% larger than other components." These are rules of thumb; the pages cite no study for them. No source sets a minimum difference between neighbours.

Check offered by NN/g: the squint test, blurring the page by 5, 10 or 20 px.

Contradiction: none for the principle. Equal weight is correct for siblings: Atlassian says similar spacing "reinforces the similarity in importance of each of these elements." Rows of a table should therefore not be flagged. The rule applies to every page kind.

### Weight hardly used, or used everywhere

Verdict: **partly**. Underuse and overuse are each covered, by different sources. No source gives a share of text that may be bold.

Weight hardly used:
- NN/g, Pairing Typefaces (2022-06-19), https://www.nngroup.com/articles/pairing-typefaces/ : an example that "solely relies on font size to create visual hierarchy; this approach results in a flatter, less defined structure." A comment on one example, not a rule that weight is required.
- Carbon, Typography (updated 2026-09-29), https://carbondesignsystem.com/elements/typography/overview/ : "Font weight is an important typographic variable that can add emphasis and differentiate content hierarchy."

Weight used everywhere:
- Atlassian, Applying typography (no date shown), https://atlassian.design/foundations/typography/applying-typography : "Body in bold weight should be used in unique cases where text needs to be differentiated or given more emphasis. Use this weight sparingly."
- USWDS, Typography (2026-10-20 in metadata), https://designsystem.digital.gov/components/typography/ : "Avoid long sections of italic or bold text." The page gives readability as the reason.
- NN/g, Visual Hierarchy: "If everything is contrasted, then nothing stands out." The sentence is about contrast in general and does not name weight.
- Carbon: semibold "is ideal for section headers, but should not be used for long text."

Threshold: only the size of the palette. USWDS, Font weight (no date shown), https://designsystem.digital.gov/design-tokens/typesetting/font-weight/ : "Most projects will use only 2-4 of these tokens". Carbon suggests three weights. Contradiction: none found. The rule applies to all page kinds (inferred).

## 7. type-scale

Verdict: **supported** on both halves, with a real conflict on the number.

Too many:
- NN/g, Visual Hierarchy: "Use no more than 3 sizes — small, medium, and large."
- NN/g, 5 Principles: "use 2–3 typeface sizes to indicate to users what pieces of content are most important".

Too close:
- Atlassian, Applying typography: "Don’t use similar heading sizes for different heading levels. Use between 2-4 heading size difference between levels." The number counts steps on Atlassian's own scale and says nothing about pixels.
- NN/g example, not a minimum: "14px to 16px for the body copy, 18px to 22px for the subheader, and up to 32px for the header."

No source found for a minimum pixel or ratio gap between two sizes.

Contradictions, design systems ship more than three sizes:
- GOV.UK, Type scale (no date shown), https://design-system.service.gov.uk/styles/type-scale/ : seven points on large screens (80, 48, 36, 27, 24, 19, 16 px), of which 80 and 27 are "Only used in exceptional circumstances". Its smallest gap is 3 px (19 to 16, and 27 to 24).
- Carbon (overview page above) uses a formula-based scale with many steps and separate product and editorial sets.

A scale is what is available, not what one page uses, so the conflict is partial. A hard limit of 3 per page would still flag ordinary GOV.UK pages.

Applies to: all. Carbon states that product pages use fixed, condensed sizes and editorial pages larger, more dramatic ones, so expect a wider range on marketing/editorial.

## 8. nested-cards

Verdict: **partly**. Explicit bans exist, but only in the design systems of individual companies. NN/g, Material 3, Carbon, Primer, Atlassian and USWDS pages read here do not address a card inside a card.

- ServiceTitan Anvil, Card (2026-12-09 in metadata), https://anvil.servicetitan.com/docs/web/components/card/design : "Don’t nest cards within cards. Use headings, body text, and actions to provide structure to your layout."
- Equinor EDS, Card (no date shown), https://eds.equinor.com/docs/components/surfaces/card : "Do not use cards inside other cards".
- Persona, Card, on two nested cards: "the inner border stops meaning anything".
- Shopify, Section component (no date shown), https://shopify.dev/docs/api/app-home/web-components/layout-and-structure/section : "a nested section doesn't draw its own card." Behaviour of the component, consistent with the rule, not a written ban.

Neighbouring claims, not about nesting:
- NN/g, Common Region (2020-07-12, modified 2023-03-06), https://www.nngroup.com/articles/common-region/ : "too many borders and colored boxes that exist purely for decoration add clutter to the interface." The same page describes sub-regions inside a region (Slack) with approval.
- Material 3, Cards: "Don't force content into cards when spacing, headlines, or dividers would create a simpler visual hierarchy".

Contradiction: Genesys Spark, Card (no date shown), https://spark.genesys.com/latest/components/layout-and-containers/card/usage-2m0T8zL6 : "Nested cards can be useful for building information hierarchies." The page warns only against building too many nested layers.

Threshold: none. Applies to: the sources are all product or admin UIs. No source covers marketing pages.

## 9. spacing

Verdict: **supported** as a principle. No source gives a ratio.

- NN/g, Proximity (2020-08-02, modified 2024-01-30), https://www.nngroup.com/articles/gestalt-proximity/ : "Design elements near each other are perceived as related, while elements spaced apart are perceived as belonging to separate groups."
- NN/g, 5 Principles, on a form: "If there was less space between a field and the subsequent label (for the next field), it would get confusing for users to know what belongs with what." The closest text to "gaps inside as large as gaps between". It also faults a tax form for a lack of space between fields.
- NN/g, Visual Hierarchy: "The intentional increased spacing between groups makes each set separate and individualized."
- Atlassian, Spacing: "placing more related objects closer together, and less related objects further apart."
- Carbon, Spacing (updated 2026-09-30), https://carbondesignsystem.com/elements/spacing/overview/ : "As more space is added between elements, their perceived relationship weakens."
- Apple HIG, Layout, https://developer.apple.com/design/human-interface-guidelines/layout : "you might use negative space, container shapes, or separator lines to show which elements are related and which are unrelated."

Threshold: none found. Scales exist (Atlassian 8 px base, Shopify 4 px grid), but they are palettes. A checker's ratio would be its own choice.

Limit: NN/g Common Region says a boundary "can overpower other grouping principles such as proximity or similarity", so equal gaps are not a fault where a border or background already groups. Applies to: every page kind; forms are the best documented.

## 10. unclear-page

Verdict: **supported**, strongest on competing primary actions.

Competing primary actions:
- GOV.UK, Button (no date shown), https://design-system.service.gov.uk/components/button/ : "Avoid using multiple default buttons on a single page. Having more than one main call to action reduces their impact, and makes it harder for users to know what to do next."
- Carbon, Button (updated 2026-10-15), https://carbondesignsystem.com/components/button/usage/ : "Primary buttons should only appear once per screen (not including the application header, modal dialog, or side panel)."
- Primer, Button (no date shown), https://primer.style/product/components/button/guidelines/ : "Only use one primary Button on a page, whenever possible".
- Atlassian, Button (no date shown), https://atlassian.design/components/button/usage : "Only include one primary button or call to action (CTA) in a page or area."
- NN/g, First Impressions (2017-10-01), https://www.nngroup.com/articles/first-impressions-human-automaticity/ : "Avoid competing, equally salient calls-to-action. If you must have two CTAs, style them so that their priority is obvious."

Purpose recognisable:
- W3C, Making Content Usable, pattern 4.2.1: use "a clear title or heading that summarizes the purpose of a page".
- WCAG 2.4.6 (AA; Understanding page updated 2026-03-09), https://www.w3.org/WAI/WCAG22/Understanding/headings-and-labels.html : "Headings and labels describe topic or purpose." Applies to headings that exist; it does not require one.
- NN/g, Homepage Design (2024-03-15), https://www.nngroup.com/articles/homepage-design-principles/ : "failing to communicate a site’s purpose at a glance causes potential customers to abandon the site." The page is about homepages.

Thresholds: one primary action (four design systems). Apple HIG, Buttons, https://developer.apple.com/design/human-interface-guidelines/buttons : "Keep the number of prominent buttons to one or two per view." NN/g, How Long Do Users Stay (2011-09-12), https://www.nngroup.com/articles/how-long-do-users-stay-on-web-pages/ : "you must clearly communicate your value proposition within 10 seconds." NN/g, Top 10 Homepage Guidelines (2002-05-12), https://www.nngroup.com/articles/top-ten-guidelines-for-homepage-usability/ : "clear starting points for the main 1–4 tasks".

Contradiction, on scope: page (GOV.UK, Primer), screen without header, dialog and side panel (Carbon), page or area (Atlassian), per card (Shopify Layout: "should have at most one primary styled action"), view with two allowed (Apple). A shop listing repeating Add to cart is not addressed by any of them.

Applies to: one primary action, for apps, services and mobile; purpose in 10 seconds and 1-4 tasks, for marketing pages and homepages only.

## 11. missing-state

Verdict: **supported** for all four views.

- Loading. Primer, Loading (no date shown), https://primer.style/product/ui-patterns/loading/ : "Without indicating that something is loading, users may think a process has silently failed."
- Loading. Apple HIG, Loading, https://developer.apple.com/design/human-interface-guidelines/loading : "Show something as soon as possible."
- Empty. NN/g, Empty States (2021-09-19), https://www.nngroup.com/articles/empty-state-interface-design/ : "Totally empty states cause confusion about how and whether the system is working." It also calls "No records" shown before data arrives particularly harmful.
- Empty, no results and error together. Carbon, Empty states (updated 2026-08-11), https://carbondesignsystem.com/patterns/empty-states-pattern/ : covers no-data, user-action and error-management empty states. For no results, the goal is "User understands how to adjust search terms or filters to continue their search."
- No results. NN/g, No Results Pages (2014-01-05), https://www.nngroup.com/articles/search-no-results-serp/ : "Clearly explain that there are no matching results."
- No results after filtering. Baymard, Ecommerce Filter UI: "then showing them an empty page, is a dead end."
- Error. Primer, Degraded experiences (no date shown), https://primer.style/product/ui-patterns/degraded-experiences/ : "If we know a user created something, don't show a generic "empty state"."
- General basis. NN/g, 10 Heuristics (1994, modified 2026-08-20), https://www.nngroup.com/articles/ten-usability-heuristics/ : "The design should always keep users informed about what is going on".
- WCAG 4.1.3 Status Messages (AA; Understanding page updated 2026-10-04), https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html : messages such as "No results returned" count as status messages. It requires that a shown message be announced, not that one be shown.

Thresholds:
- NN/g, Response Times (1993), https://www.nngroup.com/articles/response-times-3-important-limits/ : 0.1 s feels instantaneous, 1 s keeps the flow of thought, 10 s keeps attention; "Anything slower than 10 seconds needs a percent-done indicator".
- NN/g, Skeleton Screens (2023-06-04, modified 2026-09-02), https://www.nngroup.com/articles/skeleton-screens/ : spinners for 2-10 s, skeletons under 10 s, neither necessary below 1 s.
- Primer: under 1 s "Don't show a loading state"; 1-3 s indeterminate; 3-10 s determinate if possible; over 10 s determinate and in the background.

Contradiction, mild: Primer wants a determinate indicator from 3 s, NN/g requires one from 10 s and calls it possibly overkill at 2-10 s. A missing loading view is therefore not a fault when the content reliably arrives in under 1 s.

Applies to: data tools, shop listings, mobile apps. Static marketing/editorial pages have no such states (inferred), apart from site search.

## WCAG 2.2 additions

https://www.w3.org/WAI/standards-guidelines/wcag/new-in-22/ (updated 2023-10-05) lists nine new criteria. None supports any of the eleven rules. The only useful neighbour is 2.5.8 Target Size (AA), "at least 24 by 24 CSS pixels", for small controls such as filter chips, page links and sort icons, with its spacing and other exceptions.

## What could not be read

All twelve requested pages were read. Notes:

- https://m3.material.io/components/cards/guidelines returns no content to a plain fetch. It was read after rendering in a browser.
- https://m2.material.io/components/cards (Material 2): JavaScript only, not read. Material 1 pages were read instead; they are an archived version.
- Shopify Polaris React component pages (card, card layout, index table, index filters, layout) on polaris-react.shopify.com now redirect to https://shopify.dev/docs/api/polaris . The old guidance was not read. Current shopify.dev pages were used.
- https://legacy.polaris.shopify.com/design/spacing : no response.
- https://developer.microsoft.com/en-us/azure-devops/design-basics/typography and /spacing : JavaScript only, not read, so not cited.
- Baymard's full guidelines and Baymard's external comparison of pagination, infinite scroll and load more were not read.
- Apple HIG pages were read through the site's own JSON data, without dates.
