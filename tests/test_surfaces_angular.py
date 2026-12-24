"""Angular pages are surfaces: the forms a route table and a loader take, the routes that cannot be read, and the files
and components a component's template reaches. The fixture app is in test_designscan.py.
Run: python -m unittest discover -s tests"""
import time
import unittest

from surfaces_project import CALLS, SurfacesProject

ROUTES = "src/app.routes.ts"
IMPORTS = "import { provideRouter, RouterModule, Routes, Route, ROUTES } from '@angular/router'\n"
PACKAGE = '{"dependencies": {"@angular/core": "22.0.0", "@angular/router": "22.0.0"}}'


def component(name, options="template: ''", more=""):
    return "import { Component } from '@angular/core'\n%s\n@Component({ %s })\nexport class %s {}\n" % (more, options, name)


def module(name, options, more=""):
    return "import { NgModule } from '@angular/core'\n%s%s\n@NgModule({ %s })\nexport class %s {}\n" % (IMPORTS, more, options, name)


def app(routes, *pages, **more):
    """An Angular project with this route file and an empty component in src/<name>.ts for each of pages."""
    return {"package.json": PACKAGE, ROUTES: IMPORTS + routes,
            **{"src/%s.ts" % name: component(name) + "export default %s\n" % name for name in pages}, **more}


def table(records):
    return "export const routes: Routes = [%s]\nprovideRouter(routes)\n" % records


def lazy(path, name, more=""):
    return "{ path: '%s', loadComponent: () => import('./%s')%s }" % (path, name, more and ", " + more)


