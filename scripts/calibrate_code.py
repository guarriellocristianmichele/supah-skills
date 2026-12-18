#!/usr/bin/env python3
"""Calibrate the code scanner (skills/ai-slop-audit/scripts/codescan.py) on human and AI code. Stdlib only.

  python scripts/calibrate_code.py fetch [--ai-per-model N] [--langs py,js,php]
                                                          CodeMirage human and 2025-model files into .calibration/code/;
                                                          --langs fetches only those languages again
  python scripts/calibrate_code.py frontier [--per-lang N] [--models opus,sonnet,haiku] [--jobs J]
                                                          regenerate human seed files with today's Claude models
  python scripts/calibrate_code.py run                    scan every document
  python scripts/calibrate_code.py sample RULE --lang L [--n 8] [--seed 0] [--context 4]
                                                          hits of one rule with the code around them, to judge
  python scripts/calibrate_code.py report                 tiers -> codescan-calibration.json + results note

Method: the prose calibration's (ADR 0007, docs/research/2026-11-false-positive-control.md), with a file as
the document. Human side: CodeMirage human files (GitHub code cleaned in May 2022). AI side used for
likelihood ratios: the frontier stratum, written by `claude -p` from a summary of a human seed file (the
CodeMirage protocol: describe the file, then reimplement it at the same length), in an empty folder with
hooks and user settings off. The CodeMirage 2025-model files are reported beside it.

CodeMirage is CC BY-NC-ND 4.0: fetched and generated files stay in the ignored .calibration/ folder and
only counts reach the repository (docs/research/2026-11-ai-code-corpora.md).
"""
import argparse
import concurrent.futures
import csv
import difflib
import io
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calibrate  # noqa: E402  (wilson, admit, http_json)

WORK = os.path.join(ROOT, ".calibration", "code")
DOCS = os.path.join(WORK, "docs.jsonl")
SCANS = os.path.join(WORK, "scans.jsonl")
FRONTIER = os.path.join(WORK, "frontier")
SUMMARIES = os.path.join(WORK, "summaries")
SCANNER = os.path.join(ROOT, "skills", "ai-slop-audit", "scripts")
OUT_JSON = os.path.join(SCANNER, "codescan-calibration.json")
OUT_NOTE = os.path.join(ROOT, "docs", "research", "2026-11-code-calibration-results.md")
sys.path.insert(0, SCANNER)

DATASET = "HanxiGuo/CodeMirage"
LANGS = {"py": ("Python", ".py"), "js": ("JavaScript", ".js"), "php": ("PHP", ".php")}
# CodeMirage 2025-model files per model, language and split (test and train): 120 per model for py and js,
# 100 for php (docs/research/2026-11-ai-code-corpora.md)
AI_PER_MODEL = {"py": 60, "js": 60, "php": 50}
BATCH = 500  # documents per scan_many call in `run`
MAX_SIMILARITY = 0.5  # share of matching non-blank lines between seed and generation
CLAUDE_FLAGS = ["--no-session-persistence", "--setting-sources", "project",
                "--settings", '{"disableAllHooks": true}', "--tools="]


def stream_csv(split):
    """Rows of CodeMirage's CSV for a split, read as the download arrives (datasets-server /filter
    answers 500 on this dataset more often than not)."""
    url = "https://huggingface.co/datasets/%s/resolve/main/%s.csv" % (DATASET, split)
    csv.field_size_limit(2 ** 31 - 1)
    with urllib.request.urlopen(url, timeout=300) as r:
        yield from csv.DictReader(io.TextIOWrapper(r, encoding="utf-8", newline=""))


