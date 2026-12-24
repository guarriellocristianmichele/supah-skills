"""React Router's routes.ts decides the routes of a framework project: its helpers, flatRoutes() in it, where the file is,
and the routes that cannot be read. The fixture app is in test_designscan.py.
Run: python -m unittest discover -s tests"""
import os
import time
import unittest

from surfaces_project import CALLS, SurfacesProject, link, outside

TABLE = "app/routes.ts"
IMPORT = "import { type RouteConfig, index, layout, prefix, relative, route } from '@react-router/dev/routes'\n"
FLAT = IMPORT + "import { flatRoutes } from '@react-router/fs-routes'\n"
ROOT = "export default function Root() { return <Outlet /> }\n"


def page(name):
    return "export default function Page() { return <h1>%s</h1> }\n" % name


def app(table, *pages, folder="app", **more):
    """A React Router framework project with this routes.ts and a page <folder>/<path>.tsx for each of pages."""
    return {"package.json": '{"dependencies": {"react-router": "7.6.0"}, "devDependencies": {"@react-router/dev": "7.6.0"}}',
            folder + "/routes.ts": table, folder + "/root.tsx": ROOT,
            **{"%s/%s.tsx" % (folder, p): page(p) for p in pages}, **more}


def config(routes, before=""):
    return IMPORT + before + "export default [%s] satisfies RouteConfig\n" % routes


