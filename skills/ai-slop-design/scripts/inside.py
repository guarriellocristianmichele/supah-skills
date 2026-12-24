"""The paths a project names, kept inside it. The repository is foreign: a path in its files may be absolute, climb out
of the root or name another host, and on Windows only asking whether //host/share exists contacts that host. So a path is
refused by its text first, and the disk is asked after. Stdlib only."""
import os
import posixpath
import re
import stat

# The bit of a Windows reparse tag that says the entry stands for another name, as a symlink and a junction do. A file
# that OneDrive keeps in the cloud has a tag without it, and is read.
ELSEWHERE = 0x20000000
# A part of a path that is not the name of a file or folder on Windows: with a drive or a stream (`D:`, `x.php:y`), a
# device, with or without an extension, or a name that ends in a dot or a space, which Windows takes off. They are refused
# on every system, so that an inventory is the same on all.
NO_NAME = re.compile(r".*[:\0].*|(?:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[\d\u00b9\u00b2\u00b3]) *(?:\..*)?|.*[. ]",
                     re.I | re.S)


def below(path):
    """A path relative to the root as the inventory writes it, "." for the root itself, or None when its text leaves the
    root or names no file. Asks the disk nothing."""
    path = path.replace("\\", "/")
    inner = posixpath.normpath(path)
    if path.startswith("/") or inner != "." and any(map(NO_NAME.fullmatch, inner.split("/"))):  # `..` ends in a dot
        return None
    return inner


def inside(root, path):
    """Where a path relative to root is on the disk, or None when there is nothing or it leaves the root, by its text or
    through a link. No link below the root is followed, not to find out where it leads either. So a project that links
    inside itself loses those files from the readers of routes and configs, not from the inventory."""
    inner = below(path)
    if inner is None:
        return None
    full = os.path.abspath(root)
    try:
        for part in inner.split("/") if inner != "." else ():
            full = full.rstrip(os.sep) + os.sep + part  # as text: os.path.join starts again at a drive
            if _is_link(os.lstat(full)):
                return None
    except (OSError, ValueError):  # ValueError: a name that the disk cannot hold
        return None
    return full


def _is_link(status):
    """True for a symlink, and on Windows for a junction and the like."""
    return stat.S_ISLNK(status.st_mode) or bool(getattr(status, "st_reparse_tag", 0) & ELSEWHERE)
