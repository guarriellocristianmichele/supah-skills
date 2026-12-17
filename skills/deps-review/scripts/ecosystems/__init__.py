"""One module per ecosystem, found by load(): adding an ecosystem adds a file here and changes no other.

A module defines:
  NAME        its label in the ledger and the report ("npm")
  MANIFESTS   file names that make a folder one of its manifests, the preferred first ("package.json",)
  COMMANDS    the package manager commands it may run, as shown when the network choice is asked
  HOSTS       the hosts it calls directly besides OSV ("registry.npmjs.org",)
  audit(manifest, transport) -> report
              manifest is the absolute path of the manifest file; transport is the only way out
              (transport.py). The report is a dict:
                path, ecosystem, manager   filled in by deps.py, manager by the module
                dependencies   [{name, declared, installed, dev}] the manifest's direct dependencies
                outdated       [{name, installed, wanted, latest, update, dev, repository, requires, sources}]
                advisories     [{package, installed, advisory, aliases, title, url, severity, first_fixed, sources}]
                not_sent       [{name, reason}] packages kept off every request, and why
                notes          [str] anything partial: a missing tool, a failed command, an unreachable host
              Every outdated entry and advisory names its sources, so a claim without one never appears.
              Fill each outdated entry's `repository` (the registry's link): impact.py reads the changelog
              from it when it is on GitHub. `wanted` is the newest version the declared constraint allows:
              the package manager's, else versions.resolve_wanted over the registry's versions; None only
              when neither tells. `requires` ({name: constraint}) is what the latest version asks of other
              packages, from the registry's metadata (npm peerDependencies, Packagist require, PyPI
              requires_dist): plan keeps an upgrade with the packages it constrains (batches.py).
  CONSTRAINTS how versions.py reads this ecosystem's constraints: "npm", "composer" or "pep440"
  upgrade_command(manager, name, version) -> str, the command that moves one package to version
Optional, for end-of-life dates (impact.py):
  PURL        the package URL type ("npm", "composer", "pypi"): a dependency whose pkg:<PURL>/<name> is
              an endoflife.date identifier is reported as a framework, with its release cycle's dates
  purl(name) -> str, the package URL of name when the default quote(name) is not the right spelling
  runtimes(manifest, root) -> [{product, version, declared_in}], the runtime the project declares
              (product is the endoflife.date name: nodejs, php, python; declared_in a path and key)
"""
import importlib
import pkgutil


def load():
    return [importlib.import_module("%s.%s" % (__name__, m.name))
            for m in sorted(pkgutil.iter_modules(__path__), key=lambda m: m.name) if not m.name.startswith("_")]


def report(manager):
    """An empty report for a module to fill."""
    return {"manager": manager, "dependencies": [], "outdated": [], "advisories": [], "not_sent": [], "notes": [],
            "support": []}
