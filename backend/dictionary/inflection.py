"""Declension of nouns, adjectives, pronouns and determiners, by the rules on the Grammar page.

This module only works forms out: it knows nothing of the database. ``decline`` gives the tables of
a word, or raises ``Withheld`` with the reason there are none. Nothing is guessed: a word whose
fields don't fit together gets no table, and is for an editor to review.

Endings are joined to stems by ``join``, which decides between i and j, u and w, and long and short.
"""

import re
import unicodedata

CASES = ("nominative", "accusative", "genitive", "dative")
SINGULAR, PLURAL, BOTH = "singular", "plural", "both"  # both: one form for singular and plural

A, I, U, CONSONANT = "a-stem", "i-stem", "u-stem", "cons stem"
STEMS = (A, I, U, CONSONANT)
MASCULINE, FEMININE, NEUTER, COMMON, VARIABLE = "masculine", "feminine", "neuter", "masc/fem", "variable"
DECLINED = ("noun", "adjective", "pronoun", "determiner")  # for numerals, see inflect

# Endings in the order of CASES, singular then plural.
ENDINGS = {
    (A, MASCULINE): (("as", "am", "es", "ei"), ("ai", "ams", "ām", "amas")),
    (A, FEMININE): (("ā", "ām", "ās", "ai"), ("ās", "āms", "ām", "āmas")),
    (A, NEUTER): (("am", "am", "es", "ei"), ("ā", "ā", "ās", "ai")),
    (I, COMMON): (("is", "im", "eis", "ei"), ("ī", "ims", "jām", "imas")),
    (I, FEMININE): (("ī", "īm", "īs", "jai"), ("jās", "jāms", "jām", "jāmas")),  # only those in -ī
    (I, NEUTER): (("i", "i", "eis", "ei"), ("ī", "ī", "īs", "jai")),
    (U, COMMON): (("us", "um", "aus", "au"), ("ū", "ums", "wām", "umas")),
    (U, FEMININE): (("ū", "ūm", "ūs", "wai"), ("wās", "wāms", "wām", "wāmas")),  # only those in -ū
    (U, NEUTER): (("u", "u", "aus", "au"), ("ū", "ū", "ūs", "wai")),
    (CONSONANT, COMMON): (("s", "m", "es", "i"), ("es", "ms", "ām", "mas")),
    # The same in both numbers, but for words with a stem of their own in the plural (wadar, wadan-).
    (CONSONANT, NEUTER): (("", "", "es", "i"), ("", "", "es", "i")),
}


class Withheld(Exception):
    """There is no table. ``review``: because something looks wrong or was not understood, rather
    than because the entry doesn't say enough."""

    def __init__(self, reason: str, *, review: bool = False):
        super().__init__(reason)
        self.reason, self.review = reason, review


# ---------------------------------------------------------------------------
# Sounds
# ---------------------------------------------------------------------------

_LETTERS = str.maketrans({"j": "i", "w": "u", "ī": "ii", "ū": "uu"})
_GLIDE, _LONG = {"i": "j", "u": "w"}, {"i": "ī", "u": "ū"}
_VOWELS = "aeiuāēīū"
_SHORT = str.maketrans("āēīū", "aeiu")


def _surface(text: str) -> str:
    """j, i and ī are one sound, i, i and ii (as are w, u and ū): which it is depends on what
    follows, so this goes from the end. Before a vowel it is j; two in a row are ī, except after a or
    e, as diphthongs have no long vowels: there the first of them is j (kna·ii → knaji). For the same
    reason ā and ē are short before a u or i that stays a vowel (kmē·im → kmeim, but kmējām)."""
    out, k = "", len(text) - 1
    while k >= 0:
        c = text[k]
        if c in _GLIDE:
            if out and out[0] in _VOWELS:
                c = _GLIDE[c]
            elif k and text[k - 1] == c and not (k > 1 and text[k - 2] in "aeāē"):
                c = _LONG[c]
                k -= 1
            if c in _GLIDE and k and text[k - 1] in "āē":
                text = text[:k - 1] + text[k - 1].translate(_SHORT) + text[k:]
        out = c + out
        k -= 1
    return out


