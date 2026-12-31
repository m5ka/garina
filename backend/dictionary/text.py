"""Text helpers: search normalisation and parsing of spreadsheet gloss lines."""

import re
import unicodedata
from dataclasses import dataclass, field

_SPECIAL = str.maketrans({"æ": "ae", "Æ": "ae", "ø": "o", "þ": "th", "ð": "d", "ß": "ss", "·": ""})


def normalise(value: str) -> str:
    """Lower-case and strip diacritics so that “bags” finds “bāgs”."""
    value = (value or "").translate(_SPECIAL)
    decomposed = unicodedata.normalize("NFKD", value)
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", stripped).strip().lower()


# In step with what frontend/src/lib/sentence.js shows as bold and italics. Only pairs right beside
# the words count: the asterisk of a reconstruction (*éowine) stays.
_MARKS = re.compile(r"(?<!\\)(\*{1,3})(?=[^\s*])([^*]*[^\s*\\])\1|(?<![\w\\])(_{1,3})(?=[^\s_])([^_]*[^\s_\\])\3(?!\w)")


def without_marks(text: str) -> str:
    """A meaning without the marks of its **bold** and *italics*, for searching and comparing."""
    text = text or ""
    while (bare := _MARKS.sub(lambda m: m[2] or m[4], text)) != text:  # one may stand in the other
        text = bare
    return re.sub(r"\\([*_])", r"\1", text)


# ---------------------------------------------------------------------------
# Headword forms (affix notation)
# ---------------------------------------------------------------------------

_COMMA_OUTSIDE_BRACES = re.compile(r",\s*(?![^{]*\})")


def split_forms(cell: str) -> list[str]:
    """“-is, -i\n-us, -u” → ["-is", "-i", "-us", "-u"]; commas inside {…} are kept."""
    forms = []
    for line in (cell or "").splitlines():
        forms += [f.strip() for f in _COMMA_OUTSIDE_BRACES.split(line) if f.strip()]
    return forms


_GROUP = re.compile(r"\(([^()]*)\)|\{([^{}]*)\}")
MAX_PARTIAL_FORMS = 64


def expand_form(form: str, limit: int = 32) -> list[str]:
    """Spell out affix notation: “-(i)kas” → -ikas, -kas; “-{t,d}am” → -tam, -dam.

    The stem-joining dot (“-an·”) is dropped. Forms using placeholders such as “V̄” are
    returned as they are. Groups are resolved one at a time, left to right, merging identical
    partial results at each step, so the work stays small however many groups a form has; a
    form with too many genuinely different spellings is returned unexpanded.
    """
    form = form.replace("·", "").strip()
    if not form:
        return []
    pending = [form]
    while True:
        step: list[str] = []
        expanded = False
        for f in pending:
            match = _GROUP.search(f)
            if not match:
                options = [f]
            else:
                expanded = True
                head, tail = f[: match.start()], f[match.end():]
                if match.group(1) is not None:
                    choices = [match.group(1), ""]
                else:
                    choices = [o.strip() for o in match.group(2).split(",")]
                options = [head + c + tail for c in choices]
            for o in options:
                if o not in step:
                    step.append(o)
        if len(step) > MAX_PARTIAL_FORMS:
            return [form]
        pending = step
        if not expanded:
            return pending[:limit]


def headword_sort_key(headword: str) -> str:
    """Accent-free and without affix hyphens: -tis sorts under t, eti- under e."""
    first = (expand_form(headword) or [headword])[0]
    return normalise(first).strip("- ") or normalise(headword)


def headword_search_text(headword: str, forms=()) -> str:
    """Everything a search should find the entry by: headword, other forms, their spellings."""
    keys: list[str] = []
    for form in [headword, *forms]:
        for variant in [form, *expand_form(form)]:
            key = normalise(variant)
            if key and key not in keys:
                keys.append(key)
    return ", ".join(keys)  # separate items, so an exact other form ranks like an exact headword


def _is_emoji_token(token: str) -> bool:
    """An emoji token contains no letters and at least one non-ASCII symbol."""
    if not token:
        return False
    has_symbol = False
    for ch in token:
        cat = unicodedata.category(ch)
        if cat.startswith("L"):
            return False
        if ord(ch) > 127:
            has_symbol = True
    return has_symbol


