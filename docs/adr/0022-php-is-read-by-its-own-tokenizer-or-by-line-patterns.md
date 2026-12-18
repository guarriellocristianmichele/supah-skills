# PHP is read by its own tokenizer, or by line patterns

The code scanner read Python and JavaScript only, so a PHP project got no deterministic candidates and slop-guard stayed silent on `.php` writes. `skills/ai-slop-audit/scripts/codescan.py` now reads PHP through one of two readers, and every hit and every file in the JSON report names the reader it got: `ast` for Python, `tokenizer` or `line-patterns` for PHP, `line-patterns` for JavaScript.

- **tokenizer.** When a `php` binary is on PATH, one `php -r` call per scan tokenizes every PHP file with `token_get_all` and prints the tokens as JSON. Comments, strings, heredocs and attributes come out exact, as `tokenize` gives them for Python.
- **line-patterns.** Without `php`, or when the call fails, PHP is read with regular expressions over the code a small lexer leaves, the lexer JavaScript gets: it blanks strings (across lines), heredoc and nowdoc bodies, comments (`//` and `#`, not `#[`) and the HTML outside `<?php ... ?>`, so a comment marker in a string or in a page's text is never read as a comment. It cannot see a docblock's function or a parameter's use, so the rules that need them stay off for these files. On the 2,000 PHP corpus files it gives the tokenizer's 295 hits of the rules both readers apply, and no other.

The comment and residue rules (`placeholder`, `changelog-comment`, `step-comment`, `restating-comment`, `emoji-output`) the two catch rules (`catch-rethrow`, `swallowed-exception`), `forwarding-wrapper` and `bool-return` read PHP through both: without the tokenizer they are regexes over the whole file as in JavaScript, with the same filters as the tokenizer's (a wrapper's docblock and attributes are the text since the previous statement). The rules that need a docblock or a parameter's use read the tokens only: `unused-parameter` and three PHP rules, `restating-docblock` (a summary that repeats the method name, a `@param` or `@return` description that repeats the name or type), `docblock-type-echo` (a `@param` or `@return` with no description whose type is the native declaration, what php-cs-fixer's `no_superfluous_phpdoc_tags` removes) and `annotated-type-check` (`is_string($x)` or `$x instanceof T` on a parameter declared with that one type, the PHP form of `annotated-isinstance`). Blade templates (`.blade.php`) get the comment rules only, on their `{{-- --}}` comments and the `//` and `#` comments of `@php ... @endphp` blocks, always by line patterns: the tokenizer sees a template as inline HTML.

## Decisions

- ADR 0002 holds: the scanner stays standard-library Python. PHP is an optional helper, called when present, like `git` in designscan and doc-truth; nothing is installed, and a machine without PHP still gets a scan.
- `php` is found on PATH's absolute entries only, never in the current folder, so a `php.exe` planted in a scanned repository never runs (as for `git`). It runs with `display_errors=0`, Xdebug off and a marker line before its output, so warnings and extensions cannot corrupt the JSON. A file whose tokens do not add up to its source falls back to line patterns.
- One call per scan, not per file: the audit and the calibration scan hundreds of files, and starting PHP per file costs more than reading them. `scan_many` is the batch entry point; `scan_text` tokenizes a single file (slop-guard, one save).
- `forwarding-wrapper` leaves out what a framework or an interface imposes: magic methods, attributes and Doctrine annotations such as `@Route(...)`, `{@inheritdoc}` methods, `@deprecated` aliases, `parent::` calls, `new`, and the ArrayAccess, Iterator, Countable and JsonSerializable methods. It ships at W in PHP whatever its judged precision (`HELD_AT_W` in `scripts/calibrate_code.py`): 30 of its 39 corpus hits were real, all in AI files, while each of its 5 hits in human files was a framework convention (a WordPress column override, four Laminas service methods their interface declares). A second judge kept the count with other hits: an AI file's method that its interface declares is not real, and an AI Laravel command's helper that only renames another is (`docs/research/2026-12-second-judge.md`). Facades, service providers and magic methods produced no hit.
- PHP has its own calibration stratum: 1,000 CodeMirage human files against 1,000 files from its ten 2025 models (`variant='Normal'`, 100 per model). Its tiers come from PHP hits judged by reading them, as ADR 0010 requires for every language; a frontier stratum written by Claude is optional for PHP and was not generated.

## Considered options

- A PHP parser in Python: rejected. It would be the largest file in the repository and would lag the language; PHP's own tokenizer is exact for every version it runs.
- `nikic/php-parser` through Composer: rejected. It needs a `vendor/` folder the scanner would have to install, against ADR 0002.
- Tokenizer only, no fallback: rejected. The audit must work on any machine, and slop-guard must not go quiet because PHP is missing.
- `token_get_all` in its parse mode: rejected for now. It throws on a syntax error, and the comment rules do not need a parse.

## Consequences

- The same file can give different hits on two machines, one with PHP and one without. The reader in each hit says which, so a judged sample and a verdict can tell them apart.
- slop-guard routes `.php` saves to its copy of the scanner; a save with no hit on the new lines prints nothing.
- The docblock and type-check rules and `unused-parameter` build on the token stream and stay off for files read by line patterns.
- `unused-parameter` means the same in Python, JavaScript and PHP: only the parameters after the last one the body reads, since a caller fills the earlier ones by position.