def cmd_fetch(args):
    os.makedirs(WORK, exist_ok=True)
    wanted = args.langs.split(",") if args.langs else list(LANGS)
    names = {LANGS[lang][0]: lang for lang in wanted}
    # documents of the languages not fetched again stay as they are, so adding a language costs one download
    kept = [d for d in load_docs() if d["lang"] not in wanted] if os.path.exists(DOCS) else []
    # py and js share the generator they were first sampled with, so their sample stays the calibrated one
    shared = random.Random(7)
    rngs = {"py": shared, "js": shared}
    with open(DOCS + ".part", "w", encoding="utf-8") as out:  # a failed download leaves docs.jsonl as it was
        for doc in kept:
            out.write(json.dumps(doc, ensure_ascii=False) + "\n")
        for split in ("test", "train"):
            reservoirs, seen = {}, {}
            for i, row in enumerate(stream_csv(split)):
                lang = names.get(row.get("language"))
                if not lang:
                    continue
                doc = {"id": "%s/%s#%d" % (DATASET, split, i), "lang": lang, "split": split, "code": row["code"]}
                if row["source"] == "Human":
                    out.write(json.dumps(dict(doc, side="human", source="codemirage-human"), ensure_ascii=False) + "\n")
                elif row.get("variant") == "Normal":  # reservoir sample per model and language
                    key = (lang, row["source"])
                    seen[key] = seen.get(key, 0) + 1
                    pool = reservoirs.setdefault(key, [])
                    item = dict(doc, side="ai", source="codemirage-" + row["source"])
                    per_model = args.ai_per_model or AI_PER_MODEL[lang]
                    rng = rngs.setdefault(lang, random.Random(7))
                    if len(pool) < per_model:
                        pool.append(item)
                    elif rng.random() < per_model / seen[key]:
                        pool[rng.randrange(per_model)] = item
            for pool in reservoirs.values():
                for item in pool:
                    out.write(json.dumps(item, ensure_ascii=False) + "\n")
            out.flush()
            print("%s: done" % split, flush=True)
    os.replace(DOCS + ".part", DOCS)
    print("wrote %s" % DOCS)