# --- Label vocabulary -------------------------------------------------------

PERIOD_WORDS = {
    "classical": "classical",
    "biblical": "biblical",
    "medieval": "medieval",
    "mediaeval": "medieval",
    "mediæval": "medieval",
    "neo": "neo",
}

# Words in a gloss's leading “(…)” that describe a subject area. They become tags.
TOPIC_WORDS = {
    "alchemy", "anatomy", "astronomy", "biology", "botany", "buddhism", "calendar", "chemistry",
    "computing", "cryptography", "cuisine", "cytology", "economics", "electricity", "geometry",
    "grammar", "law", "linguistics", "literature", "mathematics", "medicine", "military", "music",
    "nature", "optics", "philosophy", "photography", "physics", "politics", "psychology",
    "religion", "science", "sexuality", "sociology", "transport", "virtualisation", "zoology",
}

LABEL_KINDS = {
    "register": {
        "poetic", "colloquial", "vulgar", "formal", "archaic", "dated", "somewhat dated", "rare",
        "humorous", "honorific", "coll", "euphemistic", "idiomatic", "uncommon", "monastic",
        "religious", "medical", "late", "hypocoristic", "onomastic",
    },
    "connotation": {"derogatory", "offensive", "often derogatory", "derisive", "negative"},
    "grammar": {
        "relative", "reflexive", "determiner", "interrogative", "pl only", "plural only", "plural",
        "pl", "du", "dual", "sg", "attributive", "with possessive", "emphatic", "postposition",
        "discourse", "only negative", "comp. corr.", "collective",
    },
    "variety": {
        "glatesian", "glatesian hellenism", "glatēs", "eastern", "alternative", "dialectal",
        "crosslinguistic", "wight", "gallic", "noric", "roman", "eastern trade",
    },
    "sense": {
        "by extension", "figurative", "figuratively", "especially", "specifically", "of genitals",
    },
}


def label_kind(name: str) -> str:
    for kind, words in LABEL_KINDS.items():
        if name in words:
            return kind
    if name.startswith(("of ", "made of")):
        return "sense"
    return "other"


@dataclass
class ParsedGloss:
    emoji: str = ""
    text: str = ""
    note: str = ""
    labels: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    period: str | None = None  # explicit period slug from a (neo)/(medieval)/… label
    depth: int = 0
    children: list["ParsedGloss"] = field(default_factory=list)


_LEADING_PAREN = re.compile(r"^\(([^()]*)\)\s*")
_TRAILING_TOPIC = re.compile(r"\s*\(([^()]*)\)\s*$")


def _split_label_parts(inner: str) -> list[str]:
    return [p.strip() for p in re.split(r"[,;]", inner) if p.strip()]


def parse_gloss_line(line: str) -> ParsedGloss:
    stripped = line.rstrip()
    indent = len(stripped) - len(stripped.lstrip())
    body = stripped.strip()
    g = ParsedGloss(depth=indent)

    first, _, rest = body.partition(" ")
    if _is_emoji_token(first):
        g.emoji, body = first, rest.strip()

    # Leading “(poetic, neo) …” labels.
    m = _LEADING_PAREN.match(body)
    if m and body[m.end():].strip():
        parts = _split_label_parts(m.group(1))
        # Only treat as labels if every part looks like a label/period/topic,
        # otherwise it is part of the meaning, e.g. “(chewing) gum”.
        known = [p for p in parts if p in PERIOD_WORDS or p in TOPIC_WORDS or label_kind(p) != "other"]
        looks_like_labels = len(known) == len(parts) or len(parts) > 1 or _is_label_shaped(parts)
        if looks_like_labels:
            body = body[m.end():]
            for part in parts:
                if part in PERIOD_WORDS:
                    g.period = PERIOD_WORDS[part]
                elif part in TOPIC_WORDS:
                    g.topics.append(part)
                else:
                    g.labels.append(part)

    # Trailing “… (cryptography)” subject areas become tags.
    t = _TRAILING_TOPIC.search(body)
    if t and t.group(1).strip() in TOPIC_WORDS and body[: t.start()].strip():
        g.topics.append(t.group(1).strip())
        body = body[: t.start()]

    g.text = body.strip()
    return g


