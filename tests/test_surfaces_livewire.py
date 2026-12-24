"""A component of Livewire is a surface when a route shows it, and belongs to its page when a template embeds it: the
whole inventory of a fixture app, then each way to name a component and to find its files.
Run: python -m unittest discover -s tests"""
import json
import os
import unittest

from surfaces_project import ROOT, SurfacesProject, outside
from test_surfaces_blade import blade
from test_surfaces_laravel import VIEWS, app

APP = os.path.join(ROOT, "tests", "fixtures", "design", "platforms", "laravel-livewire")
CLASSES = "app/Livewire/"
SINGLE = "<?php\n\nuse Livewire\\Component;\n\nnew class extends Component {}; ?>\n\n<p>One file</p>\n"
PART = "<?php\n\nuse Livewire\\Component;\n\nnew class extends Component {};\n"
PROVIDER = """<?php
namespace App\\Providers;
use Livewire\\Livewire;
use Livewire\\Volt\\Volt;
class AppServiceProvider extends \\Illuminate\\Support\\ServiceProvider { public function boot() { %s } }
"""


def component(name, body="", more="", parent="Component"):
    """A component's class, its namespace the folders of name below App."""
    folders, _, short = ("App/" + name).replace("/", "\\").rpartition("\\")
    return "<?php\nnamespace %s;\nuse Livewire\\Component;\n%sclass %s extends %s\n{\n%s\n}\n" % (
        folders, more, short, parent, body)


def livewire(version, **packages):
    """The composer.json of a project with a version of Livewire."""
    return json.dumps({"require": {"laravel/framework": "^12.0", "livewire/livewire": version, **packages},
                       "autoload": {"psr-4": {"App\\": "app/"}}})


def provider(code):
    return {"app/Providers/AppServiceProvider.php": PROVIDER % code}


def config(**keys):
    return {"config/livewire.php": "<?php\nreturn [\n%s\n];\n" % "\n".join("'%s' => %s," % k for k in keys.items())}


