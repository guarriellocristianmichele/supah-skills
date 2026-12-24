"""One module per framework: which routes a project has. Reading them is static, nothing of the project runs.

A module defines:
  NAME            the framework as the inventory names it ("nextjs")
  uses(project)   True when the project is one of this framework (project.packages)
  read(project)   a Found: its routes, and what the import graph cannot know about them

project is a Project (project.py): root, files, packages, read(file), resolve(spec, importer). Every file a Found
names, but the place of a route, is one of project.files, and every route a layout names is in routes.

To add a framework, add its module here and its name to READERS. Grouping files into units is inventory.py's work.
A reader of tables written in JavaScript starts from _code.py, which finds them, follows their values and makes the Found.
"""
import importlib
from collections import namedtuple

# name: the full path as declared. pages: the files it shows, its page first. file, line: where it is declared; a route
# declared by the place of its file has no line. Routes with one name or one page are one surface, named by the first.
Route = namedtuple("Route", "name pages file line", defaults=(None,))
# A route that could not be read: its route or path as written, its place, and why, one of "dynamic path", "dynamic page",
# "handler not found" and "page not found".
Unread = namedtuple("Unread", "route file line reason")
# routes: [Route] in the order declared. layouts: {file: the names of the routes it is drawn around}.
# edges: {file: {files}} it reaches with no import. unread: [Unread]. tables: {file: {files}} for a file that holds a route
# table: all it reaches, in place of its imports. The pages it lists are left out, or a page that imports the router to
# navigate would reach every other page. So with a file that lists components for others to use, an Angular module.
Found = namedtuple("Found", "routes layouts edges unread tables", defaults=((), {}, {}, (), {}))

# the first that knows the project reads it
READERS = ("nextjs", "nuxt", "sveltekit", "astro", "react_router_config", "react_router_code", "react_router",
           "vue_router", "angular")


def reader_for(project):
    """The module that reads the project's routes, or None when its framework is none of them."""
    modules = (importlib.import_module("%s.%s" % (__name__, name)) for name in READERS)
    return next((m for m in modules if m.uses(project)), None)
