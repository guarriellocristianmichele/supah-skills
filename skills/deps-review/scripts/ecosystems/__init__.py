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
                outdated       [{name, installed, wanted, latest, update, dev, repository, sources}]
                advisories     [{package, installed, advisory, aliases, title, url, severity, first_fixed, sources}]
                not_sent       [{name, reason}] packages kept off every request, and why
                notes          [str] anything partial: a missing tool, a failed command, an unreachable host
              Every outdated entry and advisory names its sources, so a claim without one never appears.
  upgrade_command(manager, name, version) -> str, the command that moves one package to version
"""
import importlib
import pkgutil


def load():
    return [importlib.import_module("%s.%s" % (__name__, m.name))
            for m in sorted(pkgutil.iter_modules(__path__), key=lambda m: m.name) if not m.name.startswith("_")]


def report(manager):
    """An empty report for a module to fill."""
    return {"manager": manager, "dependencies": [], "outdated": [], "advisories": [], "not_sent": [], "notes": []}
