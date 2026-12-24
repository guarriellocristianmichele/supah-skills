"""The singular and the plural of an English word as Laravel makes them, for the parameter of a resource's route and
for the address Filament gives a resource, and a name written with dashes. Stdlib only.

The rules of the first two are those of doctrine/inflector 2 (MIT licence), which Laravel's Str::singular and Str::plural call, in its
order: a word that is the same in both, an irregular one, then the first pattern that fits.
"""
import re

UNCOUNTED = r"""\w+media|advice|aircraft|amoyese|art|audio|baggage|bison|borghese|bream|breeches|britches|
    buffalo|butter|cantus|carp|cattle|chassis|clippers|clothing|coal|cod|coitus|compensation|congoese|contretemps|
    coreopsis|corps|cotton|data|debris|deer|diabetes|djinn|education|eland|elk|emoji|equipment|evidence|faroese|
    feedback|fish|flounder|flour|foochowese|food|furniture|gallows|genevese|genoese|gilbertese|gold|headquarters|
    herpes|hijinks|homework|hottentotese|impatience|information|innings|jackanapes|jeans|jedi|kin|kiplingese|
    knowledge|kongoese|leather|love|lucchese|luggage|mackerel|maltese|management|metadata|mews|money|moose|mumps|
    music|nankingese|news|nexus|niasese|nutrition|offspring|oil|patience|pekingese|piedmontese|pincers|pistoiese|
    plankton|pliers|pokemon|police|polish|portuguese|proceedings|progress|rabies|rain|research|rhinoceros|rice|
    salmon|sand|sarawakese|scissors|sea[- ]bass|series|shavese|shears|sheep|siemens|silk|sms|soap|social\ media|spam|
    species|staff|sugar|swine|talent|toothpaste|traffic|travel|trousers|trout|tuna|us|vermontese|vinegar|weather|
    wenchowese|wheat|whiting|wildebeest|wood|wool|yengeese"""
SAME = re.compile(r"""^(?:%s|.*ss|clothes|fascia|fuchsia|galleria|mafia|militia|pants|
    petunia|sepia|trivia|utopia)$""" % UNCOUNTED, re.I | re.X)
SAME_IN_PLURAL = re.compile(r"^(?:%s|people|media|trivia|\w+ware|recommended|related)$" % UNCOUNTED, re.I | re.X)

# plural:singular
IRREGULAR = dict(pair.split(":") for pair in """abuses:abuse algae:alga atlases:atlas avalanches:avalanche axes:axe
    beefs:beef blouses:blouse brothers:brother brownies:brownie caches:cache cafes:cafe canvases:canvas caves:cave
    chateaux:chateau children:child cookies:cookie corpuses:corpus cows:cow criteria:criterion curricula:curriculum
    curves:curve demos:demo dice:die dominoes:domino echoes:echo emphases:emphasis epochs:epoch foes:foe feet:foot
    fungi:fungus ganglions:ganglion gases:gas genies:genie genera:genus geese:goose graffiti:graffito graves:grave
    hippopotami:hippopotamus hoaxes:hoax hoofs:hoof humans:human irises:iris larvae:larva leaves:leaf lenses:lens
    loaves:loaf men:man media:medium memoranda:memorandum monies:money mongooses:mongoose mottoes:motto moves:move
    mythoi:mythos neuroses:neurosis niches:niche niveaux:niveau nuclei:nucleus numina:numen nurseries:nursery
    oases:oasis occiputs:occiput octopuses:octopus opuses:opus oxen:ox passersby:passerby penises:penis people:person
    plateaux:plateau runners-up:runner-up safes:safe saves:save sexes:sex sieves:sieve soliloquies:soliloquy
    sons-in-law:son-in-law stadiums:stadium syllabi:syllabus testes:testis thieves:thief teeth:tooth
    tornadoes:tornado trilbys:trilby turfs:turf valves:valve volcanoes:volcano waves:wave zombies:zombie""".split())
PLURALS = {one: many for many, one in IRREGULAR.items()}

