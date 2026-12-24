"""SvelteKit: the +page and +layout files of src/routes. Stdlib only."""
import re

from routes import _conventions
from routes._conventions import route_id

NAME = "sveltekit"


def uses(project):
    return "@sveltejs/kit" in project.packages


def read(project):
    return _conventions.read(project, _place)


def _place(f, d, name, stem):
    m = re.match(r"src/routes(?:/(.*))?$", d)
    if m and stem == "+page":
        return "route", route_id((m.group(1) or "").split("/"))
    return ("layout", d) if m and stem in ("+layout", "+error") else None
