"""Cards for the usability rules of designscan.py: what is one, which card holds another, and which one a loop repeats
where a table would do. Stdlib only.

A card is a component named so, or a box with rounded corners, a border or shadow, and padding (USABILITY.md,
nested-cards). A box is read from its classes, its style attribute and the page's own <style>; a class set in another
file is not. Everything here is a candidate for the reader to judge.
"""
import bisect
import re
from collections import defaultdict

COMPONENT = re.compile(  # Card, Card.Root, UCard, ElCard, x-card, x-ui.card, flux:card, v-card: not CreditCard, an icon
    r"(?:Ui|UI|Base|App|Mat|Ion|El|[UVNAQB])?Card(?:\.Root)?\Z|(?:x-(?:[\w-]+(?:\.|::))*|flux:|(?:v|el|n|a|q|u|b|mat|ion|ui|app|base)-)card\Z")
PART = re.compile(r"card[-_.]?(?:header|head|body|content|footer|title|description|actions?|section|media|toolbar)", re.I)
# names, whole or as a word of a component's name: fields, buttons, badges, alerts, code, dialogs and menus
NO_CARD = set("""input textarea select field fieldset label textbox combobox checkbox radio switch picker editor dropzone
    button btn badge chip pill tag kbd alert toast callout banner code pre samp terminal dialog modal drawer sheet popover
    dropdown menu nav tooltip hover listbox command table thead tbody tr td th span summary option img svg video canvas
    iframe""".split())
CLASS_NO_CARD = re.compile(r"(?:alert|btn|button|badge|chip|pill|toast|callout|modal|dialog|dropdown|popover|tooltip|menu|"
                           r"input|form-control|code)(?:$|[-_])")
HIDDEN = re.compile(r"""<[^<>]*?\saria-hidden(?:\s*=\s*["'{]*true|(?=[\s/>]))""")  # what it holds is a picture of a page
ROLE = re.compile(r"""(?<![\w:.-])role\s*=\s*["']([\w-]+)""")
NO_CARD_ROLES = {"alert", "alertdialog", "button", "checkbox", "combobox", "dialog", "listbox", "menu", "menuitem",
                 "option", "radio", "status", "switch", "tab", "textbox", "tooltip"}
LINKS = {"a", "link"}
BLOCK = re.compile(r"(?:div|p|h[1-6]|ul|ol|dl|section|article|header|footer|figure|table)\Z")
LAYERS = {"dialog", "modal", "drawer", "sheet", "popover", "dropdown", "menu", "tooltip", "hover", "teleport", "portal"}
WORDS = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])")

BREAKPOINT = re.compile(r"(?:(?:max|min)-)?(?:sm|md|lg|xl|2xl):")  # another state, hover: or dark:, is not the box's look
ROUNDED = re.compile(r"rounded(?:-(?!none\Z|full\Z|[trblse]{1,2}(?:-|\Z)).+)?\Z")
EDGE = re.compile(r"(?:border(?:-[xy])?(?:-[1-9]|-\[\d.*\])?|ring(?:-[12])?|shadow(?:-(?:2xs|xs|sm|md|lg|xl|2xl|card|\[.+\]))?)\Z")
PADDING = re.compile(r"p([xytb]?)-(\d+(?:\.\d+)?|\[(\d+(?:\.\d+)?)(px|rem)\])\Z")
SIDE = re.compile(r"(w|h|size)-(\d+)\Z")
ALERT_TINT = re.compile(r"(?:bg|border)-(?:(?:red|rose|amber|yellow|orange|green|emerald|sky|blue)-\d{2,3}|"
                        r"(?:destructive|danger|warning|success|info|error)\b)")
LEAST_PADDING = 12  # pixels above and below the content; a button or a badge has less
LARGEST_TILE = 96  # pixels a side; a box that small holds an icon

