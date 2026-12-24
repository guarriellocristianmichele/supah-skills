# Routes read from code, checked on public applications

Measured from 2026-12-24 for ADR 0030 and issue #118. Each reader of `designscan.py surfaces` that takes routes from code was run on public repositories pinned by commit, and what it read was compared with the framework's own list or with the route table read by hand. Each framework has its own section.

## Method

- **By hand.** The table was read in the source and written down as route and page file before the reader's result was seen. The hand reading was done by a language model, in a session that did not write the reader. No package was installed and no code of the repositories was run.
- **Compared.** A throwaway script checks every route name and its page files in the inventory against that list, in both directions. It shares no code with the reader.
- **Declared** counts the addresses that show a page. Redirects, and parents whose own address shows only a child, are left out, as they are in the inventory. **Wrong** counts a name or a page that differs from the hand reading.
- **Time** is the whole `surfaces` command with `--out`: the median of 5 runs after a warm-up, before (the release without readers of code, commit 77c1e11) and after, one after the other on the same machine (Windows 11, Python 3.13).

## Vue Router

| app | commit | folder | declared | read | unread | wrong | surfaces | before | after |
|---|---|---|---|---|---|---|---|---|---|
| mutoe/vue3-realworld-example-app | 741c215 | `.` | 12 | 12 | 0 | 0 | 8 | 0.34 s | 0.33 s |
| louislam/uptime-kuma | 90ad84f | `.` | 33 | 33 | 0 | 0 | 27 | 0.39 s | 0.62 s |
| go-vikunja/vikunja | 1c616bb | `frontend` | 62 | 62 | 0 | 0 | 59 | 0.31 s | 0.61 s |

- Unread by reason: none for any reason (`dynamic path`, `dynamic page`, `handler not found`, `page not found`). The three tables are plain, so the forms that end as unread are covered by the tests alone.
- Before, all three went by directory: 13, 38 and 68 units, none of them a page.
- What the tables hold: pages behind two or three addresses, children with absolute paths, a parent whose child sits at its own address (Uptime Kuma), a parent that redirects and still draws its children, redirects written as methods, and commented-out components above the live ones (Vikunja). None has an alias or named views; the fixture app and the tests have both.
- The time added is mostly reading the imports of every file, which units by directory never needed. Only a file that names `createRouter` or `addRoute`, and what is followed from it, is parsed.

**Limits.** A table that Vue Router 5 makes from files (`vue-router/auto-routes`) has nothing in code to read, so the project keeps its directories. So does one on Vue Router 3, which has no `createRouter`. Pages found with `import.meta.glob` are unread. A component the app's frame (`App.vue`) shares with a single page is in that page's surface, since the frame is no route. A repository with several apps gives one inventory that mixes them; run it per app.

## Angular

| app | commit | folder | declared | read | unread | wrong | surfaces | before | after |
|---|---|---|---|---|---|---|---|---|---|
| realworld-apps/angular-realworld-example-app | a7a19c5 | `.` | 10 | 10 | 0 | 0 | 7 | 0.35 s | 0.47 s |
| bitwarden/clients, the web client | ea437a3 | `apps/web` | 101 | 71 | 30 | 0 | 65 | 0.42 s | 2.52 s |

- Unread in Bitwarden: 33 entries. 22 are `dynamic path`: 20 paths from constants in `libs/`, which is outside the folder, and two routes built by a helper that is there too (`featureFlaggedRoute`). 10 are `page not found`: pages of `libs/`, and pages of the web client imported through `@bitwarden/web-vault/`, an alias only the root's `tsconfig.base.json` holds. One is `handler not found`: `/pam` takes its table from an injection token that only the commercial build provides. The 33 entries are the 30 addresses, the second page of `/settings/subscription/user-subscription` and of `/settings/subscription/premium`, and `/pam`, which the hand reading does not count.
- Run from the root of the repository (8,886 files, 1.24 s before and 11.98 s after), the libraries and the aliases resolve: 99 of the 101 web addresses are read with the page of the hand reading, and the two that remain are the helper's, listed at the place in the helper that builds them. That run mixes the web, browser, desktop and commercial apps, so `/lock` is one surface with the pages of several. The other apps' tables were not read by hand.
- Before, both went by directory: 6 and 109 units.
- What the tables hold: route files and modules behind `loadChildren`, two modules of one name told apart by their import, a feature module beside the root table, layouts without a path, named outlets, alternatives at one address (`canMatch`, a condition in a spread), `children: []` behind a guard that redirects, and paths from frozen objects and template strings.
- The run from the root showed a defect in the shared JavaScript reader that no fixture had: a barrel whose first `export *` leads to a file of types hid what the files after it export. It is fixed, with a test.
- The time added is the reading of every file with a component or a module: a template names its components by selector, so all the selectors have to be known.

**Limits.** A table that nothing read mounts (`forChild` in a library, an array given to `ROUTES`) is unread as `dynamic path`, since its prefix cannot be told. Components created in code are found by their import alone, and pipes are not found by name. A component whose file no import reaches and that a template names by a tag two components share, neither in sight, is in `shared` as `unreached`. The app's frame is no route, as for Vue Router.
