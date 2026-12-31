"""Conjugation, by the rules on the Grammar page. As inflection.py, this only works forms out, and
raises ``Withheld`` rather than guess.

Active verbs (-tei) have either a basic stem, with a vowel before the endings (cemetei, cem-emi), or
one the endings follow directly (dusitei, dusi-mi). Stative verbs (-usei) have endings of their own.
Which one a verb is follows from its transitivity field, not from its ending. Some active verbs have
a past tense too, with the stative endings (saqa “I said”).
"""

import unicodedata

from .inflection import Withheld, join

PERSONS = ("1sg", "2sg", "3sg", "1pl_incl", "1pl_excl", "2pl", "3pl")
PLURAL_PERSONS = PERSONS[3:]
GENDERS = ("masculine", "feminine", "neuter")
# What a conjugation consists of, in the order it is shown, and the forms in each.
SECTIONS = {
    "present": PERSONS,
    "past": PERSONS,
    "intentional": PERSONS,
    "optative": PERSONS,
    "imperative": ("2sg", "2pl"),
    "present_participle": GENDERS,
    "past_participle": GENDERS,
}

ACTIVE = dict(zip(PERSONS, ("mi", "si", "ti", "wa", "ma", "ta", "nti")))
STATIVE = dict(zip(PERSONS, ("a", "as", "e", "we", "me", "te", "re")))
ACTIVE_PARTICIPLES = {"present_participle": ("nts", "ntī", "nt"), "past_participle": ("las", "lā", "lam")}
STATIVE_PARTICIPLES = {"present_participle": ("unts", "untī", "unt"), "past_participle": ("ūl", "ūl", "ul")}

# Moods and participles have stems of their own, formed from that of the verb: cems-, cemjē-, cema-, ceme-.
FORMED_STEMS = ("intentional_stem", "optative_stem", "present_participle_stem", "past_participle_stem")
STEMS = ("stem", "plural_stem", "past_stem", *FORMED_STEMS)  # that can be irregular

# Before a voiceless plosive, which in endings is always a t: sug- + -ti → sukti.
_VOICELESS = str.maketrans("bdgc", "ftkq")


def attach(stem: str, ending: str) -> str:
    if ending.startswith("t"):
        stem = stem[:-1] + stem[-1:].translate(_VOICELESS)
    return join(stem, ending)


def _active(stem: str, basic: bool, plural_stem: str = "") -> dict:
    """The seven persons of an active verb. basic: with e in the singular, a in the plural."""
    forms = {}
    for person, ending in ACTIVE.items():
        plural = person in PLURAL_PERSONS
        own = plural_stem if plural and plural_stem else stem
        if basic:
            ending = ("a" if plural else "e") + ending
        elif plural and own.endswith("a"):
            own = own[:-1] + "ā"  # the a of the plural endings is kept: dawāta
        forms[person] = attach(own, ending)
    return forms


def _stative(stem: str, plural_stem: str = "") -> dict:
    """The seven persons with stative endings: the present of a stative verb, or a stative past."""
    forms = {}
    for person, ending in STATIVE.items():
        own = plural_stem if person in PLURAL_PERSONS and plural_stem else stem
        if own[-1] in "eē":
            raise Withheld(f"the stem {own}- ends in a vowel that the stative endings can't follow", review=True)
        if own[-1] in "aā" and person not in PLURAL_PERSONS:  # stā, stas, stai
            forms[person] = own[:-1] + {"a": "ā", "as": "as", "e": "ai"}[ending]
        else:
            forms[person] = attach(own, ending)
    return forms


def _split_infinitive(headword: str, stative: bool) -> tuple[str, bool]:
    """The stem that an infinitive has by rule, and whether it is a basic one."""
    if stative:
        if headword.endswith("ūsei") and len(headword) > 4:
            return headword[:-4] + "w", False  # nēmūsei: nēmw-, the w being u before a consonant
        if headword.endswith("usei") and len(headword) > 4:
            return headword[:-4], False
        raise Withheld(f"“{headword}” is marked as stative, but doesn't end in -usei", review=True)
    if headword.endswith(("usei", "ūsei")):
        raise Withheld(f"“{headword}” ends in -usei, but is not marked as stative", review=True)
    if not headword.endswith("tei") or len(headword) < 5:
        raise Withheld(f"“{headword}” doesn't end in -tei", review=True)
    stem = headword[:-3]
    return (stem[:-1], True) if stem.endswith("e") else (stem, False)


def _given_stem(irregular: dict, stem: str, basic: bool) -> str:
    """The irregular stem, or else the one the infinitive has. Of a basic one the e is not part."""
    stem = irregular.get("stem") or stem
    return stem.removesuffix("e") if basic else stem


