"""Laravel's route files lead to Blade templates: the whole inventory of a fixture app, then the forms a route, a group
and a handler take, and what becomes of the routes that cannot be read. Run: python -m unittest discover -s tests"""
import json
import os
import shutil
import unittest

from surfaces_project import ROOT, SurfacesProject, link, outside

APP = os.path.join(ROOT, "tests", "fixtures", "design", "platforms", "laravel-routes")
VIEWS = "resources/views/"
COMPOSER = '{"require": {"laravel/framework": "^12.0"}, "autoload": {"psr-4": {"App\\\\": "app/"}}}'
CONTROLLER = "app/Http/Controllers/PageController.php"
USES = r"""<?php
use App\Http\Controllers\PageController;
use App\Http\Controllers\PhotoController;
use Illuminate\Support\Facades\Route;
"""


def app(routes, *views, **more):
    """A Laravel project with these routes in routes/web.php and a template for each of views."""
    return {"composer.json": COMPOSER, "routes/web.php": USES + routes,
            **{VIEWS + view + ".blade.php": "<h1>%s</h1>\n" % view for view in views}, **more}


def controller(methods, name="PageController"):
    return "<?php\nnamespace App\\Http\\Controllers;\nclass %s {\n%s\n}\n" % (name, methods)


class LaravelRoutes(SurfacesProject):
    maxDiff = None

    def pages(self, project):
        """{surface: its views}, and nothing unread."""
        data = self.inventory(project)
        self.assertEqual((data["framework"], data["fallback"], data["unread_routes"]), ("laravel", None, []))
        return {u["unit"]: [f[len(VIEWS):-len(".blade.php")] for f in u["entries"]] for u in data["units"]
                if u["kind"] == "route"}

    def test_a_laravel_app_has_one_surface_for_each_page_its_route_files_declare(self):
        # `/welcome` shows the home view, and another class of the project renders the refunds. The figures, the rows
        # in JSON, the download, the redirect, what only writes, the API and the routes in a comment are no page; the
        # page that a factory builds is not known. Two domains answer `/orders`, one answers `/deliveries`
        data = self.inventory(APP)
        self.assertEqual((data["framework"], data["fallback"]), ("laravel", None))
        pages = {
            "/": (["/", "/welcome"], "home"),
            "/about": (["/about"], "about"),
            "/account": (["/account"], "account/show"),
            "/account/addresses/{address}": (["/account/addresses/{address}"], "account/address"),
            "/account/invoices": (["/account/invoices"], "account/invoices"),
            "/admin/reports/refunds": (["/admin/reports/refunds"], "admin/report/refunds"),
            "/admin/reports/sales": (["/admin/reports/sales"], "admin/report/sales"),
            "/deliveries": (["/deliveries"], "partners/deliveries"),
            "/help": (["/help"], "help/index"),
            "/help/{topic}": (["/help/{topic}"], "help/topic"),
            "/orders": (["/orders"], "orders/index"),
            "/orders/{order}": (["/orders/{order}"], "orders/show"),
            "partners.shop.test/orders": (["partners.shop.test/orders"], "partners/orders"),
        }
        shared = ["resources/css/app.css", "resources/js/app.js", VIEWS + "admin/report/rows.blade.php",
                  VIEWS + "campaign.blade.php", VIEWS + "components/order-card.blade.php",
                  VIEWS + "layouts/app.blade.php", VIEWS + "orders/archive.blade.php"]
        expected = [{"unit": unit, "kind": "route", "routes": routes, "entries": [VIEWS + view + ".blade.php"],
                     "files": [VIEWS + view + ".blade.php"]} for unit, (routes, view) in pages.items()]
        expected.append({"unit": "shared", "kind": "shared", "entries": [], "files": shared, "unreached": [
            VIEWS + v + ".blade.php" for v in ("admin/report/rows", "campaign", "orders/archive")]})
        self.assertEqual(data["units"], expected)
        self.assertEqual(data["files"], len(pages) + len(shared))
        self.assertEqual(data["unread_routes"], [
            {"route": "/admin/reports/custom/{report}", "file": "routes/web.php", "line": 42, "reason": "dynamic page"},
            {"route": "config('shop.campaign_path')", "file": "routes/web.php", "line": 48, "reason": "dynamic path"}])


    def test_a_path_holds_the_prefixes_around_it(self):
        for name, routes, path in (
                ("a call", "Route::prefix('a')->group(function () { Route::view('b', 'x'); });", "/a/b"),
                ("an array", "Route::group(['prefix' => 'a'], function () { Route::view('b', 'x'); });", "/a/b"),
                ("nested", "Route::prefix('/a/')->group(fn () => Route::prefix('b')->group(function () {\n"
                           "Route::view('/', 'x'); }));", "/a/b"),
                ("on the route itself, before the group's", "Route::prefix('g')->group(function () {\n"
                 "Route::prefix('a')->get('b', fn () => view('x')); });", "/a/g/b"),
                ("a variable", "$prefix = 'a';\nRoute::prefix($prefix)->group(function () {\n"
                               "Route::view('b', 'x'); });", "/a/b"),
                ("a binding field", "Route::view('b/{post:slug}/{page?}', 'x');", "/b/{post}/{page?}"),
                ("the group in a comment", "// Route::prefix('a')->group(function () {\nRoute::view('b', 'x');\n// });",
                 "/b")):
            with self.subTest(name):
                self.assertEqual(self.pages(app(routes, "x")), {path: ["x"]})

    def test_the_verbs_that_read_give_a_page_and_those_that_write_none(self):
        routes = """Route::get('get', fn () => view('x1'));
            Route::any('any', fn () => view('x2'));
            Route::match(['get', 'post'], 'match', fn () => view('x3'));
            Route::match(['put', 'post'], 'write', fn () => view('x4'));
            Route::post('post', fn () => view('x4'));
            Route::fallback(fn () => response()->view('errors.404', [], 404));"""
        self.assertEqual(self.pages(app(routes, "x1", "x2", "x3", "x4", "errors/404")), {
            "/any": ["x2"], "/get": ["x1"], "/match": ["x3"], "/{fallbackPlaceholder}": ["errors/404"]})

    def test_a_handler_is_found_however_the_route_names_it(self):
        methods = controller("function show() { return view('x'); }\nfunction __invoke() { return view('x'); }")
        for name, routes in (
                ("an array", "Route::get('a', [PageController::class, 'show']);"),
                ("invokable", "Route::get('a', PageController::class);"),
                ("a string", "Route::get('a', 'PageController@show');"),
                ("an array with uses", "Route::get('a', ['uses' => 'PageController@show', 'as' => 'a']);"),
                ("in a namespace", "Route::namespace('App\\Http\\Controllers')->group(function () {\n"
                                   "Route::get('a', 'PageController@show'); });"),
                ("in a controller group", "Route::controller(PageController::class)->group(function () {\n"
                                          "Route::get('a', 'show'); });")):
            with self.subTest(name):
                self.assertEqual(self.pages(app(routes, "x", **{CONTROLLER: methods})), {"/a": ["x"]})

    def test_a_resource_gives_its_four_pages_and_none_for_the_routes_that_write(self):
        methods = controller("\n".join("function %s() { return view('photos.%s'); }" % (m, m) for m in (
            "index", "create", "store", "show", "edit", "update", "destroy")), "PhotoController")
        views = ["photos/" + m for m in ("index", "create", "show", "edit", "store", "update", "destroy")]
        pages = {"/photos": ["photos/index"], "/photos/create": ["photos/create"], "/photos/{photo}": ["photos/show"],
                 "/photos/{photo}/edit": ["photos/edit"]}
        for name, call, kept in (
                ("whole", "resource('photos', PhotoController::class)", list(pages)),
                ("only", "resource('photos', PhotoController::class)->only('index', 'destroy')", ["/photos"]),
                ("except", "resource('photos', PhotoController::class, ['except' => ['show', 'edit']])",
                 ["/photos", "/photos/create"]),
                ("of an API", "apiResource('photos', PhotoController::class)", ["/photos", "/photos/{photo}"])):
            with self.subTest(name):
                self.assertEqual(self.pages(app("Route::%s;" % call, *views, **{
                    "app/Http/Controllers/PhotoController.php": methods})), {k: pages[k] for k in kept})
        self.assertEqual(self.pages(app("Route::singleton('photos', PhotoController::class);", *views, **{
            "app/Http/Controllers/PhotoController.php": methods})),
            {"/photos": ["photos/show"], "/photos/edit": ["photos/edit"]})

    def test_a_file_that_another_loads_is_read_once_with_the_prefix_it_is_given(self):
        shop = {"routes/shop.php": USES + "Route::view('cart', 'x');"}
        provider = r"""<?php
            namespace App\Providers;
            use Illuminate\Support\Facades\Route;
            class RouteServiceProvider {
                public function boot() { $this->routes(function () {
                    Route::prefix('shop')->group(base_path('routes/shop.php')); }); }
            }"""
        for name, routes, more in (
                ("a group", "Route::prefix('shop')->group(__DIR__.'/shop.php');", {}),
                ("a require in a group", "Route::prefix('shop')->group(function () { require __DIR__.'/shop.php'; });", {}),
                ("a provider", "", {"app/Providers/RouteServiceProvider.php": provider})):
            with self.subTest(name):
                self.assertEqual(self.pages(app(routes, "x", **shop, **more)), {"/shop/cart": ["x"]})

    def test_a_route_is_judged_by_what_its_handler_returns(self):
        # x is on screen however it gets there; what is no page is not listed as unread
        for name, body, page in (
                ("a variable", "$page = view('x'); $page->with('a', 1); return $page;", True),
                ("a condition", "return request('a') ? view('x') : redirect('/');", True),
                ("a transaction", "return DB::transaction(function () { return view('x'); });", True),
                ("a string", "return view('x')->render();", True),
                ("JSON", "return response()->json(['html' => view('x')->render()]);", False),
                ("a download", "$html = view('x')->render();\nreturn response()->make($html, 200, ['A' => 'b']);", False),
                ("a redirect", "view('x'); return redirect()->route('b');", False),
                ("an array", "return ['a' => 1];", False),
                ("text", "return 'ok';", False),
                ("nothing", "abort(404);", False),
                ("an error page", "return $ok ? response()->json([]) : view('errors.x');", False)):
            with self.subTest(name):
                project = app("Route::view('/', 'home'); Route::get('a', function () { %s });" % body, "home", "x",
                              "errors/x")
                self.assertEqual(self.pages(project), {"/": ["home"], **({"/a": ["x"]} if page else {})})

    def test_a_returned_call_is_followed_into_the_class_it_belongs_to(self):
        reports = "<?php\nnamespace App;\nclass Reports {\n    public static function make(): static { return new static; }\n" \
                  "    public function page() { return view('x'); }\n}\n"
        for name, methods in (
                ("in the constructor", "function __construct(private Reports $reports) {}\n"
                                       "function show() { return $this->reports->page(); }"),
                ("a parameter", "function show(Reports $reports) { return $reports->page(); }"),
                ("new", "function show() { return (new Reports)->page(); }"),
                ("a static call", "function show() { $reports = Reports::make(); return $reports->page(); }"),
                ("the container", "function show() { return app(Reports::class)->page(); }")):
            with self.subTest(name):
                self.assertEqual(self.pages(app("Route::get('a', [PageController::class, 'show']);", "x", **{
                    "app/Reports.php": reports,
                    CONTROLLER: controller(methods).replace("class ", "use App\\Reports;\nclass ", 1)})), {"/a": ["x"]})

    def test_several_views_of_one_route_and_a_view_put_into_another(self):
        project = app("Route::get('a', fn () => request('b') ? view('x') : view('y'));\n"
                      "Route::get('b', function () { return view('z', ['part' => view('part')->render()]); });",
                      "x", "y", "z", "part")
        data = self.inventory(project)
        self.assertEqual([(u["unit"], u["entries"], u["files"]) for u in data["units"]], [
            ("/a", [VIEWS + "x.blade.php", VIEWS + "y.blade.php"], [VIEWS + "x.blade.php", VIEWS + "y.blade.php"]),
            ("/b", [VIEWS + "z.blade.php"], [VIEWS + "part.blade.php", VIEWS + "z.blade.php"])])

    def test_a_list_of_views_shows_the_first_there_is(self):
        dynamic, missing = "dynamic page", "page not found"
        for returned, views, reasons in (
                ("view()->first(['gone', 'x', 'y'])", ["x"], []),
                ("View::first(['x', 'gone', $a])", ["x"], []),
                ("response()->view(['gone', 'y'])", ["y"], []),
                ("view()->first([$a ? 'gone' : 'x', 'y'])", ["x", "y"], []),
                ("view()->first(['shop.'.$a, 'y'])", ["y"], [dynamic]),
                ("view()->first(['gone', 'lost'])", [], [missing]),
                ("view($a ? 'gone' : 'x')", ["x"], [missing])):
            with self.subTest(returned):
                data = self.inventory(app("Route::view('/', 'home');\nRoute::get('a', fn () => %s);" % returned,
                                          "home", "x", "y"))
                files = [f for u in data["units"] if u["unit"] == "/a" for f in u["files"]]
                self.assertEqual(files, [VIEWS + view + ".blade.php" for view in views])
                self.assertEqual([r["reason"] for r in data["unread_routes"]], reasons)

    def test_each_route_that_cannot_be_read_is_listed_with_its_reason(self):
        routes = """Route::view('/', 'x');
Route::view(config('a.b'), 'x');
Route::get('page/{name}', fn ($name) => view('pages.'.$name));
Route::get('followed', fn () => $renderer->page());
Route::get('gone', [PageController::class, 'gone']);
Route::view('twig', 'mail');
Route::get('half', fn () => $a ? view('y') : view($b));"""
        project = app(routes, "x", "y", **{VIEWS + "mail.html.twig": "<h1>{{ a }}</h1>\n"})
        data = self.inventory(project)
        self.assertEqual([(r["route"], r["line"], r["reason"]) for r in data["unread_routes"]], [
            ("config('a.b')", 6, "dynamic path"), ("/page/{name}", 7, "dynamic page"), ("/followed", 8, "dynamic page"),
            ("/gone", 9, "handler not found"), ("/twig", 10, "page not found"), ("/half", 11, "dynamic page")])
        self.assertEqual([u["unit"] for u in data["units"]], ["/", "/half"])
        self.assertEqual(data["unread"], {".twig": 1})

    def test_a_group_whose_routes_cannot_be_followed_is_listed(self):
        # a file that nobody can name, or a table of resources; one that is not in the project holds no route of it
        project = app("""Route::view('/', 'x');
Route::prefix('a')->group($routes);
Route::group(['prefix' => 'b'], fn () => Route::prefix('c')->group(config('shop.routes')));
Route::prefix('d')->group(base_path('packages/gone.php'));
Route::resources($resources);
Route::resources(['photos' => PhotoController::class, ...$more]);""", "x")
        self.assertEqual([(r["route"], r["line"], r["reason"]) for r in self.inventory(project)["unread_routes"]
                          if not r["route"].startswith("/photos")], [
            ("Route::prefix('a')->group($routes)", 6, "dynamic path"),
            ("Route::prefix('c')->group(config('shop.routes'))", 7, "dynamic path"),
            ("$resources", 9, "dynamic path"), ("...$more", 10, "dynamic path")])

    def test_many_groups_and_one_made_to_never_end_leave_the_routes_after_them(self):
        endless = "$g = function () { Route::prefix('a')->group($g); Route::prefix('b')->group($g); };\n"
        real = "Route::prefix('z')->group(function () { Route::view('real', 'x'); });"
        for name, routes, more, unread in (
                ("many", "Route::group([], function () {});\n" * 5001 + real, {}, []),
                ("endless", endless + "Route::prefix('c')->group($g);\n" + real, {},
                 ["Route::prefix('a')->group($g)", "Route::prefix('b')->group($g)"]),
                ("endless in a file that another loads", endless + "Route::prefix('c')->group($g);\n" + real, {
                    "bootstrap/app.php": "<?php\nApplication::configure()->withRouting(web: __DIR__.'/../routes/web.php');\n"},
                 ["Route::prefix('a')->group($g)", "Route::prefix('b')->group($g)"])):
            with self.subTest(name):
                data = self.inventory(app(routes, "x", **more))
                self.assertEqual([u["unit"] for u in data["units"]], ["/z/real"])
                self.assertEqual([(r["route"], r["reason"]) for r in data["unread_routes"]],
                                 [(route, "dynamic path") for route in unread])

    def test_a_route_that_shows_no_page_is_not_listed_when_its_path_cannot_be_read(self):
        project = app("""Route::view('/', 'x');
Route::prefix(config('a.b'))->group(function () {
    Route::get('gone', fn () => abort(404));
    Route::get('page', fn () => view('x'));
});""", "x")
        self.assertEqual(self.unread(project), [("page", "routes/web.php", 8, "dynamic path")])

    def test_a_project_where_no_route_can_be_read_goes_by_directory_and_says_so(self):
        project = app("Route::view($path, 'x'); Route::get('a', [Gone::class, 'b']);", "x")
        data = self.inventory(project)
        self.assertEqual((data["framework"], data["fallback"], [u["unit"] for u in data["units"]]),
                         ("laravel", "directories", ["resources"]))
        self.assertIn("(directories); laravel: 2 declared routes not read", self.printed(project))

    def test_a_vue_app_inside_adds_its_routes(self):
        project = app("Route::view('/', 'app'); Route::view('/login', 'login');", "app", "login", **{
            "package.json": '{"devDependencies": {"vue": "3.5.0", "vue-router": "4.5.0"}}',
            "resources/js/router.js": "import { createRouter } from 'vue-router'\nimport Home from './Home.vue'\n"
                                      "import Orders from './Orders.vue'\ncreateRouter({ routes: [\n"
                                      "{ path: '/', component: Home }, { path: '/orders', component: Orders }] })\n",
            "resources/js/Home.vue": "<template><h1>Home</h1></template>\n",
            "resources/js/Orders.vue": "<template><h1>Orders</h1></template>\n"})
        data = self.inventory(project)
        self.assertEqual((data["framework"], data["fallback"]), ("laravel, vue-router", None))
        self.assertEqual({u["unit"]: u["files"] for u in data["units"]}, {  # one address, one surface
            "/": ["resources/js/Home.vue", VIEWS + "app.blade.php"], "/login": [VIEWS + "login.blade.php"],
            "/orders": ["resources/js/Orders.vue"], "shared": ["resources/js/router.js"]})

    def test_no_path_a_project_names_leads_out_of_it(self):
        # a page, a class and a route file that can be read lie next to the project; it names them in each form.
        # Not even asking is right: on Windows a path like //host/share contacts that host
        folder = self.folder({
            "outside/Page.php": "<?php\nnamespace Out;\nclass Page { function show() { return view('x'); } }\n",
            "outside/routes.php": USES + "Route::view('outside', 'x');", "outside/page.blade.php": "<h1>Out</h1>\n"})
        project = os.path.join(folder, "project")
        for form in outside(folder):
            with self.subTest(form):
                routes = """Route::view('/', 'x');
                    require '%(at)s/routes.php';
                    require base_path('%(at)s/routes.php');
                    Route::prefix('a')->group(__DIR__.'/../%(at)s/routes.php');
                    Route::view('view', '%(at)s/page');
                    Route::get('class', [\\Out\\Page::class, 'show']);""" % {"at": form.replace("\\", "\\\\")}
                files = app(routes, "x")
                files["composer.json"] = json.dumps({"require": {"laravel/framework": "^12.0"}, "autoload": {"psr-4": {
                    "App\\": "app/", "Out\\": [form, form + "/"]}}})
                shutil.copytree(self.folder(files), project)
                self.addCleanup(shutil.rmtree, project, ignore_errors=True)
                data, asked = self.inventory(project), self.asked_outside(project)
                shutil.rmtree(project)
                self.assertEqual(asked, [])
                self.assertEqual([(u["unit"], u["files"]) for u in data["units"]], [("/", [VIEWS + "x.blade.php"])])
                self.assertEqual([(r["route"], r["reason"]) for r in data["unread_routes"]],
                                 [("/view", "page not found"), ("/class", "handler not found")])

    def test_a_link_in_a_project_is_not_followed(self):
        # in a hidden folder, where only the reader of the routes would go
        target = self.folder({"Page.php": "<?php\nnamespace Linked;\nclass Page { function show() { return view('x'); } }\n",
                              "routes.php": USES + "Route::view('linked', 'x');"})
        project = self.folder(app("""Route::view('/', 'x');
            require __DIR__.'/../.linked/outside/routes.php';
            Route::get('class', [\\Linked\\Page::class, 'show']);""", "x", **{".linked/a.php": "<?php\n", "composer.json":
                COMPOSER.replace('"App', '"Linked\\\\": ".linked/outside/", "App')}))
        place = os.path.join(project, ".linked", "outside")
        link(target, place)
        self.addCleanup(os.unlink, place)
        data = self.inventory(project)
        self.assertEqual([u["unit"] for u in data["units"]], ["/"])
        self.assertEqual([(r["route"], r["reason"]) for r in data["unread_routes"]], [("/class", "handler not found")])
        self.assertEqual(self.asked_outside(project), [])

    def test_code_made_to_never_end_costs_its_own_route_only(self):
        # each doubles the work with every step, or nests deeper than any code does; the helper stops after a minute
        def twice(line):
            return "".join(line % (i, i + 1, i + 1) for i in range(60))

        deep = 3000
        for name, routes, more, unread in (
                ("variables", twice("$a%d = $a%d.$a%d;\n") + "$a60 = 'x'; Route::view($a0, 'x');", {}, 1),
                ("constants", "Route::view(PageController::A0, 'x');", {
                    CONTROLLER: controller(twice("const A%d = self::A%d.self::A%d;\n") + "const A60 = 'x';")}, 1),
                ("methods", "Route::get('a', [PageController::class, 'm0']);", {CONTROLLER: controller(
                    twice("function m%d($v) { return $c ? $this->m%d($v.'a') : $this->m%d($v.'b'); }\n"))}, 1),
                ("a group in itself", "$g = function () { Route::prefix('a')->group($g); Route::prefix('b')->group($g); };\n"
                                      "Route::prefix('c')->group($g); Route::view(config('a'), 'x');", {}, 3),
                ("files", "require __DIR__.'/f0.php'; Route::view(config('a'), 'x');", {
                    "routes/f%d.php" % i: USES + "Route::prefix('a')->group(__DIR__.'/f%d.php');\n"
                    "Route::prefix('b')->group(__DIR__.'/f%d.php');" % (i + 1, i + 1) for i in range(30)}, 24),
                ("arrays", "Route::get('a', %s1%s);" % ("[" * deep, "]" * deep), {}, 1),
                ("calls", "Route::get('a', fn () => %s1%s);" % ("render(tap(" * deep, "))" * deep), {}, 1)):
            with self.subTest(name):
                data = self.inventory(app("Route::view('/', 'x');\n" + routes, "x", **more))
                self.assertEqual([u["unit"] for u in data["units"]], ["/"])
                self.assertEqual(len(data["unread_routes"]), unread)


if __name__ == "__main__":
    unittest.main()
