"""Tests for skills/ai-slop-design/scripts/designscan.py. Run: python -m unittest discover -s tests"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCAN = os.path.join(ROOT, "skills", "ai-slop-design", "scripts", "designscan.py")
FIX = os.path.join(ROOT, "tests", "fixtures", "design")


def run(*args, env=None, cwd=None):
    # designed tiers, no learned model; calibration and learning are tested on their own
    base = dict(os.environ, SUPAH_DESIGN_NO_CALIBRATION="1", SUPAH_DESIGN_NO_LEARN="1")
    base.pop("SUPAH_DESIGN_CALIBRATION", None)
    base.update(env or {})
    return subprocess.run([sys.executable, SCAN, *args], capture_output=True, text=True, encoding="utf-8",
                          env=base, cwd=cwd, timeout=60)


def scan(path, *extra, env=None):
    out = run("--json", *extra, path, env=env)
    return json.loads(out.stdout)[0], out.returncode


def write(d, name, text):
    path = os.path.join(d, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


def doc(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def rules(result, tiers="SM"):
    return {h["rule"] for h in result["hits"] if h["tier"] in tiers}


class Basics(unittest.TestCase):
    def test_gradient_text_is_an_open_hit(self):
        with tempfile.TemporaryDirectory() as d:
            path = write(d, "Hero.tsx", '<h1 className="bg-gradient-to-r from-pink-500 to-orange-400 '
                                        'bg-clip-text text-transparent">Hello</h1>\n')
            r, code = scan(path)
        self.assertEqual(code, 1)
        hit = [h for h in r["hits"] if h["rule"] == "gradient-text"][0]
        self.assertEqual((hit["line"], hit["category"], hit["tier"]), (1, "surface", "M"))
        self.assertIn("bg-clip-text", hit["context"])

    def test_keep_file_resolves_a_hit(self):
        with tempfile.TemporaryDirectory() as d:
            path = write(d, "a.css", ".title { -webkit-background-clip: text; }\n")
            keep = write(d, "keep.tsv", "gradient-text\t-webkit-background-clip: text\tbrand\n")
            r, code = scan(path, "--keep", keep)
        self.assertEqual((code, r["hits"][0]["kept"]), (0, "brand"))

    def test_a_latin_1_file_is_decoded_and_says_so(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "menu.html")
            with open(path, "wb") as f:
                f.write("<p>Café · Wine · Bar</p>\n".encode("latin-1"))
            r, _ = scan(path)
            plain = run(path).stdout
        self.assertEqual([(h["rule"], h["match"]) for h in r["hits"]], [("middot-meta", "Café · Wine · Bar")])
        self.assertEqual(r["read_as"], "cp1252")
        self.assertIn("%s: not UTF-8, read as cp1252" % path, plain)

    def test_a_missing_path_or_a_directory_is_one_line_and_the_rest_is_scanned(self):
        with tempfile.TemporaryDirectory() as d:
            good = write(d, "page.html", '<h1 class="bg-clip-text text-transparent">Hi</h1>\n')
            latin = os.path.join(d, "menu.html")
            with open(latin, "wb") as f:
                f.write("<p>Café · Wine · Bar</p>\n".encode("latin-1"))
            missing, folder = os.path.join(d, "gone.html"), os.path.join(d, "sub")
            os.makedirs(folder)
            out = run("--json", missing, folder, latin, good)
            alone = scan(good)[0]
        self.assertEqual(out.returncode, 2)
        self.assertNotIn("Traceback", out.stderr)
        lines = out.stderr.strip().splitlines()
        self.assertEqual(len(lines), 2, out.stderr)  # a file that is not UTF-8 is read as cp1252, not an error
        self.assertIn(missing, lines[0])
        self.assertIn(folder, lines[1])
        results = json.loads(out.stdout)
        self.assertEqual([r["file"] for r in results], [latin, good])
        self.assertEqual(results[0]["read_as"], "cp1252")
        self.assertEqual(results[1]["hits"], alone["hits"])  # the readable file's hits are unchanged

    def test_a_missing_keep_file_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as d:
            out = run("--keep", os.path.join(d, "no-such-keep.tsv"), write(d, "a.html", "<p>x</p>\n"))
        self.assertEqual(out.returncode, 2)
        self.assertNotIn("Traceback", out.stderr)
        self.assertIn("no-such-keep.tsv", out.stderr)

    def test_non_frontend_file_is_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            r, code = scan(write(d, "notes.py", "x = 'bg-clip-text text-transparent'\n"))
        self.assertEqual((code, r["skipped"]), (0, "not a frontend source file"))


def found(name, category):
    r, _ = scan(os.path.join(FIX, name))
    return {h["rule"] for h in r["hits"] if h["category"] == category}


class Catalogue(unittest.TestCase):
    def test_colour(self):
        self.assertEqual(found("slop.tsx", "colour"), {"purple-gradient", "stock-swatch", "low-contrast"})
        self.assertEqual(found("slop.css", "colour"), {"purple-gradient", "cream-clay", "pure-black-white",
                                                       "near-black", "low-contrast"})
        self.assertEqual(found("slop.vue", "colour"), {"purple-gradient"})

    def test_contrast_threshold_depends_on_text_size(self):
        with tempfile.TemporaryDirectory() as d:
            r, _ = scan(write(d, "a.tsx", '<h2 className="text-3xl font-bold text-gray-500 bg-slate-900">Big</h2>\n'
                                          '<p className="text-white bg-slate-900">Fine</p>\n'
                                          '<p className="text-white/40 bg-slate-900">Faded</p>\n'))
        self.assertEqual([(h["line"], h["rule"]) for h in r["hits"]], [(3, "low-contrast")])
        self.assertIn(":1", r["hits"][0]["match"])

    def test_type(self):
        self.assertEqual(found("slop.tsx", "type"), {"eyebrow", "accent-word-heading", "tracked-caps", "mono-label"})
        self.assertEqual(found("slop.html", "type"), {"reflex-font"})

    def test_surface(self):
        self.assertEqual(found("slop.tsx", "surface"), {"gradient-text", "glass-card", "coloured-glow", "accent-stripe",
                                                        "shadcn-card"})
        self.assertEqual(found("slop.css", "surface"), {"glass-card", "coloured-glow", "accent-stripe"})
        self.assertEqual(found("slop.html", "surface"), {"uniform-radius", "soft-shadow"})

    def test_layout(self):
        self.assertEqual(found("slop.tsx", "layout"), {"icon-card-grid", "numbered-markers", "stat-banner", "vh-hero",
                                                       "faux-chrome"})
        self.assertEqual(found("slop.html", "layout"), {"faux-chrome"})
        self.assertEqual(found("slop.css", "layout"), {"vh-hero"})

    def test_glyph(self):
        self.assertEqual(found("slop.tsx", "glyph"), {"emoji-icon", "middot-meta", "glued-arrow", "word-dash-label",
                                                      "pulsing-dot"})
        self.assertEqual(found("slop.html", "glyph"), {"emoji-icon"})
        self.assertEqual(found("slop.vue", "glyph"), {"emoji-icon", "glued-arrow"})

    def test_motion(self):
        self.assertEqual(found("slop.tsx", "motion"), {"transition-all", "reveal-every-section", "hover-scale",
                                                       "no-reduced-motion"})
        self.assertEqual(found("slop.html", "motion"), {"transition-all"})
        self.assertEqual(found("slop.css", "motion"), {"bounce-easing", "no-reduced-motion"})
        self.assertEqual(found("slop.vue", "motion"), {"transition-all"})

    def test_placeholder(self):
        self.assertEqual(found("slop.tsx", "placeholder"), {"placeholder-name", "placeholder-phone", "dead-link"})
        self.assertEqual(found("slop.html", "placeholder"), {"placeholder-name"})
        self.assertEqual(found("slop.vue", "placeholder"), {"dead-link"})

    def test_responsive(self):
        self.assertEqual(found("slop.tsx", "responsive"), {"fixed-width", "unprefixed-grid", "hover-only",
                                                           "tiny-text", "viewport-width"})
        self.assertEqual(found("slop.css", "responsive"), {"fixed-width", "tiny-text"})
        self.assertEqual(found("slop.html", "responsive"), {"missing-viewport"})

    def test_capped_or_responsive_widths_are_fine(self):
        with tempfile.TemporaryDirectory() as d:
            r, _ = scan(write(d, "a.tsx", '<div className="w-[1200px] max-w-full">A</div>\n'
                                          '<div className="grid grid-cols-1 md:grid-cols-3">B</div>\n'
                                          '<span className="opacity-0 group-hover:opacity-100 group-focus-within:opacity-100">C</span>\n'))
        self.assertEqual(r["hits"], [])

    def test_duplication_counts_across_the_files_of_one_run(self):
        a, b, css = (os.path.join(FIX, n) for n in ("dup-a.tsx", "dup-b.tsx", "dup.css"))
        alone, _ = scan(a)
        self.assertEqual({h["category"] for h in alone["hits"]} & {"duplication"}, set())
        results = json.loads(run("--json", a, b, css).stdout)
        got = {(os.path.basename(r["file"]), h["rule"], h["line"]) for r in results for h in r["hits"]
               if h["category"] == "duplication"}
        self.assertEqual(got, {("dup-a.tsx", "repeated-class-string", 2), ("dup-b.tsx", "repeated-class-string", 2),
                               ("dup.css", "duplicate-css-block", 1), ("dup.css", "untokened-colour", 1)})

    def test_package_scope_is_not_a_placeholder(self):
        with tempfile.TemporaryDirectory() as d:
            r, _ = scan(write(d, "a.tsx", 'import { Button } from "@acme/ui";\n'))
        self.assertEqual(r["hits"], [])

    def test_grey_shadow_is_not_a_glow(self):
        with tempfile.TemporaryDirectory() as d:
            r, _ = scan(write(d, "a.css", ".a { box-shadow: 0 0 12px rgba(0, 0, 0, 0.3); }\n"))
        self.assertEqual(r["hits"], [])

    def test_reflex_font_reads_only_the_primary_face(self):
        with tempfile.TemporaryDirectory() as d:
            r, _ = scan(write(d, "a.css", 'body { font-family: "Alegreya Sans", Roboto, sans-serif; }\n'
                                          'h1 { font-family: Fraunces, serif; }\n'))
        self.assertEqual([(h["line"], h["rule"]) for h in r["hits"]], [(2, "reflex-font")])


class DynamicText(unittest.TestCase):
    """Text whose values are expressions: an interpolation is part of the text node that holds it."""

    TEXT_RULES = ("middot-meta", "glued-arrow", "word-dash-label", "emoji-icon")

    def fixture(self, name):
        r, _ = scan(os.path.join(FIX, "dynamic", name))
        return [(h["line"], h["rule"], h["match"]) for h in r["hits"] if h["rule"] in self.TEXT_RULES]

    def matches(self, name, text):
        with tempfile.TemporaryDirectory() as d:
            r, _ = scan(write(d, name, text))
        return [(h["rule"], h["match"]) for h in r["hits"] if h["rule"] in self.TEXT_RULES]

    def test_react(self):
        self.assertEqual(self.fixture("order.tsx"), [
            (6, "middot-meta", "{item.name} · {item.size}"),
            (7, "middot-meta", "· {item.size}"),
            (8, "middot-meta", "{items.filter((i) => i.stock > 0).length} &middot; in stock"),
            (10, "glued-arrow", "{item.name} →"),
            (11, "word-dash-label", "STATUS — {item.size}"),
            (12, "emoji-icon", "🚀 {item.name}")])

    def test_vue(self):
        self.assertEqual(self.fixture("Order.vue"), [
            (7, "middot-meta", "{{ item.name }} · {{ item.size }}"),
            (8, "middot-meta", "· {{ item.size }}"),
            (9, "middot-meta", '{{ item.stock > 0 ? "yes" : "no" }} &#183; in stock'),
            (11, "glued-arrow", "{{ item.name }} →"),
            (12, "word-dash-label", "STATUS — {{ item.size }}"),
            (13, "emoji-icon", "🚀 {{ item.name }}")])

    def test_svelte(self):
        self.assertEqual(self.fixture("Order.svelte"), [
            (6, "middot-meta", "{item.name} · {item.size}"),
            (7, "middot-meta", "· {item.size}"),
            (8, "middot-meta", "{item.stock} &#xB7; in stock"),
            (10, "glued-arrow", "{item.name} →"),
            (11, "word-dash-label", "STATUS — {item.size}"),
            (12, "emoji-icon", "🚀 {item.name}")])

    def test_astro(self):
        self.assertEqual(self.fixture("order.astro"), [
            (6, "middot-meta", "{item.name} · {item.size}"),
            (7, "middot-meta", "· {item.size}"),
            (8, "middot-meta", "{i.name} &middot; in stock"),
            (10, "glued-arrow", "{item.name} →"),
            (11, "word-dash-label", "STATUS — {item.size}"),
            (12, "emoji-icon", "🚀 {item.name}")])

    def test_angular_template_file(self):
        self.assertEqual(self.fixture("order.component.html"), [
            (2, "middot-meta", "{{ item.name }} · {{ item.size }}"),
            (3, "middot-meta", "· {{ item.size }}"),
            (4, "middot-meta", "{{ item.stock }} &middot; in stock"),
            (6, "glued-arrow", "{{ item.name }} →"),
            (7, "word-dash-label", "STATUS — {{ item.size }}"),
            (8, "emoji-icon", "🚀 {{ item.name }}")])

    def test_angular_inline_template(self):
        self.assertEqual(self.fixture("order.component.ts"), [
            (6, "middot-meta", "{{ item().name }} · {{ item().size }}"),
            (7, "middot-meta", "· {{ item().size }}"),
            (8, "middot-meta", '{{ item().stock > 0 ? "yes" : "no" }} &middot; in stock'),
            (10, "glued-arrow", "{{ item().name }} →"),
            (11, "word-dash-label", "STATUS — {{ item().size }}"),
            (12, "emoji-icon", "🚀 {{ item().name }}")])

    def test_plain_html_and_its_title(self):
        self.assertEqual(self.fixture("order.html"), [
            (8, "middot-meta", "{{ item.name }} · {{ item.size }}"),
            (9, "middot-meta", "· {{ item.size }}"),
            (10, "middot-meta", "Red&nbsp;shirt &middot; {{ item.size }}"),
            (12, "glued-arrow", "{{ item.name }} &rarr;"),
            (13, "word-dash-label", "STATUS &mdash; {{ item.size }}"),
            (14, "emoji-icon", "&#128640; {{ item.name }}")])

    def test_titles_attributes_comments_and_code_give_no_hit(self):
        for name in ("clean.tsx", "clean.html"):
            r, code = scan(os.path.join(FIX, "dynamic", name))
            self.assertEqual((name, code, r["hits"]), (name, 0, []))

    def test_a_value_is_read_to_its_own_end(self):
        nested = """{a && <b>Don't</b>} · {b ? "}" : `${c}`}"""
        self.assertEqual(self.matches("a.tsx", "const A = () => <p>%s</p>;\n" % nested), [("middot-meta", nested)])
        self.assertEqual(self.matches("a.html", "<p>{{ a['}}'] }} · {{ b }}</p>\n"),
                         [("middot-meta", "{{ a['}}'] }} · {{ b }}")])

    def test_a_string_alone_in_an_interpolation_is_its_text(self):
        self.assertEqual(self.matches("a.tsx", 'const A = () => <p>{a}{" · "}{b} <i>{" "}→</i></p>;\n'),
                         [("middot-meta", '{a}{" · "}{b}')])

    def test_block_tags_and_comments_show_nothing(self):
        self.assertEqual(self.matches("a.svelte", "<p>{#if a} · {/if}</p><p>{#if a}· {a}{/if}</p>\n"),
                         [("middot-meta", "· {a}")])
        self.assertEqual(self.matches("a.html", "<p>@if (a > 0) { · } @else { {{ a }} · {{ b }} }</p>\n"
                                                "<p>Cart · <!-- -->2</p>\n<p>· · ·</p>\n"),
                         [("middot-meta", "· } @else { {{ a }} · {{ b }}"), ("middot-meta", "Cart · 2")])

    def test_markup_in_the_strings_of_a_script_is_read(self):
        self.assertEqual(self.matches("a.js", "el.innerHTML = '<a>Docs →</a>';\n"
                                              "const row = html`<ul>${xs.map((x) => html`<li>${x.a} · ${x.b}</li>`)}</ul>`;\n"),
                         [("glued-arrow", "Docs →"), ("middot-meta", "${x.a} · ${x.b}")])

    def test_a_colour_inside_a_value_is_not_prose(self):
        use = '<p>{pick("#3b7a57")} is the colour of #169 &amp; more</p>'
        with tempfile.TemporaryDirectory() as d:
            r, _ = scan(write(d, "a.tsx", "const A = () => <>%s</>;\n" % (use * 5)))
        self.assertEqual([h["match"].split()[0] for h in r["hits"] if h["rule"] == "untokened-colour"], ["#3b7a57"])

    def test_source_that_never_closes_ends_the_scan_without_a_crash(self):
        for name, text in (("a.tsx", "<p>{" * 3000), ("a.svelte", "{" * 20000), ("a.html", "<p>{{ " * 5000)):
            self.assertEqual(self.matches(name, text), [])

    def test_adjacent_comments_in_a_value_are_read_in_linear_time(self):
        # run() stops the scan after 60 seconds; each comment that could match in two ways doubled the time
        value = "{%sname}" % ("/**/" * 50)
        self.assertEqual(self.matches("a.tsx", "const A = () => <p>%s · {b}</p>;\n" % value),
                         [("middot-meta", (value + " · {b}")[:120])])
        self.assertEqual(self.matches("a.tsx", "const A = () => <p>{/x/.test(a) ? a : b}·</p>;\n"),
                         [("middot-meta", "{/x/.test(a) ? a : b}·")])
        self.assertEqual(self.matches("a.tsx", "const A = () => <p>{/* a */ /* b */ // c\n} · {/* d */}</p>;\n"), [])

    def test_a_keep_line_with_the_printed_match_resolves_the_hit(self):
        with tempfile.TemporaryDirectory() as d:
            path = write(d, "a.tsx", "export const A = ({ a }) => (\n  <option>\n    {a.code} &middot;{\" \"}\n"
                                     "    {a.name}\n  </option>\n);\n")
            hit = scan(path)[0]["hits"][0]
            keep = write(d, "keep.tsv", "middot-meta\t%s\tcontent\n" % hit["match"])
            r, _ = scan(path, "--keep", keep)
        self.assertEqual((hit["line"], hit["match"]), (3, '{a.code} &middot;{" "} {a.name}'))
        self.assertEqual([h["kept"] for h in r["hits"]], ["content"])


class LinearReading(unittest.TestCase):
    """Reading time grows with the length of a file, whatever is left open in it: slop-guard reads each file it saves."""

    LIMIT = 15  # seconds; every case takes about one, and a minute or more when each opener reads on to the end

    def assertLinear(self, name, unit, length, end=""):
        with tempfile.TemporaryDirectory() as d:
            path = write(d, name, unit * (length // len(unit)) + end)
            start = time.monotonic()
            try:
                scan(path)
            except subprocess.TimeoutExpired:
                self.fail("%s: %r is not read in 60 seconds" % (name, unit))
            self.assertLess(time.monotonic() - start, self.LIMIT, "%s: %r" % (name, unit))

    def test_a_comparison_that_looks_like_a_tag(self):
        for name in ("a.js", "a.tsx", "a.astro"):
            self.assertLinear(name, "for(let i=0;i <n;i++){g(x=>x+i)}\n", 100000)
            self.assertLinear(name, "for(let i=0;i <n;i++){g(i)}\n", 200000)

    def test_a_type_argument_that_never_closes(self):
        self.assertLinear("a.tsx", "<A<", 60000)

    def test_a_template_tag_that_never_closes(self):
        for name in ("a.html", "a.blade.php"):
            for unit in ("{% ", "{# "):
                self.assertLinear(name, unit, 200000)

    def test_an_interpolation_that_never_closes_or_closes_in_a_string(self):
        self.assertLinear("a.html", "<p {{ x ", 200000, ">")
        self.assertLinear("a.html", "{{ ' \" }} ' ", 200000)

    def test_a_comment_a_regex_or_a_string_that_never_closes(self):
        for unit in ("/* ", "= /[", '\\"'):
            self.assertLinear("a.ts", unit, 200000)

    def test_a_block_that_never_closes(self):
        self.assertLinear("a.html", "<style></b>", 300000)
        self.assertLinear("a.html", "<? ", 200000, ">")
        self.assertLinear("a.html", "@let ", 200000)

    def test_a_long_component_name(self):
        for name in ("a-" * 40 + "x", "a." * 40 + "x", "a:" * 40 + "x", "A" * 80 + "x", "x-" + "layout-" * 40 + "x"):
            for file, value in (("a.html", ":title='%s'"), ("a.blade.php", 'title="{{ $a }} · {{ $b }}"'), ("a.tsx", "title={a}")):
                self.assertLinear(file, "<%s %s />\n" % (name, value), 20000)

    def test_elements_and_loops_that_never_close(self):
        for unit in ("<div class='rounded border p-4'>{{ a }}", "<div>{{ a }}</b>", "<li>{{ a }}", "(<b></b>", "/* <b></b>",
                     "<b></b>'\\'", "<b>\"</b>\" "):
            self.assertLinear("a.html", unit, 200000)
        for unit in ("@foreach ($a as $b) <div class='card'>{{ $b }}", "@if ($a) <div> @else <div>", "@else </div>"):
            self.assertLinear("a.blade.php", unit, 200000)
        self.assertLinear("a.svelte", "{#each a as b}<div class='card'>{b}", 200000)
        # links in links and boxes in boxes that close: what each holds is read to a limit
        for name in ("a", "div"):
            self.assertLinear("a.html", "<%s class='rounded border p-4'>{{ a.b }}<input>" % name, 100000, "</%s>" % name * 3000)
        self.assertLinear("a.tsx", "const a = b.map((c) => (<Card>{c}</Card>\n", 200000)


class HitSpan(unittest.TestCase):
    """A hit over several lines carries the last one, so slop-guard knows every line it is on."""

    def test_a_hit_carries_its_last_line_when_it_is_not_its_first(self):
        for name, text, rule, expected in (
                ("a.blade.php", "<p>\n  {{ $a }}\n  · {{ $b }}\n</p>\n", "middot-meta", (2, 3)),
                ("a.tsx", "const A = () => <p>\n  {a}\n  {/* the size */}\n  {' · '}\n  {b}\n</p>;\n", "middot-meta", (2, 5)),
                ("a.tsx", "const A = () => <p className=\"\n  p-4\n  transition-all\n\">a</p>;\n", "transition-all", (1, 3)),
                ("a.html", "<p>{{ a }} · {{ b }}</p>\n", "middot-meta", (1, None))):
            with tempfile.TemporaryDirectory() as d:
                hits = [h for h in scan(write(d, name, text))[0]["hits"] if h["rule"] == rule]
            self.assertEqual([(h["line"], h.get("end_line")) for h in hits], [expected], name)


class Blade(unittest.TestCase):
    """Laravel's Blade templates: markup whose values, directives and comments are PHP."""

    def scan(self, text, name="card.blade.php"):
        with tempfile.TemporaryDirectory() as d:
            return scan(write(d, name, text))[0]["hits"]

    def matches(self, text, *names):
        return [(h["rule"], h["match"]) for h in self.scan(text) if h["rule"] in (names or DynamicText.TEXT_RULES)]

    def test_the_example_of_issue_95(self):
        r, _ = scan(os.path.join(FIX, "dynamic", "joined.blade.php"))
        self.assertEqual([(h["line"], h["rule"], h["match"]) for h in r["hits"]], [
            (1, "middot-meta", "Red shirt · Size M · 12 pieces"),
            (2, "middot-meta", "{{ $item->name }} · {{ $item->size }}"),
            (3, "middot-meta", "implode(' · ', array_filter([$item->name, $item->size]))")])

    def test_every_text_rule_reads_values_and_directives(self):
        r, _ = scan(os.path.join(FIX, "dynamic", "order.blade.php"))
        self.assertEqual([(h["line"], h["rule"], h["match"]) for h in r["hits"]], [
            (7, "middot-meta", "{{ $item->name }} · {!! $item->size !!}"),
            (8, "middot-meta", "· {{ $item->size }}"),
            (9, "middot-meta", "· {{ $item->stock }} left"),
            (10, "middot-meta", "{{ $item->stock }} &middot; @lang('in stock')"),
            (12, "middot-meta", "$other->name . ' · ' . $other->size"),
            (15, "glued-arrow", "{{ $item->name }} →"),
            (16, "word-dash-label", "STATUS — {{ $item->size }}"),
            (17, "emoji-icon", "🚀 {{ $item->name }}"),
            (20, "middot-meta", "collect([$item->name, $item->size])->filter()->join(' · ')")])

    def test_a_clean_template_gives_no_hit(self):
        r, code = scan(os.path.join(FIX, "dynamic", "clean.blade.php"))
        self.assertEqual((code, r["skipped"], r["hits"]), (0, None, []))

    def test_a_middot_next_to_a_directive(self):
        for text, match in (("@if ($x) · {{ $y }} @endif", "· {{ $y }}"),
                            ("{{ $a }} @if ($b) · @endif {{ $c }}", "{{ $a }} @if ($b) · @endif {{ $c }}"),
                            ("@role('admin') · {{ $y }} @endrole", "· {{ $y }}"),
                            ("@auth {{ $y }} · @endauth", "{{ $y }} ·"),
                            ("@money($a->total) · @{{ size }}", "@money($a->total) · @{{ size }}"),
                            ("<?php if ($a > 1): ?> · <?= $a->b ?><?php endif ?>", "· <?= $a->b ?>")):
            self.assertEqual(self.matches("<p>%s</p>\n" % text), [("middot-meta", match)])

    def test_the_document_title_and_comments_give_no_hit(self):
        for text in ("@section('title', 'Red · Blue')", "@section('title', $a . ' · ' . $b)",
                     '@section("title", implode(" · ", $facts))', "@section('title') {{ $a }} · {{ $b }} @endsection",
                     "<title>{{ $a->name }} · {{ config('app.name') }}</title>", "<title>{{ $a . ' · ' . $b }}</title>",
                     "{{-- {{ $a }} · {{ $b }} --}}", "<p>{{-- · --}}{{ $b }}</p>"):
            self.assertEqual(self.matches(text + "\n"), [])
        self.assertEqual(self.matches("@section('title') Red @endsection\n@section('body') {{ $a }} · {{ $b }} @endsection\n"),
                         [("middot-meta", "{{ $a }} · {{ $b }}")])

    def test_php_operators_and_brackets_do_not_break_a_text_node(self):
        for value in ("{{ $a->b > 2 ? $a::C : '<b>' }}", "{!! $a->map(fn ($x) => $x->y <=> 1) !!}",
                      "@json(['a' => $b->c, 'd' => ')'])", "{{ $a ? \"it's\" : 'x' }}", "{{ $a?->b['c'] < 3 }}"):
            text = "%s · {{ $z->size }}" % value
            self.assertEqual(self.matches("<p title=\"%s\" @if ($a->b > 1) hidden @endif>%s</p>\n" % (value, text)),
                             [("middot-meta", text)])

    def test_the_rules_on_classes_read_the_attribute_and_the_directive(self):
        for text, match in (
                ('<div class="p-4 transition-all">', "transition-all"),
                ('<div class="{{ $a["b"] }} transition-all">', "transition-all"),
                ("<div class=\"{{ $a ? 'transition-all' : 'p-4' }}\">", "transition-all"),
                ("<div @class(['p-4', 'hover:transition-all'])>", "hover:transition-all"),
                ("<div @class([\n  'p-4' => $a->b > 1,\n  \"transition-all\" => in_array($x, ['a', 'b']),\n])>", "transition-all"),
                ("<div @class([$a ? 'transition-all' : 'p-4'])>", "transition-all")):
            self.assertEqual(self.matches(text + "</div>\n", "transition-all"), [("transition-all", match)])
        self.assertEqual(self.matches("<div x-bind:class=\"{ 'p-1 bg-white p-2': open, 'p-1 text-white p-2': ! open }\"></div>\n", "low-contrast"), [])
        for text in ("<div @class(['p-4' => $a === 'transition-all'])></div>",
                     '{{-- <div class="transition-all"> --}}', "<p>@@class(['transition-all'])</p>"):
            self.assertEqual(self.matches(text + "\n", "transition-all"), [])
        [hit] = [h for h in self.scan("<div @class([\n  'p-4',\n  'transition-all' => $a,\n])></div>\n") if h["tier"] == "M"]
        self.assertEqual((hit["line"], hit["context"]), (3, "'transition-all' => $a,"))

    def test_rules_on_an_opening_tag_read_past_php_arrows(self):
        tag = '<section id="{{ $a->b }}" class="min-h-screen">'
        self.assertEqual(self.matches(tag + "</section>\n", "vh-hero"), [("vh-hero", "min-h-screen")])
        heading = '<h1 id="{{ $a->b }}">Plans for <em class="{{ $a->c }}">{{ $b->name }}</em></h1>\n'
        self.assertEqual(self.matches(heading, "accent-word-heading"),
                         [("accent-word-heading", "Plans for {{ $b->name }}")])

    def test_a_head_that_includes_a_partial_is_not_missing_its_viewport(self):
        self.assertEqual(self.matches("<head>@include('partials.head')</head>\n", "missing-viewport"), [])
        self.assertEqual(len(self.matches("<head><title>{{ $a }}</title></head>\n", "missing-viewport")), 1)

    def test_strings_of_a_script_block_are_read_around_blade(self):
        self.assertEqual(self.matches("<script>\n@if ($a->b > 1)\nshow({{ $a->b }} + ' · ' + size);\n@endif\n</script>\n"),
                         [("middot-meta", "{{ $a->b }} + ' · ' + size")])

    def test_a_raw_element_is_compared_with_the_blade_components(self):
        path = os.path.join(FIX, "systems", "blade", "resources", "views", "form.blade.php")
        hits = [(h["line"], h["rule"], h["match"]) for h in scan(path)[0]["hits"] if h["category"] == "system"]
        self.assertEqual(hits, [
            (1, "bypass", "<input> → x-ui.input (resources/views/components/ui/input.blade.php): h-12 rounded-md"),
            (2, "role-drift", "x-ui.input radius rounded-full (system: rounded-md)")])

    def test_long_and_unclosed_templates_are_read_in_linear_time(self):
        # run() stops the scan after 60 seconds
        for text in ("{{-- " * 20000, "{{ " * 20000, "{!! " * 20000, "@if (" * 20000, "@if ('" * 20000, "@php " * 20000,
                     "@if (/* " * 20000, "<?php " * 20000, "@section('title') " * 5000, "@foo " * 20000,
                     "{{ $a }} · " * 5000, "@if ($a) · @endif " * 5000, "<p {{ $a->b }} " * 5000,
                     "@class(['a' => $b]) " * 5000, "{{-- a --}}" * 20000, "@php($a) " * 5000 + "@endphp"):
            self.scan(text)


class AttributeBag(unittest.TestCase):
    """The classes a Blade component gives its attribute bag, with merge() and class()."""

    def scan(self, text):
        with tempfile.TemporaryDirectory() as d:
            return scan(write(d, "card.blade.php", text))[0]["hits"]

    def hits(self, text, *names):
        return [(h["rule"], h["match"]) for h in self.scan(text) if h["rule"] in names]

    def test_the_templates_of_issue_106(self):
        for name in ("attribute", "directive", "merge", "class", "chained"):
            r, _ = scan(os.path.join(FIX, "bag", name + ".blade.php"))
            self.assertEqual([(h["line"], h["rule"], h["match"]) for h in r["hits"]],
                             [(1, "tracked-caps", "uppercase tracking-widest text-xs")], name)

    def test_a_clean_component_gives_no_hit(self):
        r, code = scan(os.path.join(FIX, "bag", "clean.blade.php"))
        self.assertEqual((code, r["skipped"], r["hits"]), (0, None, []))

    def test_each_way_to_give_classes_to_the_bag(self):
        for bag in ("{{ $attributes->class('p-4 transition-all') }}",
                    "{{ $attributes->class(['p-4', 'transition-all' => $a->b > 1 && in_array($x, ['a', 'b'])]) }}",
                    "{{ $attributes->merge(['type' => 'button', \"class\" => \"p-4 transition-all\"]) }}",
                    "{{ $attributes->merge(array('class' => 'p-4 ' . ($a ? 'transition-all' : 'p-2')), false) }}",
                    "{{ $attributes->merge(['class' => Arr::toCssClasses(['p-4', 'transition-all' => $a])]) }}",
                    "{{ $attributes->merge(['class' => cn('p-4', 'transition-all')]) }}",
                    "{!! $attributes->except(['a', ')'])->merge(['type' => 'button'])->class(['transition-all']) !!}",
                    "{{\n  $attributes\n    ->whereDoesntStartWith('wire:')\n    ->merge([\n      'class' => 'transition-all',\n    ])\n}}",
                    "{{ $trigger->attributes->class(['transition-all']) }}",
                    ":attributes=\"$attributes->class(['transition-all'])->merge(['a' => 1])\"",
                    "class=\"{{ $attributes->merge(['class' => 'transition-all'])->get('class') }}\""):
            self.assertEqual(self.hits("<x-card %s>a</x-card>\n" % bag, "transition-all"), [("transition-all", "transition-all")], bag)

    def test_a_condition_a_match_or_a_key_picks_the_classes(self):
        for bag in ("->merge($a ? ['class' => 'transition-all'] : ['class' => 'p-2'])",
                    "->merge(['type' => 'button'] + ['class' => 'transition-all'])",
                    "->merge(array_merge($rest, ['class' => 'transition-all']))",
                    "->merge(match ($v) { 'a' => ['class' => 'transition-all'], default => [] })",
                    "->merge(['a' => ['class' => 'transition-all'], 'b' => ['class' => 'p-2']][$v])",
                    "->class(match($v) { 'a', 'b' => 'transition-all', default => 'p-2' })",
                    "->class(['sm' => 'transition-all', 'lg' => 'p-2'][$size])",
                    "->class(['p-4', ['sm' => 'transition-all', 'lg' => 'p-2'][$size] => $a])",
                    "->class(['p-4', $size === 'sm' ? 'transition-all' : 'p-2'])"):
            self.assertEqual(self.hits("<p {{ $attributes%s }}>a</p>\n" % bag, "transition-all"),
                             [("transition-all", "transition-all")], bag)

    def test_what_picks_the_classes_is_not_a_class(self):
        for bag in ("->class(match('transition-all') { 'transition-all' => 'p-4', default => 'p-2' })",
                    "->class(match(true) { $a === 'transition-all', 'transition-all' => 'p-4' })",
                    "->class(['transition-all' => 'p-4', 'lg' => 'p-2'][$size])", "->class([$sizes['transition-all'], 'p-4'])",
                    "->class(['p-4', $size === 'transition-all' ? 'p-4' : 'p-2'])",
                    "->merge(['class' => ['transition-all' => 'p-4'][$size]])",
                    "->merge(['transition-all' => ['class' => 'p-4']][$size])"):
            self.assertEqual(self.hits("<p {{ $attributes%s }}>a</p>\n" % bag, "transition-all"), [], bag)

    def test_what_is_not_a_class_of_the_bag(self):
        for bag in ("{{ $attributes->merge(['data-a' => 'transition-all', 'type' => 'button']) }}",
                    "{{ $attributes->class(['p-4' => $a === 'transition-all']) }}",
                    "{{ $attributes->except('transition-all') }}", "{{ $attributes->get('class', 'transition-all') }}",
                    "{{ $items->merge(['class' => 'transition-all']) }}",
                    "@{{ $attributes->merge(['class' => 'transition-all']) }}",
                    "@php /* $attributes->class(['transition-all']) */ $a = '$attributes->class([\"transition-all\"])'; @endphp"):
            self.assertEqual(self.hits("<p %s>a</p>\n" % bag, "transition-all"), [], bag)

    def test_a_class_string_of_the_bag_is_read_once(self):
        classes = "flex h-10 items-center rounded-md px-4 text-sm"
        for bag in ("{{ $attributes->class(['%s'])->merge(['type' => 'button']) }}", "{{ $attributes->merge(['type' => 'button'])->class(['%s']) }}",
                    "{{ $attributes->merge(['class' => cn('%s')]) }}", "class=\"{{ $attributes->class(['%s'])->get('class') }}\""):
            self.assertEqual(self.hits(("<p %s>a</p>\n" % bag % classes) * 2, "repeated-class-string"), [], bag)
            self.assertEqual(len(self.hits(("<p %s>a</p>\n" % bag % classes) * 3, "repeated-class-string")), 1, bag)

    def test_the_contrast_of_an_element_is_read_across_its_class_strings(self):
        faint = [("low-contrast", "text-gray-300 on bg-white 1.5:1")]
        for tag, expected in (
                ("<p class=\"bg-white p-4\" {{ $attributes->class(['text-gray-300']) }}>", faint),
                ("<p {{ $attributes->merge(['class' => 'text-gray-300']) }} class=\"bg-white\">", faint),
                ("<p @class(['bg-white']) {{ $attributes->merge(['class' => 'text-gray-300']) }}>", faint),
                ("<p {{ $attributes->class(['bg-white', 'text-gray-300' => $muted]) }}>", faint),
                ("<p {{ $attributes->class(['bg-white text-gray-900', 'text-gray-300' => $muted]) }}>", faint),
                # the same strings, never on one element or never at one time
                ("<div class=\"bg-white\"><p {{ $attributes->class(['text-gray-300']) }}>", []),
                ("<p {{ $attributes->class(['bg-white' => $a, 'text-gray-300' => ! $a]) }}>", []),
                ("<p {{ $attributes->class(['bg-white text-gray-900', 'text-white' => $on, 'bg-gray-900' => $on]) }}>", []),
                ("<p class=\"text-white\" {{ $attributes->class([$on ? 'bg-gray-900' : 'bg-white text-gray-900']) }}>", []),
                ("<p {{ $attributes->merge(['class' => 'p-4 ' . ($on ? 'bg-gray-900 text-white' : 'bg-white text-gray-900')]) }}>", []),
                ("<p @if ($on) class=\"bg-white\" @else {{ $attributes->class(['text-gray-300']) }} @endif>", []),
                # large text needs 3:1
                ("<p class=\"bg-white text-3xl\" {{ $attributes->class(['text-gray-500']) }}>", []),
                ("<p class=\"bg-white text-3xl\" {{ $attributes->class(['text-gray-300']) }}>", faint)):
            self.assertEqual(self.hits(tag + "a</p>\n", "low-contrast"), expected, tag)

    def test_a_colour_is_paired_only_with_one_that_surely_applies(self):
        r, _ = scan(os.path.join(FIX, "bag", "contrast.blade.php"))
        self.assertEqual([(h["line"], h["match"]) for h in r["hits"] if h["rule"] == "low-contrast"],
                         [(n, "text-gray-300 on bg-white 1.5:1") for n in (2, 3, 4, 5, 7, 8, 9)])

    def test_the_type_of_an_input_is_not_its_data_type(self):
        for name in ("a.html", "a.tsx", "a.vue"):
            with tempfile.TemporaryDirectory() as d:
                path = write(d, name, "<input data-type=\"color\" class=\"bg-white text-gray-300\" />\n"
                                      "<input data-type=\"text\" type=\"color\" class=\"bg-white text-gray-300\" />\n")
                hits = [h["line"] for h in scan(path)[0]["hits"] if h["rule"] == "low-contrast"]
            self.assertEqual(hits, [1], name)

    def test_the_colour_of_a_checkbox_is_not_text(self):
        for kind, expected in (("checkbox", []), ("radio", []), ("text", [("low-contrast", "text-gray-300 on bg-white 1.5:1")])):
            for tag in ("<input type=\"%s\" {{ $attributes->merge(['class' => 'bg-white text-gray-300']) }}>",
                        "<input {{ $attributes->merge(['type' => '%s', 'class' => 'bg-white text-gray-300']) }}>",
                        "<input type=\"%s\" class=\"bg-white text-gray-300\">"):
                self.assertEqual(self.hits(tag % kind + "\n", "low-contrast"), expected, tag % kind)

    def test_a_hit_across_class_strings_carries_the_lines_of_both(self):
        text = "<p\n  class=\"bg-white\"\n  id=\"a\"\n  {{ $attributes->class(['text-gray-300']) }}\n>a</p>\n"
        [hit] = [h for h in self.scan(text) if h["rule"] == "low-contrast"]
        self.assertEqual((hit["line"], hit["end_line"]), (2, 4))

    def test_an_element_is_compared_with_the_system_with_all_its_classes(self):
        path = os.path.join(FIX, "systems", "blade", "resources", "views", "bag.blade.php")
        hits = [(h["line"], h["rule"], h["match"]) for h in scan(path)[0]["hits"] if h["category"] == "system"]
        self.assertEqual(hits, [
            (1, "bypass", "<input> → x-ui.input (resources/views/components/ui/input.blade.php): h-12 rounded-full"),
            (2, "role-drift", "x-ui.input radius rounded-full (system: rounded-md)"),
            (3, "role-drift", "x-ui.input radius rounded-none (system: rounded-md)"),
            # a link with a background only while it is the current page is not a button (line 6)
            (7, "bypass", "<a> → x-ui.button (resources/views/components/ui/button.blade.php): py-2 rounded-md"),
            # an @if around another attribute changes nothing; a background always under a condition is a known miss (line 9)
            (8, "bypass", "<a> → x-ui.button (resources/views/components/ui/button.blade.php): py-2 rounded-full"),
            (10, "bypass", "<input> → x-ui.input (resources/views/components/ui/input.blade.php): h-12")])

    def test_a_comparison_in_an_attribute_hides_the_tag_and_not_its_classes(self):
        tag = "<p x-show=\"a > 1\" :class=\"b ? 'p-4' : 'transition-all'\" {{ $attributes->class(['bg-white text-gray-300']) }}>a</p>\n"
        self.assertEqual(self.hits(tag, "transition-all", "low-contrast"),
                         [("transition-all", "transition-all"), ("low-contrast", "text-gray-300 on bg-white 1.5:1")])

    def test_long_and_unclosed_bags_are_read_in_linear_time(self):
        # run() stops the scan after 60 seconds
        call, tag = "$attributes->class(['bg-white' => $a, 'text-gray-300'])", "<p {{ $attributes->merge(['class' => 'bg-white']) }} "
        for text in ("{{ " + "$attributes->merge(" * 20000 + " }}", "{{ $attributes->merge( }} " * 10000, "{{ $attributes->class([' }} " * 10000,
                     "{{ " + "$attributes->merge(" * 5000 + ")" * 5000 + " }}", "{{ $attributes" + "->class(['p-4'])" * 10000 + " }}",
                     "<p {{ %s }}>a</p>" % call * 3000, tag * 5000, tag * 5000 + ">", "<p " + "{{ %s }} " % call * 5000 + ">",
                     "<p {{ $attributes->class([" + "'bg-white' => $a, 'text-gray-300' => $b, " * 5000 + "]) }}>",
                     ":attributes=\"$attributes->class(" * 10000, "<p @if ($a) class=\"a\" @else " * 5000 + ">",
                     "{{ $attributes->class(" + "[" * 20000 + "]" * 20000 + ") }}", "{{ $attributes->class(" + "['a', " * 20000 + ") }}",
                     "<p " + "@if ($a) class=\"bg-white {{ $b }}\" @endif {{ %s }} " % call * 3000 + ">",
                     "<p class=\"" + "@if ($a) bg-white @endif {{ $a ? 'bg-white' : '' }} " * 5000 + "\" {{ %s }}>" % call):
            self.scan(text)


class Php(unittest.TestCase):
    """middot-meta on the strings of PHP classes, and PHP templates read as markup."""

    LARAVEL = os.path.join(FIX, "platforms", "laravel")

    def hits(self, *parts, env=None):
        result, code = scan(os.path.join(self.LARAVEL, *parts), env=env)
        self.assertIsNone(result["skipped"])
        return [(h["line"], h["rule"], h["match"]) for h in result["hits"]]

    def matches(self, code, name="a.php"):
        with tempfile.TemporaryDirectory() as d:
            return [h["match"] for h in scan(write(d, name, code))[0]["hits"] if h["rule"] == "middot-meta"]

    def test_the_class_example_of_issue_95(self):
        self.assertEqual(self.hits("app", "Support", "Facts.php"), [(9, "middot-meta", 'implode(" · ", [$a, $b])')])

    def test_the_title_of_a_livewire_page_gives_no_hit(self):
        page = "<?php\nreturn view('a')\n  ->layout('b', ['c' => $c])\n  ->title($a . ' · ' . __('Files'));\n"
        self.assertEqual(self.matches(page), [])
        self.assertEqual(self.matches("<?php\nreturn $this->view('a')->title($a . ' · ' . $b);\n"), [])
        self.assertEqual(self.matches("<?php\nNotification::make()->title($a . ' · ' . $b)->send();\n"), ["$a . ' · ' . $b"])

    def test_text_built_for_a_terminal_gives_no_hit(self):
        for head in ("use Illuminate\\Console\\Command;\nclass A extends Command", "use Symfony\\Component\\Console\\Helper\\Table;\nclass A",
                     "use Symfony\\Component\\Console\\Formatter\\OutputFormatter;\nclass A implements Formatter"):
            code = "<?php\n" + head + " { function a() { $line = $a . ' · ' . $b; return implode(' · ', $c); } }\n"
            self.assertEqual(self.matches(code), [], head)
        for text in ("'- **Level:** ' . $a . ' · ' . $b", "' · debt: `' . $a . '`'", '"## $a · $b"'):
            self.assertEqual(self.matches("<?php\n$x[] = %s;\n" % text), [], text)
        page = "<?php\nuse Symfony\\Component\\Console\\Output\\BufferedOutput;\nclass A extends Page { function a() { return $a . ' · ' . $b; } }\n"
        self.assertEqual(self.matches(page), ["$a . ' · ' . $b"])

    def test_every_built_form_in_and_out_of_a_ui_folder(self):
        self.assertEqual(self.hits("app", "Enums", "Size.php"), [
            (15, "middot-meta", "$this->name . ' · ' . $stock . ' pieces'"),
            (16, "middot-meta", "'%s · %d piece'"),
            (22, "middot-meta", "$this->name . ($stock ? ' · ' : '') . $stock"),
            (24, "middot-meta", "'%s · %s'")])
        self.assertEqual(self.hits("app", "Models", "Order.php"), [
            (11, "middot-meta", '"{$this->name} · {$this->details["colour"]} · $size"'),
            (18, "middot-meta", "{$this->name} · $this->size"),
            (25, "middot-meta", "{$this->name} · {$this->size}")])
        self.assertEqual(self.hits("app", "Filament", "Resources", "OrderResource.php"), [
            (14, "middot-meta", "$record->size.' · '.$record->stock"),
            (20, "middot-meta", '"Order {$this->record->id} · {$this->record->name}"')])
        self.assertEqual(self.hits("app", "Livewire", "Cart.php"), [(14, "middot-meta", "{{ $count }} · {{ $total }}")])

    def test_each_way_to_put_a_value_in_a_string(self):
        for built in ('"$a · $b"', '"$a->name · {$b}"', '"$a[0] · $b[key]"', '"${a} · ${b}"', '"{$a["b"]} · {$c->d(")")}"',
                      '"{$a} \\u{b7} \\"$b\\""', "'<b>' . $a . ' · ' . $b . '</b>'", "$a . ' · ' . sprintf('%s', $b)",
                      "Str::of($a) . ' · '", "vsprintf('%1$s · %2$05.2f', $x)", "sprintf('%s'.' · '.'%s', $a, $b)"):
            expected = built if "vsprintf" not in built else "'%1$s · %2$05.2f'"
            expected = expected if "'.' · '.'" not in built else "'%s'.' · '.'%s'"
            self.assertEqual(self.matches("<?php\nreturn %s;\n" % built), [expected])
        for call in ("__(%s)", "trans(%s)", "esc_html__(%s, 'shop')"):
            code = "<?php\nreturn sprintf(%s, $a, $b);\n" % (call % "'%s · %s'")
            self.assertEqual(self.matches(code), ["'%s · %s'"], call)
        self.assertEqual(self.matches("<?php\nreturn __('%s · %s');\n"), [])
        self.assertEqual(self.matches('<?php\nreturn "{$x->implode(\' · \')} in stock";\n'), ["$x->implode(' · ')"])
        self.assertEqual(self.matches("{{ \"{$a} · {$b}\" }}\n", "a.blade.php"), ['"{$a} · {$b}"'])
        for text in ("'Red · Size M'", "explode(' · ', $a)", '"\\$a · \\$b"', "'$a · $b'", "sprintf($format, 'Red · Blue')"):
            self.assertEqual(self.matches("<?php\nreturn %s;\n" % text), [])

    def test_comments_exceptions_logs_and_console_output_give_no_hit(self):
        for parts in (("app", "Services", "Courier.php"), ("app", "Services", "CourierRefused.php"),
                      ("app", "Console", "Commands", "SyncOrders.php"), ("app", "Http", "Controllers", "OrderController.php")):
            self.assertEqual(self.hits(*parts), [])
        self.assertEqual(self.matches("<?php // {$a} · ?>\n<?php /* ?> <p>$a · $b</p> */ $c = '?>';\n// \"$a · $b\"\n"), [])
        self.assertEqual(self.matches("<?php\nclass Seed { function run() { $this->command->info(\"$a · $b\"); } }\n"), [])
        # the same names outside a command are the project's own
        self.assertEqual(self.matches("<?php\nclass Row { function a() { $this->line(\"$a · $b\"); } }\n"), ['"$a · $b"'])

    def test_tests_and_migrations_give_no_hit(self):
        for parts in (("tests", "Feature", "OrderTest.php"),
                      ("database", "migrations", "2026_01_01_000000_create_orders_table.php")):
            result, code = scan(os.path.join(self.LARAVEL, *parts))
            self.assertEqual((code, result["skipped"], result["hits"]), (0, "a PHP test or migration", []))
        with tempfile.TemporaryDirectory() as d:  # the folders above the project do not count, and pages of tests do
            for folder, skipped in (("tests/shop/app", None), ("tests/shop/tests", "a PHP test or migration"),
                                    ("tests/shop/app/Filament/Resources/Tests", None)):
                os.makedirs(os.path.join(d, folder), exist_ok=True)
                write(os.path.join(d, "tests", "shop"), "composer.json", "{}")
                path = write(os.path.join(d, folder), "Row.php", '<?php return "$a · $b";\n')
                self.assertEqual(scan(path)[0]["skipped"], skipped, folder)

    def test_a_template_with_markup_outside_its_php_tags_is_read_as_markup(self):
        self.assertEqual(self.hits("public", "receipt.php"), [
            (13, "transition-all", "transition-all"),
            (13, "middot-meta", "<?= $order->name ?> · <?= $order->size ?>"),
            (14, "middot-meta", "<?php echo $order->name; ?> · <?php echo $order->size; ?>"),
            (16, "middot-meta", "implode(' · ', $facts)")])

    def test_only_the_strings_a_reader_sees_are_read_in_code(self):
        code = """<?php
return ['class' => 'transition-all', 'color' => '#000', 'name' => 'John Doe', 'href' => 'href="#"',
    'html' => '<a class="transition-all" href="#">Open →</a>'];
"""
        with tempfile.TemporaryDirectory() as d:
            hits = scan(write(d, "config.php", code))[0]["hits"]
        self.assertEqual([(h["line"], h["rule"], h["match"]) for h in hits], [(3, "glued-arrow", "Open →")])

    def test_the_hits_are_the_same_without_a_php_binary(self):
        with tempfile.TemporaryDirectory() as d:
            fake = write(d, "php.bat" if os.name == "nt" else "php", "exit 1\n")
            os.chmod(fake, 0o755)
            for parts in (("app", "Models", "Order.php"), ("public", "receipt.php")):
                results = [self.hits(*parts, env=env) for env in (None, {"PATH": ""}, {"PATH": d})]
                self.assertTrue(results[0])
                self.assertEqual(results[1:], results[:1] * 2)

    def test_long_and_unclosed_code_is_read_in_linear_time(self):
        # run() stops the scan after 60 seconds
        for text in ('"{$a[' * 20000, '"$a · ' * 20001, "<<<A\n{$a[" * 20000 + "\nA", "<<<A\n" * 20000, "/* · " * 20000,
                     "<<<A\n{$a" * 9000 + "\nA" + " x'y' " * 9000 + "}" * 9000,
                     "' · " * 20001, "'<b>$a</b>' . " * 20000, "<<<A\n<b>\nA;\n" * 10000, "?> · <?php " * 20000,
                     "$a . ' · ' . " * 9000, "'<b>{{ ' . " * 9000, "sprintf('%s · ', " * 9000, "?><head><? " * 5000,
                     "$this->info(" * 9000 + "' · ' . $a"):
            self.matches("<?php class A extends Command {" + text)


class BuiltText(unittest.TestCase):
    """middot-meta on strings that code builds: join and implode, template literals and concatenations."""

    def hits(self, path):
        return [(h["line"], h["match"]) for h in scan(path)[0]["hits"] if h["rule"] == "middot-meta"]

    def fixture(self, name):
        return self.hits(os.path.join(FIX, "dynamic", name))

    def matches(self, name, text):
        with tempfile.TemporaryDirectory() as d:
            return [match for _, match in self.hits(write(d, name, text))]

    def test_the_html_example_of_issue_95(self):
        self.assertEqual(self.fixture("joined.html"), [
            (1, "Red shirt · Size M · 12 pieces"),
            (2, "{{ $item->name }} · {{ $item->size }}"),
            (3, "implode(' · ', array_filter([$item->name, $item->size]))")])

    def test_the_tsx_example_of_issue_95(self):
        self.assertEqual(self.fixture("joined.tsx"), [
            (1, "{i.name} · {i.size}"), (1, '[i.name, i.size].join(" · ")')])

    def test_every_join_and_implode_with_every_quote_and_spacing(self):
        calls = ("[a, b].join(%s)", "xs?.filter(Boolean).join(%s)", "join(xs, %s)", "implode(%s, [$a, $b])",
                 "implode([$a, $b], %s)", "Arr::join([$a, $b], %s)", "\\Illuminate\\Support\\Arr::join($x, %s, ' and ')",
                 "$xs->implode(%s)", "$order->items->implode('name', %s)", "collect([$a, $b])->filter()->join(%s)")
        for call in calls:
            for separator in ("' · '", '" · "', "'·'", '"·"', "' ·'", '"· "', "`&nbsp;·&nbsp;`", r"'\u00b7'"):
                built = call % separator
                self.assertEqual(self.matches("a.html", "<p>{{ %s }}</p>\n" % built), [built])

    def test_script_files(self):
        self.assertEqual(self.fixture("built.ts"), [
            (7, "`${item.name} · ${item.size}`"),
            (10, 'item.name + " · " + item.size'),
            (19, '[item.name, item.size] .filter((fact) => fact !== "") .join(" · ")')])
        self.assertEqual(self.fixture("built.js"), [
            (4, "`${item.name} · ${item.size}`"),
            (5, "\"Size \" + item.size + '·' + item.stock"),
            (7, 'meta += " · " + item.size')])

    def test_script_block_and_template_of_a_component(self):
        self.assertEqual(self.fixture("Built.vue"), [
            (5, "`${props.name} · ${props.size}`"), (6, 'props.name + " · " + props.size'),
            (11, '[name, size].join(" · ")'), (12, "`${name} · ${size}`")])
        self.assertEqual(self.fixture("Built.svelte"), [
            (3, "`${name} · ${size}`"), (4, 'name + " · " + size'), (8, '[name, size].join(" · ")')])
        self.assertEqual(self.matches("a.astro", "---\nconst facts = [a, b].join(' · ');\n---\n<p>{facts}</p>\n"),
                         ["[a, b].join(' · ')"])

    def test_text_for_developers_and_the_document_title_give_no_hit(self):
        r, code = scan(os.path.join(FIX, "dynamic", "clean-built.ts"))
        self.assertEqual((code, r["hits"]), (0, []))
        self.assertEqual(self.matches("a.tsx", "const A = () => <title>{`${a} · ${b}`}</title>;\n"), [])
        self.assertEqual(self.matches("a.html", "<title>{{ [a, b].join(' · ') }}</title>\n"), [])
        self.assertEqual(self.matches("a.js", "console.log('<b>Red · Size M</b>');\n"), [])

    def test_what_follows_text_for_developers_is_read(self):
        self.assertEqual(self.matches("a.js", "if (!a) throw new Error(a + ' · ' + b)\nshow(a + ' · ' + b)\n"
                                              "document.title = a\nshow(`${a} · ${b}`)\n"
                                              "dialog.info(a + ' · ' + c); setError(`${a} · ${c}`);\n"),
                         ["a + ' · ' + b", "`${a} · ${b}`", "a + ' · ' + c", "`${a} · ${c}`"])

    def test_a_nextjs_page_metadata_gives_no_hit_and_what_follows_is_read(self):
        title = "title: `${a} · ${b}`, description: [a, b].join(' · ')"
        for header in ("export const metadata = { %s }", "export const metadata: Metadata = { openGraph: { %s } };",
                       "export const metadata = createMetadata({ %s })",
                       "export function generateMetadata({ params }) { const { a, b } = params; return { %s }; }",
                       "export async function generateMetadata({ params }: Props): Promise<Metadata> {\n  return { %s }\n}",
                       "export const generateMetadata = async ({ params }: Props): Promise<Metadata> => ({ %s });"):
            page = header % title + "\n\nfunction Page() { return show(`${c} · ${d}`) }\n"
            self.assertEqual(self.matches("page.tsx", page), ["`${c} · ${d}`"], header)
        self.assertEqual(self.matches("a.tsx", "const metadata = { label: `${a} · ${b}` };\n"), ["`${a} · ${b}`"])

    def test_a_title_given_to_a_frameworks_head_gives_no_hit(self):
        title = "title: `${a} · ${b}`"
        for name, head in (("a.tsx", "createFileRoute('/a')({ head: () => ({ meta: [{ %s }] }), component: Page })"),
                           ("a.tsx", "createFileRoute('/a')({ head: ({ data }) => { return { meta: [{ %s }] } }, b })"),
                           ("a.tsx", "export const meta = ({ data }) => [{ %s }];"),
                           ("a.tsx", "export function meta({ data }: Args) { return [{ %s }] }"),
                           ("a.ts", "useHead({ %s });"), ("a.ts", "useSeoMeta({ %s })")):
            self.assertEqual(self.matches(name, head % title + "\nshow(`${c} · ${d}`)\n"), ["`${c} · ${d}`"], head)
        for text in ("table({ head: [`${a} · ${b}`] })", "x = { head: () => ({}), row: `${a} · ${b}` }",
                     "const meta = `${a} · ${b}`;"):
            self.assertEqual(self.matches("a.ts", text + "\n"), ["`${a} · ${b}`"], text)

    def test_text_for_a_terminal_and_markdown_give_no_hit(self):
        line = "const line = `${a} · ${b}`;\n"
        for head in ("#!/usr/bin/env node\n", "import { Command } from 'commander';\n", 'import chalk from "chalk";\n',
                     "import { Text } from 'ink';\n", "const pc = require('picocolors');\n", "import * as p from '@clack/prompts';\n"):
            self.assertEqual(self.matches("a.ts", head + line), [], head)
        self.assertEqual(self.matches("a.ts", "import { shrink } from './ink';\nimport { chalkboard } from 'boards';\n" + line),
                         ["`${a} · ${b}`"])
        for text in ("`**${a}** · ${b}`", "'- ' + a + ' · ' + b", "`## ${a} · ${b}`", "`run \\`${a}\\` · ${b}`"):
            self.assertEqual(self.matches("a.ts", "x = %s;\n" % text), [], text)
        for text in ("`${a} · ${b * 2}`", "`${a} - ${b} · ${c}`", "`#${a} · ${b}`", "`${[a, b].join(`-`)} · ${c}`"):
            self.assertEqual(self.matches("a.ts", "x = %s;\n" % text), [text], text)

    def test_the_title_of_a_head_component_is_the_documents(self):
        for name in ("Head", "Helmet", "Seo", "NextSeo", "SEO", "Layout", "BaseLayout", "BaseHead", "Meta", "MetaTags"):
            self.assertEqual(self.matches("a.tsx", "const A = () => <%s title={`${a} · ${b}`} />;\n" % name), [], name)
        for name in ("Heading", "TableHead", "Layout.Section", "Metadatum"):
            self.assertEqual(self.matches("a.tsx", "const A = () => <%s title={`${a} · ${b}`} />;\n" % name),
                             ["`${a} · ${b}`"], name)

    def test_attributes_are_read_under_one_rule_in_every_framework(self):
        # not read: the title of an element or a layout, aria-*, data-*, alt, key, a plain string and a log call
        self.assertEqual(self.fixture("bound.tsx"), [
            (3, "`${item.name} · ${item.size}`"), (4, 'item.name + " · " + item.size')])
        self.assertEqual(self.fixture("Bound.vue"), [
            (6, "`${item.name} · ${item.size}`"), (7, "[item.name, item.size].join(' · ')"),
            (8, "item.name + ' · ' + item.size")])
        self.assertEqual(self.fixture("bound.component.html"), [
            (1, "item.name + ' · ' + item.size"), (2, "{{ item.name }} · {{ item.size }}"),
            (3, "[item.name, item.size].join(' · ')"), (4, "item.name + ' · ' + item.size")])
        self.assertEqual(self.fixture("Bound.svelte"), [
            (5, "`${item.name} · ${item.size}`"), (6, "{item.name} · {item.size}"), (7, 'item.name + " · " + item.size')])
        self.assertEqual(self.fixture("bound.astro"), [
            (5, "`${item.name} · ${item.size}`"), (6, "`${item.name} · ${item.size}`"), (7, "item.name + ' · ' + item.size")])
        self.assertEqual(self.fixture("bound.blade.php"), [
            (1, "implode(' · ', $item->facts)"), (2, "{{ $item->name }} · {{ $item->size }}"),
            (3, "$item->name . ' · ' . $item->size"), (4, "$item->name . ' · ' . $item->size"),
            (5, "item.name + ' · ' + item.size")])
        lit = "const a = html`<ha-card .subtitle=${a + ' · ' + b}></ha-card><i title=\"${a} · ${b}\" .title=${a + ' · ' + b}></i>`;\n"
        self.assertEqual(self.matches("a.ts", lit), ["a + ' · ' + b"])

    def test_a_separator_under_a_condition_needs_values_around_it(self):
        self.assertEqual(self.fixture("conditional.tsx"), [
            (5, 'item.name + (item.size ? " · " : "") + item.size'),
            (6, '`${item.name}${item.size ? " · " : ""}${item.size}`'),
            (9, '{item.name}{item.size ? " · " : ""}{item.size}'), (10, '{i > 0 && " · "}{fact}')])
        self.assertEqual(self.fixture("conditional.blade.php"), [
            (2, "{{ $fact }}{{ $loop->last ? '' : ' · ' }}"), (4, "$name . ($size ? ' · ' : '') . $size"),
            (5, "<?= $name ?><?= $size ? ' · ' : '' ?><?= $size ?>")])
        self.assertEqual(self.fixture("Conditional.vue"), [(2, '{{ name }}{{ size ? " · " : "" }}{{ size }}')])
        for text in ("const SEPARATOR = ' · ';", "const s = wide ? ' · ' : ' ';", "f((wide ? ' · ' : ''));",
                     "x = `${wide ? ' · ' : ''}`;", "x = a + (wide ? ', ' : '') + b;", "x = a + (wide ?? ' · ');"):
            self.assertEqual(self.matches("a.js", text + "\n"), [], text)
        self.assertEqual(self.matches("a.js", "x = xs.join(wide ? ' · ' : ', ');\n"), ["xs.join(wide ? ' · ' : ', ')"])

    def test_an_attribute_counts_when_a_component_can_show_it(self):
        self.assertEqual(self.matches("a.tsx", "const A = () => <Card key={`${a}·${b}`} title={`${a} · ${b}`}>"
                                               "<img alt={a + ' · ' + b} title={a + ' · ' + b} /></Card>;\n"),
                         ["`${a} · ${b}`"])

    def test_one_separator_gives_one_hit(self):
        for text, expected in (
                ("el.innerHTML = '<p>Red · Size M</p>' + a;", ["Red · Size M"]),
                ("el.innerHTML = '<b>' + a + ' · ' + b + '</b>';", ["'<b>' + a + ' · ' + b + '</b>'"]),
                ("el.innerHTML = `<b>${a} · ${b}</b>`;", ["${a} · ${b}"]),
                ("x = `${a} · ` + b;", ["`${a} · ` + b"]),
                ("x = xs.join(' · ' + b);", ["' · ' + b"]),
                ("x = `${a}${b ? ` · ${b}` : ''}`;", ["` · ${b}`"]),
                ("x = `${[a, b].join(' · ')} in stock`;", ["[a, b].join(' · ')"]),
                ("x = 'Red · Size M';", [])):
            self.assertEqual(self.matches("a.js", text + "\n"), expected)
        self.assertEqual(self.matches("a.tsx", "const A = () => <p>{a}{' · '}{[b, c].join(' · ')}</p>;\n"),
                         ["{a}{' · '}{[b, c].join(' · ')}", "[b, c].join(' · ')"])

    def test_long_and_unclosed_code_is_read_in_linear_time(self):
        # run() stops the scan after 60 seconds
        for text in ("x = " + "a + ' · ' + " * 9000 + "b;", "x = " + "(" * 9000 + "' · ' + b",
                     "x = a" + ".join(' · ')" * 9000, "throw " * 9000 + "' · '", "`${" * 9000 + " · ",
                     "x = " + "log." * 9000 + "y(' · ' + b);", "document.title = a + ' · ' + b;" * 9000):
            self.matches("a.vue", "<script>%s</script>" % text)


class Clean(unittest.TestCase):
    def test_human_pages_have_no_hits(self):
        for name in ("human.html", "human.css", "human.tsx", "human.vue"):
            r, code = scan(os.path.join(FIX, name))
            self.assertEqual((name, code, r["hits"]), (name, 0, []))

    def test_chosen_uses_raise_no_open_hit(self):
        for name in ("chosen.tsx", "chosen.css"):
            r, code = scan(os.path.join(FIX, name))
            self.assertEqual((name, code, rules(r)), (name, 0, set()))

    def test_svelte_class_directives_are_read(self):
        self.assertEqual(found("slop.svelte", "colour"), {"purple-gradient"})

    def angular(self, name):
        return [(h["line"], h["rule"], h["match"]) for h in scan(os.path.join(FIX, "dynamic", name))[0]["hits"]]

    def test_angular_class_bindings_are_read_in_a_template_file(self):
        self.assertEqual(self.angular("classes.component.html"), [
            (1, "gradient-text", "bg-gradient-to-r from-pink-500 to-orange-400 bg-clip-text text-transparent"),
            (2, "viewport-width", "w-screen"),
            (3, "tiny-text", "text-[10px]"),
            (4, "transition-all", "transition-all"),
            (5, "accent-stripe", "border-l-4 border-red-500 rounded-lg"),
            (6, "coloured-glow", "shadow-[0_0_20px_#ff0055]"),
            (7, "purple-gradient", "from-purple-500 to-blue-500"),
            (9, "tiny-text", "text-[11px]")])

    def test_angular_class_bindings_are_read_in_an_inline_template(self):
        self.assertEqual(self.angular("classes.component.ts"), [
            (6, "gradient-text", "bg-gradient-to-r from-pink-500 bg-clip-text"),
            (7, "transition-all", "transition-all"),
            (8, "purple-gradient", "from-purple-500 to-blue-500")])

    def test_unclosed_angular_bindings_are_read_in_linear_time(self):
        with tempfile.TemporaryDirectory() as d:  # run() stops the scan after 60 seconds
            for text in ("<p [class.", "[class.a]=", '<p [class.a]="', "<p [class.a]='b' ", '[ngClass]="[', "[class.a]"):
                scan(write(d, "a.html", text * 9000))


class Regressions(unittest.TestCase):
    """Cases a review reproduced against the first version of the scanner."""

    def hits(self, name, text):
        with tempfile.TemporaryDirectory() as d:
            r, _ = scan(write(d, name, text))
        return [(h["rule"], h["match"]) for h in r["hits"]]

    def test_quoted_value_inside_a_plain_class_keeps_the_whole_string(self):
        got = self.hits("a.html", """<h1 class="bg-[url('/h.jpg')] bg-gradient-to-r from-purple-500 to-blue-500 bg-clip-text text-transparent">Hi</h1>\n""")
        self.assertEqual({r for r, _ in got}, {"purple-gradient", "gradient-text"})

    def test_two_matches_of_one_rule_on_one_line_are_both_reported(self):
        got = self.hits("a.html", "<li>🚀 Fast</li><li>🔥 Hot</li>\n")
        self.assertEqual([m for r, m in got if r == "emoji-icon"], ["🚀 Fast", "🔥 Hot"])

    def test_large_text_does_not_depend_on_class_order(self):
        self.assertEqual(self.hits("a.tsx", '<p className="font-bold text-xl text-gray-500 bg-gray-100">x</p>\n'), [])
        self.assertEqual([r for r, _ in self.hits("a.tsx", '<p className="text-gray-500 bg-gray-100">x</p>\n')],
                         ["low-contrast"])

    def test_contrast_reads_arbitrary_colour_values(self):
        r, _ = scan(os.path.join(FIX, "contrast.tsx"))
        # ratios worked out with the WCAG 2 formula, not with the scanner
        self.assertEqual([(h["line"], h["match"]) for h in r["hits"] if h["rule"] == "low-contrast"],
                         [(4, "text-[#d97757] on bg-[#f4f1ea] 2.8:1"), (6, "text-gray-400 on bg-[#ffffff] 2.5:1"),
                          (7, "text-[#ffffff]/40 on bg-[#111827] 3.8:1"),
                          (9, "text-[#ffffff66] on bg-[#111827] 3.8:1"), (11, "text-[#fff6] on bg-[#111827] 3.8:1")])

    def test_contrast_reads_the_alpha_of_a_hex_colour(self):
        # text alpha blends over the background; a translucent background hides what is behind it, so no verdict
        got = self.hits("a.css", ".a { color: #ffffff66; background: #111827; }\n"
                                 ".b { color: #1f2937; background: #11182780; }\n"
                                 ".c { color: rgba(255, 255, 255, 0.4); background: #111827; }\n")
        self.assertEqual([m for r, m in got if r == "low-contrast"],
                         [".a { #ffffff66 on #111827 3.8:1 }", ".c { rgba(255, 255, 255, 0.4) on #111827 3.8:1 }"])

    def test_chromatic_hex_is_not_black_or_white(self):
        self.assertEqual(self.hits("a.css", ".a { color: #000fff; border-color: #fff000; }\n"), [])

    def test_small_viewport_units_are_the_fix_not_the_reflex(self):
        self.assertEqual(self.hits("a.tsx", '<section className="hero min-h-[80svh] max-h-[52rem]">x</section>\n'), [])

    def test_hamburger_and_check_glyphs_are_not_emoji(self):
        self.assertEqual(self.hits("a.html", "<button>☰</button><li>✓ Included</li>\n"), [])

    def test_tailwind_config_font_family_is_read(self):
        got = self.hits("tailwind.config.ts", 'theme: { extend: { fontFamily: { sans: ["Inter", "sans-serif"] } } }\n')
        self.assertEqual([r for r, _ in got], ["reflex-font"])

    def test_group_hover_scale_counts_as_hover_scale(self):
        cards = "".join('<div className="group-hover:scale-105">%d</div>\n' % i for i in range(3))
        self.assertIn("hover-scale", {r for r, _ in self.hits("a.tsx", cards)})

    def test_contrast_ignores_rules_that_colour_icons_and_rules_not_text(self):
        got = self.hits("a.css", ".social-link-x { color: #fafafa; background: #3288d4; }\n"
                                 ".w-bt1:hover hr { color: #ce3939; background-color: #ce3939; }\n"
                                 ".nav svg { color: #fafafa; background: #ff6c36; }\n"
                                 ".btn { color: #fafafa; background: #ff6c36; }\n")
        self.assertEqual([r for r, _ in got], ["low-contrast"])

    def test_a_dash_after_a_capital_word_is_a_label_only_when_short_and_on_the_page(self):
        self.assertEqual([r for r, _ in self.hits("a.html", "<p>STATUS — shipped</p>\n")], ["word-dash-label"])
        self.assertEqual(self.hits("a.html", "<title>ALITA — your chief of staff</title>\n"), [])
        self.assertEqual(self.hits("a.html", "<p>MEXICO CITY — Mexico has accused three fashion brands of using patterns "
                                             "that belong to its indigenous peoples, its culture ministry said.</p>\n"), [])

    def test_arrows_drawing_a_flow_are_not_glued_to_a_label(self):
        self.assertEqual(self.hits("a.html", '<div class="flow-arrow">→ observation →</div>\n'), [])
        self.assertEqual([r for r, _ in self.hits("a.html", '<a href="/docs">Read the guide →</a>\n')], ["glued-arrow"])
        # what follows is what the arrow points at: a path through menus, a step of a drawing, a table of terms
        for name, text in (("a.html", "<li>Open Settings → <b>Connectors</b> → <b>Add</b>.</li>"),
                           ("a.html", "<p>Settings &rarr;&nbsp;<em>Users</em></p>"),
                           ("a.html", "<svg><text x='4'>key ↗</text></svg>"),
                           ("a.tsx", "const A = () => <div>send {n}B →{' '}<b>{ack}</b></div>;"),
                           ("a.tsx", "const A = () => <svg><text x={4}>{key} →</text></svg>;"),
                           ("a.blade.php", "<p>{{ $menu }} → <strong>{{ $item }}</strong></p>")):
            self.assertEqual(self.hits(name, text + "\n"), [], text)
        for name, text in (("a.tsx", "const A = () => <p><a>{name} →</a> <b>{size}</b></p>;"),
                           ("a.tsx", "const A = () => <a>{name} {'→'}</a>;"),
                           ("a.html", "<p><a>Next →</a><b>Two</b></p>"),
                           ("a.html", "<a>Build it free →<svg viewBox='0 0 1 1'></svg></a>")):
            self.assertEqual([r for r, _ in self.hits(name, text + "\n")], ["glued-arrow"], text)

    def test_custom_property_named_border_left_is_not_a_stripe(self):
        self.assertEqual(self.hits("a.css", ":root { --ifm-blockquote-border-left-width: 2px; border-radius: 4px; }\n"), [])

    def test_malformed_cubic_bezier_does_not_crash(self):
        self.assertEqual(self.hits("a.css", ".a { transition: transform 1s cubic-bezier(0, ., 1, 1); }\n"), [])

    def test_duplication_match_survives_a_partial_fix(self):
        six = "".join(".c%d { color: #2f6b4f; }\n" % i for i in range(6))
        five = "".join(".c%d { color: #2f6b4f; }\n" % i for i in range(5))
        def colour(text):
            return [m for r, m in self.hits("a.css", text) if r == "untokened-colour"]
        self.assertEqual(colour(six), colour(five))

    def test_issue_references_in_comments_and_text_are_not_colours(self):
        r, _ = scan(os.path.join(FIX, "issue-refs.tsx"))
        self.assertEqual([h["match"] for h in r["hits"] if h["rule"] == "untokened-colour"], ["#2f6b4f"])

    def test_a_snapshot_named_stem_orig_ext_is_read_as_its_language(self):
        with tempfile.TemporaryDirectory() as d:
            r, _ = scan(write(d, "Hero.orig.tsx", '<button className="transition-all">Go</button>\n'))
        self.assertEqual((r["skipped"], [h["rule"] for h in r["hits"]]), (None, ["transition-all"]))
        for name in ("SWEEP.md", "CRAFT.md"):
            text = doc("skills", "ai-slop-design", name)
            self.assertIn("`<stem>.orig<ext>`", text, name)
            self.assertNotIn("`<name>.orig`", text, name)
        self.assertIn("<scratchpad>/<stem>.orig<ext> <file>", doc("skills", "ai-slop-design", "SWEEP.md"))

    def test_verdict_takes_every_pair_so_duplication_is_judged_across_files(self):
        with tempfile.TemporaryDirectory() as d:
            pairs = []
            for name in ("dup-a.tsx", "dup-b.tsx"):
                with open(os.path.join(FIX, name), encoding="utf-8") as f:
                    pairs += [write(d, name.replace(".", ".orig.", 1), f.read()), write(d, name, "export {};\n")]
            out = run("verdict", *pairs, env={"SUPAH_DESIGN_HOME": d})
            with open(os.path.join(d, "verdicts.tsv"), encoding="utf-8") as f:
                rows = [line.split("\t") for line in f][1:]
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(sorted((r[1], r[4]) for r in rows), [("repeated-class-string", "reflex")] * 2)


PLATFORMS = os.path.join(FIX, "platforms")
UNREAD = os.path.join(PLATFORMS, "unread")


class UnreadFormats(unittest.TestCase):
    """A view format the scanner cannot read is named and counted, never passed over as clean."""

    def test_a_file_scan_names_an_unread_view_and_still_scans_the_rest(self):
        twig, page = os.path.join(UNREAD, "templates", "card.html.twig"), os.path.join(FIX, "dup-a.tsx")
        alone, both = run("--json", page), run("--json", twig, page)
        self.assertEqual((both.returncode, both.stdout), (2, alone.stdout))
        self.assertEqual(both.stderr.splitlines(),
                         ["designscan.py: %s: .twig is a view format the scanner cannot read" % twig])

    def test_other_types_are_skipped_as_before(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("tool.py", "data.json", "database.yml.erb"):
                path = write(d, name, "a = 1\n")
                out = run(path)
                self.assertEqual((out.returncode, out.stdout, out.stderr),
                                 (0, "%s: skipped, not a frontend source file\n" % path, ""), name)

    def test_the_templates_of_a_helm_chart_are_not_views(self):
        for name in ("_helpers.tpl", "deployment.tpl"):
            out = run(os.path.join(UNREAD, "deploy", "shop", "templates", name))
            self.assertEqual((out.returncode, out.stderr), (0, ""), name)
            self.assertIn("skipped, not a frontend source file", out.stdout)
        with tempfile.TemporaryDirectory() as d:  # Smarty's views carry the same extension
            os.makedirs(os.path.join(d, "templates"))
            self.assertEqual(run(write(os.path.join(d, "templates"), "index.tpl", "<p>{$a} · {$b}</p>\n")).returncode, 2)

    def test_a_missing_view_is_reported_as_missing(self):
        out = run("no/such/page.twig")
        self.assertEqual((out.returncode, out.stderr), (2, "designscan.py: no/such/page.twig: no such file\n"))

    def test_surfaces_counts_the_unread_views_by_extension(self):
        with tempfile.TemporaryDirectory() as d:
            inv = os.path.join(d, "surfaces.json")
            out = run("surfaces", "--out", inv, cwd=UNREAD)
            with open(inv, encoding="utf-8") as f:
                data = json.load(f)
        self.assertEqual((out.returncode, out.stdout.strip().split("; ")[:2]), (0, [
            "1 surfaces, 0 shared units, 1 frontend files (directories)", "unread: .erb 2, .twig 1"]), out.stdout)
        self.assertEqual(data["unread"], {".erb": 2, ".twig": 1})
        self.assertEqual(data["unread_files"], ["app/views/orders/index.html.erb", "app/views/orders/show.html.erb",
                                                "templates/card.html.twig"])

    def test_surfaces_names_unread_views_under_the_root_it_was_given(self):
        data = json.loads(run("surfaces", UNREAD).stdout)
        self.assertTrue(all(os.path.isfile(f) for f in data["unread_files"]), data["unread_files"])

    def test_the_inventory_scan_and_its_summary_name_the_unread_formats(self):
        with tempfile.TemporaryDirectory() as d:
            inv, hits = os.path.join(d, "surfaces.json"), os.path.join(d, "hits.json")
            run("surfaces", "--out", inv, cwd=UNREAD)
            scanned = run("--surfaces", inv, "--out", hits, cwd=UNREAD)
            again = run("hits", hits)
        line = "not read, in view formats the scanner cannot read: .erb 2, .twig 1"
        self.assertEqual((scanned.returncode, scanned.stderr), (0, ""))
        for out in (scanned, again):
            self.assertIn(line, out.stdout.splitlines())

    def test_a_project_the_scanner_reads_whole_names_no_unread_format(self):
        with tempfile.TemporaryDirectory() as d:
            inv, hits = os.path.join(d, "surfaces.json"), os.path.join(d, "hits.json")
            counts = run("surfaces", os.path.join(PLATFORMS, "next"), "--out", inv).stdout
            summary = run("--surfaces", inv, "--out", hits).stdout
            with open(inv, encoding="utf-8") as f:
                data = json.load(f)
        self.assertEqual((data["unread"], data["unread_files"]), ({}, []))
        self.assertNotIn("unread", counts)
        self.assertNotIn("not read", summary)

    def test_an_audit_with_an_unread_format_is_partial_and_its_worker_greps_and_renders(self):
        audit, unread = doc("skills", "ai-slop-design", "AUDIT.md"), doc("skills", "ai-slop-design", "UNREAD.md")
        report = audit.split("9. **Report**", 1)[1].split("\n**Completion.**", 1)[0]
        self.assertIn("names no unread format", report)
        self.assertIn("never an `unread:` row", report)
        self.assertIn("`PARTIAL: 14/14 surfaces · unread by the scanner: .twig 12, .erb 3`", unread)
        self.assertIn("One unread file is enough, even with every row judged", unread)
        self.assertIn("names every unread format", audit.split("**Completion.**", 1)[1])
        brief = unread.split("Brief for an `unread:` row:", 1)[1].split("\n## ", 1)[0]
        for rule, char in (("middot-meta", "·"), ("glued-arrow", "→"), ("word-dash-label", "—"),
                           ("emoji-icon", "emoji"), ("numbered-markers", "`01`")):
            self.assertRegex(brief, "%s[^;,]*`%s`" % (char, rule))
        self.assertLess(brief.index("Then render"), brief.index("Only then give each match one verdict"))
        self.assertIn("**unread format**", doc("skills", "ai-slop-design", "SKILL.md").split("exit 2 when", 1)[1])
        self.assertIn("**Unread format**:", doc("GLOSSARY.md"))

    def test_each_mode_that_meets_an_unread_view_points_at_its_file_and_the_render_is_a_sample(self):
        for mode in ("AUDIT.md", "SWEEP.md"):
            self.assertIn("`UNREAD.md` (in this folder)", doc("skills", "ai-slop-design", mode), mode)
        self.assertIn("one page per category, plus the five pages", doc("skills", "ai-slop-design", "UNREAD.md"))


def inventory(name):
    root = os.path.join(PLATFORMS, name)
    out = run("surfaces", root)
    data = json.loads(out.stdout)
    def rel(f):
        return os.path.relpath(f, root).replace("\\", "/")
    units = {u["unit"]: (u["kind"], sorted(rel(f) for f in u["files"])) for u in data["units"]}
    return data, units, out.returncode


class Surfaces(unittest.TestCase):
    """The inventory an audit fans out over: every frontend file in exactly one unit."""

    def test_next_routes_own_their_components_and_shared_takes_the_rest(self):
        data, units, code = inventory("next")
        self.assertEqual((code, data["framework"], data["fallback"]), (0, "nextjs", None))
        self.assertEqual(units, {
            "/": ("route", ["app/Hero.tsx", "app/page.tsx"]),
            "/about": ("route", ["app/(marketing)/about/page.tsx"]),
            "/pricing": ("route", ["app/pricing/PlanCard.tsx", "app/pricing/page.tsx"]),
            "shared": ("shared", ["app/globals.css", "app/layout.tsx", "components/Button.tsx",
                                  "components/Unused.tsx", "next.config.mjs"]),
        })
        shared = [u for u in data["units"] if u["kind"] == "shared"][0]
        self.assertEqual(sorted(os.path.basename(f) for f in shared["unreached"]), ["Unused.tsx", "next.config.mjs"])

    def test_sveltekit_layouts_reach_the_routes_below_them(self):
        data, units, code = inventory("sveltekit")
        self.assertEqual((code, data["framework"], data["fallback"]), (0, "sveltekit", None))
        self.assertEqual(units, {
            "/": ("route", ["src/routes/+page.svelte"]),
            "/about": ("route", ["src/routes/about/+page.svelte", "src/routes/about/+page.ts"]),
            "/dashboard": ("route", ["src/lib/Chart.svelte", "src/routes/(app)/+layout.svelte",
                                     "src/routes/(app)/dashboard/+page.svelte"]),
            "shared": ("shared", ["src/app.css", "src/lib/Card.svelte", "src/routes/+layout.svelte",
                                  "svelte.config.js"]),
        })

    def test_vue_router_pages_are_surfaces(self):
        # the whole inventory: a page behind two routes, a lazy one, named views, a layout with and without a page at
        # its own path, paths from an object, an enum and an imported table, and pages that import the router
        data, units, code = inventory("vue")
        self.assertEqual((code, data["framework"], data["fallback"]), (0, "vue-router", None))
        self.assertEqual(units, {
            "/": ("route", ["src/components/Hero.vue", "src/pages/Home.vue"]),
            "/account": ("route", ["src/pages/Profile.vue"]),
            "/account/settings": ("route", ["src/pages/Settings.vue", "src/pages/SettingsSidebar.vue"]),
            "/help": ("route", ["src/pages/Help.vue"]),
            "/orders": ("route", ["src/components/OrderFilters.vue", "src/pages/Orders.vue"]),
            "/orders/:id": ("route", ["src/pages/Order.vue"]),
            "/reports": ("route", ["src/pages/Reports.vue"]),
            "/reports/:year": ("route", ["src/pages/ReportYear.vue"]),
            "shared": ("shared", ["index.html", "src/App.vue", "src/components/Badge.vue",
                                  "src/components/PartnerLogo.vue", "src/layouts/AccountLayout.vue", "src/main.ts",
                                  "src/pages/Old.vue", "src/pages/Partner.vue", "src/router/account.ts",
                                  "src/router/index.ts", "src/router/paths.ts", "src/styles/app.css"]),
        })
        self.assertEqual({u["unit"]: u["routes"] for u in data["units"] if u["kind"] == "route"}, {
            "/": ["/", "/home"], "/account": ["/account"], "/account/settings": ["/account/settings"],
            "/help": ["/help"], "/orders": ["/orders", "/orders/archive"], "/orders/:id": ["/orders/:id"],
            "/reports": ["/reports"], "/reports/:year": ["/reports/:year"]})
        root = os.path.join(PLATFORMS, "vue")
        shared = [u for u in data["units"] if u["kind"] == "shared"][0]
        self.assertEqual([os.path.relpath(f, root).replace("\\", "/") for f in shared["unreached"]], [
            "index.html", "src/App.vue", "src/components/PartnerLogo.vue", "src/main.ts", "src/pages/Old.vue",
            "src/pages/Partner.vue", "src/styles/app.css"])
        unread = [dict(r, file=os.path.relpath(r["file"], root).replace("\\", "/")) for r in data["unread_routes"]]
        self.assertEqual(unread, [{"route": "`/partners/${partner}`", "file": "src/router/index.ts", "line": 22,
                                   "reason": "dynamic path"}])

    def test_react_router_pages_are_surfaces(self):
        # the whole inventory: routes as objects and, under a splat, as elements; an index route, a layout route, a page
        # behind two routes and a guard, lazy pages, paths from an object, and pages that import the router
        data, units, code = inventory("react")
        self.assertEqual((code, data["framework"], data["fallback"]), (0, "react-router", None))
        self.assertEqual(units, {
            "/": ("route", ["src/components/Hero.tsx", "src/pages/Home.tsx"]),
            "/account": ("route", ["src/pages/Profile.tsx"]),
            "/account/settings": ("route", ["src/pages/Settings.tsx"]),
            "/help": ("route", ["src/pages/help/HelpHome.tsx"]),
            "/help/contact": ("route", ["src/pages/help/HelpContact.tsx"]),
            "/help/topics/:topic": ("route", ["src/pages/help/HelpTopic.tsx"]),
            "/orders": ("route", ["src/components/OrderFilters.tsx", "src/components/Spinner.tsx", "src/pages/Orders.tsx"]),
            "/orders/:id": ("route", ["src/pages/Order.tsx"]),
            "shared": ("shared", ["index.html", "src/auth/RequireUser.tsx", "src/auth/useUser.ts",
                                  "src/components/Badge.tsx", "src/components/PartnerLogo.tsx", "src/config/paths.ts",
                                  "src/layouts/AccountLayout.tsx", "src/main.tsx", "src/pages/Help.tsx",
                                  "src/pages/Old.tsx", "src/pages/Partner.tsx", "src/pages/help/HelpSidebar.tsx",
                                  "src/router.tsx", "src/styles/app.css"]),
        })
        self.assertEqual({u["unit"]: u["routes"] for u in data["units"] if len(u.get("routes", ())) > 1},
                         {"/orders": ["/orders", "/orders/archive"]})
        root = os.path.join(PLATFORMS, "react")
        shared = [u for u in data["units"] if u["kind"] == "shared"][0]
        self.assertEqual([os.path.relpath(f, root).replace("\\", "/") for f in shared["unreached"]], [
            "index.html", "src/components/PartnerLogo.tsx", "src/main.tsx", "src/pages/Old.tsx", "src/pages/Partner.tsx",
            "src/styles/app.css"])
        unread = [dict(r, file=os.path.relpath(r["file"], root).replace("\\", "/")) for r in data["unread_routes"]]
        self.assertEqual(unread, [{"route": "`/partners/${partner}`", "file": "src/router.tsx", "line": 29,
                                   "reason": "dynamic path"}])

    def test_react_router_routes_of_a_config_are_surfaces(self):
        # the whole inventory: routes.ts with nested routes, a layout, a prefix, helpers of a folder of its own, a page behind
        # two routes, a component of two pages, a route commented out, a redirect and a path that is not known
        data, units, code = inventory("react-config")
        self.assertEqual((code, data["framework"], data["fallback"]), (0, "react-router", None))
        self.assertEqual(units, {
            "/": ("route", ["app/components/hero.tsx", "app/routes/home.tsx"]),
            "/account": ("route", ["app/account/profile.tsx"]),
            "/account/settings": ("route", ["app/account/settings.tsx"]),
            "/help": ("route", ["app/pages/help-home.tsx"]),
            "/help/topics": ("route", ["app/pages/topics.tsx"]),
            "/help/topics/:topic": ("route", ["app/pages/topic.tsx"]),
            "/orders": ("route", ["app/components/order-filters.tsx", "app/pages/orders.tsx"]),
            "/orders/:id": ("route", ["app/pages/order.tsx"]),
            "/prices": ("route", ["app/pages/pricing.tsx"]),
            "shared": ("shared", [
                "app/account/routes.ts", "app/app.css", "app/components/badge.tsx", "app/components/cart.tsx",
                "app/components/logo.tsx", "app/layouts/shop.tsx", "app/pages/help.tsx", "app/pages/offers.tsx",
                "app/pages/partner.tsx", "app/partner.ts", "app/root.tsx", "app/routes.ts", "app/routes/to-orders.ts",
                "react-router.config.ts"]),
        })
        self.assertEqual({u["unit"]: u["routes"] for u in data["units"] if len(u.get("routes", ())) > 1},
                         {"/orders": ["/orders", "/orders/archive"]})
        root = os.path.join(PLATFORMS, "react-config")
        shared = [u for u in data["units"] if u["kind"] == "shared"][0]
        self.assertEqual([os.path.relpath(f, root).replace("\\", "/") for f in shared["unreached"]], [
            "app/account/routes.ts", "app/components/logo.tsx", "app/pages/offers.tsx", "app/pages/partner.tsx",
            "app/partner.ts", "app/routes.ts", "app/routes/to-orders.ts", "react-router.config.ts"])
        unread = [dict(r, file=os.path.relpath(r["file"], root).replace("\\", "/")) for r in data["unread_routes"]]
        self.assertEqual(unread, [{"route": "`partners/${partner()}`", "file": "app/routes.ts", "line": 23,
                                   "reason": "dynamic path"}])

    def test_angular_pages_are_surfaces(self):
        # the whole inventory: a page behind two routes, lazy ones, a lazy child route file, a lazy module, a layout, a
        # path from an enum, components found by selector and pages that import the route table
        data, units, code = inventory("angular")
        self.assertEqual((code, data["framework"], data["fallback"]), (0, "angular", None))
        self.assertEqual(units, {
            "/": ("route", ["src/app/home/hero.ts", "src/app/home/home.css", "src/app/home/home.html",
                            "src/app/home/home.ts"]),
            "/help": ("route", ["src/app/help/help.ts"]),
            "/orders": ("route", [
                "src/app/orders/order-filters.component.html", "src/app/orders/order-filters.component.ts",
                "src/app/orders/order-list.component.html", "src/app/orders/order-list.component.scss",
                "src/app/orders/order-list.component.ts"]),
            "/orders/:id": ("route", ["src/app/orders/order-detail.component.ts"]),
            "/profile/:username": ("route", ["src/app/profile/profile-articles.ts"]),
            "/profile/:username/favorites": ("route", ["src/app/profile/profile-favorites.ts"]),
            "shared": ("shared", [
                "src/app/app.config.ts", "src/app/app.html", "src/app/app.routes.ts", "src/app/app.ts",
                "src/app/old/old.ts", "src/app/orders/orders-routing.module.ts", "src/app/orders/orders.module.ts",
                "src/app/partners/partner-page.ts", "src/app/paths.ts", "src/app/profile/profile-layout.ts",
                "src/app/profile/profile.routes.ts", "src/app/shared/badge.ts", "src/app/shared/shared.module.ts",
                "src/index.html", "src/main.ts", "src/styles.css"]),
        })
        self.assertEqual({u["unit"]: u["routes"] for u in data["units"] if u["kind"] == "route"}, {
            "/": ["/", "/home"], "/help": ["/help"], "/orders": ["/orders"], "/orders/:id": ["/orders/:id"],
            "/profile/:username": ["/profile/:username"],
            "/profile/:username/favorites": ["/profile/:username/favorites"]})
        root = os.path.join(PLATFORMS, "angular")
        shared = [u for u in data["units"] if u["kind"] == "shared"][0]
        self.assertEqual([os.path.relpath(f, root).replace("\\", "/") for f in shared["unreached"]], [
            "src/app/app.config.ts", "src/app/app.html", "src/app/app.ts", "src/app/old/old.ts",
            "src/app/partners/partner-page.ts", "src/index.html", "src/main.ts", "src/styles.css"])
        unread = [dict(r, file=os.path.relpath(r["file"], root).replace("\\", "/")) for r in data["unread_routes"]]
        self.assertEqual(unread, [{"route": "`partners/${partner}`", "file": "src/app/app.routes.ts", "line": 13,
                                   "reason": "dynamic path"}])

    def test_no_route_convention_falls_back_to_directories(self):
        data, units, code = inventory("plain")
        self.assertEqual((code, data["framework"], data["fallback"]), (0, None, "directories"))
        self.assertEqual(units, {
            ".": ("directory", ["main.js"]),
            "marketing": ("directory", ["marketing/Banner.vue"]),
            "styles": ("directory", ["styles/base.css"]),
            "widgets": ("directory", ["widgets/Clock.tsx", "widgets/Weather.tsx"]),
        })

    def test_blade_templates_are_grouped_by_directory_and_scanned(self):
        data, units, code = inventory("laravel")
        self.assertEqual((code, data["framework"], data["fallback"]), (0, None, "directories"))
        self.assertEqual(units["resources"], ("directory", [
            "resources/css/app.css", "resources/views/components/card.blade.php",
            "resources/views/orders/index.blade.php", "resources/views/orders/show.blade.php"]))
        self.assertEqual([(s["file"].split("laravel/")[1], s["reason"]) for s in data["skipped"]],
                         [("resources/views/vendor/mail/header.blade.php", "vendored or generated")])
        with tempfile.TemporaryDirectory() as d:
            surfaces, hits = os.path.join(d, "surfaces.json"), os.path.join(d, "hits.json")
            run("surfaces", "--out", surfaces, cwd=os.path.join(PLATFORMS, "laravel"))
            out = run("--surfaces", surfaces, "--out", hits, cwd=os.path.join(PLATFORMS, "laravel"))
            self.assertEqual(out.returncode, 0, out.stderr)
            with open(hits, encoding="utf-8") as f:
                files = [r for u in json.load(f)["units"] if u["unit"] == "resources" for r in u["files"]]
        self.assertEqual([(r["file"], h["rule"]) for r in files for h in r["hits"]], [
            ("resources/views/components/card.blade.php", "transition-all"),
            ("resources/views/orders/show.blade.php", "middot-meta")])

    def test_a_php_file_is_in_the_inventory_only_when_it_shows_something(self):
        # left out: a controller, a command, services and a model with none of it, tests and migrations
        _, units, _ = inventory("laravel")
        self.assertEqual({u: files for u, (_, files) in units.items() if u != "resources"}, {
            "app": ["app/Enums/Size.php", "app/Filament/Resources/OrderResource.php", "app/Livewire/Cart.php",
                    "app/Models/Order.php", "app/Support/Facts.php", "app/View/Components/Badge.php"],
            "public": ["public/receipt.php"]})

    def test_php_next_to_a_javascript_framework_is_no_route_and_no_import(self):
        framework, units = self.tree({
            "package.json": '{"dependencies": {"next": "1"}}', "pages/index.tsx": "import x from '../lib/x';\n",
            "lib/x.ts": "export default 1;\n", "lib/x.php": "<p>x</p>\n", "pages/old.php": "<p>x</p>\n",
            "vendor/a/b.php": "<p>x</p>\n", "tests/a.php": "<p>x</p>\n"})
        self.assertEqual((framework, units), ("nextjs", {"/": ["lib/x.ts", "pages/index.tsx"],
                                                         "shared": ["lib/x.php", "pages/old.php"]}))

    def tree(self, files):
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d)
        for name, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(d, name)), exist_ok=True)
            write(d, name, text)
        out = run("surfaces", d)
        data = json.loads(out.stdout)
        def rel(f):
            return os.path.relpath(f, d).replace("\\", "/")
        return data["framework"], {u["unit"]: sorted(rel(f) for f in u["files"]) for u in data["units"]}

    def test_nuxt_pages_reach_auto_imported_components_by_name(self):
        framework, units = self.tree({
            "package.json": '{"dependencies": {"nuxt": "3.13.0"}}',
            "app.vue": "<template><NuxtPage /></template>\n",
            "pages/index.vue": "<template><BaseButton /></template>\n",
            "pages/shop/[id].vue": "<template><base-button /><ProductGallery /></template>\n",
            "components/base/Button.vue": "<template><button /></template>\n",
            "components/ProductGallery.vue": "<template><div /></template>\n",
        })
        self.assertEqual((framework, units), ("nuxt", {
            "/": ["pages/index.vue"],
            "/shop/[id]": ["components/ProductGallery.vue", "pages/shop/[id].vue"],
            "shared": ["app.vue", "components/base/Button.vue"],
        }))

    def test_astro_pages_and_react_router_file_routes(self):
        framework, units = self.tree({
            "package.json": '{"dependencies": {"astro": "4.16.0"}}',
            "src/pages/index.astro": "---\nimport Base from '../layouts/Base.astro';\n---\n<Base />\n",
            "src/pages/blog/[slug].astro": "---\nimport Base from '../../layouts/Base.astro';\n---\n<Base />\n",
            "src/layouts/Base.astro": "<html><slot /></html>\n",
        })
        self.assertEqual((framework, units), ("astro", {
            "/": ["src/pages/index.astro"], "/blog/[slug]": ["src/pages/blog/[slug].astro"],
            "shared": ["src/layouts/Base.astro"]}))
        framework, units = self.tree({
            "package.json": '{"dependencies": {"react-router": "7.0.0"}}',
            "app/root.tsx": "export default function Root() { return null; }\n",
            "app/routes/_index.tsx": "import { Nav } from '~/components/Nav';\n",
            "app/routes/blog.$slug.tsx": "export default function Post() { return null; }\n",
            "app/components/Nav.tsx": "export function Nav() { return null; }\n",
        })
        self.assertEqual((framework, units), ("react-router", {
            "/": ["app/components/Nav.tsx", "app/routes/_index.tsx"], "/blog/:slug": ["app/routes/blog.$slug.tsx"],
            "shared": ["app/root.tsx"]}))

    def test_a_directory_above_the_unit_size_splits_and_vendored_files_are_left_out(self):
        with tempfile.TemporaryDirectory() as d:
            for sub in ("forms", "cards"):
                os.makedirs(os.path.join(d, "components", sub))
                for i in range(25):
                    write(os.path.join(d, "components", sub), "C%d.tsx" % i, "export {};\n")
            os.makedirs(os.path.join(d, "vendor"))
            write(os.path.join(d, "vendor"), "lib.js", "export {};\n")
            write(d, "app.min.js", "x;\n")
            out = run("surfaces", d)
            data = json.loads(out.stdout)
        sizes = {u["unit"]: len(u["files"]) for u in data["units"]}
        self.assertEqual(sizes, {"components/cards": 25, "components/forms": 25})
        self.assertEqual(sorted((os.path.basename(s["file"]), s["reason"]) for s in data["skipped"]),
                         [("app.min.js", "minified"), ("lib.js", "vendored or generated")])


class HitsFile(unittest.TestCase):
    """The audit writes its one scan to the ledger, grouped by unit, and each worker reads only its unit."""

    def test_hits_grouped_by_surface_match_a_plain_scan_of_the_same_files(self):
        with tempfile.TemporaryDirectory() as d:
            inv, hits = os.path.join(d, "surfaces.json"), os.path.join(d, "hits.json")
            run("surfaces", os.path.join(PLATFORMS, "next"), "--out", inv)
            out = run("--surfaces", inv, "--out", hits)
            with open(inv, encoding="utf-8") as f:
                units = json.load(f)["units"]
            with open(hits, encoding="utf-8") as f:
                grouped = json.load(f)
        files = [f for u in units for f in u["files"]]
        plain = json.loads(run("--json", *files).stdout)
        # A report, not a gate: open hits are in the summary, and reconcile or a file rescan gates them.
        # Exit 1 here showed every audit as a failed command in agent shells.
        self.assertEqual(out.returncode, 0)
        self.assertIn("open", out.stdout)
        self.assertEqual([(u["unit"], [r["file"] for r in u["files"]]) for u in grouped["units"]],
                         [(u["unit"], u["files"]) for u in units])
        self.assertEqual([r for u in grouped["units"] for r in u["files"]], plain)
        home = [u for u in grouped["units"] if u["unit"] == "/"][0]
        self.assertIn("gradient-text", {h["rule"] for r in home["files"] for h in r["hits"]})

    def test_the_summary_names_files_that_are_not_utf_8(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "menu"))
            with open(os.path.join(d, "menu", "index.html"), "wb") as f:
                f.write("<p>Café · Wine · Bar</p>\n".encode("latin-1"))
            inv, hits = os.path.join(d, "surfaces.json"), os.path.join(d, "hits.json")
            run("surfaces", d, "--out", inv)
            summary = run("--surfaces", inv, "--out", hits).stdout
        self.assertIn("1 hits", summary)
        self.assertIn("not UTF-8, read as cp1252: %s/menu/index.html" % d.replace("\\", "/"), summary)

    def test_a_file_deleted_since_the_inventory_is_one_line_and_the_rest_is_scanned(self):
        with tempfile.TemporaryDirectory() as d:
            for sub in ("a", "b"):
                os.makedirs(os.path.join(d, sub))
                write(os.path.join(d, sub), "index.html", '<h1 class="bg-clip-text text-transparent">Hi</h1>\n')
            inv, hits = os.path.join(d, "surfaces.json"), os.path.join(d, "hits.json")
            run("surfaces", d, "--out", inv)
            os.remove(os.path.join(d, "a", "index.html"))
            out = run("--surfaces", inv, "--out", hits)
            with open(hits, encoding="utf-8") as f:
                grouped = json.load(f)
        self.assertEqual(out.returncode, 2)
        self.assertNotIn("Traceback", out.stderr)
        self.assertEqual(len(out.stderr.strip().splitlines()), 1, out.stderr)
        self.assertIn("index.html", out.stderr)
        files = {u["unit"]: [os.path.basename(os.path.dirname(r["file"])) for r in u["files"]] for u in grouped["units"]}
        self.assertEqual(files, {"a": [], "b": ["b"]})
        self.assertIn("gradient-text", {h["rule"] for u in grouped["units"] for r in u["files"] for h in r["hits"]})

    def test_a_scan_from_another_folder_of_the_work_tree_reads_the_files_surfaces_listed(self):
        with tempfile.TemporaryDirectory() as d:
            web = os.path.join(d, "web")
            os.makedirs(os.path.join(web, "pages"))
            write(os.path.join(web, "pages"), "Home.tsx", '<h1 class="bg-clip-text text-transparent">Hi</h1>\n')
            subprocess.run(["git", "init", "-q"], cwd=d, check=True, capture_output=True)
            run("surfaces", ".", "--out", "../surfaces.json", cwd=web)
            out = run("--surfaces", "surfaces.json", "--out", "hits.json", cwd=d)
            grouped = json.loads(doc(d, "hits.json"))
        self.assertEqual((out.returncode, out.stderr), (0, ""))
        self.assertEqual([(u["unit"], [r["file"] for r in u["files"]]) for u in grouped["units"]],
                         [("pages", ["pages/Home.tsx"])])
        self.assertIn("gradient-text", {h["rule"] for u in grouped["units"] for r in u["files"] for h in r["hits"]})

    def test_a_scan_that_finds_most_files_missing_writes_no_hits(self):
        with tempfile.TemporaryDirectory() as d:
            web = os.path.join(d, "web")
            for sub in ("a", "b", "c"):
                os.makedirs(os.path.join(web, sub))
                write(os.path.join(web, sub), "index.html", "<p>Hi</p>\n")
            run("surfaces", ".", "--out", "../surfaces.json", cwd=web)
            out = run("--surfaces", "surfaces.json", "--out", "hits.json", cwd=d)
            written = os.path.exists(os.path.join(d, "hits.json"))
        self.assertEqual((out.returncode, written), (2, False))
        self.assertEqual(len(out.stderr.strip().splitlines()), 1, out.stderr)
        self.assertIn("3 of 3 files", out.stderr)

    def test_a_worker_reads_its_unit_without_the_duplication_hits(self):
        with tempfile.TemporaryDirectory() as d:
            for sub, name in (("checkout", "dup-a.tsx"), ("account", "dup-b.tsx"), ("styles", "dup.css")):
                os.makedirs(os.path.join(d, sub))
                with open(os.path.join(FIX, name), encoding="utf-8") as f:
                    write(os.path.join(d, sub), name, f.read())
            inv, hits = os.path.join(d, "surfaces.json"), os.path.join(d, "hits.json")
            run("surfaces", d, "--out", inv)
            summary = run("--surfaces", inv, "--out", hits).stdout
            unit = run("hits", hits, "checkout")
            missing = run("hits", hits, "nowhere")
        self.assertIn("repeated-class-string", summary)
        results = json.loads(unit.stdout)
        self.assertEqual([os.path.basename(r["file"]) for r in results], ["dup-a.tsx"])
        self.assertNotIn("duplication", {h["category"] for r in results for h in r["hits"]})
        self.assertEqual(missing.returncode, 2)

    def test_a_route_unit_is_found_without_its_slash_and_through_a_git_bash_path_rewrite(self):
        with tempfile.TemporaryDirectory() as d:
            inv, hits = os.path.join(d, "surfaces.json"), os.path.join(d, "hits.json")
            run("surfaces", os.path.join(PLATFORMS, "next"), "--out", inv)
            run("--surfaces", inv, "--out", hits)
            lookups = {arg: run("hits", hits, arg) for arg in (
                "/pricing", "pricing", "C:/Program Files/Git/pricing", "/", "C:/Program Files/Git/")}
        pricing = lookups["/pricing"]
        self.assertEqual(pricing.returncode, 0)
        self.assertIn("PlanCard.tsx", pricing.stdout)
        for arg in ("pricing", "C:/Program Files/Git/pricing"):
            self.assertEqual((lookups[arg].returncode, lookups[arg].stdout), (0, pricing.stdout), arg)
        home = lookups["/"]
        self.assertIn("Hero.tsx", home.stdout)
        self.assertEqual((lookups["C:/Program Files/Git/"].returncode, lookups["C:/Program Files/Git/"].stdout),
                         (0, home.stdout))
        judge = doc("skills", "ai-slop-design", "AUDIT.md").split("5. **Judge by surface**", 1)[1].split("\n6. ", 1)[0]
        self.assertIn('hits .slop-design/hits.json "<unit name>"', judge)
        self.assertIn("`pricing` for `/pricing`", judge)


