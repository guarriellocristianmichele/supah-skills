#!/usr/bin/env python3
"""Calibrate the design scanner (skills/ai-slop-design/scripts/designscan.py) on web pages. Stdlib only.

  python scripts/calibrate_design.py fetch [--human N] [--jobs J]
      AI-era pages: the sites labelled by design-slop-cop (MIT), each as the Wayback Machine snapshot
      closest to its label date. Human pages: a seeded sample of Tranco-listed domains as archived in
      mid-2021, before generated sites were common. HTML plus up to six linked stylesheets per page,
      into the ignored .calibration/design/.
  python scripts/calibrate_design.py run
      Scan every usable page; pages whose archived HTML is nearly empty (client-rendered apps) are
      counted and left out.
  python scripts/calibrate_design.py sample RULE [--n 8] [--seed S]
      Print hits of RULE drawn across both sides, with context, for the judging pass (ADR 0011).
  python scripts/calibrate_design.py report
      Tiers -> designscan-calibration.json and docs/research/2026-11-design-calibration-results.md.

Method (ADR 0011, after ADR 0010): a reflex is a default rather than an authorship signal, so a rule's
tier comes from judged precision, the share of sampled hits that are real. `reflex` and `chosen`
verdicts count as real (the rule found the pattern it names); only `fp` counts against. Rates on human
and AI-era pages, and slop-cop's page labels, are reported as context: a page label says a pattern is
somewhere on the page, never that a given hit is real.
"""
import argparse
import concurrent.futures
import io
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calibrate  # noqa: E402  (wilson)

WORK = os.path.join(ROOT, ".calibration", "design")
SCANS = os.path.join(WORK, "scans.jsonl")
SCANNER = os.path.join(ROOT, "skills", "ai-slop-design", "scripts")
OUT_JSON = os.path.join(SCANNER, "designscan-calibration.json")
OUT_NOTE = os.path.join(ROOT, "docs", "research", "2026-11-design-calibration-results.md")
sys.path.insert(0, SCANNER)

LABELS_URL = "https://raw.githubusercontent.com/AdrianKrebs/design-slop-cop/main/dataset/labels.jsonl"
TRANCO_URL = "https://tranco-list.eu/top-1m.csv.zip"
HUMAN_TIMESTAMP = "20210601"
HUMAN_RANKS = (1000, 100000)
UA = {"User-Agent": "supah-skills-calibration/1.0"}
MAX_CSS, MAX_BYTES = 6, 3 * 1024 * 1024
# a snapshot counts only inside its side's years: human pages before generated sites, AI-era pages near the labels
YEARS = {"human": (1996, 2021), "ai": (2025, 2100)}


def in_window(side, ts):
    lo, hi = YEARS[side]
    return lo <= int(ts[:4]) <= hi

# slop-cop label -> the designscan rules that look for the same thing (partial: slop-cop renders pages)
LABEL_RULES = {
    "gradients": {"purple-gradient"},
    "purple_accent": {"purple-gradient", "stock-swatch"},
    "slop_fonts": {"reflex-font"},
    "glassmorphism": {"glass-card"},
    "accent_stripe": {"accent-stripe"},
    "colored_glows": {"coloured-glow"},
    "icon_card_grid": {"icon-card-grid"},
    "numbered_steps": {"numbered-markers"},
    "stat_banner_row": {"stat-banner"},
    "shadcn_signature": {"shadcn-card"},
    "hero_eyebrow_pill": {"eyebrow"},
    "all_caps_headings": {"eyebrow", "tracked-caps"},
    "sidebar_emoji": {"emoji-icon"},
}


def get(url, tries=4, limit=MAX_BYTES):
    err = None
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read(limit)
        except urllib.error.HTTPError as e:
            if e.code in (404, 403, 410):
                return None
            err = e
        except Exception as e:  # archive.org drops connections under load
            err = e
        time.sleep(4 * (attempt + 1))
    print("  failed %s: %s" % (url, err), file=sys.stderr)
    return None


def snapshot(url, timestamp):
    """(timestamp, original url) of the Wayback snapshot closest to timestamp, or None."""
    data = get("https://archive.org/wayback/available?" + urllib.parse.urlencode({"url": url, "timestamp": timestamp}))
    try:
        closest = json.loads(data or b"{}").get("archived_snapshots", {}).get("closest") or {}
    except ValueError:
        return None
    if closest.get("available") and str(closest.get("status", "200")).startswith("2"):
        m = re.match(r"https?://web\.archive\.org/web/(\d+)/(.*)", closest["url"])
        if m:
            return m.group(1), m.group(2)
    return None


def raw(ts, url):
    return "https://web.archive.org/web/%sid_/%s" % (ts, url)


