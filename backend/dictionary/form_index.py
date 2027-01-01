"""Finding words by their inflected forms: wadanes finds wadar.

``InflectedForm`` has a line for every form that a word's stored table gives (see paradigms.py, which
keeps them in step), as a search key without accents and in which all spellings are the same. What a
form is (“genitive plural”) is not stored, but looked up in the table for the words that were found.
"""

from collections.abc import Callable, Iterator

from .inflection import BOTH, Withheld, decline
from .models import InflectedForm, PartOfSpeech
from .spelling import classical, f_for_p, loose
from .text import headword_sort_key, normalise

PERSONS = {
    "1sg": "1st person singular", "2sg": "2nd person singular", "3sg": "3rd person singular",
    "1pl_incl": "1st person plural inclusive", "1pl_excl": "1st person plural exclusive",
    "2pl": "2nd person plural", "3pl": "3rd person plural",
}
SECTIONS = {"past": "stative past", "present_participle": "present participle", "past_participle": "past participle"}


def form_key(text: str) -> str:
    return loose(normalise(text))


def _declined(tables: list[dict], what: str = "") -> Iterator[tuple[str, str]]:
    for table in tables:
        # a noun has one gender, given with the word, unless it has a table for each
        gender = table["gender"].replace("masc/fem", "masculine or feminine") if len(tables) > 1 or what else ""
        for number, cases in table["numbers"].items():
            for case, forms in cases.items():
                label = " ".join(filter(None, (case, "" if number == BOTH else number, gender)))
                for form in [forms] if isinstance(forms, str) else forms:
                    yield form, f"{what}, {label}" if what else label


def _participle(forms: dict, what: str) -> Iterator[tuple[str, str]]:
    """All the cases of a participle, of which a verb's table has the nominative."""
    for form in forms.get("masculine", ()):
        try:
            yield from _declined(decline(form, "adjective", "", "a-stem" if form.endswith("as") else "cons stem")["tables"], what)
        except Withheld:
            pass
    for gender, given in forms.items():
        for form in given:
            yield form, f"{what}, nominative singular {gender}"


def forms_of(table: dict) -> Iterator[tuple[str, str]]:
    """Every form in a word's table, and which it is. Some come more than once."""
    yield from _declined(table.get("tables", ()))
    for comparative in table.get("comparatives", ()):
        yield comparative["form"], "comparative"
        yield from _declined(comparative["tables"], "comparative")
    if possessive := table.get("possessive"):
        yield possessive["form"], "possessive determiner"
        yield from _declined(possessive["tables"], "possessive")
    for gender, forms in table.get("genders", {}).items():
        for form in forms:
            yield form, gender
    for section in table.get("sections", ()):
        name = SECTIONS.get(section["name"], section["name"])
        if name.endswith("participle"):
            yield from _participle(section["forms"], name)
            continue
        for person, forms in section["forms"].items():
            for form in forms:
                yield form, f"{name}, {PERSONS[person]}"


def _rows(p: PartOfSpeech) -> list[InflectedForm]:
    # forms that look like the word itself find it already
    keys = {form_key(form) for form, _ in forms_of(p.inflection or {})} - {loose(headword_sort_key(p.entry.headword)), ""}
    return [InflectedForm(part_of_speech_id=p.pk, key=key) for key in sorted(keys)]


def index(words: list[PartOfSpeech]) -> None:
    """Take in the stored tables of these words, in place of what they had before."""
    ids = [p.pk for p in words]
    for i in range(0, len(ids), 500):
        InflectedForm.objects.filter(part_of_speech__in=ids[i:i + 500]).delete()
    InflectedForm.objects.bulk_create((row for p in words for row in _rows(p)), batch_size=2000)


def entries_with_form(query: str) -> list[int]:
    """The entries that have this very form, not only a part of it."""
    key = form_key(query)
    return list(InflectedForm.objects.filter(key=key).values_list("part_of_speech__entry", flat=True).distinct()) if key else []


def exact_forms(table: dict, same: Callable[[str], bool]) -> list[dict]:
    """As ``matches``, of the forms for which ``same`` holds, even if they look like the word itself."""
    found: dict[str, list[str]] = {}
    for form, label in forms_of(table):
        if same(form) and label not in found.setdefault(form, []):
            found[form].append(label)
    return [{"form": form, "labels": labels} for form, labels in found.items()]


def matches(p: PartOfSpeech, table: dict, query: str) -> list[dict]:
    """Which forms of a word the query is: [{"form": "wadanes", "labels": ["genitive plural"]}]. If it was
    typed with long vowels and there is a form with just those, only that one."""
    key, found = form_key(query), {}
    if key == loose(headword_sort_key(p.entry.headword)):
        return []
    for form, label in forms_of(table):
        if form_key(form) == key and label not in found.setdefault(form, []):
            found[form].append(label)
    typed = classical(query.strip()).lower()
    if normalise(typed) != typed:
        found = {f: labels for f, labels in found.items() if f.lower() in (typed, f_for_p(typed))} or found
    return [{"form": form, "labels": labels} for form, labels in found.items()]
