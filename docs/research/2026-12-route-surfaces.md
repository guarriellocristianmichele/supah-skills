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

## React Router: route objects and `<Route>` elements

| app | commit | folder | declared | read | unread | wrong | surfaces | before | after |
|---|---|---|---|---|---|---|---|---|---|
| alan2207/bulletproof-react | 9506629 | `apps/react-vite` | 9 | 9 | 0 | 0 | 9 | 0.34 s | 0.40 s |
| coder/coder | f9b64ee | `site` | 154 | 154 | 0 | 0 | 130 | 0.50 s | 2.56 s |
| actualbudget/actual | 0b6656b | `packages/desktop-client` | 66 | 66 | 0 | 0 | 30 | 0.40 s | 1.76 s |

- Unread by reason: none for any reason. The fixture app and the tests cover the forms that end as unread.
- Before, all three went by directory: 26, 277 and 81 units, none of them a page.
- What the tables hold: route objects with paths from a constant and lazy modules that a function converts (bulletproof-react); 154 pages in `<Route>` elements given to a data router, with two functions that return routes and are called twice each (Coder); three files of `<Routes>`, one loaded on demand below a splat route, pages given to a guard as a prop, and `imports` of `package.json` as aliases (Actual).
- The first run on these apps had errors, all fixed: a page module that only passes its view on was named by the view (Coder, 2 routes), a table behind an `import()` with a comment in it did not join its splat route (Actual, 28 routes), and rows of tabs at the addresses of the pages tied them together (Actual).
- One address of the hand reading is not counted. `/ai/settings/models/defaults` in Coder renders a component that only returns `<Navigate>`, so it is a redirect; the hand reading had it as a page and noted the doubt. Actual's `StartPageRedirect` is the same case.
- In Actual, 19 routes end in one component file that picks its content by a prop (`<NarrowAlternate name="Budget" />`). They are one surface, `/budget`, with 145 files. That follows from the rule of one page file, one surface, and it is the largest unit there.
- The time added is reading the imports of every file, and parsing the files that hold a table and the page files it names: Coder's table names about 150.

**Limits.** React Router 5 (`<Switch>`, `component=`, `render=`) is not read, and such a project keeps its directories. A page written in the file of its table has no file of its own, so it is unread (`dynamic page`). A `<Routes>` below a route whose path has no `*`, or that no route or router is seen to render, is unread. A `<Routes>` is taken for a slot when another table has a page at half or more of its addresses, so two alternative tables that mostly share theirs give the pages of the larger one; a slot at addresses of its own is read as pages. Routes added while the app runs (`patchRoutesOnNavigation`) are not looked for. A `basename` is part of the names when the source tells it, and left out when it comes from the environment.
