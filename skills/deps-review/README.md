# deps-review

Reviews a project's dependencies with a source for every claim. `audit` lists each outdated package with its installed, wanted and latest version, and each known advisory with its link and the first version that fixes it. It changes no file in your project, and private package names never leave your machine.

*Versione italiana in fondo: [Italiano](#italiano).*

## Install

```sh
npx skills@latest add guarriellocristianmichele/supah-skills -s deps-review
claude plugin install deps-review --marketplace guarriellocristianmichele/supah-skills --scope user
```

Every route and scope is in the [repository README](../../README.md#installation-1-minute-setup). Requirements: Python 3.10 or newer on `PATH`, standard library only, git, and the project's package manager (npm, pnpm, yarn, Composer or pip, plus `pip-audit` if you have it) for the best results.

## Use

```text
/deps-review audit
/deps-review audit apps/web
```

It covers npm, pnpm and yarn projects (`package.json` with `package-lock.json`, `pnpm-lock.yaml` or `yarn.lock`), Composer projects such as Laravel and Symfony apps (`composer.json` with `composer.lock`), and Python projects: `pyproject.toml` (standard, uv or Poetry), requirements files with their `-r` includes, `uv.lock` and `poetry.lock`. Each `package.json` or `composer.json`, and each folder with a `pyproject.toml` or requirements files, is its own manifest.

## Where the data comes from

The package manager's own commands come first (`npm outdated --json` and `npm audit --json`, the pnpm and yarn equivalents, or `composer outdated --direct --format=json` and `composer audit --format=json` against `composer.lock`), so the results match what those tools tell you. Two direct calls fill the gaps:

- [OSV](https://osv.dev) for advisories the package manager missed, and for the first fixed version, which `npm audit` does not give;
- the npm registry or Packagist for each outdated package's repository link, and for the latest version when the package manager can't say (yarn 2 and later have no outdated command) or can't run.

Composer names the latest version but not the newest one your constraint allows, so `wanted` shows `unknown` unless the latest version fits the constraint.

Python works the same way. `pip list --outdated --format=json` reads the project's virtual environment (`.venv`, `venv` or `env`) straight from disk, and `pip-audit -f json` checks the pinned versions when it's installed; PyPI gives latest versions and repository links, and OSV the advisories `pip-audit` missed. Without `pip-audit`, the report says so and OSV answers alone.

Every outdated package and advisory in the report names its sources. An advisory both sources know is listed once.

## Network and privacy

The first run asks before anything leaves the machine, and remembers the answer:

- `allow`: the package manager's commands, plus OSV and the npm registry or Packagist for public packages only;
- `package-manager`: only the package manager's commands, which reach the registries your project already uses;
- `offline`: nothing at all; dependencies as declared and locked.

Packages from your own scope, from a scope or registry that `.npmrc`, `.yarnrc` or `.yarnrc.yml` points elsewhere, packages your lockfile resolves from another registry or a tarball URL, and path, workspace, git and URL dependencies are kept off every request. In Python projects the same goes for your own package, path, editable, git and URL requirements, and packages pinned to or locked from another index. A default index other than PyPI (in a requirements file, `pyproject.toml`, `uv.toml`, `pip.conf` or a `PIP_` or `UV_` variable), or a config file that can't be read, keeps every package home; an extra index keeps home every package your lockfile doesn't take from PyPI. For Composer the same goes for any package `composer.lock` did not take from Packagist (a private Composer repository, a VCS repository, a path or artifact package), for your own vendor's packages unless Packagist served them, and for packages not in the lock yet when `repositories`, a disabled Packagist or an `auth.json` host points elsewhere; a configuration file it cannot read counts the same way. The report lists each one under `not sent` with its reason, and counts the commands and requests the run made.

The review never runs your project's code. Any pnpmfile, or a mention of one in `.npmrc`, `pnpm-workspace.yaml` or `package.json`, and any `yarnPath` or `plugins` in `.yarnrc.yml` or `yarn-path` in `.yarnrc`, means no package manager command: the registry and OSV fill in, and the report says why. Composer runs with plugins and scripts off, and with a fresh, empty home and cache outside your project. It doesn't run at all when the project has a private package, because `composer audit` sends every locked package name to Packagist; nor with a `path` or `artifact` repository or one with a local URL, since composer would run git inside that folder; nor with a `config` setting beyond the usual ones (`sort-packages`, `optimize-autoloader`, `preferred-install`, `allow-plugins`, `platform` and a few more) that could change where it reads or fetches. Packagist and OSV fill in, for public packages only. An `npmScopes` setting in `.yarnrc.yml` keeps every scoped package off the requests. Your project's Python interpreter never runs: pip only reads the virtual environment, and is skipped when that environment holds a private package that isn't an editable install, since pip would ask its index about it; `pip-audit` gets only the public pinned versions and installs nothing. The package manager comes from your `PATH`, never from inside the repository. A `.deps-review/` folder that git tracks, or that is a link, is refused before anything runs, so a choice committed by someone else can't skip the first question; where git can't confirm the folder is untracked, the run asks again.

## What a run looks like

```text
package.json (npm, npm)
  advisories (7)
    DEP-001 critical minimist 1.2.5  GHSA-xvch-5gv4-984h  first fixed 1.2.6  Prototype Pollution in minimist  https://github.com/advisories/GHSA-xvch-5gv4-984h  [npm audit, OSV]
  outdated (5)
    DEP-010 lodash 4.17.20 -> wanted 4.18.1, latest 4.18.1 (minor)  https://github.com/lodash/lodash  [npm outdated, registry.npmjs.org]
  not sent (5): @acme-internal/logger (private registry), @shopfront/design-tokens (own scope), chart-kit (private registry), legacy-charts (vcs), local-utils (path)

sent: 2 commands, 12 HTTP requests (api.osv.dev 8, registry.npmjs.org 4)
Next: `npm install minimist@1.2.6`, then `/deps-review audit` (fixes GHSA-xvch-5gv4-984h, critical, in minimist 1.2.5)
```

## State

The skill keeps its state in `.deps-review/` at the repository root and adds the folder to `.git/info/exclude`, so it never shows up in `git status`: `STATUS.md`, the manifests in `inventory.md`, the findings in `findings.md` and `findings.json`, and your network choice. Findings keep their `DEP-` number from one run to the next, and one that disappears after an upgrade is marked fixed.

## Italiano

Controlla le dipendenze di un progetto con una fonte per ogni affermazione. `audit` elenca ogni pacchetto non aggiornato con la versione installata, quella ammessa dal manifest e l'ultima, e ogni vulnerabilità nota con il link all'advisory e la prima versione che la corregge. Non modifica nessun file del progetto, e i nomi dei pacchetti privati non escono dalla tua macchina.

Installazione: `npx skills@latest add guarriellocristianmichele/supah-skills -s deps-review`, oppure come plugin di Claude Code con `claude plugin install deps-review --marketplace guarriellocristianmichele/supah-skills --scope user`. Richiede Python 3.10 o superiore, git e, per risultati completi, il package manager del progetto (npm, pnpm, yarn, Composer o pip, più `pip-audit` se c'è). Copre anche i progetti Composer, come le applicazioni Laravel e Symfony.

- Prima usa i comandi del package manager (`npm outdated --json`, `npm audit --json`, gli equivalenti di pnpm e yarn, oppure `composer outdated --direct --format=json` e `composer audit --format=json` sul `composer.lock`), poi completa con OSV, per gli advisory mancanti e la prima versione corretta, e con il registry di npm o Packagist per il link al repository. Composer indica l'ultima versione ma non quella più recente ammessa dal vincolo, quindi `wanted` resta `unknown` quando l'ultima versione non rientra nel vincolo.
- Nei progetti Python legge `pyproject.toml` (standard, uv o Poetry), i file requirements con i loro `-r`, `uv.lock` e `poetry.lock`. Lancia `pip list --outdated` sull'ambiente virtuale del progetto, letto dal disco senza eseguire il suo interprete (e salta il comando se l'ambiente contiene un pacchetto privato non installato in modalità editable), e `pip-audit` sulle versioni pubbliche fissate, se è installato; PyPI e OSV completano. Senza `pip-audit` il report lo dice e usa solo OSV.
- Alla prima esecuzione chiede cosa può uscire dalla macchina e ricorda la risposta: `allow` (comandi del package manager più OSV e registry, solo per i pacchetti pubblici), `package-manager` (solo i comandi del package manager) oppure `offline` (niente rete).
- I pacchetti del tuo scope, quelli di scope o registry privati indicati in `.npmrc`, `.yarnrc` o `.yarnrc.yml`, quelli che il lockfile risolve da un altro registry o da un URL di tarball e le dipendenze da percorso locale, workspace, git o URL non finiscono mai in una richiesta: il report li elenca sotto `not sent` con il motivo. Per Composer vale lo stesso per ogni pacchetto che il `composer.lock` non ha preso da Packagist (repository Composer privato, repository VCS, pacchetto path o artifact), per i pacchetti del tuo vendor se non vengono da Packagist e per quelli non ancora nel lock quando `repositories`, Packagist disattivato o un host in `auth.json` indicano un'altra fonte, e lo stesso vale se uno di questi file non si riesce a leggere. In Python vale lo stesso per il tuo pacchetto, i requisiti da percorso, editable, git o URL e i pacchetti presi da un altro indice; un indice predefinito diverso da PyPI (in requirements, `pyproject.toml`, `uv.toml`, `pip.conf` o variabili `PIP_` e `UV_`) o un file di configurazione illeggibile tiene a casa tutti i pacchetti, e un indice extra tutti quelli che il lockfile non prende da PyPI.
- Non esegue mai codice del progetto: con un pnpmfile (anche solo citato in `.npmrc`, `pnpm-workspace.yaml` o `package.json`), con `yarnPath` o `plugins` in `.yarnrc.yml` o con `yarn-path` in `.yarnrc` salta i comandi del package manager e usa registry e OSV. Composer gira senza plugin e script, con una home e una cache nuove e vuote fuori dal progetto. Non viene lanciato se il progetto ha un pacchetto privato, perché `composer audit` manda a Packagist il nome di ogni pacchetto del lock; né con un repository `path` o `artifact` o con un URL locale, perché eseguirebbe git dentro quella cartella; né con un'impostazione `config` oltre quelle comuni (`sort-packages`, `optimize-autoloader`, `preferred-install`, `allow-plugins`, `platform` e poche altre). Packagist e OSV completano il quadro, solo per i pacchetti pubblici. Con `npmScopes` in `.yarnrc.yml` nessun pacchetto con scope esce dalla macchina. Il package manager viene dal `PATH`, mai da dentro il repository. Una cartella `.deps-review/` tracciata da git o che è un link viene rifiutata prima di fare qualsiasi cosa, e quando git non può confermare che la cartella è fuori dal repository la scelta salvata non vale e la domanda torna.
- Lo stato resta in `.deps-review/` alla radice del repository, esclusa da git tramite `.git/info/exclude`. Ogni problema tiene il suo numero `DEP-` tra un'esecuzione e l'altra, e ogni esecuzione finisce con il comando successivo da lanciare.
