"""Keeping Oderian words in one spelling.

The site can show Oderian in other spellings (frontend/src/lib/oderian.js): p for f, and medieval
acutes for macrons, with u and i for w and j. What is stored is what an editor typed, but for the
acutes, which become macrons: “pátar” is saved as “pātar”. Nothing else is changed: a p is a p (a
dialect may have one), and a u or i standing for w or j can't be told from the vowel.
"""

import re
import unicodedata

from django.db.models import F, TextField, Value
from django.db.models.functions import Replace

from .text import _ETY_STOPWORDS, expand_form

_ACUTE = re.compile("(?<=[aeiouyvAEIOUYV])\u0301")
_P = str.maketrans("pP", "fF")


def classical(text: str | None) -> str:
    """A text that is all Oderian, with macrons for acutes: fátar → fātar."""
    decomposed = unicodedata.normalize("NFD", text or "")
    return unicodedata.normalize("NFC", _ACUTE.sub("\u0304", decomposed))


def f_for_p(text: str) -> str:
    """The same with f for p, as a visitor may see fātar as pātar. Only for finding words: what is
    saved keeps its p."""
    return classical(text).translate(_P)


# English in the notes on irregular forms (“pl. patres”, “i-stem, past only”).
# Keep in step with frontend/src/lib/oderian.js.
GRAMMAR_WORDS = frozenset("""
    affix comparative deponent feminine first for form formed forms frequentative from future if
    imperative imperfect infinitive infix of optative participle passive past perfect person plural
    pluperfect possessive prefix preposition present preterite pronoun suffix superlative supine
    weak with without word words
""".split())
_WORD = re.compile(r"[^\W\d_]+(?:[^\W\d_]|[\u0300-\u036f])*(\.?)")


def classical_forms(text: str | None) -> str:
    """Notes on irregular forms: Oderian, but for grammar terms and abbreviations (pl.)."""
    return _WORD.sub(
        lambda m: m[0] if m[1] or m[0].lower() in GRAMMAR_WORDS else classical(m[0]), text or "")


def caption(text: str, translation: str) -> str:
    """A picture's caption is Oderian when it comes with a translation."""
    return classical(text) if (translation or "").strip() else text


# ---------------------------------------------------------------------------
# Oderian words within other text
# ---------------------------------------------------------------------------

def spellings(headword: str, forms=()) -> list[str]:
    return list(dict.fromkeys(s for form in [headword, *(forms or [])] for s in (form, *expand_form(form)) if s))


def known_spellings(**lookup) -> set[str]:
    from .models import Entry

    return {s for headword, forms in Entry.objects.filter(**lookup).values_list("headword", "forms")
            for s in spellings(headword, forms)}


_QUOTED = re.compile(r'"[^"\n]*"|“[^”\n]*”|‘[^’\n]*’')
_MENTION = re.compile(r"(?<![\w*\]\u0300-\u036f-])-?(?:[^\W\d_]|[\[\]\u0300-\u036f])+-?(?![\w\u0300-\u036f])")
_BEFORE = re.compile(r"(?:^|[+;,(←<=\n]|\b(?:cf|cp|see|compare)\b\.?)\s*$", re.I)
_AFTER = re.compile(r"\s*(?:$|[+;,)←<=\n])")


def classical_etymology(text: str, linked: set[str], known: set[str]) -> str:
    """An etymology with its Oderian words in the classical spelling.

    It also has English and words of other languages in it, so a word is only respelled when that
    gives a word of the dictionary: one the entry is linked to, or any that stands by itself
    between separators (“fátar "father" + -is”). Quoted glosses, reconstructions and the words
    after a language's name (latin pater) stay as they are.
    """
    text = text or ""
    if classical(text) == text:
        return text
    from .borrowings import language_key
    from .wiktionary import Finder

    finder = Finder()
    masked = _QUOTED.sub(lambda m: " " * len(m[0]), text)
    foreign = [(m.start, m.end) for m in finder.find(text)]

    def respell(m):
        word = m[0]
        plain = word.replace("[", "").replace("]", "")
        new = classical(plain)
        if (new == plain or plain.lower() in _ETY_STOPWORDS or plain in linked or plain in known
                or language_key(plain) in finder.by_key
                or any(a < m.end() and m.start() < b for a, b in foreign)):
            return word
        alone = _BEFORE.search(masked, 0, m.start()) and _AFTER.match(masked, m.end())
        return classical(word) if new in linked or (alone and new in known) else word

    out, last = [], 0
    for m in _MENTION.finditer(masked):
        out += [text[last:m.start()], respell(m)]
        last = m.end()
    return "".join(out) + text[last:]


_ENTRY_LINK = re.compile(r"(?<!!)\[((?:\\.|[^\[\]\\]){0,1000})\](?=\(\s*<?/entry/(\d{1,9})(?!\d))")
_LINK_WORD = re.compile(r"-?(?:[^\W\d_]|[\u0300-\u036f])+-?")


def linked_words(*markdowns: str) -> dict[int, list[str]]:
    """{entry id: its spellings} for the entries linked to in Markdown, [bāgs](/entry/12). (What a
    link says may be English, so the site only shows these words in another spelling.)"""
    from .models import Entry

    ids = {int(m[2]) for text in markdowns for m in _ENTRY_LINK.finditer(text or "")}
    if not ids:
        return {}
    return {pk: spellings(headword, forms)
            for pk, headword, forms in Entry.objects.filter(pk__in=ids).values_list("pk", "headword", "forms")}


def classical_links(markdown: str) -> str:
    """Markdown with links to entries that say the entry's word saying it in the classical spelling."""
    if classical(markdown) == markdown:
        return markdown
    words = linked_words(markdown)

    def respell(m):
        own = words.get(int(m[2]), ())

        def one(w):
            new = classical(w[0])
            return new if w[0] not in own and (new in own or new.lower() in own) else w[0]

        return f"[{_LINK_WORD.sub(one, m[1])}]"

    return _ENTRY_LINK.sub(respell, markdown)


# ---------------------------------------------------------------------------
# Searching for a word as another spelling shows it
# ---------------------------------------------------------------------------

_LOOSE = {"p": "f", "w": "u", "j": "i"}


def loose(key: str) -> str:
    """A search key in which every spelling of a word is the same."""
    return key.translate(str.maketrans(_LOOSE))


def loose_column(column):
    """The same for a column (or expression) of search keys."""
    column = F(column) if isinstance(column, str) else column
    for a, b in _LOOSE.items():
        column = Replace(column, Value(a), Value(b), output_field=TextField())
    return column


