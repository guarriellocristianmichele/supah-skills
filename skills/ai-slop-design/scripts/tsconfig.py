"""The path aliases of a project: compilerOptions.paths of its tsconfig.json, else of its jsconfig.json. Stdlib only.

A config names the ones it extends, and one without paths may refer to the configs of the parts of the project, as Vite's
does; both are followed by a relative path inside the root. A package's config, and one in
a folder that an install writes (node_modules/, .nuxt/), is left out: it is there on one machine and not on another, and
the inventory is the same on both. What cannot be read is no alias.
"""
import json
import os
import posixpath
import re

STRING = r'"(?:[^"\\]|\\.)*(?:"|\\?\Z)'
COMMENT = re.compile(r"(%s)|//[^\n]*|/\*(?:.*?\*/|.*)" % STRING, re.S)
TRAILING_COMMA = re.compile(r"(%s)|,(?=\s*[}\]])" % STRING, re.S)
CONFIG_DIR = "${configDir}"  # the folder of the config a project is built with, whichever config writes it


def aliases(root):
    """[(pattern, targets)] of the project in root, a target relative to root. `*` stands for the rest of a path."""
    name = next((n for n in ("tsconfig.json", "jsconfig.json") if os.path.isfile(os.path.join(root, n))), None)
    configs = list(_configs(root, name)) if name else []
    if name and _option(configs, "paths", dict)[1] is None:
        referred = (list(_configs(root, file)) for file in _references(root, name))
        configs = next((c for c in referred if _option(c, "paths", dict)[1] is not None), configs)
    folder, paths = _option(configs, "paths", dict)
    base_folder, base = _option(configs, "baseUrl", str)
    if base is not None:
        folder = _below(base_folder, base)
    return [(pattern, [_below(folder, t) for t in targets if isinstance(t, str)])
            for pattern, targets in (paths or {}).items() if isinstance(targets, list)]


def expand(patterns, spec):
    """The paths an import of spec stands for: those of the pattern with the longest text before its `*`."""
    best = None
    for pattern, targets in patterns:
        before, star, after = pattern.partition("*")
        fits = len(spec) >= len(before + after) and spec.startswith(before) and spec.endswith(after) if star else \
            spec == pattern
        if fits and (best is None or len(before) > best[0]):
            best = len(before), targets, spec[len(before):len(spec) - len(after)]
    return [target.replace("*", best[2], 1) for target in best[1]] if best else []


def _option(configs, name, kind):
    """(folder of the config that sets it, value) of a compiler option: a config's own wins over one it extends."""
    return next(((folder, options[name]) for folder, options in configs if isinstance(options.get(name), kind)), ("", None))


def _below(folder, path):
    return path[len(CONFIG_DIR):].lstrip("/") if path.startswith(CONFIG_DIR) else posixpath.join(folder, path)


def _configs(root, name):
    """(folder, compiler options) of a config and of those it extends, the one that wins first. Each is read once, so
    a loop ends."""
    pending, seen = [name], set()
    while pending:
        file = pending.pop()
        if file in seen:
            continue
        seen.add(file)
        config = _read(os.path.join(root, file))
        folder, options = posixpath.dirname(file), config.get("compilerOptions")
        yield folder, options if isinstance(options, dict) else {}
        extends = config.get("extends")
        # the last of a list wins over those before it, and is the first taken from pending
        pending += filter(None, (_extended(root, folder, e) for e in (extends if isinstance(extends, list) else [extends])))


def _references(root, name):
    """The configs that the project's own refers to: a file, or a folder that holds a tsconfig.json."""
    references = _read(os.path.join(root, name)).get("references")
    for reference in references if isinstance(references, list) else []:
        path = reference.get("path") if isinstance(reference, dict) else None
        if isinstance(path, str):
            path = path if path.startswith((".", "/", "\\")) else "./" + path
            file = _extended(root, "", path) or _extended(root, "", path + "/tsconfig.json")
            if file:
                yield file


def _extended(root, folder, extends):
    """The config that extends names, relative to root, or None when it is not one of the project's own files."""
    if not isinstance(extends, str) or not extends.startswith(("./", "../")):
        return None
    file = posixpath.normpath(posixpath.join(folder, extends.replace("\\", "/")))
    if file.startswith("/") or ":" in file:  # a host or a drive: refused before the disk is asked, which could call the host
        return None
    if any(part.startswith(".") or part == "node_modules" for part in file.split("/")[:-1]):  # `..` too: out of the root
        return None
    return next((f for f in (file, file + ".json") if _is_file_in(root, os.path.join(root, f))), None)


def _is_file_in(root, path):
    """True for a file whose real place is in root: a link can lead out of it."""
    try:
        top = os.path.realpath(root)
        return os.path.isfile(path) and os.path.commonpath([top, os.path.realpath(path)]) == top
    except (OSError, ValueError):  # ValueError: another drive
        return False


def _read(path):
    """The object in a JSON file that may hold comments and trailing commas, or {}."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            text = f.read()
        for noise in (COMMENT, TRAILING_COMMA):
            text = noise.sub(lambda m: m.group(1) or " ", text)
        config = json.loads(text)
    except (OSError, ValueError, RecursionError):
        return {}
    return config if isinstance(config, dict) else {}
