# perf-check

Makes slow code faster and proves it. You name the slow path; the skill writes a benchmark it can repeat, measures a baseline over several runs with their spread, profiles the path, and tries one change at a time on the hot spots the profile shows. A change stays only when the benchmark beats the noise and your tests stay green; every other change is reverted and listed.

*Versione italiana in fondo: [Italiano](#italiano).*

## Install

```sh
npx skills@latest add guarriellocristianmichele/supah-skills -s perf-check
claude plugin install perf-check --marketplace guarriellocristianmichele/supah-skills --scope user
```

Every route and scope is in the [repository README](../../README.md#installation-1-minute-setup). Requirements: Python 3.10 or newer on `PATH`, standard library only, and git.

## Use

```text
/perf-check the report export in src/report.py pytest tests/test_report.py
```

Or ask in plain words: "the import takes a minute, can you make it faster?" The agent also reaches for it when you ask whether a change made something faster.

## What a run looks like

```text
10 runs of `python .perf-check/export/bench.py` (seconds printed by the command, 1 warmup), tests green
median 0.8123 s  spread 0.0214 s (2.6% of the median: q1 0.8011 s, q3 0.8225 s)  min 0.7962 s  max 0.8410 s

profiler cProfile (python -m cProfile), 1 run of .perf-check/export/bench.py, by own time
    own s   total s     calls  function
   0.7311    0.7342         1  src/report.py:41(merge_rows)

20 pairs of `python .perf-check/export/bench.py` timed by bench.py, before in .perf-check/export/before, after here, tests green
before median 0.8123 s  spread 0.0214 s (2.6% of the median: q1 0.8011 s, q3 0.8225 s)  min 0.7962 s  max 0.8410 s
after median 0.0917 s  spread 0.0031 s (3.4% of the median: q1 0.0903 s, q3 0.0934 s)  min 0.0889 s  max 0.0968 s
pairs after/before: median 0.113, q1 0.110, q3 0.116; after won 20 of 20
change -88.7% in the median pair (medians 0.8123 s -> 0.0917 s)
verdict faster: the after run won 20 of 20 pairs (sign test p = 9.5e-07) and the median pair gained 88.7% (floor 5%); keep the change
```

## How a change is judged

The script `scripts/bench.py` runs the benchmark several times and reports the median and the spread, the range that holds the middle half of the runs. To judge a change, the skill keeps the code before it in a git worktree and times the two versions in 20 pairs, taking turns at going first, so both see the same load on your machine. The change counts as faster when it wins so many pairs that a change doing nothing would win as many at most once in a hundred tries, and the median pair gains at least 5%. Anything else is noise or a loss, and the change is reverted. A change that breaks your tests is never timed. Two runs saved at different times can be compared too (`bench.py compare`); there the gain must also clear both spreads, because a machine's load drifts between them.

The profile decides what to change: each change names the function it targets in the profile, and code the profile does not point to stays as it is, even when it looks slow.

## Profilers and timers

The skill uses the tools your machine has, and the report names the one it used. `bench.py tools` lists them.

| Code | Profiler | When |
| --- | --- | --- |
| Python | `cProfile` | always, it ships with Python |
| JavaScript (`.js`, `.mjs`, `.cjs`) | `node --cpu-prof` | Node on `PATH`; it samples, so the report has no call counts |
| PHP | Xdebug | `php` on `PATH` with the Xdebug extension loaded |
| PHP | Blackfire | no Xdebug, and `blackfire` on `PATH`: the report has the totals and the link to the profile page in your Blackfire account |

With no profiler for the language, the run still completes: the script times one run itself and the report says `profiler none` and what it looked for.

Whole commands are timed by [`hyperfine`](https://github.com/sharkdp/hyperfine) when it is installed, which subtracts the shell's start-up time; otherwise by the script's own clock. The report and the saved runs name the timer, and `compare` refuses two runs timed differently. A change is always judged by the script's clock, because hyperfine times all the runs of one command before the next and cannot take turns in pairs.

## What it leaves

Each slow path gets a folder `.perf-check/<name>/` at the repository root, kept out of git through `.git/info/exclude`: the benchmark, the baseline runs (`base.json`), the profile, one saved run per change tried, and `log.md` with every verdict. Two git worktrees sit there while it works (`start`, the code as it was, and `before`, the last kept state); the run removes them at the end. The kept changes are commits on the branch `perf/<name>`, each with its numbers in the message; merging it is your call. Run the same command again after an interruption and it reads `log.md` and goes on with the changes not yet tried.

## Limits

- Profiling covers Python, JavaScript on Node and PHP. Other languages are timed as whole commands, and the report says that no profiler was used.
- Timing is only as steady as your machine: when the spread is above 10% of the median, the script says so. On a busy machine a small gain cannot win enough pairs to count; close builds and browsers, or raise the number of pairs.
- A worktree holds only the files git tracks: what the benchmark needs that git ignores (`node_modules`, `vendor`, build output) is linked or built there first.
- The benchmark and test commands run through the shell exactly as written, so the skill never pre-approves them: Claude Code asks you to confirm each one.
- Pages in a browser are not measured yet; the skill works on code and commands.

## Italiano

Rende più veloce il codice lento e lo dimostra. Indichi il percorso lento; la skill scrive un benchmark ripetibile, misura la base su più esecuzioni con la loro dispersione, profila il percorso e prova una modifica alla volta sui punti caldi che il profilo mostra. Una modifica resta solo se il benchmark migliora oltre il rumore e i tuoi test restano verdi; le altre vengono annullate ed elencate.

### Installazione

`npx skills@latest add guarriellocristianmichele/supah-skills -s perf-check`, oppure come plugin di Claude Code con `claude plugin install perf-check --marketplace guarriellocristianmichele/supah-skills --scope user`. Richiede Python 3.10 o superiore su `PATH` (solo libreria standard) e git.

### Uso

`/perf-check l'export del report in src/report.py pytest tests/test_report.py`, oppure a parole: "l'import ci mette un minuto, puoi renderlo più veloce?". L'agente la usa anche quando chiedi se una modifica ha reso qualcosa più veloce.

### Come giudica una modifica

Lo script `scripts/bench.py` esegue il benchmark più volte e riporta la mediana e la dispersione, cioè l'intervallo che contiene la metà centrale delle esecuzioni. Per giudicare una modifica la skill tiene il codice di prima in un worktree git e cronometra le due versioni in 20 coppie, alternando chi parte per prima, così entrambe vedono lo stesso carico della macchina. La modifica è più veloce quando vince così tante coppie che una modifica inutile ci riuscirebbe al massimo una volta su cento, e la coppia mediana migliora almeno del 5%. Tutto il resto è rumore o un peggioramento, e la modifica viene annullata. Una modifica che rompe i test non viene misurata. Si possono confrontare anche due misure salvate in momenti diversi (`bench.py compare`): lì il guadagno deve superare anche entrambe le dispersioni, perché il carico della macchina cambia tra l'una e l'altra.

Il profilo decide cosa cambiare: ogni modifica nomina la funzione del profilo a cui mira, e il codice che il profilo non indica resta com'è, anche se sembra lento.

### Profiler e cronometri

La skill usa gli strumenti che la macchina ha, e il report dice quale ha usato; `bench.py tools` li elenca. Python: `cProfile`, sempre, perché è incluso in Python. JavaScript (`.js`, `.mjs`, `.cjs`): `node --cpu-prof` con Node su `PATH`; campiona, quindi il report non ha il numero di chiamate. PHP: Xdebug con `php` su `PATH` e l'estensione caricata, altrimenti Blackfire se `blackfire` è su `PATH`, con i totali e il link alla pagina del profilo nel tuo account Blackfire. Senza un profiler per il linguaggio l'esecuzione si completa lo stesso: lo script cronometra un'esecuzione e il report scrive `profiler none` e cosa ha cercato.

I comandi interi li cronometra [`hyperfine`](https://github.com/sharkdp/hyperfine) se è installato, che toglie il tempo di avvio della shell, altrimenti l'orologio dello script. Il report e le misure salvate dicono quale, e `compare` rifiuta due misure cronometrate in modo diverso. Una modifica è sempre giudicata con l'orologio dello script, perché hyperfine cronometra tutte le esecuzioni di un comando prima del successivo e non può alternarle a coppie.

### Cosa lascia

Ogni percorso lento ha una cartella `.perf-check/<name>/` nella radice del repository, esclusa da git con `.git/info/exclude`: il benchmark, le misure di base (`base.json`), il profilo, una misura salvata per ogni modifica provata e `log.md` con ogni verdetto. Mentre lavora ci tiene due worktree git (`start`, il codice com'era, e `before`, l'ultimo stato tenuto), che rimuove alla fine. Le modifiche tenute sono commit sul branch `perf/<name>`, ognuno con i suoi numeri nel messaggio; fare il merge spetta a te. Dopo un'interruzione rilancia lo stesso comando: legge `log.md` e prosegue con le modifiche non ancora provate.

### Limiti

- Il profilo copre Python, JavaScript su Node e PHP. Gli altri linguaggi sono cronometrati come comandi interi, e il report dice che non è stato usato un profiler.
- La misura è stabile quanto la macchina: con una dispersione sopra il 10% della mediana lo script lo segnala. Su una macchina carica un guadagno piccolo non vince abbastanza coppie; chiudi build e browser, o aumenta le coppie.
- Un worktree contiene solo i file che git traccia: quello che serve al benchmark e che git ignora (`node_modules`, `vendor`, l'output della build) viene collegato o costruito lì prima.
- I comandi del benchmark e dei test passano dalla shell così come sono scritti, quindi la skill non li approva in anticipo: Claude Code ti chiede di confermare ognuno.
- Le pagine nel browser non sono ancora misurate; la skill lavora su codice e comandi.