PATTERNS = [(re.compile(pattern, re.I), singular) for pattern, singular in (
    (r"(s)tatuses$", r"\1tatus"), (r"(s)tatus$", r"\1tatus"), (r"(c)ampus$", r"\1ampus"), (r"^(.*)(menu)s$", r"\1\2"),
    (r"(quiz)zes$", r"\1"), (r"(matr)ices$", r"\1ix"), (r"(vert|ind)ices$", r"\1ex"), (r"^(ox)en", r"\1"),
    (r"(alias)(es)*$", r"\1"), (r"(buffal|her|potat|tomat|volcan)oes$", r"\1o"),
    (r"(alumn|bacill|cact|foc|fung|nucle|radi|stimul|syllab|termin|viri?)i$", r"\1us"), (r"([ftw]ax)es", r"\1"),
    (r"(analys|ax|cris|test|thes)es$", r"\1is"), (r"(shoe|slave)s$", r"\1"), (r"(o)es$", r"\1"),
    (r"ouses$", "ouse"), (r"([^a])uses$", r"\1us"), (r"([m|l])ice$", r"\1ouse"), (r"(x|ch|ss|sh)es$", r"\1"),
    (r"(m)ovies$", r"\1ovie"), (r"(s)eries$", r"\1eries"), (r"([^aeiouy]|qu)ies$", r"\1y"), (r"([lr])ves$", r"\1f"),
    (r"(tive)s$", r"\1"), (r"(hive)s$", r"\1"), (r"(drive)s$", r"\1"), (r"(dive)s$", r"\1"), (r"(olive)s$", r"\1"),
    (r"([^fo])ves$", r"\1fe"), (r"(^analy)ses$", r"\1sis"),
    (r"(analy|diagno|^ba|(p)arenthe|(p)rogno|(s)ynop|(t)he)ses$", r"\1\2sis"), (r"(tax)a$", r"\1on"),
    (r"(c)riteria$", r"\1riterion"), (r"([ti])a(?<!regatta)$", r"\1um"), (r"(p)eople$", r"\1erson"),
    (r"(m)en$", r"\1an"), (r"(c)hildren$", r"\1hild"), (r"(f)eet$", r"\1oot"), (r"(n)ews$", r"\1ews"),
    (r"eaus$", "eau"), (r"^tights$", "tights"), (r"^shorts$", "shorts"), (r"s$", ""))]
PLURAL_PATTERNS = [(re.compile(pattern, re.I), plural) for pattern, plural in (
    (r"(s)tatus$", r"\1tatuses"), (r"(quiz)$", r"\1zes"), (r"^(ox)$", r"\1en"), (r"([m|l])ouse$", r"\1ice"),
    (r"(matr|vert|ind)(ix|ex)$", r"\1ices"), (r"(x|ch|ss|sh)$", r"\1es"), (r"([^aeiouy]|qu)y$", r"\1ies"),
    (r"(hive|gulf)$", r"\1s"), (r"(?:([^f])fe|([lr])f)$", r"\1\2ves"), (r"sis$", "ses"), (r"([ti])um$", r"\1a"),
    (r"(tax)on$", r"\1a"), (r"(c)riterion$", r"\1riteria"), (r"(p)erson$", r"\1eople"), (r"(m)an$", r"\1en"),
    (r"(c)hild$", r"\1hildren"), (r"(f)oot$", r"\1eet"), (r"(buffal|her|potat|tomat|volcan)o$", r"\1oes"),
    (r"(alumn|bacill|cact|foc|fung|nucle|radi|stimul|syllab|termin|vir)us$", r"\1i"), (r"us$", "uses"),
    (r"(alias)$", r"\1es"), (r"(analys|ax|cris|test|thes)is$", r"\1es"), (r"s$", "s"), (r"$", "s"))]
WORD_START = re.compile(r"(?<=.)(?=[A-Z])")
CASES = (str.lower, str.upper, lambda s: s[:1].upper() + s[1:])


def singular(word):
    return _turned(word, SAME, IRREGULAR, PATTERNS)


def plural(word):
    """The plural, in the letter case of the word when that is all lower, all upper or a capital first."""
    found = _turned(word, SAME_IN_PLURAL, PLURALS, PLURAL_PATTERNS)
    return found if found == word else next((case(found) for case in CASES if case(word) == word), found)


def plural_studly(words):
    """The plural of the last of some WordsWrittenTogether."""
    last = max((i for i in range(1, len(words)) if "A" <= words[i] <= "Z"), default=0)
    return words[:last] + plural(words[last:])


def kebab(name, joint="-"):
    """OrderLine is order-line, SMS is s-m-s."""
    return WORD_START.sub(joint, name).lower()


def _turned(word, same, irregular, patterns):
    if not word or same.match(word):
        return word
    if word.lower() in irregular:
        found = irregular[word.lower()]
        return found if word[0].islower() else found[0].upper() + found[1:]
    pattern, replacement = next(((p, r) for p, r in patterns if p.search(word)), (None, ""))
    return pattern.sub(replacement, word) if pattern else word
