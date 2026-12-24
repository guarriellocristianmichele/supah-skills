"""What the design scanner and its inventory share: which files they read, reading one, and the names a frontend project
gives its folders and components. Stdlib only."""
import os
import re

import blade

EXTS = {".html", ".htm", ".css", ".scss", ".less", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".vue", ".svelte", ".astro",
        blade.EXT, blade.PHP_EXT}
PHP_EXTS = {blade.EXT, blade.PHP_EXT}
STYLE_EXTS = {".css", ".scss", ".less"}
# the import aliases frameworks and their starters set up: prefix -> the folders it stands for, below the root
ALIASES = (("~~/", ("",)), ("@@/", ("",)), ("@/", ("src/", "", "resources/js/")), ("~/", ("src/", "app/", "")),
           ("$lib/", ("src/lib/",)))
READ_AS = {}  # path -> the encoding a file that is not UTF-8 was read with


def split_ext(path):
    """(stem, extension) of a path, the extension that says how the file is read: `card.blade.php` is Blade."""
    if path.lower().endswith(blade.EXT):
        return path[:-len(blade.EXT)], blade.EXT
    stem, ext = os.path.splitext(path)
    return stem, ext.lower()


def read(path, name=None):
    """A file's text: UTF-8, else cp1252 (Windows Latin-1), else Latin-1, which decodes any byte.
    A fallback is recorded in READ_AS under name (default path), so a scan reports it instead of matching
    replacement characters."""
    with open(path, "rb") as f:
        data = f.read()
    for encoding in ("utf-8", "cp1252", "latin-1"):
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if encoding != "utf-8":
            READ_AS[name or path] = encoding
        return text.replace("\r\n", "\n").replace("\r", "\n")


def pascal(text):
    """The component name of a file or tag name: `base-button` is BaseButton."""
    return "".join(p[:1].upper() + p[1:] for p in re.split(r"[-_]", text) if p)
