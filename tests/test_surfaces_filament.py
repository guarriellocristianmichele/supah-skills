"""Filament's resources and pages are surfaces: the whole inventory of a bakery with two panels, then how a slug, a panel
and a page are written. Run: python -m unittest discover -s tests"""
import json
import os
import time
import unittest

from surfaces_project import ROOT, SurfacesProject, outside

APP = os.path.join(ROOT, "tests", "fixtures", "design", "platforms", "laravel-filament")
VIEWS = "resources/views/"
PROVIDER = "app/Providers/Filament/%sPanelProvider.php"
FOUND = """->discoverResources(in: app_path('Filament/Resources'), for: 'App\\\\Filament\\\\Resources')
    ->discoverPages(in: app_path('Filament/Pages'), for: 'App\\\\Filament\\\\Pages')"""


def php(name, base, body="", uses=()):
    """The file of the class App\\Filament\\<name>, which extends base: {path: text}."""
    space, _, short = ("App\\Filament\\" + name.replace("/", "\\")).rpartition("\\")
    return {"app/Filament/%s.php" % name: "<?php\nnamespace %s;\nuse Filament\\Panel;\n%sclass %s extends \\%s\n{\n%s\n}\n" % (
        space, "".join("use %s;\n" % u for u in uses), short, base, body)}


def resource(name, body="", pages="'index' => ListRecords::route('/')"):
    """A resource whose pages are Filament's own."""
    return php(name, "Filament\\Resources\\Resource", "%s\npublic static function getPages(): array { return [%s]; }" % (
        body, pages), ["Filament\\Resources\\Pages\\ListRecords"])


def page(name, body="", base="Filament\\Pages\\Page"):
    return php(name, base, body)


def panel(code, name="Admin", base="PanelProvider"):
    """The provider of a panel, whose panel() has code for its body."""
    return {PROVIDER % name: "<?php\nnamespace App\\Providers\\Filament;\nuse Filament\\{Panel, PanelProvider};\n"
                             "class %sPanelProvider extends %s {\npublic function panel(Panel $panel): Panel {\n%s\n}\n}\n" % (
                                 name, base, code)}


def project(*parts, version="^5.0", lock=None, routes="", code="return $panel->path('admin')%s;" % FOUND):
    """An app of these files, with a panel at /admin that finds its resources and pages by folder."""
    files = {"composer.json": json.dumps({
        "require": {"laravel/framework": "^12.0", "filament/filament": version}, "autoload": {"psr-4": {"App\\": "app/"}}}),
        "routes/web.php": "<?php\nuse Illuminate\\Support\\Facades\\Route;\n" + routes, **panel(code)}
    if lock:
        files["composer.lock"] = json.dumps({"packages": [{"name": "filament/filament", "version": lock}]})
    for part in parts:
        files.update(part)
    return files