def join(stem: str, ending: str) -> str:
    """A stem with an ending: bruw- + -s → brūs, cīw- + -jās → cijujās. Only the sounds where they
    meet change; the rest of the stem stays as the editors spelled it. After a or e, an ending loses
    its own: kmē- + -eis → kmeis, ja- + -aus → jaus."""
    if stem[-1:] in tuple("aeāē") and ending[:1] in ("a", "e"):
        ending = ending[1:]
    rest = stem.rstrip("ijuwīū")
    before = rest[-1:]
    return rest[:-1] + _surface(before + (stem[len(rest):] + ending).translate(_LETTERS))


def _resembles(stem: str, headword: str) -> bool:
    """Whether the stem is the headword's but for vowel length and the ending -s."""
    plain = [re.sub("ii|uu", lambda m: m[0][0], w.translate(_SHORT).translate(_LETTERS)) for w in (stem, headword)]
    return plain[1] in (plain[0], plain[0] + "s")


# ---------------------------------------------------------------------------
# Declension
# ---------------------------------------------------------------------------

def _forms(stem: str, endings) -> dict:
    return {case: join(stem, ending) for case, ending in zip(CASES, endings)}


def _table(gender: str, paradigm, stem: str, plural_stem: str = "", number: str = "", nominative: str = "") -> dict:
    """One gender's forms by number. nominative: of the singular, where it isn't stem + ending."""
    singular, plural = ENDINGS[paradigm]
    if paradigm == (CONSONANT, NEUTER) and not plural_stem:
        numbers = {number or BOTH: _forms(stem, singular)}
    else:
        numbers = {SINGULAR: _forms(stem, singular), PLURAL: _forms(plural_stem or stem, plural)}
        if number:
            numbers = {number: numbers[number]}
    if nominative and number != PLURAL:
        first = next(iter(numbers.values()))
        if paradigm[1] == NEUTER:
            first["accusative"] = nominative
        first["nominative"] = nominative
    return {"gender": gender, "numbers": numbers}


def _like_adjective(pos: str, gender: str) -> bool:
    """Whether the word has no gender of its own, but forms for all three. A determiner needs no gender
    noted for that; a pronoun does, as those without one (mī) have no forms for gender at all."""
    return pos == "adjective" or (gender == VARIABLE and pos != "noun") or (pos == "determiner" and not gender)


def _paradigms(headword: str, pos: str, gender: str, stem_type: str, number: str) -> list[tuple[str, tuple]]:
    """The genders to show, each with its paradigm. The first is the headword's."""
    both = [MASCULINE, FEMININE] if stem_type == A else [COMMON]  # only a-stems tell them apart
    if _like_adjective(pos, gender):
        genders = [*both, NEUTER]
    elif gender in (COMMON, VARIABLE):
        genders = both
    else:
        genders = [gender]
    found = []
    for g in genders:
        if stem_type == A or g == NEUTER:
            kind = g
        elif g == FEMININE and stem_type != CONSONANT:
            # Feminines in -ī and -ū have endings of their own. In the plural it is those in -jās, -wās.
            own = ENDINGS[stem_type, FEMININE]
            kind = FEMININE if headword.endswith(own[1][0] if number == PLURAL else own[0][0]) else COMMON
        else:
            kind = COMMON
        found.append((g, (stem_type, kind)))
    return found


def _gender_table(gender: str, own: dict, stem_type: str, paradigm, stem: str, plural_stem: str, number: str) -> dict:
    """The table of a gender declined in its own way: own is what ``irregular["by_gender"]`` has for it,
    the rest is what the word has otherwise. If the endings are given, those of a feminine in -i- or -u-
    are the ones only feminines have (-ī, -ū)."""
    if own.get("stem_type"):
        stem_type = own["stem_type"]
        paradigm = (stem_type, COMMON if gender == FEMININE and stem_type == CONSONANT else gender)
    if own.get("stem"):
        stem, plural_stem = own["stem"], ""
    plural_stem = own.get("plural_stem") or plural_stem
    for s in (stem, plural_stem):
        if s[-1:] in tuple("aeāē") and (stem_type in (A, CONSONANT) or (stem_type == U and s[-1] in "eē")):
            raise Withheld(f"the {gender} stem {s}- ends in a vowel", review=True)
    return _table(gender, paradigm, stem, plural_stem, number)