# Leading parentheses that describe the word rather than being part of it.
_LABEL_SHAPED = re.compile(
    r"^(\d|post |pre |late |early |eastern|western|northern|southern|of |made of|especially|"
    r"typically|by extension|with |only |often |somewhat )"
)


def _is_label_shaped(parts: list[str]) -> bool:
    return all(_LABEL_SHAPED.match(p) for p in parts)


def parse_gloss_cell(cell: str) -> list[ParsedGloss]:
    """Parse a whole “meinam” cell into a tree of glosses.

    Lines indented further than the previous gloss become its sub-senses; an
    emoji-less line consisting only of “(…)” is appended to the previous gloss's note.
    """
    roots: list[ParsedGloss] = []
    stack: list[ParsedGloss] = []
    for raw in (cell or "").split("\n"):
        if not raw.strip():
            continue
        g = parse_gloss_line(raw)
        if not g.emoji and stack and (raw.strip().startswith("(") or raw[:1].isspace()) and not g.labels:
            target = stack[-1]
            target.note = f"{target.note}\n{raw.strip()}".strip()
            continue
        while stack and stack[-1].depth >= g.depth:
            stack.pop()
        if stack:
            stack[-1].children.append(g)
        else:
            roots.append(g)
        stack.append(g)
    return roots


def flatten(glosses: list[ParsedGloss]):
    for g in glosses:
        yield g
        yield from flatten(g.children)


def meaning_sort_key(text: str) -> str:
    """“(egg) yolk” sorts under y, ignoring leading brackets, symbols and accents."""
    key = normalise(without_marks(text))
    key = re.sub(r"^(\([^)]*\)\s*)+", "", key)
    key = re.sub(r"^[^a-z0-9]+", "", key)
    return key[:120]


def gloss_key(text: str) -> str:
    """Comparison key used to detect a gloss repeated in both sheets."""
    return re.sub(r"[^\w]+", " ", normalise(without_marks(text))).strip()


# ---------------------------------------------------------------------------
# Words mentioned in an etymology
# ---------------------------------------------------------------------------

# Oderian-looking word, optionally followed by a quoted gloss: talkā "collective effort".
# Square brackets mark letters of the source word left out of the derived one: “w[i]- + jugatei”
# (from wi-), “seg[as] + -as” (from segas). They are part of the word: w[i]- is wi-.
_ETY_WORD = re.compile(
    r'(?<![\w₁₂₃ʰʷ*\]])(-?(?:[a-zāēīū]|\[[a-zāēīū]+\])+-?)(?![\w₁₂₃ʰʷ(\[])(?:\s+"([^"]+)")?'
)
# English/other-language words that also happen to be Oderian headwords.
_ETY_STOPWORDS = {
    "a", "an", "and", "as", "at", "by", "for", "from", "in", "is", "of", "on", "or", "the", "to",
    "with", "via", "see", "cf", "calque", "latin", "greek", "english", "french", "german",
    "gaulish", "gothic", "old", "late", "possibly", "probably", "perhaps", "back", "formed",
    "influenced", "loan", "borrowed", "compound", "suffix", "prefix", "after", "also", "plus",
    "compare", "contrast", "akin", "related", "cp", "pie",
}
# Words after one of these, in the same clause, are mentioned for comparison, not derived from:
# “grgas + -ān, cf. crgān”. A clause ends at a semicolon, a bracket or a new line.
_COMPARE_CUE = re.compile(
    r"(?<![\w-])(?:cf|cp|compare|comp|see(?:\s+also)?|akin\s+to|related\s+to|contrast|vs)\b\.?", re.I
)
_CLAUSE_END = re.compile(r"[;()\n]")