HOME_PAGE =('<h1 className="bg-gradient-to-r from-pink-500 to-orange-400 bg-clip-text text-transparent">Hi</h1>\n'
             '<button className="transition-all">Go</button>\n')
LEDGER = """# Findings

### DS-001 · surface · status: open
Surface: pages
Hit: gradient-text · `bg-gradient-to-r from-pink-500 to-orange-400 bg-clip-text text-transparent`
Where: pages/Home.tsx:1
Scanned: a3f8d70
Fix: solid ink on the heading.

### DS-002 · motion · status: open
Surface: pages
Hit: transition-all · `transition-all`
Where: pages/Home.tsx:2
Scanned: a3f8d70
Fix: name the properties that move.
"""


class Reconcile(unittest.TestCase):
    """A re-run audit compares a fresh scan with the ledger, so findings close, reopen or stay open."""

    def reconcile(self, now, findings=LEDGER, keep="", *extra, commit=False, dirty=None):
        """Files as they are at the re-run, the ledger as the last audit left it; the reconcile JSON and exit code.
        With commit, `now` is committed first and `dirty` written over it afterwards, uncommitted."""
        with tempfile.TemporaryDirectory() as d:
            for name, text in now.items():
                os.makedirs(os.path.dirname(os.path.join(d, name)), exist_ok=True)
                write(d, name, text)
            os.makedirs(os.path.join(d, ".slop-design"))
            write(d, ".slop-design/findings.md", findings)
            write(d, ".slop-design/keep.tsv", keep)
            if commit:
                git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
                for args in (["init", "-q"], ["add", "pages"], ["commit", "-q", "-m", "fixes"]):
                    subprocess.run(git + args, cwd=d, check=True, capture_output=True)
                self.sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=d, capture_output=True,
                                          text=True).stdout.strip()
            for name, text in (dirty or {}).items():
                write(d, name, text)
            self.counts = run("surfaces", "--out", ".slop-design/surfaces.json", cwd=d).stdout
            self.summary = run("--surfaces", ".slop-design/surfaces.json", "--out", ".slop-design/hits.json",
                               cwd=d).stdout
            self.inventory = json.loads(doc(d, ".slop-design", "surfaces.json"))
            self.hits = json.loads(doc(d, ".slop-design", "hits.json"))
            out = run("reconcile", ".slop-design/findings.md", ".slop-design/hits.json",
                      "--keep", ".slop-design/keep.tsv", "--json", *extra, cwd=d)
            self.ledger = doc(d, ".slop-design", "findings.md")
        self.assertEqual(out.stderr, "")
        return json.loads(out.stdout), out.returncode

    def test_write_takes_the_statuses_lines_and_commit_into_the_ledger(self):
        page = '<p>Intro</p>\n<p>More</p>\n<button className="transition-all">Go</button>\n'
        data, _ = self.reconcile({"pages/Home.tsx": page}, LEDGER, "", "--write", commit=True)
        self.assertEqual(self.states(data), {"DS-001": ("fixed", "fixed"), "DS-002": ("open", "open")})
        self.assertEqual(self.ledger, LEDGER.replace("surface · status: open", "surface · status: fixed")
                         .replace("Where: pages/Home.tsx:2", "Where: pages/Home.tsx:3")
                         .replace("Scanned: a3f8d70", "Scanned: " + self.sha))
        self.reconcile({"pages/Home.tsx": page})
        self.assertEqual(self.ledger, LEDGER)

    def test_findings_in_uncommitted_files_are_not_pinned_to_the_commit(self):
        other = '<button className="transition-all">Go</button>\n'
        ledger = LEDGER + ("\n### DS-003 · motion · status: open\nSurface: pages\nHit: transition-all · `transition-all`\n"
                           "Where: pages/Other.tsx:1\nScanned: a3f8d70\nFix: name the properties that move.\n")
        data, _ = self.reconcile({"pages/Home.tsx": HOME_PAGE, "pages/Other.tsx": other}, ledger, "", "--write",
                                 commit=True, dirty={"pages/Home.tsx": "<p>Intro</p>\n" + HOME_PAGE})
        self.assertEqual(self.inventory["dirty"], ["pages/Home.tsx"])
        self.assertIn("1 with uncommitted changes", self.counts)
        self.assertEqual((self.hits["commit"], self.hits["dirty"]), (self.sha, ["pages/Home.tsx"]))
        self.assertIn("uncommitted changes in 1 scanned file", self.summary)
        self.assertEqual(data["dirty"], ["pages/Home.tsx"])
        self.assertEqual({f["id"]: f["dirty"] for f in data["findings"]},
                         {"DS-001": True, "DS-002": True, "DS-003": False})
        scanned = dict(re.findall(r"### (DS-\d+)[^\n]*\n(?:.*\n)*?Scanned: (\S+)", self.ledger))
        self.assertEqual(scanned, {"DS-001": self.sha + "-dirty", "DS-002": self.sha + "-dirty", "DS-003": self.sha})
        data, _ = self.reconcile({"pages/Home.tsx": HOME_PAGE}, commit=True)
        self.assertEqual((self.inventory["dirty"], self.hits["dirty"], data["dirty"]), ([], [], []))

    def test_a_duplication_finding_names_only_its_uncommitted_files(self):
        with open(os.path.join(FIX, "dup-a.tsx"), encoding="utf-8") as f:
            dup = f.read()
        ledger = ("### DS-003 · duplication · status: open\nSurface: shared\n"
                  "Hit: repeated-class-string · `font-medium inline-flex items-center justify-center px-4 py-2 "
                  "rounded-md text-sm`\nWhere: pages/Pay.tsx:2, pages/Save.tsx:2\nScanned: a3f8d70\n"
                  "Fix: one Button component.\n")
        now = {"pages/Pay.tsx": dup, "pages/Save.tsx": dup}
        data, _ = self.reconcile(now, ledger, "", "--write", commit=True, dirty={"pages/Save.tsx": "\n" + dup})
        finding = data["findings"][0]
        self.assertEqual((finding["dirty"], finding["dirty_files"]), (True, ["pages/Save.tsx"]))
        self.assertIn("Scanned: %s-dirty (pages/Save.tsx)\n" % self.sha, self.ledger)
        data, _ = self.reconcile(now, self.ledger, "", "--write", commit=True,
                                 dirty={"pages/Pay.tsx": "\n" + dup, "pages/Save.tsx": "\n" + dup})
        self.assertIn("Scanned: %s-dirty\n" % self.sha, self.ledger)
        data, _ = self.reconcile(now, self.ledger, "", "--write", commit=True)
        self.assertEqual(data["findings"][0]["dirty_files"], [])
        self.assertIn("Scanned: %s\nFix:" % self.sha, self.ledger)

    def test_a_hits_file_that_read_no_file_reconciles_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "findings.md", LEDGER)
            write(d, "hits.json", json.dumps({"commit": None, "units": [{"unit": "pages", "kind": "directory",
                                                                          "files": []}]}))
            out = run("reconcile", "findings.md", "hits.json", "--write", cwd=d)
            ledger = doc(d, "findings.md")
        self.assertEqual((out.returncode, ledger), (2, LEDGER))
        self.assertIn("read no file", out.stderr)

    def test_the_summary_counts_the_files_read(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "pages"))
            write(d, "pages/Home.tsx", HOME_PAGE)
            write(d, "pages/About.tsx", "<p>About</p>\n")
            write(d, "findings.md", LEDGER)
            run("surfaces", "--out", "surfaces.json", cwd=d)
            run("--surfaces", "surfaces.json", "--out", "hits.json", cwd=d)
            out = run("reconcile", "findings.md", "hits.json", cwd=d)
        self.assertIn(", 2 files read,", out.stdout)

    def states(self, data):
        return {f["id"]: (f["state"], f["status"]) for f in data["findings"]}

    def test_a_fixed_hit_reports_fixed(self):
        data, _ = self.reconcile({"pages/Home.tsx": '<h1 className="text-ink">Hi</h1>\n'
                                                    '<button className="transition-all">Go</button>\n'})
        self.assertEqual(self.states(data)["DS-001"], ("fixed", "fixed"))

    def test_an_untouched_hit_stays_open_where_it_moved(self):
        data, code = self.reconcile({"pages/Home.tsx": "<p>Intro</p>\n" + HOME_PAGE})
        self.assertEqual(self.states(data), {"DS-001": ("open", "open"), "DS-002": ("open", "open")})
        self.assertEqual([f["line"] for f in data["findings"]], [2, 3])
        self.assertEqual((data["new"], code), ([], 1))

    def test_a_hit_added_after_the_scan_is_new(self):
        data, _ = self.reconcile({"pages/Home.tsx": HOME_PAGE, "settings/Panel.tsx": '<a href="#">Docs</a>\n'})
        self.assertEqual([(n["unit"], n["file"], n["line"], n["rule"]) for n in data["new"]],
                         [("settings", "settings/Panel.tsx", 1, "dead-link")])

    def test_a_kept_hit_is_resolved(self):
        keep = "dead-link\thref=\"#\"\tcontent\ntransition-all\ttransition-all\tbrand\n"
        data, _ = self.reconcile({"pages/Home.tsx": HOME_PAGE, "settings/Panel.tsx": '<a href="#">Docs</a>\n'},
                                 keep=keep)
        self.assertEqual(data["new"], [])
        self.assertEqual([(r["file"], r["rule"], r["reason"]) for r in data["resolved"]],
                         [("settings/Panel.tsx", "dead-link", "content")])
        self.assertEqual(self.states(data)["DS-002"], ("resolved", "rejected:kept"))

    def test_a_fixed_finding_whose_hit_returns_reopens_and_a_rejected_one_stays(self):
        ledger = LEDGER.replace("surface · status: open", "surface · status: fixed").replace(
            "motion · status: open", "motion · status: rejected:brief")
        data, _ = self.reconcile({"pages/Home.tsx": HOME_PAGE}, findings=ledger)
        self.assertEqual(self.states(data), {"DS-001": ("open", "open"), "DS-002": ("open", "rejected:brief")})
        data, _ = self.reconcile({"pages/Home.tsx": "<h1>Hi</h1>\n"}, findings=ledger)
        self.assertEqual(self.states(data)["DS-002"], ("fixed", "rejected:brief"))

    def test_a_duplication_group_is_one_finding_open_while_any_copy_is_left(self):
        with open(os.path.join(FIX, "dup-a.tsx"), encoding="utf-8") as f:
            dup = f.read()
        ledger = ("### DS-003 · duplication · status: open\nSurface: shared\n"
                  "Hit: repeated-class-string · `font-medium inline-flex items-center justify-center px-4 py-2 "
                  "rounded-md text-sm`\nWhere: checkout/Pay.tsx:2, account/Save.tsx:2\nScanned: a3f8d70\n"
                  "Fix: one Button component.\n")
        data, _ = self.reconcile({"checkout/Pay.tsx": dup, "account/Save.tsx": dup}, findings=ledger)
        self.assertEqual(self.states(data), {"DS-003": ("open", "open")})
        self.assertEqual(data["findings"][0]["files"], ["account/Save.tsx", "checkout/Pay.tsx"])
        self.assertEqual(data["new"], [])
        plain = "export function Pay() {\n  return <Button>Pay</Button>;\n}\n"
        data, _ = self.reconcile({"checkout/Pay.tsx": plain, "account/Save.tsx": plain}, findings=ledger)
        self.assertEqual(self.states(data), {"DS-003": ("fixed", "fixed")})

    def test_a_judgment_find_is_left_to_the_reader(self):
        ledger = LEDGER + ("\n### DS-004 · layout · status: open\nSurface: pages\n"
                           "Hit: judgment · hero, three cards, CTA band in that order\nWhere: pages/Home.tsx:1\n"
                           "Scanned: a3f8d70\nFix: lead with the product.\n")
        data, _ = self.reconcile({"pages/Home.tsx": '<h1 className="text-ink">Hi</h1>\n'}, findings=ledger)
        self.assertEqual(self.states(data), {"DS-001": ("fixed", "fixed"), "DS-002": ("fixed", "fixed"),
                                             "DS-004": ("unchecked", "open")})

    def test_a_usability_finding_is_left_as_it_was_whatever_rule_it_names(self):
        # `gradient-text` stands for any rule the scanner knows: under the bare name its missing hit would close it
        named = ("missing-sort", "missing-pagination", "nested-cards", "table-as-cards", "gradient-text")
        for status in ("open", "planned", "fixed", "rejected:brief"):
            ledger = "# Findings\n" + "".join(
                "\n### DS-%03d · usability · status: %s\nSurface: pages\n"
                "Hit: usability · %s · what was seen\nWhere: pages/Home.tsx:1\nScanned: a3f8d70\n"
                "Fix: behaviour: a cure.\n" % (n, status, rule) for n, rule in enumerate(named, 1))
            with self.subTest(status=status):
                data, _ = self.reconcile({"pages/Home.tsx": "<h1>Hi</h1>\n"}, ledger, "", "--write", commit=True)
                self.assertEqual({f["state"] for f in data["findings"]}, {"unchecked"})
                self.assertEqual(self.ledger, ledger)

    NESTED = "export default function P() { return <Card><Card>Plan</Card></Card> }\n"

    def test_a_usability_keep_line_that_names_its_file_leaves_the_same_nesting_open_elsewhere(self):
        now = {"pages/a.tsx": self.NESTED, "pages/b.tsx": self.NESTED, "pages/c.tsx": self.NESTED}
        ledger = ("\n### DS-001 · usability · status: open\nSurface: pages\nHit: nested-cards · `<Card> in <Card>`\n"
                  "Where: pages/b.tsx:1\nScanned: a3f8d70\nFix: presentation: drop the inner card.\n")
        keep = "nested-cards\t<Card> in <Card>\tcontent"
        data, code = self.reconcile(now, ledger, keep + "\tpages/a.tsx\n", "--write")
        self.assertEqual(self.states(data), {"DS-001": ("open", "open")})
        self.assertEqual(self.ledger, ledger)
        self.assertEqual([h["file"] for h in data["resolved"]], ["pages/a.tsx"])
        self.assertEqual([h["file"] for h in data["new"]], ["pages/c.tsx"])
        self.assertEqual(code, 1)
        data, _ = self.reconcile(now, ledger, keep + "\n")  # without a file, as a line of any other rule: everywhere
        self.assertEqual(self.states(data), {"DS-001": ("resolved", "rejected:kept")})
        self.assertEqual(len(data["resolved"]), 2)

    def test_a_scan_takes_a_usability_keep_line_for_its_file_alone_and_other_rules_ignore_a_fourth_column(self):
        page = self.NESTED.replace("Plan", '<b className="transition-all">Plan</b>')
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "app"))
            for name in ("app/a.tsx", "app/b.tsx"):
                write(d, name, page)
            write(d, "keep.tsv", "nested-cards\t<Card> in <Card>\tcontent\tapp/a.tsx\n"
                                 "nested-cards\t<Card> in <Card>\tfp\tapp/c.tsx\n"
                                 "transition-all\ttransition-all\tbrand\tapp/a.tsx\n")
            for paths in (("app/a.tsx", "app/b.tsx"), ("./app/a.tsx", os.path.join(d, "app", "b.tsx")),
                          (os.path.join(d, "app", "a.tsx"), "app/b.tsx")):
                with self.subTest(paths):
                    out = json.loads(run("--json", "--keep", "keep.tsv", *paths, cwd=d).stdout)
                    self.assertEqual([[(h["rule"], h["kept"]) for h in r["hits"]] for r in out],
                                     [[("nested-cards", "content"), ("transition-all", "brand")],
                                      [("nested-cards", None), ("transition-all", "brand")]])

    def test_a_replan_keeps_planned_findings_planned_and_leaves_lanes_to_the_reader(self):
        ledger = LEDGER.replace("motion · status: open", "motion · status: planned") + (
            "\n### DS-005 · lane · status: planned\nSurface: pages\n"
            "Hit: lane · SaaS card kit: identical rounded cards, one radius, one soft shadow\n"
            "Where: pages/Home.tsx:1\nScanned: a3f8d70\nFix: craft /.\n")
        data, _ = self.reconcile({"pages/Home.tsx": HOME_PAGE}, findings=ledger)
        self.assertEqual(self.states(data), {"DS-001": ("open", "open"), "DS-002": ("open", "planned"),
                                             "DS-005": ("unchecked", "planned")})
        data, _ = self.reconcile({"pages/Home.tsx": "<h1>Hi</h1>\n"}, findings=ledger)
        self.assertEqual(self.states(data)["DS-002"], ("fixed", "fixed"))
        self.assertEqual(data["new"], [])