class ReactRouterConfig(SurfacesProject):
    def pages(self, project, folder="app"):
        """{surface: its page file, without the app folder and .tsx}, and nothing unread."""
        data = self.inventory(project)
        self.assertEqual((data["framework"], data["fallback"], data["unread_routes"]), ("react-router", None, []))
        return {u["unit"]: [f[len(folder) + 1:].removesuffix(".tsx") for f in u["entries"]]
                for u in data["units"] if u["kind"] == "route"}

    def test_the_names_come_from_the_table_and_not_from_the_files(self):
        project = app(config("index('routes/home.tsx'), route('prices', './pages/pricing.tsx')"), "routes/home", "pages/pricing")
        self.assertEqual(self.units(project), {"/": ["app/routes/home.tsx"], "/prices": ["app/pages/pricing.tsx"],
                                               "shared": ["app/root.tsx", TABLE]})
        self.assertEqual(self.printed(project), "2 surfaces, 1 shared unit, 4 frontend files (react-router)")

    def test_the_forms_a_table_takes(self):
        both = "index('home.tsx'), route('about', './about.tsx')"
        rest = {"app/about.tsx": page("About")}
        for name, project in (
                ("typed constant", app(IMPORT + "const routes: RouteConfig = [%s]\nexport default routes" % both, "home")),
                ("a promise", app(IMPORT + "export default Promise.all([]) && (async () => { return [%s] })()" % both, "home")),
                ("entries written out", app(IMPORT + "export default [{ index: true, file: './home.tsx' }, { path: '/about', file: 'about.tsx', "
                                            "children: undefined }] satisfies RouteConfig", "home")),
                ("spread and a condition", app(config("...pages, dev && index('home.tsx'), null", "const pages = dev ? [route('about', 'about.tsx')] : []\n"), "home")),
                ("joined", app(IMPORT + "export default [index('home.tsx')].concat([route('about', 'about.tsx')])", "home")),
                ("other names", app("import * as R from '@react-router/dev/routes'\nimport { index as i } from '@react-router/dev/routes'\n"
                                    "export default [i('home.tsx'), R.route('about', 'about.tsx')]", "home")),
                ("paths from an object", app(config("index('home.tsx'), route(paths.about, `./${paths.about}.tsx`)", "import { paths } from './paths'\n"),
                                             "home", **{"app/paths.ts": "export const paths = { about: 'about' } as const"})),
                ("a file of its own", app(config("index('home.tsx'), ...more", "import { more } from './site/routes'\n"), "home", **{
                    "app/site/routes.ts": IMPORT + "export const more = [route('about', 'about.tsx')]"})),
                ("Remix", {**app(config(both).replace("@react-router/dev/routes", "@remix-run/route-config"), "home"),
                           "package.json": '{"dependencies": {"@remix-run/react": "2.16.0"}}'})):
            with self.subTest(name):
                self.assertEqual(self.pages({**project, **rest}), {"/": ["home"], "/about": ["about"]})

    def test_children_layouts_and_prefixes(self):
        # options before the children, a prefix spread or given as it is, slashes around it, a layout at the prefix's own
        # address, a parent with and one without a page at its address
        project = app(config("""
            route('shop', 'shop.tsx', { id: 'shop' }, [index('list.tsx', { id: 'a' }), route(':id?', 'item.tsx'), route('/shop/cart', 'cart.tsx')]),
            layout('frame.tsx', prefix('/mail/', [index('inbox.tsx'), layout('pane.tsx', { id: 'p' }, [route('/sent', 'sent.tsx')])])),
            ...prefix('team', [route('', 'team.tsx', [route('', 'people.tsx'), route('new', 'new.tsx')]), ...prefix('x', [route('y', 'y.tsx')])]),
            route('admin', 'admin.tsx', [route('users', 'users.tsx')]),
            route(null, 'plain.tsx', [route('deep', 'deep.tsx')]),
            route(undefined, 'top.tsx', { index: true }),
            route('*', 'lost.tsx')"""), "shop", "list", "item", "cart", "frame", "inbox", "pane", "sent", "team", "people", "new", "y",
            "admin", "users", "plain", "deep", "top", "lost")
        self.assertEqual(self.pages(project), {
            "/": ["top"], "/shop": ["list"], "/shop/:id?": ["item"], "/shop/cart": ["cart"], "/mail": ["inbox"], "/mail/sent": ["sent"],
            "/team": ["people"], "/team/new": ["new"], "/team/x/y": ["y"], "/admin": ["admin"], "/admin/users": ["users"], "/deep": ["deep"], "/*": ["lost"]})

    def test_a_parent_with_an_address_keeps_it_beside_a_splat_child(self):
        project = app(config("route('/', 'home.tsx', [route('*', 'lost.tsx')]), route('x', 'x.tsx', [layout('frame.tsx', [route('*', 'gone.tsx')])])"),
                      "home", "lost", "x", "gone", "frame")
        self.assertEqual(self.pages(project), {"/": ["home"], "/*": ["lost"], "/x": ["x"], "/x/*": ["gone"]})

    def test_what_a_layout_shows_belongs_to_the_routes_it_is_drawn_around(self):
        project = app(config("layout('a.tsx', [route('one', 'one.tsx')]), layout('b.tsx', [route('two', 'two.tsx'), route('three', 'three.tsx')])"),
                      "one", "two", "three", **{"app/%s.tsx" % n: "import { Bar } from './bar-%s'\nexport default () => <Bar />" % n for n in "ab"},
                      **{"app/bar-%s.tsx" % n: "export const Bar = () => <nav />" for n in "ab"})
        self.assertEqual(self.units(project), {
            "/one": ["app/a.tsx", "app/bar-a.tsx", "app/one.tsx"], "/two": ["app/two.tsx"], "/three": ["app/three.tsx"],
            "shared": ["app/b.tsx", "app/bar-b.tsx", "app/root.tsx", TABLE]})

    def test_relative_helpers_take_files_from_their_own_folder(self):
        users = "export const more = [route('users', './users.tsx'), layout('../frame.tsx', prefix('logs', [index('logs.tsx')]))]"
        for name, helpers, before in (
                ("its own folder", "relative", "const { route, index, layout, prefix } = relative(import.meta.dirname)\n"),
                ("a constant", "relative, prefix", "const here = relative(__dirname), { route, layout } = here, index = here.index\n"),
                ("a path from the root", "relative, prefix", "const { route, index, layout } = relative('app/admin')\n")):
            with self.subTest(name):
                project = app(config("index('home.tsx'), ...prefix('admin', more)", "import { more } from './admin/routes'\n"),
                              "home", "admin/users", "admin/logs", "frame",
                              **{"app/admin/routes.ts": "import { %s } from '@react-router/dev/routes'\n%s%s" % (helpers, before, users)})
                self.assertEqual(self.pages(project), {"/": ["home"], "/admin/users": ["admin/users"], "/admin/logs": ["admin/logs"]})

    def test_a_module_that_shows_nothing_is_no_page_and_is_not_unread(self):
        project = app(config("""index('home.tsx'), route('logout', 'logout.ts'), route('old', 'old.tsx'), route('again', 'again.tsx'),
            route('api/*', 'api.ts'), route('team', 'team.tsx', [index('go.ts'), route('a', 'a.tsx')])"""), "home", "team", "a", **{
            "app/logout.ts": "export const action = () => redirect('/') // no default export",
            "app/old.tsx": "import { Navigate } from 'react-router'\nexport default function Old() { return <Navigate to='/' /> }",
            "app/again.tsx": "import View from './home'\nexport { View as default }",
            "app/api.ts": "export function loader() { return Response.json({ default: 1 }) }", "app/go.ts": "export const loader = () => redirect('a')"})
        self.assertEqual(self.pages(project), {"/": ["home"], "/again": ["again"], "/team/a": ["a"]})

    def test_the_table_is_looked_for_where_the_config_says(self):
        for name, project, folder in (
                ("a folder", app(config("index('home.tsx')"), "home", folder="src", **{
                    "react-router.config.ts": "export default { ssr: false, appDirectory: './src/' } satisfies Config"}), "src"),
                ("a constant", app(config("index('home.tsx')"), "home", folder="web/client", **{
                    "react-router.config.mjs": "const config = { appDirectory: 'web' + '/client' }\nexport default config"}), "web/client"),
                ("one it does not tell", app(config("index('home.tsx')"), "home", **{
                    "react-router.config.js": "export default { appDirectory: process.env.APP }"}), "app")):
            with self.subTest(name):
                self.assertEqual(self.pages(project, folder), {"/": ["home"]})
        for ext in (".js", ".jsx", ".tsx", ".mjs", ".mts"):
            with self.subTest(ext):
                project = app("", "home", **{"app/routes" + ext: "import { index } from '@react-router/dev/routes'\nexport default [index('home.tsx')]"})
                del project[TABLE]
                self.assertEqual(self.pages(project), {"/": ["home"]})

    def test_a_basename_comes_before_every_address(self):
        project = app(config("index('home.tsx'), route('/a', 'a.tsx')"), "home", "a", **{
            "react-router.config.ts": "export default { basename: '/shop/' }"})
        self.assertEqual(self.pages(project), {"/shop": ["home"], "/shop/a": ["a"]})

    def test_another_file_of_that_name_does_not_count(self):
        # a data router's table in app/routes.ts
        project = {"package.json": '{"dependencies": {"react-router": "7.6.0"}}', "app/home.tsx": "export const Home = () => <p />",
                   "app/routes.tsx": "import { createBrowserRouter } from 'react-router'\nimport { Home } from './home'\n"
                   "export default createBrowserRouter([{ path: '/start', element: <Home /> }])"}
        self.assertEqual(self.pages(project), {"/start": ["home"]})

    def test_each_route_that_cannot_be_read_is_listed_with_its_reason_and_costs_that_route_only(self):
        project = app(config("""
  index('home.tsx'),
  route(prefixes.x, 'a.tsx', [
    route('b', 'b.tsx'),
  ]),
  route('gone', './gone.tsx'),
  route('guide', './guide.mdx'),
  route('any', pick('any')),
  ...prefix(lang, [index('c.tsx'), layout('frame.tsx', [route('d', 'd.tsx')])]),
  ...pages.map((p) => route(p, 'b.tsx')),
  autoRoutes(),
  route(...rest),
  route('ok', 'ok.tsx'),
""", "const { route: far } = relative(somewhere())\n"), "home", "a", "b", "c", "d", "frame", "ok", **{"app/guide.mdx": "# Guide"})
        data = self.inventory(project)
        self.assertEqual([(r["line"] - 3, r["route"], r["reason"]) for r in sorted(data["unread_routes"], key=lambda r: r["line"])], [
            (2, "prefixes.x", "dynamic path"), (3, "b", "dynamic path"), (5, "/gone", "page not found"), (6, "/guide", "page not found"),
            (7, "/any", "dynamic page"), (8, "index('c.tsx')", "dynamic path"), (8, "d", "dynamic path"),
            (9, "pages.map((p) => route(p, 'b.tsx'))", "dynamic path"), (10, "autoRoutes()", "dynamic path"),
            (11, "route(...rest)", "dynamic path")])
        self.assertEqual({u["unit"]: u["files"] for u in data["units"] if u["kind"] == "route"}, {"/": ["app/home.tsx"], "/ok": ["app/ok.tsx"]})
        self.assertEqual(self.printed(project), "2 surfaces, 1 shared unit, 9 frontend files (react-router); 10 unread routes")

    def test_a_project_where_no_route_can_be_read_falls_back_to_directories_and_says_so(self):
        project = app(config("route(BASE, 'home.tsx'), index(pick()), ...plugins()"), "home")
        data = self.inventory(project)
        self.assertEqual((data["framework"], data["fallback"], {u["kind"] for u in data["units"]}), ("react-router", "directories", {"directory"}))
        self.assertEqual(self.printed(project), "1 surfaces, 0 shared units, 3 frontend files (directories); react-router: 3 declared routes not read")

    def test_a_table_made_by_the_adapter_of_remix_is_not_read_and_the_line_says_so(self):
        project = {"package.json": '{"dependencies": {"@remix-run/react": "2.0.0"}}', "app/home.tsx": page("Home"),
                   TABLE: "import { remixRoutesOptionAdapter } from '@react-router/remix-routes-option-adapter'\n"
                          "export default remixRoutesOptionAdapter((defineRoutes) => defineRoutes((route) => { route('/', 'home.tsx') }))"}
        self.assertEqual([r[1:] for r in self.unread(project)], [(TABLE, 2, "dynamic path")])
        self.assertEqual(self.printed(project), "1 surfaces, 0 shared units, 2 frontend files (directories); react-router: 1 declared route not read")

    def test_a_table_filtered_or_made_by_functions_is_read(self):
        for text in ("export default [index('home.tsx'), dev && route('about', 'about.tsx')].filter(Boolean)",
                     "const page = (path, file, more = []) => route(path, file, more)\nexport default [index('home.tsx'), page('about', './about.tsx')]"):
            with self.subTest(text):
                self.assertEqual(self.pages(app(IMPORT + text, "home", "about")), {"/": ["home"], "/about": ["about"]})
        project = app(IMPORT + "const page = (path) => route(path, 'home.tsx')\nexport default [\npage('/'),\npage(a),\npage(b)]", "home")
        self.assertEqual(self.unread(project), [("page(a)", TABLE, 5, "dynamic path"), ("page(b)", TABLE, 6, "dynamic path")])

    def test_flat_routes_alone_gives_what_the_convention_gives(self):
        files = {"app/components/%s.tsx" % n: "export const %s = () => <nav />" % n for n in ("Nav", "Card")}
        project = app(FLAT + "export default flatRoutes() satisfies RouteConfig", "routes/about", "routes/blog.$slug", "routes/shop/route", **files)
        project["app/routes/_index.tsx"] = "import { Card } from '~/components/Card'\n" + page("Home")
        project["app/root.tsx"] = "import { Nav } from './components/Nav'\n" + ROOT
        units = self.units(project)
        self.assertEqual(units["/"], ["app/components/Card.tsx", "app/routes/_index.tsx"])
        self.assertEqual(units["shared"].pop(), TABLE)
        del project[TABLE]
        self.assertEqual(units, self.units(project))

    def test_flat_routes_reads_the_whole_convention(self):
        names = {"_index": "/", "concerts": None, "concerts._index": "/concerts", "concerts.trending": "/concerts/trending",
                 "concerts.$city": "/concerts/:city", "concerts_.mine": "/concerts/mine", "files.$": "/files/*", "($lang).about": "/:lang?/about",
                 "(old)._index": "/old?", "sitemap[.]xml": "/sitemap.xml", "[_]under": "/_under", "_auth": None, "_auth.login": "/login",
                 "_auth.team._index": "/team", "$": "/*", "app.route": "/app/route", "cards/route": "/cards", "cards.new/index": "/cards/new",
                 "dash": "/dash", "dash.stats": "/dash/stats"}
        project = app(FLAT + "export default flatRoutes()", *("routes/" + n for n in names), "routes/cards/list", "routes/empty/view",
                      "routes/.hidden", **{"app/routes/feed.ts": "export const loader = () => 1", "app/routes/style.css": "p { color: red }"})
        self.assertEqual(self.pages(project), {url: ["routes/" + n] for n, url in names.items() if url})

    def test_flat_routes_nests_files_inside_the_longest_name_before_theirs(self):
        project = app(FLAT + "export default flatRoutes()", "routes/a.b.c", "routes/a_.d", "routes/ab", "routes/a.b._index",
                      **{"app/routes/%s.tsx" % n: "import { Bar } from '../bar-%s'\nexport default () => <Bar />" % n for n in ("a", "a.b")},
                      **{"app/bar-%s.tsx" % n: "export const Bar = () => <nav />" for n in ("a", "a.b")})
        shared = ["app/bar-a.b.tsx", "app/bar-a.tsx", "app/root.tsx", "app/routes.ts", "app/routes/a.b.tsx"]
        self.assertEqual(self.units(project), {
            "/a": ["app/routes/a.tsx"], "/a/b": ["app/routes/a.b._index.tsx"], "/a/b/c": ["app/routes/a.b.c.tsx"],
            "/a/d": ["app/routes/a_.d.tsx"], "/ab": ["app/routes/ab.tsx"], "shared": shared})

    def test_flat_routes_keeps_the_first_of_two_files_for_one_address(self):
        project = app(FLAT + "export default flatRoutes()", "routes/_a.login", "routes/_public.login", "routes/_a", "routes/both", "routes/both/route",
                      "routes/one/route", "routes/one/index")
        self.assertEqual(self.pages(project), {"/login": ["routes/_public.login"], "/both": ["routes/both/route"], "/one": ["routes/one/route"]})

    def test_flat_routes_is_mixed_with_the_helpers_and_takes_options(self):
        for name, routes, before in (
                ("spread", "index('home.tsx'), ...(await flatRoutes({ rootDirectory: './pages', ignoredRouteFiles: ignored }))", ""),
                ("a constant", "index('home.tsx'), ...found", "const found = await flatRoutes({ rootDirectory: 'pages', ignoredRouteFiles: ignored })\n")):
            with self.subTest(name):
                project = app(FLAT + "const ignored = ['**/*.{spare,old}.tsx', 'pages/draft*', '**/skip/**', 'pages/deep']\n" + before +
                              "export default [%s]" % routes, "home", "pages/about", "pages/a.spare", "pages/b.old", "pages/drafts",
                              "pages/deep/route", "pages/spare", "routes/no")
                self.assertEqual(self.pages(project), {"/": ["home"], "/about": ["pages/about"], "/spare": ["pages/spare"]})
        project = app(FLAT + "export default [layout('frame.tsx', prefix('docs', await flatRoutes())), route('ok', 'ok.tsx')]",
                      "frame", "ok", "routes/_index", "routes/a", "routes/a.b", "routes/_g.c")
        self.assertEqual(self.pages(project), {"/docs": ["routes/_index"], "/docs/a": ["routes/a"], "/docs/a/b": ["routes/a.b"],
                                               "/docs/c": ["routes/_g.c"], "/ok": ["ok"]})

    def test_flat_routes_with_options_that_cannot_be_told_is_unread(self):
        for options in ("{ rootDirectory: dir }", "{ ignoredRouteFiles: globs }", "{ ignoredRouteFiles: ['**/!(*.route).tsx'] }", "options"):
            with self.subTest(options):
                project = app(config("index('home.tsx'), ...(await flatRoutes(%s))" % options, FLAT[len(IMPORT):]), "home", "routes/a")
                self.assertEqual(self.unread(project), [("flatRoutes(%s)" % options, TABLE, 3, "dynamic path")])
        self.assertEqual(self.pages(app(FLAT + "export default [index('home.tsx'), ...(await flatRoutes({ rootDirectory: 'none' }))]", "home")), {"/": ["home"]})

    def test_a_path_that_leads_out_of_the_project_is_not_followed(self):
        base = self.folder({"outside/routes.ts": config("index('home.tsx')"), "outside/home.tsx": page("Out"), "outside/a.tsx": page("Out"),
                            "project/package.json": app("")["package.json"], "project/app/home.tsx": page("Home")})
        project = os.path.join(base, "project")
        link(os.path.join(base, "outside"), os.path.join(project, ".linked-outside"))

        def write(name, text):
            with open(os.path.join(project, name), "w", encoding="utf-8") as f:
                f.write(text)
        paths = [*outside(project), ".linked-outside", "C:", "nul"]
        for path in paths:
            with self.subTest(path):
                write("react-router.config.ts", "export default { appDirectory: %r }" % path)
                self.assertEqual(self.asked_outside(project), [])
        write("react-router.config.ts", "")
        write(TABLE, FLAT + "export default [index('home.tsx'), %s]" % ", ".join(
            "route('x%d', %r), relative(%r).index('a.tsx'), ...(await flatRoutes({ rootDirectory: %r, ignoredRouteFiles: ['../*'] }))" % (
                i, path + "/a.tsx", path, path) for i, path in enumerate(paths)))
        self.assertEqual(self.asked_outside(project), [])
        self.assertEqual({u["unit"]: u["entries"] for u in self.inventory(project)["units"]}, {"/": ["app/home.tsx"], "shared": []})

    def test_a_table_that_holds_itself_or_is_broken_ends(self):
        for text in ("const all = [route('x', 'home.tsx', all)]\nexport default all", "const all = [...prefix('x', all)]\nexport default all",
                     "const more = () => [route('x', 'home.tsx', more())]\nexport default more()", "export default [route('x', 'home.tsx', [",
                     "export default", "export default [route(), index(), layout(), prefix(), prefix('a'), flatRoutes(1), {}, relative().route('a', 'b')]",
                     "export default %s" % ("[route('a', 'home.tsx', " * 3000 + "])" * 3000), "export { default } from './routes'",
                     "export default %s%s" % ("prefix('a', " * 3000, ")" * 3000)):
            with self.subTest(text[:60]):
                self.inventory(app(FLAT + text, "home"))

    def test_a_table_without_end_costs_its_own_routes_and_not_those_after_it(self):
        doubled = "".join("const f%d = () => [route('a', 'home.tsx', f%d()), route('b', 'home.tsx', f%d())]\n" % (i, i + 1, i + 1)
                          for i in range(20)) + "const f20 = () => [index('home.tsx')]\n"
        long = "const s0 = ''\n" + "".join("const s%d = s%d + s%d\n" % (i + 1, i, i) for i in range(20))
        late, real = "route('late', 'late.tsx')", "route('real', 'real.tsx')"
        for name, text, loop in (("routes", doubled, "route('loop', 'home.tsx', [...f0(), %s])" % late),
                                 ("steps", long, "route('loop', 'home.tsx', [route(s20, 'home.tsx'), %s])" % late)):
            with self.subTest(name):
                data = self.inventory(app(config(loop + ", " + real, text), "home", "late", "real"))
                self.assertIn(("/real", ["app/real.tsx"]), [(u["unit"], u["files"]) for u in data["units"]])
                self.assertIn((late, "dynamic path"), [(r["route"], r["reason"]) for r in data["unread_routes"]])

    def test_a_call_that_leads_nowhere_ends(self):
        for name, functions in CALLS.items():
            for table in ("f()", "[f(), f(f(f())), ...f(), route('x', f(), f()), route(f(), 'home.tsx'), index('home.tsx')]"):
                with self.subTest(name, table=table):
                    data = self.inventory(app(IMPORT + functions + "\nexport default " + table, "home"))
                    self.assertEqual(data["fallback"], "directories" if table == "f()" else None)
                    self.assertTrue(data["unread_routes"])

    def test_a_project_made_to_exhaust_the_reader_gives_an_inventory_in_seconds(self):
        twice = "const r0 = [%s]\n" + "".join("const r%d = prefix('a', [...r%d, ...r%d])\n" % (i + 1, i, i) for i in range(40)) + "export default r40"
        nested = "routes/" + ".".join("a" * 60)
        many = {"app/routes/%s.tsx" % ("a" * 20 + str(i)): "" for i in range(1500)}
        for name, project in (
                ("tables spread twice", app(IMPORT + twice % "index('home.tsx')", "home")), ("empty ones", app(IMPORT + twice % "", "home")),
                ("a name of many parts", app(FLAT + "export default flatRoutes()", nested, *(nested[:-2 * i] for i in range(1, 60)))),
                ("slow globs", app(FLAT + "export default [%s]" % "".join("...(await flatRoutes({ ignoredRouteFiles: ['%s', '**/%s'] })), " % (
                    "*a" * 400, "**/" * 300) for _ in range(300)), **many)),
                ("braces", app(FLAT + "export default flatRoutes({ ignoredRouteFiles: ['%s'] })" % ("{a,b}" * 150), "home"))):
            with self.subTest(name):
                started = time.time()
                self.inventory(project)
                self.assertLess(time.time() - started, 15)


if __name__ == "__main__":
    unittest.main()
