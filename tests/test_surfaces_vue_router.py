"""Vue Router pages are surfaces: the forms a route table takes, the routes that cannot be read, and what a shared page
and an unread route do to the inventory. The fixture app is in test_designscan.py. Run: python -m unittest discover -s tests"""
import json
import subprocess
import sys
import time
import unittest

from surfaces_project import CALLS, SCAN, SurfacesProject

TABLE = "src/router.ts"
IMPORTS = "import { createRouter, createWebHistory } from 'vue-router'\n"


def app(router, *pages, **more):
    """A Vue project with this router and an empty page src/<name>.vue for each of pages."""
    return {"package.json": '{"dependencies": {"vue": "3.5.0", "vue-router": "4.5.0"}}', TABLE: IMPORTS + router,
            **{"src/%s.vue" % name: "<template><h1>%s</h1></template>\n" % name for name in pages}, **more}


def table(records):
    return "export default createRouter({ history: createWebHistory(), routes: [%s] })\n" % records


class VueRouter(SurfacesProject):
    def pages(self, project):
        """{surface: its page files, without src/ and .vue}, and nothing unread."""
        data = self.inventory(project)
        self.assertEqual((data["framework"], data["fallback"], data["unread_routes"]), ("vue-router", None, []))
        return {u["unit"]: [f[4:-4] for f in u["entries"]] for u in data["units"] if u["kind"] == "route"}

    def test_the_table_is_found_wherever_it_is_written(self):
        two = {"/": ["Home"], "/about": ["About"]}
        home, about = "{ path: '/', component: () => import('./Home.vue') }", "{ path: '/about', component: About }"
        about_import = "import About from './About.vue'\n"
        for name, text, more in (
                ("inline", about_import + table(home + "," + about), {}),
                ("typed constant", about_import + "const routes: Array<RouteRecordRaw> = [%s, %s] as const\n"
                 "createRouter({ routes: routes as RouteRecordRaw[] })" % (home, about), {}),
                ("spread", about_import + "const rest = [%s]\ncreateRouter({ routes: [%s, ...rest] })" % (about, home), {}),
                ("concat", about_import + "const rest = [%s]\ncreateRouter({ routes: [%s].concat(rest) })" % (about, home), {}),
                ("named import", "import { routes } from './routes'\ncreateRouter({ routes })",
                 {"src/routes.ts": about_import + "export const routes = [%s, %s]" % (home, about)}),
                ("default import, re-exported", "import routes from './tables'\ncreateRouter({ routes })",
                 {"src/tables/index.ts": "export { default } from './all'\n",
                  "src/tables/all.ts": "import About from '../About.vue'\nexport default [%s, %s]" % (
                      home.replace("./", "../"), about)}),
                ("a function", about_import + "function routes(): RouteRecordRaw[] { return [%s, %s] }\n"
                 "export const make = () => createRouter({ routes: routes() })" % (home, about), {}),
                ("options in a constant", about_import + "const options = { routes: [%s, %s] }\ncreateRouter(options)" % (
                    home, about), {}),
                ("filtered", about_import + "const all = [%s, flag && %s]\ncreateRouter({ routes: all.filter(Boolean) })" % (home, about), {}),
                ("made again out of itself", about_import + "let routes: RouteRecordRaw[] = []\nroutes = routes.concat([%s])\n"
                 "if (flag) routes = [...routes, %s]\ncreateRouter({ routes })" % (home, about), {}),
                ("made again, then pushed", about_import + "let routes = []\nroutes = routes.concat([%s])\nroutes.push(%s)\n"
                 "createRouter({ routes })" % (home, about), {}),
                ("Ionic", about_import + "import { createRouter as make } from '@ionic/vue-router'\nmake({ routes: [%s, %s] })" % (home, about), {}),
                ("a branch", about_import + "createRouter({ routes: [%s, ...(import.meta.env.DEV ? [%s] : [])] })" % (
                    home, about), {}),
                ("pushed", about_import + "const routes = [%s]\nif (flag) routes.push(%s)\ncreateRouter({ routes })" % (
                    home, about), {}),
                ("added", about_import + "const router = createRouter({ routes: [%s] })\nrouter.addRoute(%s)" % (home, about), {}),
                ("added in another file", table(home),
                 {"src/late.ts": about_import + "import router from './router'\nrouter.addRoute(%s)" % about})):
            with self.subTest(name):
                self.assertEqual(self.pages(app(text, "Home", "About", **more)), two)

    def test_the_name_createRouter_has_in_the_file_does_not_matter_and_another_one_does_not_count(self):
        home = "{ path: '/', component: () => import('./Home.vue') }"
        for text in ("import { createRouter as make } from 'vue-router'\nexport const createRouter = () => make({ routes: [%s] })",
                     "import * as VueRouter from 'vue-router'\nVueRouter.createRouter({ routes: [%s] })",
                     "createRouter({ routes: [%s] })"):  # imported by a build tool
            with self.subTest(text):
                self.assertEqual(self.pages({**app("", "Home"), TABLE: text % home}), {"/": ["Home"]})
        other = self.inventory({**app("", "Home"), TABLE: "import { createRouter } from './mine'\ncreateRouter({ routes: [%s] })" % home})
        self.assertEqual((other["fallback"], other["unread_routes"]), ("directories", []))

    def test_the_ways_a_record_names_its_page(self):
        lazy = "{ path: '/', component: %s }"
        for name, text, more in (
                ("a constant", "const Page = () => import('./Home.vue')\n" + table(lazy % "Page"), {}),
                ("a block", table(lazy % "async () => { return await import('./Home.vue') }"), {}),
                ("a comment in the import", table(lazy % "() => import(/* webpackChunkName: 'home' */ './Home.vue')"), {}),
                ("a require", table(lazy % "require('./Home.vue').default"), {}),
                ("then", table(lazy % "() => import('./pages').then((m) => m.Home)"),
                 {"src/pages.ts": "export { default as Home } from './Home.vue'\n"}),
                ("a wrapper", "import { defineAsyncComponent } from 'vue'\n" + table(
                    lazy % "defineAsyncComponent(() => import('./Home.vue'))"), {}),
                ("a wrapper with options", "import { defineAsyncComponent } from 'vue'\nimport Wait from './Wait.vue'\n" + table(
                    lazy % "defineAsyncComponent({ loader: () => import('./Home.vue'), loadingComponent: Wait })"),
                 {"src/Wait.vue": "<p />"}),
                ("an object of pages", "import * as pages from './pages'\n" + table(lazy % "pages.Home"),
                 {"src/pages.ts": "import Home from './Home.vue'\nexport { Home }\n"})):
            with self.subTest(name):
                self.assertEqual(self.pages(app(text, "Home", **more)), {"/": ["Home"]})
        # a page written in a script is that script
        data = self.inventory(app("import { Home } from './Home'\n" + table(lazy % "Home"), **{
            "src/Home.ts": "import { defineComponent } from 'vue'\nexport const Home = defineComponent({ template: '<p>Hi</p>' })\n"}))
        self.assertEqual([(u["unit"], u["entries"]) for u in data["units"] if u["kind"] == "route"], [("/", ["src/Home.ts"])])

    def test_the_page_given_to_a_helper_is_the_page_and_the_helper_is_around_it(self):
        helpers = """import { defineAsyncComponent, h } from 'vue'
            import Frame from './Frame.vue'
            export const load = (loader) => defineAsyncComponent({ loader, delay: 200 })
            export function framed(page, meta = {}) { return { render: () => h(Frame, null, { default: () => h(page) }) } }
            export const loud = (page) => framed(page)"""
        for name, component in (("a loader", "load(() => import('./A.vue'))"), ("a component", "framed(A)"), ("options too", "framed(A, options)"),
                                ("a helper of a helper", "loud(A)"), ("twice", "framed(framed(A))"), ("a constant", "Framed")):
            with self.subTest(name):
                units = self.units(app("""import A from './A.vue'
                    import B from './B.vue'
                    import { framed, load, loud } from './helpers'
                    import { options } from './options'
                    const Framed = framed(A)
                    """ + table("{ path: '/a', component: %s }, { path: '/b', component: B }" % component), "A", "B", "Frame", **{
                        "src/helpers.ts": helpers, "src/options.ts": "export const options = { wide: true }"}))
                self.assertEqual((units["/a"], units["/b"]), (["src/A.vue", "src/Frame.vue", "src/helpers.ts"], ["src/B.vue"]))

    def test_a_helper_whose_page_cannot_be_told_is_unread(self):
        project = app("""import { both, own } from './helpers'
import A from './A.vue'
import B from './B.vue'
createRouter({ routes: [
  { path: '/', component: A },
  { path: '/both', component: both(A, B) },
  { path: '/own', component: own('title') },
  { path: '/gone', component: own(() => import('./Gone.vue')) },
] })""", "A", "B", **{"src/helpers.ts": "export const both = (a, b) => ({ render: () => [a, b] })\nexport const own = (page) => ({ render: () => page })"})
        self.assertEqual(self.unread(project), [("/both", TABLE, 7, "dynamic page"), ("/own", TABLE, 8, "dynamic page"),
                                                ("/gone", TABLE, 9, "page not found")])
        self.assertEqual(self.units(project), {"/": ["src/A.vue"], "shared": ["src/B.vue", "src/helpers.ts", TABLE]})

    def test_a_record_made_by_a_function_takes_the_arguments_of_the_call(self):
        project = app("""import { page } from './page'
import A from './A.vue'
createRouter({ routes: [
  page('/', A),
  page('/late', () => import('./Late.vue'), { name: 'late' }),
  page(base, A),
  page(other, A),
  page('/any', pick('any')),
] })""", "A", "Late", **{"src/page.ts": "export function page(path, component, extra = {}) { return { path, component, ...extra } }"})
        self.assertEqual(self.unread(project), [("page(base, A)", TABLE, 7, "dynamic path"), ("page(other, A)", TABLE, 8, "dynamic path"),
                                                ("/any", TABLE, 9, "dynamic page")])
        self.assertEqual(self.units(project), {"/": ["src/A.vue"], "/late": ["src/Late.vue"], "shared": ["src/page.ts", TABLE]})

    def test_children_carry_their_parents_path_unless_theirs_starts_with_a_slash(self):
        self.assertEqual(self.pages(app(table("""
            { path: '/shop', component: () => import('./Shop.vue'), children: [
              { path: '', component: () => import('./Home.vue') },
              { path: 'sale/', component: () => import('./Sale.vue'), children: [
                { path: ':id(\\\\d+)', component: () => import('./Item.vue') }] },
              { path: '/cart', component: () => import('./Cart.vue') }] },
            { path: '/admin', children: [{ path: 'users', component: () => import('./Users.vue') }] }"""),
            "Shop", "Home", "Sale", "Item", "Cart", "Users")), {
                "/shop": ["Home"], "/shop/sale/": ["Sale"], "/shop/sale/:id(\\d+)": ["Item"], "/cart": ["Cart"],
                "/admin/users": ["Users"]})

    def test_a_parent_whose_own_address_redirects_is_a_layout_only(self):
        for parent, child in ((", redirect: '/trash/tasks'", ""), ("", "{ path: '', redirect: { name: 'tasks' } },")):
            with self.subTest(parent=parent):
                units = self.units(app(table("""{ path: '/trash', component: () => import('./Trash.vue')%s, children: [%s
                    { path: 'tasks', component: () => import('./Tasks.vue') }] }""" % (parent, child)), "Trash", "Tasks"))
                self.assertEqual(units, {"/trash/tasks": ["src/Tasks.vue", "src/Trash.vue"], "shared": [TABLE]})

    def test_the_component_that_only_shows_the_children_is_no_page(self):
        for shell in ("RouterView", "{ template: '<router-view />' }"):
            with self.subTest(shell):
                self.assertEqual(self.pages(app("import { RouterView } from 'vue-router'\n" + table("""
                    { path: '/admin', component: %s, children: [{ path: 'users', component: () => import('./Users.vue') }] }
                    """ % shell), "Users")), {"/admin/users": ["Users"]})

    def test_an_alias_is_one_more_address_and_the_children_of_an_aliased_record_have_one_more_too(self):
        data = self.inventory(app(table("""
            { path: '/users/:id', alias: '/u/:id', component: () => import('./User.vue'), children: [
              { path: 'profile', alias: ['/me', 'about'], component: () => import('./Profile.vue') }] }"""), "User", "Profile"))
        self.assertEqual({u["unit"]: u["routes"] for u in data["units"] if u["kind"] == "route"}, {
            "/users/:id": ["/users/:id", "/u/:id"],
            "/users/:id/profile": ["/users/:id/profile", "/u/:id/profile", "/me", "/users/:id/about", "/u/:id/about"]})

    def test_a_record_added_to_a_named_one_is_its_child(self):
        project = app("const router = " + table("{ path: '/shop', name: 'shop', component: () => import('./Shop.vue') }")[15:] + """
            router.addRoute('shop', { path: 'sale', component: () => import('./Sale.vue') })
            router.addRoute(other, { path: 'lost', component: () => import('./Sale.vue') })""", "Shop", "Sale")
        self.assertEqual(self.units(project), {"/shop": ["src/Shop.vue"], "/shop/sale": ["src/Sale.vue"], "shared": [TABLE]})
        self.assertEqual(self.unread(project), [("lost", TABLE, 5, "dynamic path")])

    def test_two_pages_at_one_address_are_one_surface(self):
        for records in ("{ path: '/', component: beta ? A : B }",
                        "{ path: '/', component: A }, { path: '/', component: B }"):
            with self.subTest(records):
                self.assertEqual(self.pages(app("import A from './A.vue'\nimport B from './B.vue'\n" + table(records), "A", "B")),
                                 {"/": ["A", "B"]})

    def test_a_view_beside_two_pages_is_shared_and_does_not_make_them_one(self):
        units = self.units(app(table("""
            { path: '/a', components: { side: () => import('./Side.vue'), default: () => import('./A.vue') } },
            { path: '/b', components: { default: () => import('./B.vue'), side: () => import('./Side.vue') } }"""), "A", "B", "Side"))
        self.assertEqual(units, {"/a": ["src/A.vue"], "/b": ["src/B.vue"], "shared": ["src/Side.vue", TABLE]})

    def test_a_page_that_imports_the_router_does_not_reach_the_other_pages(self):
        # neither through the table, a barrel the table takes them from, nor a line that is commented out
        units = self.units(app("""import { A, B } from './pages'
            createRouter({ routes: [{ path: '/a', component: A }, { path: '/b', component: B }] })
            // import Old from './Old.vue'
            """, "Old", **{
                "src/pages/index.ts": "export { default as A } from './A.vue'\nexport { default as B } from './B.vue'\n",
                "src/pages/A.vue": "<script>\nimport router from '../router'\n</script>\n",
                "src/pages/B.vue": "<script>\nimport Part from '../Part.vue'\n</script>\n", "src/Part.vue": "<p />\n"}))
        self.assertEqual(units, {"/a": ["src/pages/A.vue", TABLE], "/b": ["src/Part.vue", "src/pages/B.vue"],
                                 "shared": ["src/Old.vue", "src/pages/index.ts"]})

    def test_each_route_that_cannot_be_read_is_listed_with_its_reason_and_costs_that_route_only(self):
        project = app("""import { extra } from 'some-plugin'
createRouter({ routes: [
  { path: '/', component: () => import('./Home.vue') },
  { path: prefix + '/a', component: () => import('./A.vue'), children: [
    { path: 'b', component: () => import('./B.vue') },
    { path: '/c', component: () => import('./C.vue') }] },
  { path: '/gone', component: () => import('./Gone.vue') },
  { path: '/any', component: () => import(`./${name}.vue`) },
  { path: '/load', component: loadPage('A') },
  ...extra,
  { path: '/ok', alias: window.OLD, component: () => import('./Ok.vue') },
] })
router.addRoute(record)
""", "Home", "A", "B", "C", "Ok")
        data = self.inventory(project)
        self.assertEqual(sorted((r["line"], r["route"], r["reason"]) for r in data["unread_routes"]), [
            (5, "prefix + '/a'", "dynamic path"), (6, "b", "dynamic path"), (8, "/gone", "page not found"),
            (9, "/any", "dynamic page"), (10, "/load", "dynamic page"), (11, "extra", "dynamic path"),
            (12, "window.OLD", "dynamic path"), (14, "record", "dynamic path")])
        self.assertEqual({u["unit"]: u["files"] for u in data["units"]}, {
            "/": ["src/Home.vue"], "/c": ["src/A.vue", "src/C.vue"], "/ok": ["src/Ok.vue"], "shared": ["src/B.vue", TABLE]})
        self.assertEqual(data["units"][-1]["unreached"], ["src/B.vue", TABLE])
        self.assertEqual(self.printed(project),
                         "3 surfaces, 1 shared unit, 6 frontend files (vue-router); 8 unread routes")
        self.assertEqual(self.printed(app(table("{ path: '/', component: () => import('./Home.vue') }, ...extra"), "Home")),
                         "1 surfaces, 1 shared unit, 2 frontend files (vue-router); 1 unread route")

    def test_a_project_where_no_route_can_be_read_falls_back_to_directories_and_says_so(self):
        project = app(table("{ path: BASE, component: () => import('./Home.vue') }, { path: '/x', component: load('X') }"), "Home")
        data = self.inventory(project)
        self.assertEqual((data["framework"], data["fallback"], [u["kind"] for u in data["units"]]),
                         ("vue-router", "directories", ["directory"]))
        self.assertEqual(self.printed(project), "1 surfaces, 0 shared units, 2 frontend files (directories); "
                                                "vue-router: 2 declared routes not read")
        self.assertEqual(self.unread(app("createRouter({ routes: setupLayouts(generated) })")),
                         [("setupLayouts(generated)", TABLE, 2, "dynamic path")])
        self.assertEqual(self.printed(app("", "Home")), "1 surfaces, 0 shared units, 2 frontend files (directories)")

    def test_the_table_of_vue_router_3_is_not_read_and_the_line_says_so(self):
        for text in ("import VueRouter from 'vue-router'\nconst routes = [{ path: '/', component: Home }]\nexport default new VueRouter({ routes })",
                     "import Router from 'vue-router'\n\nexport default new Router({ mode: 'history', routes: [{ path: '/', component: Home }] })"):
            with self.subTest(text):
                project = {**app("", "Home"), TABLE: text}
                self.assertEqual([r[1:] for r in self.unread(project)], [(TABLE, 3, "dynamic path")])
                self.assertEqual(self.printed(project), "1 surfaces, 0 shared units, 2 frontend files (directories); "
                                                        "vue-router: 1 declared route not read")

    def test_a_table_that_holds_itself_or_is_broken_ends(self):
        self.assertEqual(self.unread(app("const routes = [{ path: 'x', component: X, children: routes }]\ncreateRouter({ routes })")),
                         [("{ path: 'x', component: X, children: routes }", TABLE, 2, "dynamic path"), ("/x", TABLE, 2, "dynamic page")])
        self.inventory(app("createRouter({ routes: [{ path: '/', component: () => import('./Home.vue' }", "Home"))
        deep = "const c0 = []\n" + "".join("const c%d = [{ path: 'x', children: c%d }]\n" % (i + 1, i) for i in range(500))
        self.assertEqual([r[3] for r in self.unread(app(deep + "createRouter({ routes: c500 })"))], ["dynamic path"])

    def test_a_call_that_leads_nowhere_ends(self):
        for name, functions in CALLS.items():
            with self.subTest(name):
                data = self.inventory(app(functions + "\n" + table("""{ path: '/', component: () => import('./Home.vue') }, f(), ...f(),
                    { path: '/a', component: f() }, { path: '/b', component: f(f()), children: f() }, { path: f(), component: Home },
                    { path: '/c', component: defineAsyncComponent({ loader: f() }) }"""), "Home"))
                self.assertEqual((data["units"][0]["unit"], bool(data["unread_routes"])), ("/", True))

    def test_a_hostile_script_gives_an_inventory_all_the_same(self):
        home = table("{ path: '/', component: () => import('./Home.vue') }, { path: x }")
        for name, text in (("async", "async " * 5000 + "x"), ("casts", "<T>" * 5000 + "x"), ("both", "async <T>" * 5000 + "(x)"),
                           ("casts to a function", "<T>(" * 5000 + "x")):
            with self.subTest(name):
                self.assertEqual(self.units(app("const x = %s;\n%s" % (text, home), "Home"))["/"], ["src/Home.vue"])

    def test_aliases_do_not_multiply_without_end(self):
        # a record gives each of its addresses to its children: past the cap an alias is left out, and the record says so
        aliased = "{ path: 'p', alias: ['a', 'b', 'c'], component: () => import('./Home.vue'), children: ["
        started = time.time()
        data = self.inventory(app(table("{ path: '/', children: [" + aliased * 30 + "] }" * 31), "Home"))
        self.assertLess(time.time() - started, 5)
        routes = data["units"][0]["routes"]
        self.assertEqual((routes[0], len(routes)), ("/p", len(set(routes))))
        self.assertIn("/" + "/".join("p" * 30), routes)
        self.assertEqual({(r["line"], r["reason"]) for r in data["unread_routes"]}, {(2, "dynamic path")})
        many = ", ".join("'/%d'" % i for i in range(60))
        data = self.inventory(app(table("{ path: '/', alias: [%s], component: () => import('./Home.vue') }" % many), "Home"))
        self.assertEqual((data["units"][0]["routes"], len(data["unread_routes"])), (["/"], 1))

    def test_records_repeated_by_functions_are_read_up_to_a_limit(self):
        calls = "".join("const f%d = () => [{ path: 'a', children: f%d() }, { path: 'b', children: f%d() }]\n" % (i, i + 1, i + 1)
                        for i in range(30))
        started = time.time()
        self.inventory(app(calls + "const f30 = () => [{ path: '', component: Home }]\ncreateRouter({ routes: f0() })", "Home"))
        self.assertLess(time.time() - started, 15)

    def test_a_table_without_end_costs_its_own_routes_and_not_those_after_it(self):
        doubled = "".join("const f%d = () => [{ path: 'a', children: f%d() }, { path: 'b', children: f%d() }]\n" % (i, i + 1, i + 1)
                          for i in range(20)) + "const f20 = () => [{ path: '', component: () => import('./Home.vue') }]\n"
        long = "const s0 = ''\n" + "".join("const s%d = s%d + s%d\n" % (i + 1, i, i) for i in range(20))
        after = "{ path: '/%s', component: () => import('./%s.vue') }"
        for name, text, loop in (("routes", doubled, "{ path: '/loop', children: [...f0(), %s] }" % (after % ("late", "Late"))),
                                 ("steps", long, "{ path: '/loop', children: [{ path: s20, component: () => import('./Home.vue') }, %s] }" % (after % ("late", "Late")))):
            with self.subTest(name):
                data = self.inventory(app(text + table(loop + ", " + after % ("real", "Real")), "Home", "Late", "Real"))
                self.assertIn(("/real", ["src/Real.vue"]), [(u["unit"], u["files"]) for u in data["units"]])
                self.assertIn((after % ("late", "Late"), "dynamic path"), [(r["route"], r["reason"]) for r in data["unread_routes"]])

    def test_a_table_of_a_test_or_a_story_is_no_route_table(self):
        fake = IMPORTS + table("{ path: '/fake', component: () => import('../Fake.vue') }, { path: X, component: Y }")
        project = app(table("{ path: '/', component: () => import('./Home.vue') }"), "Home", "Fake", **{
            name: fake for name in ("src/testing/router.ts", "src/utils/test/test.utils.ts", "src/testHelpers/router.ts",
                                    "src/__tests__/router.ts", "e2e/app.ts", "src/pages/Home.spec.ts", "src/Nav.stories.ts")})
        self.assertEqual(self.pages(project), {"/": ["Home"]})

    def test_hits_finds_a_unit_by_any_of_its_routes(self):
        folder = self.folder(app(table("""{ path: '/orders', alias: '/sales', component: () => import('./Orders.vue') },
            { path: '/orders/archive', component: () => import('./Orders.vue') },
            { path: '/', component: () => import('./Home.vue') }"""), "Orders", "Home"))
        for args in (["surfaces", "--out", "surfaces.json"], ["--surfaces", "surfaces.json", "--out", "hits.json"]):
            subprocess.run([sys.executable, SCAN, *args], cwd=folder, check=True, capture_output=True, timeout=60)
        for name in ("/orders", "orders", "/orders/archive", "orders/archive", "sales", "C:/Program Files/Git/orders/archive"):
            with self.subTest(name):
                out = subprocess.run([sys.executable, SCAN, "hits", "hits.json", name], cwd=folder, capture_output=True,
                                     text=True, encoding="utf-8", timeout=60)
                self.assertEqual((out.returncode, [r["file"] for r in json.loads(out.stdout or "[]")]), (0, ["src/Orders.vue"]))


if __name__ == "__main__":
    unittest.main()