class Docs(unittest.TestCase):
    def test_readme_states_the_rule_count(self):
        n = len(run("rules").stdout.splitlines()) - 2
        with open(os.path.join(ROOT, "skills", "ai-slop-design", "README.md"), encoding="utf-8") as f:
            self.assertIn("%d rules in" % n, f.read())

    def test_modes_table_lists_audit_with_its_file(self):
        with open(os.path.join(ROOT, "skills", "ai-slop-design", "SKILL.md"), encoding="utf-8") as f:
            rows = [line.split("|") for line in f if line.startswith("| `")]
        modes = {r[1].strip().split()[0].strip("`"): r[2].strip() for r in rows}
        self.assertEqual(modes.get("audit"), "`${CLAUDE_SKILL_DIR}/AUDIT.md`")
        self.assertTrue(os.path.exists(os.path.join(ROOT, "skills", "ai-slop-design", "AUDIT.md")))

    def test_a_rerun_audit_reconciles_the_ledger_instead_of_a_verify_mode(self):
        audit = doc("skills", "ai-slop-design", "AUDIT.md")
        step = audit.split("4. **Scan once**", 1)[1].split("\n5. ", 1)[0]
        self.assertIn("designscan.py reconcile .slop-design/findings.md .slop-design/hits.json "
                      "--keep .slop-design/keep.tsv --write", step)
        self.assertIn("There is no separate verify mode", audit)
        self.assertIn("**Reconcile**:", doc("GLOSSARY.md"))
        english, italian = doc("skills", "ai-slop-design", "README.md").split("## Italiano", 1)
        self.assertIn("reconciles the ledger", english)
        self.assertIn("Se rilanci `audit`", italian)
        for name in ("SKILL.md", "README.md"):
            self.assertIn("reconcile", doc("skills", "supah-help", name))

    def test_the_docs_name_every_framework_whose_routes_are_read(self):
        step = doc("skills", "ai-slop-design", "AUDIT.md").split("2. **Inventory**", 1)[1].split("**Unread formats**", 1)[0]
        texts = {"inventory step": step}
        for part, readme in (("root", doc("README.md")), ("skill", doc("skills", "ai-slop-design", "README.md"))):
            texts[part + " en"], texts[part + " it"] = readme.split("## Italiano", 1)
        for name in ("Next.js", "Nuxt", "SvelteKit", "Astro", "React Router", "Vue Router", "Angular", "Laravel", "Livewire",
                     "Inertia", "Filament"):
            for where, text in texts.items():
                self.assertIn(name, text, where)
        usage = " ".join(run("--help").stdout.split("designscan.py surfaces [ROOT]", 1)[1].split("--surfaces INVENTORY", 1)[0].split())
        for told in ("Vue Router", "react-router", "Angular", "Laravel", "Livewire", "Filament", "Inertia", "in its routes",
                     "unread_routes", "dynamic path, dynamic page, handler not found, page not found", "Nothing of the project is run"):
            self.assertIn(told, usage)

    def test_the_readme_says_what_reading_the_source_cannot_see(self):
        for part, heading in zip(doc("skills", "ai-slop-design", "README.md").split("## Italiano", 1), ("## Surfaces", "### Superfici")):
            section = part.split("\n%s\n" % heading, 1)[1].split("\n##", 1)[0]
            for limit in ("Fortify", "Laravel Folio", "TanStack Router", "Symfony", "monorepo", "Unread routes: 2:"):
                self.assertIn(limit, section, heading)

    def test_craft_restyles_a_surface_and_keeps_its_content_and_behaviour(self):
        craft = doc("skills", "ai-slop-design", "CRAFT.md")
        restyle = craft.split("## Restyle", 1)[1]
        self.assertIn("`craft <surface>`", restyle)
        self.assertIn("brief is read from the surface", restyle)
        self.assertIn("content and behaviour unchanged", craft.split("**Completion.**", 1)[1])

    def test_restyle_direction_check_names_the_handoffs_lane(self):
        check = doc("skills", "ai-slop-design", "CRAFT.md").split("7. **Check the direction**", 1)[1].split("\n8. ", 1)[0]
        self.assertIn("the handoff's lane", check)

    def test_handoffs_point_at_craft_surface(self):
        self.assertIn("`craft <surface>`", doc("skills", "ai-slop-design", "SWEEP.md"))
        skill = doc("skills", "ai-slop-design", "SKILL.md")
        self.assertIn("| `craft <surface>` |", skill)
        self.assertIn("craft <surface>", skill.split("argument-hint:", 1)[1].split("\n", 1)[0])
        self.assertIn("`handoff` (the whole page sits in a lane and needs a new direction from `craft <surface>`", skill)

    def test_glossary_readme_and_router_name_the_restyle(self):
        self.assertIn("**Restyle**:", doc("GLOSSARY.md"))
        readme = doc("skills", "ai-slop-design", "README.md")
        english, italian = readme.split("## Italiano", 1)
        self.assertIn("craft <surface>", english)
        self.assertIn("craft <surface>", italian)
        for name in ("SKILL.md", "README.md"):
            self.assertIn("/ai-slop-design craft <surface>", doc("skills", "supah-help", name))