def etymology_mentions(text: str):
    """(word, quoted gloss, derived) for each Oderian word mentioned in an etymology text.

    derived is False when a comparison cue (cf., compare, see also …) comes before the word in
    its clause: the entry is related, not formed from it.
    """
    text = text or ""
    clause_start, compare_from = 0, None
    cues = [(m.start(), m.end()) for m in _COMPARE_CUE.finditer(text)]
    ends = [m.start() for m in _CLAUSE_END.finditer(text)]
    for m in _ETY_WORD.finditer(text):
        word, quoted = m.group(1).replace("[", "").replace("]", ""), m.group(2) or ""
        while ends and ends[0] < m.start():
            clause_start = ends.pop(0) + 1
            compare_from = None
        while cues and cues[0][1] <= m.start():
            start, _ = cues.pop(0)
            if start >= clause_start:
                compare_from = start
        if word.lower() in _ETY_STOPWORDS:
            continue
        # Short plain words are usually English or reconstructions; short affixes (km-, -is) are fine.
        if "-" not in word and len(word) < 3 and not re.search("[āēīū]", word):
            continue
        yield word, quoted, compare_from is None


# ---------------------------------------------------------------------------
# Reconstructed (PIE) forms
# ---------------------------------------------------------------------------

# Only PIE is written with these: laryngeals (h₁ h₂ h₃, H), aspiration and labialisation marks,
# palatals and syllabic resonants (r̥ l̥ m̥ n̥). Oderian, Latin and the like never are.
_PIE_MARK = re.compile(r"h[₁₂₃]|h\u0325[₁₂₃]|H|[ʰʷḱǵ]|[rlmn]\u0325")
_ACCENTS = {"\u0301", "\u0300"}


def looks_pie(form: str) -> bool:
    form = form or ""
    return bool(_PIE_MARK.search(unicodedata.normalize("NFC", form)) or _PIE_MARK.search(unicodedata.normalize("NFD", form)))


_STRESSABLE = set("aeiouyAEIOUY")


def root_key(form: str) -> str:
    """*h₂wés- → h₂wes-: what makes two spellings of a root the same (stress accents, the
    asterisk and case aside). An acute on a consonant is not stress but a palatal (ḱ, ǵ), and
    length marks count too, so those stay."""
    out, base = [], ""
    for c in unicodedata.normalize("NFD", (form or "").strip().lstrip("*")):
        if unicodedata.combining(c):
            # stress on a vowel or on a syllabic resonant (ŕ̥: r, ring below, acute)
            if c in _ACCENTS and (base in _STRESSABLE or (out and out[-1] == "\u0325")):
                continue
        else:
            base = c
        out.append(c)
    return unicodedata.normalize("NFC", "".join(out)).lower()


# A clause's words: runs of anything but spaces and the separators between forms. A slash
# without spaces belongs to the form (*Hé/óliseh₂, *-r̥/n̥); one between spaces is its own word.
_TOKEN = re.compile(r"[^\s+←<>,;~]+")
_LEADING = {"?", "←", "<"}


def add_pie_prefix(text: str) -> str:
    """Write bare PIE forms the way other languages are: “swéḱruh₂” → “pie *swéḱruh₂”.

    A clause (between semicolons and line breaks) that starts with a PIE-looking form, perhaps
    after “?”, gets “pie” in front and an asterisk on each PIE-looking form in it:
    “h̥₁gʷnis ← h₁n̥gʷnís” → “pie *h̥₁gʷnis ← *h₁n̥gʷnís”; “h₂éh₂th₂el- + -ām” →
    “pie *h₂éh₂th₂el- + -ām”. Clauses that start with anything else (a language name, an
    Oderian word, “imitative”, an already starred form) are left alone.
    """
    parts = re.split(r"([;\n])", text or "")
    for i in range(0, len(parts), 2):
        clause = parts[i]
        tokens = list(_TOKEN.finditer(clause))
        first = next((t for t in tokens if t.group() not in _LEADING), None)
        if first is None or not looks_pie(first.group()):
            continue
        out, last = [], 0
        for t in tokens:
            if t.start() < first.start():
                continue
            out.append(clause[last:t.start()])
            if t is first:
                out.append("pie ")
            # “(*wis(s)léh₂)”: the asterisk goes after an opening bracket, and only once
            opening = re.match(r"\(*", t.group()).group()
            word = t.group()[len(opening):]
            out.append(opening + ("*" + word if looks_pie(word) and not word.startswith("*") else word))
            last = t.end()
        parts[i] = "".join(out) + clause[last:]
    return "".join(parts)