def _vowel_stem(headword: str, paradigm, number: str, given: str) -> str:
    """The stem of a word in -as, -is, -us …, or the one given for it."""
    ending = ENDINGS[paradigm][number == PLURAL][0]
    stem = headword.removesuffix(ending)
    problem = ""
    if stem in (headword, "") or join(stem, ending) != headword:
        problem = f"“{headword}” is not what a {paradigm[1]} {paradigm[0]} looks like (-{ending})"
    elif stem[-1] in "aeāē" and (paradigm[0] == A or (paradigm[0] == U and stem[-1] in "eē")):
        problem = f"the stem {stem}- ends in a vowel"
    if problem and (not given or given[-1] in "aeāē"):
        raise Withheld(problem, review=True)
    if stem[-1:] in tuple("aeāē") and given == stem + "j":  # see decline
        return stem
    return given or stem


def automatic_stems(headword: str, gender: str, number: str = "") -> tuple[str, str]:
    """The stem that a consonant-stem word has unless another is given, and its stem in the plural if
    that is another. Right for some 19 in 20: fatār, fatar-; bāgs, bāg-; neuter wadar, wadar-, wadan-."""
    headword = unicodedata.normalize("NFC", headword.strip())
    if number == PLURAL and headword.endswith("es"):
        return headword[:-2], ""
    if re.search(r"[^aeiuāēīū]s$", headword):
        return headword[:-1], ""
    # the long vowel of the last syllable is that of the nominative
    stem = re.sub(r"[āēīū](?=[^aeiuāēīū]*$|i$)", lambda m: m[0].translate(_SHORT), headword)
    return stem, stem[:-1] + "n" if gender == NEUTER and not number and re.search("[au][rl]$", stem) else ""


def _consonant_stem(headword: str, paradigm, number: str, given: str) -> str:
    stem = given or automatic_stems(headword, paradigm[1], number)[0]
    if not given and paradigm[1] != NEUTER and number != PLURAL:
        if headword.endswith("as"):
            raise Withheld(f"“{headword}” looks like an a-stem; if it isn't, its stem is needed", review=True)
        if headword.endswith("es"):
            raise Withheld(f"“{headword}” looks like a plural; if the word is always plural, mark it so", review=True)
    if stem[-1:] in tuple("aeāē"):
        raise Withheld(f"the stem {stem}- ends in a vowel", review=True)
    return stem


def comparative(stem: str, stem_type: str) -> tuple[str, str]:
    """The comparative of an adjective with this stem, and its own stem: weljās, weljas-."""
    theme = {I: "i", U: "u"}.get(stem_type, "")
    return join(stem, theme + "jās"), join(stem, theme + "jas")


def _comparative_tables(form: str, own_stem: str) -> list[dict]:
    return [_table(COMMON, (CONSONANT, COMMON), own_stem, nominative=form), _table(NEUTER, (CONSONANT, NEUTER), own_stem)]