class Plan(unittest.TestCase):
    """plan groups the ledger's open findings into batches that sweep, craft and publish read from plan.md."""

    def plan(self):
        return doc("skills", "ai-slop-design", "PLAN.md")

    def test_modes_table_lists_plan_with_its_file(self):
        skill = doc("skills", "ai-slop-design", "SKILL.md")
        rows = [line.split("|") for line in skill.splitlines() if line.startswith("| `")]
        modes = {r[1].strip().split()[0].strip("`"): r for r in rows}
        self.assertEqual(modes["plan"][2].strip(), "`${CLAUDE_SKILL_DIR}/PLAN.md`")
        self.assertIn("`.slop-design/` only, never a source file", modes["plan"][3])
        self.assertIn("plan", skill.split("argument-hint:", 1)[1].split("\n", 1)[0])
        self.assertTrue(os.path.exists(os.path.join(ROOT, "skills", "ai-slop-design", "PLAN.md")))

    def test_stale_findings_are_marked_before_batching(self):
        plan = self.plan()
        fresh = plan.split("2. **Freshness**", 1)[1].split("\n3. ", 1)[0]
        self.assertLess(plan.index("2. **Freshness**"), plan.index("4. **Batch**"))
        self.assertIn("designscan.py reconcile .slop-design/findings.md .slop-design/hits.json "
                      "--keep .slop-design/keep.tsv --write", fresh)
        self.assertIn("git diff --name-only <its Scanned sha>", fresh)
        self.assertIn("set its status to `stale`", fresh)

    def test_every_open_finding_is_in_exactly_one_batch_or_rejected_with_a_reason(self):
        plan = self.plan()
        completion = plan.split("**Completion.**", 1)[1].split("\n## ", 1)[0]
        self.assertIn("in the `Findings:` of exactly one batch or `rejected:<reason>`", completion)
        self.assertIn("rejected with a reason in its status, never left out", plan)

    def test_token_component_work_is_expand_then_migrate_then_contract(self):
        batch = self.plan().split("4. **Batch**", 1)[1].split("\n5. ", 1)[0]
        token = batch.split("- **token/component**", 1)[1].split("\n   - **", 1)[0]
        expand, migrate, contract = (token.index(k) for k in ("**expand**", "**migrate**", "**contract**"))
        self.assertLess(expand, migrate)
        self.assertLess(migrate, contract)
        self.assertIn("each depending on the expand", token)
        self.assertIn("depends on every migrate batch of its group", token)
        self.assertLess(batch.index("**token/component**"), batch.index("**surface**"))
        self.assertLess(batch.index("**surface**"), batch.index("**handoff**"))

    def test_plan_md_format_is_the_contract_for_sweep_craft_and_publish(self):
        fmt = self.plan().split("## plan.md", 1)[1]
        example = fmt.split("```markdown", 1)[1].split("```", 1)[0]
        fields = ("Surfaces", "Files", "Findings", "Depends-on", "Change", "Checks", "Work", "Status", "Issue")
        for block in example.split("\n## ")[1:]:
            keys = [line.split(":", 1)[0] for line in block.splitlines()[1:] if line and not line.startswith("- ")]
            self.assertEqual([k for k in keys if k in fields], list(fields), block.splitlines()[0])
        self.assertIn("## B1 · token/component:expand", example)
        handoff = example.split("· handoff ·", 1)[1]
        self.assertIn("\nLane: ", handoff)
        self.assertIn("Work: /ai-slop-design craft /about", handoff)
        for kind in ("token/component:expand", "token/component:migrate", "token/component:contract",
                     "`surface`", "`handoff`"):
            self.assertIn(kind, fmt)
        self.assertIn("never reused", self.plan())

    def test_checks_rescan_content_and_render_on_every_batch(self):
        checks = self.plan().split("5. **Checks**", 1)[1].split("\n6. ", 1)[0]
        self.assertIn("`designscan.py --keep .slop-design/keep.tsv <files>` exits 0", checks)
        self.assertIn("**content**", checks)
        self.assertIn("390, 768 and 1440", checks)

    def test_a_lane_is_a_finding_so_plan_can_batch_it(self):
        merge = doc("skills", "ai-slop-design", "AUDIT.md").split("7. **Merge**", 1)[1].split("\n8. ", 1)[0]
        self.assertIn("`Hit: lane · <lane>`", merge)
        self.assertIn("`Hit: lane · ", doc("skills", "ai-slop-design", "SKILL.md"))

    def test_readme_glossary_and_router_name_the_plan(self):
        english, italian = doc("skills", "ai-slop-design", "README.md").split("## Italiano", 1)
        self.assertIn("/ai-slop-design plan", english)
        self.assertIn("- `plan`", english)
        self.assertIn("- `plan`", italian)
        glossary = doc("GLOSSARY.md")
        for term in ("**Token/component batch**:", "**Surface batch**:", "**Handoff batch**:"):
            self.assertIn(term, glossary)
        for name in ("SKILL.md", "README.md"):
            self.assertIn("/ai-slop-design plan", doc("skills", "supah-help", name))


