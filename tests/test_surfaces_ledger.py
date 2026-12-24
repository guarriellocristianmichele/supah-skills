"""A design ledger written when an app's units were directories, brought to the surfaces its routes give (issue #129).
Each test runs the commands a re-run audit runs on a small Vue app: surfaces, the scan, reconcile, hits."""
import json
import os
import re
import subprocess
import sys

from surfaces_project import SCAN, SurfacesProject

# before vue-router was read, the same files gave the units src, src/components and src/pages
BEFORE = json.dumps({"dependencies": {"vue": "^3.5.0"}})
AFTER = json.dumps({"dependencies": {"vue": "^3.5.0", "vue-router": "^4.5.0"}})
APP = {
    "package.json": BEFORE,
    "src/router.ts": """import { createRouter, createWebHistory } from 'vue-router'
import Orders from './pages/Orders.vue'
import Users from './pages/Users.vue'
export default createRouter({ history: createWebHistory(), routes: [
  { path: '/orders', component: Orders },
  { path: '/purchases', component: Orders },
  { path: '/users', component: Users },
] })
""",
    "src/pages/Orders.vue": """<script setup>
import Badge from '../components/Badge.vue'
import OrderCard from '../components/OrderCard.vue'
</script>
<template><OrderCard /><Badge /><a href="#">Help</a></template>
""",
    "src/pages/Users.vue": """<script setup>
import Badge from '../components/Badge.vue'
</script>
<template><Badge /><button class="transition-all">Invite</button></template>
""",
    "src/components/OrderCard.vue": '<template><button class="transition-all">Pay</button></template>\n',
    "src/components/Badge.vue": '<template><b class="transition-all">New</b></template>\n',
}


def finding(n, surface, hit, where, status="open", category="motion"):
    return ("\n### DS-%03d · %s · status: %s\nSurface: %s\nHit: %s\nWhere: %s\nScanned: a3f8d70\nFix: a cure.\n"
            % (n, category, status, surface, hit, where))


TRANSITION = "transition-all · `transition-all`"
USABILITY = "usability · missing-sort · nobody can order the list"


