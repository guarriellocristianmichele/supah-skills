# Routes declared in code are read from the source, and one that cannot be read costs that route only

The inventory of ADR 0015 found routes where a framework puts files. Laravel, Angular, Vue Router and React Router declare them in code, so those projects were judged by directory: a worker read `resources/views` as one piece, no unit was a page, and no page was opened (issue #103, spec #118). `designscan.py surfaces` now reads their route tables. Five choices behind that are not visible in the code.

## Decisions

- **The source is read and the project is never run.** `php artisan route:list`, a bundler or the TypeScript compiler would give the framework's own list. They need the project's packages, its environment and often its database, they run code from the repository under audit, and two machines would give two inventories. So a route table is read as code, with its strings, comments and brackets understood. A path or a page held in a constant, an enum or an object literal is followed to its value, across imports.
- **Routes that render the same page are one surface**, named by the first one declared, with all of them in its `routes`. A page file belongs to one unit, and a page behind two routes would sit in two: 3 of the 8 page files of the Vue RealWorld app serve more than one route. `hits` finds the unit by any of its routes. The reverse holds too: several pages at one address (named views, a condition, the same path in two tables) are one surface with all their files, since two units cannot have one name.
- **A table read in part counts.** The fallback to directories applies only when no route at all could be read. Otherwise the routes that were read are surfaces, and each other one is an unread route, listed as written with its file, its line and one reason: `dynamic path`, `dynamic page`, `handler not found` or `page not found`. A path that is only partly known is never completed by a guess, because the name of a surface is an address somebody will open. A file only an unread route reaches is in `shared` as `unreached`, so coverage stays whole.
- **A Filament resource is one surface**, with its pages, form, table, widgets and relation managers, and its page routes in `routes`. Its list, create and edit pages are a few lines each around the form and the table the resource shares, so a surface per route would leave most of the resource in `shared`, judged away from the pages it appears on.
- **Unread routes do not make an audit `PARTIAL`.** `PARTIAL` speaks of files nothing read (ADR 0028). The files behind an unread route are in the inventory and are judged; what is lost is which page they belong to. The report says so in a line of its own after coverage.

## Considered options

- Asking the framework for its routes when the project happens to be installed, and reading the source otherwise: rejected. The inventory would depend on the machine, and a finding could change its surface between two runs of the same commit.
- Line patterns for `path:` and `component:`: rejected. Tables nest, span files, spread one another and hold whole commented-out groups, and a pattern gives a ghost page or a child without its parent's path without saying so.
- A surface per route: rejected. The same page would be judged and counted once per address.
- Falling back to directories as soon as one route cannot be read: rejected. One computed path would hide every other page of the project.
- Naming an unread route after the variable that holds its path: rejected. The render sample would open an address that does not exist.
- Following the import graph from a route table to the pages it lists: rejected. A page that imports the router to navigate would reach every other page, and all of them would end in `shared`.

## Consequences

- A route table is no reach path to its pages; every other import of the table's file is. A parent route that shows its children is a layout of them, as a layout file is, and a surface too when no child sits at its own path.
- What a project decides while it runs stays unread: a path from the environment, pages found with a glob, a table a plugin builds. A record that `push` or `addRoute` adds is read when it is plain and listed as unread otherwise. Both branches of a condition in a table are read, since either may be on screen.
- A React Router `<Routes>` beside the pages often fills a slot, such as a row of tabs or a title bar, at addresses another table gives. When another table has a page at half or more of its addresses, what it shows is reached at those addresses and is no page; otherwise the tabs would tie every page they sit on into one surface.
- A table in a test, a story or an end-to-end folder is not the app's: it gives no route and no unread route.
- A server's framework adds its routes to those of the JavaScript router in the same project, and `framework` names both (`laravel, vue-router`). A server route and a client route at one address are one surface.
- A Laravel route is judged by what its handler returns. JSON, a redirect, a file and plain text are no page, and that includes a template rendered into one of them. A returned call is followed into the project's own classes when the code says which one. Whatever is still unknown is a `dynamic page`, because a page left out in silence would look like a complete inventory.
- What a Blade template leads to is what its source names: a layout, an include, a component with its class, an entry file. A computed name leads nowhere, so that template is in `shared` as `unreached` and is judged there. A class leads to its views and to the project's interface classes it uses; a controller it names is a link to a route and is not followed, or two pages that link to each other would be one.
- When a Laravel handler returns several views, the page is the one that holds the others. A handler often sends a part of its page alone to a script, and the surface would otherwise be named and judged by that part.
- The repository is foreign code. A path it names (a class folder, a route file, a config it extends) is checked by its text before the disk is asked, and no link below the root is followed: on Windows a path like `//host/share`, or a link to one, contacts that host. Code is followed to a limit, so a file made to never end costs its own route.
- Routes that packages register, and routers other than those named, are not looked for. Such a project keeps its units by directory.
- Each framework is a reader of its own behind one interface. The JavaScript ones share `skills/ai-slop-design/scripts/jscode.py`, which reads literals, calls and imports and knows no framework; PHP keeps the reader of ADR 0028.
- A reader is checked against public applications pinned by commit, its routes compared with the table read by hand or with the framework's own list. The counts are in `docs/research/2026-12-route-surfaces.md`. A wrong name or page there is a bug, while an unread route is acceptable as long as it is listed.
