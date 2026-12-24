"""Laravel's Inertia routes lead to the page component: the whole inventory of a fixture app, then where the pages lie
in Vue, React and Svelte projects, and the names that lead to no file. Run: python -m unittest discover -s tests"""
import os
import shutil
import unittest

from surfaces_project import ROOT, SurfacesProject, outside

APP = os.path.join(ROOT, "tests", "fixtures", "design", "platforms", "laravel-inertia")
JS = "resources/js/"
COMPOSER = '{"require": {"laravel/framework": "^12.0"}, "autoload": {"psr-4": {"App\\\\": "app/"}}}'
USES = r"""<?php
use App\Http\Controllers\PageController;
use Illuminate\Support\Facades\Route;
use Inertia\Inertia;
"""


def app(routes, client, *pages, **more):
    """A Laravel project with these routes in routes/web.php, a client that calls createInertiaApp with these options in
    resources/js/app.js, and a component for each of pages, relative to resources/js."""
    client = "import { createInertiaApp } from '@inertiajs/vue3'\ncreateInertiaApp({ %s })\n" % client
    return {"composer.json": COMPOSER, "routes/web.php": USES + routes, JS + "app.js": client,
            **{JS + page: "<h1>Page</h1>\n" for page in pages}, **more}


class InertiaRoutes(SurfacesProject):
    maxDiff = None

    def test_an_inertia_app_has_one_surface_for_each_page_its_routes_render(self):
        # `/support` shows the help page. The redirect, what only writes and the route in a comment are no page. The
        # shell, the entry and what the entry imports are around every page; the entry's glob is no reach path
        data = self.inventory(APP)
        self.assertEqual((data["framework"], data["fallback"]), ("laravel", None))
        pages = {
            "/": (["/"], ["Pages/Welcome.vue"]),
            "/account": (["/account"], ["Pages/Account/Profile.vue"]),
            "/help": (["/help", "/support"], ["Pages/Help.vue", "Layouts/HelpLayout.vue"]),
            "/orders": (["/orders"], ["Pages/Orders/Index.vue", "Components/OrderRow.vue"]),
            "/orders/{order}": (["/orders/{order}"], ["Pages/Orders/Show.vue", "Pages/Orders/Partials/OrderLines.vue"])}
        unreached = [JS + "Pages/Archive.vue", JS + "Pages/Figures/Sales.vue", "resources/views/receipt.blade.php"]
        reached = ["resources/css/app.css", JS + "Components/NavBar.vue", JS + "Components/StatusBadge.vue",
                   JS + "Components/Toast.vue", JS + "Layouts/AppLayout.vue", JS + "app.js",
                   "resources/views/shell.blade.php"]
        expected = [{"unit": unit, "kind": "route", "routes": routes, "entries": [JS + files[0]],
                     "files": sorted(JS + f for f in files)} for unit, (routes, files) in pages.items()]
        expected.append({"unit": "shared", "kind": "shared", "entries": [], "files": sorted(reached + unreached),
                         "unreached": unreached})
        self.assertEqual(data["units"], expected)
        self.assertEqual(data["unread_routes"], [
            {"route": "/figures/{name}", "file": "routes/web.php", "line": 25, "reason": "dynamic page"}])

    def pages(self, project):
        """{surface: its pages}, and nothing unread."""
        data = self.inventory(project)
        self.assertEqual((data["fallback"], data["unread_routes"]), (None, []))
        return {u["unit"]: u["entries"] for u in data["units"] if u["kind"] == "route"}

    def test_the_client_says_where_the_pages_are(self):
        for name, client, page in (
                ("the default in Vue", "", "Pages/Shop/Home.vue"),
                ("the default in React", "", "pages/Shop/Home.tsx"),
                ("the default in Svelte", "", "pages/Shop/Home.svelte"),
                ("a glob in React", "resolve: (name) => {\n  const pages = import.meta.glob('./Pages/**/*.jsx', { eager: true })\n"
                 "  return pages[`./Pages/${name}.jsx`] }", "Pages/Shop/Home.jsx"),
                ("a glob in Svelte", "resolve: name => import.meta.glob('./views/**/*.svelte')['./views/' + name + '.svelte']()",
                 "views/Shop/Home.svelte"),
                ("a glob alone", "resolve: name => find(name, import.meta.glob('./views/**/*.{tsx,jsx}'))",
                 "views/Shop/Home.jsx"),
                ("a glob from the root", "resolve: name => find(name, import.meta.glob('/resources/js/views/**/*.vue'))",
                 "views/Shop/Home.vue"),
                ("an import", "resolve: async (name) => (await import(`./views/${name}.vue`)).default", "views/Shop/Home.vue"),
                ("a require without the ending", "resolve: name => require(`./views/${name}`)", "views/Shop/Home.vue"),
                ("a folder per page", "resolve: name => import(`./views/${name}/Index.vue`)", "views/Shop/Home/Index.vue"),
                ("a folder", "pages: './views'", "views/Shop/Home.vue"),
                ("a folder and an ending", "pages: { path: './views/', extension: ['.page.tsx', '.page.jsx'] }",
                 "views/Shop/Home.page.jsx")):
            with self.subTest(name):
                self.assertEqual(self.pages(app("Route::inertia('/', 'Shop/Home');", client, page)), {"/": [JS + page]})

    def test_the_resolver_may_be_in_a_file_of_its_own(self):
        for name, client, page, text in (
                ("given", "resolve }); import { resolve } from './lib/resolve'; ({", "views/Home.vue",
                 "export const resolve = (name) => import(`../views/${name}.vue`)"),
                ("beside a path that is no page's", "resolve: undefined }); fetch(`/orders/${id}`); ({",
                 "Pages/Home.vue", ""),
                ("called", "resolve: (name) => find(name) }); import { find } from './lib/resolve'; ({", "views/Home.vue",
                 "const pages = import.meta.glob('../views/**/*.vue')\nexport function find(name) { return pages[name] }")):
            with self.subTest(name):
                project = app("Route::inertia('/', 'Home');", client, page, **{JS + "lib/resolve.js": text})
                self.assertEqual(self.pages(project), {"/": [JS + page]})

    def test_a_client_that_names_its_pages_one_by_one_does_not_join_them(self):
        pages = "import Home from './Pages/Home.vue'\nconst pages = { Home, Orders: () => import('./Pages/Orders.vue') }\n"
        project = app("Route::inertia('/', 'Home'); Route::inertia('/orders', 'Orders');", "", "Pages/Orders.vue", "Row.vue", **{
            JS + "app.js": pages + "import { createInertiaApp } from '@inertiajs/vue3'\nimport './theme.css'\n"
                                   "createInertiaApp({ resolve: (name) => pages[name] })\n",
            JS + "Pages/Home.vue": "<script setup>\nimport Row from '../Row.vue'\n</script>\n<template><Row /></template>\n",
            JS + "theme.css": "h1 { margin: 0; }\n", "resources/views/app.blade.php": "<body>@inertia</body>\n"})
        units = self.inventory(project)["units"]
        self.assertEqual({u["unit"]: u["files"] for u in units}, {
            "/": [JS + "Pages/Home.vue", JS + "Row.vue"], "/orders": [JS + "Pages/Orders.vue"],
            "shared": [JS + "app.js", JS + "theme.css", "resources/views/app.blade.php"]})
        self.assertEqual(units[-1]["unreached"], [])

    def test_the_entries_of_the_root_template_do_not_join_the_pages(self):
        # Laravel's own kit gives @vite the page of the request, to load it sooner. The entry and what the template
        # includes are around every page; one page named in full is still not a part of the others
        for name, entry in (("the page of the request", "\"resources/js/Pages/{$page['component']}.vue\""),
                            ("a page by its name", "'resources/js/Pages/Home.vue'")):
            with self.subTest(name):
                units = self.inventory(app(
                    "Route::inertia('/', 'Home'); Route::inertia('/orders', 'Orders');",
                    "resolve: (name) => import(`./Pages/${name}.vue`)", "Pages/Orders.vue", "Hero.vue", "Row.vue", **{
                        JS + "Pages/Home.vue": "<script setup>\nimport Hero from '../Hero.vue'\n</script>\n<template><Hero /></template>\n",
                        "resources/css/app.css": "h1 { margin: 0; }\n",
                        "resources/views/app.blade.php": "@vite(['resources/css/app.css', 'resources/js/app.js', %s])\n"
                                                         "@include('head')\n@inertia\n" % entry,
                        "resources/views/head.blade.php": "<meta charset=\"utf-8\">\n"}))["units"]
                self.assertEqual({u["unit"]: u["files"] for u in units}, {
                    "/": [JS + "Hero.vue", JS + "Pages/Home.vue"], "/orders": [JS + "Pages/Orders.vue"],
                    "shared": ["resources/css/app.css", JS + "Row.vue", JS + "app.js", "resources/views/app.blade.php",
                               "resources/views/head.blade.php"]})
                self.assertEqual(units[-1]["unreached"], [JS + "Row.vue"])

    def test_a_page_of_inertia_beside_the_views_of_its_handler(self):
        # the first answer is a part of the root template, sent alone; the class of a component that renders a page
        # does not lead to it
        project = app("Route::get('/', fn () => request('part') ? view('menu') : Inertia::render('Home'));\n"
                      "Route::view('/old', 'old');", "", "Pages/Home.vue", **{
                          "resources/views/app.blade.php": "@include('menu')\n@inertia\n",
                          "resources/views/menu.blade.php": "<nav>Menu</nav>\n",
                          "resources/views/old.blade.php": "<x-card />\n",
                          "app/View/Components/Card.php": "<?php\nnamespace App\\View\\Components;\nuse Inertia\\Inertia;\n"
                          "class Card extends \\Illuminate\\View\\Component { function render() { return Inertia::render('Home'); } }\n"})
        self.assertEqual(self.units(project), {
            "/": [JS + "Pages/Home.vue", JS + "app.js", "resources/views/app.blade.php", "resources/views/menu.blade.php"],
            "/old": ["app/View/Components/Card.php", "resources/views/old.blade.php"]})

    def test_a_handler_names_its_page_in_each_form_of_inertia(self):
        enum = "<?php\nnamespace App;\nenum Page: string { case Home = 'Home'; }\n"
        for name, body, shown in (
                ("the helper", "return inertia('Home', ['a' => 1]);", True),
                ("the factory", "return inertia()->render('Home');", True),
                ("the container", "return app(\\Inertia\\ResponseFactory::class)->render('Home');", True),
                ("a named argument", "return Inertia::render(props: [], component: 'Home');", True),
                ("an enum", "return Inertia::render(\\App\\Page::Home);", True),
                ("after a message", "return Inertia::flash('a', 'b')->render('Home');", True),
                ("in a variable", "$page = Inertia::render('Home'); $page->with('a', 1); return $page;", True),
                ("a condition", "return $ok ? Inertia::render('Home') : redirect('/');", True),
                ("in what cannot be followed", "return $this->wrap(Inertia::render('Home'));", True),
                ("a redirect", "return Inertia::location('/b');", False),
                ("a redirect by the helper", "return inertia_location('/b');", False),
                ("back", "return Inertia::flash('a', 'b')->back();", False)):
            with self.subTest(name):
                project = app("Route::inertia('/', 'Main'); Route::get('a', function () { %s });" % body, "",
                              "Pages/Home.vue", "Pages/Main.vue", **{"app/Page.php": enum})
                self.assertEqual(self.pages(project), {"/": [JS + "Pages/Main.vue"],
                                                       **({"/a": [JS + "Pages/Home.vue"]} if shown else {})})

    def test_each_page_that_cannot_be_found_is_listed_with_its_reason(self):
        routes = """Route::inertia('/', 'Home');
Route::inertia('gone', 'Gone');
Route::inertia('case', 'home');
Route::inertia('out', '../../../outside/Page');
Route::get('any/{page}', fn ($page) => Inertia::render($page));
Route::inertia('set', config('a.b'));
Route::inertia(config('a.c'), 'Home');"""
        data = self.inventory(app(routes, "", "Pages/Home.vue"))
        self.assertEqual([(r["route"], r["line"], r["reason"]) for r in data["unread_routes"]], [
            ("/gone", 6, "page not found"), ("/case", 7, "page not found"), ("/out", 8, "page not found"),
            ("/any/{page}", 9, "dynamic page"), ("/set", 10, "dynamic page"), ("config('a.c')", 11, "dynamic path")])
        self.assertEqual([u["unit"] for u in data["units"]], ["/"])

    def test_a_name_that_two_apps_give_a_page_or_that_a_client_changes_is_a_dynamic_page(self):
        admin = {JS + "admin/app.js": "import { createInertiaApp } from '@inertiajs/vue3'\ncreateInertiaApp()\n",
                 JS + "admin/Pages/Home.vue": "<h1>Admin</h1>\n", JS + "admin/Pages/Users.vue": "<h1>Users</h1>\n"}
        data = self.inventory(app("Route::inertia('/', 'Home'); Route::inertia('/users', 'Users');", "", "Pages/Home.vue", **admin))
        self.assertEqual([(u["unit"], u["entries"]) for u in data["units"] if u["kind"] == "route"],
                         [("/users", [JS + "admin/Pages/Users.vue"])])
        self.assertEqual([(r["route"], r["reason"]) for r in data["unread_routes"]], [("/", "dynamic page")])
        changed = app("Route::inertia('/', 'Home');", "pages: { path: './Pages', transform: (name) => name + '/Index' }",
                      "Pages/Home.vue", "Pages/Home/Index.vue")
        self.assertEqual(self.unread(changed), [("/", "routes/web.php", 5, "dynamic page")])

    def test_no_name_or_folder_of_a_page_leads_out_of_the_project(self):
        folder = self.folder({"outside/Page.vue": "<h1>Out</h1>\n", "outside/app.blade.php": "<h1>Out</h1>\n"})
        project = os.path.join(folder, "project")
        for form in outside(folder):
            with self.subTest(form):
                at = form.replace("\\", "\\\\")
                files = app("Route::inertia('/', 'Home'); Route::inertia('name', '%s/Page'); Route::inertia('page', 'Page');" % at,
                            "resolve: (name) => import(`./Pages/${name}.vue`) ?? import(`%s/${name}.vue`)" % at, "Pages/Home.vue", **{
                                "app/Http/Middleware/HandleInertiaRequests.php": "<?php\nnamespace App\\Http\\Middleware;\n"
                                "class HandleInertiaRequests { protected $rootView = '%s/app'; }\n" % at})
                shutil.copytree(self.folder(files), project)
                self.addCleanup(shutil.rmtree, project, ignore_errors=True)
                data, asked = self.inventory(project), self.asked_outside(project)
                shutil.rmtree(project)
                self.assertEqual(asked, [])
                self.assertEqual([(u["unit"], u["entries"]) for u in data["units"]], [("/", [JS + "Pages/Home.vue"])])
                self.assertEqual([(r["route"], r["reason"]) for r in data["unread_routes"]],
                                 [("/name", "page not found"), ("/page", "page not found")])

    def test_a_client_made_to_take_forever_ends(self):
        # the helper stops after a minute
        many = 4000
        routes = "Route::inertia('/', 'Home');\n" + "".join("Route::inertia('p%d', 'P%d');\n" % (i, i) for i in range(many))
        for name, client in (
                ("folders", "resolve: (name) => [%s]" % ", ".join("`./f%d/${name}`" % i for i in range(many))),
                ("endings", "resolve: (name) => find(import.meta.glob('./f/*.%s{%s}'))" % ("a" * many, "b," * many * 5)),
                ("a long folder", "pages: './%s'" % ("a" * many * 100)),
                ("calls", "resolve: find })\n" + "createInertiaApp({ resolve: find })\n" * many + "({"),
                ("nested", "resolve: (name) => %s`./Pages/${name}`%s" % ("(`a` + " * many, ")" * many))):
            with self.subTest(name):
                data = self.inventory(app(routes, client, "Pages/Home.vue"))
                self.assertEqual(len(data["unread_routes"]), many + (name in ("folders", "a long folder")))


if __name__ == "__main__":
    unittest.main()