def save_page(side, slug, url, timestamp, meta):
    target = os.path.join(WORK, side, re.sub(r"[^\w.-]", "_", slug))
    if os.path.exists(os.path.join(target, "meta.json")):
        return True
    snap = snapshot(url, timestamp)
    if not snap:
        return False
    ts, original = snap
    if not in_window(side, ts):
        return False
    html = get(raw(ts, original))
    if not html:
        return False
    os.makedirs(target, exist_ok=True)
    text = html.decode("utf-8", errors="replace")
    with open(os.path.join(target, "page.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    sheets = []
    for m in re.finditer(r"<link\b[^>]*>", text, re.I):
        tag = m.group(0)
        href = re.search(r"""href\s*=\s*["']?([^"'\s>]+)""", tag, re.I)
        if href and re.search(r"""rel\s*=\s*["']?[^"'>]*stylesheet""", tag, re.I) and len(sheets) < MAX_CSS:
            css = get(raw(ts, urllib.parse.urljoin(original, href.group(1))))
            if css:
                name = "css-%d.css" % len(sheets)
                with open(os.path.join(target, name), "w", encoding="utf-8", newline="\n") as f:
                    f.write(css.decode("utf-8", errors="replace"))
                sheets.append(name)
    meta.update({"url": url, "snapshot": ts, "css": sheets})
    with open(os.path.join(target, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=1)
    return True


def labelled_sites():
    latest = {}
    for line in (get(LABELS_URL) or b"").decode("utf-8").splitlines():
        if line.strip():
            d = json.loads(line)
            latest[d["slug"]] = d  # append-only: the latest record per slug wins
    return list(latest.values())


def human_domains(n, seed=7):
    data = get(TRANCO_URL, limit=64 * 1024 * 1024)
    if not data:
        sys.exit("could not download the Tranco list from %s" % TRANCO_URL)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        rows = z.read(z.namelist()[0]).decode("utf-8").splitlines()
    lo, hi = HUMAN_RANKS
    pool = [r.split(",")[1] for r in rows[lo:hi]]
    random.Random(seed).shuffle(pool)
    return pool[:n]


def cmd_fetch(args):
    os.makedirs(WORK, exist_ok=True)
    jobs = []
    for d in labelled_sites():
        stamp = d.get("timestamp", "2026-04-25")[:10].replace("-", "")
        jobs.append(("ai", d["slug"], d["url"], stamp, {"labels": d["labels"], "source": "design-slop-cop"}))
    for domain in human_domains(args.human * 3):
        jobs.append(("human", domain, "https://%s/" % domain, HUMAN_TIMESTAMP, {"labels": {}, "source": "tranco-2021"}))
    saved = {"ai": 0, "human": 0}
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        futures = {}
        for job in jobs:
            futures[pool.submit(save_page, *job)] = job
        for fut in concurrent.futures.as_completed(futures):
            side = futures[fut][0]
            if fut.result():
                saved[side] += 1
            if saved["human"] >= args.human:
                for other in futures:
                    if futures[other][0] == "human":
                        other.cancel()
    print("fetch: %d AI-era pages, %d human pages in %s" % (saved["ai"], saved["human"], WORK))


def usable(html, sheets):
    """Archived HTML with styling to read: enough class attributes or stylesheet text."""
    return len(html) >= 2000 and (len(re.findall(r"\bclass\s*=", html)) >= 10 or sum(map(len, sheets)) >= 1000)


def cmd_run(args):
    import designscan
    os.environ["SUPAH_DESIGN_NO_CALIBRATION"] = "1"
    out_rows = 0
    with open(SCANS, "w", encoding="utf-8") as out:
        for side in ("ai", "human"):
            base = os.path.join(WORK, side)
            for slug in sorted(os.listdir(base)) if os.path.isdir(base) else []:
                folder = os.path.join(base, slug)
                if not os.path.exists(os.path.join(folder, "meta.json")):
                    continue
                with open(os.path.join(folder, "meta.json"), encoding="utf-8") as f:
                    meta = json.load(f)
                files = [("page.html", designscan.read(os.path.join(folder, "page.html")))]
                files += [(n, designscan.read(os.path.join(folder, n))) for n in meta.get("css", [])]
                ok = usable(files[0][1], [t for _, t in files[1:]]) and in_window(side, meta.get("snapshot", "0"))
                counts, hits = {}, []
                if ok:
                    for name, text in files:
                        for h in designscan.scan_text(text, name)["hits"]:
                            counts[h["rule"]] = counts.get(h["rule"], 0) + 1
                            hits.append({"file": name, "line": h["line"], "rule": h["rule"], "match": h["match"],
                                         "context": h["context"]})
                out.write(json.dumps({"id": "%s/%s" % (side, slug), "side": side, "usable": ok,
                                      "labels": meta.get("labels", {}), "rules": counts, "hits": hits[:400]}) + "\n")
                out_rows += 1
    print("scanned %d pages -> %s" % (out_rows, SCANS))


def load_scans():
    with open(SCANS, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def cmd_sample(args):
    pool = [(d["id"], h) for d in load_scans() if d["usable"] for h in d["hits"] if h["rule"] == args.rule]
    rng = random.Random(args.seed)
    rng.shuffle(pool)
    # one hit per page first, so a single page cannot fill the sample
    seen, picked = set(), []
    for doc, h in pool:
        if doc not in seen:
            seen.add(doc)
            picked.append((doc, h))
    picked += [p for p in pool if p not in picked]
    for doc, h in picked[:args.n]:
        print("%s %s:%d\n  match:   %s\n  context: %s\n" % (doc, h["file"], h["line"], h["match"], h["context"]))
    print("%d hits of %s across %d pages" % (len(pool), args.rule, len(seen)))


# Hits judged by reading them in context, drawn with `sample` (date the batch): (real, judged).
# `reflex` and `chosen` are real; `fp` is not. Add verdicts here and rerun `report`.
#
# 2026-11-15, judged by the model that wrote the scanner (offer a human audit of these samples):
# - purple-gradient: one fp, a rainbow shimmer with a single purple stop.
# - accent-stripe and low-contrast: the first sample found fps (a `--*-border-left-width` custom property;
#   `color` on social icons and on <hr>); the rules were fixed and a fresh sample (seed 2) judged.
# - placeholder-name and placeholder-phone: every hit in the corpus judged, too few for a tier.
# - eyebrow: one fp, a `cva` badge string in a script bundle rather than an element.
# - glued-arrow: the first sample found arrows drawing a flow ("→ observation →"); the rule was fixed
#   and a fresh sample (seed 2) judged.
#
# 2026-11-18, judged by the model that changed the rule (issue #50):
# - low-contrast now reads Tailwind arbitrary values (`text-[#0D9488] bg-[#CCFBF1]`). The run added 2 hits,
#   both judged real (12px teal on mint 3.3:1, 15px white on teal 3.7:1); a fresh default sample (seed 1)
#   judged 7 of 8 real, the fp a styled-components chip whose `color` equals its background (no text).
#
# 2026-11-19, judged by the model that changed the rule (0.15.1):
# - low-contrast reads the alpha of a hex or rgba() colour: text alpha blends over the background, and a
#   translucent background is not measured. The run dropped 12 hits, all text on a translucent tint of its own
#   colour (`#22c55e on #22c55e1f`), and added 1, `rgba(0,0,0,.5)` on `#ba903b` in a loading button, judged
#   real (chosen). A fresh sample (seed 3) judged 8 of 8 real.
#
# 2026-12-23, judged by the model that ran the sample (issue #102): text with values in it and strings built by code,
# which the archived pages cannot hold (ADR 0028). The hits come from public Laravel and frontend repositories, found
# with GitHub search, cloned at the commit named after each `@`, only read, and drawn with a seed, one hit per
# repository first. The counts are every judged hit the shipped scanner still reports, added to the archived ones.
# - emoji-icon: 12 of 12 real, seed 1. boostcampwm2025/web04-we-are-all-da-Vinci@5666fbdd,
#   Eng-Hasan-Hajjar/laravel12_volunteer_and_projects@3ee89703,
#   Eng-Hasan-Hajjar/laravel_13_Job_Platform_-Eng-Hasan-Hajjar@5d7ca301, glxaoc/biz-game@841d7f9c,
#   H5N1v2/ioBroker.open-meteo-weather@20145414, Hin-Nattapat/agent-quest@167ce057,
#   jontsai/openclaw-command-center@9045014f, lifeos-app/lifeos@3009bf67, Panda-995/StarKids@cd9cd3ba,
#   penpalabs/apex@e6560317, programozas-kft/nationforge-community@27154232, themicly/shopcrafty@7104b35b.
# - glued-arrow: 22 of 22 real. The first sample (seed 1) had 2 fps in 12, an arrow in an SVG diagram (penpalabs/apex)
#   and one pointing at the next element of a path (SalmeronDevZone/azure-lab, 9c8e65c3); the rule was fixed and a
#   fresh sample (seed 2) judged 12 of 12. 0xhav0c/ARGUS@8fb4ed10, 2ru17/Project-Engram@89f155e2,
#   ahmershahdev/zovita@e80b7b00, AlphaLuppi/FAKT@9ee4c483, brennanbrown/indiepaper@147b5ac4,
#   Carthavate/ai-engineering-arena@39754cb6, D1se0/hacknexus@02719e27, germondai/trawl@86a08f83,
#   ilyaux/Eve-flipper@f7c63915, LeoAlecksey/opsdeck@17f301bf, mohammedelkarsh/laravel-tenant-kit@009ae49f,
#   nextify-limited/libra@454e5c45, nirholas/crypto-data-aggregator@7cc10ee6,
#   periclesanfe/material_estudos_ifal@94b46f53, programozas-kft/nationforge-community@27154232,
#   ravidsrk/slop-detect@2f8a24e9, ridemountainpig/flightcn@201d4329, shopperlabs/shopper@81af803a,
#   taovc/pr-cockpit@c635b53d, tonyzedginidze/librecalculator@9cf06531, velyx-labs/velyx@3c732820,
#   yoanbernabeu/defifou@f0157940.
# - word-dash-label: every dynamic hit of the sample, 13, judged 12 real; the fp is a chart legend that opens with an
#   acronym (`AQM — peak delay`, penpalabs/apex). 0xhav0c/ARGUS@8fb4ed10, AhmedNasser-bug/finals-qb@f2280daa,
#   DNiev/ecu-lab@6afba19b, KoNananachan/Neuberg@dc9a4f7a, lifeos-app/lifeos@3009bf67, penpalabs/apex@e6560317,
#   strawmanode/freqscope@00cdbb1f. The archived hits were judged too. A document's title (`ALITA — …`) and a dateline
#   over 100 characters gave no reflex, so the rule skips both; of the 8 hits left 6 are real, the fps a dateline
#   (`LOS ANGELES — Taylor Swift…`) and a company's name (`ATE – Avenir Télématique`).
# - middot-meta: 105 of 115 real: Blade 10 of 10, PHP classes 25 of 28, JavaScript frameworks (React, Vue, Svelte,
#   Angular, Astro) and scripts 70 of 77. Five more fps were fixed with a test each time, and fresh samples judged
#   (seeds 1 to 5; the last draws hits across repositories, without the one-per-repository order): a console class
#   (Heyosseus/sloppy ReviewFormatter.php:186), Markdown (pushery/sqlens-for-laravel RemediationRenderer.php:144 and
#   RuleGuidance.php:110, anousss007/blatui RegistryDistribution.php:293) and the title of a <Head> component
#   (Maildun/maildun tags.tsx:65). JavaScript and Blade hits judged after the last fix: 45 of 48; PHP after its last
#   one: 10 of 12. The 10 fps left: terminal output in files that import no terminal library (fazxes/Claude-code
#   agents.ts:29, SystemTextMessage.tsx:634 and modelOptions.ts:225, orchetron/storm App.tsx:154,
#   pushery/sqlens-for-laravel RemediationRenderer.php:243), a Markdown report whose middot is in a plain line
#   (Heyosseus/sloppy MarkdownFormatter.php:43), a prompt for a model (lifeos-app/lifeos context-builder.ts:508), a
#   generated text file (D1se0/hacknexus cheatgen.ts:85), the name of a calendar event (wire-up-dev/wire-up
#   BookingCalendarFile.php:32) and a middot as a list bullet (wbielak-stack/avionics-cards cards.ts:293).
#   2ru17/Project-Engram@89f155e2, academico-sis/academico@aac5073a, AFA06/hyqanot-radar@5f5805d6,
#   agentic-actions/laravel@602efa2c, ahmershahdev/zovita@e80b7b00, AlphaLuppi/FAKT@9ee4c483,
#   anggagewor/purdia@812829dd, anousss007/blatui@36cd3e1c, ardavanshamroshan/filament-file-explorer@d5d40bd6,
#   bridge-mind/apex-formula@e5292b85, cogsend/cogsend@6a744647, D1se0/hacknexus@02719e27, DNiev/ecu-lab@6afba19b,
#   Eng-Hasan-Hajjar/laravel_13_cars_ai_diagnoise@cc18f424, fazxes/Claude-code@0607f147, fmoorenoo/LanzaMet@d2d7d8e0,
#   hamzaamry/hevier@6e9d4e0b, hatemsweileh/planvio@6adf2176, Heyosseus/sloppy@9cf33a37,
#   iriseye931-ai/rangewatch@dddf6c2d, JoaoMRB/EarthLive@7b1972af, Kisame76/filament-advanced-rich-editor@a4478781,
#   koamishin/KoamiStarterKit@8106ca85, LeoAlecksey/opsdeck@17f301bf, LeonardLeroy/poke-agents@573f96af,
#   liberusoftware/project-crm-laravel-php-filament@69d5b65f, lifeos-app/lifeos@3009bf67, lszyk26/wb2api@4001e83f,
#   Maildun/maildun@15e23717, manganate006/openlmnp@21508394, mangod12/OneAlert@cb1c0ac9,
#   marcpope/cortendesk@1c113795, matheusmongarde/central@b9184051, mbeacom/openleague@33825bfa,
#   MingyiSecLab/Atlas@d6982d4c, momcrm/momcrm@16029812, MrAdder/filament-logger@3db88ee8,
#   MuddyWinds/Readback@a1b0d858, notivn/AIEV@e40fe034, orchetron/storm@ca47e22e, packstub/filament-agents@8168a4bb,
#   penpalabs/apex@e6560317, programozas-kft/nationforge-community@27154232, pushery/sqlens-for-laravel@a4085d2d,
#   ravidsrk/slop-detect@2f8a24e9, remnashop/cabinet@389ff7a2, rootprint/rootprint@5d38bcf9,
#   SalmeronDevZone/azure-lab@9c8e65c3, sanmaxdev/linkforge@a05390f4, serhii-f8/filament-studio@b3117012,
#   shadcnstore/shadcn-dashboard-landing-template@89c15656, shashankswe2020-ux/whoop-mcp@fb549be6,
#   ShopDevX/adeptlydev@7527557c, Ssw7777/asset-monitor-26-9-6@1ae4d82c, swen-chan/trader-trainer@10c46354,
#   talen8/FlecBlog@8efe6d78, tanay1337/AeroBrief@dc52aad0, taovc/pr-cockpit@c635b53d, TGrpg/tgbox@629aca44,
#   themicly/shopcrafty@7104b35b, thesysdev/openui-f1-dashboard@278fe1b0, thomson1973/reink-weather@dfe2a980,
#   utsaaham/arogyamandiram@4deeb778, vincenzo-afk/Developer-OS@239783bc, vincenzo-afk/ReconGPT@e4c6d4a9,
#   wbielak-stack/avionics-cards@542ffe78, wire-up-dev/wire-up@1e7f690b, xeronsh/retraq@f9611b99.
#
# 2026-12-23, judged by the model that made the review fixes of issue #95: attributes in Vue, Angular, Svelte, Astro and
# Blade, and text or a separator under a condition. The same repositories were scanned again, and the hits the scanner
# before the fixes did not report were read: 143 of middot-meta, a seeded 40 of them (seed 1, one per repository first),
# and 1 of emoji-icon. No judged hit from the sample above was lost.
# - emoji-icon: 1 of 1 real (vincenzo-afk/Synapse PersonalPage.tsx:218).
# - middot-meta: 38 of 40 real: attributes 3 of 4, text and separators under a condition 35 of 36. The fps are an
#   attribute used to filter a list, never shown (`:text-value`, NodeSeekDev/NodeGet-board NodeMetadataForm.vue:248), and
#   terminal output in a file that imports no terminal library (fazxes/Claude-code Notifications.tsx:308).
#   A component's `title`, exempt now on a layout or a head component, added no hit.
#   alexsto1an/ha-ani-weather-card@c98921e5, anshk1234/stockly.ai@f6b84184, ColorlibHQ/velora-ui@2db06124,
#   cyclenoid/pwrx_public@74799f69, D1se0/hacknexus@02719e27, DNiev/ecu-lab@6afba19b, fazxes/Claude-code@0607f147,
#   hatemsweileh/planvio@6adf2176, Highfivery/Pointsy@b7cc9a00, iriseye931-ai/rangewatch@dddf6c2d,
#   jokerhutt/ludocode@6e20edd7, KareemmSayed/Threshold@ea747ee5, koamishin/KoamiStarterKit@8106ca85,
#   LeoAlecksey/opsdeck@17f301bf, lifeos-app/lifeos@3009bf67, lszyk26/wb2api@4001e83f, Maildun/maildun@15e23717,
#   mangod12/OneAlert@cb1c0ac9, matheusmongarde/central@b9184051, mbeacom/openleague@33825bfa,
#   momcrm/momcrm@16029812, NodeSeekDev/NodeGet-board@d7734707, nuxt-modules/mcp-toolkit@3b42aad3,
#   OpsiMate/OpsiMate@0403a4cd, penpalabs/apex@e6560317, provision-org/provision-core@c0b98273,
#   ShopDevX/adeptlydev@7527557c, shvmmshr/f1lytics@9501ea9e, Sparths/AnyHabit@bb39562c,
#   Ssw7777/asset-monitor-26-9-6@1ae4d82c, tanay1337/AeroBrief@dc52aad0, techspire0924/mycoach@51854ead,
#   tnandla/portfolio-os@50022565, tonysafonov/gramkit@f276446f, uasier/gp-ladder@7877e82b,
#   vercel-labs/knowledge-agent-template@fab8f307, vincenzo-afk/SPORTS@a192501f, vincenzo-afk/Synapse@ad1f83e8,
#   xeronsh/retraq@f9611b99, xuya227939/full-stack@9511adeb.
#
# 2026-12-23, judged by the model that wrote the reading (issue #106): the classes a Blade component gives its
# attribute bag with merge() and class(), and the class strings of one element read together, neither of which the
# archived pages hold. 50 public Laravel repositories, 17,730 Blade templates, found with GitHub code search, cloned
# at the commit named after each `@` and only read. Every hit the scanner before the change did not report was read,
# with no sampling, so one package can weigh much: 8 of the 19 hits of low-contrast are the form fields of
# dcblogdev/laravel-blade-components, one class string copied. The scan was run again after the review of the change.
# - transition-all: 46 of 46 real. purple-gradient: 1 of 1 real.
# - low-contrast: 18 of 19 real. The fp colours an icon, with no text in the element (picstome/picstome
#   ts-avatar.blade.php:30). Another of that kind no longer hits (relaticle/relaticle
#   workspace-logo-upload.blade.php:141): its colours come from an `x-bind:class`, now read as code whose strings a
#   condition picks from. Two more fps were fixed with a test, a checkbox whose `text-` class colours its mark
#   (cleaniquecoders/kickoff checkbox.blade.php:1, pinkary-project/pinkary.com checkbox.blade.php:3); the fix also
#   dropped 5 such hits on a plain class="…", 4 of them in theihasan/geezap and 1 in kyledoesdev/songrank.dev, and none
#   on the archived pages.
# - bypass: 2 of 2 real (velyx-labs/velyx copy-button.blade.php:18, theme-toggle.blade.php:30). The first run had 8 fps,
#   links of a menu whose current page alone has a background, read as buttons once their strings were joined
#   (anousss007/blatui 7, velyx-labs/velyx 1); fixed with a test. The fix misses a button whose background is under a
#   condition in every case. Two links here have that form, a button (devawebdeveloper/bladetailui btn.blade.php:12) and
#   a menu link (picstome/picstome app-nav-link.blade.php:15), and nothing in their classes tells them apart.
#   14 hits on the strings of 5 buttons are now 5 hits, not judged again.
# - Rules that no hit judged elsewhere measures are in WITHHELD, not in PRECISION (ADR 0028). The fps of glass-card: a
#   loading layer (coollabsio/coolify loading.blade.php:4) and a bar that is sticky under a condition
#   (reasvyn/internara navbar.blade.php:15). Of mono-label: code and a code field (govigilant/vigilant
#   textarea.blade.php:22, monicahq/monica code-value.blade.php:18, newdebugbar/newdebugbar code-block.blade.php:9 and
#   inspector-source-fact.blade.php:20, unoforge/flexiwind content.blade.php:34). Of unprefixed-grid: a 12-column grid
#   whose children set their span (moonshine-software/moonshine grid.blade.php:7). Of uniform-radius: the bars of a
#   spinner (neura-ui/neura-kit index.blade.php:137).
# - role-split compares every file of a run and prints each value it found, so a value that a component adds rewrites the
#   whole group's hits. 6 groups are new and were read, 5 of them real: danpalmieri/livewind-ui (focus of text
#   fields), dcblogdev/laravel-blade-components (radius and focus of text fields) and pinguimdolaravel/twitter (radius of
#   text fields and of actions). The fp is sennasolutions/ui (radius of actions), a round switch next to square tabs. The
#   rewritten hits were not judged.
#   The repositories with a new hit:
#   anousss007/blatui@36cd3e1c, benjamincrozat/blog-v5@622d4303, bhonewai-bot/Laravel-Multi-Tenancy@6ba0319a,
#   cleaniquecoders/kickoff@ee81ffc6, coollabsio/coolify@28de2d20, danpalmieri/livewind-ui@5c0e5f54,
#   dcblogdev/laravel-blade-components@cb4d9ea5, dcplibrary/ui@cd2d9652, devawebdeveloper/bladetailui@2feb7797,
#   enegalan/horizonhub@b357b8f2, exonos/livewirestack@20bb4201, fantasycalendar/Fantasy-Calendar@29ec76fa,
#   govigilant/vigilant@db48e305, Grafikart/Grafikart.fr@4083afe6, hunterboii97/solkio@6c4a0ba1,
#   imacrayon/snowbodyknows@14382c71, investbrainapp/investbrain@79101260, inxilpro/disastercheckin.com@a50a8e8d,
#   kyledoesdev/songrank.dev@88fd3d53, laravel/pulse@899340f3, laravelio/laravel.io@cb857dee, livewire/flux@84d5da97,
#   monicahq/monica@77a9bb47, moonshine-software/moonshine@2812437f, mviniciusca/warriorfolio@5da21a77,
#   neura-ui/neura-kit@1c213c95, newdebugbar/newdebugbar@6751c6db, noerd-dev/noerd@e64eaf5f,
#   picstome/picstome@61428d4d, pinguimdolaravel/twitter@d996dff8, pinkary-project/pinkary.com@af6bbd84,
#   reasvyn/internara@0d07e348, relaticle/relaticle@1bc37a75, rkwebforge/bladewell@9e163405,
#   sennasolutions/ui@4a2e7819, sheafui/components@9b385086, theihasan/geezap@16685384, umbrahq/ui@697cc8b0,
#   unoforge/flexiwind@302eed95, velyx-labs/velyx@3c732820, wireui/wireui@ae524c38.
#   With none: ashrafic/laravel-ai-orbit@84f60fc9, beerandcodeteam/workshop-crm@e098ff7a,
#   Jakub003/larabladeui@49e90964, laravolt/laravolt@66e70da1, magweter/spacepad@220a0bf3,
#   shopperlabs/shopper@81af803a, tallstackui/tallstackui@76898bdc. With only rewritten hits of role-split:
#   sparrowhawk-labs/pinion-ui@0c512f43, wirechat/wirechat@824d49fe.
#
# 2026-12-24, judged by fresh sessions of the model that ran the sample (issue #115), none of which saw what the first
#   reader thought: the two usability rules, which the archived pages hardly hit. Three scans of the source of 77
#   public applications, each judged by another session; the repositories with their commits, the rates and the method
#   are in docs/research/2026-12-usability-precision.md. Each scan was judged whole, and the scanner fixed after it
#   for every kind of fp that came back.
# - PRECISION counts the last scan only, less the 3 hits that its fixes removed: 14 repositories no fix had been
#   fitted to, and 3 new hits of the first two scans. With every judged hit that is still printed, nested-cards would
#   be 59 of 70 and table-as-cards 41 of 75; the hits of the first two scans shaped the fixes, so they flatter the
#   rules.
# - nested-cards: 12 of 18 real, 9 of them defects and 3 kept as objects one opens. The fps are notices without an
#   icon the rule knows (CapSoftware/Cap ContentManagement.tsx:379, pocket-id/pocket-id claims-preview.svelte:112,
#   mfts/papermark slack.tsx:545), a box standing in for one field (elie222/inbox-zero ReferralDialog.tsx:164,
#   nocodb/nocodb Form.vue:1844) and the placeholder shapes of an empty state (dubinc/dub
#   animated-empty-state.tsx:55).
# - table-as-cards: 11 of 16 real, all defects. The fps are text one reads (CapSoftware/Cap Examples.tsx:57,
#   elie222/inbox-zero ConversationActivity.tsx:58 and page.tsx:528), fixed tiles of a statistic (elie222/inbox-zero
#   StatsCards.tsx:21) and a history that holds one record (calcom/cal.com BlocklistEntryDetailsSheet.tsx:150).
# - The fps of the first two scans that are still printed. nested-cards: documenso/documenso document-dropzone.tsx:94,
#   mealie-recipes/mealie SearchFilter.vue:51; invoiceninja/invoiceninja pay_livewire.blade.php:75, nocodb/nocodb
#   License.vue:277, rybbit-io/rybbit EmbedWidgetDemo.tsx:229. table-as-cards: coollabsio/coolify
#   deployments-indicator.blade.php:27, documenso/documenso email-domains.$id.tsx:218, firefly-iii/firefly-iii
#   index.blade.php:93, index.blade.php:95, report.blade.php:30, formbricks/formbricks
#   contact-directory-removal-dialog.tsx:179, hatchet-dev/hatchet membership-claims.tsx:87, langfuse/langfuse
#   PlanLossSummary.tsx:74, SessionAnnotationProcessor.tsx:372, ConnectedSessionOutputCorrectionsDialog.tsx:85,
#   AutomationSidebar.tsx:78, TierConditionsEditor.tsx:87, marmelab/react-admin MobileGrid.tsx:32,
#   satnaing/shadcn-admin index.tsx:149, vendure-ecommerce/vendure customer-address-selector.tsx:154,
#   order-modification-preview-dialog.tsx:217, windmill-labs/windmill templates.ts:1145; directus/directus
#   notification-dialogs.vue:84, gitroomhq/postiz-app first.billing.component.tsx:314, leantime/leantime
#   showBoards.blade.php:20, kanbanCards.blade.php:20, mfts/papermark directory-sync-config-modal.tsx:128,
#   rybbit-io/rybbit HashtagGenerator.tsx:224, PageNameGenerator.tsx:181, UsernameGenerator.tsx:167, page.tsx:404,
#   AnalyticsDetectorForm.tsx:141, OGTagForm.tsx:144, SEOTitleForm.tsx:131.
# - After the review of issue #108 both rules read more forms. On the same 77 repositories the scanner printed the 145
#   hits it had printed before and one more, which a fresh session of the model judged fp: the entries of a side
#   navigation (table-as-cards, Dokploy/dokploy server-list.tsx:68). Links in a <nav> are left out since, so the
#   counts stay; with that hit, table-as-cards would be 11 of 17.
# - The last scan: anonaddy/anonaddy@5ef3320e, appwrite/console@843f17e6, calcom/cal.com@ae027bb7,
#   CapSoftware/Cap@647184ad, dubinc/dub@d491d094, elie222/inbox-zero@3a4cfc4a, langgenius/dify@db3578ab,
#   logto-io/logto@5a6ad481, lukevella/rallly@1ee7bb74, Mintplex-Labs/anything-llm@0e277cd0,
#   openpanel-dev/openpanel@a8ac25a9, pocket-id/pocket-id@02e323f3, solidtime-io/solidtime@b4ee40a3,
#   usememos/memos@9e197910.
PRECISION = {
    "purple-gradient": (8, 9), "gradient-text": (8, 8), "accent-stripe": (8, 8), "faux-chrome": (8, 8),
    "emoji-icon": (21, 21), "transition-all": (54, 54), "low-contrast": (44, 46), "dead-link": (8, 8),
    "missing-viewport": (8, 8), "placeholder-name": (4, 4), "placeholder-phone": (1, 1),
    "eyebrow": (7, 8), "middot-meta": (151, 163), "glued-arrow": (30, 30),
    "word-dash-label": (18, 21), "bypass": (2, 2), "nested-cards": (12, 18),
    "table-as-cards": (11, 16),
}
# (real, judged) for the rules that only the Blade components of issue #106 measure: the results note shows them, and
# they set no tier (ADR 0028)
WITHHELD = {
    "tracked-caps": (20, 20), "repeated-class-string": (44, 44), "stock-swatch": (12, 12), "tiny-text": (10, 10),
    "coloured-glow": (4, 4), "viewport-width": (3, 3), "glass-card": (6, 8), "mono-label": (3, 8),
    "unprefixed-grid": (0, 1), "uniform-radius": (0, 1), "role-split": (5, 6),  # groups of files, for role-split
}
# middot-meta: hits judged after the last fix that a judged hit led to
AFTER_LAST_FIX = {"JavaScript frameworks and Blade": (45, 48), "PHP classes": (10, 12),
                  "attributes and conditional text (issue #95)": (38, 40)}
S_PRECISION, M_PRECISION, MIN_JUDGED_S, MIN_JUDGED_M = 0.9, 0.7, 8, 8


def precision_tier(real, judged, designed, category=None):
    if judged < MIN_JUDGED_M:
        # ADR 0011: no rule ships at S or M unmeasured. ADR 0021: a system rule compares a file with the project's
        # own components, which single archived pages never carry, so it ships at its designed tier until
        # judged hits exist, and the user's verdicts move it (ADR 0018).
        return designed if category == "system" else "W"
    share = real / judged
    return "S" if share >= S_PRECISION and judged >= MIN_JUDGED_S else "M" if share >= M_PRECISION else "W"


def precision_text(rule):
    """What the results note says of a rule's judged hits."""
    if rule in PRECISION:
        return "%d/%d" % PRECISION[rule]
    return "not counted: %d/%d" % WITHHELD[rule] if rule in WITHHELD else "none judged"


def pct(k, n):
    return "%d/%d (%.1f%%)" % (k, n, 100.0 * k / n) if n else "n/a"


def agreement(pages, rule):
    """For every slop-cop label mapped to rule: (present pages hit, present pages, absent pages hit, absent pages)."""
    out = {}
    for label, rules in LABEL_RULES.items():
        if rule not in rules:
            continue
        present = [d for d in pages if d["labels"].get(label) == "present"]
        absent = [d for d in pages if d["labels"].get(label) == "not_present"]
        hit = lambda d: any(d["rules"].get(r) for r in rules)  # noqa: E731
        out[label] = (sum(map(hit, present)), len(present), sum(map(hit, absent)), len(absent))
    return out


def cmd_report(args):
    import designscan
    scans = load_scans()
    pages = [d for d in scans if d["usable"]]
    ai = [d for d in pages if d["side"] == "ai"]
    human = [d for d in pages if d["side"] == "human"]
    sizes = {"ai_fetched": sum(d["side"] == "ai" for d in scans), "ai_usable": len(ai),
             "human_fetched": sum(d["side"] == "human" for d in scans), "human_usable": len(human)}
    rules_out, rows = {}, []
    for rule, (cat, designed, _) in designscan.RULES.items():
        h = sum(1 for d in human if d["rules"].get(rule))
        a = sum(1 for d in ai if d["rules"].get(rule))
        _, h_up = calibrate.wilson(h, len(human))
        real, judged = PRECISION.get(rule, (0, 0))
        tier = precision_tier(real, judged, designed, cat)
        agree = agreement(ai, rule)
        rules_out[rule] = {"tier": tier, "designed": designed, "precision": [real, judged],
                           "human_rate": round(h / max(1, len(human)), 4), "human_upper": round(h_up, 4),
                           "ai_rate": round(a / max(1, len(ai)), 4),
                           "labels": {k: list(v) for k, v in agree.items()}}
        rows.append((rule, cat, designed, h, len(human), a, len(ai), agree, tier))
    with open(OUT_JSON, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"method": "ADR 0011: tier from judged precision; rates and slop-cop label agreement are context",
                   "sizes": sizes, "rules": rules_out}, f, indent=1)
        f.write("\n")
    write_note(rows, sizes)
    print("wrote %s and %s" % (OUT_JSON, OUT_NOTE))


def write_note(rows, sizes):
    lines = [
        "# Design scanner calibration results", "",
        "Generated by `python scripts/calibrate_design.py report`. AI-era pages: the sites labelled by "
        "design-slop-cop (Show HN launches, labels dated April 2026), read from the Wayback Machine snapshot "
        "closest to each label. Human pages: a seeded sample of Tranco-listed domains (ranks %d to %d) as "
        "archived in June 2021. Each page is its archived HTML plus up to %d linked stylesheets; pages whose "
        "HTML is nearly empty, mostly client-rendered apps, are left out." % (HUMAN_RANKS[0], HUMAN_RANKS[1], MAX_CSS),
        "",
        "AI-era: %d fetched, %d usable. Human: %d fetched, %d usable." % (
            sizes["ai_fetched"], sizes["ai_usable"], sizes["human_fetched"], sizes["human_usable"]), "",
        "The shipped tier comes from judged precision (ADR 0011): S needs %d%% of at least %d judged hits, M %d%% "
        "of at least %d; a rule with fewer judged hits ships at W, whatever its designed tier, except the system rules, which "
        "compare a file with the project's own components and keep their designed tier until judged (ADR 0021). Page rates say how often a pattern "
        "turns up, not whether a hit is real. Label agreement reads slop-cop's labels for the AI-era pages: "
        "*present* is the share of pages labelled present where the rule fired, *absent* the share of pages "
        "labelled absent where it fired anyway." % (100 * S_PRECISION, MIN_JUDGED_S, 100 * M_PRECISION, MIN_JUDGED_M),
        "",
        "An archived page has its values already printed. For the rules that also read values and strings built by code "
        "(`emoji-icon`, `glued-arrow`, `middot-meta`, `word-dash-label`), the precision adds hits judged by reading them in "
        "public Laravel and frontend repositories, pinned by commit (ADR 0028); the comments above `PRECISION` in "
        "`scripts/calibrate_design.py` name each repository, its commit, the counts and every false positive. The same holds "
        "for the classes a Blade component gives its attribute bag, with `merge` or `class`, which a page has already "
        "printed: hits of `low-contrast`, `purple-gradient`, `transition-all` and `bypass` judged there are in the counts.",
        "",
        "The archived pages hardly hit the two usability rules, `nested-cards` and `table-as-cards`, so their precision comes "
        "from the source of public applications: the last of three scans, nearly all of it on repositories no fix had "
        "been fitted to (docs/research/2026-12-usability-precision.md).",
        "",
        "*Not counted* marks a rule whose only judged hits come from those Blade components. They are one framework and the "
        "rule reads every one, so they set no tier: it ships as if none were judged, until hits from elsewhere are "
        "(ADR 0028).",
        "",
        "The counts leave out the hits that a fix removed after they were judged, so they flatter the rule. For "
        "`middot-meta`, the rule fixed most often, the hits drawn after the last fix give the fairer rate: %s." %
        "; ".join("%s, %d of %d" % (form, real, judged) for form, (real, judged) in AFTER_LAST_FIX.items()),
        "",
        "| rule | category | designed | human pages | AI-era pages | label agreement | precision | shipped |",
        "|---|---|---|---|---|---|---|---|"]
    for rule, cat, designed, h, nh, a, na, agree, tier in rows:
        labels = "; ".join("%s: present %s, absent %s" % (k, pct(p, np_), pct(q, nq))
                           for k, (p, np_, q, nq) in agree.items()) or "no label"
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            rule, cat, designed, pct(h, nh), pct(a, na), labels,
            precision_text(rule), tier))
    with open(OUT_NOTE, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("--human", type=int, default=200, help="usable human pages to collect")
    f.add_argument("--jobs", type=int, default=4)
    sub.add_parser("run")
    s = sub.add_parser("sample")
    s.add_argument("rule")
    s.add_argument("--n", type=int, default=8)
    s.add_argument("--seed", type=int, default=1)
    sub.add_parser("report")
    a = p.parse_args()
    {"fetch": cmd_fetch, "run": cmd_run, "sample": cmd_sample, "report": cmd_report}[a.cmd](a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
