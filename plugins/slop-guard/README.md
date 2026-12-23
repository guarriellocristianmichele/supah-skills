# slop-guard

A Claude Code plugin with two hooks that keep AI slop out of what Claude writes, at a token cost close to zero. It holds no skill: install it next to the skills, or on its own.

*Versione italiana in fondo: [Italiano](#italiano).*

## Install

```sh
claude plugin install slop-guard --marketplace guarriellocristianmichele/supah-skills --scope user
```

Use `--scope project` (after `claude plugin marketplace add guarriellocristianmichele/supah-skills --scope project`) to share it through `.claude/settings.json`. skills.sh installs skills only, so this plugin has no `npx skills` route. It needs Python 3.10+ and bash (Git Bash on Windows, which Claude Code already uses).

## What it does

| Hook | When | Cost |
|---|---|---|
| `SessionStart` | new session, resume, `/clear`, after compaction | about 150 tokens of rules from [`hooks/rules.md`](hooks/rules.md) |
| `PostToolUse` on `Write`, `Edit`, `MultiEdit` | Claude saves prose (`.md`, `.mdx`, `.markdown`, `.txt`, `.rst`), code (Python, JavaScript, TypeScript, PHP) or a frontend file (HTML, CSS, SCSS, JSX/TSX, Vue, Svelte, Astro, Blade, and the PHP that builds pages) | nothing when the new text is clean; one line otherwise |

The rules cover code (the categories of [ai-slop-audit](../../skills/ai-slop-audit/AUDIT.md)) and ask that interfaces be built from the project's shared components, one look per role; for prose they ask for plain statements and leave the tells of [ai-slop-prose](../../skills/ai-slop-prose/TELLS.md) to the second hook, which names each one when Claude saves. Listing the tells at session start changed nothing measurable in trials (docs/research/2026-11-skill-tuning.md), so the rules leave them out. They apply to code and files, never to chat replies.

The second hook checks only what Claude just wrote, so text and code a person wrote earlier are left alone. Prose goes through the ai-slop-prose scanner; code goes through the ai-slop-audit code scanner, which reads the saved file (an edit alone often does not parse) and keeps the hits on the new lines. Frontend files go through the [ai-slop-design](../../skills/ai-slop-design/README.md) scanner the same way, which also compares them with the project's design system: a raw `<input>` styled in place where an `Input` component exists, or a component given a radius or height none of its variants has, is named with the component and the system's value. A `.blade.php` or `.php` file gets both scans, and what they find comes in the same line: a Blade template is read as markup, a PHP class for the text it puts on the page. A finding that spans several lines, such as a text whose separator sits on the second one, counts when the edit touched any of them. PHP tests and migrations get no design finding. Files inside the design system are the system changing and are never flagged for it ([ADR 0021](../../docs/adr/0021-design-consistency-is-read-from-the-projects-design-system.md)). Only required fixes are reported (S and M tiers after calibration, and for prose your recorded verdicts), grouped, at most six:

```text
slop-guard notes.md: chat-residue "I hope this helps"; em-dash "—" x2. Rewrite them; leave a quote or a term as it is.
slop-guard signup.tsx: bypass "<input> → Input (components/ui/input.tsx): h-12 rounded-full". Rewrite them with the design system's components and values; change the system itself only on purpose.
```

It skips other file types and documents written for agents: `SKILL.md`, `AGENTS.md`, `CLAUDE.md`, anything under `.claude/`, and reference files that sit next to a `SKILL.md`.

For a full sweep with voice matching and the fact check, use the [ai-slop-prose](../../skills/ai-slop-prose/README.md) skill.

## For maintainers

`scanner/`, `codescan/` and `designscan/` are copies of `skills/ai-slop-prose/scripts`, `skills/ai-slop-audit/scripts` and `skills/ai-slop-design/scripts`, because an installed plugin can't read files outside its own folder. `python scripts/release.py --sync` refreshes them, and `--check` fails when a copy drifts.

## Italiano

Plugin di Claude Code con due hook che tengono l'AI slop fuori da ciò che Claude scrive, con un costo in token quasi nullo. Non contiene skill: si installa accanto alle skill o da solo.

Installazione: `claude plugin install slop-guard --marketplace guarriellocristianmichele/supah-skills --scope user`, oppure `--scope project` per condividerlo nel repo. skills.sh installa solo skill, quindi qui non serve. Richiede Python 3.10+ e bash (su Windows Git Bash, che Claude Code usa già).

- A inizio sessione, dopo `/clear` e dopo una compattazione aggiunge circa 150 token di regole sul codice, una riga sulle interfacce (costruite con i componenti condivisi del progetto, un solo aspetto per ruolo) e una sui testi: i tell dei testi li segnala il secondo hook, quando Claude salva. Valgono per codice e file, mai per le risposte in chat.
- Quando Claude salva un testo (Markdown, txt, rst), del codice (Python, JavaScript, TypeScript, PHP) o un file frontend (HTML, CSS, SCSS, JSX/TSX, Vue, Svelte, Astro, Blade e il PHP che costruisce le pagine), lo scanner controlla solo la parte appena scritta. I file frontend vengono anche confrontati con il design system del progetto: un `<input>` stilizzato sul posto dove esiste il componente `Input`, o un componente con un raggio o un'altezza che nessuna sua variante prevede, viene segnalato con il componente e il valore del design system. I file `.blade.php` e `.php` passano da tutti e due gli scanner e le segnalazioni arrivano nella stessa riga: un template Blade viene letto come markup, una classe PHP per i testi che mette in pagina. Una segnalazione che occupa più righe, come un testo con il separatore sulla seconda, vale se la modifica ne ha toccata almeno una. Test e migrazioni PHP non ricevono segnalazioni di design. I file del design system stesso non vengono mai segnalati per questo. Se la parte nuova è pulita non succede nulla; altrimenti Claude riceve una riga con i segnali da correggere, al massimo sei.
- Salta gli altri tipi di file e i documenti per agenti (`SKILL.md`, `AGENTS.md`, `CLAUDE.md`, `.claude/`, i file accanto a un `SKILL.md`).

Per una revisione completa, con la voce dell'autore e il controllo dei dati, usa la skill ai-slop-prose.