class SweepBatch(unittest.TestCase):
    """sweep B<n> works one planned batch with the ledger's keep file; a plain sweep on a large repo asks first."""

    def sweep(self):
        return doc("skills", "ai-slop-design", "SWEEP.md")

    def batch(self):
        return self.sweep().split("## Batch", 1)[1].split("\n## ", 1)[0]

    def test_surfaces_out_prints_the_counts_the_threshold_reads(self):
        with tempfile.TemporaryDirectory() as d:
            for name, line in (("next", "3 surfaces, 1 shared unit, 10 frontend files (nextjs)"),
                               ("plain", "4 surfaces, 0 shared units, 5 frontend files (directories)")):
                out = os.path.join(d, name + ".json")
                res = run("surfaces", os.path.join(PLATFORMS, name), "--out", out)
                self.assertEqual((res.returncode, res.stdout.strip()), (0, line))
                with open(out, encoding="utf-8") as f:
                    self.assertEqual(json.load(f)["files"], int(line.split(", ")[2].split()[0]))

    def test_modes_table_and_hint_list_sweep_b_n_after_plan(self):
        skill = doc("skills", "ai-slop-design", "SKILL.md")
        rows = [line for line in skill.splitlines() if line.startswith("| `")]
        keys = [r.split("|")[1].strip() for r in rows]
        self.assertEqual(keys.index("`sweep B<n>`"), keys.index("`plan`") + 1)
        row = rows[keys.index("`sweep B<n>`")].split("|")
        self.assertEqual(row[2].strip(), "`${CLAUDE_SKILL_DIR}/SWEEP.md` (Batch)")
        hint = skill.split("argument-hint:", 1)[1].split("\n", 1)[0]
        self.assertIn("| plan | sweep B<n>", hint)
        self.assertIn("sweep B<n>", skill.split("description:", 1)[1].split("\n", 1)[0])

    def test_sweep_b_n_scopes_to_the_batch_files_and_the_ledger_keep_file(self):
        batch = self.batch()
        self.assertIn("`sweep B<n>`", batch)
        self.assertIn("the batch's `Files:`", batch)
        self.assertIn("`.slop-design/keep.tsv`", batch)
        self.assertIn("not judged again", batch)
        self.assertIn("`Depends-on:`", batch)

    def test_a_batch_already_done_or_missing_stops_with_a_rule(self):
        load = self.batch().split("- **Load**", 1)[1].split("\n- **", 1)[0]
        self.assertIn("No block for `B<n>`: name the batch IDs `plan.md` holds and stop", load)
        self.assertIn("`Status: done`: the batch was already worked; say so and stop", load)
        several = self.sweep().split("## Several batches", 1)[1].split("\n## ", 1)[0]
        self.assertIn("listed as `missing` or `already done` and left out", several)
        self.assertIn("`sweep .slop-design/issues/map.md`", several)

    def test_a_fix_keeps_what_removed_words_told_the_reader(self):
        fix = self.sweep().split("5. **Fix**", 1)[1].split("\n6. ", 1)[0]
        self.assertIn("never what it tells the reader or what it does", fix)
        self.assertIn("moves into the text that stays", fix)
        eyebrow = doc("skills", "ai-slop-design", "REFLEXES.md").split("- `eyebrow`:", 1)[1].split("\n", 1)[0]
        self.assertNotIn("delete it,", eyebrow)
        self.assertIn("fold what it tells the reader into the heading", eyebrow)

    def test_the_batch_findings_become_fixed_after_the_rescan_exits_0(self):
        sweep = self.sweep()
        ledger = sweep.split("11. **Ledger**", 1)[1].split("\n**Completion.**", 1)[0]
        self.assertLess(sweep.index("8. **Rescan**"), sweep.index("11. **Ledger**"))
        self.assertIn("every ID in its `Findings:` to `fixed`", ledger)
        self.assertIn("`Status: done`", ledger)
        self.assertIn("never writes to the tracker", ledger)
        completion = sweep.split("**Completion.**", 1)[1]
        self.assertIn("`fixed` in `findings.md`", completion)

    def test_sweep_and_audit_write_the_verdict_log_and_plan_does_not(self):
        self.assertIn("designscan.py verdict", self.sweep())
        self.assertIn(".slop-design/keep.tsv", self.sweep().split("9. **Record**", 1)[1].split("\n10. ", 1)[0])
        self.assertIn("designscan.py verdict --judged", doc("skills", "ai-slop-design", "AUDIT.md"))
        self.assertNotIn("designscan.py verdict", doc("skills", "ai-slop-design", "PLAN.md"))

    def test_a_plain_sweep_above_the_threshold_asks_to_audit_first(self):
        scope = self.sweep().split("1. **Scope**", 1)[1].split("\n2. ", 1)[0]
        self.assertIn("designscan.py surfaces --out", scope)
        self.assertIn("above 5 surfaces or 40 frontend files", scope)
        options = scope.split("ask with options", 1)[1]
        first, everything, one = (options.index(k) for k in
                                  ("audit first (recommended", "sweep everything", "sweep one path"))
        self.assertLess(first, everything)
        self.assertLess(everything, one)
        self.assertIn("At or below the threshold", scope)

    def test_readme_glossary_and_router_name_the_batch_sweep(self):
        english, italian = doc("skills", "ai-slop-design", "README.md").split("## Italiano", 1)
        for text in (english, italian):
            self.assertIn("sweep B<n>", text)
        self.assertIn("5 surfaces or 40 frontend files", english)
        self.assertIn("5 superfici o 40 file", italian)
        self.assertIn("`sweep B<n>`", doc("GLOSSARY.md").split("**Batch**:", 1)[1].split("\n\n", 1)[0])
        for name in ("SKILL.md", "README.md"):
            router = doc("skills", "supah-help", name)
            self.assertIn("/ai-slop-design sweep B<n>", router)
            self.assertIn("5 surfaces or 40 frontend files", router)