class Angular(SurfacesProject):
    def pages(self, project):
        """{surface: its page files, without src/ and .ts}, and nothing unread."""
        data = self.inventory(project)
        self.assertEqual((data["framework"], data["fallback"], data["unread_routes"]), ("angular", None, []))
        return {u["unit"]: [f[4:-3] for f in u["entries"]] for u in data["units"] if u["kind"] == "route"}

    def test_the_table_is_found_wherever_it_is_written(self):
        two = {"/": ["Home"], "/about": ["About"]}
        home, about = lazy("", "Home"), "{ path: 'about', component: About }"
        both, about_import = "[%s, %s]" % (home, about), "import { About } from './About'\n"
        for name, text, more in (
                ("inline", "provideRouter(%s, withHashLocation())" % both, {}),
                ("satisfies", "const routes = %s as const satisfies Routes\nprovideRouter(routes)" % both, {}),
                ("spread", "const rest: Route[] = [%s]\nprovideRouter([%s, ...rest])" % (about, home), {}),
                ("filtered", "const routes = [%s, flag && %s].filter((route) => !!route) as Routes\nprovideRouter(routes)" % (home, about), {}),
                ("made by functions", "const page = (path: string, component: any, more = {}): Route => ({ path, component, ...more })\n"
                 "provideRouter([%s, page('about', About)])" % home, {}),
                ("pushed", "const routes: Routes = [%s]\nif (dev) routes.push(%s)\nprovideRouter(routes)" % (home, about), {}),
                ("default import", "import routes from './routes'\nprovideRouter(routes)",
                 {"src/routes.ts": IMPORTS + about_import + "export default %s satisfies Routes" % both}),
                ("a module", "", {"src/app-routing.module.ts": module(
                    "AppRouting", "imports: [RouterModule.forRoot(routes, { useHash: true })], exports: [RouterModule]",
                    about_import + "const routes: Routes = %s\n" % both)}),
                ("a module's call in a constant", "", {"src/app.module.ts": module(
                    "AppModule", "imports: [routing]", about_import + "const routing = RouterModule.forRoot(%s)\n" % both)}),
                ("a feature module beside the root table", "", {
                    "src/app.module.ts": module("AppModule", "imports: [AboutModule, RouterModule.forRoot([%s])]" % home,
                                                "import { AboutModule } from './about.module'\n"),
                    "src/about.module.ts": module("AboutModule", "imports: [RouterModule.forChild([%s])]" % about, about_import)}),
                ("a feature module of a bootstrapped one", "provideRouter([%s])" % home, {
                    "src/app.module.ts": module("AppModule", "imports: [AboutModule], bootstrap: [App]",
                                                "import { AboutModule } from './about.module'\n"),
                    "src/about.module.ts": module("AboutModule", "imports: [RouterModule.forChild([%s])]" % about, about_import)}),
                ("importProvidersFrom", "import { importProvidersFrom } from '@angular/core'\n"
                 "import { AboutModule } from './about.module'\nprovideRouter([%s])\nimportProvidersFrom([AboutModule])" % home, {
                     "src/about.module.ts": module("AboutModule", "imports: [RouterModule.forChild([%s])]" % about, about_import)})):
            with self.subTest(name):
                self.assertEqual(self.pages(app(about_import + text, "Home", "About", **more)), two)

    def test_the_ways_a_loader_names_its_page(self):
        for loader in ("() => import('./Home')", "() => import('./Home').then((m) => m.Home)",
                       "() => import('./Home').then(({ Home }) => Home)", "async () => (await import('./Home')).Home",
                       "async () => { const m = await import('./Home'); return m.Home }", "() => Home", "load",
                       "() => import('./all').then((m) => m.Home)"):
            with self.subTest(loader):
                self.assertEqual(self.pages(app(
                    "import { Home } from './Home'\nconst load = () => import('./Home')\n"
                    + table("{ path: '', loadComponent: %s }" % loader), "Home", **{
                        # the first of the barrel's files holds a type and exports nothing a script can use
                        "src/all.ts": "export * from './types'\nexport * from './Home'\n",
                        "src/types.ts": "export interface Shop { name: string }\n"})), {"/": ["Home"]})

    def test_the_ways_a_route_loads_the_ones_below_it(self):
        routes = "export const routes: Routes = [%s, %s]\nexport default routes\n" % (lazy("", "Home"), lazy(":id", "Item"))
        file = {"src/shop.routes.ts": IMPORTS + routes}
        modules = {"src/shop.module.ts": module("ShopModule", "imports: [UiModule, ShopRouting]",
                                                "import { ShopRouting } from './shop-routing.module'\n"),
                   "src/shop-routing.module.ts": module("ShopRouting", "imports: [RouterModule.forChild(routes)]", routes)}
        for loader in ("() => import('./shop.routes')", "() => import('./shop.routes').then((m) => m.routes)",
                       "() => import('./shop.module').then((m) => m.ShopModule)", "() => ShopModule", "() => routes"):
            with self.subTest(loader):
                self.assertEqual(self.pages(app(
                    "import { ShopModule } from './shop.module'\nimport { routes } from './shop.routes'\n"
                    "provideRouter([{ path: 'shop/:town', loadChildren: %s }])" % loader, "Home", "Item",
                    **(modules if "odule" in loader else file))), {
                        "/shop/:town": ["Home"], "/shop/:town/:id": ["Item"]})

    def test_a_group_and_a_layout_without_a_path_have_no_address_and_a_parent_with_one_has(self):
        self.assertEqual(self.pages(app(table("""
            { path: '', loadComponent: () => import('./Shell'), children: [
              { path: '', canActivate: [guard], children: [%s] },
              { path: 'team', loadComponent: () => import('./Team'), children: [%s] },
              { path: 'help', loadComponent: () => import('./Help'), children: [{ path: '', redirectTo: 'faq' }, %s] },
              { path: 'empty', children: [], canActivate: [redirects] },
              { path: 'plain', loadComponent: () => import('./Plain'), children: [] }] },
            { path: '**', loadComponent: () => import('./Lost') }"""
            % (lazy("", "Home"), lazy(":id", "Member"), lazy("faq", "Faq"))),
            "Shell", "Home", "Team", "Member", "Help", "Faq", "Plain", "Lost")), {
                "/": ["Home"], "/team": ["Team"], "/team/:id": ["Member"], "/help/faq": ["Faq"], "/plain": ["Plain"],
                "/**": ["Lost"]})

    def test_the_component_that_only_shows_the_children_is_no_page(self):
        self.assertEqual(self.pages(app("import { RouterOutlet } from '@angular/router'\n" + table(
            "{ path: 'admin', component: RouterOutlet, children: [%s] }" % lazy("users", "Users")), "Users")),
            {"/admin/users": ["Users"]})

    def test_pages_at_one_address_are_one_surface(self):
        for records in ("%s, %s" % (lazy("", "A", "canMatch: [beta]"), lazy("", "B")),
                        "{ path: '', loadComponent: () => inject(Flags).beta ? import('./A') : import('./B') }"):
            with self.subTest(records):
                self.assertEqual(self.pages(app(table(records), "A", "B")), {"/": ["A", "B"]})

    def test_a_named_outlet_is_a_view_of_the_page_it_stands_beside(self):
        beside = lazy("", "Side", "outlet: 'side'")
        self.assertEqual(self.pages(app(table("{ path: 'login', children: [%s, %s] }" % (lazy("", "Login"), beside)),
                                        "Login", "Side")), {"/login": ["Login", "Side"]})
        # around several it is shared, and does not make them one
        units = self.units(app(table("%s, %s, %s" % (beside, lazy("", "Home"), lazy("help", "Help"))), "Home", "Help", "Side"))
        self.assertEqual(units, {"/": ["src/Home.ts"], "/help": ["src/Help.ts"], "shared": ["src/Side.ts", ROUTES]})
        # one with a path of its own has the address Angular writes for it
        self.assertEqual(self.pages(app(table("%s, %s" % (lazy("", "Home"), lazy("compose", "Side", "outlet: 'popup'"))),
                                        "Home", "Side")), {"/": ["Home"], "/(popup:compose)": ["Side"]})

    def test_each_route_that_cannot_be_read_is_listed_with_its_reason_and_costs_that_route_only(self):
        project = app("""import { FarModule } from '@far/module'
import { Near } from '@far/near'
import { base } from './base'
export const routes: Routes = [
  { path: '', loadComponent: () => import('./Home') },
  { path: base + '/a', loadComponent: () => import('./A'), children: [
    { path: '', loadComponent: () => import('./B') },
    { path: 'c', loadComponent: () => import('./B') }] },
  { matcher: byLanguage, loadComponent: () => import('./A') },
  { path: 'gone', loadComponent: () => import('./Gone') },
  { path: 'near', component: Near },
  { path: 'any', loadComponent: () => import(`./${name}`) },
  { path: 'class', loadComponent: () => import('./plain') },
  { path: 'far', loadChildren: () => FarModule },
  { path: 'token', loadChildren: () => inject(LAZY)() },
  ...swap({ path: 'x', on: A, off: B }),
]
provideRouter(routes)
""", "Home", "A", "B", **{"src/plain.ts": "export default class Plain {}\n", "src/base.ts": "export const base = location.host\n"})
        self.assertEqual([(line, route, reason) for route, _, line, reason in self.unread(project)], [
            (7, "base + '/a'", "dynamic path"), (9, "c", "dynamic path"), (10, "byLanguage", "dynamic path"),
            (11, "/gone", "page not found"), (12, "/near", "page not found"), (13, "/any", "dynamic page"),
            (14, "/class", "dynamic page"), (15, "/far", "handler not found"), (16, "/token", "handler not found"),
            (17, "swap({ path: 'x', on: A, off: B })", "dynamic path")])
        self.assertEqual(self.units(project), {
            "/": ["src/Home.ts"], "shared": ["src/A.ts", "src/B.ts", ROUTES, "src/base.ts", "src/plain.ts"]})
        self.assertEqual(self.printed(project), "1 surfaces, 1 shared unit, 6 frontend files (angular); 10 unread routes")

    def test_a_route_made_by_a_function_is_listed_where_it_is_called(self):
        project = app("const page = (path, component) => ({ path, component })\nexport const routes: Routes = [\n%s,\npage(a, Home),\npage(b, Home)]\n"
                      "provideRouter(routes)" % lazy("", "Home"), "Home")
        self.assertEqual(self.unread(project), [("page(a, Home)", ROUTES, 5, "dynamic path"), ("page(b, Home)", ROUTES, 6, "dynamic path")])

    def test_a_route_with_a_page_and_one_that_cannot_be_read_is_both(self):
        data = self.inventory(app(table("{ path: 'x', loadComponent: () => beta ? import('./Home') : import('./Gone') }"), "Home"))
        self.assertEqual([(u["unit"], u["entries"]) for u in data["units"]][0], ("/x", ["src/Home.ts"]))
        self.assertEqual([(r["route"], r["reason"]) for r in data["unread_routes"]], [("/x", "page not found")])

    def test_a_table_that_nothing_read_mounts_is_unread(self):
        # its prefix is in a place no static read finds, so a name would be a guess
        loose = IMPORTS + "export const admin: Routes = [%s, %s]\n" % (lazy("", "Users"), lazy("roles", "Roles"))
        for name, text in (("typed", loose), ("forChild", module("Admin", "imports: [RouterModule.forChild([%s, %s])]" % (
                lazy("", "Users"), lazy("roles", "Roles"))))):
            with self.subTest(name):
                project = app(table(lazy("", "Home")), "Home", "Users", "Roles", **{"src/admin.ts": text})
                self.assertEqual([(r[0], r[1], r[3]) for r in self.unread(project)], [
                    (lazy("", "Users"), "src/admin.ts", "dynamic path"), ("roles", "src/admin.ts", "dynamic path")])

    def test_a_project_where_no_route_can_be_read_falls_back_to_directories_and_says_so(self):
        project = app(table("{ path: BASE, loadComponent: () => import('./Home') }, { path: 'x', component: load('X') }"), "Home")
        data = self.inventory(project)
        self.assertEqual((data["framework"], data["fallback"], [u["kind"] for u in data["units"]]),
                         ("angular", "directories", ["directory"]))
        self.assertEqual(self.printed(project), "1 surfaces, 0 shared units, 2 frontend files (directories); "
                                                "angular: 2 declared routes not read")
        self.assertEqual(self.printed(app("", "Home")), "1 surfaces, 0 shared units, 2 frontend files (directories)")

    def test_an_app_of_a_monorepo_is_known_by_what_its_files_import(self):
        for package in ({}, {"package.json": '{"name": "@shop/web"}'}):
            with self.subTest(package):
                files = app(table(lazy("", "Home")), "Home")
                del files["package.json"]
                self.assertEqual(self.pages({**files, **package}), {"/": ["Home"]})

    def test_a_table_of_a_test_is_no_route_table(self):
        fake = IMPORTS + "RouterModule.forRoot([%s])\nconst more: Routes = [{ path: X, component: Y }]\n" % lazy("fake", "../Fake")
        self.assertEqual(self.pages(app(table(lazy("", "Home")), "Home", "Fake", **{
            "src/Home.spec.ts": fake, "src/testing/routes.ts": fake, "e2e/app.ts": fake})), {"/": ["Home"]})

    # --- what a component reaches ---

    def used(self, template, *selectors, **more):
        """The parts P0, P1, … with these selectors that a page of this template uses, out of an app where every part
        is declared by the page's module, and a second page uses none."""
        names = ["P%d" % i for i in range(len(selectors))]
        files = {"src/%s.ts" % n: component(n, "standalone: false, selector: %r" % s) for n, s in zip(names, selectors)}
        units = self.units(app(table(lazy("", "Home") + "," + lazy("other", "Other")), "Other", **{
            "src/Home.ts": component("Home", "standalone: false, templateUrl: 'Home.html'") + "export default Home\n",
            "src/Home.html": template,
            "src/shop.module.ts": module("Shop", "declarations: [Home, %s]" % ", ".join(names), "import { Home } from './Home'\n"
                                         + "".join("import { %s } from './%s'\n" % (n, n) for n in names)), **files, **more}))
        return [n for n in names if "src/%s.ts" % n in units["/"]]

    def test_a_template_uses_the_components_its_elements_answer_to(self):
        for template, selectors, used in (
                ("<app-card></app-card>", ["app-card", "app-cards", "card"], ["P0"]),
                ("@if (open) { <app-a /> } @else { <app-b/> } @for (x of xs; track x) { @defer { <app-c>…</app-c> } }",
                 ["app-a", "app-b", "app-c"], ["P0", "P1", "P2"]),
                ("<!-- <app-a></app-a> --><p title='<app-b>'>{{ a < b }}</p>", ["app-a", "app-b"], []),
                ("<div appDrop></div><tr [appRow]='row' class=\"wide\"></tr><i *appIf=\"a; else b\"></i><b (appTap)=\"x()\"></b>",
                 ["[appDrop]", "tr[appRow]", "td[appRow]", "[appIf]", "[appTap]", "[wide]"], ["P0", "P1", "P3", "P4"]),
                ("<button type=\"reset\" class=\"big menu-item\">Undo</button>",
                 ['[type="reset"]', "[type=submit]", ".menu-item", "a.menu-item", "button.big[type]"], ["P0", "P2", "P4"]),
                ("<input type=\"text\" plain>", ["input:not([plain])", "input:not([type=checkbox])", "textarea, input[plain]"],
                 ["P1", "P2"]),
                ("<app-Card></app-Card>", ["app-card"], [])):
            with self.subTest(template):
                self.assertEqual(self.used(template, *selectors), used)

    def test_two_components_with_one_selector_are_told_apart_by_what_the_page_can_see(self):
        def shop(name):
            return {"src/%s/list.ts" % name: component("List", "standalone: false, template: '<app-row />'"),
                    "src/%s/row.ts" % name: component("Row", "standalone: false, selector: 'app-row'"),
                    "src/%s/shop.module.ts" % name: module(
                        "ShopModule", "declarations: [List, Row], imports: [RouterModule.forChild([{ path: '', component: List }])]",
                        "import { List } from './list'\nimport { Row } from './row'\n")}
        units = self.units(app(table(", ".join(
            "{ path: '%s', loadChildren: () => import('./%s/shop.module').then((m) => m.ShopModule) }" % (n, n) for n in "ab")),
            **shop("a"), **shop("b")))
        self.assertEqual((units["/a"], units["/b"]), (["src/a/list.ts", "src/a/row.ts"], ["src/b/list.ts", "src/b/row.ts"]))

    def test_the_stand_in_of_a_test_does_not_take_a_components_place(self):
        part = component("Part", "selector: 'app-part'")
        for name in ("src/testing/part.ts", "src/part.spec.ts", "e2e/part.ts"):
            with self.subTest(name):
                self.assertEqual(self.units(app(table(lazy("", "Home")), **{
                    "src/Home.ts": component("Home", "template: '<app-part />'") + "export default Home\n", "src/part.ts": part, name: part})),
                    {"/": ["src/Home.ts", "src/part.ts"], "shared": sorted([ROUTES, name])})

    def test_a_page_reaches_the_components_of_a_module_that_it_uses_and_no_others(self):
        def page(name, template, imports, more=""):
            return component(name, "imports: %s, template: `%s`" % (imports, template),
                             "import { SharedModule } from './shared.module'\n" + more) + "export default %s\n" % name
        units = self.units(app(table(", ".join(lazy(n.lower(), n) for n in ("A", "B", "C"))), **{
            "src/A.ts": page("A", "<app-chart /><app-badge />", "[SharedModule]"),
            "src/B.ts": page("B", "<app-badge></app-badge>", "[...COMMON]", "const COMMON = [SharedModule.forRoot()] as const\n"),
            "src/C.ts": page("C", "<app-only-one></app-only-one><app-twice />", "[]"),
            "src/shared.module.ts": module("SharedModule", "declarations: [Chart, Badge, Unused], exports: [UiModule, Chart]",
                                           "import { Chart, Badge, Unused, UiModule } from './parts'\n"),
            "src/parts/index.ts": "export * from './chart'\nexport * from './badge'\nexport * from './unused'\nexport * from './ui'\n",
            "src/parts/ui.ts": module("UiModule", "exports: [Badge]", "import { Badge } from './badge'\n"),
            **{"src/parts/%s.ts" % n.lower(): component(n, "standalone: false, selector: 'app-%s'" % n.lower())
               for n in ("Chart", "Badge", "Unused")},
            # no module that can be read declares it: the only one with the tag, or none when two have it
            "src/one.ts": component("One", "selector: 'app-only-one'"),
            "src/two.ts": component("Two", "selector: 'app-twice'"), "src/three.ts": component("Three", "selector: 'app-twice'")}))
        self.assertEqual({n: units[n] for n in ("/a", "/b", "/c")}, {
            "/a": ["src/A.ts", "src/parts/chart.ts"], "/b": ["src/B.ts"], "/c": ["src/C.ts", "src/one.ts"]})
        self.assertIn("src/parts/badge.ts", units["shared"])

    def test_the_template_and_the_styles_of_a_component_are_found_from_its_file(self):
        def page(name, options):
            return component(name, options) + "export default %s\n" % name
        units = self.units(app(table(", ".join(lazy(n.lower(), "pages/" + n) for n in ("A", "B", "C"))), **{
            "src/pages/A.ts": page("A", "templateUrl: 'a.html', styleUrl: './a.css'"),
            "src/pages/B.ts": page("B", "templateUrl: '../both.html', styleUrls: ['b.scss', '../theme/b.less']"),
            "src/pages/C.ts": page("C", "templateUrl: '../both.html', styleUrls: SHEETS") + "const SHEETS = ['c.css']\n",
            "src/pages/a.html": "<p></p>", "src/pages/a.css": "", "src/both.html": "<p></p>", "src/pages/b.scss": "",
            "src/theme/b.less": "", "src/pages/c.css": ""}))
        self.assertEqual({n: units[n] for n in ("/a", "/b", "/c")}, {
            "/a": ["src/pages/A.ts", "src/pages/a.css", "src/pages/a.html"],
            "/b": ["src/pages/B.ts", "src/pages/b.scss", "src/theme/b.less"], "/c": ["src/pages/C.ts", "src/pages/c.css"]})
        self.assertIn("src/both.html", units["shared"])

    def test_an_address_out_of_the_project_leads_nowhere(self):
        outside = self.folder({"secret.html": "<app-part />"})
        for url in ("../../../../secret.html", outside.replace("\\", "/") + "/secret.html", "//host/share/secret.html",
                    r"\\\\host\\share\\secret.html", "/etc/passwd", "https://example.com/a.html", ""):
            with self.subTest(url):
                units = self.units(app(table(lazy("", "Home")), **{
                    "src/Home.ts": component("Home", "templateUrl: '%s', styleUrl: '%s'" % (url, url)) + "export default Home\n",
                    "src/part.ts": component("Part", "selector: 'app-part'")}))
                self.assertEqual(units, {"/": ["src/Home.ts"], "shared": [ROUTES, "src/part.ts"]})

    def test_a_table_without_end_costs_its_own_routes_and_not_those_after_it(self):
        doubled = "".join("const f%d = () => [{ path: 'a', children: f%d() }, { path: 'b', children: f%d() }]\n" % (i, i + 1, i + 1)
                          for i in range(20)) + "const f20 = () => [%s]\n" % lazy("", "Home")
        long = "const s0 = ''\n" + "".join("const s%d = s%d + s%d\n" % (i + 1, i, i) for i in range(20))
        late, real = lazy("late", "Late"), lazy("real", "Real")
        for name, text, loop in (("routes", doubled, "{ path: 'loop', children: [...f0(), %s] }" % late),
                                 ("steps", long, "{ path: 'loop', children: [{ path: s20, loadComponent: () => import('./Home') }, %s] }" % late)):
            with self.subTest(name):
                data = self.inventory(app(text + table(loop + ", " + real), "Home", "Late", "Real"))
                self.assertIn(("/real", ["src/Real.ts"]), [(u["unit"], u["files"]) for u in data["units"]])
                self.assertIn((late, "dynamic path"), [(r["route"], r["reason"]) for r in data["unread_routes"]])

    def test_a_call_that_leads_nowhere_ends(self):
        for name, functions in CALLS.items():
            with self.subTest(name):
                data = self.inventory(app(functions + "\n" + table(lazy("", "Home") + """, f(), ...f(), { path: 'a', component: f() },
                    { path: 'b', loadComponent: f(f()) }, { path: f(), component: Gone }, { path: 'c', loadChildren: f() },
                    { path: 'd', component: f(), children: [f()] }"""), "Home"))
                self.assertEqual((data["units"][0]["unit"], bool(data["unread_routes"])), ("/", True))

    def test_what_leads_back_to_itself_or_never_closes_ends(self):
        self.assertEqual([r[0] for r in self.unread(app(
            "const routes: Routes = [{ path: 'x', children: routes }]\nprovideRouter(routes)"))],
            ["{ path: 'x', children: routes }"])
        loop = {"src/a.module.ts": module("A", "imports: [B, LIST], exports: [B], declarations: [Home]",
                                          "import { B } from './b.module'\nimport { Home } from './Home'\nconst LIST = [LIST, A]\n"),
                "src/b.module.ts": module("B", "imports: [A, RouterModule.forRoot([%s])], exports: [A]" % lazy("", "Home"),
                                          "import { A } from './a.module'\n")}
        self.assertEqual(self.pages(app("", "Home", **loop)), {"/": ["Home"]})
        chain = "".join("@NgModule({ imports: [M%d], exports: [M%d] })\nexport class M%d {}\n" % (i + 1, i + 1, i) for i in range(1500))
        self.pages(app(table(lazy("", "Home")), "Home", **{"src/chain.ts": "import { NgModule } from '@angular/core'\n" + chain}))
        start = time.time()
        for template in ("<a b='" * 40000, "<a " * 80000, "<a b=<a " * 40000, "<!--" * 80000, "<a" + " " * 300000):
            self.inventory(app(table(lazy("", "Home")), **{
                "src/Home.ts": component("Home", "templateUrl: 'Home.html'") + "export default Home\n", "src/Home.html": template}))
        for selector in (":not(" * 40000, "[a=" + " " * 300000, "[" * 80000, "a, " * 40000):
            self.inventory(app(table(lazy("", "Home")), "Home", **{"src/P.ts": component("P", "selector: '%s'" % selector)}))
        self.assertLess(time.time() - start, 25)


if __name__ == "__main__":
    unittest.main()
