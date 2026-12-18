"""
Borrowings and calques: which language an entry's etymology names as its source.

Etymologies of borrowed words start with the language, as written in the sheets:
“romani ćhaj "girl"”, “AGk κορίαννον”, “calque latin scientia; gnātis + -jā”,
“via japanese 豆腐 tōfu”. Each clause (separated by “;” or a new line) is checked;
the language must be followed by a form, not by “+” (so the Oderian word *en* in
“en + -dini” is not mistaken for English).

Languages are recognised by the names and abbreviations below plus every language
(and merged alias) already in the database, so names added or merged in the app are
picked up by the next import. Names are stored as written (lower case, without a
final full stop) and can be renamed and merged in the app.
"""

import re

from .text import normalise

# Seen in the sheets. Abbreviations stay as written; merge them in the app (agk → Ancient Greek).
SEED_LANGUAGES = {
    # Greek
    "agk", "agrk", "agr", "gk", "greek", "koine", "koine greek", "byz greek",
    # Latin and Italic
    "latin", "lat", "late latin", "new latin", "neo-latin", "neolatin", "pit", "umbrian",
    "old italic", "venetic",
    # Celtic, Germanic and other proto-languages
    "pc", "pcelt", "pcel", "middle welsh", "gmc", "pgmc", "pgm", "pg", "pwgmc", "frankish", "oe",
    "old norse", "icelandic", "dutch", "german", "english", "en", "sv", "pir", "pfinn", "pturk", "pbs",
    # Mediterranean and Near East
    "etruscan", "etr", "vasc", "punic", "phoen", "phoenician", "phoenecian", "egy", "hebrew",
    "aramaic", "arabic", "andalusian arabic", "ottoman turkish", "turk", "turkish", "hunnic",
    # Romance, Slavic and others
    "french", "ofr", "middle french", "spanish", "italian", "romani", "ru", "russian", "pl",
    "polish", "old pl", "sl", "pali", "skr", "sanskrit", "japanese", "satsuma japanese", "hokkien",
    "vietnamese", "tagalog", "nahuatl", "taino", "wappo", "patwin", "lushootseed",
    # unknown sources
    "substrate", "sbstr",
}

_BORROWING_LEADS = (
    "modified borrowing from", "borrowing from", "borrowed from", "ultimately from", "loan from",
    "loan", "from", "via",
)
_CALQUE_LEADS = (
    "phonosemantic calque of", "phonosemantic calque", "semantic calque of", "semantic calque",
    "partial calque of", "partial calque on", "partial calque", "calque of", "calque on", "calque",
    "modelled on", "modelled after",
)


def language_key(name: str) -> str:
    """“AGk.” → “agk”; “Byz. Greek” → “byz greek”."""
    return re.sub(r"\s+", " ", re.sub(r"\.", " ", normalise(name))).strip()


def _clauses(text: str):
    for clause in re.split(r"[;\n]", text or ""):
        clause = clause.strip()
        if clause:
            yield clause


def detect(text: str, known: set[str]) -> list[tuple[str, str]]:
    """→ [(language key, "borrowing" | "calque")], in order, for an etymology text.

    ``known`` holds language keys (see language_key) to recognise.
    """
    found: list[tuple[str, str]] = []
    longest = max((k.count(" ") + 1 for k in known), default=1)
    for clause in _clauses(text):
        lowered = language_key(clause)
        kind = "borrowing"
        for lead in _CALQUE_LEADS:
            if lowered.startswith(lead + " "):
                kind, lowered = "calque", lowered[len(lead) + 1:]
                break
        else:
            for lead in _BORROWING_LEADS:
                if lowered.startswith(lead + " "):
                    lowered = lowered[len(lead) + 1:]
                    break
        words = lowered.split(" ")
        for size in range(min(longest, len(words)), 0, -1):  # “koine greek” before “koine”
            name = " ".join(words[:size]).rstrip(",:")  # “substrate, cf. …”
            if name not in known:
                continue
            rest = " ".join(words[size:]).lstrip()
            rest = re.sub(r'^"[^"]*"\s*', "", rest)  # en "into" + farmatei
            if rest.startswith("+"):
                break  # an Oderian word in a derivation: “en + -dini”
            if (name, kind) not in found:
                found.append((name, kind))
            break
    return found


class LanguageIndex:
    """Language keys (names, merged aliases and the seed list) → Language, created on demand."""

    def __init__(self):
        from .models import Language

        self.Language = Language
        self.by_key: dict[str, Language] = {}
        # Detection only looks for borrowing sources: a language known just from cognates
        # (PIE, Welsh …) must not turn every etymology that starts with it into a borrowing.
        self.known = set(SEED_LANGUAGES)
        from django.db.models import Count

        counted = Language.objects.annotate(sources=Count("borrowings", distinct=True),
                                            relatives=Count("cognates", distinct=True))
        for lang in counted:
            keys = {language_key(name) for name in [lang.name, *lang.aliases]}
            for key in keys:
                self.by_key.setdefault(key, lang)
            if lang.sources or lang.ignored or lang.ancestor or not lang.relatives:
                self.known |= keys

    def get(self, name: str, create: bool = True):
        """The language called ``name`` (or merged into one), created if new. Typed names keep
        their spelling (“Ancient Greek”); matching ignores case, accents and full stops."""
        name = re.sub(r"\s+", " ", name or "").strip().rstrip(".")
        key = language_key(name)
        lang = self.by_key.get(key)
        if lang is None and create and key:
            from .cognates import default_strip_marks, default_wiktionary_name

            lang = self.Language.objects.create(name=name, strip_marks=default_strip_marks(name),
                                                wiktionary_name=default_wiktionary_name(name))
            self.by_key[key] = lang
            self.known.add(key)
        return lang

    def detect(self, text: str):
        """→ [(Language or None if not created yet, key, kind)], skipping ignored languages.
        Words from an ancestor language (PIE) are “inherited”, also after a doubtful “?” or
        “←” (“? pie *wreh₃kʷos”). Creates nothing."""
        found = detect(text, self.known)
        ancestors = {k for k, lang in self.by_key.items() if lang.ancestor}
        if ancestors:
            doubtful = "\n".join(re.sub(r"^(?:[?←<]\s*)+", "", c) for c in _clauses(text) if c[:1] in "?←<")
            found += [(k, kind) for k, kind in detect(doubtful, ancestors) if (k, kind) not in found]
        out = []
        for key, kind in found:
            lang = self.by_key.get(key)
            if lang is not None and lang.ancestor:
                kind = "inherited"
            if (lang is None or not lang.ignored) and (lang, key, kind) not in out:
                out.append((lang, key, kind))
        return out

    def apply(self, entry) -> int:
        """Link an entry to the languages its etymology names (used by the importer)."""
        from .models import Borrowing

        made = 0
        for order, (_, key, kind) in enumerate(self.detect(entry.etymology)):
            Borrowing.objects.get_or_create(entry=entry, language=self.get(key), kind=kind,
                                            defaults={"order": order})
            made += 1
        return made
