"""The pages of Filament's panels, for the versions 3 to 5: what a panel provider registers, and the address that
Filament gives each resource and page. Stdlib only.

read() gives a Declared for each page as routing.py does for the route files, its handler a Screen: the classes that draw
it, that of the resource first, so that the pages of one resource are one surface. The form, table, widgets and relation
managers follow from there (reach.py).
"""
import fnmatch
import posixpath
import re
from collections import namedtuple

from laravel import listing, routing
from laravel.app import DEEPEST, Budget, Scope, bare
from laravel.handlers import MOST_FOLLOWED, Body, argument, called, calls, of_method, own_method, value_of
from laravel.php import MEMBER_OF, MOST_CONDITIONS, Expr, as_written, closure_of
from laravel.returns import returned_exprs
from laravel.words import kebab, plural, plural_studly, singular

# What a page shows. files: of its classes, the one that stands for its surface first. beside: what its code does not
# name. reason: why its classes are not known, or None.
Screen = namedtuple("Screen", "files beside reason", defaults=((), None))
# What a class says of itself. text: a string, "" when it says nothing, None when that cannot be told. at: the Expr
# that says it, or None.
Said = namedtuple("Said", "text at")
# The resource that another sits below. cls: its Class, None when it is not one of the project. parameter: of the route
# between them, or None. at: the Expr that names it, or None.
Parent = namedtuple("Parent", "cls parameter at")

RESOURCE, PAGE, CLUSTER = "resource", "page", "cluster"
RESOURCE_PAGE, SIMPLE_PAGE = "page of a resource", "simple page"  # a page of the second kind is not found in a folder
RESOURCES, PAGES = "resources", "pages"
MADE = "Filament\\Panel"
DASHBOARD = "Filament\\Pages\\Dashboard"
# the classes of Filament that a page can extend -> the slug they give it, None for one made from its name
SLUGS = {"Filament\\Pages\\Page": None, "Filament\\Pages\\SettingsPage": None, DASHBOARD: "/",
         "Filament\\Auth\\Pages\\EditProfile": "profile", "Filament\\Pages\\Auth\\EditProfile": "profile",
         "Filament\\Pages\\Tenancy\\EditTenantProfile": "profile", "Filament\\Pages\\Tenancy\\RegisterTenant": "new"}
HIDDEN = [name for name, slug in SLUGS.items() if slug == "profile"]  # $isDiscovered is false in them
KINDS = {"Filament\\Resources\\Resource": RESOURCE, "Filament\\Clusters\\Cluster": CLUSTER,
         **{name: PAGE for name in SLUGS if not name.endswith("RegisterTenant")}}
# the classes a package's own class can be taken for, by its name
GUESSES = ((lambda name: "\\Pages\\" in "\\" + name.partition("\\Resources\\")[2], RESOURCE_PAGE),
           (lambda name: name.endswith("Resource"), RESOURCE),
           (lambda name: "\\Pages\\" in name or name.endswith(("Page", "Dashboard")), PAGE),
           (lambda name: name.endswith("Cluster"), CLUSTER))
KNOWN = ("Filament\\", "Illuminate\\", "Livewire\\")  # no class of theirs that is not above is one of these
DISCOVERS = {"discoverresources": (RESOURCES,), "discoverpages": (PAGES,), "discoverwidgets": ("widgets",),
             "discoverclusters": (PAGES, RESOURCES)}
FOUND_AS = {RESOURCES: RESOURCE, PAGES: PAGE}
GROUPS = ("routes", "authenticatedroutes", "tenantroutes", "authenticatedtenantroutes")
CONDITIONS = ("when", "unless", "tap")  # they give the panel to a closure

