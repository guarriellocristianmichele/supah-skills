"""Astro: the pages of src/pages. A layout is a component its pages import. Stdlib only."""
import re

from routes import _conventions
from routes._conventions import page_route

NAME = "astro"


def uses(project):
    return "astro" in project.packages


def read(project):
    return _conventions.read(project, _place)


def _place(f, d, name, stem):
    m = re.match(r"src/pages(?:/(.*))?$", d)
    if m and not any(s.startswith("_") for s in f.split("/")):
        return "route", page_route(m.group(1), stem)
    return None
