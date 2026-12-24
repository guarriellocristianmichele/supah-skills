"""Nuxt: the pages and layouts folders, at the root or in app/, and the components it imports by name. Stdlib only."""
import re

from frontend import pascal
from routes import _conventions
from routes._conventions import page_route

NAME = "nuxt"
TAG = re.compile(r"<((?:Lazy)?[A-Z][A-Za-z0-9]*|[a-z][a-z0-9]*(?:-[a-z0-9]+)+)\b")


def uses(project):
    return "nuxt" in project.packages


def read(project):
    return _conventions.read(project, _place, _auto_imports(project))


def _place(f, d, name, stem):
    m = re.match(r"(?:app/)?pages(?:/(.*))?$", d)
    if m and name.endswith(".vue"):
        return "route", page_route(m.group(1), stem)
    if re.match(r"(?:app/)?layouts(?:/|$)", d) or f in ("app.vue", "error.vue", "app/app.vue", "app/error.vue"):
        return "layout", ""
    return None


def _auto_imports(project):
    """{file: the components its tags name}: Nuxt imports components/base/Button.vue wherever <BaseButton> is written."""
    components = _components(project.files)
    edges = {}
    for f in project.files if components else ():
        if f.endswith(".vue"):
            names = (pascal(tag) if "-" in tag else tag for tag in TAG.findall(project.read(f)))
            targets = {components.get(n) or components.get(re.sub(r"^Lazy", "", n)) for n in names}
            edges[f] = targets - {None, f}
    return edges


def _components(files):
    """{name: file} of the components folder."""
    names = {}
    for f in files:
        m = re.match(r"(?:app/)?components/(.*)\.vue$", f)
        if m:
            *dirs, stem = m.group(1).split("/")
            stem = re.sub(r"\.(?:client|server)$", "", stem)
            prefix = "".join(pascal(d) for d in dirs)
            own = pascal(stem) if stem != "index" else ""
            names[own if own.startswith(prefix) and prefix else prefix + own] = f
    return names
