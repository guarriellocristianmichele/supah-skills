# Design consistency is read from the project's design system

A model that builds pages one at a time gives each page its own text field, button and card: a square input on one page, a pill on the next. The duplication rules catch copies, and `uniform-radius` catches one shape everywhere; neither sees one role given different values on different surfaces. ai-slop-design now reads the project's design system from the code and compares every frontend file with it.

The system is the nearest shared component folder above a file: the `ui` alias of `components.json` when there is one, else `components/ui` and its usual places (`src/components/ui`, `src/lib/components/ui`, `app/components/ui`, `lib/components/ui`). A component file named after a kind (input, textarea, select, button, card, badge, chip, tag) gives its role (text field, action, container, status label) the radius, height, border and focus ring values that its string literals and CSS blocks declare, every variant included. `designscan.py system` prints what it read. Three rules compare a file with it:

- `bypass` (M): a raw element styled in place where the system has the component for its kind, such as `<input className="rounded-full h-12">` next to `Input`. The hit names the component and its file.
- `role-drift` (M): a component given a value that none of its variants declares (`<Input className="rounded-full">` when the input is `rounded-md`), or a stylesheet rule for a role's selector with a value the system's own CSS never declares.
- `role-split` (W, counted across the files of one scan): where the system has no component for a role, the role given different radii or focus rings in different files of one project. The audit summary counts each value.

## Decisions

- The code is the single source of truth. No document restates the system, so nothing goes stale when a component changes.
- Each file is compared with the nearest system, so the apps of a monorepo, or a marketing site next to a product, keep their own.
- A file inside the system folder is the system changing, never drift. A deliberate difference becomes a variant of the component, so every surface reuses it. A keep line for these rules takes the reason `vendor`, for third-party or embedded code.
- `bypass` and `role-drift` ship at M without judged hits, an exception to ADR 0011. The calibration corpus is made of single archived pages that never carry a component folder, so it cannot judge these rules; a value outside a system the project declared is evidence on its own; and the user's verdicts move the tier (ADR 0018). `role-split` guesses from what most files do, so it stays at W and is read in an audit.
- A first check ran on two public shadcn projects in December 2026. In shadcn-ui/taxonomy, `role-drift` found 2 hits, both real: a `Button` and an `Input` at `h-8`, outside every size variant. In steven-tey/precedent, which has no component for actions, `role-split` found pill, `rounded-lg` and `rounded-md` actions across 4 files. Two projects are too few to calibrate; a corpus of repositories with several surfaces is the next measurement.
- slop-guard carries the design scanner (ADR 0008) and runs it on the frontend files Claude saves, on the lines just written, so drift is named when it is written.
- `craft` builds from the system and, in a project without one, creates the components in the shared folder first. A restyle takes every role from the system; a different look for a role is a change to the system, proposed with options and planned as a token/component batch.

## Considered options

- A separate design-system skill: rejected. ai-slop-design already owns frontend duplication, the surfaces, the ledger and the token/component batches.
- A document listing each role's values (a new file, or impeccable's `DESIGN.md`): rejected. It would be a copy of the code that goes stale, and `DESIGN.md` is impeccable's to write (ADR 0005).
- A snapshot of the system in `.slop-design/` for the hook to read: rejected. Reading the component folder on each save takes well under a second, and a snapshot would be stale after the first change to the system.
- Taking the most common value as canonical: rejected. The minority can be the new direction, so `plan` asks with options and the answer becomes the first token/component batch.
- All three rules at W until a corpus exists: rejected. The hook reports only S and M hits, so it would never name drift.
- Border colours and heights in `role-split`: left out. They vary by variant (primary and outline, small and large), and the check on precedent showed that noise.

## Consequences

- A change to these rules comes with a fixture under `tests/fixtures/design/systems/` and a recalibration; `calibrate_design.py` keeps a `system` rule at its designed tier until it has judged hits.
- Values are compared like with like: Tailwind classes with the system's classes, CSS declarations with the system's CSS. A system written in one and a page in the other are not compared.
- The scanner recognises containers and status labels only through the system's components; a styled `div` playing a card is judged in the audit.
