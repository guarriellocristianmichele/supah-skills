# Supah Skills

[![skills.sh](https://img.shields.io/badge/skills.sh-npx%20skills%20add-111111)](https://skills.sh/guarriellocristianmichele/supah-skills/ai-slop-prose)

Agent skills for cleaning up after AI: the dead code and needless layers it leaves in a codebase, the tics it leaves in prose, and the pages that all look alike. One more, buyer-panel, tests a business idea on synthetic buyers and says how far to trust them.

Agents write a lot, fast. Some of it is excellent, and some of it is slop: a wrapper around a wrapper, a test that checks the mock it just configured, a README that `delves into` a `rich tapestry`. These skills find that slop with evidence instead of vibes, and remove it in small steps that keep behaviour, meaning and voice intact.

They're built for Claude Code first and work with any agent that reads the [Agent Skills](https://agentskills.io) format. Take them, change them, make them yours.

*Versione italiana in fondo: [Italiano](#italiano).*

## Installation (1-minute setup)

### 1. Decide where the skills live

| Scope | Where | Who gets them |
|---|---|---|
| Global | your home folder | you, in every project |
| Project | inside the repo, committed | everyone who works on the repo |
| Local (Claude Code only) | inside the repo, kept out of git | you, in this repo only |

You'll be asked for this choice (or pass it as a flag) in the next step. Pick one route per agent: installing the same skills twice gives you every skill twice.

### 2. Get the skills

<details>
<summary><strong>Any agent</strong> (asks for the scope; manual updates)</summary>

```bash
npx skills@latest add guarriellocristianmichele/supah-skills
```

It asks which skills, which agents, and the installation scope (*Project* or *Global*). It knows the folders of Claude Code, Codex, Copilot, Gemini CLI, Cursor, OpenCode, Windsurf, Amp, Goose, Cline, Roo, Kiro, Junie, Pi, Factory, Qwen Code, Continue and more.

To answer on the command line: `-g` for global (omit it for project), `-a <agent>` to pick agents, `-s <skill>` to pick skills (for example `-s ai-slop-prose`, or `-s ai-slop-prose orchestrate`), `-y` to skip the prompts. Update with `npx skills@latest update`, and re-run `add` to pick up new skills.

</details>

<details>
<summary><strong>Claude Code</strong> (plugin; updates itself)</summary>

Global:

```bash
claude plugin install supah-skills --marketplace guarriellocristianmichele/supah-skills --scope user
```

Project (then commit `.claude/settings.json`, so everyone on the repo gets the same skills):

```bash
claude plugin marketplace add guarriellocristianmichele/supah-skills --scope project
claude plugin install supah-skills@guarriellocristianmichele --scope project
```

Local: the two project commands with `--scope local`.

One skill only: replace `supah-skills` with the skill's name. Each skill is also its own plugin in the same marketplace.

```bash
claude plugin install ai-slop-prose --marketplace guarriellocristianmichele/supah-skills --scope user
claude plugin install ai-slop-audit@guarriellocristianmichele --scope project      # after the project marketplace add above
claude plugin install orchestrate@guarriellocristianmichele --scope project
```

Pick either the full set or single skills: installing `supah-skills` and `ai-slop-prose` together loads `ai-slop-prose` twice.

</details>

<details>
<summary><strong>Codex</strong> (plugin, global; updates itself)</summary>

```bash
codex plugin marketplace add guarriellocristianmichele/supah-skills
codex plugin add supah-skills@guarriellocristianmichele
```

If your Codex has no `plugin add`, install `supah-skills` from the app's Plugins Directory. For a project install, use the *Any agent* route: Codex reads `.agents/skills/`.

</details>

<details>
<summary><strong>GitHub Copilot CLI</strong> (plugin, global; updates itself)</summary>

```bash
copilot plugin marketplace add guarriellocristianmichele/supah-skills
copilot plugin install supah-skills@guarriellocristianmichele
```

For a project install, use the *Any agent* route: Copilot reads `.agents/skills/`.

</details>

<details>
<summary><strong>Gemini CLI</strong> (manual updates)</summary>

```bash
gemini skills install https://github.com/guarriellocristianmichele/supah-skills.git --path skills --scope user        # global
gemini skills install https://github.com/guarriellocristianmichele/supah-skills.git --path skills --scope workspace   # project
```

Re-run to update. For one skill, point `--path` at its folder, for example `--path skills/ai-slop-prose`. Where Gemini CLI has been replaced by Antigravity CLI, use the *Any agent* route with `-a antigravity`.

</details>

<details>
<summary><strong>From a local clone</strong></summary>

Link a skill folder into the agent's skill directory: `~/.claude/skills/` (global) or `.claude/skills/` (project) for Claude Code, `~/.agents/skills/` or `.agents/skills/` for most other agents.

```bash
ln -s "$PWD/skills/ai-slop-prose" ~/.claude/skills/ai-slop-prose
```

```powershell
New-Item -ItemType Junction -Path "$env:USERPROFILE\.claude\skills\ai-slop-prose" -Target "$PWD\skills\ai-slop-prose"
```

</details>

The scripts inside the skills need Python 3.10+ on your `PATH` (standard library only, nothing to pip install) and git. On Windows: `winget install Python.Python.3.13`.

### 3. Optional: pair with mattpocock/skills

Everything works standalone: `/ai-slop-audit publish` files GitHub issues through `gh`, or local files when the repo isn't on GitHub. If you also use [mattpocock/skills](https://github.com/mattpocock/skills), run `/setup-matt-pocock-skills` once in the repo: the audit then publishes to the tracker and labels it configured, so `/triage` and `/implement` pick the issues up, and hands design work to `codebase-design` when you have it installed. The two sets never write each other's files.

### 4. That's it.

Not sure where to start? Run `/supah-help` and describe your situation. Or try `/ai-slop-audit audit` on a codebase, or ask your agent to write something: `ai-slop-prose` steps in on its own.

## Why these skills exist

I built these to fix the failure modes I kept hitting with Claude Code, Codex and the rest.

### #1: The code works, but nobody can change it

> "Perfection is achieved, not when there is nothing more to add, but when there is nothing left to take away."
>
> Antoine de Saint-Exupéry, *Wind, Sand and Stars*

**The Problem**: Agents add. They wrap a function to "keep things flexible", guard a value that can't be null, write a test that asserts the mock returns what it was told to return, and re-implement a helper that already exists two folders over. Each addition looks reasonable alone. Together they bury the code that matters.

The usual cleanup makes it worse: an agent asked to "remove dead code" deletes a function that a route loads by string, and nothing catches it until production.

**The Fix** is an audit that has to prove every claim:

- [`/ai-slop-audit`](./skills/ai-slop-audit/SKILL.md) inventories every module, finds the entrypoints, and checks every way code can be reached (dynamic imports, string references, DI tokens, framework conventions, the public API) before it calls anything dead. Its code scanner reads Python, JavaScript, TypeScript and PHP with 16 rules, such as comments that restate the next line and catch blocks that only rethrow. CI workflows, Dockerfiles, compose and env files are judged too: unread variables, unused stages, copied jobs, actions used by a branch. When your project configures PHPStan, Psalm, tsc, ruff or eslint, their errors join the findings at your configured level. One kind of failure handled in different ways across modules is planned like any other finding when your ADRs or contributor docs set the error-handling convention; drifting names, shallow modules, untested functions and analyzer errors are reported and wait for a judged sample before they are planned. Each finding carries the commands that prove it and a confidence level.
- Nothing changes until you name a finding: `fix SLOP-012`. Then it writes a characterization test if the behaviour isn't covered, makes the smallest change, and runs your checks against the baseline.
- `publish` turns the plan into GitHub issues that [`/implement`](https://github.com/mattpocock/skills/tree/main/skills/engineering/implement) can build from, so the cleanup can run as AFK tickets.
- `scheduled` runs the audit every week from a cloud scheduled task, with your issues as its memory: it updates one report issue with the findings that are new or gone, resumes a run that ended PARTIAL, writes nothing when the code has not changed since a complete run, and never touches the code.

### #2: Everything reads like ChatGPT wrote it

> "Never use a long word where a short one will do. If it is possible to cut a word out, always cut it out."
>
> George Orwell, *Politics and the English Language*

**The Problem**: You can spot agent prose in a sentence: `It's not just a tool, it's a mindset.` `Let's dive in.` Em dashes everywhere, `pivotal` and `seamless` in every paragraph, a `Here's the thing:` before every point. In Italian it's `Nell'attuale panorama`, `non si tratta solo di… ma di…` and an `In conclusione` nobody asked for.

Asking the agent to "write more naturally" swaps one tic for another.

**The Fix** is a checklist the agent can't skip:

- [`ai-slop-prose`](./skills/ai-slop-prose/SKILL.md) runs a deterministic scanner over the text: 40+ rules across eleven categories, word lists built from the research (Kobak et al.'s 379 excess words, Liang et al., Wikipedia's *Signs of AI writing*, slop-score, and two Italian studies), every kind of dash, and the classic punctuation errors.
- Its tiers and thresholds are calibrated on about 5,700 human and AI documents in both languages: on held-out human text, under 1% of documents end up with a required fix (1/592 English, 0/454 Italian), while about one AI document in five is caught (67/348 English, 27/152 Italian), since precision comes first. Each verdict it makes is recorded, and rules that keep misfiring lose tier on their own.
- It rewrites each hit in the author's voice, then proves the rewrite kept every number, name and link, and rescans until nothing catalogued is left.
- It fires on its own whenever your agent writes for humans: READMEs, docs, posts, release notes, emails.
- On an app built with AI, it reads only what users see (JSX and template text, attributes such as `alt` and `placeholder`, translation files) and skips comments and code. Each text gets a purpose (button, error, heading, placeholder...) and the rewrite follows it: a button becomes verb + object, an error says what happened and what to do.

<details>
<summary>Example</summary>

```text
Before: In today's fast-paced world, remote work isn't just a trend — it's a revolution, highlighting the need for flexibility.
After:  Remote work is changing how teams operate, and it only works when schedules are flexible.
```

</details>

### #3: Big jobs fall over

> "Adding manpower to a late software project makes it later."
>
> Fred Brooks, *The Mythical Man-Month*

**The Problem**: A codebase with 200 modules doesn't fit in one context window, so you fan the work out to subagents. Then the test suites they launch eat the RAM, the machine swaps, and when you kill the session you lose track of what was done.

**The Fix** is to size the team to the machine:

- [`orchestrate`](./skills/orchestrate/SKILL.md) measures the free RAM before every dispatch and starts only as many agents as fit. A watchdog script (no tokens) watches memory while they run.
- When memory gets tight it stops the newest agents first. Each saves the unit it just finished, and the rest goes into `STOPPED_AGENTS_WORK.md`.
- The next run, in this session or tomorrow's, picks up from that file. Small jobs just run inline.

### #4: Every landing page looks the same

> "Design is not just what it looks like and feels like. Design is how it works."
>
> Steve Jobs, in *The New York Times Magazine*, 2003

**The Problem**: Ask an agent for a landing page and you get the one everybody gets: a purple-to-blue gradient, Inter, a centred hero over three icon cards, glass panels, small tracked caps above every heading, `Get started →`. Grey text on near-black that fails contrast. The same eight-class button string pasted into twelve components. Every page with its own inputs and buttons: square on one page, a pill on the next.

Asking for "something more creative" swaps the reflex for the next one: cream, a serif and a terracotta accent.

**The Fix** is to name the reflex before choosing:

- [`/ai-slop-design craft`](./skills/ai-slop-design/SKILL.md) writes down the page it would build for the category without thinking, sets that answer aside, and commits to a direction drawn from the subject (palette, type, layout, one memorable element, one motion moment), each with its reason. It builds, sweeps its own output, checks screenshots, and records the direction so the next page in the project goes somewhere else.
- [`/ai-slop-design sweep`](./skills/ai-slop-design/SKILL.md) scans existing frontend code (HTML, CSS, JSX/TSX, Vue, Svelte, Astro, Blade, PHP) with 50 rules in eleven categories, WCAG contrast, responsive breakage and duplicated styles included, then judges every hit against the brand and the content before anything changes.
- Pages stay consistent with the project's design system, read from its shared component folder: a raw input styled in place where an `Input` exists, or a button given a height none of its variants has, is named with the component and its value. `craft` builds with those components and creates them first in a project that has none; a different look for a role becomes a change to the system, shared by every page.
- It checks whether a page can be used, too: eleven rules for lists nobody can sort, page or compare, filters that push the results away, missing states, or a page that doesn't say what to do next. Each rule gets an answer with its evidence, and "nobody could tell" is one of the four, so silence never reads as a pass. A new page from `craft` has its sorting, pages and states settled before its look.
- On a whole platform, dozens of routes and hundreds of components, the flow is `audit` → `plan` → `publish` → `sweep B<n>`. The audit changes no file: it judges each page with the components only it uses in its own context and keeps every verdict in `.slop-design/`. It finds the pages by reading your routes, without running your code, in Next.js, Nuxt, SvelteKit, Astro, React Router, Vue Router, Angular and Laravel (Livewire, Inertia and Filament included); other projects go [by directory](./skills/ai-slop-design/README.md#surfaces). The plan orders the open findings into batches, shared tokens and components first; a usability defect whose fix changes what a page does (sorting, pages, an API parameter) goes into a behaviour batch, written as a request for your developers, and the page's other batches wait for it. Publish turns them into issues once you approve the drafts, and each `sweep B<n>` fixes one batch, or `sweep all` fixes them in parallel into one branch, each starting once its dependencies have landed; a page that sits in a whole lane is restyled with `craft <surface>` instead. Run `audit` again and it closes what was fixed.
- Every mode works best with a browser tool (Playwright, Claude in Chrome): the agent then checks screenshots at phone, tablet and desktop widths for what source can't show.

### #5: Every idea sounds good to a model

**The Problem**: Ask a model to invent 100 buyers and pitch them your idea, and it hands back a confident table of BUY and PASS. The buyers know the idea is yours and turn polite. They answer alike, rarely walk away, pick whatever is listed first, and name prices two to three times what people pay. You get a mirror that looks like evidence.

**The Fix** is a panel built against each of those failures, which says what it is:

- [`/buyer-panel <idea>`](./skills/buyer-panel/SKILL.md) researches competitors and their prices first, builds buyers from a segment plan with budgets taken from that research, and shows each one your idea as another company's product, next to the real competitors and "buy nothing", in an order shuffled per buyer.
- Buyers are interviewed in fresh contexts through `orchestrate`, react in their own words before choosing, and a separate judge places each reaction on five fixed anchor statements. A script turns the round into a raw and a discounted BUY share, the top reasons to pass, and a price range marked as an upper bound.
- The report opens by saying the panel is simulated and which model wrote it, and ends with the first real test to run this week.

### Summary

Agents are fast at adding. These skills are about taking away, carefully, with proof. Enjoy.

## Reference

User-invoked skills run only when you type them. Model-invoked skills can be typed too, and the agent also reaches for them when the task fits.

### User-invoked

- [supah-help](./skills/supah-help/README.md): tell it what you are trying to do; it recommends the flow, the commands in order and the reason for each step, including how to pair with mattpocock/skills.
- [context-audit](./skills/context-audit/README.md): measures what every Claude Code session loads before you type, from your own transcripts and split by plugin, and finds the instructions, memories and plugins that contradict each other or hold development back.
- [doc-truth](./skills/doc-truth/README.md): checks every claim the docs make about the repository (links, anchors, scripts, flags, npm scripts, make targets, environment variables) against the repository, then fixes the doc or reports the code that lost what the doc promises.
- [ai-slop-design](./skills/ai-slop-design/README.md): builds pages whose look comes from their subject (`craft <brief>`), and sweeps frontend code for design reflexes, text below WCAG contrast, duplicated styles, drift from the project's design system and usability defects such as a long list nobody can sort (`sweep [file…]`), judging every hit before it changes. A whole platform goes `audit` → `plan` → `publish` → `sweep B<n>`, with `craft <surface>` restyling the pages that sit in a lane; state stays in `.slop-design/` across sessions.
- [buyer-panel](./skills/buyer-panel/README.md): tests a business idea on a synthetic panel of buyers built against agreeable, uniform and over-stated answers, from the project you are in or from an idea you type, and ends with the first real test to run. Modes: `run [idea]`, `fix [reason]`, `price [low mid high]`, `pitch [type]`, `compare A B`, `competitor`, `test`, and `ground`, which compares real results with the panel and shows corrected figures from then on.
- [deps-review](./skills/deps-review/README.md): reviews a project's dependencies with a source for every claim, and applies the upgrades with your tests. `audit` lists each outdated package (installed, wanted, latest) with what its upgrade brings, quoted from the release notes with links, and the removed or deprecated APIs your code uses, with file and line; each known advisory with its link and first fixed version; and the end-of-life dates of your Node.js version and frameworks, for npm, pnpm, yarn, Composer and Python (pip, uv, Poetry). The package manager's own commands come first (pip and `pip-audit` for Python), then OSV, the public registry, GitHub releases and endoflife.date fill the gaps; the first run asks what may leave the machine, private packages never do, and state stays in `.deps-review/`. In a monorepo each manifest is reviewed on its own, through `orchestrate` past three, and an interrupted audit resumes at the next manifest. `plan` orders the upgrades into batches you can test one at a time (security fixes first, patch and minor upgrades together, each major alone), and `publish` opens them as issues, or local files without GitHub, once you approve the drafts. `prs` judges your open Dependabot and Renovate pull requests with the same evidence at each one's version: merge, update-code (with the file and line that holds it), check or wait. A verdict is advice backed by evidence, never a substitute for reading the diff; the skill reads pull requests and never merges, closes or comments. `upgrade B<n>` applies one batch with your tests run before and after, stopping and naming each test that fails since the upgrade (tests already failing before the first upgrade are listed apart); `upgrade all` runs the batches through `orchestrate` and asks before opening a pull request. `scheduled` runs the audit every week and keeps one report issue with the advisories and outdated packages that are new or gone, writing nothing when they are the same. Only `upgrade` changes your files.
- [ai-slop-audit](./skills/ai-slop-audit/README.md): evidence-backed audit and cleanup of needless complexity across a codebase. Modes: `audit [path]`, `scheduled` (weekly, audit-only, one report issue), `plan`, `publish [batches]`, `fix <ID>`, `verify`. Keeps its state in `.slop-audit/` across sessions, and never reports a partial scan as complete.

### Model-invoked

- [ai-slop-prose](./skills/ai-slop-prose/README.md): strips AI writing tells from English or Italian prose with a deterministic scanner, safe punctuation fixes and a fact-preservation check, then rewrites each hit in the author's voice. Works while drafting or as a sweep over existing files.
- [mutation-check](./skills/mutation-check/README.md): changes the code one small step at a time, runs your own tests after each, and lists the changes they let through. A test file that lets every change through is tautological. ai-slop-audit uses it as evidence.
- [perf-check](./skills/perf-check/README.md): turns "slow" into a number. It writes a benchmark it can repeat, measures a baseline over several runs with their spread, profiles the slow path, and keeps a change only when the benchmark beats the noise and your tests stay green. The report shows before and after numbers for every kept change and lists the reverted ones.
- [orchestrate](./skills/orchestrate/README.md): runs a job of units inline or on parallel subagents sized to free RAM, with per-unit checkpoints, memory-pressure shedding into `STOPPED_AGENTS_WORK.md`, and resume across sessions. Units that change code in an order (a plan's batches) run on git worktrees, each merged into one integration branch before its dependents start. ai-slop-audit, ai-slop-design, ai-slop-prose, doc-truth, buyer-panel and deps-review hand it their large jobs.

### Hooks (Claude Code, opt-in)

- [slop-guard](./plugins/slop-guard/README.md): a separate plugin, not a skill. At session start it adds about 150 tokens of rules for code, interfaces and prose; after each write to a text, code or frontend file it scans only what is new and, when it finds a tell, slop in code, a design reflex or drift from the project's design system, sends Claude one line naming it. Clean writes cost nothing. Install with `claude plugin install slop-guard --marketplace guarriellocristianmichele/supah-skills --scope user`; skills.sh doesn't install hooks.

### How the skills work together

Each skill works alone, and each one uses the others when they are installed. ai-slop-design hands the words on a page to ai-slop-prose; ai-slop-audit asks mutation-check whether a test checks anything, and ai-slop-design's scanner where styles were copied; buyer-panel interviews its buyers through `orchestrate`, hands its report to ai-slop-prose and its smoke-test page to ai-slop-design; deps-review audits a monorepo's manifests and works several upgrade batches through `orchestrate`. Any job over more than three files or modules goes to `orchestrate`, which runs it on parallel agents sized to free memory, or inline on a small job. Without a companion, each skill does the step itself or says it was skipped. Calls go one way, so no two skills wait on each other ([ADR 0012](docs/adr/0012-skills-reach-each-other-by-files-and-orchestrate.md) has every call and what happens without its target).

When a skill is unsure, it looks first: the repository, its docs, a web search. What only you can decide, it asks as one question with two to four answers ready to pick, the recommended one first; in Claude Code they appear on screen ([ADR 0013](docs/adr/0013-ask-with-options.md)).

Every run ends with the next command of the workflow and why, read from what the run left: a partial audit points back at `audit`, a failed batch at its finding. When the next command reads its state from disk, `/clear` comes first, so it starts in a fresh context ([ADR 0017](docs/adr/0017-every-run-ends-with-the-next-step.md)).

The skills learn from use, on your machine. Each scanner's tiers follow your verdicts once a rule has 30 of them ([ADR 0018](docs/adr/0018-every-scanner-learns-its-tiers-from-the-users-verdicts.md)). When you correct or undo what a skill did, or a run fails for a cause it could have avoided, it writes a lesson in `.supah/LESSONS.md` and reads it on the next run in that project; a lesson about the skill itself becomes an issue draft you can open, never an edit of the skill ([ADR 0019](docs/adr/0019-skills-keep-lessons-per-project-and-draft-issues-about-themselves.md)).

A hit or a claim you keep on purpose, such as a quote or a term of art, goes in a keep file at the repository root with its reason: `.slop-prose-keep.tsv` for ai-slop-prose, `.doc-truth-keep.tsv` for doc-truth. Commit it with the fixes, and the next run, yours or a teammate's, does not ask again ([ADR 0020](docs/adr/0020-deliberate-exceptions-live-in-a-keep-file-in-the-repository.md)).

## Other agents

On Claude Code the skills use argument substitution, command output injected at load time, and background subagents. Each skill tells other agents, in one line, how to do the same by hand. Without background subagents, `orchestrate` runs jobs inline with the same checkpoints. To upload a skill to claude.ai or the Skills API, keep only the `name`, `description`, `license`, `compatibility`, `metadata` and `allowed-tools` frontmatter keys.

## Development

```bash
claude plugin validate . --strict                      # check the plugin manifests
python skills/ai-slop-prose/scripts/scan.py rules      # list every prose rule
python skills/ai-slop-prose/scripts/scan.py README.md  # sweep a README before committing it
python skills/orchestrate/scripts/mem.py status        # RAM budget for parallel agents
```

New skills go in `skills/<name>/`, in `.claude-plugin/plugin.json` and as their own entry in `.claude-plugin/marketplace.json`. Release with `python scripts/release.py <x.y.z>`, which sets the version in every manifest and runs every check: managed installs update only when the version changes.

## License

[MIT](LICENSE)

## Italiano

Skill per agenti che ripuliscono quello che l'AI lascia dietro di sé: codice morto e livelli inutili nella codebase, tic di scrittura nei testi, pagine che sembrano tutte uguali. Una in più, buyer-panel, prova un'idea di business su acquirenti sintetici e dice quanto fidarsi. Pensate per Claude Code, funzionano con qualsiasi agente che legga il formato Agent Skills.

### Installazione

1. Scegli dove installarle: globale (cartella utente, tutti i progetti), progetto (dentro il repo, nel commit, per tutto il team) o locale (solo Claude Code, dentro il repo ma fuori da git).
2. Installa con uno di questi comandi.
   - qualsiasi agente: `npx skills@latest add guarriellocristianmichele/supah-skills`, che chiede skill, agenti e ambito (*Project* o *Global*); `-g` lo fissa a globale;
   - Claude Code, globale: `claude plugin install supah-skills --marketplace guarriellocristianmichele/supah-skills --scope user`;
   - Claude Code, progetto: `claude plugin marketplace add guarriellocristianmichele/supah-skills --scope project`, poi `claude plugin install supah-skills@guarriellocristianmichele --scope project`, e commit di `.claude/settings.json`;
   - una sola skill: con skills.sh aggiungi `-s ai-slop-prose`; con il plugin di Claude Code sostituisci `supah-skills` con il nome della skill (`ai-slop-audit`, `ai-slop-design`, `ai-slop-prose`, `buyer-panel`, `context-audit`, `deps-review`, `doc-truth`, `mutation-check`, `orchestrate`, `perf-check` o `supah-help`). Scegli il pacchetto completo oppure le skill singole: installarli entrambi duplica le skill;
   - Codex, Copilot CLI e Gemini CLI: i comandi nei riquadri della sezione [Installation](#installation-1-minute-setup).
3. Facoltativo: tutto funziona da solo, ma se usi anche le skill di mattpocock lancia `/setup-matt-pocock-skills` una volta nel repo. L'audit userà il suo tracker e le sue label (così `/triage` e `/implement` vedono le issue) e passerà i problemi di design a `codebase-design`, se l'hai installata. Le due raccolte non scrivono mai nei file dell'altra.

Servono Python 3.10 o superiore nel `PATH` (solo libreria standard, niente da installare con pip) e git. Su Windows: `winget install Python.Python.3.13`.

4. Fatto. Non sai da dove partire? Lancia `/supah-help` e descrivi la tua situazione, oppure prova `/ai-slop-audit audit` su una codebase, o chiedi al tuo agente di scrivere qualcosa: `ai-slop-prose` interviene da sola.

### Perché esistono queste skill

Le ho scritte per i problemi che continuavo a incontrare con Claude Code, Codex e gli altri agenti.

#### 1. Il codice funziona, ma nessuno riesce a cambiarlo

> "La perfezione si raggiunge non quando non c'è più niente da aggiungere, ma quando non c'è più niente da togliere."
>
> Antoine de Saint-Exupéry, *Terra degli uomini*

Il problema: gli agenti aggiungono. Avvolgono una funzione "per flessibilità", controllano un valore che non può essere null, scrivono un test che verifica che il mock restituisca ciò che gli è stato detto, e riscrivono un helper che esiste già due cartelle più in là. Ogni aggiunta da sola sembra ragionevole; tutte insieme seppelliscono il codice che conta. La pulizia di solito peggiora le cose: un agente a cui chiedi di "togliere il codice morto" cancella una funzione che una route carica per nome, e nessuno se ne accorge fino alla produzione.

La soluzione è un audit che deve dimostrare ogni affermazione. [`/ai-slop-audit`](./skills/ai-slop-audit/SKILL.md) fa l'inventario dei moduli, trova gli entrypoint e controlla ogni modo in cui il codice può essere raggiunto (import dinamici, riferimenti per stringa, token di DI, convenzioni del framework, API pubblica) prima di dire che qualcosa è morto. Il suo scanner legge Python, JavaScript, TypeScript e PHP con 16 regole; giudica anche workflow di CI, Dockerfile, file compose ed env, e raccoglie gli errori di PHPStan, Psalm, tsc, ruff o eslint al livello che il progetto configura. Ogni problema porta i comandi che lo dimostrano e un livello di confidenza. Niente cambia finché non indichi un problema (`fix SLOP-012`): allora scrive un test di caratterizzazione se il comportamento non è coperto, fa la modifica più piccola e lancia i tuoi controlli rispetto alla base. `publish` trasforma il piano in issue GitHub da cui [`/implement`](https://github.com/mattpocock/skills/tree/main/skills/engineering/implement) può lavorare, e `scheduled` ripete l'audit ogni settimana da un'attività pianificata nel cloud, con le tue issue come memoria: aggiorna una sola issue di report, riprende un'esecuzione rimasta `PARTIAL`, non scrive nulla se il codice non è cambiato dopo un'esecuzione completa e non tocca mai il codice.

#### 2. Tutto sembra scritto da ChatGPT

> "Mai usare una parola lunga dove ne basta una corta. Se è possibile togliere una parola, toglila sempre."
>
> George Orwell, *La politica e la lingua inglese*

Il problema: la prosa di un agente si riconosce in una frase. In inglese `It's not just a tool, it's a mindset.`, `Let's dive in.`, trattini lunghi ovunque, `pivotal` e `seamless` in ogni paragrafo; in italiano `Nell'attuale panorama`, `non si tratta solo di… ma di…` e un `In conclusione` che nessuno ha chiesto. Chiedere all'agente di "scrivere in modo più naturale" sostituisce un tic con un altro.

La soluzione è una lista di controllo che l'agente non può saltare. [`ai-slop-prose`](./skills/ai-slop-prose/SKILL.md) passa sul testo uno scanner deterministico: più di 40 regole in undici categorie, liste di parole costruite dalla ricerca (le 379 parole in eccesso di Kobak e colleghi, Liang e colleghi, *Signs of AI writing* di Wikipedia, slop-score e due studi italiani), ogni tipo di trattino e i classici errori di punteggiatura. Livelli e soglie sono calibrati su circa 5.700 documenti umani e AI nelle due lingue: sul testo umano tenuto da parte meno dell'1% dei documenti richiede una correzione (1 su 592 in inglese, 0 su 454 in italiano), mentre viene trovato circa un documento AI su cinque (67 su 348 in inglese, 27 su 152 in italiano), perché la precisione viene prima. Ogni verdetto viene registrato, e le regole che continuano a sbagliare perdono livello da sole. Riscrive ogni segnalazione nella voce dell'autore, verifica che numeri, nomi e link siano rimasti, e ripassa finché non resta niente di catalogato. Interviene da sola quando l'agente scrive per le persone (README, documentazione, post, note di rilascio, email). Su un'app costruita con l'AI legge solo ciò che gli utenti vedono (testo di JSX e template, attributi come `alt` e `placeholder`, file di traduzione) e salta commenti e codice; ogni testo ha uno scopo (pulsante, errore, titolo, placeholder...) e la riscrittura lo segue: un pulsante diventa verbo e oggetto, un errore dice cosa è successo e cosa fare.

#### 3. I lavori grandi crollano

> "Aggiungere persone a un progetto software in ritardo lo fa ritardare ancora di più."
>
> Fred Brooks, *The Mythical Man-Month*

Il problema: una codebase di 200 moduli non sta in una finestra di contesto, quindi distribuisci il lavoro sui subagent. Poi le suite di test che lanciano si mangiano la RAM, la macchina va in swap, e quando chiudi la sessione perdi il filo di cosa è stato fatto.

La soluzione è dimensionare la squadra sulla macchina. [`orchestrate`](./skills/orchestrate/SKILL.md) misura la RAM libera prima di ogni avvio e lancia solo gli agenti che ci stanno; uno script watchdog (senza token) controlla la memoria mentre lavorano. Quando la memoria scarseggia ferma prima gli agenti più recenti: ognuno salva l'unità appena finita e il resto va in `STOPPED_AGENTS_WORK.md`. L'esecuzione successiva, in questa sessione o domani, riparte da quel file. I lavori piccoli girano inline.

#### 4. Ogni landing page sembra uguale

> "Il design non è solo come appare e come si percepisce. Il design è come funziona."
>
> Steve Jobs, sul *New York Times Magazine*, 2003

Il problema: chiedi una landing page a un agente e ottieni quella che ottengono tutti: un gradiente dal viola al blu, Inter, un hero centrato sopra tre card con icona, pannelli di vetro, piccoli maiuscoletti spaziati sopra ogni titolo, `Get started →`. Testo grigio su quasi nero che non passa il contrasto. La stessa stringa di otto classi per il pulsante incollata in dodici componenti. Ogni pagina con i suoi input e pulsanti: quadrati in una, a pillola nella successiva. Chiedere "qualcosa di più creativo" sostituisce il riflesso con il successivo: crema, un serif e un accento terracotta.

La soluzione è nominare il riflesso prima di scegliere. [`/ai-slop-design craft`](./skills/ai-slop-design/SKILL.md) scrive la pagina che costruirebbe per la categoria senza pensarci, la mette da parte e sceglie una direzione presa dal soggetto (palette, caratteri, layout, un elemento memorabile, un momento di movimento), ognuna con il suo motivo; costruisce, ripassa il proprio lavoro, controlla gli screenshot e registra la direzione, così la pagina successiva del progetto va altrove. [`/ai-slop-design sweep`](./skills/ai-slop-design/SKILL.md) controlla il codice frontend esistente (HTML, CSS, JSX/TSX, Vue, Svelte, Astro, Blade, PHP) con 50 regole in undici categorie, contrasto WCAG, layout responsive rotti e stili duplicati compresi, e giudica ogni segnalazione rispetto al brand e al contenuto prima di cambiare qualcosa. Le pagine restano coerenti con il design system del progetto, letto dalla cartella dei componenti condivisi: un input grezzo stilizzato sul posto dove esiste un `Input`, o un pulsante con un'altezza che nessuna sua variante ha, viene indicato con il componente e il suo valore; `craft` costruisce con quei componenti e, in un progetto che non ne ha, li crea prima. La skill controlla anche l'usabilità, con undici regole: elenchi che non si possono ordinare, dividere in pagine o confrontare, filtri che spingono via i risultati, stati mancanti, pagine da cui non si capisce cosa fare. Ogni regola riceve una risposta con la sua prova, e una delle quattro possibili è "non si poteva giudicare", così il silenzio non passa mai per un sì. In una pagina nuova `craft` decide ordinamento, paginazione e stati prima dell'aspetto. Su un'intera piattaforma, decine di route e centinaia di componenti, il percorso è `audit` → `plan` → `publish` → `sweep B<n>`: l'audit non cambia file, giudica ogni pagina nel suo contesto e tiene ogni verdetto in `.slop-design/` (trova le pagine leggendo le route, senza eseguire il codice, in Next.js, Nuxt, SvelteKit, Astro, React Router, Vue Router, Angular e Laravel, con Livewire, Inertia e Filament; gli altri progetti procedono [per cartella](./skills/ai-slop-design/README.md#superfici)); il piano ordina i problemi in lotti, prima token e componenti condivisi, e mette in un lotto di comportamento i difetti di usabilità che cambiano ciò che la pagina fa (ordinamento, paginazione, un parametro dell'API), scritto come richiesta per chi sviluppa: gli altri lotti della pagina lo aspettano; `publish` li apre come issue dopo che hai approvato le bozze; ogni `sweep B<n>` corregge un lotto, o `sweep all` li corregge in parallelo in un solo branch, ognuno dopo i lotti da cui dipende; una pagina che sta tutta in un filone estetico viene rifatta con `craft <surface>`. Rilanciando `audit` chiude ciò che è stato corretto. Ogni modalità rende di più con uno strumento browser (Playwright, Claude in Chrome): l'agente controlla gli screenshot a larghezza di telefono, tablet e desktop per ciò che il sorgente non mostra.

#### 5. A un modello ogni idea sembra buona

Il problema: chiedi a un modello di inventare 100 acquirenti e di presentare loro la tua idea, e ti restituisce una tabella sicura di BUY e PASS. Gli acquirenti sanno che l'idea è tua e diventano gentili; rispondono tutti allo stesso modo, raramente se ne vanno, scelgono la prima opzione in lista e indicano prezzi da due a tre volte quelli che le persone pagano. Ottieni uno specchio che sembra una prova.

La soluzione è un panel costruito contro ognuno di questi difetti, che dice cosa è. [`/buyer-panel <idea>`](./skills/buyer-panel/SKILL.md) cerca prima i concorrenti e i loro prezzi, costruisce gli acquirenti da un piano di segmenti con budget presi da quella ricerca, e mostra a ciascuno la tua idea come il prodotto di un'altra azienda, accanto ai concorrenti veri e a "non compro niente", in un ordine mescolato per ogni acquirente. Gli acquirenti vengono intervistati in contesti nuovi tramite `orchestrate` e reagiscono a parole prima di scegliere; un giudice separato colloca ogni reazione su cinque frasi di riferimento fisse. Uno script trasforma il round in una quota di BUY grezza e una scontata, i motivi principali per dire no e una fascia di prezzo indicata come limite superiore. Il report si apre dicendo che il panel è simulato e quale modello l'ha scritto, e si chiude con il primo test reale da fare questa settimana.

#### In sintesi

Gli agenti sono veloci ad aggiungere. Queste skill servono a togliere, con attenzione e con le prove.

### Le skill

- `ai-slop-audit` (la avvii tu) fa un audit di un'intera codebase con prove riproducibili e livello di confidenza per ogni problema, workflow di CI, Dockerfile, file compose ed env compresi; se il progetto configura PHPStan, Psalm, tsc, ruff o eslint, i loro errori entrano tra i problemi al livello che hai scelto. Il suo scanner del codice legge Python, JavaScript, TypeScript e PHP con 16 regole, come i commenti che ripetono la riga sotto e i catch che rilanciano e basta. Uno stesso errore gestito in modi diversi tra i moduli entra nel piano come gli altri problemi quando i tuoi ADR o le regole per chi contribuisce fissano come gestire gli errori; nomi incoerenti, moduli poco profondi, funzioni senza test efficaci ed errori degli analizzatori compaiono nel report e aspettano un campione giudicato prima di entrare nel piano. Modalità `audit`, `scheduled` (ogni settimana da un'attività pianificata, solo audit, una sola issue di report), `plan`, `publish`, `fix <ID>` (anche `fix all`, tutti i lotti in parallelo in un solo branch), `verify`. Corregge solo ciò che indichi per ID, a piccoli lotti protetti dai test. Tiene lo stato in `.slop-audit/` tra una sessione e l'altra e non presenta mai una scansione parziale come completa.
- `ai-slop-design` (la avvii tu) costruisce pagine il cui aspetto viene dal soggetto (`craft <brief>`) e controlla il codice frontend per le scelte di riflesso, il contrasto WCAG, gli stili duplicati, le pagine che si allontanano dal design system del progetto, come un input quadrato in una pagina e uno pill nella successiva, e i difetti di usabilità, come un elenco lungo che non si può ordinare (`sweep [file…]`), giudicando ogni segnalazione prima di cambiare qualcosa. Una piattaforma intera segue il percorso `audit` → `plan` → `publish` → `sweep B<n>` (o `sweep all`, i lotti in parallelo), con `craft <surface>` per rifare le pagine che stanno in un filone estetico; lo stato resta in `.slop-design/` tra una sessione e l'altra.
- `buyer-panel` (la avvii tu, `/buyer-panel <idea>`) prova un'idea di business su un panel di acquirenti sintetici costruito contro le risposte accomodanti, uniformi e gonfiate: cerca prima concorrenti e prezzi, mostra l'idea come il prodotto di un altro accanto ai concorrenti veri e a "non compro niente", dice nella prima riga che il panel è simulato e chiude con il primo test reale da fare. Modalità: `run [idea]`, `fix [motivo]`, `price [basso medio alto]`, `pitch [tipo]`, `compare A B`, `competitor`, `test` e `ground`, che confronta i risultati veri con il panel e da lì in poi mostra le cifre corrette.
- `ai-slop-prose` (si attiva da sola) usa uno scanner deterministico per i segnali di scrittura AI in inglese e italiano, trattini e punteggiatura compresi, con correzioni sicure, controllo che nessun dato vada perso e riscrittura nella voce dell'autore.
- `mutation-check` (si attiva da sola) modifica il codice un passo alla volta, lancia i tuoi test dopo ogni modifica ed elenca quelle che i test lasciano passare: la prova dei test tautologici.
- `perf-check` (si attiva da sola) trasforma «lento» in un numero: scrive un benchmark ripetibile, misura la base su più esecuzioni con la loro dispersione, profila il percorso lento e tiene una modifica solo se il benchmark migliora oltre il rumore e i tuoi test restano verdi. Il report mostra i numeri prima e dopo di ogni modifica tenuta ed elenca quelle annullate.
- `orchestrate` (si attiva da sola) esegue lavori grandi inline o su agenti paralleli dimensionati sulla RAM libera, ferma i più recenti quando la memoria scarseggia salvando il lavoro in `STOPPED_AGENTS_WORK.md` e riprende alla sessione successiva. Le unità che cambiano il codice in un ordine (i lotti di un piano) girano su worktree git, ognuna unita in un solo integration branch prima che partano quelle che ne dipendono. ai-slop-audit, ai-slop-design, ai-slop-prose, doc-truth, buyer-panel e deps-review le passano i loro lavori grandi.
- `context-audit` (la avvii tu, `/context-audit`) misura quanto contesto carica ogni sessione di Claude Code prima che tu scriva, diviso per plugin, e trova istruzioni, memorie e plugin che si contraddicono o frenano lo sviluppo.
- `deps-review` (la avvii tu, `/deps-review audit`) controlla le dipendenze e applica gli aggiornamenti con i tuoi test: elenca i pacchetti non aggiornati (versione installata, ammessa e ultima) con cosa porta l'aggiornamento, citato dalle note di rilascio con i link, e le API rimosse o deprecate che il tuo codice usa, con file e riga; le vulnerabilità note con il link all'advisory e la prima versione corretta; le date di fine supporto di Node.js e dei framework, per progetti npm, pnpm, yarn, Composer e Python (pip, uv, Poetry). Usa prima i comandi del package manager (pip e `pip-audit` per Python), poi OSV, il registry pubblico, le release GitHub ed endoflife.date; alla prima esecuzione chiede cosa può uscire dalla macchina, e i pacchetti privati non escono mai. In un monorepo controlla ogni manifest per conto suo, tramite `orchestrate` oltre i tre, e un audit interrotto riparte dal manifest successivo. `plan` ordina gli aggiornamenti in gruppi da testare uno alla volta (prima la sicurezza, poi patch e minor insieme, ogni major da solo) e `publish` li apre come issue, o come file locali senza GitHub, dopo che hai approvato le bozze. `/deps-review prs` giudica le pull request aperte di Dependabot e Renovate con le stesse prove, alla versione di ciascuna: merge, update-code (con il file e la riga che la bloccano), check o wait. Un verdetto è un consiglio basato sulle prove e non sostituisce la lettura del diff; la skill legge le pull request e non le unisce, chiude o commenta mai. `upgrade B<n>` applica un gruppo con i test lanciati prima e dopo, fermandosi e nominando ogni test che fallisce dopo l'aggiornamento (i test che fallivano già prima del primo aggiornamento sono elencati a parte); `upgrade all` lavora i gruppi tramite `orchestrate` e chiede prima di aprire una pull request. `scheduled` ripete l'audit ogni settimana e aggiorna una sola issue di report con le vulnerabilità e i pacchetti non aggiornati nuovi o spariti, senza scrivere nulla quando non cambia niente. Solo `upgrade` modifica i tuoi file.
- `doc-truth` (la avvii tu, `/doc-truth`) confronta ogni affermazione della documentazione con il repository (link, ancore, script, flag, variabili d'ambiente) e corregge il documento o segnala il codice.
- `supah-help` (la avvii tu, `/supah-help`) ti dice quale skill o percorso usare nella tua situazione, i comandi in ordine e il perché di ogni passo.
- `slop-guard` è un plugin di hook per Claude Code, da installare a parte (`claude plugin install slop-guard --marketplace guarriellocristianmichele/supah-skills --scope user`). A inizio sessione aggiunge circa 150 token di regole su codice, interfacce e testi; dopo ogni scrittura in un file di testo, di codice o frontend controlla solo la parte nuova e, se trova un segnale di testo, uno slop nel codice, una scelta di riflesso o un allontanamento dal design system del progetto, lo segnala a Claude in una riga. Le scritture pulite non costano nulla. skills.sh non installa hook.

### Come lavorano insieme

Ogni skill funziona da sola e usa le altre quando sono installate: ai-slop-design passa i testi della pagina ad ai-slop-prose, ai-slop-audit chiede a mutation-check se un test controlla davvero qualcosa e allo scanner di ai-slop-design dove sono stati copiati gli stili; buyer-panel intervista gli acquirenti tramite `orchestrate`, passa il report ad ai-slop-prose e la pagina dello smoke test ad ai-slop-design; deps-review controlla i manifest di un monorepo e lavora più lotti di aggiornamenti tramite `orchestrate`. I lavori su più di tre file o moduli passano a `orchestrate`, che li esegue su agenti paralleli dimensionati sulla memoria libera, o inline se il lavoro è piccolo. Senza una skill compagna, ogni skill fa il passo da sola o dice che l'ha saltato. Le chiamate vanno in una sola direzione, così due skill non si aspettano mai a vicenda ([ADR 0012](docs/adr/0012-skills-reach-each-other-by-files-and-orchestrate.md) elenca ogni chiamata e cosa succede senza la skill chiamata). Quando una skill ha un dubbio prima cerca (repository, documentazione, web); ciò che spetta a te te lo chiede con due-quattro risposte pronte, la consigliata per prima, che in Claude Code compaiono a schermo ([ADR 0013](docs/adr/0013-ask-with-options.md)). Alla fine di ogni esecuzione indica il comando successivo del percorso e il perché, ricavato da ciò che l'esecuzione ha lasciato; quando quel comando legge lo stato dal disco, prima suggerisce `/clear`, così riparte da un contesto pulito: un audit parziale rimanda ad `audit`, un lotto fallito al suo problema ([ADR 0017](docs/adr/0017-every-run-ends-with-the-next-step.md)). Le skill imparano dall'uso, sulla tua macchina: i livelli di ogni scanner seguono i tuoi verdetti dopo 30 su una regola ([ADR 0018](docs/adr/0018-every-scanner-learns-its-tiers-from-the-users-verdicts.md)), e quando correggi o annulli ciò che una skill ha fatto, o un'esecuzione fallisce per una causa evitabile, la skill scrive una lezione in `.supah/LESSONS.md` e la rilegge alla volta successiva in quel progetto. Una lezione sulla skill stessa diventa una bozza di issue che puoi aprire, mai una modifica della skill ([ADR 0019](docs/adr/0019-skills-keep-lessons-per-project-and-draft-issues-about-themselves.md)).

Una segnalazione o un'affermazione che tieni apposta, come una citazione o un termine tecnico, va in un keep file alla radice del repository insieme al motivo: `.slop-prose-keep.tsv` per ai-slop-prose, `.doc-truth-keep.tsv` per doc-truth. Committalo con le correzioni: la volta successiva, tua o di un collega, non te lo chiede più ([ADR 0020](docs/adr/0020-deliberate-exceptions-live-in-a-keep-file-in-the-repository.md)).

### Altri agenti

Su Claude Code le skill usano la sostituzione degli argomenti, l'output dei comandi inserito al caricamento e i subagent in background. Ogni skill dice agli altri agenti, in una riga, come fare lo stesso a mano. Senza subagent in background, `orchestrate` esegue i lavori inline con gli stessi checkpoint. Per caricare una skill su claude.ai o sulla Skills API tieni solo le chiavi di frontmatter `name`, `description`, `license`, `compatibility`, `metadata` e `allowed-tools`.

### Sviluppo

I comandi sono nella sezione [Development](#development): `claude plugin validate . --strict` controlla i manifest, `scan.py rules` elenca le regole della prosa, `scan.py README.md` controlla un README prima del commit, `mem.py status` calcola la RAM per gli agenti paralleli. Le skill nuove vanno in `skills/<name>/`, in `.claude-plugin/plugin.json` e con una voce loro in `.claude-plugin/marketplace.json`. Si rilascia con `python scripts/release.py <x.y.z>`, che imposta la versione in ogni manifest e lancia tutti i controlli: le installazioni gestite si aggiornano solo quando la versione cambia.

### Licenza

[MIT](LICENSE)
