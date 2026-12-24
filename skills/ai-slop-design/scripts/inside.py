"""The paths a project names, kept inside it. The repository is foreign: a path in its files may be absolute, climb out
of the root or name another host, and on Windows only asking whether //host/share exists contacts that host. So a path is
refused by its text first, and the disk is asked after. Stdlib only."""
import os
import posixpath
import re

DRIVE = re.compile(r"[A-Za-z]:")


def below(path):
    """A path relative to the root as the inventory writes it, "." for the root itself, or None when its text leaves the
    root. Asks the disk nothing."""
    path = path.replace("\\", "/")
    inner = posixpath.normpath(path)
    if path.startswith("/") or "\0" in path or DRIVE.match(path) or DRIVE.match(inner) or inner.split("/")[0] == "..":
        return None
    return inner


def inside(root, path):
    """Where a path relative to root is on the disk, or None when it leaves the root, by its text or through a link."""
    inner = below(path)
    if inner is None:
        return None
    full = os.path.join(root, inner)
    try:
        top = os.path.realpath(root)
        return full if os.path.commonpath([top, os.path.realpath(full)]) == top else None
    except (OSError, ValueError):  # ValueError: another drive
        return None