class Publish(unittest.TestCase):
    """publish turns plan.md's batches into issues, one per batch plus a map, only after the drafts are approved."""

    def publish(self):
        return doc("skills", "ai-slop-design", "PUBLISH.md")

    def step(self, n, name):
        return self.publish().split(f"{n}. **{name}**", 1)[1].split(f"\n{n + 1}. ", 1)[0]

    def test_modes_table_lists_publish_with_its_file(self):
        skill = doc("skills", "ai-slop-design", "SKILL.md")
        rows = [line.split("|") for line in skill.splitlines() if line.startswith("| `")]
        modes = {r[1].strip().split()[0].strip("`"): r for r in rows}
        self.assertEqual(modes["publish"][2].strip(), "`${CLAUDE_SKILL_DIR}/PUBLISH.md`")
        self.assertIn("never a source file", modes["publish"][3])
        hint = skill.split("argument-hint:", 1)[1].split("\n", 1)[0]
        self.assertIn("publish [B<n>…]", hint)
        self.assertLess(hint.index("plan"), hint.index("publish"))
        self.assertTrue(os.path.exists(os.path.join(ROOT, "skills", "ai-slop-design", "PUBLISH.md")))

    def test_nothing_reaches_the_tracker_before_the_drafts_are_approved(self):
        publish = self.publish()
        self.assertLess(publish.index("4. **Draft**"), publish.index("5. **Approve**"))
        self.assertLess(publish.index("5. **Approve**"), publish.index("6. **Publish**"))
        approve = self.step(5, "Approve")
        self.assertIn("nothing reaches the tracker", approve)
        self.assertIn("before the user approves", approve)
        self.assertIn("Ask with options: publish all (recommended)", approve)

    def test_a_rerun_reuses_its_issues_by_marker_and_never_duplicates_one(self):
        step = self.step(6, "Publish")
        self.assertIn("search for the issue's marker among open and closed issues", step)
        self.assertIn("--state all", step)
        self.assertIn("instead of creating a second issue", step)
        template = self.publish().split("## Issue template", 1)[1]
        self.assertIn("<!-- ai-slop-design batch <B>", template)
        self.assertIn("<!-- ai-slop-design map -->", template)
        self.assertIn("exactly one issue, which its marker finds", self.publish())

    def test_a_marker_match_is_reused_only_when_it_is_an_own_issue(self):
        # anyone can open an issue holding the marker (security review on #83)
        step = self.step(6, "Publish")
        self.assertIn("--json number,author,body", step)
        self.assertIn("own issue", step)
        self.assertIn("gh api user --jq .login", step)
        self.assertIn("finding IDs on its marker line are exactly the batch's", step)
        self.assertIn("someone else's issue", step)

    def test_closed_issues_set_their_findings_fixed_or_wontfix_in_the_ledger(self):
        publish = self.publish()
        self.assertLess(publish.index("3. **Sync**"), publish.index("4. **Draft**"))
        sync = self.step(3, "Sync")
        completed, not_planned = sync.split("Closed as completed", 1)[1].split("Closed as not planned", 1)
        self.assertIn("becomes `fixed` in `findings.md`", completed)
        self.assertIn("`rejected:wontfix (#<n>)`", not_planned)

    def test_without_github_the_batches_are_written_to_local_files(self):
        route = self.step(2, "Route")
        self.assertIn("`gh auth status` passes", route)
        local = route.split("**local files** otherwise", 1)[1]
        self.assertIn("`.slop-design/issues/<B>.md`", local)
        ledger = doc("skills", "ai-slop-design", "SKILL.md").split("## Ledger", 1)[1].split("\n## ", 1)[0]
        self.assertIn("- `issues/`:", ledger)

    def test_local_issue_files_carry_a_state_the_sync_reads_and_sweep_sets(self):
        local = self.publish().split("## Local issues", 1)[1].split("\n## ", 1)[0]
        for form in ("`.slop-design/issues/B<n>.md`", "`.slop-design/issues/map.md`", "`State: open`",
                     "`State: done`", "`State: wontfix`", "`<path>:<start>-<end> @ <sha>`"):
            self.assertIn(form, local)
        self.assertIn("the file's `State:` line is the state", self.step(3, "Sync"))
        ledger = doc("skills", "ai-slop-design", "SWEEP.md").split("11. **Ledger**", 1)[1].split("\n**Completion.**", 1)[0]
        self.assertIn("set that file's first line to `State: done`", ledger)

    def test_mattpocock_tracker_is_followed_and_its_formats_stay_theirs(self):
        route = self.step(2, "Route")
        self.assertIn("`docs/agents/issue-tracker.md` exists", route)
        self.assertIn("never write them", route)
        record = self.step(7, "Record")
        self.assertIn("`/to-tickets` can split a token/component group", record)
        self.assertIn("`/to-spec` can turn a handoff batch over more than one surface", record)
        self.assertIn("this skill never runs them", record)
        labels = self.step(4, "Draft")
        self.assertIn("`ready-for-agent` only for a token/component or surface batch whose findings are all reflex "
                      "verdicts from the scanner", labels)
        self.assertIn("`needs-triage` for every other batch: a handoff batch", labels)
        self.assertIn("a judgment, copy or lane finding", labels)
        adr = doc("docs", "adr", "0015-design-audits-a-platform-by-surface-into-a-ledger.md")
        self.assertIn("`ready-for-agent` only when every finding of a token/component or surface batch", adr)

    def test_evidence_is_pinned_to_the_scanned_commit(self):
        template = self.publish().split("## Issue template", 1)[1]
        self.assertIn("pinned to the finding's `Scanned:` commit", template)
        self.assertIn("/blob/<sha>/<path>#L", template)

    def test_the_render_sample_is_drawn_from_route_surfaces_without_duplication_hits(self):
        sample = doc("skills", "ai-slop-design", "AUDIT.md").split("8. **Render a sample**", 1)[1].split("\n9. ", 1)[0]
        self.assertIn("route surfaces only (never `shared`, a directory unit or a `skipped:<reason>` row", sample)
        self.assertIn("five routes with the most hits once the duplication hits are left out", sample)

    def test_findings_read_in_uncommitted_files_get_no_permalink(self):
        audit = doc("skills", "ai-slop-design", "AUDIT.md")
        self.assertIn("`Scanned: <sha>-dirty`", audit.split("7. **Merge**", 1)[1].split("\n8. ", 1)[0])
        self.assertIn("uncommitted", audit.split("4. **Scan once**", 1)[1].split("\n5. ", 1)[0])
        self.assertIn("`Scanned: <sha>-dirty`", doc("skills", "ai-slop-design", "PLAN.md").split("2. **Freshness**", 1)[1]
                      .split("\n3. ", 1)[0])
        load = self.step(1, "Load")
        self.assertIn("`Scanned: <sha>-dirty`", load)
        self.assertIn("commit them and run `/ai-slop-design audit` again (recommended)", load)
        template = self.publish().split("## Issue template", 1)[1]
        self.assertIn("A `Scanned: <sha>-dirty` finding gets no permalink", template)
        self.assertIn("`Scanned: <sha>-dirty`", doc("skills", "ai-slop-design", "SKILL.md").split("## Ledger", 1)[1])

    def test_readme_glossary_and_router_name_publish(self):
        english, italian = doc("skills", "ai-slop-design", "README.md").split("## Italiano", 1)
        self.assertIn("/ai-slop-design publish", english)
        self.assertIn("- `publish", english)
        self.assertIn("- `publish", italian)
        self.assertIn(".slop-design/issues/", english)
        self.assertIn(".slop-design/issues/", italian)
        glossary = doc("GLOSSARY.md")
        for term in ("**Map issue**:", "**Issue marker**:"):
            self.assertIn(term, glossary)
        for name in ("SKILL.md", "README.md"):
            self.assertIn("/ai-slop-design publish", doc("skills", "supah-help", name))