def _formed_stems(stem: str, basic: bool, stative: bool) -> dict:
    """What the endings of the moods and participles are put after: cems-, cemjē-, cema-, ceme-."""
    if basic:
        present, past = join(stem, "a"), join(stem, "e")
    else:
        present, past = stem[:-1] + "ā" if stem.endswith("a") and not stative else stem, stem  # dawānts, dawalas
    return dict(zip(FORMED_STEMS, (attach(stem, "s"), attach(stem, "jē"), present, past)))


def regular_formed_stems(headword: str, stative: bool, irregular: dict | None) -> dict:
    """The stems of a verb's moods and participles while none are given, for the editor."""
    try:
        stem, basic = _split_infinitive(headword, stative)
    except Withheld:
        return {}
    return _formed_stems(_given_stem(irregular or {}, stem, basic), basic, stative)


def _moods_and_participles(stems: dict, stative: bool) -> dict:
    """The forms of those there is a stem for."""
    found = {}
    if stems.get("intentional_stem"):
        found["intentional"] = _active(stems["intentional_stem"].removesuffix("e"), True)
    if stems.get("optative_stem"):
        found["optative"] = _active(stems["optative_stem"], False)
    for name, endings in (STATIVE_PARTICIPLES if stative else ACTIVE_PARTICIPLES).items():
        if stem := stems.get(f"{name}_stem"):
            found[name] = {g: attach(stem, e) for g, e in zip(GENDERS, endings)}
    return found


def _regular(headword: str, stative: bool, stative_past: bool, irregular: dict | None) -> dict:
    stem, basic = _split_infinitive(headword, stative)
    given = irregular or {}
    stem, plural_stem = _given_stem(given, stem, basic), given.get("plural_stem", "")

    formed = _formed_stems(stem, basic, stative) | {k: given[k] for k in FORMED_STEMS if given.get(k)}
    found = {
        "present": _stative(stem, plural_stem) if stative else _active(stem, basic, plural_stem),
        **_moods_and_participles(formed, stative),
    }
    if not stative:  # the imperative of a stative verb is no different from the present
        found["imperative"] = {"2sg": found["present"]["2sg"].removesuffix("si"), "2pl": found["present"]["2pl"]}
    if stative_past:
        found["past"] = _stative(given.get("past_stem") or stem)
    return found


def conjugate(headword: str, *, stative: bool = False, stative_past: bool = False, irregular: dict | None = None) -> dict:
    """All the forms of a verb, each cell a list as a verb can have several of a form, or none:

        {"sections": [{"name": "present", "forms": {"1sg": ["cememi"], …}}, …]}

    irregular, all of it optional:

        {"stem": "waid", "plural_stem": "wid", "past_stem": "sta",
         "intentional_stem": "cems", "optative_stem": "cemjē",  # with their suffixes: cemsemi, cemjēmi
         "present_participle_stem": "ja", "past_participle_stem": "i",  # jants, ilas
         "verb_forms": {"present": {"1sg": ["esmi"]}}}  # these take the place of regular ones

    Moods and participles without a stem of their own are formed from the first stem. A verb that can't be
    conjugated by rule (butei) can have its forms given: all those of the present, and any others there are.
    """
    headword = unicodedata.normalize("NFC", headword.strip())
    if not headword.isalpha():
        raise Withheld("not a single word")
    extra = irregular or {}
    given = extra.get("verb_forms") or {}
    try:
        regular = _regular(headword, stative, stative_past, irregular)
    except Withheld:
        if set(given.get("present", ())) != set(PERSONS):
            raise
        regular = _moods_and_participles(extra, stative)
        if stative_past and extra.get("past_stem"):
            regular["past"] = _stative(extra["past_stem"])
    sections = []
    for name, cells in SECTIONS.items():
        forms = {c: [f] for c, f in regular.get(name, {}).items()} | given.get(name, {})
        if forms and (name != "past" or stative_past):
            sections.append({"name": name, "forms": {c: forms[c] for c in cells if c in forms}})
    return {"tables": [], "comparatives": [], "sections": sections}


def with_prefix(prefix: str, irregular: dict) -> dict:
    """A verb's irregular stems and forms, for a verb formed from it: eitei → kmeitei. An i or u at the front is
    joined as in endings: fj- + ja- → fija- (fijants)."""
    def put(form: str) -> str:
        return join(prefix, form) if form[:1] in tuple("ijīuwū") else prefix + form

    found = {k: put(irregular[k]) for k in STEMS if irregular.get(k)}
    if irregular.get("verb_forms"):
        found["verb_forms"] = {
            name: {c: [put(f) for f in forms] for c, forms in cells.items()}
            for name, cells in irregular["verb_forms"].items()}
    return found
