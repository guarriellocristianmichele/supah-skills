"""What the frameworks that route by the place of a file share. Not a reader itself. Stdlib only."""
import posixpath

from frontend import PHP_EXTS, split_ext
from routes import Found, Route


def read(project, place, edges=None):
    """The Found of a project whose files say by their place what they are: place(f, d, name, stem) gives
    ("route", its name), ("layout", the directory whose routes it is drawn around) or None. f is the file, d its
    directory, name its basename, stem the name before any dot."""
    routes, directories = [], {}
    for f in project.files:
        if split_ext(f)[1] in PHP_EXTS:  # no JavaScript framework routes to it
            continue
        d, name = posixpath.split(f)
        kind, value = place(f, d, name, name.split(".")[0]) or (None, None)
        if kind == "route":
            routes.append(Route(value, [f], f))
        elif kind == "layout":
            directories[f] = value
    layouts = {f: {r.name for r in routes if _is_under(d, posixpath.dirname(r.file))} for f, d in directories.items()}
    return Found(routes, layouts, edges or {})


def _is_under(directory, path):
    return directory == "" or path == directory or path.startswith(directory + "/")


def route_id(segments):
    """A route from directory segments, without route groups `(x)` and parallel slots `@x`."""
    kept = [s for s in segments if s and not (s.startswith("(") and s.endswith(")")) and not s.startswith("@")]
    return "/" + "/".join(kept)


def page_route(rest, stem):
    """A route from the directory below the pages folder and a file stem; `index` is the directory itself."""
    return route_id((rest or "").split("/") + ([] if stem == "index" else [stem]))