CSS_RADIUS = re.compile(r"border-?radius\s*:\s*['\"]?(?!0(?:px)?\s*['\";,}]|50%|9{3,})", re.I)
CSS_EDGE = re.compile(r"(?<![\w-])(border|box-?shadow)\s*:\s*['\"]?(?!0\b|none\b)", re.I)
CSS_PADDING = re.compile(r"(?<![\w-])padding\s*:\s*['\"]?(\d*\.?\d+)(px|r?em)?", re.I)
STYLE = re.compile(r"""(?<![\w-]):?style\s*=\s*(?:\{\{(.{0,2000}?)\}\}|"([^"]*)"|'([^']*)')""", re.S)
# what a notice opens with: a turning icon, <GeneralIcon icon="ncAlertCircle">, or a tag named by a word of NOTICE_WORDS
# and nothing else than the words of an icon's or a sign's name, <Info />, <TriangleAlert />, <x-heroicon-o-information-circle />
NOTICE = re.compile(r"animate-spin|\bicon\s*=\s*[\"'][^\"']*(?:info|alert|warning|spinner|loader)", re.I)
TAG_NAME = re.compile(r"<([A-Za-z][\w.:-]*)")
NOTICE_WORDS = {"info", "information", "alert", "warning", "spinner", "loader", "loading"}
ICON_WORDS = set("""icon icons svg circle circled triangle square octagon diamond shield badge fill filled solid line outline
    outlined rounded sharp regular light bold duotone lucide tabler heroicon phosphor ios mdi indicator""".split())
ACTION, HEADING = re.compile(r"button\Z|btn\Z", re.I), re.compile(r"h[1-6]\Z")
FIELDS = {"input", "textarea", "select", "checkbox", "switch", "toggle", "radio", "combobox"}
ONE_CLASS = re.compile(r"\.([A-Za-z_][\w-]*)\Z")

MOST_FIELD_TEXTS = 2  # in a box around one field: its label and a line of help
MOST_BESIDE_FACT = 1  # values of a tile beside a label and its value: the period, the change
LEAST_VALUES = 3  # short values that make a repeated card a record: this project's choice, no source gives a number
MAX_INSIDE = 200  # elements read in a link or a box to say what it is
MAX_VALUES = 50  # of an element, kept for the ones around it
MAX_WRAPPERS = 4  # elements around the card that a loop repeats, each with nothing else in it: <li><a><Card>
IMAGES = {"img", "image", "picture", "photo", "thumbnail", "thumb", "cover", "avatar", "video", "poster", "gallery"}
IMAGE_STYLE = re.compile(r"background-?image|bg-\[(?:image:)?url", re.I)
PHONE_ONLY = re.compile(r"(?:sm|md|lg|xl|2xl):hidden\Z")  # a table takes over on a wider screen
PHONE_SHOWN = re.compile(r"max-(?:sm|md|lg|xl|2xl):(?:block|grid|flex)\Z")  # with hidden, the same thing
LONG_TEXT = {"prose", "whitespace-pre-wrap", "whitespace-pre-line"}
# what a card may repeat in itself and still be one record
INLINE = {"badge", "chip", "pill", "tag", "span", "icon", "avatar", "a", "link", "button", "btn", "option", "b", "i", "em",
          "strong", "code", "kbd", "small", "time", "label"}
BRACES = re.compile(r"\$?(?:\{\{\{?|\{!!|\{)\s*(.*?)\s*(?:\}\}\}?|!!\}|\})\Z", re.S)
# an expression that shows no value of a record: a translated label, the element's content, markup
NO_VALUE = re.compile(r"""(?:(?:\$?tc?|i18n\.t|__|_|trans|@lang)\(\s*(?:"[^"]*"|'[^']*')\s*\)|(?:props\.)?children|"""
                      r"""\$\w*slot|@(?:html|lang|json|include|icon)\b.*|[\w$.]*\bicons\.\w+|[\w$.>-]*(?:\.|->)icon|"""
                      r"""[^?]*?(?:[!=]==?|>)\s*1\s*\?\s*(?:"[^"]*"|'[^']*')\s*:\s*(?:"[^"]*"|'[^']*'))\Z""", re.I | re.S)