def decline(headword: str, pos: str, gender: str, stem_type: str, number: str = "", irregular: dict | None = None) -> dict:
    """The declension tables of a word, one for each gender with forms of its own:

        {"tables": [{"gender": "masculine", "numbers": {"singular": {"nominative": "weidas", …}, …}}],
         "comparative": {"form": "weljās", "tables": […]}}   # adjectives only

    number: SINGULAR or PLURAL for words that are only that; the headword is then in that number.
    irregular: see ``inflect``. The stem it gives is taken at its word.
    Raises Withheld if the entry doesn't say enough, or says something that isn't understood.
    """
    headword = unicodedata.normalize("NFC", headword.strip())
    if pos not in DECLINED:
        raise Withheld("not a word that declines")
    if not headword.isalpha():
        raise Withheld("not a single word")
    if stem_type not in STEMS:
        raise Withheld("the stem type is not recorded")
    if not gender and not _like_adjective(pos, gender):
        raise Withheld("the gender is not recorded")

    given, plural_stem = ((irregular or {}).get(k, "") for k in ("stem", "plural_stem"))
    paradigms = _paradigms(headword, pos, gender, stem_type, number)
    find_stem = _consonant_stem if stem_type == CONSONANT else _vowel_stem
    stem = find_stem(headword, paradigms[0][1], number, given)
    if stem_type == CONSONANT and not given:
        plural_stem = plural_stem or automatic_stems(headword, gender, number)[1]

    # What genders other than the headword's have of their own. Participles have feminines in -ntī.
    by_gender = {g: dict(own) for g, own in ((irregular or {}).get("by_gender") or {}).items() if any(own.values())}
    if pos == "adjective" and stem_type == CONSONANT and headword.endswith("nts"):
        feminine = by_gender.setdefault(FEMININE, {})
        feminine["stem_type"] = feminine.get("stem_type") or I
    if FEMININE in by_gender and paradigms[0][0] == COMMON:
        common = paradigms[0][1]
        paradigms[:1] = [(MASCULINE, common), (FEMININE, common)]

    tables = []
    for i, (g, paradigm) in enumerate(paradigms):
        if i and g in by_gender:
            tables.append(_gender_table(g, by_gender[g], stem_type, paradigm, stem, plural_stem, number))
            continue
        nominative = headword if i == 0 else ""
        tables.append(_table(g, paradigm, stem, plural_stem, number, nominative))
    if stem_type == I and given == stem + "j":
        # A j given after the vowel (knais, knaj-) keeps it and an e- apart: knajeis, not knais.
        for i, (table, (g, paradigm)) in enumerate(zip(tables, paradigms)):
            if i and g in by_gender:
                continue
            for n, endings in zip((SINGULAR, PLURAL), ENDINGS[paradigm]):
                table["numbers"].get(n, {}).update(
                    {case: join(given, e) for case, e in zip(CASES, endings) if e.startswith("e")})

    result = {"tables": tables}
    if pos == "adjective":
        form, own_stem = comparative(stem, stem_type)
        result["comparative"] = {"form": form, "tables": _comparative_tables(form, own_stem)}
    return result


# ---------------------------------------------------------------------------
# With irregular forms
# ---------------------------------------------------------------------------

def stem_warning(headword: str, stem_type: str, number: str, irregular: dict | None) -> str:
    """What looks wrong about a stem given by an editor, which is used all the same."""
    stem = (irregular or {}).get("stem", "")
    headword = unicodedata.normalize("NFC", headword.strip())
    if not stem or stem_type != CONSONANT or _resembles(stem, headword):
        return ""
    if number == PLURAL and join(stem, "es") == headword:
        return ""
    if not number and join(stem, "es") == headword:
        return f"“{headword}” looks like the plural of {stem}-. Is the word always plural?"
    return f"The stem {stem}- is not much like “{headword}”. Is it right?"


def _put(tables: list[dict], forms: dict) -> None:
    """Put irregular forms, {gender: {number: {case: [forms]}}}, in the tables."""
    for gender, by_number in forms.items():
        table = next((t for t in tables if t["gender"] == gender), None)
        if table is None and gender == COMMON:  # the feminine has been given a declension of its own
            table = next((t for t in tables if t["gender"] == MASCULINE), None)
        if table is None:
            table = {"gender": gender, "numbers": {}}
            tables.append(table)
        numbers = table["numbers"]
        if BOTH in by_number:
            for number in [n for n in numbers if n != BOTH] or [BOTH]:
                numbers.setdefault(number, {}).update(by_number[BOTH])
        apart = {n: cases for n, cases in by_number.items() if n != BOTH}
        if BOTH in numbers and apart:  # no longer the same in both
            shared = numbers.pop(BOTH)
            numbers.update({SINGULAR: dict(shared), PLURAL: dict(shared)})
        for number, by_case in apart.items():
            numbers.setdefault(number, {}).update(by_case)


def _complete(forms: dict) -> bool:
    return bool(forms) and all(
        numbers and all(set(cases) == set(CASES) for cases in numbers.values()) for numbers in forms.values())


def is_personal(pos: str, gender: str, stem_type: str) -> bool:
    """Whether the word is a personal pronoun (mī): those have neither a gender nor a stem type."""
    return pos == "pronoun" and not gender and not stem_type


