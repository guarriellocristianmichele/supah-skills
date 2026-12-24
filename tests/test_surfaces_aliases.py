"""The inventory follows the path aliases of a project's tsconfig or jsconfig. Run: python -m unittest discover -s tests"""
import json
import os
import unittest

from surfaces_project import SurfacesProject, link, outside

NEXT = {
    "package.json": '{"dependencies": {"next": "15.0.0"}}',
    "app/page.tsx": "import { Hero } from '@app/hero';\nexport default () => <Hero />;\n",
    "app/orders/page.tsx": "import { Orders } from '@app/orders';\nexport default () => <Orders />;\n",
    "src/hero.tsx": "export const Hero = () => <h1>Shop</h1>;\n",
    "src/orders/index.tsx": "export const Orders = () => <ul />;\n",
}
FOUND = {"/": ["app/page.tsx", "src/hero.tsx"], "/orders": ["app/orders/page.tsx", "src/orders/index.tsx"]}
NOT_FOUND = {"/": ["app/page.tsx"], "/orders": ["app/orders/page.tsx"], "shared": ["src/hero.tsx", "src/orders/index.tsx"]}


class ConfigAliases(SurfacesProject):
    def test_a_component_imported_through_a_custom_alias_belongs_to_its_page(self):
        config = '{"compilerOptions": {"paths": {"@app/*": ["./src/*"]}}}'
        self.assertEqual(self.units({**NEXT, "tsconfig.json": config}), FOUND)
        self.assertEqual(self.units({**NEXT, "jsconfig.json": config}), FOUND)
        self.assertEqual(self.units(NEXT), NOT_FOUND)

    def test_the_alias_comes_from_an_extended_config(self):
        # its targets are relative to the config that declares them; the one written last wins over the others
        for tsconfig, extended in (
                ('{"extends": "./config/base.json"}', {"config/base.json": '{"compilerOptions": {"paths": {"@app/*": ["../src/*"]}}}'}),
                ('{"extends": "./config/base"}', {"config/base.json": '{"extends": "./more.json"}', "config/more.json":
                    '{"compilerOptions": {"baseUrl": "..", "paths": {"@app/*": ["src/*"]}}}'}),
                ('{"extends": ["./old.json", "./new.json"]}', {
                    "old.json": '{"compilerOptions": {"paths": {"@app/*": ["./old/*"]}}}',
                    "new.json": '{"compilerOptions": {"paths": {"@app/*": ["${configDir}/src/*"]}}}'}),
                ('{"extends": "./old.json", "compilerOptions": {"paths": {"@app/*": ["./src/*"]}}}', {
                    "old.json": '{"compilerOptions": {"paths": {"@app/*": ["./old/*"]}}}'})):
            with self.subTest(tsconfig=tsconfig):
                self.assertEqual(self.units({**NEXT, "tsconfig.json": tsconfig, **extended}), FOUND)

    def test_the_alias_comes_from_a_referenced_config_when_the_config_has_none(self):
        # Vite's tsconfig.json only refers to the config of the app and to the one of its own files; a folder is its tsconfig.json
        paths = '{"compilerOptions": {"paths": {"@app/*": ["%s/*"]}}}'
        refers = '{"files": [], "references": [{"path": "./tsconfig.node.json"}, {"path": "%s"}]}'
        node = {"tsconfig.node.json": '{"compilerOptions": {"module": "esnext"}}'}
        for path, more in (("./tsconfig.app.json", {"tsconfig.app.json": paths % "./src"}),
                           ("./src", {"src/tsconfig.json": paths % "."}),
                           ("./tsconfig.app.json", {"tsconfig.app.json": '{"extends": "./base.json"}', "base.json": paths % "src"})):
            with self.subTest(path=path, more=more):
                self.assertEqual(self.units({**NEXT, **node, "tsconfig.json": refers % path, **more}), FOUND)
        own = '{"compilerOptions": {"paths": {"@app/*": ["./src/*"]}}, "references": [{"path": "./other.json"}]}'
        self.assertEqual(self.units({**NEXT, "tsconfig.json": own, "other.json": paths % "./old"}), FOUND)
        for broken in ('{"references": 3}', '{"references": [3, {"path": 4}, {"path": "./gone"}, {"path": "../out.json"}, {}]}',
                       '{"references": [{"path": "./tsconfig.json"}]}'):
            with self.subTest(broken):
                self.assertEqual(self.units({**NEXT, "tsconfig.json": broken}), NOT_FOUND)

    def test_the_imports_of_package_json_are_aliases(self):
        package = '{"dependencies": {"next": "15.0.0"}, "imports": %s}'
        files = {name: text.replace("@app/", "#app/") for name, text in NEXT.items()}
        for imports in ('{"#app/*": "./src/*"}', '{"#app/*": {"types": "./types/*.d.ts", "default": "./src/*"}}',
                        '{"#app/*": ["./gone/*", {"import": {"node": "./src/*.js", "default": "./src/*"}}], "#x": null, "y": 3}',
                        '{"#app/orders": "./src/orders/index.tsx", "#app/hero": "./src/hero.tsx"}'):
            with self.subTest(imports):
                self.assertEqual(self.units({**files, "package.json": package % imports}), FOUND)
        for broken in ("3", "[]", '{"#app/*": 3}', '{"#app/*": "../src/*"}', '{"#app/*": "some-package"}'):
            with self.subTest(broken):
                self.assertEqual(self.units({**files, "package.json": package % broken}), NOT_FOUND)

    def test_the_pattern_with_the_longest_start_wins_and_its_targets_are_tried_in_order(self):
        units = self.units({**NEXT, "tsconfig.json": """{"compilerOptions": {"paths": {
            "@app/*": ["./app/*"], "@app/hero": ["./src/hero"], "@app/ord*": ["./generated/ord*", "./src/ord*"]}}}"""})
        self.assertEqual(units, FOUND)

    def test_an_alias_can_start_with_a_slash_and_the_usual_aliases_still_hold(self):
        files = {**NEXT, "app/page.tsx": "import '/#/hero';\n", "app/orders/page.tsx": "import '@/orders';\n"}
        self.assertEqual(self.units({**files, "tsconfig.json": '{"compilerOptions": {"paths": {"/#/*": ["src/*"]}}}'}), FOUND)

    def test_an_import_without_an_extension_leads_to_a_script_first_and_from_a_stylesheet_to_a_stylesheet(self):
        units = self.units({**NEXT, "app/page.tsx": "import { Hero } from './hero';\nimport './look.scss';\n",
                            **{"app/hero." + ext: "" for ext in ("css", "html", "tsx")}, "app/look.scss": "@use './tones';\n",
                            **{"app/tones." + ext: "" for ext in ("js", "scss")}})
        self.assertEqual(units["/"], ["app/hero.tsx", "app/look.scss", "app/page.tsx", "app/tones.scss"])

    def test_a_config_with_comments_and_trailing_commas_is_read(self):
        self.assertEqual(self.units({**NEXT, "tsconfig.json": """\ufeff{
  // the "paths" below, not { these }
  "include": ["**/*.ts", "src/**/*"], /* a glob is no comment, */
  "compilerOptions": {
    "baseUrl": ".", // "paths": {}
    "paths": {
      "@app/*": ["src/*",], /* one
        folder */
    },
  },
}
"""}), FOUND)

    def test_a_missing_or_broken_config_leaves_the_inventory_without_its_aliases(self):
        for text in ("", "{", "[]", "null", "\\", '{"compilerOptions": ', '{"compilerOptions": []}', "/* never closed",
                     '{"compilerOptions": {"paths": ["@app/*"]}}', '{"compilerOptions": {"paths": {"@app/*": "./src/*"}}}',
                     '{"compilerOptions": {"paths": {"@app/*": [1, null]}}}', '{"extends": 3}', '{"extends": [3, {}]}',
                     '{"extends": "./gone.json"}', '{"extends": "@tsconfig/next"}', '{"extends": "."}', '{"extends": ""}',
                     '{"extends": "./\\u0000"}', "[" * 100000):
            with self.subTest(text=text[:60]):
                self.assertEqual(self.units({**NEXT, "tsconfig.json": text}), NOT_FOUND)

    def test_the_aliases_beside_a_broken_part_are_kept(self):
        self.assertEqual(self.units({**NEXT, "tsconfig.json": """{"extends": "./gone.json", "compilerOptions": {
            "baseUrl": 1, "paths": {"@lib/*": 3, "@app/*": [null, "./src/*"]}}}"""}), FOUND)

    def test_extends_that_loops_or_leaves_the_root_is_not_followed(self):
        for text in ('{"extends": "./tsconfig.json"}', '{"extends": ["./a.json", "./a.json"]}'):
            with self.subTest(text=text):
                self.assertEqual(self.units({**NEXT, "tsconfig.json": text, "a.json": '{"extends": "./tsconfig.json"}'}), NOT_FOUND)
        web = {"web/" + name: text for name, text in NEXT.items()}
        outside = {"base.json": '{"compilerOptions": {"paths": {"@app/*": ["./web/src/*"]}}}'}
        config = '{"extends": "../base.json"%s}'
        def below(units):
            return {name: ["web/" + f for f in files] for name, files in units.items()}
        self.assertEqual(self.units({**web, **outside, "web/tsconfig.json": config % ""}, "web"), below(NOT_FOUND))
        own = ', "compilerOptions": {"paths": {"@app/*": ["./src/*"]}}'
        self.assertEqual(self.units({**web, **outside, "web/tsconfig.json": config % own}, "web"), below(FOUND))

    def test_a_config_named_by_a_whole_path_is_not_followed(self):
        # not even one in the root: a path with a drive or a host is refused before the disk or the network is asked
        project = self.folder({**NEXT, "app.json": '{"compilerOptions": {"paths": {"@app/*": ["${configDir}/src/*"]}}}'})
        whole = os.path.join(project, "app.json")
        for path in (whole, whole.replace("\\", "/"), "./" + whole, "//localhost/share/app.json", "\\\\localhost\\share\\app.json"):
            for config in ({"references": [{"path": path}]}, {"extends": path}):
                with self.subTest(config=config):
                    with open(os.path.join(project, "tsconfig.json"), "w", encoding="utf-8") as f:
                        json.dump(config, f)
                    self.assertEqual(self.units(project), NOT_FOUND)

    def test_a_link_out_of_the_root_is_not_followed(self):
        target = self.folder({"base.json": '{"compilerOptions": {"paths": {"@app/*": ["../src/*"]}}}'})
        project = self.folder({**NEXT, "tsconfig.json": '{"extends": "./outside/base.json"}'})
        link(target, os.path.join(project, "outside"))
        self.addCleanup(os.unlink, os.path.join(project, "outside"))
        self.assertEqual(self.units(project), NOT_FOUND)
        self.assertEqual([a for a in self.asked_outside(project) if "base.json" in a], [])

    def test_a_path_that_is_no_file_name_on_windows_is_no_config(self):
        # a stream of a file, a dot or a space that Windows takes off, a device: the same on every system
        config = '{"compilerOptions": {"paths": {"@app/*": ["./src/*"]}}}'
        for name in ("base.json:more", "base.json.", "base.json ", "CON", "nul.json"):
            with self.subTest(name):
                files = {**NEXT, "base.json": config, "tsconfig.json": json.dumps({"extends": "./" + name})}
                if name.startswith("base.json"):
                    files[name] = config  # on Windows a stream, or the file itself
                self.assertEqual(self.units(files), NOT_FOUND)

    def test_the_root_itself_may_be_a_link(self):
        project = self.folder({**NEXT, "tsconfig.json": '{"extends": "./base.json"}',
                               "base.json": '{"compilerOptions": {"paths": {"@app/*": ["./src/*"]}}}'})
        place = os.path.join(self.folder({}), "linked")
        link(project, place)
        self.addCleanup(os.unlink, place)
        self.assertEqual(self.units(place), FOUND)

    def test_a_config_that_an_install_writes_is_not_read(self):
        # .nuxt/ and node_modules/ are there on one machine and not on another, and the inventory is the same on both
        for folder in (".nuxt", "node_modules/@shop/config"):
            base = "%s/tsconfig.json" % folder
            up = "../" * base.count("/")
            self.assertEqual(self.units({**NEXT, "tsconfig.json": '{"extends": "./%s"}' % base,
                                         base: '{"compilerOptions": {"paths": {"@app/*": ["%ssrc/*"]}}}' % up}), NOT_FOUND)

    def test_a_config_outside_the_project_is_not_read(self):
        # nor asked about: on Windows a path like //host/share contacts that host
        outer = self.folder({"outside/base.json": '{"compilerOptions": {"paths": {"@app/*": ["../project/src/*"]}}}'})
        for form in outside(outer):
            for extends in (form, "./" + form):
                base = extends + "/base.json"
                for config in ({"extends": base}, {"references": [{"path": base}]}):
                    with self.subTest(config=config):
                        project = self.folder({**NEXT, "tsconfig.json": json.dumps(config)})
                        self.assertEqual((self.units(project), self.asked_outside(project)), (NOT_FOUND, []))


if __name__ == "__main__":
    unittest.main()
