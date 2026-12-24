"""React Router's file convention, Remix's before it: the flat names in app/routes. Stdlib only."""
import posixpath

from routes import _conventions

NAME = "react-router"


def uses(project):
    return not {"react-router", "react-router-dom", "@remix-run/react"}.isdisjoint(project.packages)


def read(project):
    return _conventions.read(project, _place)


def _place(f, d, name, stem):
    if f in ("app/root.tsx", "app/root.jsx"):
        return "layout", ""
    if d == "app/routes" or (d.startswith("app/routes/") and stem == "route"):
        flat = (posixpath.basename(d) if stem == "route" else name.rsplit(".", 1)[0]).split(".")
        return "route", "/" + "/".join(s.replace("$", ":").strip("_") for s in flat
                                       if s not in ("_index", "route") and not s.startswith("_"))
    return None