def _personal(irregular: dict) -> dict:
    """The tables of a personal pronoun, all of whose forms are given. It has no numbers, so it doesn't
    matter under which a form is given. Only the genitive can have a form of its own for the neuter (mēn,
    neuter men). Its possessive is declined as a determiner that is a consonant stem."""
    forms = irregular.get("forms") or {}

    def given(gender, case):
        by_number = forms.get(gender, {})
        return next((by_number[n][case] for n in (BOTH, SINGULAR, PLURAL) if case in by_number.get(n, {})), None)

    cases = {case: given("", case) for case in CASES}
    for case, found in cases.items():
        if found is None:
            raise Withheld(f"a personal pronoun needs all its forms given, and has no {case}")
    tables = [{"gender": "", "numbers": {BOTH: cases}}]
    neuter = given(NEUTER, "genitive")
    if neuter is not None and neuter != cases["genitive"]:
        tables += [{"gender": g, "numbers": {BOTH: {"genitive": f}}} for g, f in ((COMMON, cases.pop("genitive")), (NEUTER, neuter))]
    result = {"personal": True, "tables": tables}
    if form := irregular.get("possessive"):
        stem = {"stem": irregular.get("possessive_stem", "")}
        result["possessive"] = {"form": form, "tables": inflect(form, "determiner", VARIABLE, CONSONANT, irregular=stem)["tables"]}
    return result


def inflect(headword: str, pos: str, gender: str, stem_type: str, number: str = "", irregular: dict | None = None) -> dict:
    """All the forms of a word, irregular ones included. As ``decline``, but every cell is a list, for
    words with several forms (mēn, men) or none, and comparatives are a list too:

        {"tables": […], "comparatives": [{"form": "weljās", "tables": […]}, …]}

    irregular, all of it optional:

        {"stem": "wadar", "plural_stem": "wadan",
         # a feminine or neuter with endings or stems of its own: faus, faw-, but feminine fawā.
         # What is left out is as in the rest of the word. Only for words with forms for several genders
         "by_gender": {"feminine": {"stem_type": "a-stem", "stem": "…", "plural_stem": "…"}},
         "forms": {"neuter": {"plural": {"nominative": ["…"]}}},  # these take the place of regular ones
         "comparatives": ["weljās", "badjās"]}                    # empty for a word that has none

    A word that can't be declined by rule (ēn) can have all its forms given.

    A personal pronoun (mī) always has them given, as {"forms": {"": …}}; the genitive of the neuter, if it
    is another, as {"forms": {"neuter": …}}; and "possessive": "mēn", with a "possessive_stem" if that is
    irregular. It comes out as {"personal": True, "tables": […], "possessive": {"form": "mēn", "tables": […]}}:
    one table, with everything under "both", and if the genitive differs by gender, one for each of its forms.

    A numeral has at most a form for each gender, and no cases or numbers. Few have even that, so
    they are given, {"genders": {"feminine": ["dwās"], "neuter": ["dwā"]}}, and come out as
    {"tables": [], "genders": {…}}, with the word itself where a gender has no form given.
    """
    extra = irregular or {}
    if pos == "numeral":
        genders = extra.get("genders")
        if not genders:
            raise Withheld("a numeral without forms for gender")
        return {"tables": [], "genders": {g: genders.get(g, [headword]) for g in (MASCULINE, FEMININE, NEUTER)}}
    if is_personal(pos, gender, stem_type):
        return _personal(extra)
    forms = extra.get("forms") or {}
    try:
        regular = decline(headword, pos, gender, stem_type, number, irregular)
    except Withheld:
        if pos not in DECLINED or not _complete(forms):
            raise
        regular = {"tables": []}

    def lists(tables):
        return [{**t, "numbers": {n: {c: [f] for c, f in cases.items()} for n, cases in t["numbers"].items()}} for t in tables]

    result = {"tables": lists(regular["tables"])}
    _put(result["tables"], forms)
    if pos == "adjective":
        given = extra.get("comparatives")
        if given is None:
            found = [regular["comparative"]] if "comparative" in regular else []
        else:
            found = [{"form": f, "tables": _comparative_tables(f, f.removesuffix("ās") + "as") if f.endswith("ās") else []}
                     for f in given]
        result["comparatives"] = [{"form": c["form"], "tables": lists(c["tables"])} for c in found]
    return result
