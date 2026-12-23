# PHP strings are read everywhere, and one unread format makes an audit partial

An audit of a Laravel and Filament application ended `COMPLETE`, while about 80 lines on screen joined facts with a middot (issue #95). The design scanner did not read Blade or PHP, `middot-meta` saw a separator only between literal words, and the report called what it had skipped clean. The scanner now reads values as part of the text, in every framework, and strings that code builds. Three choices behind that are not visible in the code.

## Decisions

- **PHP strings are read in every `.php` file**, except tests, migrations and comments. In the Laravel projects measured for #95, about half of the lines with a middot sat outside the Filament and Livewire folders: in enums, models and services, whose strings a page prints later. What a reader never sees is left out by what the code does with it (an exception, a log, a console command's output), as in JavaScript, never by where the class lives. The audit's inventory is narrower than the scan: it takes a plain `.php` file only when it has markup outside its PHP tags, imports or extends a UI class (Filament, Livewire, a view component), sits in the namespace a project gives those, or has a hit, so no worker is sent to read a controller.
- **One unread format is enough to make an audit partial.** An audit is a claim about the whole platform, so a single file in a view format the scanner cannot read (Twig, ERB, Razor) opens the report with `PARTIAL` and the extension with its count, even when every surface was judged. The formats are reported, not supported.
- **Forms the archived corpus cannot hold are judged on public repositories.** The calibration corpus of ADR 0011 is pages as the browser received them, where every value is already printed, so it has no `{{ $a }} · {{ $b }}` and no `implode(' · ', $facts)`. Their precision comes from hits judged by reading them in public Laravel and frontend repositories, pinned by commit, and the verdict comments name both. The tier thresholds stay those of ADR 0011.

## Considered options

- Reading PHP strings only in UI folders (`app/Filament`, `app/Livewire`, view components): rejected. It would have missed about half of the lines, and the folder list would follow each framework's conventions.
- Guessing from a class's code whether it builds UI: rejected for the scan. A model's `summary()` looks the same whether a page or a report prints it; the person or the model that judges the hit can tell. The inventory does guess, because there a wrong guess costs a file left unread by a worker, and a file with a hit is always in.
- Reading PHP with a `php` binary when there is one, as the code scanner does (ADR 0022): rejected. Two machines would give an audit different hits. `phpcode.py` finds the strings, the values in them and the comments in Python; on the 2,000 PHP files of the code corpus (ADR 0010) it finds the same strings and comments as PHP's own tokenizer.
- `PARTIAL` only when the main view format is unread: rejected. "Main" needs a threshold, and every file under it would be reported as clean.
- Supporting each template language: rejected for now. Each one needs its own reader and its own judged sample; naming the gap costs one line and is true for all of them.
- Leaving the dynamic forms at their designed tier without judged hits, as the `system` rules (ADR 0021): rejected. Those compare a file with the project's own components, which is evidence on its own; a middot between two values is not.
- Judging the forms on the private projects where the gap was found: rejected. Nobody else could check the verdicts, and this repository names no private project.

## Consequences

- A hit in a class can be a string no page shows, such as a cache key or a prompt. It is judged where the string is used and kept as `fp`. A file that imports a terminal library, a string with Markdown syntax and what goes in the page's head are left out by the scanner, because the judged sample found them as repeated false positives.
- In a class only strings are read: `middot-meta` reads what the code builds, and the text rules read the text nodes of strings that hold markup. The rules for classes, colours and styles read a `.php` file only outside its PHP tags.
- A folder of tests or migrations is found from the project's root (`composer.json`, `package.json` or `.git`), and one inside a Filament, Livewire or views folder is a surface: a laboratory's `Resources/Tests` is read.