ERROR = re.compile(r"\berrors?\b", re.I)
MEMBER = re.compile(r"[\w\])](?:\??\.|->)\w|\w\[['\"]")  # order.total, $order->total, $order['total']: a value of a record
OF_RECORD = r"(?:^|[.>'\"])\w*(?:%s)\b(?!\s*(?:\??\.|->))"
LONG = re.compile(OF_RECORD % "description|desc", re.I)
PROSE = re.compile(OF_RECORD % "excerpt|content|abstract|summary|answer|quote|testimonial|biography|bio|body", re.I)
# cards that are no records though they repeat short values: the plans one can buy, and facts of one thing as tiles
PLAN = re.compile(r"(?<![^\W_])(?<!\.)(?<!->)(?:plan|offer|tier)(?:s|card|item)?(?:\??\.|->|\[)", re.I)  # no record's plan
PRICE = re.compile(r"price|amount|cost", re.I)
LABEL, VALUE = (re.compile(r"([\w$]+(?:(?:\??\.|->)[\w$]+|\[[^\[\]]*\])*?)(?:\??\.|->|\[['\"])%s\b" % name)
                for name in ("label", "value"))
FIXED_LIST = re.compile(  # const plans = [{…   const steps = ref<Step[]>([{…   $stats = [[…
    r"(?:\b(?:const|let|var)\s+|\$)([\w$]+)\b(?:\{[^{}\n=]{0,200}\}|[^=\n;{]){0,80}=\s*(?:(?:ref|shallowRef|reactive|\$state)(?:<[^()\n]{0,80}>)?\(\s*)?"
    r"\[\s*[^\s\].]")


def nested(judge):
    """(offset, match) for each card in a card of a Judge's page, once for the cards of one card that look alike."""
    around, seen = {}, set()  # a node -> the card its content is in
    for node in judge.nodes:  # an element comes before what it holds
        # an attribute's element (fallback={<Card />}) shows where the component puts it, not in the component's box
        outer = around.get(node.parent.parent if node.slot else node.parent)
        look = judge.card(node)
        if look and outer and (outer, look) not in seen and not judge.aside(node):
            seen.add((outer, look))
            yield node.start, "%s in %s" % (look, judge.card(outer))
        around[node] = None if judge.layer(node) else node if look and node.end else outer


def rows(judge):
    """(offset, match) for each card of a Judge's page that a loop repeats with at least LEAST_VALUES short values. A
    list written in the file has a known length, a list hidden from some width on is what a table becomes on a phone,
    and a card with an image, long text, a table or list of its own or a radio button is browsed, read or picked: none
    is a hit."""
    nodes, text = judge.nodes, judge.text
    holds, shown, unlike, phone_only = defaultdict(list), {}, set(), set()
    for node in nodes:
        if node.parent in phone_only or _phone_only(node.tokens):
            phone_only.add(node)
    for node in reversed(nodes):  # what an element holds comes before it
        values = node.values + [v for child in reversed(holds[node]) if child.loop is None for v in shown[child]]
        shown[node] = values[:MAX_VALUES]
        words = _words(node.name)
        if words & (IMAGES | {"table", "radio"}) or node.tokens & LONG_TEXT or \
                IMAGE_STYLE.search(text, node.start, node.open_end) or \
                any(child in unlike or child.loop is not None and not _words(child.name) & INLINE for child in holds[node]):
            unlike.add(node)
        if not node.slot:
            holds[node.parent].append(node)
    fixed = {m.group(1) for m in FIXED_LIST.finditer(text)}
    for node in nodes:
        if node.loop is None or node.loop.literal or node.loop.name.lstrip("$") in fixed or node in phone_only:
            continue
        card = _repeated_card(node, holds, judge)
        if card and card not in unlike and card not in phone_only:
            values = _short_values(text, shown[card])
            if len(values) >= LEAST_VALUES and not _plan_or_fact(values):
                yield card.start, "%s repeats %s" % (judge.card(card), ", ".join(values))


def _repeated_card(node, holds, judge):
    """The card that a loop repeats: the element it repeats, or the only one in it."""
    for _ in range(MAX_WRAPPERS):
        if judge.card(node):
            return node
        if len(holds[node]) != 1 or holds[node][0].loop is not None:
            return None
        node = holds[node][0]
    return None


def _phone_only(tokens):
    return any(map(PHONE_ONLY.match, tokens)) or "hidden" in tokens and any(map(PHONE_SHOWN.match, tokens))