class PlatformFlow(unittest.TestCase):
    """audit → plan → publish → sweep B<n> or craft <surface> ships as one flow, routed and described end to end."""

    FLOW = "`audit` → `plan` → `publish` → `sweep B<n>`"

    def test_craft_surface_closes_its_handoff_batch_without_the_tracker(self):
        craft = doc("skills", "ai-slop-design", "CRAFT.md")
        record = craft.split("## Restyle", 1)[1].split("- **Record** (step 11)", 1)[1].split("\n\n", 1)[0]
        self.assertIn("handoff batch in `.slop-design/plan.md`", record)
        self.assertIn("every ID in its `Findings:` to `fixed`", record)
        self.assertIn("`Status: done`", record)
        self.assertIn("last of its `Surfaces:`", record)
        self.assertIn("never writes to the tracker", record)
        self.assertIn("handoff batch `done`", craft.split("**Completion.**", 1)[1])
        row = [line for line in doc("skills", "ai-slop-design", "SKILL.md").splitlines()
               if line.startswith("| `craft <surface>` |")][0]
        self.assertIn("handoff batch's statuses in `.slop-design/`", row)

    def test_router_sends_a_whole_platform_through_audit_plan_publish_sweep(self):
        for name in ("SKILL.md", "README.md"):
            row = [line for line in doc("skills", "supah-help", name).splitlines()
                   if line.startswith("|") and "whole platform" in line]
            self.assertEqual(len(row), 1, name)
            steps = [row[0].index(s) for s in ("/ai-slop-design audit", "/ai-slop-design plan",
                                                "/ai-slop-design publish", "/ai-slop-design sweep B<n>")]
            self.assertEqual(steps, sorted(steps), name)
            self.assertIn("/ai-slop-design craft <surface>", row[0], name)

    def test_readmes_describe_the_flow_end_to_end(self):
        for parts in (("README.md",), ("skills", "ai-slop-design", "README.md")):
            english, italian = doc(*parts).split("## Italiano", 1)
            self.assertIn(self.FLOW, english, parts)
            self.assertIn(self.FLOW, italian, parts)
            self.assertIn("craft <surface>", english, parts)
            self.assertIn("craft <surface>", italian, parts)


class DuplicationOwnership(unittest.TestCase):
    RULES = ("`repeated-class-string`", "`duplicate-css-block`", "`untokened-colour`")

    def test_code_audit_hands_frontend_duplication_to_the_design_ledger(self):
        audit = doc("skills", "ai-slop-audit", "AUDIT.md")
        step = audit.split("- **duplication (textual)**", 1)[1].split("\n- **", 1)[0]
        for rule in self.RULES:
            self.assertIn(rule, step)
        self.assertIn("`.slop-design/findings.md` exists", step)
        self.assertIn("`handoff:ai-slop-design`", step)
        self.assertIn("every file of the group is in the design inventory (`.slop-design/surfaces.json`)", step)
        self.assertIn("Otherwise (no ledger, or a file of the group outside that inventory", step)
        for parts in (("docs", "adr", "0015-design-audits-a-platform-by-surface-into-a-ledger.md"),
                      ("docs", "adr", "0012-skills-reach-each-other-by-files-and-orchestrate.md")):
            self.assertIn("every file of the group is in `.slop-design/surfaces.json`", doc(*parts), parts)

    def test_call_graph_has_a_one_way_edge_from_the_code_audit_to_the_design_ledger(self):
        adr = doc("docs", "adr", "0012-skills-reach-each-other-by-files-and-orchestrate.md")
        graph = adr.split("## Call graph", 1)[1].split("\n## ", 1)[0]
        rows = [[c.strip() for c in line.strip("|").split("|")] for line in graph.splitlines() if line.startswith("| ")]
        self.assertIn("ai-slop-design's ledger", [r[1] for r in rows if r[0] == "ai-slop-audit"])
        self.assertFalse([r for r in rows if r[0] == "ai-slop-design" and r[1].startswith("ai-slop-audit")])

    def test_design_companions_keep_component_work_in_the_design_audit(self):
        skill = doc("skills", "ai-slop-design", "SKILL.md")
        note = skill.split("- **ai-slop-audit**:", 1)[1].split("\n- **", 1)[0]
        self.assertIn("`handoff:ai-slop-design`", note)
        self.assertIn("token/component batch", note)
        self.assertIn("never calls it", note)

    def test_readme_glossary_and_router_name_the_handoff(self):
        english, italian = doc("skills", "ai-slop-audit", "README.md").split("## Italiano", 1)
        self.assertIn("handoff:ai-slop-design", english)
        self.assertIn("handoff:ai-slop-design", italian)
        self.assertIn("`handoff:ai-slop-design`", doc("GLOSSARY.md").split("**Handoff**:", 1)[1].split("\n\n", 1)[0])
        self.assertIn("`handoff:ai-slop-design`", doc("skills", "supah-help", "SKILL.md"))

    def test_glossary_tells_the_senses_of_handoff_apart(self):
        entry = doc("GLOSSARY.md").split("**Handoff**:", 1)[1].split("\n\n", 1)[0]
        for sense in ("- _Status_", "- _Keep reason_", "- _Batch kind_"):
            self.assertIn(sense, entry)
        self.assertEqual(doc("GLOSSARY.md").count("**Handoff**:"), 1)


class ProseScannerEdge(unittest.TestCase):
    """The audit reaches ai-slop-prose's scanner by its script path, read-only, and may run it without a prompt."""

    def test_allowed_tools_cover_the_prose_scanner_the_audit_runs(self):
        skill = doc("skills", "ai-slop-design", "SKILL.md")
        allowed = skill.split("allowed-tools:", 1)[1].split("\n", 1)[0]
        self.assertIn("Bash(python *scan.py --json *)", allowed)
        self.assertIn("scripts/scan.py --json <files>`", doc("skills", "ai-slop-design", "AUDIT.md"))

    def test_call_graph_names_the_script_path_and_read_only_json(self):
        adr = doc("docs", "adr", "0012-skills-reach-each-other-by-files-and-orchestrate.md")
        graph = adr.split("## Call graph", 1)[1].split("\n## ", 1)[0]
        edge = [line for line in graph.splitlines() if line.startswith("| ai-slop-design | ai-slop-prose |")][0]
        self.assertIn("`scripts/scan.py --json`", edge)
        self.assertIn("read-only JSON", edge)


class Usage(unittest.TestCase):
    def test_help_documents_reconcile_write(self):
        out = run("--help").stdout
        self.assertIn("reconcile FINDINGS HITS [--keep FILE] [--json] [--write]", out)
        self.assertIn("--write rewrites FINDINGS", out)

    def test_help_lists_every_subcommand_main_accepts(self):
        out = run("--help").stdout
        usage = " ".join(line for line in out.splitlines() if line.startswith("  designscan.py "))
        listed = set(re.findall(r"(?<![-\w])[a-z]+(?![-\w])", usage))
        for command in ("rules", "surfaces", "hits", "reconcile", "verdict", "learn", "audit", "label", "export"):
            self.assertIn(command, listed)
        self.assertIn("verdict --judged FINDINGS", out)


class Verdicts(unittest.TestCase):
    def test_every_resolved_hit_becomes_a_verdict(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(FIX, "slop.vue"), encoding="utf-8") as f:
                orig = write(d, "orig.vue", f.read())
            fixed = write(d, "page.vue", '<template>\n  <section>\n'
                                         '    <button :class="[\'bg-gradient-to-r from-violet-600 to-indigo-600\']">'
                                         'Start free trial →</button>\n'
                                         '    <p class="eyebrow">🔥 New</p>\n    <a href="#">Learn more</a>\n'
                                         '  </section>\n</template>\n')
            keep = write(d, "keep.tsv", "purple-gradient\tbg-gradient-to-r from-violet-600 to-indigo-600\tbrand\n"
                                        "emoji-icon\t🔥 New\tfp\n"
                                        "glued-arrow\tStart free trial →\thandoff\n")
            out = run("verdict", orig, fixed, "--keep", keep, env={"SUPAH_DESIGN_HOME": d})
            with open(os.path.join(d, "verdicts.tsv"), encoding="utf-8") as f:
                rows = [line.rstrip("\n").split("\t") for line in f][1:]
        self.assertEqual(out.returncode, 0, out.stderr)
        got = sorted((r[1], r[4], r[5].split("@")[0].strip()) for r in rows)  # the reason ends with the run id
        self.assertEqual(got, [("emoji-icon", "fp", "fp"), ("glued-arrow", "reflex", "handoff"),
                               ("purple-gradient", "chosen", "brand"), ("transition-all", "reflex", "")])
        self.assertIn("1 unresolved", out.stdout)


FINDINGS = """# Findings

### DS-001 · colour · status: open
Surface: /pricing
Hit: purple-gradient · `bg-gradient-to-r from-violet-600 to-indigo-600`
Where: page.vue:3
Scanned: a3f8d70
Fix: use the brand colour.

### DS-002 · copy · status: open
Hit: copy · Get started
Where: page.vue:5

### DS-003 · motion · status: rejected:kept
Hit: transition-all · `transition-all`
Where: page.vue:9
"""


