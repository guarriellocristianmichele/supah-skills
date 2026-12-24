"""Next.js: the app and the pages folder, at the root or in src/. Stdlib only."""
import re

from routes import _conventions
from routes._conventions import page_route, route_id

NAME = "nextjs"
LAYOUTS = ("layout", "template", "loading", "error", "not-found", "default", "global-error")


def uses(project):
    return "next" in project.packages


def read(project):
    return _conventions.read(project, _place)


def _place(f, d, name, stem):
    m = re.match(r"(?:src/)?app(?:/|$)(.*)", d)
    if m:
        if stem == "page":
            return "route", route_id(m.group(1).split("/"))
        return ("layout", d) if stem in LAYOUTS else None
    m = re.match(r"(?:src/)?pages(?:/(.*))?$", d)
    if m:
        if stem in ("_app", "_document"):
            return "layout", d
        if (m.group(1) or "").split("/")[0] != "api":
            return "route", page_route(m.group(1), stem)
    return None