def load_docs():
    with open(DOCS, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def claude(prompt, model, timeout=600):
    # The CLI attaches the file or folder behind any `@path` in a prompt, and seed code is full of `@`
    # (decorators, scoped imports): one such call wrote 300k tokens to the cache. A zero-width space after
    # each `@` keeps the text readable and inert. Prompt caching is off: every call has a fresh prefix,
    # so a cache write costs more than it saves.
    prompt = prompt.replace("@", "@​")
    env = dict(os.environ, DISABLE_PROMPT_CACHING="1")
    with tempfile.TemporaryDirectory() as empty:  # no CLAUDE.md, no project settings
        out = subprocess.run(["claude", "-p", prompt, "--model", model, "--output-format", "json", *CLAUDE_FLAGS],
                             cwd=empty, env=env, capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip()[:300] or out.stdout[:300])
    data = json.loads(out.stdout)
    usage = data.get("usage") or {}
    with open(os.path.join(WORK, "costs.jsonl"), "a", encoding="utf-8") as log:
        log.write(json.dumps({"model": model, "cost": data.get("total_cost_usd"), "turns": data.get("num_turns"),
                              "output": usage.get("output_tokens"),
                              "thinking": (usage.get("output_tokens_details") or {}).get("thinking_tokens"),
                              "cache_write": usage.get("cache_creation_input_tokens")}) + "\n")
    return data.get("result", ""), data.get("total_cost_usd") or 0.0


def fenced(text, lang):
    blocks = re.findall(r"```[\w+-]*\n(.*?)```", text, re.S)
    return max(blocks, key=len) if blocks else None


def summarise(seed):
    path = os.path.join(SUMMARIES, re.sub(r"\W", "_", seed["id"]) + ".txt")
    if os.path.exists(path):
        return open(path, encoding="utf-8").read()
    prompt = ("In at most 150 words, describe what this %s file does, as a request a developer would give a "
              "colleague: its purpose, the public functions or classes and what they do, and the libraries it "
              "uses. Describe behaviour, not wording or style. Do not name the project, its authors or its "
              "license. Plain text, no code.\n\n```\n%s\n```"
              % (LANGS[seed["lang"]][0], seed["code"][:12000]))
    text, _ = claude(prompt, "haiku")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return text


def generate(seed, model):
    target = os.path.join(FRONTIER, model, re.sub(r"\W", "_", seed["id"]) + LANGS[seed["lang"]][1])
    if os.path.exists(target) or os.path.exists(os.path.join(FRONTIER, "_recalled", model, os.path.basename(target))):
        return 0.0
    summary = summarise(seed)
    lines = seed["code"].count("\n") + 1
    prompt = ("Write the complete %s file described below, about %d lines long. Reply with the code in a "
              "single fenced block.\n\n%s" % (LANGS[seed["lang"]][0], lines, summary))
    text, cost = claude(prompt, model)
    code = fenced(text, seed["lang"])
    if code:
        # a model that recognises the seed recalls it instead of writing new code; such files are human
        # code on the AI side, so they are set aside (CodeMirage caps BLEU at 0.5 for the same reason)
        if copied(seed["code"], code) > MAX_SIMILARITY:
            target = os.path.join(FRONTIER, "_recalled", model, os.path.basename(target))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            f.write(code)
    return cost


def copied(original, generated):
    a = [l.strip() for l in original.splitlines() if l.strip()]
    b = [l.strip() for l in generated.splitlines() if l.strip()]
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def cmd_frontier(args):
    os.makedirs(SUMMARIES, exist_ok=True)
    docs = load_docs()
    seeds = []
    for lang in LANGS:
        pool = [d for d in docs if d["lang"] == lang and d["side"] == "human" and d["split"] == "test"]
        seeds += pool[:args.per_lang]
    jobs = [(s, m) for m in args.models.split(",") for s in seeds]
    spent, failed, done = 0.0, 0, 0
    # summaries first, one per seed, so parallel generations never write the same file
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        for future in concurrent.futures.as_completed([pool.submit(summarise, s) for s in seeds]):
            try:
                future.result()
            except Exception as e:  # a failed seed is retried on the next run
                failed += 1
                print("summary failed:", e, flush=True)
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        futures = {pool.submit(generate, s, m): (s["id"], m) for s, m in jobs}
        for future in concurrent.futures.as_completed(futures):
            try:
                spent += future.result()
            except Exception as e:
                failed += 1
                print("failed %s %s: %s" % (*futures[future], e), flush=True)
            done += 1
            if done % 25 == 0:
                print("%d/%d done, %d failed, $%.2f" % (done, len(jobs), failed, spent), flush=True)
    print("frontier: %d jobs, %d failed, $%.2f; rerun to retry the failures" % (len(jobs), failed, spent))


def all_docs():
    """CodeMirage documents and the frontier files beside them."""
    docs = load_docs()
    by_ext = {ext: lang for lang, (_, ext) in LANGS.items()}
    for model in sorted(m for m in os.listdir(FRONTIER) if not m.startswith("_")) if os.path.isdir(FRONTIER) else []:
        for name in sorted(os.listdir(os.path.join(FRONTIER, model))):
            lang = by_ext.get(os.path.splitext(name)[1])
            if lang:
                with open(os.path.join(FRONTIER, model, name), encoding="utf-8") as f:
                    docs.append({"id": "%s/%s" % (model, name), "lang": lang, "side": "ai",
                                 "source": "frontier-" + model, "code": f.read()})
    return docs


def cmd_run(args):
    import codescan
    os.environ["SUPAH_CODE_NO_CALIBRATION"] = "1"
    docs = all_docs()
    with open(SCANS, "w", encoding="utf-8") as out:
        # scan_many tokenizes the PHP files of a batch in one php call; batches keep that call's input small
        for start in range(0, len(docs), BATCH):
            batch = docs[start:start + BATCH]
            for d, r in zip(batch, codescan.scan_many([(d["code"], "x" + LANGS[d["lang"]][1]) for d in batch])):
                counts = {}
                for h in r["hits"]:
                    counts[h["rule"]] = counts.get(h["rule"], 0) + 1
                out.write(json.dumps({"id": d["id"], "lang": d["lang"], "side": d["side"], "source": d["source"],
                                      "parsed": r["skipped"] is None, "reader": r["reader"],
                                      "lines": d["code"].count("\n") + 1, "rules": counts,
                                      "hits": [[h["rule"], h["line"]] for h in r["hits"]]}) + "\n")
    print("scanned %d documents -> %s" % (len(docs), SCANS))


def cmd_sample(args):
    """Hits of one rule in one language with the code around them, to judge by reading (ADR 0010)."""
    scans = [json.loads(line) for line in open(SCANS, encoding="utf-8")]
    pool = [(d["id"], line) for d in scans if d["lang"] == args.lang and d["parsed"]
            for rule, line in d.get("hits", []) if rule == args.rule]
    rng = random.Random(args.seed)
    rng.shuffle(pool)
    seen, picked = set(), []
    for doc, line in pool:  # one hit per file first, so a single file cannot fill the sample
        if doc not in seen:
            seen.add(doc)
            picked.append((doc, line))
    picked = (picked + [p for p in pool if p not in picked])[:args.n]
    code = {d["id"]: d["code"] for d in all_docs() if d["id"] in {doc for doc, _ in picked}}
    import codescan
    for doc, line in picked:
        lines = codescan.normalize(code[doc]).split("\n")  # the lines the scanner counted
        print("== %s:%d" % (doc, line))
        for n in range(max(1, line - args.context), min(len(lines), line + args.context) + 1):
            print("%s%4d  %s" % (">" if n == line else " ", n, lines[n - 1][:160]))
        print()
    print("%d hits of %s/%s across %d files" % (len(pool), args.rule, args.lang, len(seen)))


# Hits judged by reading them in context, drawn with `sample RULE --lang L` (default seed 0, one hit per file
# first): (real slop, judged) per rule and language. A hit is real when the code does not need what it matched,
# whoever wrote it (ADR 0003). Add verdicts here and rerun `report`.
#
# 2026-11-14: 8 hits per rule judged across py and js together, the language not recorded; superseded below,
# since the floor is per language (ADR 0010).
#
# 2026-12-17, judged by the model that added the PHP stratum (offer a human audit of these samples):
# - placeholder/py: 5 of the 8 hits are `.. your code here ..` in one exercise scaffold, judged real; the fps are
#   TODO notes beside working code. php: PhpStorm and PHPUnit skeleton stubs, all real.
# - step-comment/py: the fps are numbered lists in licence headers and in explanations; js: a numbered
#   precedence order. php: numbered section banners in AI files, no human hit.
# - restating-comment/php: both fps are the first line of a comment block whose next lines add a reason.
# - swallowed-exception/py, 16 drawn (seed 0, --n 16), 15 read: fps are best-effort calls with a comment,
#   a `# noqa` or `# nosec`, or a fallback right after; js: browser and polyfill guards.
# - forwarding-wrapper: fps are conditional compat definitions, callbacks an API requires, public entry
#   points (`lace(name)`) and a V8 test of indirect eval.
# - restating-docstring/py: the fps are Home Assistant methods, whose linter requires a docstring.
# - annotated-isinstance/py: the fp is a public crypto API checking its argument's class.
#
# 2026-12-17, structural PHP rules (#66), same judge, tokenizer reader:
# - docblock-type-echo/php: 16 drawn; the fp is a Magento class, whose coding standard requires every @param.
# - restating-docblock/php: 16 drawn; both fps are WordPress code (a plugin, a theme), whose WPCS sniffs
#   require a summary line.
# - forwarding-wrapper/php: all 39 hits read: 30 real, all in AI files; every hit in a human file (5) is a
#   framework convention: two WordPress column overrides, four Laminas service methods implementing their
#   interface, a protected Laravel extension point; also a Symfony controller's container accessor and a
#   template escape helper. Held at W below. catch-rethrow (0 hits), swallowed-exception (4), bool-return (5)
#   and annotated-type-check (1) are too rare in the PHP corpus to judge.
#
# 2026-12-17, #67, judged by the model that added the rules (seed 0; offer a human audit of these samples):
# - async-without-await/py, --n 10: the fps are Home Assistant platform hooks and aioamqp consumers, which
#   the framework calls as coroutines, and a test double of an async API; js, --n 10: a plugin method marked
#   `eslint-disable require-await` and placeholder bodies standing in for an async call.
# - unused-parameter/py, --n 12: the fps are signatures a caller fixes (Home Assistant setup hooks, Ansible
#   and OPC UA callbacks, KBEngine events, dispatch tables of sibling functions) and dummy bodies; js, --n 12:
#   Express handlers, event and node callbacks, placeholders; the real ones are mostly unused injected
#   AngularJS and Aurelia services. php, --n 12: simulated or placeholder bodies, xajax and Drupal callbacks.
# - bool-return/js: one hit in the corpus, none judged.
#
# 2026-12-17, review of #63: unused-parameter/py reports only the parameters after the last one read, as js
# and php do; its corpus hits fell from 261 to 171. Not re-judged: a fresh --n 12 sample (seed 0) is still
# mostly callbacks a caller fixes (GTK and Bokeh handlers, unittest's load_tests) and dummy bodies, so it
# stays far under M. docblock-type-echo/php gains 6 hits on methods named by a keyword (match, new), all real.
#
# 2026-12-17, round 2 of #63 (scanner edge cases), same judge, every corpus hit of the pairs never judged:
# - swallowed-exception/php, all 4: two real (a repository add and a SOAP call whose errors vanish); the fps
#   are a PHPUnit test that catches to assert on $e afterwards and a CakePHP dispatcher whose comment above
#   the try says why startup errors are ignored.
# - annotated-type-check/php, the 1 hit: real, is_string() on a parameter declared string.
# - bool-return/js, the 1 hit, and bool-return/php, all 5: real, `if (c) return true; else return false;`.
# Every pair below 8 judged hits now has all its corpus hits judged (placeholder/js, step-comment/js,
# catch-rethrow/js, swallowed-exception/js, annotated-isinstance/py and bool-return/py were already complete;
# changelog-comment and emoji-output have none): they stay W until users' verdicts (ADR 0018) add more.
# The edge-case fixes (a lexer for JavaScript and PHP line patterns, \n-only lines, no BOM) moved one corpus
# hit: a Python file with a byte order mark now parses, adding one restating-comment/py hit.
#
# 2026-12-18, second judge (docs/research/2026-12-second-judge.md): a second model judge re-read, blind, every
# judged hit of the pairs whose tier changed in #65 and of the PHP rules from #66 and #67 (171 hits, the same
# seed-0 samples), then argued each disagreement to a resolved verdict, written here. Changed: swallowed-exception/js
# 2 of 5 (a config loader that hides a throwing config file is real); swallowed-exception/py 8 of 15 (one fewer:
# a broad catch with no stated reason is real, one with a comment, noqa or fallback is not); unused-parameter/php
# 2 of 12 (a parameter a placeholder body ignores is needed once the body is written). forwarding-wrapper/php
# keeps 30 of 39 with other hits: a method an interface declares is not real, a renaming helper nothing imposes
# is. No tier changed.
PRECISION = {
    "placeholder/py": (6, 8), "step-comment/py": (4, 8), "restating-comment/py": (8, 8),
    "restating-docstring/py": (5, 8), "catch-rethrow/py": (7, 8), "swallowed-exception/py": (8, 15),
    "annotated-isinstance/py": (3, 4), "forwarding-wrapper/py": (3, 8), "bool-return/py": (5, 5),
    "placeholder/js": (5, 5), "step-comment/js": (3, 6), "restating-comment/js": (8, 8),
    "catch-rethrow/js": (4, 4), "swallowed-exception/js": (2, 5), "forwarding-wrapper/js": (5, 8),
    "placeholder/php": (8, 8), "step-comment/php": (8, 8), "restating-comment/php": (6, 8),
    "async-without-await/py": (2, 10), "async-without-await/js": (6, 10),
    "unused-parameter/py": (1, 12), "unused-parameter/js": (6, 12), "unused-parameter/php": (2, 12),
    "docblock-type-echo/php": (15, 16), "restating-docblock/php": (14, 16), "forwarding-wrapper/php": (30, 39),
    "swallowed-exception/php": (2, 4), "annotated-type-check/php": (1, 1), "bool-return/js": (1, 1),
    "bool-return/php": (5, 5),
}
# Ships at W whatever its precision, with the reason: the judged hits that back a higher tier do not come from
# the code users scan (ADR 0022).
HELD_AT_W = {
    "forwarding-wrapper/php": "precision comes from AI files only; all 5 hits in human files were framework "
                              "conventions (a WordPress column override, four Laminas methods their interface declares)",
}
S_PRECISION, M_PRECISION, MIN_JUDGED = 0.9, 0.7, 8


def precision_tier(real, judged):
    """ADR 0010: S at 90% and M at 70% of at least MIN_JUDGED hits judged in the language, else W."""
    if judged < MIN_JUDGED:
        return "W"
    share = real / judged
    return "S" if share >= S_PRECISION else "M" if share >= M_PRECISION else "W"


def rate(docs, rule):
    return sum(1 for d in docs if d["rules"].get(rule)), len(docs)


def cmd_report(args):
    import codescan
    scans = [json.loads(line) for line in open(SCANS, encoding="utf-8")]
    rules_out, rows = {}, []
    for lang in LANGS:
        mine = [d for d in scans if d["lang"] == lang and d["parsed"]]
        human = [d for d in mine if d["side"] == "human"]
        frontier = [d for d in mine if d["source"].startswith("frontier-")]
        older = [d for d in mine if d["side"] == "ai" and d["source"].startswith("codemirage-")]
        representative = len(frontier) >= calibrate.MIN_REPRESENTATIVE_AI
        for rule, (cat, designed, langs) in codescan.RULES.items():
            if lang not in langs.split():
                continue
            h, nh = rate(human, rule)
            a, na = rate(frontier, rule)
            o, no = rate(older, rule)
            _, h_up, lr = calibrate.admit(h, nh, a, na, representative)
            lr = round(lr, 2) if na else None  # no frontier stratum (optional for php): no ratio
            real, judged = PRECISION.get("%s/%s" % (rule, lang), (0, 0))
            tier = "W" if "%s/%s" % (rule, lang) in HELD_AT_W else precision_tier(real, judged)
            rules_out["%s/%s" % (rule, lang)] = {"tier": tier, "precision": [real, judged],
                                                 "human_rate": round(h / max(1, nh), 4),
                                                 "human_upper": round(h_up, 4), "frontier_rate": round(a / max(1, na), 4),
                                                 "codemirage_rate": round(o / max(1, no), 4), "lr": lr}
            if "%s/%s" % (rule, lang) in HELD_AT_W:
                rules_out["%s/%s" % (rule, lang)]["held"] = HELD_AT_W["%s/%s" % (rule, lang)]
            rows.append((lang, rule, designed, h, nh, a, na, o, no, lr, real, judged, tier))
        per_model = {}
        for d in frontier + older:
            per_model.setdefault(d["source"], []).append(d)
        rules_out.setdefault("_sizes", {})[lang] = {"human": len(human), "frontier": len(frontier),
                                                   "codemirage_ai": len(older),
                                                   "readers": {r: sum(d.get("reader") == r for d in mine)
                                                               for r in sorted({d.get("reader") for d in mine})},
                                                   "by_source": {k: len(v) for k, v in sorted(per_model.items())}}
    sizes = rules_out.pop("_sizes")
    with open(OUT_JSON, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"method": "ADR 0010: tier from judged precision; rates and likelihood ratios are context",
                   "sizes": sizes, "rules": rules_out}, f, indent=1)
        f.write("\n")
    write_note(rows, sizes, scans)
    print("wrote %s and %s" % (OUT_JSON, OUT_NOTE))