# call: of the panel, that sets a page to sign in with. place, parameter: of its class among the arguments. folder, slug:
# the parts of its address, each with the call that sets another.
SignIn = namedtuple("SignIn", "call place parameter slug slug_call folder folder_call", defaults=("", None))
SIGN_IN = (
    SignIn("login", 0, "action", slug="login", slug_call="loginrouteslug"),
    SignIn("registration", 0, "action", slug="register", slug_call="registrationrouteslug"),
    SignIn("passwordreset", 0, "requestAction", slug="request", slug_call="requestpasswordresetrouteslug",
           folder="password-reset", folder_call="passwordresetrouteprefix"),
    SignIn("passwordreset", 1, "resetAction", slug="reset", slug_call="resetpasswordrouteslug",
           folder="password-reset", folder_call="passwordresetrouteprefix"),
    SignIn("emailverification", 0, "promptAction", slug="prompt", slug_call="emailverificationpromptrouteslug",
           folder="email-verification", folder_call="emailverificationrouteprefix"),
    SignIn("multifactorauthentication", 1, "setUpRequiredAction", slug="set-up",
           slug_call="setuprequiredmultifactorauthenticationrouteslug",
           folder="multi-factor-authentication", folder_call="multifactorauthenticationrouteprefix"))
# every call of a panel that decides which pages it has at which address, those that only add pages left out
SETTINGS = {"path", "domain", "domains", "tenant", "tenantdomain", "tenantrouteprefix", "profile", "tenantregistration",
            "tenantprofile", "requiresmultifactorauthentication",
            *(name for each in SIGN_IN for name in (each.call, each.slug_call, each.folder_call) if name)}
MOST_VARIANTS, MOST_PLACES = 20, 1000  # sets of calls that hold together, and of conditions they are looked for in
# the methods that give an address when a class overrides them, the one that wins first
SLUG_METHODS = {RESOURCE: ("getRoutePrefix", "getSlug", "getDefaultSlug", "resolveDefaultSlug"),
                PAGE: ("getRoutePath", "getSlug", "getDefaultSlug")}
OPTIONAL = re.compile(r"/?\{\w+\?\}")


def read(app):
    """([Declared] of the panels that an App registers, the route files that they load)."""
    panels = [cls for source in routing.providers(app) for cls in source.classes.values()
              if not cls.abstract and app.base(cls) == routing.PANEL]
    panels = [_Panel(app, of_method(app, cls, "panel")) for cls in panels]
    for source in routing.providers(app):
        for expr in routing.registered(source):
            panels.append(_Panel(app))
            panels[-1].make(Scope(app, source, cls=next(iter(source.classes.values()), None)), expr)
    return routing.last_of(route for panel in panels for route in panel.routes()), \
        {file for panel in panels for file in panel.loaded}


def kind(app, cls):
    """What a class is to Filament: RESOURCE, PAGE, CLUSTER, RESOURCE_PAGE, SIMPLE_PAGE, or None."""
    base = app.base(cls)
    if not base or base in KINDS:
        return KINDS.get(base)
    if base.startswith("Filament\\Resources\\Pages\\"):
        return RESOURCE_PAGE
    if base.startswith(("Filament\\Pages\\", "Filament\\Auth\\Pages\\")):
        return SIMPLE_PAGE
    return None if base.startswith(KNOWN) else next((k for fits, k in GUESSES if fits(base)), None)


def is_linked(app, name):
    """True for a class that is named to link to it: a resource or a page."""
    cls = app.find(name)
    return bool(cls) and kind(app, cls) not in (None, CLUSTER)


