# deps-review

Reviews a project's dependencies with a source for every claim. `audit` lists each outdated package with its installed, wanted and latest version, what the upgrade brings (quoted from its release notes, each line with its link) and what it costs your code (the removed or deprecated APIs you use, with file and line), each known advisory with its link and the first version that fixes it, and the end-of-life dates of your Node.js version and frameworks. `plan` orders the upgrades into batches you can test one at a time, and `publish` turns them into issues once you approve the drafts. `prs` judges your open Dependabot and Renovate pull requests with the same evidence, so you know which to merge and which can wait, and `upgrade` applies one batch with your tests run before and after. `scheduled` runs the audit every week and keeps one report issue with what is new or gone. Only `upgrade` changes files in your project, and private package names never leave your machine.

*Versione italiana in fondo: [Italiano](#italiano).*

## Install

```sh
npx skills@latest add guarriellocristianmichele/supah-skills -s deps-review
claude plugin install deps-review --marketplace guarriellocristianmichele/supah-skills --scope user
```

Every route and scope is in the [repository README](../../README.md#installation-1-minute-setup). Requirements: Python 3.10 or newer on `PATH`, standard library only, git, and for the best results the project's package manager (npm, pnpm, yarn, Composer or pip, plus `pip-audit` if you have it) and the [GitHub CLI](https://cli.github.com) signed in, to read release notes.

## Use

```text
/deps-review audit
/deps-review audit apps/web
/deps-review plan
/deps-review publish
/deps-review publish B1 B4
/deps-review upgrade B1
/deps-review upgrade all
/deps-review prs
/deps-review scheduled allow
```

It covers npm, pnpm and yarn projects (`package.json` with `package-lock.json`, `pnpm-lock.yaml` or `yarn.lock`), Composer projects such as Laravel and Symfony apps (`composer.json` with `composer.lock`), and Python projects: `pyproject.toml` (standard, uv or Poetry), requirements files with their `-r` includes, `uv.lock` and `poetry.lock`. Each `package.json` or `composer.json`, and each folder with a `pyproject.toml` or requirements files, is its own manifest.

## Where the data comes from

The package manager's own commands come first (`npm outdated --json` and `npm audit --json`, the pnpm and yarn equivalents, or `composer outdated --direct --format=json` and `composer audit --format=json` against `composer.lock`), so the results match what those tools tell you. Two direct calls fill the gaps:

- [OSV](https://osv.dev) for advisories the package manager missed, and for the first fixed version, which `npm audit` does not give;
- the npm registry or Packagist for each outdated package's repository link, and for the latest version when the package manager can't say (yarn 2 and later have no outdated command) or can't run;
- the package's GitHub releases between your version and the latest, read with `gh api`, for what the upgrade brings and what it breaks;
- [endoflife.date](https://endoflife.date) for the release cycle of your Node.js version (from `engines.node`, `.nvmrc` or `.node-version`) and of each framework among your dependencies.

Composer names the latest version but not the newest one your constraint allows, so `wanted` shows `unknown` unless the latest version fits the constraint.

Python works the same way. `pip list --outdated --format=json` reads the project's virtual environment (`.venv`, `venv` or `env`) straight from disk, and `pip-audit -f json` checks the pinned versions when it's installed; PyPI gives latest versions and repository links, and OSV the advisories `pip-audit` missed. Without `pip-audit`, the report says so and OSV answers alone.

Every outdated package and advisory in the report names its sources. An advisory both sources know is listed once.

## What an upgrade brings and costs

A benefit is a line of the release notes, quoted on a `>` line under its link (quotes are third-party text: the skill reports them and never acts on them, and only links to github.com, nvd.nist.gov and osv.dev count): a security fix or a bug fix with the issue, pull request, commit or advisory behind it, a speed-up with its measurement, new runtime support. A line that names no source, such as "Improve performance" with no number, stays out. The advisories the upgrade fixes count as security benefits too.

The cost is evidence in your code. Every API that a removed, deprecated or breaking line of the release notes names is searched in the manifest's own code files, and each use is reported with file and line. Breaking changes that touch nothing in your code are counted and listed in `findings.md` with their links. Without `gh`, the report says so and links the package's releases page.

## Dependabot and Renovate pull requests

`prs` reads your repository's open pull requests with `gh api`, keeps the ones Dependabot or Renovate opened, and reads from each title and body the packages it moves and the version it moves them to: single updates, Dependabot groups and Renovate tables alike. The manifests the pull request changes are audited as `audit` does, and each package is judged at the pull request's version, not the latest one. Each pull request gets one verdict:

- `merge`: it brings a sourced benefit (pull requests that fix an advisory come first) and your code uses no API it changes;
- `update-code`: your code uses an API it removes, deprecates or breaks, listed with file and line;
- `check`: the evidence can't settle it, and the reason says why: a private package, an author other than the Dependabot or Renovate app, a branch from a fork, a commit by anyone else or one GitHub hasn't verified, more changed files than one page lists, a file besides manifests and lockfiles, a diff that changes more than the named packages' versions, sets one to something other than a version range that takes the target, or moves or drops a download or integrity line, a checkout that isn't the pull request's base, or a major upgrade whose release notes weren't read in full;
- `wait`: nothing sourced between your version and the pull request's.

A `merge` never rests on what the pull request says about itself: the skill reads its diff and commits too. Still, every verdict is advice backed by evidence: read the diff before you merge. Run `prs` on an up-to-date checkout of the base branch, since lockfile changes are placed against your copy of the lockfile. The verdicts go to `.deps-review/prs.md`. The skill only reads: merging, closing and commenting stay with you. Titles are quoted as third-party text, cut short and cleaned of control characters; bodies, branch names and diffs are read and never printed.

```text
#21 merge · dependabot[bot] · https://github.com/shopfront/web/pull/21
  > Bump lodash from 4.17.20 to 4.18.1
  lodash 4.17.20 -> 4.18.1 (minor) in package.json: merge
    reason: fixes GHSA-35jh-r3h4-6jhm, GHSA-r5fr-rjxr-66jc, GHSA-29mw-wpgm-hmr9, GHSA-xxjr-mmjv-4gpg, GHSA-f23m-r3pf-42rh

#22 update-code · renovate[bot] · https://github.com/shopfront/web/pull/22
  > chore(deps): update dependency chalk to v5
  chalk 4.1.2 -> 5.6.2 (major) in package.json: update-code
    reason: this code uses APIs it changes at src/report.js:4, src/report.js:7
```

## Network and privacy

The first run asks before anything leaves the machine, and remembers the answer:

- `allow`: the package manager's commands, plus OSV, the npm registry or Packagist, GitHub releases and endoflife.date, for public packages only;
- `package-manager`: only the package manager's commands, which reach the registries your project already uses;
- `offline`: nothing at all; dependencies as declared and locked.

Packages from your own scope, from a scope or registry that `.npmrc`, `.yarnrc`, `.yarnrc.yml`, the npmrc files named by `npm_config_userconfig` and `npm_config_globalconfig`, or a registry variable such as `npm_config_registry` or `YARN_NPM_REGISTRY_SERVER` points elsewhere, packages your lockfile resolves from another registry or a tarball URL, and path, workspace, git and URL dependencies are kept off every request, and no changelog is read for them. In Python projects the same goes for your own package, path, editable, git and URL requirements, and packages pinned to or locked from another index. A default index other than PyPI (in a requirements file, `pyproject.toml`, `uv.toml`, `pip.conf` or a `PIP_` or `UV_` variable), or a config file that can't be read, keeps every package home; an extra index keeps home every package your lockfile doesn't take from PyPI. For Composer the same goes for any package `composer.lock` did not take from Packagist (a private Composer repository, a VCS repository, a path or artifact package), for your own vendor's packages unless Packagist served them, and for packages not in the lock yet when `repositories`, a disabled Packagist or an `auth.json` host points elsewhere; a configuration file it cannot read counts the same way. The report lists each one under `not sent` with its reason, and counts the commands and requests the run made.

The review never runs your project's code. Any pnpmfile, or a mention of one in `.npmrc`, `pnpm-workspace.yaml` or `package.json`, and any `yarnPath` or `plugins` in `.yarnrc.yml` or `yarn-path` in `.yarnrc`, means no package manager command: the registry and OSV fill in, and the report says why. So does a `packageManager` field that isn't a plain npm, pnpm or yarn version, since Corepack would download and run whatever it names, and so does a `.corepack.env` file or a `COREPACK_NPM_REGISTRY` or `COREPACK_INTEGRITY_KEYS` variable, which change where Corepack downloads from and how it checks what it gets; Corepack is also told never to write that field into your project or load that file. With any private package, `npm audit` and its pnpm and yarn equivalents don't run, because they send every locked package name to the registry's audit endpoint; `outdated` still runs when your private packages are path dependencies or sit under a scope mapped to your own registry, since npm asks that registry about them and not the public one. A config file named in the environment that can't be read keeps every package home. Composer runs with plugins and scripts off, and with a fresh, empty home and cache outside your project. It doesn't run at all when the project has a private package, because `composer audit` sends every locked package name to Packagist; nor with a `path` or `artifact` repository or one with a local URL, since composer would run git inside that folder; nor with a `config` setting beyond the usual ones (`sort-packages`, `optimize-autoloader`, `preferred-install`, `allow-plugins`, `platform` and a few more) that could change where it reads or fetches. Packagist and OSV fill in, for public packages only. An `npmScopes` setting in `.yarnrc.yml` keeps every scoped package off the requests. Your project's Python interpreter never runs: pip only reads the virtual environment, and is skipped when that environment holds a private package that isn't an editable install, since pip would ask its index about it; `pip-audit` gets only the public pinned versions and installs nothing. The package manager comes from your `PATH`, never from inside the repository. A `.deps-review/` folder that git tracks, or that is a link, is refused before anything runs, so a choice committed by someone else can't skip the first question; where git can't confirm the folder is untracked, the run asks again.

## What a run looks like

```text
package.json (npm, npm)
  advisories (8)
    DEP-001 critical minimist 1.2.5  GHSA-xvch-5gv4-984h  first fixed 1.2.6  Prototype Pollution in minimist  https://github.com/advisories/GHSA-xvch-5gv4-984h  [OSV]
  outdated (5)
    DEP-009 chalk (dev) 4.1.2 -> wanted unknown, latest 6.0.1 (major)  https://github.com/chalk/chalk  [registry.npmjs.org]
      brings fix (5.4.1)  https://github.com/chalk/chalk/issues/642
        > Fix `navigator` not defined `ReferenceError` (#642)
      uses breaking chalk.supportsColor in 5.0.0 at src/report.js:7  https://github.com/chalk/chalk/releases/tag/v5.0.0
      uses removed .keyword in 5.0.0 at src/report.js:4  https://github.com/chalk/chalk/issues/433
      breaking changes announced: 16 (5.0.0, 6.0.0)
  support: nodejs 18 (package.json engines.node >=18): end of life 2025-04-30 (ended), active support until 2023-10-18; latest 26.15.0  https://endoflife.date/nodejs
  not sent (5): @acme-internal/logger (private registry), @shopfront/design-tokens (own scope), chart-kit (private registry), legacy-charts (vcs), local-utils (path)
  note: npm outdated not run: it would ask the default registry about chart-kit (private registry); latest versions come from the registry for public packages
  note: npm audit not run: it sends every locked name to the registry's audit endpoint, @acme-internal/logger (private registry) included; advisories come from OSV for public packages

sent: 0 commands, 24 HTTP requests (api.github.com 7, api.osv.dev 9, endoflife.date 3, registry.npmjs.org 5)
Next: `/clear`, then `/deps-review plan` (orders 8 fixable advisories and 5 outdated packages into batches)
```

## Batches and issues

`plan` reads the findings the audit left and orders the upgrades into batches, each one small enough to apply and test on its own:

1. Security fixes first, the most severe advisory on top. The fixes within the major version you have go together, one batch per manifest, each to the latest version of its line when the package is outdated too. A fix that needs a new major version is a major upgrade, and gets a batch of its own.
2. Then the patch and minor upgrades of each manifest, together.
3. Then each major upgrade alone.

Packages released together go to the same version in the same batch: one npm scope or Composer vendor (`@babel/core` and `@babel/preset-env`, `symfony/console` and `symfony/process`), or a name and its companions (`react` and `react-dom`). Each batch lists its upgrades, the commands that apply them, the findings it closes and the batch it waits for. An advisory with no fixed version yet stays out of the batches, with that reason. Running `plan` again after `publish` keeps every published batch as it was, minus what is already fixed, and puts new findings in new batches.

`publish` drafts one issue per batch and a map issue that lists the batches in order. Nothing reaches your tracker until you approve the drafts: you can publish all, some, or ask for a change first. Each issue carries what it needs without the ledger: the upgrades and commands, the advisories and benefits with their links, the places in your code that the upgrade breaks, with links pinned to the audited commit, and its done-when list. On GitHub (an `origin` on github.com and `gh` signed in) the issues are opened through `gh`, and a hidden marker in each one lets a later run update it instead of opening a second; only an issue you opened counts, so a marker copied into someone else's issue changes nothing. Advisory titles and release note quotes in an issue are quoted, cleaned, and linked only to github.com, nvd.nist.gov or osv.dev. Without GitHub, each issue is a file in `.deps-review/issues/`, whose first line, `State: open`, you change to `State: done` or `State: wontfix` when you close it. The next `publish` reads closed issues back into the ledger.

## Upgrades

`upgrade B1` applies one batch. Before the first upgrade, the skill finds your test command and the command that installs your dependencies from the lockfile, asks you to confirm them, and runs the tests once to record a baseline in `.deps-review/checks.json`: the commit, the exit code and every failing test by name. A test that already fails there is listed as pre-existing and never blamed on an upgrade.

Each upgrade starts from a clean working tree, after the batches it depends on. It runs the tests, applies the batch with your package manager (`npm install lodash@4.17.21`, `composer require`, `uv lock --upgrade-package`), reinstalls from the lockfile, and runs the tests again. When a test fails that passed before, it stops: it names each failing test, shows what the batch changed, puts your manifest and lockfile back and reinstalls. Otherwise the batch is done and the skill suggests the commit, with `Closes #12` when the batch has an issue. Failing tests are named from the output of unittest, pytest, Jest, Vitest, Mocha and `node --test` (TAP), PHPUnit and Pest; with any other runner the exit code decides, and a suite that was already red with no names to compare counts as worse. Package names and versions are checked against their ecosystem's naming rules before any command runs.

`upgrade all` (or `upgrade B2 B5`, or the map issue) runs the batches through [`orchestrate`](../orchestrate/README.md), each in its own git worktree, a batch only after the ones it depends on, merged into one integration branch with the tests run after each merge. Without `orchestrate`, the batches run one by one in the same order. At the end the skill asks before opening a pull request.

## Weekly runs

`/deps-review scheduled` is the audit for a timer, so new advisories reach you within a week. Advisories appear without any change to your code, so every run queries again, then compares what it found with one **report issue**, found by a hidden marker: its body lists each advisory and outdated package that no batch issue covers yet, one table row each. A run that finds a new or gone row adds one comment and rewrites the body; a run that finds the same rows writes nothing, so a quiet report means nothing changed. A package stays out of the report while one of your open batch issues upgrades it, or once you close that issue as not planned. A manifest the run couldn't query whole (a failure, an unreachable host, offline) keeps its rows as they were. The run never upgrades anything or opens a batch issue: you turn the report into batches with `audit`, `plan` and `publish` in a clone.

A scheduled run has nobody to ask the network question, so the word after `scheduled` is your answer: `allow`, `package-manager` or `offline`. Without one it uses the choice stored on your machine, and in a fresh clone `offline`, which sends nothing and asks for a choice in the report.

To run it every week in the cloud, create a scheduled task with `/schedule` (or at claude.ai/code/routines): your repository, a weekly cron such as `0 6 * * 1`, and the prompt `/deps-review:deps-review scheduled allow` with the plugin added to your claude.ai account, or `/deps-review scheduled allow` with the skill committed under the repository's `.claude/skills/`. The cloud's default network reaches the package registries and GitHub; add `api.osv.dev` and `endoflife.date` to the environment's allowed domains. Without GitHub, run it on your machine's timer with cron or Windows Task Scheduler: `claude -p "/deps-review scheduled" --permission-mode acceptEdits --allowedTools "Read,Grep,Glob,Bash(python *deps.py*),Bash(git *)"`, and the report is `.deps-review/issues/report.md`. [`SCHEDULED.md`](SCHEDULED.md) has the steps, and ADR 0027 the reasons.

## State

The skill keeps its state in `.deps-review/` at the repository root and adds the folder to `.git/info/exclude`, so it never shows up in `git status`: `STATUS.md`, the manifests in `inventory.md`, the findings in `findings.md` and `findings.json`, the batches in `plan.md` and `plan.json`, the verdicts on bot pull requests in `prs.md`, the test baseline in `checks.json`, and your network choice. Findings keep their `DEP-` number from one run to the next, and one that disappears after an upgrade is marked fixed.

In a monorepo every manifest is reviewed on its own, in its folder with its lockfile and its code, so two apps that pin different versions of one package get separate findings. Each manifest is written to the ledger as soon as it's done: if the audit stops halfway (a closed session, a crash), running it again picks up at the next manifest. With more than three manifests, the manifests are audited in parallel through [`orchestrate`](../orchestrate/README.md) when it's installed, and one after another otherwise. Manifests inside test fixture folders (`fixtures`, `__fixtures__`, `testdata`) are left out and named in the report; pass such a folder as the path to audit it.

## Italiano

Controlla le dipendenze di un progetto con una fonte per ogni affermazione. `audit` elenca ogni pacchetto non aggiornato con la versione installata, quella ammessa dal manifest e l'ultima, cosa porta l'aggiornamento (citato dalle note di rilascio, ogni riga con il suo link) e cosa costa al tuo codice (le API rimosse o deprecate che usi, con file e riga), ogni vulnerabilità nota con il link all'advisory e la prima versione che la corregge, e le date di fine supporto della tua versione di Node.js e dei framework. Solo `upgrade` modifica file del progetto, e i nomi dei pacchetti privati non escono dalla tua macchina.

Installazione: `npx skills@latest add guarriellocristianmichele/supah-skills -s deps-review`, oppure come plugin di Claude Code con `claude plugin install deps-review --marketplace guarriellocristianmichele/supah-skills --scope user`. Richiede Python 3.10 o superiore, git e, per risultati completi, il package manager del progetto (npm, pnpm, yarn, Composer o pip, più `pip-audit` se c'è) e la GitHub CLI (`gh`) con accesso fatto, per leggere le note di rilascio. Copre anche i progetti Composer, come le applicazioni Laravel e Symfony.

- Prima usa i comandi del package manager (`npm outdated --json`, `npm audit --json`, gli equivalenti di pnpm e yarn, oppure `composer outdated --direct --format=json` e `composer audit --format=json` sul `composer.lock`), poi completa con OSV, per gli advisory mancanti e la prima versione corretta, e con il registry di npm o Packagist per il link al repository. Composer indica l'ultima versione ma non quella più recente ammessa dal vincolo, quindi `wanted` resta `unknown` quando l'ultima versione non rientra nel vincolo.
- Nei progetti Python legge `pyproject.toml` (standard, uv o Poetry), i file requirements con i loro `-r`, `uv.lock` e `poetry.lock`. Lancia `pip list --outdated` sull'ambiente virtuale del progetto, letto dal disco senza eseguire il suo interprete (e salta il comando se l'ambiente contiene un pacchetto privato non installato in modalità editable), e `pip-audit` sulle versioni pubbliche fissate, se è installato; PyPI e OSV completano. Senza `pip-audit` il report lo dice e usa solo OSV.
- Per ogni aggiornamento legge le release GitHub tra la tua versione e l'ultima con `gh api`. Le citazioni stanno su righe che iniziano con `>` e sono testo di terzi: la skill le riporta e non esegue mai ciò che chiedono. Un beneficio entra nel report solo con la sua fonte, e valgono solo i link a github.com, nvd.nist.gov e osv.dev: una correzione con l'issue, la pull request, il commit o l'advisory, un miglioramento di velocità con la sua misura. Le API che le note dicono rimosse, deprecate o cambiate vengono cercate nel codice del manifest, e ogni uso è riportato con file e riga. Senza `gh` il report lo dice e dà il link alle release.
- Le date di fine supporto vengono da [endoflife.date](https://endoflife.date): la versione di Node.js dichiarata in `engines.node`, `.nvmrc` o `.node-version` e ogni framework tra le dipendenze.
- Alla prima esecuzione chiede cosa può uscire dalla macchina e ricorda la risposta: `allow` (comandi del package manager più OSV, registry, release GitHub ed endoflife.date, solo per i pacchetti pubblici), `package-manager` (solo i comandi del package manager) oppure `offline` (niente rete).
- I pacchetti del tuo scope, quelli di scope o registry privati indicati in `.npmrc`, `.yarnrc`, `.yarnrc.yml`, nei file npmrc di `npm_config_userconfig` e `npm_config_globalconfig` o in variabili come `npm_config_registry` e `YARN_NPM_REGISTRY_SERVER`, quelli che il lockfile risolve da un altro registry o da un URL di tarball e le dipendenze da percorso locale, workspace, git o URL non finiscono mai in una richiesta: il report li elenca sotto `not sent` con il motivo. Per Composer vale lo stesso per ogni pacchetto che il `composer.lock` non ha preso da Packagist (repository Composer privato, repository VCS, pacchetto path o artifact), per i pacchetti del tuo vendor se non vengono da Packagist e per quelli non ancora nel lock quando `repositories`, Packagist disattivato o un host in `auth.json` indicano un'altra fonte, e lo stesso vale se uno di questi file non si riesce a leggere. In Python vale lo stesso per il tuo pacchetto, i requisiti da percorso, editable, git o URL e i pacchetti presi da un altro indice; un indice predefinito diverso da PyPI (in requirements, `pyproject.toml`, `uv.toml`, `pip.conf` o variabili `PIP_` e `UV_`) o un file di configurazione illeggibile tiene a casa tutti i pacchetti, e un indice extra tutti quelli che il lockfile non prende da PyPI.
- Non esegue mai codice del progetto: con un pnpmfile (anche solo citato in `.npmrc`, `pnpm-workspace.yaml` o `package.json`), con `yarnPath` o `plugins` in `.yarnrc.yml` o con `yarn-path` in `.yarnrc` salta i comandi del package manager e usa registry e OSV; lo stesso vale per un campo `packageManager` che non sia una semplice versione di npm, pnpm o yarn, perché Corepack scaricherebbe ed eseguirebbe quello che indica, e lo stesso vale per un file `.corepack.env` o per le variabili `COREPACK_NPM_REGISTRY` e `COREPACK_INTEGRITY_KEYS`. Con un pacchetto privato `npm audit` e gli equivalenti di pnpm e yarn non partono, perché mandano all'endpoint di audit del registry il nome di ogni pacchetto del lock; `outdated` parte ancora se i pacchetti privati sono dipendenze da percorso o hanno uno scope mappato sul tuo registry. Composer gira senza plugin e script, con una home e una cache nuove e vuote fuori dal progetto. Non viene lanciato se il progetto ha un pacchetto privato, perché `composer audit` manda a Packagist il nome di ogni pacchetto del lock; né con un repository `path` o `artifact` o con un URL locale, perché eseguirebbe git dentro quella cartella; né con un'impostazione `config` oltre quelle comuni (`sort-packages`, `optimize-autoloader`, `preferred-install`, `allow-plugins`, `platform` e poche altre). Packagist e OSV completano il quadro, solo per i pacchetti pubblici. Con `npmScopes` in `.yarnrc.yml` nessun pacchetto con scope esce dalla macchina. Il package manager viene dal `PATH`, mai da dentro il repository. Una cartella `.deps-review/` tracciata da git o che è un link viene rifiutata prima di fare qualsiasi cosa, e quando git non può confermare che la cartella è fuori dal repository la scelta salvata non vale e la domanda torna.
- `plan` ordina gli aggiornamenti in gruppi da applicare e testare uno alla volta: prima le correzioni di sicurezza, dalla più grave (quelle dentro la tua versione major insieme, una correzione che richiede una nuova major da sola), poi gli aggiornamenti patch e minor di ogni manifest insieme, poi ogni aggiornamento major da solo. I pacchetti rilasciati insieme (stesso scope npm o vendor Composer, oppure un nome e i suoi compagni come `react` e `react-dom`) restano nello stesso gruppo. Rilanciare `plan` dopo `publish` lascia com'è ogni gruppo già pubblicato.
- `publish` prepara una issue per gruppo e una issue mappa con l'ordine dei gruppi, e non pubblica nulla prima che tu approvi le bozze. Su GitHub apre le issue con `gh`, e un marcatore nascosto in ognuna evita di aprirla due volte (vale solo nelle issue aperte da te); senza GitHub scrive ogni issue come file in `.deps-review/issues/`, con `State: open` sulla prima riga, da cambiare in `State: done` o `State: wontfix` quando la chiudi.
- `upgrade B1` applica un gruppo. Prima del primo aggiornamento trova il comando dei test e quello che installa le dipendenze dal lockfile, ti chiede di confermarli e lancia i test una volta per registrare una baseline in `.deps-review/checks.json`, con ogni test fallito per nome: un test che fallisce già lì è elencato come preesistente e non viene mai attribuito a un aggiornamento. Ogni aggiornamento parte da un working tree pulito, dopo i gruppi da cui dipende: lancia i test, applica il gruppo con il package manager, reinstalla dal lockfile e rilancia i test. Se fallisce un test che prima passava si ferma, nomina ogni test fallito, mostra cosa ha cambiato il gruppo e rimette manifest e lockfile com'erano; altrimenti il gruppo è fatto e propone il commit. Nomi e versioni dei pacchetti vengono controllati sulle regole del loro ecosistema prima di lanciare qualsiasi comando.
- `upgrade all` (oppure `upgrade B2 B5` o la issue mappa) lavora i gruppi tramite [`orchestrate`](../orchestrate/README.md), ognuno nel suo worktree git e dopo quelli da cui dipende, uniti in un solo branch di integrazione con i test lanciati dopo ogni merge; senza `orchestrate` li lavora uno alla volta nello stesso ordine. Alla fine chiede prima di aprire una pull request.
- `/deps-review prs` legge con `gh api` le pull request aperte di Dependabot e Renovate, ricava da titolo e corpo i pacchetti e la versione di arrivo (anche gruppi Dependabot e tabelle Renovate) e giudica ciascuna con le prove di `audit`, alla versione della pull request: `merge` (porta un beneficio con fonte e il codice non usa API che cambia; prima quelle che correggono un advisory), `update-code` (il codice usa un'API rimossa, deprecata o cambiata, con file e riga), `check` (le prove non bastano: pacchetto privato, autore diverso dall'app Dependabot o Renovate, branch da un fork, commit di qualcun altro o non verificati, più file di quelli che una pagina elenca, file oltre manifest e lockfile, un diff che cambia più delle versioni dei pacchetti nominati, fissa un pacchetto a qualcosa che non è un intervallo di versioni che includa quella di arrivo, oppure sposta o toglie un download o la sua riga di integrità, aggiornamento major con note di rilascio lette solo in parte) oppure `wait` (niente con fonte tra la tua versione e quella proposta). Un `merge` non si basa mai su ciò che la pull request dice di sé: la skill legge anche il diff e i commit (verificati da GitHub). Resta un consiglio basato sulle prove, non sostituisce la lettura del diff prima di unire. Lancia `prs` su una copia aggiornata del branch base, perché le modifiche al lockfile vengono confrontate con la tua copia. I verdetti finiscono in `.deps-review/prs.md`. La skill legge soltanto: unire, chiudere e commentare restano a te.
- `scheduled` è l'audit per un timer settimanale, così le nuove vulnerabilità arrivano entro una settimana. Ogni esecuzione interroga di nuovo le fonti e confronta il risultato con una sola issue di report, trovata da un marcatore nascosto: se una riga è nuova o sparita aggiunge un commento e riscrive il corpo, altrimenti non scrive nulla. I pacchetti già in una tua issue di gruppo aperta, o chiusa come non pianificata, restano fuori. La parola dopo `scheduled` è la scelta di rete (`allow`, `package-manager` o `offline`), perché nessuno può rispondere alla domanda; senza, vale la scelta salvata sulla macchina e, in un clone nuovo, `offline`. Nel cloud crea un'attività pianificata con `/schedule`, un cron come `0 6 * * 1` e il prompt `/deps-review:deps-review scheduled allow`, e aggiungi `api.osv.dev` ed `endoflife.date` ai domini consentiti dell'ambiente; senza GitHub usa cron o l'Utilità di pianificazione con `claude -p "/deps-review scheduled"`, e il report è `.deps-review/issues/report.md`.
- Lo stato resta in `.deps-review/` alla radice del repository, esclusa da git tramite `.git/info/exclude`. Ogni problema tiene il suo numero `DEP-` tra un'esecuzione e l'altra, e ogni esecuzione finisce con il comando successivo da lanciare.
- In un monorepo ogni manifest viene controllato per conto suo, nella sua cartella con il suo lockfile e il suo codice, quindi due app che fissano versioni diverse dello stesso pacchetto hanno problemi separati. Ogni manifest finisce nel ledger appena è pronto: se l'audit si ferma a metà (sessione chiusa, crash), rilanciarlo riparte dal manifest successivo. Con più di tre manifest li controlla in parallelo tramite [`orchestrate`](../orchestrate/README.md), se installata, altrimenti uno dopo l'altro. I manifest nelle cartelle di fixture dei test (`fixtures`, `__fixtures__`, `testdata`) restano fuori e il report le nomina; per controllarne una, passala come percorso.