def _plan_or_fact(values):
    """True for the values of a plan with its price, or of a tile that shows a label with its value and little more."""
    if any(map(PLAN.search, values)) and any(map(PRICE.search, values)):
        return True
    labels, facts = ([{m.group(1) for m in of.finditer(value)} for value in values] for of in (LABEL, VALUE))
    both = set().union(*labels) & set().union(*facts)  # the objects that show their label and their value
    return bool(both) and sum(not both & (label | fact) for label, fact in zip(labels, facts)) <= MOST_BESIDE_FACT


def _short_values(text, spans):
    """The expressions of the values at spans, each once; none when one of them is prose."""
    found = {}
    for start, end in sorted(spans):
        source = text[start:end]
        braces = BRACES.match(source)
        source = " ".join((braces.group(1) if braces else source).split())
        if PROSE.search(source):
            return []
        if source and not NO_VALUE.match(source) and not LONG.search(source):
            found[source] = None
    return list(found)


class Judge:
    """Says which elements of a page are cards. nodes: outline.read()'s. blocks: the (offset, selector, body) of the
    page's own stylesheet."""

    def __init__(self, nodes, text, blocks):
        self.text, self.looks, self.pictures = text, {}, set()
        for node in nodes:
            if node.parent in self.pictures or HIDDEN.match(text, node.start):
                self.pictures.add(node)
        self.with_blocks = {node.parent for node in nodes if BLOCK.match(node.name)}
        self.nodes, self.starts, self.first = nodes, [node.start for node in nodes], {}  # an element -> the first in it
        for node in nodes:
            if not node.slot:
                self.first.setdefault(node.parent, node)
        self.boxes = {m.group(1) for _, selector, body in blocks if _css_box(body)
                      for m in map(ONE_CLASS.match, re.split(r"\s*,\s*", selector)) if m}

    def card(self, node):
        """How a card is printed, `<Card>` or `<div rounded-lg border p-4>`, or None."""
        if node not in self.looks:
            self.looks[node] = self._look(node)
        return self.looks[node]

    def _name(self, node):
        return self.text[node.start + 1:node.start + 1 + len(node.name)]  # `{{ $tag }}`, a filler in node.name

    def _look(self, node):
        name = self._name(node)
        if node in self.pictures:
            return None
        if COMPONENT.match(name):
            return "<%s>" % name
        if not node.name or self._is_other(node):
            return None
        named = "card" if "card" in node.tokens else next(iter(sorted(node.tokens & self.boxes)), None)
        if named:
            return "<%s .%s>" % (name, named)
        look = _class_box(node.classes)
        if not look:
            style = STYLE.search(self.text, node.start, node.open_end)
            look = style and _css_box(next(g for g in style.groups() if g is not None))
        return look and "<%s %s>" % (name, look)

    def _is_other(self, node):
        """True for an element that is something else than a card, whatever it looks like."""
        role, words = ROLE.search(self.text, node.start, node.open_end), _words(node.name)
        if words & LINKS and node not in self.with_blocks and not self._shows_record(node):
            return True  # a link around a few words is a button
        return bool(words & NO_CARD or PART.search(node.name) or role and role.group(1) in NO_CARD_ROLES) \
            or any(CLASS_NO_CARD.match(t) or PART.match(t) or t in ("absolute", "fixed", "font-mono")
                   for t in node.tokens) or self._is_panel(node)

    def _inside(self, node):
        """The first MAX_INSIDE elements that node holds."""
        first = bisect.bisect_right(self.starts, node.start)
        return self.nodes[first:min(bisect.bisect_left(self.starts, node.end or 0), first + MAX_INSIDE)]

    def _shows_record(self, node):
        """True when node shows the values of a record, each set apart, and not in one run of text; an entry of a
        navigation is a way to a page, whatever it shows."""
        if any(up.name == "nav" for up in node.above()):
            return False
        inside = self._inside(node)
        return sum(bool(inner.texts) for inner in (node, *inside)) > 1 and \
            len(_short_values(self.text, [v for inner in (node, *inside) for v in inner.values])) >= LEAST_VALUES

    def _is_field(self, node):
        """True for a box around one field, its label and a line of help; what is wrong with the entry comes on top."""
        inside = self._inside(node)
        fields = [inner for inner in inside if _words(inner.name) & FIELDS]
        if len(fields) != 1 or any(ACTION.search(inner.name) or HEADING.match(inner.name) for inner in inside):
            return False
        texts, spans, read_to = 0, [], 0
        for inner in (node, *inside):
            if inner.start < read_to or inner.values and all(ERROR.search(self.text, a, b) for a, b in inner.values):
                continue
            texts += inner.texts
            spans += inner.values
            if inner is fields[0] or inner.texts and inner is not node:  # an option of it, a link in the line of help
                read_to = inner.end or 0
        return texts <= MOST_FIELD_TEXTS and sum(bool(MEMBER.search(v)) for v in _short_values(self.text, spans)) <= 1

    def _opens_with_notice(self, first):
        """True when the opening tag of the first element in a box, or one in it, is the icon of a notice."""
        return bool(NOTICE.search(self.text, first.start, first.open_end)) or any(
            words & NOTICE_WORDS and all(w in NOTICE_WORDS | ICON_WORDS or len(w) < 3 for w in words)
            for words in map(_words, TAG_NAME.findall(self.text, first.start, first.open_end)))

    def _is_panel(self, node):
        """True for the panel of a dialog, a box straight in the layer that covers the page."""
        return any({"fixed", "inset-0"} <= up.tokens for up in list(node.above(3))[1:])

    def aside(self, node):
        """True for a box that no loop repeats around one text, one field with its label or a notice that opens with its
        icon."""
        if node.loop is not None or COMPONENT.match(self._name(node)):
            return False
        first = self.first.get(node)
        if not first:
            return True
        while first in self.first and not ACTION.search(first.name):
            first = self.first[first]
        return self._is_field(node) or self._opens_with_notice(first)

    def layer(self, node):
        """True when the element's content lies over the page: it is not in the card around it."""
        role = ROLE.search(self.text, node.start, node.open_end)
        return bool(_words(node.name) & LAYERS or role and role.group(1) in ("dialog", "alertdialog", "menu", "listbox")) \
            or bool(node.tokens & {"absolute", "fixed"})