class Learning(unittest.TestCase):
    def hit(self, d):
        path = write(d, "page.css", ".card { transition: all 0.3s ease; }\n")
        r, _ = scan(path)
        return path, next(h for h in r["hits"] if h["rule"] == "transition-all")

    def test_a_context_judged_fp_twice_is_kept_by_the_learned_model(self):
        with tempfile.TemporaryDirectory() as d:
            path, h = self.hit(d)
            with open(os.path.join(d, "verdicts.tsv"), "w", encoding="utf-8") as f:
                f.write("time\trule\tcategory\ttier\tlabel\treason\tsource\tfile\tmatch\tcontext\n")
                for _ in range(2):
                    f.write("\t".join(["2026-11-18T10:00:00", h["rule"], h["category"], h["tier"], "fp", "fp",
                                       "model", "page.css", h["match"], h["context"]]) + "\n")
            run("learn", env={"SUPAH_DESIGN_HOME": d})
            learned, _ = scan(path, env={"SUPAH_DESIGN_HOME": d, "SUPAH_DESIGN_NO_LEARN": ""})
            ignored, _ = scan(path, "--no-learn", env={"SUPAH_DESIGN_HOME": d, "SUPAH_DESIGN_NO_LEARN": ""})
        self.assertEqual(next(x for x in learned["hits"] if x["rule"] == "transition-all")["kept"], "learned:context")
        self.assertIsNone(next(x for x in ignored["hits"] if x["rule"] == "transition-all")["kept"])

    def test_an_audit_records_its_judgments_once(self):
        with tempfile.TemporaryDirectory() as d:
            findings = write(d, "findings.md", FINDINGS)
            keep = write(d, "keep.tsv", "emoji-icon\t\U0001F525 New\tfp\npure-black-white\t#000\tbrand\n")
            env = {"SUPAH_DESIGN_HOME": d}
            first = run("verdict", "--judged", findings, "--keep", keep, env=env)
            second = run("verdict", "--judged", findings, "--keep", keep, env=env)
            with open(os.path.join(d, "verdicts.tsv"), encoding="utf-8") as f:
                rows = [line.rstrip("\n").split("\t") for line in f][1:]
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(sorted((r[1], r[4]) for r in rows),
                         [("emoji-icon", "fp"), ("pure-black-white", "chosen"), ("purple-gradient", "reflex")])
        self.assertIn("recorded 0 verdicts", second.stdout)
        self.assertIn("purple-gradient/-: 1/30 verdicts", first.stdout)

    def test_usability_keep_lines_for_two_files_are_two_judgments(self):
        line = "nested-cards\t<Card> in <Card>\tcontent\t%s\n"
        with tempfile.TemporaryDirectory() as d:
            findings = write(d, "findings.md", "# Findings\n")
            keep = write(d, "keep.tsv", line % "app/a.tsx" + line % "app/b.tsx" + line % "app/b.tsx")
            for _ in range(2):
                run("verdict", "--judged", findings, "--keep", keep, env={"SUPAH_DESIGN_HOME": d})
            with open(os.path.join(d, "verdicts.tsv"), encoding="utf-8") as f:
                rows = [line.rstrip("\n").split("\t") for line in f][1:]
        self.assertEqual([(r[1], r[4], r[7]) for r in rows],
                         [("nested-cards", "chosen", "app/a.tsx"), ("nested-cards", "chosen", "app/b.tsx")])

    def test_a_status_with_spaces_does_not_swallow_the_next_finding(self):
        text = FINDINGS.replace("status: rejected:kept", "status: rejected:wontfix (#12)") + (
            "\n### DS-004 · motion · status: open\nHit: transition-all · `transition: all 0.3s ease`\nWhere: page.css:1\n")
        with tempfile.TemporaryDirectory() as d:
            findings = write(d, "findings.md", text)
            run("verdict", "--judged", findings, env={"SUPAH_DESIGN_HOME": d})
            with open(os.path.join(d, "verdicts.tsv"), encoding="utf-8") as f:
                rows = [line.rstrip("\n").split("\t") for line in f][1:]
        self.assertEqual(sorted((r[1], r[5].rpartition(":")[2]) for r in rows),
                         [("purple-gradient", "DS-001"), ("transition-all", "DS-004")])

    def test_a_handoff_keep_line_is_a_reflex_as_in_a_sweep(self):
        with tempfile.TemporaryDirectory() as d:
            findings = write(d, "findings.md", "# Findings\n")
            keep = write(d, "keep.tsv", "glued-arrow\tStart free trial \u2192\thandoff\n")
            run("verdict", "--judged", findings, "--keep", keep, env={"SUPAH_DESIGN_HOME": d})
            with open(os.path.join(d, "verdicts.tsv"), encoding="utf-8") as f:
                rows = [line.rstrip("\n").split("\t") for line in f][1:]
        self.assertEqual([(r[1], r[4]) for r in rows], [("glued-arrow", "reflex")])

    def test_a_sweep_after_the_audit_records_only_what_the_audit_did_not(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(FIX, "slop.vue"), encoding="utf-8") as f:
                orig = write(d, "orig.vue", f.read())
            fixed = write(d, "page.vue", "<template>\n  <section>\n    <p>Plain</p>\n  </section>\n</template>\n")
            env = {"SUPAH_DESIGN_HOME": os.path.join(d, "store")}
            run("verdict", "--judged", write(d, "findings.md", FINDINGS), env=env)
            first = run("verdict", orig, fixed, env=env)
            again = run("verdict", orig, fixed, env=env)
            with open(os.path.join(d, "store", "verdicts.tsv"), encoding="utf-8") as f:
                rules = [line.split("\t")[1] for line in f][1:]
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(rules.count("purple-gradient"), 1)
        self.assertIn("recorded 0 verdicts", again.stdout)

    def test_an_audit_in_one_project_does_not_hide_a_sweep_in_another(self):
        with tempfile.TemporaryDirectory() as d:
            env = {"SUPAH_DESIGN_HOME": os.path.join(d, "store")}
            for project in ("a", "b"):
                os.makedirs(os.path.join(d, project, ".git"))
            run("verdict", "--judged", write(os.path.join(d, "a"), "findings.md", FINDINGS), env=env)
            with open(os.path.join(FIX, "slop.vue"), encoding="utf-8") as f:
                orig = write(os.path.join(d, "b"), "orig.vue", f.read())
            fixed = write(os.path.join(d, "b"), "page.vue", "<template>\n  <p>Plain</p>\n</template>\n")
            out = run("verdict", orig, fixed, env=env)
            with open(os.path.join(d, "store", "verdicts.tsv"), encoding="utf-8") as f:
                rules = [line.split("\t")[1] for line in f][1:]
        self.assertEqual(rules.count("purple-gradient"), 2, out.stdout)

    def test_a_missing_findings_file_is_an_input_error(self):
        with tempfile.TemporaryDirectory() as d:
            out = run("verdict", "--judged", os.path.join(d, "nope.md"), env={"SUPAH_DESIGN_HOME": d})
        self.assertEqual(out.returncode, 2)
        self.assertNotIn("Traceback", out.stderr)

    def test_export_holds_counts_and_no_matches(self):
        with tempfile.TemporaryDirectory() as d:
            findings = write(d, "findings.md", FINDINGS)
            run("verdict", "--judged", findings, env={"SUPAH_DESIGN_HOME": d})
            out = os.path.join(d, "export.json")
            run("export", "--out", out, env={"SUPAH_DESIGN_HOME": d})
            with open(out, encoding="utf-8") as f:
                text = f.read()
        self.assertIn('"store": "design"', text)
        self.assertNotIn("violet", text)


class Calibration(unittest.TestCase):
    def test_calibrated_tier_overrides_the_designed_one(self):
        with tempfile.TemporaryDirectory() as d:
            path = write(d, "a.css", ".t { background-clip: text; }\n")
            cal = write(d, "cal.json", json.dumps({"rules": {"gradient-text": {"tier": "W"}}}))
            r, code = scan(path, env={"SUPAH_DESIGN_NO_CALIBRATION": "", "SUPAH_DESIGN_CALIBRATION": cal})
        self.assertEqual((code, r["hits"][0]["tier"]), (0, "W"))

    def test_every_rule_has_a_calibrated_entry(self):
        with open(os.path.join(ROOT, "skills", "ai-slop-design", "scripts", "designscan-calibration.json"),
                  encoding="utf-8") as f:
            calibrated = set(json.load(f)["rules"])
        listed = {line.split("|")[1].strip() for line in run("rules").stdout.splitlines()[2:]}
        self.assertEqual(listed, calibrated)

    def test_system_rules_keep_their_designed_tier_until_judged(self):
        # ADR 0021: archived single pages carry no design system, so the corpus cannot judge these rules
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import calibrate_design
        self.assertEqual(calibrate_design.precision_tier(0, 0, "M", "system"), "M")
        self.assertEqual(calibrate_design.precision_tier(0, 0, "M", "colour"), "W")
        self.assertEqual(calibrate_design.precision_tier(5, 10, "M", "system"), "W")
        with open(os.path.join(ROOT, "skills", "ai-slop-design", "scripts", "designscan-calibration.json"),
                  encoding="utf-8") as f:
            rules = json.load(f)["rules"]
        self.assertEqual({r: rules[r]["tier"] for r in ("bypass", "role-drift", "role-split")},
                         {"bypass": "M", "role-drift": "M", "role-split": "W"})

    def test_a_rule_judged_on_blade_components_alone_ships_at_w_with_its_counts_shown(self):
        # ADR 0028: one framework's sample never sets a tier alone
        with open(os.path.join(ROOT, "docs", "research", "2026-11-design-calibration-results.md"), encoding="utf-8") as f:
            rows = {line.split("|")[1].strip(): [c.strip() for c in line.split("|")[-3:-1]] for line in f if line.startswith("| ")}
        self.assertEqual(rows["tracked-caps"], ["not counted: 20/20", "W"])
        self.assertEqual(rows["low-contrast"], ["44/46", "S"])
        self.assertEqual(rows["near-black"], ["none judged", "W"])


CARDS = os.path.join(FIX, "cards")


class UsabilityCandidates(unittest.TestCase):
    """The two usability defects source can show, as candidates (ADR 0029)."""

    def fixture(self, name):
        r, code = scan(os.path.join(CARDS, name))
        return [(h["line"], h["rule"], h["match"]) for h in r["hits"] if h["category"] == "usability"], code

    def nested(self, name, text):
        with tempfile.TemporaryDirectory() as d:
            r, _ = scan(write(d, name, text))
        return [(h["line"], h["match"]) for h in r["hits"] if h["rule"] == "nested-cards"]

    def test_a_card_inside_a_card_names_both_in_every_syntax(self):
        for name, expected in (
                ("nested.tsx", [(9, "<Card> in <Card>"), (10, "<div rounded-md border p-4> in <Card>"),
                                (16, "<article rounded-lg border py-3> in <section rounded-xl shadow-sm p-6>"),
                                (20, "<Card.Root> in <section border-radius border padding>")] +
                               [(line, "<div rounded-lg border p-4> in <Card>") for line in (23, 26, 29)]),
                ("Nested.vue", [(5, "<div rounded-md border p-4> in <Card>"), (8, "<v-card> in <section .panel>"),
                                (11, "<div rounded-lg border p-4> in <Card>")]),
                ("Nested.svelte", [(8, "<div rounded-md border p-4> in <Card>")]),
                ("nested.blade.php", [(3, "<x-ui.card> in <x-card>"),
                                      (7, "<div rounded-md shadow p-4> in <div rounded-xl border p-6>"),
                                      (12, "<div .card> in <div .card>"),
                                      (16, "<div rounded-lg border p-4> in <x-card>")])):
            with self.subTest(name):
                hits, code = self.fixture(name)
                self.assertEqual(hits, [(line, "nested-cards", match) for line, match in expected])
                self.assertEqual(code, 0)  # tier W: a candidate leaves nothing to resolve

    def test_what_is_no_card_and_cards_side_by_side_give_no_hit(self):
        for name in ("not-nested.tsx", "NotNested.vue", "NotNested.svelte", "not-nested.blade.php"):
            with self.subTest(name):
                self.assertEqual(self.fixture(name)[0], [])

    def test_a_loop_that_repeats_a_card_of_short_values_names_them_in_every_syntax(self):
        for name, expected in (
                ("rows.tsx", [(6, "<Card> repeats title, owner, due"),
                              (17, "<div rounded-lg border p-4> repeats order.number, order.customer, formatMoney(order.total)"),
                              (28, "<Card> repeats user.name, user.role, user.lastSeen"),
                              (38, "<a rounded-lg border p-4> repeats invoice.number, invoice.date, invoice.total"),
                              (43, "<Link rounded-lg border p-4> repeats invoice.number, invoice.date, invoice.total"),
                              (48, "<Card> repeats o.number, o.status.label, o.total.value, o.date"),
                              (51, "<Card> repeats s.customer, s.plan.name, s.renewsOn, s.amount"),
                              (54, "<Card> repeats o.number, o.state.label, o.state.value, o.date, o.customer")]),
                ("Rows.vue", [(3, "<v-card> repeats order.number, order.customer, order.total"),
                              (9, "<div .user> repeats user.name, user.role, user.lastSeen"),
                              (13, "<router-link rounded-lg border p-4> repeats order.number, order.customer, order.total")]),
                ("Rows.svelte", [(6, "<div rounded-lg shadow p-4> repeats order.number, order.customer, order.total"),
                                 (16, "<a rounded-lg border p-4> repeats order.number, order.customer, order.total")]),
                ("rows.blade.php", [
                    (3, "<x-card> repeats $order->number, $order->customer->name, number_format($order->total, 2)"),
                    (14, "<div rounded-lg border p-4> repeats $user->name, $user->role, $user->last_seen"),
                    (22, "<a rounded-lg border p-4> repeats $order->number, $order->customer, $order->total")])):
            with self.subTest(name):
                hits, code = self.fixture(name)
                self.assertEqual(hits, [(line, "table-as-cards", match) for line, match in expected])
                self.assertEqual(code, 0)

    def test_a_record_with_badges_of_its_own_is_still_a_row_and_a_box_of_several_fields_still_a_card(self):
        with tempfile.TemporaryDirectory() as d:
            rows = scan(write(d, "a.tsx", "{users.map((u) => <Card key={u.id}>{u.name} {u.role} {u.team} "
                                          "{u.tags.map((tag) => <Badge key={tag}>{tag}</Badge>)}</Card>)}\n"))[0]["hits"]
        self.assertEqual([h["match"] for h in rows if h["rule"] == "table-as-cards"], ["<Card> repeats u.name, u.role, u.team"])
        for inside in ('<Input name="a" /> <Input name="b" />', '<h4>Step 1</h4> <Switch name="a" />',
                       '<input name="a" /> <button>Copy</button>', "<Button><Loader /> Save</Button> <p>Or later</p>"):
            with self.subTest(inside):
                self.assertEqual(self.nested("b.tsx", '<Card><div className="rounded-lg border p-4">%s</div></Card>\n' % inside),
                                 [(1, "<div rounded-lg border p-4> in <Card>")])

    def test_a_card_is_named_as_the_file_writes_it_and_a_description_is_no_short_value(self):
        card = ("@foreach ($areas as $area)\n<{{ $tag }} class=\"rounded-lg border p-4\">{{ $area['title'] }} <b>{{ $area->kind() }}</b>"
                " <i>{{ %s }}</i></{{ $tag }}>\n@endforeach\n")
        with tempfile.TemporaryDirectory() as d:
            hits = [[h["match"] for h in scan(write(d, "a.blade.php", card % value))[0]["hits"]]
                    for value in ("$area['count']", "$area['description']", "$area->description()", "$area->excerpt()")]
        self.assertEqual(hits, [["<{{ $tag }} rounded-lg border p-4> repeats $area['title'], $area->kind(), $area['count']"],
                                [], [], []])

    def test_images_prose_fixed_lists_inner_loops_and_the_phone_layout_of_a_table_give_no_hit(self):
        for name in ("not-rows.tsx", "NotRows.vue", "NotRows.svelte", "not-rows.blade.php"):
            with self.subTest(name):
                self.assertEqual(self.fixture(name)[0], [])

    def test_a_bad_page_gives_the_two_usability_hits_and_a_good_one_none(self):
        self.assertEqual(self.fixture("bad-page.tsx")[0], [
            (17, "nested-cards", "<div rounded-lg border p-4> in <Card>"),
            (17, "table-as-cards", "<div rounded-lg border p-4> repeats order.number, order.customer, order.placedOn, "
                                   "order.total, order.status")])
        self.assertEqual(self.fixture("good-page.tsx")[0], [])

    def test_both_rules_are_listed_at_tier_w_in_the_usability_category(self):
        listed = [line for line in run("rules").stdout.splitlines() if "| usability |" in line]
        self.assertEqual(listed, ["| nested-cards | usability | W |", "| table-as-cards | usability | W |"])


SYSTEMS = os.path.join(FIX, "systems")


def system_hits(*parts, rules_=("bypass", "role-drift", "role-split")):
    paths = [os.path.join(SYSTEMS, *p.split("/")) for p in parts]
    out = run("--json", *paths)
    return [(os.path.relpath(r["file"], SYSTEMS).replace("\\", "/"), h) for r in json.loads(out.stdout)
            for h in r["hits"] if h["rule"] in rules_]


class DesignSystem(unittest.TestCase):
    """ADR 0021: a file is compared with the nearest design system above it."""

    def test_a_raw_element_styled_where_the_system_has_its_component_is_a_bypass(self):
        hits = system_hits("shadcn/src/app/signup/page.tsx", rules_=("bypass",))
        self.assertEqual([(h["line"], h["tier"]) for _, h in hits], [(9, "M"), (15, "M")])
        self.assertEqual(hits[0][1]["match"], "<input> → Input (src/components/ui/input.tsx): "
                                              "border border-gray-300 h-12 rounded-full")
        self.assertTrue(hits[1][1]["match"].startswith("<a> → Button (src/components/ui/button.tsx)"))
        # a checkbox is no text field, and a button styled only as a text link sets no role value

    def test_a_value_outside_every_variant_of_the_component_is_drift(self):
        hits = system_hits("shadcn/src/app/signup/page.tsx", rules_=("role-drift",))
        self.assertEqual([(h["line"], h["match"]) for _, h in hits], [
            (11, "Input radius rounded-full (system: rounded-md)"),
            (14, "Button height h-12 (system: h-10 h-11 h-9 …)")])  # size="lg" with h-11 is a variant's own value

    def test_the_system_changing_itself_is_never_drift(self):
        self.assertEqual(system_hits("shadcn/src/components/ui/input.tsx", "shadcn/src/components/ui/button.tsx",
                                     "shadcn/src/components/ui/card.tsx"), [])

    def test_each_file_is_compared_with_the_nearest_system(self):
        hits = system_hits("monorepo/apps/web/app/page.tsx", "monorepo/apps/dashboard/app/page.tsx")
        self.assertEqual(sorted((f, h["match"]) for f, h in hits), [
            ("monorepo/apps/dashboard/app/page.tsx", "Button height h-12 (system: h-8)"),
            ("monorepo/apps/dashboard/app/page.tsx", "Button radius rounded-full (system: rounded-md)")])

    def test_stylesheet_values_are_compared_with_the_systems_css(self):
        hits = system_hits("vue/pages/index.vue", "vue/components/ui/Button.vue")
        self.assertEqual([(f, h["rule"], h["match"]) for f, h in hits], [
            ("vue/pages/index.vue", "role-drift", ".btn radius border-radius: 999px (system: border-radius: 6px)")])

    def test_without_a_system_a_role_split_across_files_is_counted(self):
        hits = system_hits("none/app/a/page.tsx", "none/app/b/page.tsx")
        self.assertEqual({(f, h["tier"], h["match"]) for f, h in hits}, {
            ("none/app/a/page.tsx", "W", "text field radius: rounded-full · rounded-md"),
            ("none/app/b/page.tsx", "W", "text field radius: rounded-full · rounded-md")})
        self.assertEqual(hits[0][1]["detail"], "text field radius: rounded-md 2 · rounded-full 1")
        self.assertEqual(system_hits("none/app/a/page.tsx"), [])  # one file holds one value: no split

    def test_the_audit_summary_counts_each_value_of_a_split_role(self):
        with tempfile.TemporaryDirectory() as d:
            inv, hits = os.path.join(d, "surfaces.json"), os.path.join(d, "hits.json")
            run("surfaces", os.path.join(SYSTEMS, "none"), "--out", inv)
            out = run("--surfaces", inv, "--out", hits)
        self.assertIn("role-split  2 files  text field radius: rounded-md 2 · rounded-full 1", out.stdout)

    def test_system_lists_each_roles_components_and_values(self):
        out = run("system", os.path.join(SYSTEMS, "shadcn", "src", "app"))
        self.assertEqual(out.returncode, 0)
        self.assertIn("design system: src/components/ui", out.stdout)
        self.assertIn("text field: Input (src/components/ui/input.tsx)", out.stdout)
        self.assertIn("radius rounded-md", out.stdout)
        self.assertIn("no component for: status label", out.stdout)
        data = json.loads(run("system", "--json", os.path.join(SYSTEMS, "shadcn")).stdout)
        self.assertEqual(data["roles"]["action"]["classes"]["button"]["height"], ["h-10", "h-11", "h-9", "py-2"])
        self.assertEqual(run("system", os.path.join(SYSTEMS, "none")).returncode, 1)

    def test_a_pascal_case_file_name_keeps_its_capitals_as_the_component_name(self):
        # TextField.tsx exports <TextField>, not <Textfield>; a page using <TextField> must match it
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "components", "ui"))
            os.makedirs(os.path.join(d, "app"))
            write(d, "package.json", "{}")
            write(d, os.path.join("components", "ui", "TextField.tsx"),
                  'export function TextField(p) { return <input className="h-10 rounded-md border" {...p} /> }\n')
            page = write(d, os.path.join("app", "page.tsx"),
                         'export default function P() { return <TextField className="rounded-full" /> }\n')
            out = run("system", d)
            hits = json.loads(run("--json", page).stdout)[0]["hits"]
        self.assertIn("text field: TextField (components/ui/TextField.tsx)", out.stdout)
        self.assertEqual([h["match"] for h in hits if h["rule"] == "role-drift"],
                         ["TextField radius rounded-full (system: rounded-md)"])

class TrackerWrites(unittest.TestCase):
    """Tracker writes happen in publish only; on the local route sweep, craft and fix also close a
    batch's issue file with `State: done`, since no pull request closes a file. Every place that
    states the invariant names that exception (spec #53, item 9)."""

    def test_design_states_the_local_route_exception_where_it_states_the_invariant(self):
        self.assertIn("Tracker writes happen in `publish` only, plus the pull request a several-batch `sweep` "
                      "offers at its end and, on the local route, the `State: done` line `sweep B<n>` and "
                      "`craft <surface>` write in a closed batch's issue file.", doc("skills", "ai-slop-design", "SKILL.md"))
        sweep = doc("skills", "ai-slop-design", "SWEEP.md")
        self.assertIn("A local issue file is the one exception", sweep)
        self.assertIn("the tracker untouched (on the local route, its issue file at `State: done`)", sweep)
        readme = doc("skills", "ai-slop-design", "README.md")
        self.assertIn("sweep never writes to the tracker, except on the local route, where it sets the batch's "
                      "issue file to `State: done`", readme)
        self.assertIn("`sweep` non scrive mai nel tracker, tranne sul percorso locale, dove imposta a "
                      "`State: done` il file della issue del lotto", readme)
        adr = doc("docs", "adr", "0015-design-audits-a-platform-by-surface-into-a-ledger.md")
        self.assertIn("never writes the tracker, except on the local route", adr)

    def test_audit_states_the_local_route_exception_where_it_states_the_invariant(self):
        self.assertIn("tracker writes in `publish` only, plus the pull request a several-batch `fix` offers at "
                      "its end and, on the local route, the `State: done` line `fix` writes in a fixed batch's "
                      "issue file.", doc("skills", "ai-slop-audit", "SKILL.md"))
        adr = doc("docs", "adr", "0016-plans-run-as-a-blocker-graph-on-worktrees-through-orchestrate.md")
        self.assertIn("nothing else is written to the tracker, except on the local route", adr)



if __name__ == "__main__":
    unittest.main()
