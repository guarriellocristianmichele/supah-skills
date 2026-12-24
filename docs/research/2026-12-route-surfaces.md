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