def _words(name):
    return {w.lower() for w in WORDS.findall(name)}


def _base(token):
    """A class without the width it starts at, or "" when it styles a state."""
    token = BREAKPOINT.sub("", token.strip("!"))
    return "" if ":" in token else token


def _class_box(classes):
    """The classes that make an element a box, `rounded-lg border p-4`, or None."""
    tokens = [t for value in classes for t in map(_base, value.split()) if t]
    rounded, edge = next(filter(ROUNDED.match, tokens), None), next(filter(EDGE.match, tokens), None)
    if not rounded or not edge or "border-dashed" in tokens:  # a dashed box takes a file or says there is nothing
        return None
    padding = next((t for t in tokens for m in [PADDING.match(t)] if m and m.group(1) != "x" and _pixels(m) >= LEAST_PADDING), None)
    sides = {m.group(1): int(m.group(2)) * 4 for m in map(SIDE.match, tokens) if m}
    tile = max(sides.get("w", 999), sides.get("h", 999)) <= LARGEST_TILE or sides.get("size", 999) <= LARGEST_TILE
    tinted = any(ALERT_TINT.match(t) for value in classes if any(map(ROUNDED.match, value.split())) for t in value.split())
    return None if not padding or tile or tinted else " ".join((rounded, edge, padding))


def _pixels(m):
    """The pixels of a padding class."""
    return float(m.group(3)) * (16 if m.group(4) == "rem" else 1) if m.group(3) else float(m.group(2)) * 4


def _css_box(body):
    """The properties that make a box of a rule or a style, `border-radius border padding`, or None."""
    edge, padding = CSS_EDGE.search(body), CSS_PADDING.search(body)
    if not CSS_RADIUS.search(body) or not edge or not padding:
        return None
    pixels = float(padding.group(1)) * (16 if (padding.group(2) or "").endswith("em") else 1)
    edge = "border" if edge.group(1).lower() == "border" else "box-shadow"
    return "border-radius %s padding" % edge if pixels >= LEAST_PADDING else None
