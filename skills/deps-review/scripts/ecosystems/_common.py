"""Helpers every ecosystem module (and the scripts around them) share: reading project files, paths as the
ledger writes them, JSON from a tool's stdout. load() skips this module: it is not an ecosystem. Stdlib only."""
import json
import os


class Unreadable(Exception):
    """A configuration file that exists but cannot be read: what it says about private sources is unknown,
    so the caller counts it as one (fails closed)."""


def rel(path, start):
    """path relative to start, with forward slashes: how the ledger and the report name files."""
    return os.path.relpath(path, start).replace(os.sep, "/")


def read_lines(path):
    """The lines of a project file, none when it is missing."""
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def read_json(path):
    """The JSON object in a project file, {} when the file is missing; ValueError when it holds anything else."""
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("%s holds no JSON object" % os.path.basename(path))
    return data


def config_lines(path):
    """The lines of a configuration file, none when it does not exist; Unreadable when it exists but cannot be read."""
    if not os.path.lexists(path):
        return []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()
    except OSError:
        raise Unreadable(path)


def config_json(path):
    """The JSON object of a configuration file, {} when it does not exist; Unreadable when it exists but cannot
    be read or holds no JSON object."""
    if not os.path.lexists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        raise Unreadable(path)
    if not isinstance(data, dict):
        raise Unreadable(path)
    return data


def json_docs(text):
    """The JSON documents in a tool's stdout: the whole of it, else the document after a warning printed
    before it (composer), else one document per line (yarn)."""
    text = text or ""
    try:
        return [json.loads(text)]
    except ValueError:
        pass
    start = text.find("{")
    if start > 0:
        try:
            return [json.loads(text[start:])]
        except ValueError:
            pass
    docs = []
    for line in text.splitlines():
        try:
            docs.append(json.loads(line))
        except ValueError:
            pass
    return docs


def json_doc(text, kind):
    """The first JSON document of type kind (dict, list or a tuple of them) in a tool's stdout, or None."""
    return next((d for d in json_docs(text) if isinstance(d, kind)), None)
