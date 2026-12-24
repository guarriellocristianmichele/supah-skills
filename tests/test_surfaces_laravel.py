"""The inventory of a Laravel application: the pages its route files declare, each with its Blade template. Tests run
`designscan.py surfaces` and compare what it prints. Run: python -m unittest tests.test_surfaces_laravel"""
import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCAN = os.path.join(ROOT, "skills", "ai-slop-design", "scripts", "designscan.py")
APP = os.path.join(ROOT, "tests", "fixtures", "design", "platforms", "laravel-routes")
VIEWS = "resources/views/"


def inventory(folder):
    out = subprocess.run([sys.executable, SCAN, "surfaces"], capture_output=True, text=True, encoding="utf-8",
                         cwd=folder, timeout=60)
    assert (out.returncode, out.stderr) == (0, ""), out.stderr
    return json.loads(out.stdout)


class LaravelSurfaces(unittest.TestCase):
    maxDiff = None

    def test_a_laravel_app_has_one_surface_for_each_page_its_route_files_declare(self):
        # `/welcome` shows the home view; the figures, the download, the redirect, what only writes, the API and the
        # routes in a comment are no page
        data = inventory(APP)
        self.assertEqual((data["framework"], data["fallback"]), ("laravel", None))
        pages = {
            "/": (["/", "/welcome"], "home"),
            "/about": (["/about"], "about"),
            "/account": (["/account"], "account/show"),
            "/account/addresses/{address}": (["/account/addresses/{address}"], "account/address"),
            "/account/invoices": (["/account/invoices"], "account/invoices"),
            "/admin/reports/sales": (["/admin/reports/sales"], "admin/reports/sales"),
            "/help": (["/help"], "help/index"),
            "/help/{topic}": (["/help/{topic}"], "help/topic"),
            "/orders": (["/orders"], "orders/index"),
            "/orders/{order}": (["/orders/{order}"], "orders/show"),
        }
        shared = ["resources/css/app.css", "resources/js/app.js", VIEWS + "campaign.blade.php",
                  VIEWS + "components/order-card.blade.php", VIEWS + "layouts/app.blade.php",
                  VIEWS + "orders/archive.blade.php"]
        expected = [{"unit": unit, "kind": "route", "routes": routes, "entries": [VIEWS + view + ".blade.php"],
                     "files": [VIEWS + view + ".blade.php"]} for unit, (routes, view) in pages.items()]
        expected.append({"unit": "shared", "kind": "shared", "entries": [], "files": shared, "unreached": shared})
        self.assertEqual(data["units"], expected)
        self.assertEqual(data["files"], len(pages) + len(shared))
        self.assertEqual(data["unread_routes"], [
            {"route": "config('shop.campaign_path')", "file": "routes/web.php", "line": 44, "reason": "dynamic path"}])


if __name__ == "__main__":
    unittest.main()
