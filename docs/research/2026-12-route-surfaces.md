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
- What the tables hold: pages behind two or three addresses, children with absolute paths, a parent whose child sits at its own address (Uptime Kuma), a parent that redirects and still draws its children, redirects written as methods, and commented-out components above the live ones (Vikunja). None has an alias or named views; the tests have both.
- The time added is mostly reading the imports of every file, which units by directory never needed. Only a file that names `createRouter` or `addRoute`, and what is followed from it, is parsed.

**Limits.** A table that Vue Router 5 makes from files (`vue-router/auto-routes`) has nothing in code to read, so the project keeps its directories. So does one on Vue Router 3 (`new VueRouter`), whose table is one unread route, so the printed line names the framework. A page given to a function of the project (`withLayout(Orders)`) is the page and the function's file is around it; a function given two, or none and loading none, is a `dynamic page`. Pages found with `import.meta.glob` are unread. A component the app's frame (`App.vue`) shares with a single page is in that page's surface, since the frame is no route. A repository with several apps gives one inventory that mixes them; run it per app.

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

**Limits.** React Router 5 (`<Switch>`, `component=`, `render=`) is not read: each `<Switch>` is one unread route, and such a project keeps its directories. A page given to a wrapper or a function is the page, whether as a child, in a prop such as `element`, `component` or `render`, or as an argument. When a wrapper holds an element or a component in a prop whose name says neither page nor slot, or a child the source does not tell, the route is a `dynamic page`. A page written in the file of its table has no file of its own, so it is unread (`dynamic page`). A `<Routes>` below a route whose path has no `*`, or that no route or router is seen to render, is unread. A `<Routes>` is taken for a slot when another table has a page at half or more of its addresses, so two alternative tables that mostly share theirs give the pages of the larger one; an address that only the smaller one has is an unread route (`dynamic page`). A slot at addresses of its own is read as pages. Routes added while the app runs (`patchRoutesOnNavigation`) are not looked for. A `basename` is part of the names when the source tells it, and left out when it comes from the environment.

## React Router: `routes.ts`

| app | commit | folder | declared | read | unread | wrong | surfaces | before | after |
|---|---|---|---|---|---|---|---|---|---|
| runtipi/runtipi | 939168f | `packages/frontend` | 18 | 18 | 0 | 0 | 14 | 0.52 s | 0.68 s |
| zane-ops/zane-ops | a8697db | `frontend` | 83 | 83 | 0 | 0 | 83 | 0.67 s | 1.76 s |
| edgefirst-dev/starter | 3a835f4 | `.` | 10 | 10 | 0 | 0 | 10 | 0.44 s | 0.51 s |

- Unread by reason: none for any reason. The fixture app and the tests cover the forms that end as unread.
- Before, runtipi and edgefirst went by directory (65 and 17 units). ZaneOps got 9 surfaces from the names of the files in `app/routes/`, where its table declares 83 pages, and nothing said so.
- What the tables hold: an `appDirectory` other than `app` and options before the children (runtipi), prefixes and layouts inside one another and `route("", layout, [...])` inside a prefix (ZaneOps), a `flatRoutes()` on a folder of its own next to the helpers (edgefirst).
- 31 more routes, 30 in ZaneOps and one in edgefirst, lead to a module with no default export. They answer with data or a redirect, so they are not counted as declared and not listed as unread.
- No public app that uses `relative()` was found, so that helper is checked by the tests alone.
- `flatRoutes()` was also compared with the framework's own function, taken from the React Router repository on 2026-12-24 and run on file names alone: 60,000 made-up folders of one to seven files, with optional, escaped, pathless and splat segments. The first run gave 625 differences in 20,000 folders, all from layouts without a path that share an address. After the fix there are none.
- The time added is parsing the page modules the table names, to see whether they show a page.