class LivewirePages(SurfacesProject):
    maxDiff = None

    def test_a_component_is_a_surface_as_a_page_and_belongs_to_its_page_when_embedded(self):
        # `/bookings` has its view by convention, `/bookings/{booking}` names it, and the two link to each other
        data = self.inventory(APP)
        self.assertEqual((data["framework"], data["fallback"]), ("laravel", None))
        self.assertEqual({u["unit"]: (u["entries"], u["files"]) for u in data["units"]}, {
            "/": ([VIEWS + "home.blade.php"], [
                CLASSES + "OpeningHours/DayRow.php", CLASSES + "OpeningHours/WeekTable.php",
                VIEWS + "home.blade.php", VIEWS + "livewire/opening-hours/day-row.blade.php",
                VIEWS + "livewire/opening-hours/week-table.blade.php"]),
            "/bookings": ([VIEWS + "livewire/bookings.blade.php"], [
                CLASSES + "Bookings/Index.php", VIEWS + "bookings/filters.blade.php",
                VIEWS + "livewire/bookings.blade.php"]),
            "/bookings/{booking}": ([VIEWS + "bookings/details.blade.php"], [
                CLASSES + "Bookings/ShowBooking.php", VIEWS + "bookings/details.blade.php",
                VIEWS + "components/booking-steps.blade.php"]),
            "/calendar": ([VIEWS + "pages/⚡calendar/calendar.blade.php"], [
                VIEWS + "components/calendar-legend.blade.php", VIEWS + "pages/⚡calendar/calendar.blade.php",
                VIEWS + "pages/⚡calendar/calendar.css", VIEWS + "pages/⚡calendar/calendar.js",
                VIEWS + "pages/⚡calendar/calendar.php"]),
            "/reviews": ([VIEWS + "volt/reviews/all-reviews.blade.php"], [VIEWS + "volt/reviews/all-reviews.blade.php"]),
            "/settings": ([VIEWS + "pages/settings/profile.blade.php"], [
                VIEWS + "pages/settings/frame.blade.php", VIEWS + "pages/settings/profile.blade.php",
                VIEWS + "pages/settings/⚡delete-account.blade.php"]),
            "shared": ([], [
                CLASSES + "NewsletterForm.php", CLASSES + "OldBanner.php", "app/Providers/VoltServiceProvider.php",
                VIEWS + "components/field.blade.php", VIEWS + "layouts/app.blade.php",
                VIEWS + "layouts/navigation.blade.php", VIEWS + "layouts/plain.blade.php",
                VIEWS + "livewire/newsletter-form.blade.php", VIEWS + "livewire/old-banner.blade.php",
                VIEWS + "pages/archive.blade.php", "routes/web.php"])})
        self.assertEqual(data["units"][-1]["unreached"], [
            CLASSES + "OldBanner.php", "app/Providers/VoltServiceProvider.php", VIEWS + "livewire/old-banner.blade.php",
            VIEWS + "pages/archive.blade.php", "routes/web.php"])
        self.assertEqual(data["unread_routes"], [
            {"route": "/plans/{plan}", "file": "routes/web.php", "line": 18, "reason": "dynamic page"}])

    def reached(self, home, more):
        """The files the one page of an app reaches besides its template: home, the text of that template."""
        page, *_ = self.inventory({**app("Route::view('/', 'home');"), VIEWS + "home.blade.php": home, **more})["units"]
        return [f for f in page["files"] if f != VIEWS + "home.blade.php"]

    def test_an_embedded_component_is_found_by_its_name(self):
        chart = component("Livewire/Admin/SalesChart")
        admin = VIEWS + "livewire/admin/"
        for name, home, files, more in (
                ("a class in a folder", "<livewire:admin.sales-chart :a=\"$b->c\" />", {
                    CLASSES + "Admin/SalesChart.php": chart, admin + "sales-chart.blade.php": "<i></i>"}, {}),
                ("the form with a dash", "<livewire-admin.sales-chart></livewire-admin.sales-chart>", {
                    CLASSES + "Admin/SalesChart.php": chart, admin + "sales-chart.blade.php": "<i></i>"}, {}),
                ("a slash", "@livewire('admin/sales-chart', ['a' => 1], key('b'))", {
                    CLASSES + "Admin/SalesChart.php": chart, admin + "sales-chart.blade.php": "<i></i>"}, {}),
                ("a class", "@livewire(\\App\\Livewire\\Admin\\SalesChart::class)", {
                    CLASSES + "Admin/SalesChart.php": chart, admin + "sales-chart.blade.php": "<i></i>"}, {}),
                ("a name in an attribute", "<livewire:is :a=\"$b > 1\" component=\"admin.sales-chart\" />", {
                    CLASSES + "Admin/SalesChart.php": chart, admin + "sales-chart.blade.php": "<i></i>"}, {}),
                ("either of two", "@livewire($a ? 'x' : 'y')", {
                    VIEWS + "livewire/x.blade.php": SINGLE, VIEWS + "livewire/y.blade.php": SINGLE}, {}),
                ("an index class", "<livewire:orders />", {
                    CLASSES + "Orders/Index.php": component("Livewire/Orders/Index"),
                    VIEWS + "livewire/orders.blade.php": "<i></i>"}, {}),
                ("a class named as its folder", "<livewire:orders />", {
                    CLASSES + "Orders/Orders.php": component("Livewire/Orders/Orders"),
                    VIEWS + "livewire/orders/orders.blade.php": "<i></i>"}, {}),
                ("a name with capitals in a row", "<livewire:git-hub-u-r-l />", {
                    CLASSES + "GitHubURL.php": component("Livewire/GitHubURL"),
                    VIEWS + "livewire/git-hub-u-r-l.blade.php": "<i></i>"}, {}),
                ("a class under a name of its own", "<livewire:chart />", {
                    "app/Charts/Sales.php": component("Charts/Sales"), VIEWS + "livewire/chart.blade.php": "<i></i>"},
                 provider("Livewire::component('chart', \\App\\Charts\\Sales::class);")),
                ("a class in a namespace of its own", "<livewire:shop::sales-chart />", {
                    "app/Shop/SalesChart.php": component("Shop/SalesChart", "function render() { return view('x'); }"),
                    VIEWS + "x.blade.php": "<i></i>"},
                 provider("Livewire::addNamespace('shop', classNamespace: 'App\\\\Shop');")),
                ("a file in a namespace", "<livewire:pages::a.b />", {VIEWS + "pages/a/b.blade.php": SINGLE}, {}),
                ("a file in a namespace of its own", "<livewire:shop::a />", {"resources/shop/a.blade.php": SINGLE},
                 provider("Livewire::addNamespace('shop', viewPath: resource_path('shop'));")),
                ("a file in a namespace given by name", "<livewire:shop::a />", {"resources/shop/a.blade.php": SINGLE},
                 provider("Livewire::addNamespace(namespace: 'shop', viewPath: resource_path('shop'));")),
                ("a class in a namespace given by name", "<livewire:shop::sales-chart />", {
                    "app/Shop/SalesChart.php": component("Shop/SalesChart", "function render() { return view('x'); }"),
                    VIEWS + "x.blade.php": "<i></i>"},
                 provider("Livewire::addNamespace(namespace: 'shop', classNamespace: 'App\\\\Shop');")),
                ("a file in a place of its own", "<livewire:a />", {"resources/shop/a.blade.php": SINGLE},
                 provider("Livewire::addLocation(resource_path('shop'));")),
                ("a file under a name of its own", "<livewire:a />", {"resources/shop/b.blade.php": SINGLE},
                 provider("Livewire::addComponent('a', viewPath: resource_path('shop/b.blade.php'));")),
                ("one file", "<livewire:a.b />", {VIEWS + "components/a/b.blade.php": SINGLE}, {}),
                ("one file with a bolt", "<livewire:a.b />", {VIEWS + "livewire/a/\u26a1b.blade.php": SINGLE}, {}),
                ("one file with a bolt drawn as a picture", "<livewire:b />", {
                    VIEWS + "livewire/\u26a1\ufe0fb.blade.php": SINGLE}, {}),
                ("the index file of a folder", "<livewire:b />", {VIEWS + "livewire/b/\u26a1index.blade.php": SINGLE}, {}),
                ("a file named as its folder", "<livewire:b />", {VIEWS + "livewire/b/b.blade.php": SINGLE}, {}),
                ("a folder", "<livewire:a.b />", {
                    VIEWS + "livewire/a/b/b.php": PART, VIEWS + "livewire/a/b/b.blade.php": "<i></i>",
                    VIEWS + "livewire/a/b/b.global.css": "p { margin: 0 }"}, {}),
                ("the index folder of a folder", "<livewire:b />", {
                    VIEWS + "components/b/\u26a1index/index.php": PART,
                    VIEWS + "components/b/\u26a1index/index.blade.php": "<i></i>"}, {}),
                ("in the template of a class", "<livewire:a />", {
                    CLASSES + "A.php": component("Livewire/A", "function render() { return '<b><livewire:b /></b>'; }"),
                    VIEWS + "livewire/b.blade.php": SINGLE}, {})):
            with self.subTest(name):
                self.assertEqual(self.reached(home, {**files, **more}), sorted(files))

    def test_what_names_no_component_of_the_project_adds_nothing(self):
        for home in ("<livewire:gone />", "@livewire('gone')", "@livewire($a)", "@livewire()", "<livewire:x{{ $a }} />",
                     "@livewire(\\App\\Gone::class)", "<livewire:is component=\"x.{{ $a }}\" />", "<livewire:is :component=\"$x\" />",
                     "<livewire:styles /><livewire:scripts /><livewire:slot name=\"x\">a</livewire:slot>",
                     "{{-- <livewire:x /> @livewire('x') --}}", "@verbatim <livewire:x /> @endverbatim",
                     "<livewire:flux::x />", "<livewire:plain />", "<livewire:is is=\"", "<p>livewire:x</p>"):
            with self.subTest(home):
                self.assertEqual(self.reached(home, {VIEWS + "livewire/x.blade.php": SINGLE,
                                                     VIEWS + "livewire/plain.blade.php": "<?php $a = 1 ?><p>Plain</p>"}), [])

    def test_a_class_wins_over_a_folder_that_wins_over_a_file(self):
        files = [CLASSES + "A.php", VIEWS + "livewire/a.blade.php"]
        folder = [VIEWS + "livewire/a/a.blade.php", VIEWS + "livewire/a/a.php"]
        project = {**dict.fromkeys([VIEWS + "livewire/a.blade.php", VIEWS + "livewire/\u26a1a.blade.php"], SINGLE),
                   folder[0]: "<i></i>", folder[1]: PART}
        self.assertEqual(self.reached("<livewire:a />", {**project, files[0]: component("Livewire/A")}), files)
        self.assertEqual(self.reached("<livewire:a />", project), folder)
        del project[folder[1]]
        self.assertEqual(self.reached("<livewire:a />", project), [VIEWS + "livewire/\u26a1a.blade.php"])

    def test_the_code_of_a_component_in_one_file_leads_where_a_class_does(self):
        code = "<?php\nuse App\\Livewire\\Forms\\PostForm;\nuse Livewire\\Component;\nnew #[A] class extends Component {\n" \
               "const LIST = '%s';\npublic PostForm $form;\nfunction placeholder() { return view(self::LIST); }\n}; ?>\n<i></i>\n"
        form = {CLASSES + "Forms/PostForm.php": component("Livewire/Forms/PostForm", parent="\\Livewire\\Form")}
        files = {VIEWS + "livewire/a.blade.php": code % "x", VIEWS + "livewire/b.blade.php": code % "y", **form,
                 **blade(x="<i></i>", y="<i></i>")}
        self.assertEqual(self.reached("<livewire:a /><livewire:b />", files), sorted(files))

    def pages(self, routes, more):
        """{surface: its files}, with nothing unread."""
        data = self.inventory({**app(routes), **more})
        self.assertEqual(data["unread_routes"], [])
        return {u["unit"]: u["files"] for u in data["units"] if u["kind"] == "route"}

    def test_a_route_leads_to_a_component_however_it_names_it(self):
        x, files = {CLASSES + "X.php": component("Livewire/X")}, [CLASSES + "X.php", VIEWS + "livewire/x.blade.php"]
        view, name = {VIEWS + "livewire/x.blade.php": "<i></i>"}, "\\App\\Livewire\\X::class"
        for route in ("Route::livewire('a', %s);" % name, "Route::livewire('a', 'x');", "Route::get('a', %s);" % name,
                      "Route::get('a', [%s, '__invoke']);" % name, "Route::get('a', 'App\\Livewire\\X');",
                      "Route::livewire(component: 'x', uri: 'a')->middleware('auth');",
                      "Route::prefix('a')->group(function () { Route::livewire('/', 'x'); });",
                      "Route::any('a', ['uses' => %s, 'as' => 'a']);" % name,
                      "\\Livewire\\Volt\\Volt::route('a', 'x');"):
            with self.subTest(route):
                self.assertEqual(self.pages(route, {**x, **view}), {"/a": files})

    def test_a_component_shows_its_view_however_it_gives_it(self):
        y, file = blade(y="<i></i>"), CLASSES + "Orders/ListOrders.php"
        conventional = {VIEWS + "livewire/orders/list-orders.blade.php": "<i></i>"}
        for name, cls, more, files in (
                ("the convention", component("Livewire/Orders/ListOrders"), conventional, [*conventional]),
                ("a view", component("Livewire/Orders/ListOrders", "function render() { return view('y', ['a' => 1])->title('A'); }"),
                 y, [*y]),
                ("the name of a view", component("Livewire/Orders/ListOrders", "function render() { return 'y'; }"), y, [*y]),
                ("a view where the components are", component("Livewire/Orders/ListOrders", "function render() { return view('z'); }"),
                 blade(livewire__z="<i></i>"), [VIEWS + "livewire/z.blade.php"]),
                ("a template in the class", component("Livewire/Orders/ListOrders", "function render() { return <<<'HTML'\n<b></b>\n"
                                                      "HTML; }"), {}, []),
                ("its parent", component("Livewire/Orders/ListOrders", parent="\\App\\Support\\Lists"),
                 {**y, "app/Support/Lists.php": component("Support/Lists", "function render() { return view('y'); }")},
                 ["app/Support/Lists.php", *y]),
                ("a property that its package reads", component(
                    "Livewire/Orders/ListOrders", "protected string $view = 'y';", parent="\\Filament\\Pages\\SimplePage"), y, [*y])):
            with self.subTest(name):
                self.assertEqual(self.pages("Route::get('a', \\App\\Livewire\\Orders\\ListOrders::class);", {file: cls, **more}),
                                 {"/a": sorted([file, *files])})

    def test_a_view_named_after_what_a_component_holds_is_one_of_several(self):
        view = "function render() { return view('step-' . $this->step); }"
        for name, body, read in (
                ("a public property", "public int $step = 1;\n" + view, False),
                ("one that a method sets", "protected $step = 1;\nfunction next() { $this->step++; }\n" + view, False),
                ("one that a method assigns", "private $step = 1;\nfunction go($n) { $this->step = $n; }\n" + view, False),
                ("one that nothing changes", "protected $step = 1;\nfunction is() { return $this->step == 1; }\n" + view, True)):
            with self.subTest(name):
                data = self.inventory({**app("Route::get('a', \\App\\Livewire\\X::class);"), **blade(**{
                    "step-1": "<i></i>", "step-2": "<i></i>"}), CLASSES + "X.php": component("Livewire/X", body)})
                self.assertEqual([u["entries"] for u in data["units"] if u["kind"] == "route"], [[VIEWS + "step-1.blade.php"]])
                self.assertEqual([(r["route"], r["reason"]) for r in data["unread_routes"]],
                                 [] if read else [("/a", "dynamic page")])

    def test_the_layout_of_a_page_is_not_that_of_a_page_which_embeds_it(self):
        layouts = blade(layouts__app="<i></i>", layouts__admin="<i></i>")
        form = component("Livewire/Form", "function render() { return view('livewire.form')->layout('layouts.admin'); }")
        units = self.pages("Route::view('/', 'home'); Route::get('form', \\App\\Livewire\\Form::class);", {
            **layouts, CLASSES + "Form.php": form, **blade(home="<livewire:form />", livewire__form="<i></i>")})
        self.assertEqual(units, {"/": [VIEWS + "home.blade.php"],
                                 "/form": [VIEWS + "layouts/admin.blade.php", VIEWS + "livewire/form.blade.php"]})

    def test_a_page_is_drawn_in_its_layout_and_an_embedded_component_is_not(self):
        layouts = blade(a="<i></i>", layouts__app="<i></i>", components__layouts__app="<i></i>")
        a, new, old = (VIEWS + name + ".blade.php" for name in ("a", "layouts/app", "components/layouts/app"))
        attribute = "#[\\Livewire\\Attributes\\Layout('a')]"
        view = "function render() { return view('livewire.x')%s; }"
        for name, cls, more, layout in (
                ("an attribute", component("Livewire/X", more=attribute + "\n"), {}, a),
                ("an attribute with a name", component("Livewire/X", more=attribute.replace("'a'", "name: 'a'") + "\n"), {}, a),
                ("a call with a name", component("Livewire/X", view % "->layout(params: ['b' => 1], view: 'a')"), {}, a),
                ("an attribute of its method", component("Livewire/X", attribute + "\n" + view % ""), {}, a),
                ("an attribute, not a call", component("Livewire/X", view % "->layout('layouts.app')", attribute), {}, a),
                ("a call", component("Livewire/X", view % "->layout('a', ['b' => 1])"), {}, a),
                ("the call of Laravel's older layouts", component("Livewire/X", view % "->extends('a')->section('b')"), {}, a),
                ("a class", component("Livewire/X", view % "->layout(\\App\\View\\Components\\Shell::class)"), {
                    "app/View/Components/Shell.php": component("View/Components/Shell", "function render() { return view('a'); }",
                                                               parent="\\Illuminate\\View\\Component")},
                 "app/View/Components/Shell.php"),
                ("nothing", component("Livewire/X"), {}, new), ("nothing, in version 4", component("Livewire/X"), {
                    "composer.json": livewire("^4.0")}, new),
                ("nothing, in version 3", component("Livewire/X"), {"composer.json": livewire("^3.5.6")}, old),
                ("nothing, in the version that is installed", component("Livewire/X"), {
                    "composer.json": livewire("^3.0|^4.0"), "composer.lock": json.dumps({"packages": [
                        {"name": "a/b", "version": "v4.0.0"}, {"name": "livewire/livewire", "version": "v3.6.4"}]})}, old),
                ("nothing, in the version that Filament 4 brings", component("Livewire/X"), {
                    "composer.json": livewire("", **{"filament/filament": "^4.0"}).replace('"livewire/livewire": "", ', "")}, old),
                ("nothing, in the version that Filament 5 brings", component("Livewire/X"), {
                    "composer.json": livewire("", **{"filament/filament": "^5.0"}).replace('"livewire/livewire": "", ', "")}, new),
                ("nothing, in version 2", component("Livewire/X"), {
                    "composer.json": livewire("^2.12"), **config(class_namespace="'App\\\\Livewire'")}, new),
                ("its configuration", component("Livewire/X"), config(component_layout="'a'"), a),
                ("the configuration of version 3", component("Livewire/X"), {
                    "composer.json": livewire("^3.5"), **config(layout="'a'")}, a)):
            with self.subTest(name):
                project = {**layouts, CLASSES + "X.php": cls, VIEWS + "livewire/x.blade.php": "<i></i>", **more}
                files = self.pages("Route::get('x', \\App\\Livewire\\X::class);", project)["/x"]
                self.assertEqual([f for f in (a, new, old, "app/View/Components/Shell.php") if f in files],
                                 [a, layout] if "Shell" in layout else [layout])
                if "Shell" not in layout:  # a class that the code names is followed
                    self.assertEqual(self.reached("<livewire:x />", project), [CLASSES + "X.php", VIEWS + "livewire/x.blade.php"])

    def test_the_configuration_says_where_components_are(self):
        for name, routes, more, files in (
                ("classes and their views", "Route::livewire('a', 'b');", {
                    **config(class_namespace="'App\\\\Ui'", view_path="resource_path('ui')"), "app/Ui/B.php": component("Ui/B")},
                 ["app/Ui/B.php", "resources/ui/b.blade.php"]),
                ("files", "Route::livewire('a', 'b');", config(component_locations="[resource_path('ui')]"),
                 ["resources/ui/b.blade.php"]),
                ("a namespace", "Route::livewire('a', 'ui::b');", config(component_namespaces="['ui' => base_path('resources/ui')]"),
                 ["resources/ui/b.blade.php"]),
                ("the classes of version 2", "Route::get('a', \\App\\Http\\Livewire\\B::class);", {
                    "composer.json": livewire("^2.0"), "app/Http/Livewire/B.php": component("Http/Livewire/B"),
                    VIEWS + "livewire/b.blade.php": "<i></i>"}, ["app/Http/Livewire/B.php", VIEWS + "livewire/b.blade.php"])):
            with self.subTest(name):
                self.assertEqual(self.pages(routes, {"resources/ui/b.blade.php": SINGLE, **more}), {"/a": files})

    def test_volt_looks_in_the_folders_that_it_is_given(self):
        code = "<?php\nuse function Livewire\\Volt\\{state, layout as frame};\nframe('shell');\n?>\n<i></i>\n"
        for name, folder, text, more in (
                ("its own", "livewire", code, {}), ("its other", "pages", code, {}), ("a class", "livewire", SINGLE, {}),
                ("one that is given", "volt", code, provider("Volt::mount(resource_path('views/volt'));"))):
            with self.subTest(name):
                file, shell = VIEWS + folder + "/a/b.blade.php", VIEWS + ("layouts/app" if text == SINGLE else "shell") + ".blade.php"
                self.assertEqual(self.pages("Livewire\\Volt\\Volt::route('a', 'a.b');", {
                    "composer.json": livewire("^3.0", **{"livewire/volt": "^1.0"}), file: text, **more,
                    shell: "<i></i>"}), {"/a": sorted([file] + ([shell] if text == code else []))})

    def test_a_page_that_names_another_to_link_to_it_does_not_hold_it(self):
        link = "function go() { return $this->redirect(\\App\\Livewire\\%s::class); }"
        self.assertEqual(self.pages(
            "Route::get('a', \\App\\Livewire\\A::class); Route::livewire('b', 'b'); Route::livewire('c', 'c');", {
                CLASSES + "A.php": component("Livewire/A", link % "B"), CLASSES + "B.php": component("Livewire/B", link % "A"),
                VIEWS + "livewire/c.blade.php": SINGLE.replace("{}", "{ %s }" % link % "A"),
                **blade(livewire__a="<i></i>", livewire__b="<i></i>")}),
            {"/a": [CLASSES + "A.php", VIEWS + "livewire/a.blade.php"],
             "/b": [CLASSES + "B.php", VIEWS + "livewire/b.blade.php"], "/c": [VIEWS + "livewire/c.blade.php"]})

    def test_a_component_that_cannot_be_read_is_listed_with_its_reason(self):
        for route, more, reason in (
                ("Route::livewire('a', 'gone');", {}, "page not found"),
                ("Route::livewire('a', \\Shop\\Cart::class);", {}, "handler not found"),
                ("Route::get('a', \\Shop\\Cart::class);", {}, "handler not found"),
                ("Route::livewire('a', $name);", {}, "dynamic page"),
                ("Route::livewire('a', new class extends Component {});", {}, "dynamic page"),
                ("Volt::route('a', 'gone');", {}, "page not found"),
                ("Route::get('a', \\App\\Livewire\\X::class);", {CLASSES + "X.php": component("Livewire/X")}, "page not found"),
                ("Route::livewire('a', 'x');", {CLASSES + "X.php": component(
                    "Livewire/X", "function render() { return view($this->view()); }")}, "dynamic page"),
                ("Route::livewire(config('a.b'), 'x');", {CLASSES + "X.php": component("Livewire/X")}, "dynamic path"),
                ("Route::get('a', \\App\\Http\\Controllers\\X::class);", {"app/Http/Controllers/X.php": component(
                    "Http/Controllers/X", parent="\\Illuminate\\Routing\\Controller")}, "handler not found")):
            with self.subTest(route):
                self.assertEqual([r[3] for r in self.unread({
                    **app(route.replace("Volt::", "\\Livewire\\Volt\\Volt::"), "home"), **more})], [reason])

    def test_no_path_of_livewire_leads_out_of_the_project(self):
        folder = self.folder({"outside/a.blade.php": SINGLE, "outside/a/a.php": PART, "outside/a/a.blade.php": "<i></i>"})
        for path in outside(folder):
            text = "'%s'" % path.replace("\\", "\\\\")
            with self.subTest(path):
                project = {**app("Route::livewire('a', 'a'); Route::livewire('b', 'x::a'); Route::livewire('c', 'c');"
                                 "Route::livewire('d', %s);" % text),
                           **config(component_locations="[%s, base_path(%s)]" % (text, text), view_path=text,
                                    component_namespaces="['x' => base_path(%s)]" % text),
                           **provider("Livewire::addLocation(base_path(%s)); Volt::mount([base_path(%s)]); "
                                      "Livewire::addComponent('c', base_path(%s));" % ((text,) * 3))}
                place = os.path.join(folder, "project")
                for name, code in project.items():
                    os.makedirs(os.path.dirname(os.path.join(place, name)), exist_ok=True)
                    with open(os.path.join(place, name), "w", encoding="utf-8") as f:
                        f.write(code)
                self.assertEqual(self.asked_outside(place), [])

    def test_components_made_to_never_end_are_read_to_a_limit(self):
        deep = 20000
        for name, home, more in (
                ("open tags", "<livewire:is " * deep, {}), ("open quotes", "<livewire:is a=\"'" * deep, {}),
                ("attributes", "<livewire:is " + "component=" * deep, {}), ("dots", "<livewire:" + "a." * deep + " />", {}),
                ("a component in itself", "<livewire:a />", {VIEWS + "livewire/a.blade.php": SINGLE + "<livewire:a />"}),
                ("open attributes of a class", "<livewire:a />", {VIEWS + "livewire/a.blade.php": "<?php new " + "#[a" * deep}),
                ("many places", "".join("<livewire:c%d />" % i for i in range(2000)), {
                    **provider("Livewire::addLocation(resource_path('a'));" * 5000)})):
            with self.subTest(name):
                self.assertEqual(self.reached(home, more), [f for f in more if name == "a component in itself"])


if __name__ == "__main__":
    unittest.main()
