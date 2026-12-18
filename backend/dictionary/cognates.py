"""Wiktionary pages of words in other languages: for cognates and for words named in etymologies."""

import re
import unicodedata
from urllib.parse import quote

from .borrowings import language_key

WIKTIONARY = "https://en.wiktionary.org/wiki/"

# Languages whose Wiktionary page titles leave out macrons and breves (Latin mālum → “malum”).
# Used as the default for new languages; each can be changed on the Languages page.
STRIP_MARKS_LANGUAGES = {
    "latin", "lat", "late latin", "new latin", "medieval latin", "vulgar latin", "old latin",
    "ecclesiastical latin", "ancient greek", "agk", "agrk", "gk", "koine greek", "greek",
    "old english", "oe",
}
_LENGTH_MARKS = {"̄", "̆"}  # combining macron, breve

# Wiktionary's names for the abbreviations used in the sheets. A language created under one of
# these keys gets the name preset (it shows, and can be changed, on the Languages page).
DEFAULT_WIKTIONARY_NAMES = {
    **dict.fromkeys(["agk", "agr", "agrk", "gk", "koine", "koine greek"], "Ancient Greek"),
    "byz greek": "Byzantine Greek",
    **dict.fromkeys(["lat", "late latin", "new latin", "neo-latin", "neolatin"], "Latin"),
    **dict.fromkeys(["pc", "pcelt", "pcel"], "Proto-Celtic"),
    **dict.fromkeys(["gmc", "pgmc", "pgm", "pg"], "Proto-Germanic"),
    "pwgmc": "Proto-West Germanic",
    "pit": "Proto-Italic",
    "pir": "Proto-Iranian",
    "pfinn": "Proto-Finnic",
    "pturk": "Proto-Turkic",
    "pbs": "Proto-Balto-Slavic",
    "oe": "Old English",
    "ofr": "Old French",
    "en": "English",
    "sl": "Proto-Slavic",
    "sv": "Swedish",
    "pl": "Polish",
    "old pl": "Old Polish",
    "ru": "Russian",
    "skr": "Sanskrit",
    "etr": "Etruscan",
    "egy": "Egyptian",
    **dict.fromkeys(["phoen", "phoenecian"], "Phoenician"),
    "turk": "Turkish",
    "satsuma japanese": "Japanese",
}

# Marks Wiktionary leaves out of page titles in every language: Arabic harakat, Hebrew points.
_SCRIPT_MARKS = re.compile("[\u0591-\u05BD\u05BF\u05C1\u05C2\u05C4\u05C5\u05C7\u064B-\u065F\u0670]")


# Not languages Wiktionary has: words “in” these never link.
NOT_ON_WIKTIONARY = {"substrate", "sbstr", "unknown"}
# Languages whose page titles leave out stress marks (Russian сове́т → совет).
_STRESS_UNMARKED = {"Russian", "Ukrainian", "Belarusian", "Rusyn"}
_STRESS_MARKS = {"\u0301", "\u0300"}


def default_wiktionary_name(name: str) -> str:
    return DEFAULT_WIKTIONARY_NAMES.get(language_key(name), "")


def default_strip_marks(name: str) -> bool:
    key = language_key(name)
    return key in STRIP_MARKS_LANGUAGES or DEFAULT_WIKTIONARY_NAMES.get(key) in {
        "Latin", "Ancient Greek", "Old English"}


def wiktionary_name(language) -> str:
    """“proto-celtic” → “Proto-Celtic”; a set Wiktionary name wins. Empty for a source that is
    not a language (substrate)."""
    if language.wiktionary_name.strip():
        return language.wiktionary_name.strip()
    name = language.name.strip()
    if language_key(name) in NOT_ON_WIKTIONARY:
        return ""
    return name if name != name.lower() else name.title()


def _strip_marks(text: str, marks=_LENGTH_MARKS) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return unicodedata.normalize("NFC", "".join(c for c in decomposed if c not in marks))


def _title(text: str) -> str:
    return quote(text.replace(" ", "_"), safe="")


def wiktionary_page(language, form: str) -> tuple[str, str, str] | None:
    """(page title, language section, url) of a form's Wiktionary page.

    Reconstruction:Proto-Celtic/abūl for *abūl (and anything in a proto-language), with no
    section; otherwise the word's page at the language's section (afal, Welsh → afal#Welsh).
    """
    lang = wiktionary_name(language)
    # Wiktionary's titles are NFC (ḱ as one character, not k + accent)
    word = unicodedata.normalize("NFC", re.sub(r"\s+", " ", form).strip())
    reconstructed = word.startswith("*") or lang.lower().startswith("proto-")
    word = _SCRIPT_MARKS.sub("", word.lstrip("*").strip())
    if language.strip_marks:
        word = _strip_marks(word)
    if lang in _STRESS_UNMARKED:
        word = _strip_marks(word, _STRESS_MARKS)
    if not word or not lang:
        return None
    if reconstructed:
        return (f"Reconstruction:{lang}/{word}", "",
                f"{WIKTIONARY}Reconstruction:{_title(lang)}/{_title(word)}")
    return word, lang, f"{WIKTIONARY}{_title(word)}#{_title(lang)}"


def page_url(title: str, section: str) -> str:
    """URL of a page title as checked (Reconstruction:Proto-Celtic/abūl, or Europa#Latin)."""
    if title.startswith("Reconstruction:"):
        lang, _, word = title[len("Reconstruction:"):].partition("/")
        return f"{WIKTIONARY}Reconstruction:{_title(lang)}/{_title(word)}"
    return f"{WIKTIONARY}{_title(title)}" + (f"#{_title(section)}" if section else "")


def wiktionary_url(language, form: str) -> str:
    page = wiktionary_page(language, form)
    return page[2] if page else ""


def safe_url(url: str) -> str:
    """Only web links are kept (no javascript: and the like)."""
    url = (url or "").strip()
    return url if re.match(r"https?://[^\s]+$", url, re.I) else ""


def cognate_link(cognate) -> str:
    return safe_url(cognate.url) or wiktionary_url(cognate.language, cognate.form)