**Limits.** Route files in Markdown (`.md`, `.mdx`) are no frontend files: `flatRoutes()` passes over them, and a `route()` to one is `page not found`. Tables that another package builds (`remix-flat-routes`, `autoRoutes()`, Remix's `remixRoutesOptionAdapter()`) are unread. So is a `flatRoutes()` whose folder or ignored files the source does not tell, or whose globs hold a group such as `!(…)`. A page whose loader always redirects is a surface.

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

## Laravel

| app | commit | folder | declared | read | unread | wrong | surfaces | before | after |
|---|---|---|---|---|---|---|---|---|---|
| BookStackApp/BookStack | 173fd86 | `.` | 116 | 115 | 1 | 0 | 104 | 8.06 s | 8.29 s |
| firefly-iii/firefly-iii | 0c0fd18 | `.` | 191 | 181 | 10 | 0 | 161 | 6.67 s | 7.90 s |
| monicahq/monica | 6dae636 | `.` | 212 | 212 | 0 | 0 of the 31 compared | 165 | 14.83 s | 15.82 s |

- Unread by reason: BookStack has one `dynamic page` (`/settings/{category}` builds the view's name from its parameter). Firefly III has six `dynamic page` (its reports come from a class that a factory names while the app runs), two `page not found` (`/debug/api-test` and `/v2/jscript/variables` name a view that has no file) and two `handler not found` (a controller of the Passport package, and a method that the controller does not have). `dynamic path` occurs in none.
- **Declared** is here the pages read plus the unread routes, so Firefly's two routes without a handler in the project count although nobody can say from the source that they show a page. The three apps declare 154, 282 and 267 routes that answer GET. The rest show no page: JSON, redirects, files, plain text, and templates rendered into one of these. For BookStack and Firefly III that rest was compared as well.
- Monica was read by hand only in `routes/auth.php` and `routes/administrator.php`, 31 pages, all as in the inventory. The 181 pages of `routes/web.php` were not compared with anything.
- Where the hand-read table and the inventory differ on purpose: a view in `errors/` is no page unless the fallback route shows it (seven routes of Firefly III name one next to their page or their download), and a view rendered to a string inside another page is a file of that surface, not an entry (two routes).
- Before, all three went by directory: 61, 101 and 77 units, none of them a page.
- These runs did not follow layouts, includes and Blade components, so 590 of 698, 460 of 622 and 426 of 594 files were in `shared`. The next section follows them.
- The machine was doing other work during these runs, and the times of one command vary by up to 60%. Nearly all of the time is the scan of every PHP file for markup, which was there before.

**Limits.** Routes that a package registers are not looked for: Fortify's and Passport's pages, or those a theme adds while the app runs (BookStack). View paths other than `resources/views`, set in `config/view.php`, are not read. A page that a package's class renders is a `dynamic page`.

### Blade templates, components and entry files

The same three apps with what a page's template leads to, before (the readers of the table above) and after:

| app | files | surfaces | `shared` before | after | `unreached` before | after | templates `unreached` | time before | after |
|---|---|---|---|---|---|---|---|---|---|
| BookStackApp/BookStack | 698 | 104 | 590 | 537 | 590 | 452 | 77 of 323 | 10.67 s | 11.25 s |
| firefly-iii/firefly-iii | 622 | 161 | 460 | 395 | 458 | 215 | 118 of 346 | 9.06 s | 10.62 s |
| monicahq/monica | 594 | 164 | 426 | 285 | 426 | 80 | 37 of 498 | 15.78 s | 17.22 s |

- The time before is that of the release without readers of code, as in the other tables. Median of 3 runs after a warm-up, while the machine was doing other work: the times of one command vary by up to 50%.
- **Checked.** A throwaway script with line patterns of its own followed the directives, the tags, the `view()` calls of the component classes and `@vite` from the pages of each surface, and compared the unit of every template and component class: 323, 384 and 507 files. Three differ, all in Firefly III and all on purpose: partials that a handler renders itself, which the script does not look for.
- What is still `unreached` was looked through by name. In BookStack it is the script source, which its layout loads as a built file, and the sidebar blocks that a class picks while the app runs. In Firefly III it is the scripts of `public/v1`, the mails, the reports of a factory, the views of its form helper and the demo texts named after the route. In Monica it is the rows named by a computed string, the pages of errors and 22 classes with markup that a controller or a template uses.
- Two component classes of Firefly III looked like misses, since a template names them. The tags are in a Blade comment.
- In Monica the first view the handler of `/vaults/{vault}` returns is the timeline alone, for a request from a script, and the surface was named by that part. The page is now the view that holds the others, so `/vaults/{vault}` and `/vaults/{vault}/life-events/new`, which show one template, are one surface: 164 where the table above has 165.

**Limits.** A name the code computes, `<x-dynamic-component>` included, leads nowhere. Neither do components and views registered under a name, a prefix or a folder of their own (`Blade::component`, `Blade::include`, `anonymousComponentPath`, `loadViewsFrom`), entry files given to `Vite::withEntryPoints`, a built file or one of `public/` named without a leading slash, and a view that a facade or a paginator's `links()` names; none of the three apps registers a component. A used class that shows nothing itself is not followed further.

## Inertia

| app | commit | folder | declared | read | unread | wrong | surfaces | before | after |
|---|---|---|---|---|---|---|---|---|---|
| solidtime-io/solidtime (Vue) | b4ee40a | `.` | 18 | 18 | 0 | 0 | 18 | 3.62 s | 3.96 s |
| laravel/react-starter-kit (React) | f7ff694 | `.` | 5 | 5 | 0 | 0 | 5 | 0.79 s | 0.96 s |
| laravel/svelte-starter-kit (Svelte) | 977f558 | `.` | 5 | 5 | 0 | 0 | 5 | 0.83 s | 0.92 s |

- Unread by reason: none for any reason (`dynamic path`, `dynamic page`, `handler not found`, `page not found`). In solidtime two routes under a prefix from the configuration only answer 404, so they are no page and are not listed.
- Monica, named as a candidate in the ticket, no longer uses Inertia: at the commit above it is Blade.
- What the apps hold: `Route::inertia`, controllers and closures; props built before the call; `Pages/` with a glob and a `resolve` that also knows names of extensions (solidtime, which holds no extension); `pages/` with neither `resolve` nor glob, where Inertia's Vite plugin finds the page (both kits).
- Before, all three went by directory: 93, 11 and 31 units, none of them a page.
- 540 of 774, 69 of 90 and 141 of 178 files are in `shared`. In solidtime 66 more were there before its Filament panel was read, whose 15 surfaces the table leaves out. The kits choose their layouts in the script that starts the app, so every page reaches all of them.
- The machine was doing other work during these runs: another set of five gave solidtime 2.03 s and 2.08 s, and a later one, with its Filament panel read too, 1.43 s and 2.00 s.

**Limits.** Seven more pages of each app (login, register, password reset and the like) belong to routes of the Fortify package and stay in `shared` as `unreached`. A page name is looked up as the server writes it, so one that `resolve` or `Inertia::transformComponentUsing` changes is found only when a file has the written name; with a `transform` in `pages` every name is a `dynamic page`. The root template is the `$rootView` of `HandleInertiaRequests`, else `app`; a `rootView()` method that chooses one is not followed.

## Filament

| app | Filament | commit | folder | declared | read | unread | wrong | surfaces | before | after |
|---|---|---|---|---|---|---|---|---|---|---|
| filamentphp/demo | 5.12.3 | 0ae999b | `.` | 52 | 52 | 0 | 0 | 22 | 0.74 s | 1.16 s |
| pelican/panel | 5.12.7 | 889c8cb | `.` | 83 | 79 | 4 | 0 | 34 | 4.15 s | 5.94 s |
| ploi/roadmap | 5.12.7 | c711942 | `.` | 54 | 48 | 6 | 0 | 28 | 2.24 s | 2.59 s |

- The table is of the reader with Livewire's components in it (next section), which reads `/form` of the demo and `/installer` of Pelican.
- Unread by reason: `handler not found` for three routes of Roadmap, which the next section names; `dynamic page` for the OAuth callback of Pelican and three sitemaps of Roadmap; `dynamic path` for `ListLogs` and `ViewLogs` of Pelican, whose address the package class they extend takes from the configuration. Of the panels alone, the two last are the only pages without a name. The fourth entry of Pelican is no page of the hand reading: it is `static::$customPages`, a list in a trait of its resources that `registerCustomPages()` can fill. Nothing in Pelican calls that method, but a plugin can, so the list is a `dynamic page`.
- **Checked.** The script compared the pages of the panels: 51, 77 and 31 addresses, each with the class of its resource and its own. The slugs in its table are the hand-read ones, the paths below them those that `getPages()` writes. The rest of the routes are Laravel's own and were not compared here.
- The slug derivation was read in the source of Filament 5.12.7, 4.17.7 and 3.3.62. No app here is on version 3 or 4, so their rules rest on that reading and on the tests. The plural agrees with all 354 pairs in the English test of doctrine/inflector, and the singular too.
- Two more apps, whose resources lie in one flat folder, NativePHP/nativephp.com (e137139) and solidtime (b4ee40a), gave 53 of 53 and 44 of 44 addresses. Their slugs were derived by a second implementation of the rules and not by hand.
- What the apps hold: two and three panels, with tenants and without, a panel at the root, resources in folders of their own and in groups, relation managers, and pages to sign in with a class of the project. None has a cluster or a nested resource; the tests have both.
- One class is in `shared` that a reader may look for in its resource: `EditItem` of Roadmap, because the page of another resource extends it.
- Before, all three went by directory: 25, 47 and 29 units, none of them a page. After, 33 of 177, 184 of 375 and 74 of 187 files are in `shared`, 20, 123 and 46 of them `unreached`: in the demo a tool for theme previews, in Pelican the scripts that Filament publishes to `public/` and forms that a service picks while the app runs, in Roadmap the Livewire components that a computed name picks, mails and the views of Fortify's pages.
- Times are the median of 5 runs after a warm-up, with every reader of Laravel in place.

**Limits.** Pages that a package brings are not looked for: Filament's own login, profile and dashboard when no class of the project extends them, and what a plugin of a package registers. So the widgets of a panel that uses the package's dashboard are `unreached`. A panel is read in a class that extends `PanelProvider` and in a call of `Filament::registerPanel()`, both in a provider that the project registers. Of two conditions around the settings of a panel each counts alone, so an address that needs both is not given; above 20 different sets the rest is a `dynamic path`. An array of `getPages()` is read up to 500 entries. A resource registered with a configuration of its own (`X::make('key')`) is read as the plain resource. An address computed at run time is a `dynamic path`. Another resource or page that a class names is taken for a link, so a form borrowed through the resource that owns it stays with that resource. The theme of a panel (`viteTheme`) leads nowhere.

## Livewire

| app | commit | folder | declared | read | unread | wrong | surfaces | before | after |
|---|---|---|---|---|---|---|---|---|---|
| laravel/livewire-starter-kit | 4f798b4 | `.` | 5 | 5 | 0 | 0 | 5 | 0.38 s | 0.46 s |
| NativePHP/nativephp.com | e137139 | `.` | 78 | 76 | 2 | 0 | 76 | 1.60 s | 2.73 s |
| ploi/roadmap | c711942 | `.` | 23 | 17 | 6 | 0 | 15 | 2.24 s | 2.59 s |

- **Declared** is the pages read plus the unread routes, as for Laravel above. The Filament panels of the last two are not counted here.
- Unread by reason: nativephp.com has one `page not found` (`/alt-pricing` names a view that has no file; the hand reading had taken it for a page) and one `handler not found` (`/oauth/authorize`, a controller of the Passport package). Roadmap has three `handler not found` (a controller of Fortify, and two methods that a project class has from a package) and three `dynamic page` (its sitemaps, objects of a package's class). `dynamic path` occurs in none.
- What the apps hold: three pages that are Livewire 4 files with class and template in one, under the `pages::` prefix (the starter kit); 28 class components as pages, 14 of them without a `render()`, so that their view comes from their name (nativephp.com); class components embedded in Blade pages, one of which gives a view with another name than its own, and one that embeds itself (Roadmap).
- **Checked.** A throwaway script with line patterns of its own followed the directives, the tags, the `view()` calls and the layouts from the pages of each surface, and compared the unit of every other template and component class: 35, 303 and 99 files. 1, 2 and 12 differ, all on purpose. Two are classes that only the code of a component uses (`Logout` in the starter kit, `MarkdownEditor` in Roadmap), five are views that a schema of Filament names on Roadmap's profile page (`View::make`), and eight belong to a page of a panel or are shared with one. The script looks for none of these.
- With the panels read too, `shared` holds 32 of 45, 232 of 537 and 74 of 187 files, of which 22, 164 and 46 are `unreached`. In the starter kit these are the pages of Fortify and the layouts it offers and does not use. In nativephp.com 116 are Blade components, 62 of them icons, and 33 are files that Filament publishes to `public/`. In Roadmap they are the `welcome.*` components, which a computed name picks, modals, mails and the views of Fortify's pages.
- **Volt and folders.** None of the apps uses Volt, a component in a folder of its own, or the bolt that Livewire puts in front of file names. Reading them rests on Livewire's documentation and on the source of livewire/livewire 4.4.13 and 3.8.15 and livewire/volt 1.11.2; only the fixture app and the tests check it.
- **Livewire's version without its line in `composer.json`.** Filament brings Livewire itself. `packages/support/composer.json` of filamentphp/filament requires `livewire/livewire: ^3.8.12` on the branches 3.x (6741242) and 4.x (b8c7cc8), and `^4.4.9` on 5.x (f501b18). On 2.x (6f05a79) its packages `forms`, `tables`, `admin` and `notifications` require `^2.10.7`. A project that names Filament alone is read with the rules of that version.
- Before, all three went by directory: 5, 73 and 29 units, none of them a page. Times are the median of 5 runs after a warm-up, with the panels read too.

**Limits.** A component with a computed name leads nowhere. Names, folders and namespaces are read from `config/livewire.php` and from the calls in service providers, when they are plain. Components that a package registers, Flux's among them, are not in the project. A component opened by an event in the browser (`openModal`) is not tied to the page that sends it. `@volt` inside a page is a part of that page's file.
