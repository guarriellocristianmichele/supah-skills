# supah-help

A router over the supah skills. Describe what you are trying to do, and it recommends the flow that fits, the commands in order, and the reason behind each step. It also says how the skills pair with [mattpocock/skills](https://github.com/mattpocock/skills).

*Versione italiana in fondo: [Italiano](#italiano).*

## Install

```sh
npx skills@latest add guarriellocristianmichele/supah-skills -s supah-help
claude plugin install supah-help --marketplace guarriellocristianmichele/supah-skills --scope user
```

Every route and scope is in the [repository README](../../README.md#installation-1-minute-setup). The skill only routes: install the skills it recommends as well.

## Use

```text
/supah-help
/supah-help my app was built with Cursor and the codebase feels bloated
/supah-help I need to clean the error messages and the landing page copy
/supah-help the scanner keeps flagging a word that is fine in our domain
```

With no arguments it asks which of four groups your situation is in (code, docs and tests; what people see; a business idea; your setup), then shows that group's situations. When no skill covers what you describe, it says so and points to the boundary or the outside skill that does. It is user-invoked (`disable-model-invocation: true`), so it costs nothing in sessions where you don't call it.

## What it recommends

| Situation | Flow |
|---|---|
| a codebase built fast with AI that feels bloated | `/ai-slop-audit audit` → `/clear` → `plan` → `/clear` → `fix all` (or `fix B1` → `/clear` → `verify`) |
| sharing the cleanup with a team or agents | `/ai-slop-audit publish` → `/clear` → `fix #<map>`, or `fix #<n>` or `/implement #<n>` one at a time |
| the code audit every week, report only | a cloud scheduled task with `/ai-slop-audit:ai-slop-audit scheduled`, or cron running `claude -p "/ai-slop-audit scheduled"` without a tracker |
| a plan with many batches, too slow one by one | `/ai-slop-audit fix all`, `/ai-slop-design sweep all` |
| a new site, page or app screen that must not look generated, with lists people can sort, page and filter from the start | `/ai-slop-design craft <brief>` |
| a site that looks generated, low-contrast text, copy-pasted styles | `/ai-slop-design sweep <files>`; with no files, above 5 surfaces or 40 frontend files it asks to audit first |
| a page a sweep handed off because it sits in a whole lane | `/ai-slop-design craft <surface>` |
| a whole platform that looks generated, before fixing anything | `/ai-slop-design audit [path]` → `/clear` → `/ai-slop-design plan` → `/clear` → `/ai-slop-design publish` (to share the batches) → `/clear` → `/ai-slop-design sweep all` (or `/ai-slop-design sweep B<n>`, one batch at a time, `B1` first) or `/ai-slop-design craft <surface>` for a handoff, `audit` again after fixes to reconcile |
| an app people find hard to use: lists they can't sort, page or compare, missing states, no clear next step | `/ai-slop-design audit [path]` → `/clear` → `/ai-slop-design plan` → `/clear` → `/ai-slop-design publish` → `/clear` → `/to-spec` or `/implement` (or your own development) for each behaviour batch → `/clear` → `publish` again once its issue is closed, which frees the page's other batches |
| sharing a design cleanup with a team or agents | `/ai-slop-design publish` after `plan`, then `/clear` and `sweep #<map>` or what each issue's Work line says: a command, or development for a behaviour batch |
| is my idea worth building? | `/buyer-panel <idea>`, then the real test it names |
| what would remove the top objection? | after a first panel: `/clear` → `/buyer-panel fix [reason]` |
| which of two offers or names, or what if a competitor cuts its price | `/buyer-panel compare A B`, `/buyer-panel competitor` |
| which price, how to pitch it | `/buyer-panel <idea>` → `/clear` → `/buyer-panel price` → `/clear` → `/buyer-panel pitch` |
| testing the idea on real people | `/buyer-panel test`: interview script, landing brief, go and stop thresholds |
| real results back from that test | `/buyer-panel ground`: how far the panel was off, and a corrected share in every later report |
| the text users see in an app | `/ai-slop-prose sweep src/**/*.tsx locales/*.json` |
| a page, post, email or README | `/ai-slop-prose sweep <file>` plus what it is for |
| a big context before you type, or instructions that fight | `/context-audit` |
| slop kept out of every session | install the `slop-guard` plugin |
| writing something new | nothing: ai-slop-prose drafts to its rules |
| docs that may have drifted from the code | `/doc-truth` |
| outdated dependencies, or which ones have a known vulnerability | `/deps-review audit` → `/clear` → `plan` → `/clear` → `publish` (to share the batches) → `/clear` → `upgrade B1` (or `upgrade all`) |
| Dependabot or Renovate pull requests piling up | `/deps-review prs`: merge, update-code, check or wait for each, with its evidence |
| new advisories against the dependencies every week, report only | a cloud scheduled task with `/deps-review:deps-review scheduled allow`, or cron running `claude -p "/deps-review scheduled"` without GitHub |
| tests you don't trust | `/mutation-check <file> <test command>` |
| code or a command that is too slow | `/perf-check <function or command> [test command]`: `tools`, a `run` for the baseline, a `profile`, and `ab` for each change, kept only when it beats the noise |
| two benchmark runs saved apart in time | perf-check's script: `compare <before.json> <after.json>` (a single change: `/perf-check`) |
| fine text flagged as slop | keep with reason `fp`, `scan.py verdict`, now and then `scan.py audit` |
| skills that learn from you and remember your corrections | nothing: each skill keeps lessons in `.supah/LESSONS.md`, each scanner moves a rule's tier after 30 of your verdicts |
| many files, or a slow machine | `orchestrate` runs on its own; `/orchestrate` for your own jobs |
| an interrupted session | run the same command again: `.slop-audit/`, `.slop-design/`, `.deps-review/`, `.buyer-panel/`, `.perf-check/` and `.orchestrator/` keep the state |
| also using mattpocock/skills | `/setup-matt-pocock-skills` once |

Between commands that keep their state on disk it writes `/clear`, so each step starts in a fresh context. Each recommendation comes with its reason, drawn from five habits: evidence before change, measured not guessed, small reversible steps, people decide what leaves the machine, standalone first and paired by configuration.

## Italiano

Un router sulle skill supah. Descrivi cosa vuoi fare e ti consiglia il percorso adatto, i comandi in ordine e il motivo di ogni passo, compreso come si combina con le skill di mattpocock. Senza argomenti ti chiede in quale di quattro gruppi rientra la tua situazione (codice, documenti e test; ciò che le persone vedono; un'idea di business; il tuo ambiente), poi ti mostra le situazioni di quel gruppo. Se nessuna skill copre quello che descrivi, te lo dice e ti indica il limite o la skill esterna che lo copre. Ricorda le tue correzioni in `.supah/LESSONS.md`, e dopo un test reale `/buyer-panel ground` confronta il panel con i risultati veri. Si avvia solo a mano, quindi non occupa contesto nelle altre sessioni.

```text
/supah-help la mia app è stata fatta con l'AI e il codice è pieno di roba inutile
/supah-help devo sistemare i testi dei messaggi di errore e della landing page
/supah-help vale la pena costruire questa idea?
```

### Cosa consiglia

| Situazione | Percorso |
|---|---|
| un codice scritto in fretta con l'AI che sembra gonfio | `/ai-slop-audit audit` → `/clear` → `plan` → `/clear` → `fix all` (oppure `fix B1` → `/clear` → `verify`) |
| condividere la pulizia con un team o con altri agenti | `/ai-slop-audit publish` → `/clear` → `fix #<map>`, oppure `fix #<n>` o `/implement #<n>` uno alla volta |
| l'audit del codice ogni settimana, solo report | un task pianificato nel cloud con `/ai-slop-audit:ai-slop-audit scheduled`, oppure cron con `claude -p "/ai-slop-audit scheduled"` senza tracker |
| un piano con molti lotti, troppo lento uno alla volta | `/ai-slop-audit fix all`, `/ai-slop-design sweep all` |
| un sito, una pagina o una schermata nuova che non deve sembrare generata, con elenchi che si ordinano, si sfogliano e si filtrano da subito | `/ai-slop-design craft <brief>` |
| un sito che sembra generato, testo poco leggibile, stili copiati e incollati | `/ai-slop-design sweep <file>`; senza file, oltre 5 superfici o 40 file frontend chiede prima se fare un audit |
| una pagina che uno sweep ha passato in handoff perché sta tutta in una corsia | `/ai-slop-design craft <surface>` |
| un'intera piattaforma che sembra generata, prima di correggere qualcosa | `/ai-slop-design audit [percorso]` → `/clear` → `/ai-slop-design plan` → `/clear` → `/ai-slop-design publish` (per condividere i lotti) → `/clear` → `/ai-slop-design sweep all` (oppure `/ai-slop-design sweep B<n>`, un lotto alla volta, prima `B1`) o `/ai-slop-design craft <surface>` per un handoff, poi di nuovo `audit` dopo le correzioni per riconciliare |
| un'app che chi la usa trova scomoda: elenchi che non si possono ordinare, sfogliare o confrontare, stati mancanti, nessun passo successivo chiaro | `/ai-slop-design audit [percorso]` → `/clear` → `/ai-slop-design plan` → `/clear` → `/ai-slop-design publish` → `/clear` → `/to-spec` o `/implement` (o il tuo sviluppo) per ogni lotto di comportamento → `/clear` → di nuovo `publish` quando la sua issue è chiusa, così si sbloccano gli altri lotti della pagina |
| condividere una pulizia del design con un team o con altri agenti | `/ai-slop-design publish` dopo `plan`, poi `/clear` e `sweep #<map>` o ciò che dice la riga Work di ogni issue: un comando, oppure sviluppo per un lotto di comportamento |
| la mia idea vale la pena? | `/buyer-panel <idea>`, poi il test reale che indica |
| cosa toglierebbe l'obiezione principale? | dopo un primo panel: `/clear` → `/buyer-panel fix [motivo]` |
| quale di due offerte o nomi, o cosa succede se un concorrente abbassa il prezzo | `/buyer-panel compare A B`, `/buyer-panel competitor` |
| quale prezzo, come presentarlo | `/buyer-panel <idea>` → `/clear` → `/buyer-panel price` → `/clear` → `/buyer-panel pitch` |
| provare l'idea su persone vere | `/buyer-panel test`: traccia dell'intervista, brief della landing, soglie per andare avanti o fermarsi |
| i risultati veri di quel test | `/buyer-panel ground`: quanto si è sbagliato il panel, e una quota corretta in ogni report successivo |
| i testi che gli utenti vedono in un'app | `/ai-slop-prose sweep src/**/*.tsx locales/*.json` |
| una pagina, un post, un'email o un README | `/ai-slop-prose sweep <file>` più lo scopo del testo |
| un contesto grande prima ancora di scrivere, o istruzioni in conflitto | `/context-audit` |
| niente slop in nessuna sessione | installa il plugin `slop-guard` |
| scrivere qualcosa di nuovo | niente: ai-slop-prose scrive già con le sue regole |
| documenti che forse non corrispondono più al codice | `/doc-truth` |
| dipendenze vecchie, o quali hanno una vulnerabilità nota | `/deps-review audit` → `/clear` → `plan` → `/clear` → `publish` (per condividere i lotti) → `/clear` → `upgrade B1` (oppure `upgrade all`) |
| pull request di Dependabot o Renovate che si accumulano | `/deps-review prs`: merge, update-code, check o wait per ognuna, con le sue prove |
| nuove vulnerabilità nelle dipendenze ogni settimana, solo report | un task pianificato nel cloud con `/deps-review:deps-review scheduled allow`, oppure cron con `claude -p "/deps-review scheduled"` senza GitHub |
| test di cui non ti fidi | `/mutation-check <file> <comando dei test>` |
| codice o un comando troppo lento | `/perf-check <funzione o comando> [comando dei test]`: `tools`, un `run` per la base, un `profile`, e `ab` per ogni modifica, tenuta solo se batte il rumore |
| due misure di un benchmark salvate in momenti diversi | lo script di perf-check: `compare <before.json> <after.json>` (una modifica sola: `/perf-check`) |
| testo che va bene segnalato come slop | tienilo con motivo `fp`, `scan.py verdict`, ogni tanto `scan.py audit` |
| skill che imparano da te e ricordano le tue correzioni | niente: ogni skill tiene le lezioni in `.supah/LESSONS.md`, e ogni scanner sposta il livello di una regola dopo 30 tuoi verdetti |
| tanti file, o una macchina lenta | `orchestrate` parte da solo; `/orchestrate` per i tuoi lavori |
| una sessione interrotta | rilancia lo stesso comando: `.slop-audit/`, `.slop-design/`, `.deps-review/`, `.buyer-panel/`, `.perf-check/` e `.orchestrator/` tengono lo stato |
| usi anche mattpocock/skills | `/setup-matt-pocock-skills` una volta |

Tra un comando e l'altro, quando lo stato resta su disco, scrive `/clear`, così ogni passo parte da un contesto pulito. Ogni consiglio spiega il perché con cinque principi: prove prima di cambiare, misurare invece di indovinare, passi piccoli e reversibili, sono le persone a decidere cosa esce dalla macchina, funziona da sola e si integra tramite configurazione.
