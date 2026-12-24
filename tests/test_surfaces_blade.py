"""A Laravel page owns the layouts, includes, components and scripts that only it reaches: the whole inventory of a small
shop, then each form a template or a class names another file in. Run: python -m unittest discover -s tests"""
import unittest

from surfaces_project import SurfacesProject
from test_surfaces_laravel import VIEWS, app

COMPONENTS = "app/View/Components/"


def component(name, body, more=""):
    """A view component's class, its namespace the folders of name."""
    folders, _, short = name.replace("/", "\\").rpartition("\\")
    return "<?php\nnamespace App\\View\\Components%s;\n%suse Illuminate\\View\\Component;\n" \
           "class %s extends Component\n{\n%s\n}\n" % ("\\" + folders if folders else "", more, short, body)


def render(view):
    return "public function render() { return view('%s'); }" % view


def blade(**texts):
    return {VIEWS + name.replace("__", "/") + ".blade.php": text for name, text in texts.items()}


class BladePages(SurfacesProject):
    maxDiff = None

    def reached(self, home, **more):
        """The files the one page of an app reaches besides its template: home, the text of that template."""
        project = {**app("Route::view('/', 'home');"), VIEWS + "home.blade.php": home, **more}
        page, *shared = self.inventory(project)["units"]
        self.assertEqual([u["unreached"] for u in shared], [u["files"] for u in shared])
        return [f for f in page["files"] if f != VIEWS + "home.blade.php"]

    def test_a_page_owns_what_only_it_reaches_and_shared_holds_the_rest(self):
        views = {
            "home": "@extends('layouts.app')\n@section('content')\n@include('home.hero')\n<x-price-list />\n@endsection\n",
            "orders": "@extends('layouts.app')\n<x-button>Pay</x-button>\n@include('orders.row')\n",
            "about": "@extends('layouts.app')\n{{-- @include('home.hero') <x-price-list /> --}}\n<x-button>Call</x-button>\n",
            "layouts/app": "@vite(['resources/css/app.css', 'resources/js/app.js'])\n@include('layouts.menu')\n",
            "layouts/menu": "<nav>Menu</nav>\n", "home/hero": "<h1>Bicycles</h1>\n",
            "orders/row": "<x-button>Open</x-button>\n@include('orders.row')\n", "old": "@include('old.part')\n",
            "old/part": "<p>Old</p>\n", "components/button": "<button>{{ $slot }}</button>\n",
            "components/price-list": "<ul><x-price-list.row /></ul>\n", "components/price-list/row": "<li>1</li>\n"}
        data = self.inventory(app(
            "Route::view('/', 'home'); Route::view('orders', 'orders'); Route::view('about', 'about');", **{
                **{VIEWS + name + ".blade.php": text for name, text in views.items()},
                COMPONENTS + "PriceList.php": component("PriceList", render("components.price-list")),
                "resources/css/app.css": "@import './base.css';\n", "resources/css/base.css": "p { margin: 0 }\n",
                "resources/js/app.js": "import './menu'\n", "resources/js/menu.js": "export default 1\n",
                "resources/js/old.js": "import './menu'\n"}))
        files = {u["unit"]: u["files"] for u in data["units"]}
        self.assertEqual(files, {
            "/": [COMPONENTS + "PriceList.php", *(VIEWS + v + ".blade.php" for v in (
                "components/price-list", "components/price-list/row", "home", "home/hero"))],
            "/about": [VIEWS + "about.blade.php"],
            "/orders": [VIEWS + "orders.blade.php", VIEWS + "orders/row.blade.php"],
            "shared": ["resources/css/app.css", "resources/css/base.css", "resources/js/app.js", "resources/js/menu.js",
                       "resources/js/old.js", *(VIEWS + v + ".blade.php" for v in (
                           "components/button", "layouts/app", "layouts/menu", "old", "old/part"))]})
        self.assertEqual(data["units"][-1]["unreached"], [
            "resources/js/old.js", VIEWS + "old.blade.php", VIEWS + "old/part.blade.php"])
        self.assertEqual(data["unread_routes"], [])

    def test_the_page_of_a_route_is_the_view_that_holds_its_others(self):
        # the first view its handler returns is a part of the page, sent alone to a request from a script
        self.assertEqual(self.units(app(
            "Route::get('vault', fn () => request('part') ? view('list') : view('vault'));\n"
            "Route::get('vault/new', fn () => view('vault', ['open' => true]));", **{
                VIEWS + "vault.blade.php": "@include('panel')\n", VIEWS + "panel.blade.php": "@include('list')\n",
                VIEWS + "list.blade.php": "<ul></ul>\n"})),
            {"/vault": [VIEWS + v + ".blade.php" for v in ("list", "panel", "vault")]})

    def test_a_directive_that_names_a_view_leads_to_its_template(self):
        x = [VIEWS + "x.blade.php"]
        y = [VIEWS + "y.blade.php"]
        for home, files in (
                ("@extends('x')", x), ("@component('x') a @endcomponent", x), ("@include('x', ['a' => 1])", x),
                ("@includeIf('x')", x), ("@includeIsolated('x')", x), ("@includeWhen($a->b(1, 2), 'x')", x),
                ("@includeUnless($a, 'x', ['y'])", x), ("@each('x', $rows, 'row')", x),
                ("@each('x', $rows, 'row', 'y')", x + y), ("@each('x', $rows, 'row', 'raw|y')", x),
                ("@includeFirst(['gone', 'y', 'x'])", y), ("@extendsFirst(['demo.'.$name, 'x', 'y'])", x),
                ("@componentFirst(['x', 'y']) a @endcomponentFirst", x), ("@include($a ? 'x' : 'y')", x + y),
                ("@include(view: 'x')", x), ("@include('x' // the row\n)", x),
                ("<div @if($a) @include('x') @endif></div>", x)):
            with self.subTest(home):
                self.assertEqual(self.reached(home, **blade(x="<p>X</p>", y="<p>Y</p>")), files)

    def test_what_names_no_template_of_the_project_adds_nothing(self):
        for home in ("@include('rows.'.$kind)", "@include($view)", "@include(\"rows.{$kind}\")", "@include('gone')",
                     "@include('admin::x')", "@include()", "@include('x'", "@includeFirst([$a, 'gone'])",
                     "@@include('x')", "me@include('x')", "{{-- @include('x') <x-x /> --}}",
                     "@verbatim @include('x') <x-x /> @endverbatim", "@php $a = \"@include('x') <x-x />\"; @endphp",
                     "{{ '<x-x />' }}", "<x-slot:x>a</x-slot><x-slot name=\"x\">a</x-slot>", "<x-gone.x />", "<x-admin::x />",
                     "<x-x{{ $a }} />", "<x-dynamic-component :component=\"$a\" />", "<x- />", "@vite([])",
                     "@vite(\"resources/js/{$page['component']}.js\")", "@vite('../resources/js/x.js')"):
            with self.subTest(home):
                self.assertEqual(self.reached(home, **blade(x="<p>X</p>", components__x="<p>X</p>"), **{
                    "resources/js/x.js": "export default 1\n"}), [])

    def test_a_tag_leads_to_the_component_that_laravel_finds_for_it(self):
        a_class = component("Forms/DateInput", render("fields.date"))
        for name, home, files in (
                ("in a folder", "<x-forms.date-input />", {VIEWS + "components/forms/date-input.blade.php": "<i></i>"}),
                ("with a colon", "<x:forms.date-input></x:forms.date-input>",
                 {VIEWS + "components/forms/date-input.blade.php": "<i></i>"}),
                ("an index template", "<x-forms.date-input />",
                 {VIEWS + "components/forms/date-input/index.blade.php": "<i></i>"}),
                ("a template named as its folder", "<x-forms.date-input />",
                 {VIEWS + "components/forms/date-input/date-input.blade.php": "<i></i>"}),
                ("a class", "<x-forms.date-input />", {COMPONENTS + "Forms/DateInput.php": a_class,
                                                       VIEWS + "fields/date.blade.php": "<i></i>"}),
                ("a class named as its folder", "<x-date-input />", {
                    COMPONENTS + "DateInput/DateInput.php": component("DateInput/DateInput", render("fields.date")),
                    VIEWS + "fields/date.blade.php": "<i></i>"}),
                ("a class given to a directive", "@component(\\App\\View\\Components\\Forms\\DateInput::class, 'date')", {
                    COMPONENTS + "Forms/DateInput.php": a_class, VIEWS + "fields/date.blade.php": "<i></i>"}),
                ("in the arguments of another", "<x-gone :a=\"$b->c\" @class(['a' => $b > 1])><x-x/></x-gone>",
                 {VIEWS + "components/x.blade.php": "<i></i>"})):
            with self.subTest(name):
                self.assertEqual(self.reached(home, **files), sorted(files))

    def test_a_class_wins_over_an_anonymous_component_and_a_template_over_its_index(self):
        both = blade(components__x="<p>X</p>", components__x__index="<p>X</p>", y="<p>Y</p>")
        self.assertEqual(self.reached("<x-x />", **both), [VIEWS + "components/x.blade.php"])
        self.assertEqual(self.reached("<x-x />", **both, **{COMPONENTS + "X.php": component("X", render("y"))}),
                         [COMPONENTS + "X.php", VIEWS + "y.blade.php"])

    def test_a_class_leads_to_its_view_however_it_gives_it(self):
        x = {VIEWS + "x.blade.php": "<p>X</p>"}
        for name, body, more in (
                ("a view", render("x"), x),
                ("the name of a view", "public function render() { return 'x'; }", x),
                ("a condition", "public function render() { return $this->a ? view('x') : view('y'); }",
                 {**x, VIEWS + "y.blade.php": "<p>Y</p>"}),
                ("a closure", "public function render() { return function (array $data) { return view('x'); }; }", x),
                ("a property", "private string $view = 'x';\npublic function render() { return view($this->view); }", x),
                ("another method", "public function render() { return $this->page(); }\n"
                                   "private function page() { return view('x'); }", x),
                ("a template in the class", "public function render() { return <<<'blade'\n<div>\n<x-x :a=\"$b->c\" />\n"
                                            "</div>\nblade; }", {VIEWS + "components/x.blade.php": "<p>X</p>"}),
                ("a string with a template", "public function render() { return '@include(\\'x\\')'; }", x),
                ("a name that is not read", "public function render() { return view($this->view()); }",
                 {VIEWS + "components/form/date-input.blade.php": "<p>X</p>"})):
            with self.subTest(name):
                file = COMPONENTS + "Form/DateInput.php"
                self.assertEqual(self.reached("<x-form.date-input />", **{file: component("Form/DateInput", body)}, **more),
                                 sorted([file, *more]))

    def test_a_class_leads_to_the_classes_it_is_made_of_and_uses(self):
        support = "<?php\nnamespace App\\Support;\n%s\n"
        x, card, icon = VIEWS + "x.blade.php", COMPONENTS + "Card.php", COMPONENTS + "Icon.php"
        for name, card_class, more, files in (
                ("a parent outside the interface, with the view", component("Card", "protected $view = 'x';").replace(
                    "extends Component", "extends \\App\\Support\\Base"),
                 {"app/Support/Base.php": support % "abstract class Base { function render() { return view($this->view); } }"},
                 [x]),
                ("a trait outside the interface, that uses another class", component("Card", "use Draws;", "use App\\Support\\Draws;\n"),
                 {"app/Support/Draws.php": support % "use App\\View\\Components\\Icon;\n"
                  "trait Draws { function render() { return view('x', ['icon' => new Icon()]); } }"}, [icon, x]),
                ("a parent that is a component", component("Card", "").replace("extends Component", "extends Icon"), {}, [icon]),
                ("a static call", component("Card", "function render() { return Icon::make(); }"), {}, [icon]),
                ("a name in full", component("Card", "function render() { return app(\\App\\View\\Components\\Icon::class); }"),
                 {}, [icon]),
                ("a class it only imports or speaks of", component(
                    "Card", render("x") + "\n// Icon::make()\nfunction icon() { return $this->Icon('Icon'); }",
                    "use App\\View\\Components\\{Icon, Card as Other};\n"), {}, [x]),
                ("a controller it links to", component("Card", "function render() { return view('x', ['to' => action("
                                                       "[\\App\\Http\\Controllers\\PageController::class, 'a'])]); }"),
                 {"app/Http/Controllers/PageController.php": "<?php\nnamespace App\\Http\\Controllers;\nclass PageController {"
                  " function a() { return '<p>' . view('y') . '</p>'; } }"}, [x])):
            with self.subTest(name):
                self.assertEqual(self.reached("<x-card />", **blade(x="<p>X</p>", y="<p>Y</p>"), **{
                    card: card_class, icon: component("Icon", "function render() { return ''; }"), **more}),
                    sorted([card, *files]))

    def test_a_class_may_be_in_a_namespace_of_the_project_s_own(self):
        self.assertEqual(self.reached("<x-card />", **{
            "composer.json": '{"require": {"laravel/framework": "^12.0"}, "autoload": {"psr-4": {"Shop\\\\": "app/"}}}',
            COMPONENTS + "Card.php": component("Card", render("x")).replace("App\\", "Shop\\"), **blade(x="<p>X</p>")}),
            [COMPONENTS + "Card.php", VIEWS + "x.blade.php"])

    def test_a_php_template_leads_to_the_views_it_names(self):
        self.assertEqual(self.reached("@include('x')", **{
            VIEWS + "x.php": "<p><?= view('y') ?></p>\n", **blade(y="<p>Y</p>")}), [VIEWS + "x.php", VIEWS + "y.blade.php"])

    def test_vite_names_its_files_from_the_folder_of_its_config(self):
        self.assertEqual(self.reached("@vite(['js/app.js', 'resources/css/app.css'], 'build')", **{
            "resources/web/vite.config.js": "export default {}\n", "resources/web/js/app.js": "import './menu'\n",
            "resources/web/js/menu.js": "export default 1\n", "resources/css/app.css": "p { margin: 0 }\n"}),
            ["resources/css/app.css", "resources/web/js/app.js", "resources/web/js/menu.js"])

    def test_templates_and_classes_made_to_never_end_are_read_to_a_limit(self):
        deep = 3000
        methods = "".join("function m%d($v) { $this->m%d($v.'a'); $this->m%d($v.'b'); }\n" % (i, i + 1, i + 1)
                          for i in range(60))
        for name, home, more in (
                ("arrays", "@include(%s'x'%s)" % ("[" * deep, "]" * deep), {}),
                ("open directives", "@include('x' " * deep, {}), ("open tags", "< " * deep + "<x-" * deep, {}),
                ("components in themselves", "<x-a />", {VIEWS + "components/a.blade.php": "<x-b />",
                                                         VIEWS + "components/b.blade.php": "<x-a />"}),
                ("methods", "<x-a />", {COMPONENTS + "A.php": component("A", "function render() { $this->m0(''); }\n" + methods)}),
                ("a class of itself", "<x-a />", {COMPONENTS + "A.php": component("A", "").replace("extends Component", "extends A")})):
            with self.subTest(name):
                self.assertEqual(self.reached(home, **more), sorted(more))


if __name__ == "__main__":
    unittest.main()