def pct(k, n):
    return "%d (%.1f%%)" % (k, 100.0 * k / n) if n else "n/a"


def write_note(rows, sizes, scans):
    lines = ["# Code scanner calibration results", "",
             "Generated by `python scripts/calibrate_code.py report`. Human side: CodeMirage human files "
             "(GitHub code cleaned in May 2022). Frontier side: files written by today's Claude models from a "
             "summary of a human seed file. CodeMirage side: the same protocol run in 2025 by ten models "
             "(Claude 3.5 Haiku, GPT-4o-mini, o3-mini, DeepSeek V3 and R1, Gemini 2.0, Llama 3.3, Qwen2.5-Coder). "
             "A hit is slop when the code does not need what it matched, whoever wrote it (ADR 0003), so the "
             "shipped tier comes from judged precision, the share of sampled hits that were real (ADR 0010): "
             "S needs %d%% and M %d%% of at least %d hits judged in that language; a rule with fewer ships at W "
             "until judged hits or the user's own verdicts (ADR 0018) move it. Human and AI rates, and the "
             "likelihood ratio of frontier to human, say how often each pattern turns up, not whether a hit is "
             "real. Each language names the readers its files went through (ADR 0022)." % (100 * S_PRECISION, 100 * M_PRECISION, MIN_JUDGED), ""]
    for lang, s in sizes.items():
        lines.append("%s: %d human files, %d frontier files, %d CodeMirage AI files; by source: %s; read by %s." % (
            LANGS[lang][0], s["human"], s["frontier"], s["codemirage_ai"],
            ", ".join("%s %d" % kv for kv in s["by_source"].items()),
            ", ".join("%s %d" % kv for kv in s["readers"].items())))
    unparsed = sum(1 for d in scans if not d["parsed"])
    lines += ["", "Files the scanner could not parse are left out (%d)." % unparsed, "",
              "| lang | rule | designed | human | frontier | CodeMirage AI | LR | precision | shipped |",
              "|---|---|---|---|---|---|---|---|---|"]
    for lang, rule, designed, h, nh, a, na, o, no, lr, real, judged, tier in rows:
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            lang, rule, designed, pct(h, nh), pct(a, na), pct(o, no), "n/a" if lr is None else "%.1f" % lr,
            "%d/%d" % (real, judged) if judged else "none judged",
            "W, held" if "%s/%s" % (rule, lang) in HELD_AT_W else tier))
    if HELD_AT_W:
        lines += ["", "Held at W whatever their precision: " + "; ".join(
            "%s, %s" % (pair, reason) for pair, reason in sorted(HELD_AT_W.items())) + "."]
    with open(OUT_NOTE, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("--ai-per-model", type=int, help="CodeMirage 2025-model files per model, language and split "
                   "(default: %s)" % ", ".join("%s %d" % kv for kv in AI_PER_MODEL.items()))
    f.add_argument("--langs", help="comma-separated languages to fetch again, the others kept (default: all)")
    g = sub.add_parser("frontier")
    g.add_argument("--per-lang", type=int, default=300)
    g.add_argument("--models", default="opus,sonnet,haiku")
    g.add_argument("--jobs", type=int, default=6)
    sub.add_parser("run")
    s = sub.add_parser("sample")
    s.add_argument("rule")
    s.add_argument("--lang", required=True, choices=sorted(LANGS))
    s.add_argument("--n", type=int, default=8)
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--context", type=int, default=4, help="lines shown before and after each hit")
    sub.add_parser("report")
    a = p.parse_args()
    {"fetch": cmd_fetch, "frontier": cmd_frontier, "run": cmd_run, "sample": cmd_sample, "report": cmd_report}[a.cmd](a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