class FilamentPanels(SurfacesProject):
    maxDiff = None

    def test_a_resource_is_one_surface_and_so_is_each_page_of_a_panel(self):
        # Two panels have an OrderResource. Orders and products use one price field and link to each other; the exports
        # page takes its slug from the configuration; the redirect and the routes in a comment are no page
        data = self.inventory(APP)
        self.assertEqual((data["framework"], data["fallback"]), ("laravel", None))
        app = "app/Filament/"
        orders, products, partners = app + "Resources/Orders/", app + "Resources/Products/", app + "Partners/Resources/"
        expected = [
            ("/", ["/"], ["resources/views/home.blade.php"], []),
            ("/admin", ["/admin"], [app + "Pages/Dashboard.php"], [app + "Widgets/Revenue.php"]),
            ("/admin/catalogue", ["/admin/catalogue"],
             [products + "Pages/ManageProducts.php", products + "ProductResource.php"], []),
            ("/admin/orders", ["/admin/orders", "/admin/orders/create", "/admin/orders/{record}/edit"],
             [orders + f for f in ("OrderResource.php", "Pages/CreateOrder.php", "Pages/EditOrder.php",
                                   "Pages/ListOrders.php")],
             [orders + f for f in ("RelationManagers/PaymentsRelationManager.php", "Schemas/OrderForm.php",
                                   "Tables/OrdersTable.php", "Widgets/OrdersToday.php")]),
            ("/admin/settings/manage-branding", ["/admin/settings/manage-branding"],
             [app + "Clusters/Settings/Pages/ManageBranding.php"], [app + "Clusters/Settings/SettingsCluster.php"]),
            ("/admin/shifts", ["/admin/shifts"], [app + "Pages/Shifts.php"],
             ["resources/views/filament/pages/shifts.blade.php"]),
            ("/partners/orders", ["/partners/orders"],
             [partners + "OrderResource.php", partners + "OrderResource/Pages/ListOrders.php"], [])]
        unreached = [app + "Pages/Exports.php", "app/Providers/Filament/AdminPanelProvider.php",
                     "app/Providers/Filament/PartnersPanelProvider.php"]
        self.assertEqual(data["units"], [
            {"unit": unit, "kind": "route", "routes": routes, "entries": entries, "files": sorted(entries + reached)}
            for unit, routes, entries, reached in expected] + [
            {"unit": "shared", "kind": "shared", "entries": [], "files": [app + "Components/PriceInput.php", *unreached],
             "unreached": unreached}])
        self.assertEqual(data["unread_routes"], [
            {"route": "config('bakery.exports_path')", "file": app + "Pages/Exports.php", "line": 12,
             "reason": "dynamic path"}])

    def routes(self, files):
        """[routes] of each surface, and nothing unread."""
        data = self.inventory(files)
        self.assertEqual(data["unread_routes"], [])
        return [u["routes"] for u in data["units"] if u["kind"] == "route"]

    def missed(self, files):
        """[(route, line, reason)] of what cannot be read."""
        return [(route, line, reason) for route, _, line, reason in self.unread(files)]

    def test_a_resource_is_named_as_its_version_of_filament_names_it(self):
        # the class, its slug since version 4, its slug in version 3 where that differs
        slugs = [line.split() for line in """
            ClientResource clients
            Users/UserResource users users/users
            Shop/ProductResource shop/products
            Shop/Orders/OrderResource shop/orders shop/orders/orders
            Products/ProductItemResource products/product-items
            HR/EmployeeResource h-r/employees
            FAQResource f-a-q-s
            UserFeedbackResource user-feedback user-feedbacks
            OrderStatusResource order-statuses
            TimeEntryResource time-entries
            CompanyResource companies
            WallOfLoveSubmissionResource wall-of-love-submissions
            PersonResource people
            SalesPersonResource sales-people
            ShelfResource shelves
            HeroResource heroes
            SeriesResource series
            SmsResource sms
            ToolResource tools
            Matrix matrices""".strip().split("\n")]
        files = [resource("Resources/" + name) for name, *_ in slugs]
        for version, lock, place in (("^5.0", None, 1), ("^3.2|^4.0", "v4.17.7", 1), ("^3.2|^4.0", "v3.3.62", -1),
                                     ("^3.2", None, -1),
                                     (">=3.0 <4.0", None, -1), ("~3.2 || <4", None, -1), ("<4", None, -1),
                                     (">=3.2,<5.0.0,!=5.1", None, 1)):
            with self.subTest(version=version, lock=lock):
                self.assertEqual(self.routes(project(*files, version=version, lock=lock)),
                                 sorted(["/admin/" + slug[place]] for slug in slugs))

    def test_a_class_may_say_its_own_slug(self):
        self.assertEqual(self.routes(project(
            resource("Resources/HR/TaskResource", "protected static ?string $slug = 'my/tasks';"),
            resource("Resources/NoteResource", "const PATH = 'memo'; protected static ?string $slug = self::PATH . 's';"),
            resource("Resources/CarResource", "public static function getSlug(?Panel $panel = null): string { return 'fleet'; }"),
            resource("Resources/EmptyResource", "protected static ?string $slug = null;"),
            page("Pages/Reports/SalesPage"), page("Pages/HRFigures"), page("Pages/Year__End"),
            resource("Resources/Sales_Tax/RateResource"),
            page("Pages/Colours", "protected static ?string $slug = 'theme/colours';"),
            page("Pages/Dashboard", base="Filament\\Pages\\Dashboard"),
            page("Pages/ShopDashboard", "protected static string $routePath = 'shop'; protected static ?string $slug = 'x';",
                 "Filament\\Pages\\Dashboard"),
            page("Pages/Late", base="App\\Filament\\Pages\\Reports\\SalesPage"))),
            [["/admin"], ["/admin/empties"], ["/admin/fleet"], ["/admin/h-r-figures"], ["/admin/late"], ["/admin/memos"],
             ["/admin/my/tasks"], ["/admin/sales-page"], ["/admin/sales-tax/rates"], ["/admin/shop"], ["/admin/theme/colours"], ["/admin/year-end"]])

    def test_a_panel_is_read_however_its_provider_builds_it(self):
        orders, sales = resource("Resources/OrderResource"), page("Pages/Sales")
        base = {PROVIDER % "Base": panel("return $panel->path('back')%s;" % FOUND, "Base")[PROVIDER % "Base"].replace(
            "class Base", "abstract class Base")}
        child = panel("$panel = parent::panel($panel)->id('admin')->path('admin');\nreturn $panel;", base="BasePanelProvider")
        plugin = {"app/Shop/ShopPlugin.php": """<?php
            namespace App\\Shop;
            class ShopPlugin implements \\Filament\\Contracts\\Plugin {
                public static function make(): static { return app(static::class); }
                public function register(\\Filament\\Panel $panel): void {
                    $panel->discoverResources(in: __DIR__ . '/../Filament/Resources', for: 'App\\Filament\\Resources')
                        ->pages([\\App\\Filament\\Pages\\Sales::class]);
                }
            }"""}
        for name, more, code in (
                ("in one chain", {}, "return $panel->default()->path('admin')%s;" % FOUND),
                ("in statements", {}, "$panel->path('admin');\nif (app()->isLocal()) { $panel%s; }\nreturn $panel;" % FOUND),
                ("in a condition", {}, "return $panel->path('admin')->when(true, fn (Panel $p) => $p%s);" % FOUND),
                ("with names", {}, "return $panel->path(path: 'admin')->pages(pages: [\\App\\Filament\\Pages\\Sales::class])"
                                   "->resources(resources: [\\App\\Filament\\Resources\\OrderResource::class]);"),
                ("in a method", {}, "$this->pages($panel);\nreturn $panel->path('admin');\n}\n"
                                    "private function pages(Panel $it): void {\n$it%s;" % FOUND),
                ("after a method that finds them", {}, "$this->pages($panel);\n$panel->path('admin');\nreturn $panel;\n}\n"
                                                       "private function pages(Panel $it): void {\n$it%s;" % FOUND),
                ("by class", {}, "return $panel->path('/admin/')->resources([\\App\\Filament\\Resources\\OrderResource::class])"
                                 "->pages([\\App\\Filament\\Pages\\Sales::class, \\Filament\\Pages\\Dashboard::class]);"),
                ("by position", {}, "return $panel->path('admin')->discoverResources(app_path('Filament/Resources'), "
                                    "'App\\Filament\\Resources')->discoverPages(base_path('app/Filament/Pages'), 'App\\Filament\\Pages');"),
                ("as clusters", {}, "return $panel->path('admin')->discoverClusters(in: app_path('Filament'), for: 'App\\Filament');"),
                ("with a star", {}, "return $panel->path('admin')->discoverResources(in: app_path('*/Resources'), for: "
                                    "'App\\*\\Resources')->discoverPages(in: app_path('*/Pages'), for: 'App\\*\\Pages');"),
                ("in a plugin", plugin, "return $panel->path('admin')->plugins([\\App\\Shop\\ShopPlugin::make()]);"),
                ("on a base class", {**base, **child}, None)):
            with self.subTest(name):
                files = project(orders, sales, more, **({"code": code} if code else {}))
                files.update(more)
                self.assertEqual(self.routes(files), [["/admin/orders"], ["/admin/sales"]])

    def test_a_panel_may_be_registered_without_a_provider_of_its_own(self):
        made = "\\Filament\\Panel::make()->path('admin')->routes(fn () => \\Route::view('terms', 'terms'))%s" % FOUND
        for name, given, unread in (
                ("a function", "fn (): Panel => %s" % made, []),
                ("a function with a variable", "function () { $panel = %s; return $panel; }" % made, []),
                ("a panel", made, []), ("one that is not told", "$this->panel()", [("$this->panel()", 5, "dynamic page")])):
            with self.subTest(name):
                files = project(page("Pages/Sales"), {VIEWS + "terms.blade.php": "<p>Terms</p>\n"},
                                routes="\\Route::view('/', 'terms');" if unread else "")
                files[PROVIDER % "Admin"] = "<?php\nnamespace App\\Providers\\Filament;\nuse Filament\\Facades\\Filament;\n" \
                    "class AdminPanelProvider extends \\Illuminate\\Support\\ServiceProvider { public function register() {\n" \
                    "Filament::registerPanel(%s); } }\n" % given
                data = self.inventory(files)
                self.assertEqual([u["routes"] for u in data["units"] if u["kind"] == "route"],
                                 [["/"]] if unread else [["/admin/sales"], ["/admin/terms"]])
                self.assertEqual([(r["route"], r["line"], r["reason"]) for r in data["unread_routes"]], unread)

    def test_the_path_the_tenant_and_the_domain_stand_in_front(self):
        orders, sales = resource("Resources/OrderResource"), page("Pages/Sales", "protected static ?string $slug = '/';")
        for name, calls, routes in (
                ("no path", "", [["/"], ["/orders"]]),
                ("a tenant", "->path('app')->tenant(Team::class, slugAttribute: 'slug')",
                 [["/app/{tenant}"], ["/app/{tenant}/orders"]]),
                ("a tenant with a prefix", "->path('app')->tenant(Team::class)->tenantRoutePrefix('team')",
                 [["/app/team/{tenant}"], ["/app/team/{tenant}/orders"]]),
                ("a tenant on a domain", "->path('app')->tenant(Team::class)->tenantDomain('{tenant}.shop.test')",
                 [["/app"], ["/app/orders"]]),
                ("a domain", "->path('app')->domain('shop.test')", [["/app"], ["/app/orders"]])):
            with self.subTest(name):
                self.assertEqual(self.routes(project(orders, sales, code="return $panel%s%s;" % (calls, FOUND))), routes)
        two = project(orders, resource("Shop/Resources/OrderResource"), code="return $panel->domain('a.test')%s;" % FOUND)
        two.update(panel("return $panel->domain('b.test')->discoverResources(in: app_path('Filament/Shop/Resources'), "
                         "for: 'App\\Filament\\Shop\\Resources');", "Shop"))
        self.assertEqual(self.routes(two), [["a.test/orders"], ["b.test/orders"]])

    def test_a_path_set_under_a_condition_is_one_of_several(self):
        # a page has an address for each set of calls that can hold together, and no address that mixes two of them
        first = "$panel->path('admin')%s;\n" % FOUND
        for name, code, routes in (
                ("an if", first + "if (config('a')) { $panel->path('')->domain('b.test'); }\nreturn $panel;",
                 ["/admin/sales", "/sales"]),
                ("an if without braces", first + "if (config('a')) $panel->path('b');\nreturn $panel;",
                 ["/admin/sales", "/b/sales"]),
                ("a closure", "return $panel->path('admin')->when(config('a'), fn (Panel $p) => $p->path('b'))%s;" % FOUND,
                 ["/admin/sales", "/b/sales"]),
                ("a closure and another", "return $panel->when(config('a'), fn (Panel $p) => $p->path('a'), "
                                          "fn (Panel $p) => $p->path('b'))%s;" % FOUND, ["/a/sales", "/b/sales"]),
                ("an if and its else", "if (config('a')) { $panel->path('a'); } else { $panel->path('b'); }\nreturn $panel%s;"
                 % FOUND, ["/a/sales", "/b/sales"]),
                ("a choice", "config('a') ? $panel->path('a') : $panel->path('b');\nreturn $panel%s;" % FOUND,
                 ["/a/sales", "/b/sales"]),
                ("the arms of a match", "match (config('a')) { 1 => $panel->path('a'), 2 => $panel->path('b'), "
                                        "default => $panel->path('c') };\nreturn $panel%s;" % FOUND,
                 ["/a/sales", "/b/sales", "/c/sales"]),
                ("the cases of a switch", first + "switch (config('a')) { case 1: $panel->path('a'); break;\n"
                                          "case 2: $panel->domain('b.test'); $panel->path('b'); }\nreturn $panel;",
                 ["/admin/sales", "/a/sales", "/b/sales"]),
                ("two calls in one branch", first + "config('a') ? [$panel->path('b'), $panel->domain('b.test')] : null;\n"
                                            "return $panel;", ["/admin/sales", "/b/sales"]),
                ("a method called in an if", first + "if (config('a')) { $this->move($panel); }\nreturn $panel;\n}\n"
                                             "function move(Panel $p) { $p->path('b');", ["/admin/sales", "/b/sales"]),
                ("an if about something else", first + "if (config('a')) { $panel->brandName('A'); }\nreturn $panel;",
                 ["/admin/sales"]),
                ("a call after it", "if (config('a')) { $panel->path('a'); }\n" + first + "return $panel;", ["/admin/sales"]),
                ("no condition", "try { $panel->path('b'); } finally { }\nreturn $panel->tap(fn (Panel $p) => $p->path('c'))%s;"
                 % FOUND, ["/c/sales"])):
            with self.subTest(name):
                self.assertEqual(self.routes(project(page("Pages/Sales"), code=code)), [routes])

    def test_conditions_made_to_never_end_leave_the_panel(self):
        n, first = 4000, "$panel->path('admin')%s;\n" % FOUND
        for name, code in (
                ("in one another", "if ($a) { $panel->path('x'); " * n + "}" * n),
                ("after one another", "if ($a) { $panel->path('x' . $a); }\n" * n),
                ("braces", "{ " * n + "$panel->path('x');" + "}" * n),
                ("a long statement", "$a = [%s];" % ("$a && $panel->path('x'), " * n)),
                ("calls below many", "if ($a) { " * n + "$panel->path('x');" * n + "}" * n),
                ("methods", "$this->a($panel); return $panel; }\nfunction a($p) { %s" % (
                    "if ($a) { " * 40 + "$this->b($p);" + "}" * 40) + "}\nfunction b($p) { %s" % (
                    "if ($a) { " * 40 + "$p->path('x');" + "}" * 40))):
            with self.subTest(name):
                start = time.monotonic()
                data = self.inventory(project(page("Pages/Sales"), code=first + code + "\nreturn $panel;"))
                self.assertLess(time.monotonic() - start, 10)
                self.assertIn("/admin/sales", [r for u in data["units"] for r in u.get("routes", ())])
                self.assertIn("dynamic path", [r["reason"] for r in data["unread_routes"]])

    def test_panels_registered_in_one_another_are_read_once(self):
        n = 2000
        files = project(page("Pages/Sales"))
        files[PROVIDER % "Admin"] = "<?php\nnamespace App\\Providers\\Filament;\nuse Filament\\Facades\\Filament;\n" \
            "class AdminPanelProvider extends \\Illuminate\\Support\\ServiceProvider { public function register() {\n" \
            "%s\\Filament\\Panel::make()->path('admin')%s%s; } }\n" % ("Filament::registerPanel(" * n, FOUND, ")" * n)
        start = time.monotonic()
        self.assertEqual(self.routes(files), [["/admin/sales"]])
        self.assertLess(time.monotonic() - start, 10)

    def test_the_pages_to_sign_in_are_those_of_the_project(self):
        auth = "Filament\\Auth\\Pages\\"
        pages = [page("Auth/" + name, base=base) for name, base in (
            ("Login", auth + "Login"), ("Register", auth + "Register"), ("Ask", auth + "PasswordReset\\RequestPasswordReset"),
            ("Reset", auth + "PasswordReset\\ResetPassword"), ("Prompt", auth + "EmailVerification\\EmailVerificationPrompt"),
            ("Account", auth + "EditProfile"), ("SetUp", "Filament\\Pages\\SimplePage"),
            ("NewTeam", "Filament\\Pages\\Tenancy\\RegisterTenant"), ("Team", "Filament\\Pages\\Tenancy\\EditTenantProfile"))]
        name = "\\App\\Filament\\Auth\\%s::class"
        calls = "".join("->%s" % call for call in (
            "login(%s)" % name % "Login", "registration(%s)->registrationRouteSlug('join')" % name % "Register",
            "passwordReset(%s, %s)" % (name % "Ask", name % "Reset"), "emailVerification(%s)" % name % "Prompt",
            "profile(%s, isSimple: false)" % name % "Account", "multiFactorAuthentication([], %s)" % name % "SetUp",
            "tenant(Team::class)", "tenantRegistration(%s)" % name % "NewTeam", "tenantProfile(%s)" % name % "Team"))
        routes = [["/app/email-verification/prompt"], ["/app/join"], ["/app/login"], ["/app/new"],
                  ["/app/password-reset/request"], ["/app/password-reset/reset"], ["/app/profile"], ["/app/{tenant}/profile"]]
        found = "->path('app')->discoverPages(in: app_path('Filament/Auth'), for: 'App\\Filament\\Auth')"
        self.assertEqual(self.routes(project(*pages, code="return $panel%s%s;" % (calls, found))), routes)
        required = "->requiresMultiFactorAuthentication()"
        self.assertIn(["/app/multi-factor-authentication/set-up"],
                      self.routes(project(*pages, code="return $panel%s%s%s;" % (calls, found, required))))
        self.assertEqual(self.routes(project(code="return $panel->login()->registration()->passwordReset()->profile();",
                                             routes="Route::redirect('/', '/login');")), [])
        both = project(*pages, code="return $panel->path('admin')->login(%s);" % name % "Login")
        both.update(panel("return $panel->login(%s);" % name % "Login", "Shop"))
        self.assertEqual(self.routes(both), [["/admin/login", "/login"]])

    def test_the_pages_of_a_resource_may_come_from_a_trait_and_start_below_it(self):
        custom = {"app/Support/HasPages.php": """<?php
            namespace App\\Support;
            trait HasPages {
                public static function getDefaultPages(): array { return []; }
                public static function getPages(): array { return array_merge(static::$more, static::getDefaultPages()); }
            }"""}
        files = php("Resources/FileResource", "Filament\\Resources\\Resource", """use HasPages;
            public static function getDefaultPages(): array { return [
                'edit' => Pages\\EditFile::route('/edit/{path}'), 'index' => Pages\\ListFiles::route('/{path?}')]; }""",
            ["App\\Support\\HasPages"])
        files.update(page("Resources/Pages/EditFile", base="Filament\\Resources\\Pages\\EditRecord"))
        files.update(page("Resources/Pages/ListFiles", base="Filament\\Resources\\Pages\\ListRecords"))
        data = self.inventory(project(custom, files, resource("Resources/HiddenResource", pages="")))
        self.assertEqual([(u["routes"], u["entries"]) for u in data["units"] if u["kind"] == "route"], [
            (["/admin/files", "/admin/files/edit/{path}", "/admin/files/{path?}"],
             ["app/Filament/Resources/" + f for f in ("FileResource.php", "Pages/EditFile.php", "Pages/ListFiles.php")])])
        self.assertEqual([(r["route"], r["reason"]) for r in data["unread_routes"]], [("static::$more", "dynamic page")])

    def test_the_path_of_a_page_may_be_given_by_name(self):
        self.assertEqual(self.routes(project(resource("Resources/PostResource", pages="ListRecords::route(path: '/')"))),
                         [["/admin/posts"]])

    def test_a_list_of_pages_read_in_part_says_so(self):
        shared = php("Shared", "Exception", "static function pages() { return ['own' => ListRecords::route('/own')]; }",
                     ["Filament\\Resources\\Pages\\ListRecords"])
        index = "'index' => ListRecords::route('/'), "
        for name, pages, found, unread in (
                ("the configuration", index + "...config('x.pages')", [""], ["config('x.pages')"]),
                ("a class of the project", index + "...\\App\\Filament\\Shared::pages()", ["", "/own"], []),
                ("a class of a package", index + "...\\Acme\\Shared::pages()", [""], ["\\Acme\\Shared::pages()"]),
                ("a page that is not known", index + "'edit' => $edit", [""], ["$edit"]),
                ("none that Filament has", index + "...parent::getPages()", [""], []),
                ("a condition", index + "...($a ? ['x' => ListRecords::route('/x')] : [])", ["", "/x"], []),
                ("a variable", index + "]; }\npublic static function getPages(): array { $p = array_merge([" + index +
                 "], self::more()); $p['x'] = ListRecords::route('/x'); $p['y'] = page('y'); return $p; }\n"
                 "static function more() { return ['z' => ListRecords::route('/z')", ["", "/z", "/x"], ["page('y')"])):
            with self.subTest(name):
                data = self.inventory(project(shared, resource("Resources/PostResource", pages=pages)))
                self.assertEqual([r for u in data["units"] for r in u.get("routes", ())], ["/admin/posts" + f for f in found])
                self.assertEqual([(r["route"], r["reason"]) for r in data["unread_routes"]],
                                 [(route, "dynamic page") for route in unread])

    def test_a_page_that_a_resource_takes_from_its_list_is_none(self):
        base = php("Base", "Filament\\Resources\\Resource", """public static function getPages(): array { return [
            'index' => ListRecords::route('/'), 'create' => ListRecords::route('/create'),
            'edit' => ListRecords::route('/{record}/edit')]; }""", ["Filament\\Resources\\Pages\\ListRecords"])
        arr = "return \\Illuminate\\Support\\Arr::%s;"
        for name, body, found, unread in (
                ("except", arr % "except(parent::getPages(), ['create'])", ["", "/{record}/edit"], []),
                ("except one", arr % "except(parent::getPages(), 'edit')", ["", "/create"], []),
                ("only", arr % "only(parent::getPages(), ['index', 'edit'])", ["", "/{record}/edit"], []),
                ("unset", "$pages = parent::getPages(); unset($pages['create']); return $pages;", ["", "/{record}/edit"], []),
                ("another at its key", "return [...parent::getPages(), 'create' => \\App\\C::route('/new')];",
                 ["", "/{record}/edit", "/new"], []),
                ("one that is not told", "return array_filter(parent::getPages(), $this->shown(...));", [""],
                 ["array_filter(parent::getPages(), $this->shown(...))"])):
            with self.subTest(name):
                data = self.inventory(project(base, php("Resources/LogResource", "App\\Filament\\Base",
                                                        "public static function getPages(): array { %s }" % body)))
                self.assertEqual([r for u in data["units"] for r in u.get("routes", ())], ["/admin/logs" + f for f in found])
                self.assertEqual([(r["route"], r["reason"]) for r in data["unread_routes"]],
                                 [(route, "dynamic page") for route in unread])

    def test_a_resource_may_sit_below_another_and_in_a_cluster(self):
        school = php("School/SchoolCluster", "Filament\\Clusters\\Cluster")
        cluster = "protected static ?string $cluster = \\App\\Filament\\School\\SchoolCluster::class;"
        courses = resource("Resources/Courses/CourseResource", cluster)
        nested = "protected static ?string $parentResource = \\App\\Filament\\Resources\\Courses\\CourseResource::class;"
        form = "'create' => ListRecords::route('/create'), 'edit' => ListRecords::route('/{record}/edit')"
        self.assertEqual(self.routes(project(
            school, courses, resource("Resources/Courses/Resources/Lessons/LessonResource", nested, form),
            resource("Resources/TestPaperResource", """
                public static function getParentResourceRegistration(): ?ParentResourceRegistration {
                    return Courses\\CourseResource::asParent()->inverseRelationship('mainCourse'); }""", form),
            page("Pages/Rooms", cluster),
            php("School/Late", "Filament\\Clusters\\Cluster", "protected static ?string $slug = 'after/noon';"),
            page("Pages/Clubs", "public static function getCluster(): ?string { return \\App\\Filament\\School\\Late::class; }"))),
            [["/admin/after/noon/clubs"], ["/admin/school/courses"],
             ["/admin/school/courses/{course}/lessons/create", "/admin/school/courses/{course}/lessons/{record}/edit"],
             ["/admin/school/courses/{main_course}/test-papers/create",
              "/admin/school/courses/{main_course}/test-papers/{record}/edit"], ["/admin/school/rooms"]])

    def test_a_link_to_a_resource_or_a_page_is_not_followed_and_what_it_extends_is(self):
        link = "public static function go() { return [OrderResource::getUrl(), Sales::getUrl(), EditOrder::getUrl()]; }"
        uses = ["App\\Filament\\" + c for c in ("Pages\\Sales", "Resources\\OrderResource", "Resources\\Pages\\EditOrder")]
        edit = "'index' => %s::route('/')"
        units = self.units(project(
            resource("Resources/OrderResource", pages=edit % "Pages\\EditOrder"),
            page("Resources/Pages/EditOrder", "public function title() { return view('order'); }",
                 "Filament\\Resources\\Pages\\EditRecord"),
            resource("Resources/InboxResource", "public static function form($f) { return \\App\\Filament\\Help::make(); }",
                     edit % "Pages\\EditInbox"),
            page("Resources/Pages/EditInbox", base="App\\Filament\\Resources\\Pages\\EditOrder"),
            page("Pages/Sales"), php("Pages/Links", "Filament\\Pages\\Page", link, uses),
            php("Help", "Filament\\Forms\\Components\\Field", link, uses), {VIEWS + "order.blade.php": "<p>Order</p>\n"}))
        inside = "app/Filament/"
        self.assertEqual(units, {
            "/admin/inboxes": [inside + "Help.php", inside + "Resources/InboxResource.php",
                               inside + "Resources/Pages/EditInbox.php"],
            "/admin/links": [inside + "Pages/Links.php"],
            "/admin/orders": [inside + "Resources/OrderResource.php"], "/admin/sales": [inside + "Pages/Sales.php"],
            "shared": [inside + "Resources/Pages/EditOrder.php", PROVIDER % "Admin", VIEWS + "order.blade.php"]})

    def test_a_page_leads_to_its_view_and_to_those_its_fields_take(self):
        views = ("panel", "own", "column", "part", "field", "other")
        files = project(
            php("Pages/Base", "Filament\\Pages\\Page", "protected string $view = 'panel';"),
            page("Pages/Stock", """
                public function form($form) { return $form->schema([
                    \\Filament\\Schemas\\Components\\View::make('part'), TextColumn::make('a')->view('column'),
                    \\App\\Filament\\Field::make('b')]); }""", "App\\Filament\\Pages\\Base"),
            page("Pages/Rooms", "protected static string $view = 'own';"),
            php("Field", "Filament\\Forms\\Components\\Field", "protected string $view = 'field';"),
            {VIEWS + v + ".blade.php": "<p>%s</p>\n" % v for v in views})
        files["app/Filament/Pages/Base.php"] = files["app/Filament/Pages/Base.php"].replace("class Base", "abstract class Base")
        units = self.units(files)
        self.assertEqual({k: [f[len(VIEWS):-len(".blade.php")] for f in v if f.startswith(VIEWS)] for k, v in units.items()}, {
            "/admin/stock": ["column", "field", "panel", "part"], "/admin/rooms": ["own"], "shared": ["other"]})

    def test_a_page_may_give_its_view_in_a_method_and_name_its_layout(self):
        files = {VIEWS + v + ".blade.php": "<p>%s</p>\n" % v for v in ("stock", "kiosk", "unused")}
        self.assertEqual(self.units(project(files, page("Pages/Stock", """
            protected string $view = 'unused';
            protected static string $layout = 'kiosk';
            public function getView(): string { return 'stock'; }""")))["/admin/stock"], [
                "app/Filament/Pages/Stock.php", VIEWS + "kiosk.blade.php", VIEWS + "stock.blade.php"])

    def test_livewire_pages_stand_beside_the_panels_and_a_page_of_a_panel_stays_one(self):
        # The page of orders links to the rota, which embeds a clock, and both embed a badge. Routes of the app lead to
        # two pages of the panel as well, one of them without a view, and to a page of Filament that is in no panel
        parts = {"app/Livewire/%s.php" % name: "<?php\nnamespace App\\Livewire;\nclass %s extends \\%s\n{\n%s\n}\n" % (
            name, base, body) for name, base, body in (
            ("Orders", "Livewire\\Component", "function go() { return redirect(\\App\\Filament\\Pages\\Rota::getUrl()); }"),
            ("Clock", "Livewire\\Component", ""), ("Badge", "Livewire\\Component", ""),
            ("Setup", "Filament\\Pages\\SimplePage", "protected string $view = 'setup';"))}
        parts.update((VIEWS + name + ".blade.php", text + "\n") for name, text in {
            "layouts/app": "{{ $slot }}", "livewire/orders": "<livewire:badge />", "livewire/clock": "<time></time>",
            "livewire/badge": "<b></b>", "setup": "<p>Setup</p>", "filament/stock": "<p>Stock</p>",
            "filament/rota": "@livewire(\\App\\Livewire\\Clock::class) <livewire:badge />"}.items())
        data = self.inventory(project(
            page("Pages/Rota", "protected string $view = 'filament.rota';"),
            page("Pages/Stock", "protected string $view = 'filament.stock';"),
            resource("Resources/ItemResource", pages="'index' => Pages\\ListItems::route('/')"),
            page("Resources/Pages/ListItems", base="Filament\\Resources\\Pages\\ListRecords"), parts,
            routes="Route::get('orders', \\App\\Livewire\\Orders::class);\n"
                   "Route::livewire('stock', \\App\\Filament\\Pages\\Stock::class);\n"
                   "Route::get('items', \\App\\Filament\\Resources\\Pages\\ListItems::class);\n"
                   "Route::get('setup', \\App\\Livewire\\Setup::class);\n"))
        self.assertEqual(data["unread_routes"], [])
        items = ["app/Filament/Resources/" + f for f in ("ItemResource.php", "Pages/ListItems.php")]
        self.assertEqual([(u.get("routes"), u["entries"], u["files"]) for u in data["units"]], [
            (["/admin/rota"], ["app/Filament/Pages/Rota.php"], [
                "app/Filament/Pages/Rota.php", "app/Livewire/Clock.php", VIEWS + "filament/rota.blade.php",
                VIEWS + "livewire/clock.blade.php"]),
            (["/items", "/admin/items"], items, items),
            (["/orders"], [VIEWS + "livewire/orders.blade.php"], [
                "app/Livewire/Orders.php", VIEWS + "layouts/app.blade.php", VIEWS + "livewire/orders.blade.php"]),
            (["/setup"], [VIEWS + "setup.blade.php"], ["app/Livewire/Setup.php", VIEWS + "setup.blade.php"]),
            (["/stock", "/admin/stock"], ["app/Filament/Pages/Stock.php"], [
                "app/Filament/Pages/Stock.php", VIEWS + "filament/stock.blade.php"]),
            (None, [], ["app/Livewire/Badge.php", PROVIDER % "Admin", VIEWS + "livewire/badge.blade.php"])])

    def test_a_dashboard_shows_the_widgets_of_its_panel_or_its_own(self):
        widget, dashboard = "Filament\\Widgets\\Widget", "Filament\\Pages\\Dashboard"
        own = "public function getWidgets(): array { return [\\App\\Filament\\Widgets\\Stock::class]; }"
        files = [php("Widgets/Sales", widget), php("Widgets/Stock", widget, "protected static bool $isDiscovered = false;"),
                 php("Extra", widget)]
        code = "return $panel->path('admin')->widgets([\\App\\Filament\\Extra::class])->discoverWidgets(in: " \
               "app_path('Filament/Widgets'), for: 'App\\Filament\\Widgets')%s;" % FOUND
        self.assertEqual(self.units(project(page("Pages/Home", base=dashboard), *files, code=code)), {
            "/admin": ["app/Filament/" + f for f in ("Extra.php", "Pages/Home.php", "Widgets/Sales.php")],
            "shared": ["app/Filament/Widgets/Stock.php", PROVIDER % "Admin"]})
        self.assertEqual(self.units(project(page("Pages/Home", own, dashboard), *files, code=code))["/admin"], [
            "app/Filament/" + f for f in ("Pages/Home.php", "Widgets/Stock.php")])
        for more in ("...parent::getWidgets()", "...\\Filament\\Facades\\Filament::getWidgets()", "...filament()->getWidgets()"):
            with self.subTest(more):
                self.assertEqual(self.units(project(page("Pages/Home", own.replace("[", "[%s, " % more), dashboard), *files,
                                                    code=code))["/admin"],
                                 ["app/Filament/" + f for f in ("Extra.php", "Pages/Home.php", "Widgets/Sales.php",
                                                                "Widgets/Stock.php")])

    def test_what_filament_does_not_find_in_a_folder_is_no_page(self):
        abstract = page("Pages/Frame")
        abstract = {k: v.replace("class", "abstract class") for k, v in abstract.items()}
        moved = {"app/Filament/Pages/Moved.php": page("Elsewhere/Moved")["app/Filament/Elsewhere/Moved.php"]}
        self.assertEqual(self.routes(project(
            page("Pages/Sales"), abstract, moved, page("Pages/Hidden", "protected static bool $isDiscovered = false;"),
            page("Pages/Account", base="Filament\\Auth\\Pages\\EditProfile"),
            page("Pages/Door", base="Filament\\Auth\\Pages\\Login"),
            page("Pages/Card", base="Filament\\Schemas\\Components\\Component"),
            page("Pages/Row", base="Illuminate\\Http\\Resources\\Json\\JsonResource"),
            page("Resources/Pages/ListOrders", base="Filament\\Resources\\Pages\\ListRecords"))), [["/admin/sales"]])

    def test_a_route_of_the_app_wins_over_a_page_at_its_address(self):
        files = project(page("Pages/Sales"), page("Pages/Stock"), {VIEWS + "sales.blade.php": "<p>Sales</p>\n"},
                        routes="Route::view('admin/sales', 'sales'); Route::redirect('admin/stock', '/');"
                               "Route::redirect(config('shop.old'), '/');")
        self.assertEqual(self.routes(files), [["/admin/sales"]])
        self.assertEqual(self.units(files)["/admin/sales"], [VIEWS + "sales.blade.php"])

    def test_the_routes_a_panel_registers_stand_below_its_path(self):
        code = "return $panel->path('admin')->tenant(Team::class)->routes(fn () => \\Route::view('terms', 'terms'))" \
               "->authenticatedTenantRoutes(function () { \\Route::view('plan', 'plan'); });"
        self.assertEqual(self.routes(project({VIEWS + v + ".blade.php": "<p>%s</p>\n" % v for v in ("terms", "plan")},
                                             code=code)), [["/admin/terms"], ["/admin/{tenant}/plan"]])

    def test_a_route_file_that_a_panel_loads_has_the_address_of_the_panel_only(self):
        files = {VIEWS + "extra.blade.php": "<p>Extra</p>\n",
                 "routes/panel.php": "<?php\n\\Route::view('extra', 'extra');\nrequire __DIR__ . '/more.php';\n",
                 "routes/more.php": "<?php\n\\Route::view('more', 'extra');\n"}
        for routes in ("base_path('routes/panel.php')", "fn () => require base_path('routes/panel.php')"):
            with self.subTest(routes):
                self.assertEqual(self.routes(project(files, code="return $panel->path('admin')->routes(%s);" % routes)),
                                 [["/admin/extra", "/admin/more"]])

    def test_what_cannot_be_read_is_listed_and_costs_itself_only(self):
        vendor = "Acme\\Logs\\Pages\\ListLogs"
        sales = resource("Resources/SaleResource", pages="'index' => ListRecords::route('/'), "
                                                         "'edit' => ListRecords::route(config('sales.edit'))")
        for name, part, missed in (
                ("a slug of a package", page("Pages/Logs", base=vendor), ("Logs", 4, "dynamic path")),
                ("a slug from the configuration", page("Pages/Logs", "protected static ?string $slug = PREFIX . 'x';"),
                 ("PREFIX . 'x'", 6, "dynamic path")),
                ("a cluster of a package", page("Pages/Logs", "protected static ?string $cluster = \\Acme\\Tools::class;"),
                 ("\\Acme\\Tools::class", 6, "dynamic path")),
                ("a resource whose pages are built", resource("Resources/LogResource", pages="...self::all()"),
                 ("/admin/logs", 5, "dynamic page")),
                ("a resource of a package", php("Resources/LogResource", "Acme\\Logs\\LogResource",
                                                "protected static ?string $slug = 'logs';"),
                 ("/admin/logs", 4, "dynamic page"))):
            with self.subTest(name):
                files = project(sales, part)
                self.assertCountEqual(self.missed(files), [missed, ("config('sales.edit')", 8, "dynamic path")])
                self.assertEqual([u for u in self.units(files) if u.startswith("/")], ["/admin/sales"])
        self.assertEqual(self.routes(project(page("Pages/Logs", "protected static ?string $slug = 'logs';", vendor))),
                         [["/admin/logs"]])
        self.assertEqual(self.missed(project(sales, page("Pages/Stock"), code="""
            return $panel->path(config('shop.path'))->resources(Shop::resources())
                ->discoverPages(in: module_path('Shop', 'Pages'), for: 'Shop\\\\Pages')%s;""" % FOUND)), [
            ("Shop::resources()", 7, "dynamic page"), ("module_path('Shop', 'Pages')", 8, "dynamic page"),
            ("stock", 4, "dynamic path"), ("sales", 5, "dynamic path")])
        self.assertEqual(self.missed(project(code="return $panel->login(config('shop.login'));")), [
            ("/login", 6, "dynamic page")])
        self.assertEqual(self.unread(project(code="return $panel->path('admin')->pages([\\Acme\\Logs::class]);")), [])

    def test_a_star_in_a_folder_keeps_the_letter_case(self):
        code = "return $panel->path('admin')->discoverPages(in: app_path('%s/Pages'), for: 'App\\*\\Pages');"
        self.assertEqual(self.routes(project(page("Pages/Sales"), code=code % "Fila*")), [["/admin/sales"]])
        self.assertEqual(self.routes(project(page("Pages/Sales"), code=code % "FILA*")), [])

    def test_code_made_to_never_end_leaves_the_pages_after_it(self):
        methods = """
            function loop(Panel $p) { $this->loop($p); $this->loop($p); }
            function grow(Panel $p, $x) { $this->grow($p, $x . 'a'); $this->grow($p, $x . 'b'); }
            function own(Panel $p) { $p->pages([\\App\\Filament\\Pages\\Sales::class]);"""
        data = self.inventory(project(page("Pages/Sales"), code="$this->loop($panel);\n$this->grow($panel, 'a');\n"
                                      "$this->own($panel);\nreturn $panel->path('admin');\n}" + methods))
        self.assertEqual([u.get("routes") for u in data["units"]], [["/admin/sales"], None])
        self.assertEqual([(r["route"], r["reason"]) for r in data["unread_routes"]], [
            ("$this->grow($p, $x . '%s')" % x, "dynamic page") for x in "ab"])
        data = self.inventory(project(resource("Resources/PostResource", """
            static function a($x) { return [...self::b($x . 'a'), ...self::b($x . 'b')]; }
            static function b($x) { return [...self::a($x), ...self::a($x . 'c')]; }
            static function real() { return ['real' => ListRecords::route('/real')]; }""",
                                               "...self::a('x'), ...self::real()")))
        self.assertEqual([u.get("routes") for u in data["units"]], [["/admin/posts/real"], None])
        self.assertTrue(data["unread_routes"])
        self.assertEqual({r["reason"] for r in data["unread_routes"]}, {"dynamic page"})

    def test_a_list_of_pages_made_to_never_end_leaves_the_page_after_it(self):
        def twice(line, n=60):
            return "".join(line % (i, i + 1, i + 1) for i in range(n))

        real, deep = "'real' => ListRecords::route('/real')", 3000
        for name, body, pages in (
                ("a property that names itself", "static $a = [...self::$a, ...self::$a];", "...self::$a, "),
                ("two that name each other", "static $a = [...self::$b, ...self::$b]; static $b = [...static::$a, ...self::$a];",
                 "...self::$a, "),
                ("properties", twice("static $a%d = [...self::$a%d, ...self::$a%d];\n"), "...self::$a0, "),
                ("conditions on lists", "", "]; }\nstatic function getPages(): array { %s return [...$a0, " % twice(
                    "$a%d = $c ? $a%d : [...$a%d];\n")),
                ("conditions on pages", "", "]; }\nstatic function getPages(): array { %s return ['a' => $a0, " % twice(
                    "$a%d = $c ? $a%d : $a%d;\n")),
                ("conditions in one another", "", "...%s[]%s, " % ("($c ? [] : " * deep, ")" * deep)),
                ("conditions around a page", "", "'a' => %snull%s, " % ("($c ? null : " * deep, ")" * deep)),
                ("methods with conditions", twice("static function m%d($x) { return $c ? self::m%d($x . 'a') : self::m%d($x . 'b'); }\n"),
                 "...self::m0('x'), "),
                ("a long list", "", "%s" % "".join("'p%d' => ListRecords::route('/p%d'), " % (i, i) for i in range(9000))),
                ("many variables", "", "]; }\nstatic function getPages(): array { %s return [%s" % (
                    "".join("$a%d = []; $a%d['x'] = $c;\n" % (i, i) for i in range(6000)),
                    "".join("...$a%d, " % i for i in range(6000)))),
                ("a long method", "static function m($x) { %s return []; }\n" % ("$b = 1; " * 20000),
                 "%s" % "".join("...self::m(%d), " % i for i in range(3000))),
                ("lists in one another", "", "...%s%s, " % ("[..." * deep, "]" * deep))):
            with self.subTest(name):
                start = time.monotonic()
                data = self.inventory(project(resource("Resources/PostResource", body, pages + real)))
                self.assertLess(time.monotonic() - start, 10)
                if name == "a long list":  # the array has no room for the page, which is then among the unread
                    self.assertIn(real, [r["route"] for r in data["unread_routes"]])
                else:
                    self.assertIn("/admin/posts/real", [r for u in data["units"] for r in u.get("routes", ())])
                self.assertEqual(bool(data["unread_routes"]), name not in (
                    "a property that names itself", "two that name each other", "a long method"))

    def test_a_panel_leads_to_nothing_outside_the_project_and_comes_to_an_end(self):
        folder = self.folder({"outside/Orders.php": "<?php\n"})
        code = "return $panel%s;" % "".join("->discoverPages(in: %s, for: 'App')->pages('%s')" % (
            json.dumps(path), path) for path in outside(folder))
        for name, text in project(page("Pages/Sales"), code=code).items():
            os.makedirs(os.path.dirname(os.path.join(folder, "project", name)), exist_ok=True)
            with open(os.path.join(folder, "project", name), "w", encoding="utf-8") as f:
                f.write(text)
        self.assertEqual(self.asked_outside(os.path.join(folder, "project")), [])
        above = "protected static ?string $parentResource = \\App\\Filament\\Resources\\%sResource::class;"
        code = "$this->panel($panel);\n$this->more($panel);\n$this->more($panel->path('admin'));\nreturn $panel%s;\n}\n" \
               "function more(Panel $panel) { $this->panel($panel); $this->more($panel); $this->panel($panel);" % FOUND
        data = self.inventory(project(
            resource("Resources/OrderResource", above % "Item"), resource("Resources/ItemResource", above % "Order"),
            page("Pages/Sales"), page("Pages/A", base="App\\Filament\\Pages\\B"),
            page("Pages/B", base="App\\Filament\\Pages\\A"), code=code))
        self.assertEqual([u["routes"] for u in data["units"] if u["kind"] == "route"], [["/admin/sales"]])
        self.assertEqual({r["reason"] for r in data["unread_routes"]}, {"dynamic path"})


if __name__ == "__main__":
    unittest.main()
