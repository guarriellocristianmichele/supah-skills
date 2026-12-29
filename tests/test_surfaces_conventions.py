"""Which pages a layout wraps when the framework routes by folder."""
from surfaces_project import SurfacesProject


class FolderLayouts(SurfacesProject):
    def test_a_layout_reaches_pages_in_its_own_folder_and_below(self):
        for package, root, layout, page in (
            ("next", "app", "layout.tsx", "page.tsx"),
            ("@sveltejs/kit", "src/routes", "+layout.svelte", "+page.svelte"),
        ):
            shop = root + "/shop/"
            wrapper = shop + layout
            for nested in (False, True):
                with self.subTest(framework=package, nested=nested):
                    files = {"package.json": '{"dependencies": {"%s": "*"}}' % package,
                             wrapper: "", shop + page: "", root + "/shopfront/" + page: ""}
                    if nested:
                        files[shop + "cart/" + page] = ""
                    units = self.inventory(files)["units"]
                    owner = next(u for u in units if wrapper in u["files"])
                    self.assertEqual(owner["unit"], "shared" if nested else "/shop")
                    self.assertNotIn(wrapper, owner.get("unreached", []))