class _Panel:
    """What the code that sets a panel up registers, the Body of a provider's panel() or what make() reads. calls: {the
    conditions they stand under: {method in lower case: (its number, the Scope of its arguments, them, its Expr)}} of
    those in SETTINGS, with each set of conditions the ones it lies in, the outer first. given: {method: (Scope,
    arguments)} of the last such calls that hold together. found: {RESOURCES, PAGES or "widgets": {name: Class}}."""

    def __init__(self, app, body=None):
        self.app, self.version = app, app.version("filament/filament") or 5
        self.calls, self.given, self.groups, self.out = {(): {}}, {}, [], []
        self.under = ()  # the conditions of the code that is being read, or None for more than MOST_CONDITIONS
        self.number, self.made = 0, False  # how many settings were read, and whether a panel was made
        self.found = {RESOURCES: {}, PAGES: {}, "widgets": {}}
        self.loaded, self.discovered = set(), set()  # route files, and what discover() was asked for
        self.budget, self.open = Budget(MOST_FOLLOWED), set()
        if body and body.params:
            self.walk(body, {"$" + body.params[0].name})

    def make(self, scope, expr):
        """Read a panel that is given as an Expr, or as a function that returns it: `Panel::make()->path('admin')`."""
        expr = scope.held(expr)
        code = (closure_of(expr) or (None, expr))[1]
        self.walk(Body(scope, code, ()), set())
        if not self.made:
            self.miss(expr, "dynamic page")

    # --- what the code does with the panel

    def walk(self, body, held, depth=0):
        """Read the calls on the panel in a Body. held: the variables that hold it."""
        source, scope, i = body.code.source, body.scope, body.code.start
        while i < min(body.code.end, len(source.tokens)):
            if not depth:
                self.budget.renew()
            token, before = source.tokens[i], source.text(i - 1)
            chain, after = (), i + 1
            made = token.kind == "name" and source.text(i + 1) == "::" and source.text(i + 2) == "make" and \
                source.resolve(token.text) == MADE
            self.made = self.made or made
            if (token.text in held or made) and source.text(i + 1) in MEMBER_OF:
                if before == "=":
                    held.add(source.text(i - 2))
                chain, after = source.chain(i + 1)
            elif token.kind == "name" and before in MEMBER_OF and source.text(i + 1) == "(":
                given = source.arguments(i + 1)
                panels = [place for place, e in enumerate(given) if e.end - e.start == 1 and source.text(e.start) in held]
                under = self.under
                self.under = self.beneath(body.code, i) if panels else under
                if panels:  # parent::panel($panel), or a method of its own
                    on = source.text(i - 2).lower()
                    method = own_method(self.app, scope, "static" if on == "$this" else on, token.text)
                    if method and method.body:
                        names = {"$" + p.name for place, p in enumerate(method.params) if place in panels}
                        self.enter(called(self.app, scope.cls, method, scope, given), names, depth + 1,
                                   Expr(source, i - 2, source.skip(i + 1)))
                    chain, after = source.chain(source.skip(i + 1))
                self.under = under
            under = self.under
            self.under = self.beneath(body.code, i) if chain else under
            for place, name, arguments in chain:
                self.call(scope, name, arguments, depth, Expr(source, place, source.skip(place + 1)))
            self.under = under
            i = after if chain else i + 1

    def beneath(self, code, i):
        """`under` for the token at i of a body."""
        more = None if self.under is None else code.source.conditions(code.start, i)
        if more is None or len(self.under) + len(more) > MOST_CONDITIONS:
            return None
        return self.under + tuple((code.source.path, *each) for each in more)

    def enter(self, body, held, depth, at):
        """Read a Body that the Expr at gives the panel to. One that is being read already does nothing more."""
        key = (body.code, frozenset(held), tuple(sorted(body.scope.names.items())))
        if key in self.open:
            return
        if depth > DEEPEST or not self.budget.spend():
            self.miss(at, "dynamic page")
            return
        self.open.add(key)
        self.walk(body, held, depth)
        self.open.remove(key)

    def call(self, scope, name, given, depth, call):
        first = value_of(given)
        if name in CONDITIONS:
            sure, under = name == "tap" or name == "when" and as_written(given[0]).lower() == "true" if given else True, self.under
            for at, closure in ((e, closure_of(e)) for e in given):
                if closure:
                    if under is not None and not sure:
                        self.under = *under, (at.source.path, at.start, at is given[-1] and len(given) > 2)
                    self.enter(Body(scope, closure[1], closure[0]), {"$" + p.name for p in closure[0][:1]}, depth + 1, at)
                    self.under = under
        elif name in self.found and first:
            values = scope.strings(first)
            for cls in filter(None, map(self.app.find, values.strings)):
                self.found[name][cls.name] = cls
            if not values.whole and name != "widgets":
                self.miss(first, "dynamic page")
        elif name in DISCOVERS:
            self.discover(scope, DISCOVERS[name], argument(given, 0, "in"), argument(given, 1, "for"))
        elif name in ("plugin", "plugins") and first:
            for _, value in scope.items(first) or [(None, first)]:
                self.plugin(scope, value, depth)
        elif name in GROUPS and first:
            self.groups.append((name, scope, first))
        elif name in SETTINGS:
            self.setting(scope, name, tuple(given), call)

    def setting(self, scope, name, given, at):
        """Keep a call that sets something, unless it stands under too many conditions, or under one too many."""
        under = self.under
        if under is None or under not in self.calls and len(self.calls) + len(under) > MOST_PLACES:
            self.miss(value_of(given) or at, "dynamic path", name)
            return
        if under not in self.calls:
            for n in range(1, len(under) + 1):
                self.calls.setdefault(under[:n], {})
        self.number += 1
        self.calls[under][name] = self.number, scope, given, at

    def plugin(self, scope, expr, depth):
        """Read what a plugin of the project registers. One of a package adds pages of its own, which are not looked for."""
        source, a, _ = bare(expr)
        cls = self.app.find(scope.class_named(source.text(a + (source.text(a).lower() == "new"))))
        body = cls and of_method(self.app, cls, "register")
        if body and body.params:
            self.enter(body, {"$" + body.params[0].name}, depth + 1, expr)

    def discover(self, scope, wanted, folder, namespace):
        """Find the classes below a folder, as Filament does: those that can be made and do not hide."""
        path, namespace = scope.path(folder), scope.one(namespace)
        if not path or namespace is None:
            if folder and wanted != ("widgets",):
                self.miss(folder, "dynamic page")
            return
        if (path, namespace, wanted) in self.discovered:
            return
        self.discovered.add((path, namespace, wanted))
        for place in self.places(path):
            for file in self.app.files(place, ".php"):
                source, name = self.app.source(file), file[len(place) + 1:-len(".php")].replace("/", "\\")
                cls = source and source.classes.get(name.rpartition("\\")[2].lower())
                if not cls or cls.abstract or "*" not in namespace and cls.name != namespace.strip("\\") + "\\" + name:
                    continue
                for each in wanted:
                    if (each == "widgets" or kind(self.app, cls) == FOUND_AS[each]) and not self.hides(cls):
                        self.found[each][cls.name] = cls

    def places(self, path):
        """The folders a path stands for, each `*` in it the name of one."""
        found = [""]
        for part in path.split("/"):
            names = {f: [part] if "*" not in part else [
                name for name in sorted(self.app.listing(f or ".")) if fnmatch.fnmatchcase(name, part)]
                     for f in found}
            found = [posixpath.join(f, name) for f in found for name in names[f]]
        return found

    def hides(self, cls):
        """True for a class whose $isDiscovered is false."""
        declared = self.app.property(cls, "isDiscovered")
        if not declared:
            return self.app.base(cls) in HIDDEN
        expr = declared[1]
        return bool(expr) and expr.source.written(expr.start, expr.end).lower() == "false"

    # --- the pages and their addresses

    def routes(self):
        """[Declared], in the order Filament registers them, for each set of calls that hold together."""
        for self.given in self.variants():
            self.addresses()
        return self.out

    def variants(self):
        """The dicts that `given` can be: what is always set, and with it what each condition sets. Of two conditions that
        do not lie in one another each counts alone, since nobody can say that they hold together."""
        chosen = {under[:-1] for under in self.calls if under and under[-1][-1]}  # one of the branches is always taken
        found = {}
        for under in self.calls:
            if under in chosen:
                continue
            holds = [self.calls[under[:n]] for n in range(len(under) + 1)]
            last = {name: max(each[name] for each in holds if name in each) for name in set().union(*holds)}
            given = {name: (scope, arguments) for name, (_, scope, arguments, _) in last.items()}
            key = tuple(sorted((name, arguments) for name, (_, arguments) in given.items()))
            if key in found:
                continue
            if len(found) == MOST_VARIANTS:
                name, (_, _, arguments, at) = max(last.items(), key=lambda item: item[1][0])
                self.miss(value_of(arguments) or at, "dynamic path", name)
                break
            found[key] = given
        return list(found.values())

    def addresses(self):
        """Add the pages with the addresses that `given` makes."""
        root, domain = self.string_of("path"), self.host("domain") or self.host("domains")
        inner, inner_domain = root, domain  # what a panel with a tenant keeps below it
        if "tenant" in self.given and self.string_of("tenant") != "":
            inner_domain = self.host("tenantdomain")
            if not inner_domain:
                inner, inner_domain = _join(root, self.string_of("tenantrouteprefix"), "{tenant}"), domain
        for name, scope, routes in self.groups:
            found, loaded = routing.within(self.app, scope, routes,
                                           *((inner, inner_domain) if "tenant" in name else (root, domain)))
            self.out += found
            self.loaded |= loaded
        self.sign_in(root, domain)
        for name, path, on in (("profile", root, domain), ("tenantregistration", root, domain),
                               ("tenantprofile", inner, inner_domain)):
            cls, expr = self.class_of(name, 0, "page")
            if cls:
                self.page(cls, path, on)
            elif expr:
                self.miss(expr, "dynamic page")
        for cls in self.found[PAGES].values():
            if kind(self.app, cls) == PAGE:
                self.page(cls, inner, inner_domain)
        for cls in self.found[RESOURCES].values():
            if kind(self.app, cls) == RESOURCE:
                self.resource(cls, inner, inner_domain)

    def string_of(self, name, usual=""):
        """The string a call of the panel sets, usual without the call, None when it cannot be told."""
        scope, given = self.given.get(name, (None, ()))
        return scope.one(value_of(given)) if given else usual

    def host(self, name):
        """The first host a call of the panel sets, as written when it cannot be told, or None."""
        scope, given = self.given.get(name, (None, ()))
        value = value_of(given)
        return next(filter(None, scope.strings(value).strings), as_written(value)) if value else None

    def class_of(self, name, place, parameter):
        """(the Class that a call of the panel sets, None when it is not one of the project, and the Expr that names it
        when that cannot be told or it is one)."""
        scope, given = self.given.get(name, (None, ()))
        expr = argument(given, place, parameter)
        named = scope.one(expr) if expr else ""
        cls = self.app.find(named) if named else None
        return cls, expr if cls or named is None else None

    def add(self, path, domain, at, screen, written=None):
        """Add what the address path shows. at: the Expr or the Class that says so."""
        source, place = at.source, at.start if isinstance(at, Expr) else at.at
        written = written or (as_written(at) if isinstance(at, Expr) else _short(at))
        self.out.append(routing.Declared(path, written, "panel", screen, domain, source.path, source.line(place)))

    def miss(self, at, reason=None, written=None):
        """Add what has no address that can be told."""
        self.add(None, None, at, Screen((), reason=reason), written)

    def sign_in(self, root, domain):
        """The pages of SIGN_IN, those that a class of the project shows."""
        for page in SIGN_IN:
            cls, expr = self.class_of(page.call, page.place, page.parameter)
            if not expr or page.call == "multifactorauthentication" and not self.asks_for_two_factors():
                continue
            path = _join(root, self.string_of(page.folder_call, page.folder), self.string_of(page.slug_call, page.slug))
            screen = Screen((cls.source.path,)) if cls else Screen((), reason="dynamic page")
            self.add(path, domain, expr, screen, page.call)

    def asks_for_two_factors(self):
        _, given = self.given["multifactorauthentication"]
        asked = self.given.get("requiresmultifactorauthentication", (None, None))[1]
        expr = argument(given, 2, "isRequired") if asked is None else asked[0] if asked else None
        return as_written(expr).lower() != "false" if expr else asked is not None

    def page(self, cls, root, domain):
        """Add a page that is no part of a resource."""
        path = self.below(cls)
        if path.text is None or root is None:
            return self.miss(path.at or cls, written=path.text)
        beside = ()
        own = of_method(self.app, cls, "getWidgets")
        # it shows those of the panel, unless it gives others; Filament's own are again those of the panel
        if self.app.base(cls) == DASHBOARD and (not own or any(
                call.name == "getWidgets" and not self.app.find(call.on or "") for call in calls(self.app, own))):
            beside = tuple(widget.source.path for widget in self.found["widgets"].values())
        return self.add(_join(root, path.text), domain, cls, Screen((cls.source.path,), beside))

    def resource(self, cls, root, domain):
        """Add the pages of a resource, that at its own address first."""
        path, (pages, missed) = self.below(cls), listing.pages(self.app, cls) or ([], [cls])
        if (path.text is None or root is None) and (pages or missed):
            self.miss(path.at or cls, written=path.text)
            return
        if missed and not pages:
            self.add(_join(root, path.text), domain, cls, Screen((), reason="dynamic page"))
        own = next((p for p in pages if p.path is not None and not OPTIONAL.sub("", p.path).strip("/")), None)
        for page in ([own._replace(path="")] if own else []) + [p for p in pages if p.path is None or p.path.strip("/")]:
            if page.path is None:
                self.miss(page.at)
            else:
                files = (cls.source.path, *([page.page.source.path] if page.page else ()))
                self.add(_join(root, path.text, page.path), domain, page.at, Screen(files))
        for at in missed if pages else ():
            self.miss(at, "dynamic page")

    def below(self, cls, depth=0):
        """The Said of the path of a page or a resource below its panel: its cluster or its parent, then its slug."""
        slug, parent = self.slug(cls), self.parent(cls)
        if parent:
            above = self.below(parent.cls, depth + 1) if parent.cls and depth < DEEPEST else Said(None, parent.at)
            if above.text is None or parent.parameter is None:
                return Said(None, above.at or parent.at)
            return slug if slug.text is None else Said("%s/{%s}/%s" % (above.text, parent.parameter, slug.text), None)
        cluster = self.said(cls, ("getCluster",), "cluster")
        if cluster.text == "":
            return slug
        found = cluster.text and self.app.find(cluster.text)
        above = self.slug(found) if found else Said(None, cluster.at)
        return Said(None, cluster.at) if above.text is None else \
            slug if slug.text is None else Said(above.text + "/" + slug.text, None)

    def parent(self, cls):
        """The Parent of a resource that sits below another, or None."""
        if kind(self.app, cls) != RESOURCE:
            return None
        named, parameter = self.said(cls, ("getParentResource",), "parentResource"), None
        registration = of_method(self.app, cls, "getParentResourceRegistration")
        for call in calls(self.app, registration) if registration else ():
            if call.name == "asParent" and call.on:
                named = Said(call.on, None)
            elif call.name == "inverseRelationship" and call.arguments:
                parameter = call.scope.one(call.arguments[0])
        if named.text == "":
            return None
        found = named.text and self.app.find(named.text)
        if found and not parameter:
            model = self.said(found, ("getModel",), "model").text
            parameter = _before(_short(found), "Resource") if model == "" else model and model.rpartition("\\")[2]
        return Parent(found, parameter and kebab(singular(parameter), "_"), named.at)

    def slug(self, cls):
        """The Said of the last part of an address, written or made from the name of the class."""
        what, base, name = kind(self.app, cls), self.app.base(cls), _short(cls)
        said = self.said(cls, SLUG_METHODS.get(what, SLUG_METHODS[PAGE]), "routePath" if base == DASHBOARD else "slug")
        if said.text is None or said.text.strip():
            return said
        if base not in KINDS and base not in SLUGS:  # of a package, which can give it one
            return Said(None, None)
        if what == RESOURCE:
            return Said(_of_resource(cls.name, self.version), None)
        return Said(SLUGS.get(base) or _slug(_before(name, "Cluster") if what == CLUSTER else name), None)

    def said(self, cls, methods, name):
        """The Said of a class that overrides one of methods, else of its property."""
        for method in methods:
            body = of_method(self.app, cls, method)
            if body:
                exprs = returned_exprs(body.code)
                strings = {body.scope.one(e) for e in exprs}
                return Said(strings.pop() if len(strings) == 1 else None, exprs[0] if exprs else None)
        scope, expr = self.app.property(cls, name) or (None, None)
        return Said(scope.one(expr), expr) if expr else Said("", None)


def _of_resource(name, version):
    """The slug Filament makes from the full name of a resource. Since version 4 a folder named after the resource
    counts once."""
    folders, _, short = name.rpartition("\\")
    inside = name.rpartition("\\Resources\\")[2] if "\\Resources\\" in name else short
    own = _before(short, "Resource")
    if version < 4:
        text = plural(_before(inside, "Resource"))
    elif folders and plural_studly(own) == folders.rpartition("\\")[2]:
        text = inside.rpartition("\\")[0] or folders.rpartition("\\")[2]
    else:
        text = plural_studly(_before(inside, "Resource"))
    return "/".join(map(_slug, text.split("\\")))


def _short(cls):
    return cls.name.rpartition("\\")[2]


def _before(text, last):
    """The text before the last place that reads last, all of it without one."""
    return text.rpartition(last)[0] if last in text else text


def _slug(name):
    return re.sub("[-_]+", "-", kebab(name)).strip("-")


def _join(*parts):
    """The path of several parts, or None when one of them cannot be told."""
    return None if None in parts else routing.full("/".join(parts))