class LedgerMove(SurfacesProject):
    maxDiff = None

    def command(self, folder, *args):
        out = subprocess.run([sys.executable, SCAN, *args], capture_output=True, text=True, encoding="utf-8", cwd=folder,
                             timeout=60)
        self.assertEqual(out.stderr, "")
        return out.stdout

    def audit(self, folder, *extra):
        """The commands of an audit's steps 2 and 4: what the reconcile prints."""
        self.command(folder, "surfaces", "--out", "surfaces.json")
        self.command(folder, "--surfaces", "surfaces.json", "--out", "hits.json", "--keep", "keep.tsv")
        return self.command(folder, "reconcile", "findings.md", "hits.json", "--keep", "keep.tsv", "--write", *extra)

    def moved(self, findings, keep="", app=None, now=None):
        """The folder of an app whose ledger, written over directory units, went through a re-run on its routes; now holds
        the files that changed in between, None for a deleted one."""
        folder = self.folder({**(app or APP), "findings.md": "# Findings\n" + findings, "keep.tsv": keep})
        self.audit(folder)
        with open(os.path.join(folder, "surfaces.json"), encoding="utf-8") as f:
            self.assertEqual({u["kind"] for u in json.load(f)["units"]}, {"directory"})
        self.assertEqual(self.ledger(folder), "# Findings\n" + findings)
        for name, text in {"package.json": AFTER, **(now or {})}.items():
            if text is None:
                os.remove(os.path.join(folder, name))
            else:
                with open(os.path.join(folder, name), "w", encoding="utf-8", newline="\n") as f:
                    f.write(text)
        self.printed_line = self.audit(folder)
        return folder

    def ledger(self, folder):
        with open(os.path.join(folder, "findings.md"), encoding="utf-8") as f:
            return f.read()

    def surfaces_of(self, folder):
        """{finding: (Surface, status)} as findings.md holds them."""
        return {n: (surface, status) for n, status, surface in
                re.findall(r"^### (DS-\d+) .*status: (\S+)\nSurface: (.*)$", self.ledger(folder), re.M)}

    def test_findings_of_directories_keep_their_status_and_take_the_surface_that_holds_their_file(self):
        folder = self.moved(
            finding(1, "src/pages", TRANSITION, "src/pages/Users.vue:4")
            + finding(2, "src/components", TRANSITION, "src/components/OrderCard.vue:1", "planned")
            + finding(3, "src/components", TRANSITION, "src/components/Badge.vue:1", "rejected:brand")
            + finding(4, "src/pages", USABILITY, "src/pages/Orders.vue:5", category="usability")
            + finding(5, "src/pages", "judgment · a hero nobody needs", "src/pages/Users.vue:4", "stale", "layout"),
            keep="dead-link\thref=\"#\"\tcontent\n")
        self.assertEqual(self.surfaces_of(folder), {
            "DS-001": ("/users", "open"), "DS-002": ("/orders", "planned"), "DS-003": ("shared", "rejected:brand"),
            "DS-004": ("/orders", "open"), "DS-005": ("/users", "stale")})
        self.assertIn(" 0 status changes, 0 new hits, 1 kept hits resolved,", self.printed_line)
        self.assertIn("\n  src/components -> /orders  DS-002\n", self.printed_line)
        # nothing is left to move
        again = self.ledger(folder)
        self.assertNotIn("->", self.audit(folder))
        self.assertEqual(self.ledger(folder), again)
        # the worker of a new row sees the hits it has verdicts for, by any route of its page
        orders = json.loads(self.command(folder, "hits", "hits.json", "purchases"))
        self.assertEqual({(r["file"], h["rule"], h["kept"]) for r in orders for h in r["hits"]},
                         {("src/pages/Orders.vue", "dead-link", "content"),
                          ("src/components/OrderCard.vue", "transition-all", None)})

    def test_a_deleted_file_is_told_from_one_that_moved_to_a_route(self):
        app = {**APP, "src/pages/Old.vue": "<template><p>Old</p></template>\n",
               "templates/list.twig": "{{ list }}\n"}
        folder = self.moved(
            finding(1, "src/pages", USABILITY, "src/pages/Old.vue:1", category="usability")
            + finding(2, "src/pages", USABILITY, "src/pages/Old.vue:1, src/pages/Users.vue:3-4", category="usability")
            + finding(3, "src/pages", USABILITY, "src/pages/Old.vue:1", "fixed", "usability")
            + finding(4, "unread:templates", USABILITY, "templates/list.twig:1", category="usability"),
            app=app, now={"src/pages/Old.vue": None})
        self.assertEqual(self.surfaces_of(folder), {
            "DS-001": ("src/pages", "open"), "DS-002": ("/users", "open"), "DS-003": ("src/pages", "fixed"),
            "DS-004": ("unread:templates", "open")})
        self.assertIn("\nno unit holds a file of: DS-001 (src/pages)\n", self.printed_line)

    def test_a_finding_of_a_surface_that_is_still_there_moves_only_with_its_file(self):
        repeated = '<button class="inline-flex items-center justify-center rounded-md px-4 py-2 text-sm font-medium">Go</button>'
        app = {name: text.replace("<template>", "<template><div>" + repeated).replace("</template>", "</div></template>")
               if name.startswith("src/pages/") else text for name, text in APP.items()}
        app["package.json"] = AFTER
        group = "repeated-class-string · `font-medium inline-flex items-center justify-center px-4 py-2 rounded-md text-sm`"
        both = "src/pages/Orders.vue:5, src/pages/Users.vue:4"
        folder = self.folder({**app, "keep.tsv": "", "findings.md": "# Findings\n"
                              # seen on the page, in a component it shares with another page
                              + finding(1, "/users", USABILITY, "src/components/Badge.vue:1", category="usability")
                              # a hit is judged in the unit that holds its file
                              + finding(2, "/users", TRANSITION, "src/components/Badge.vue:1")
                              + finding(3, "shared", TRANSITION, "src/components/OrderCard.vue:1")
                              # another route of the page, which now shares its surface
                              + finding(4, "/purchases", USABILITY, "src/pages/Orders.vue:5", category="usability")
                              + finding(5, "/users", group, both, category="duplication")
                              + finding(6, "shared", group, both, category="duplication")
                              + finding(7, "src/pages", group, both, category="duplication")})
        self.audit(folder)
        self.assertEqual({n: surface for n, (surface, _) in self.surfaces_of(folder).items()}, {
            "DS-001": "/users", "DS-002": "shared", "DS-003": "/orders", "DS-004": "/orders", "DS-005": "/users",
            "DS-006": "shared", "DS-007": "shared"})
