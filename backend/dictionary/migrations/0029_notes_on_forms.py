"""Carry the old notes on irregular forms (“wadar·⏎wadan· (pl)”) over to the fields that took their
place. The notes stay as they are, for editors to read; from here on nothing goes by them."""

import re
import unicodedata

from django.db import migrations, models
from django.utils import timezone

CASES = ("nominative", "accusative", "genitive", "dative")
NUMBERS = {"mī": "singular", "tū": "singular", "sī": "singular", "wī": "plural", "nī": "plural", "jū": "plural",
           "esanes": "plural", "kruwanes": "plural"}  # words of one number only

# Verbs, and words whose notes need reading by a person: {headword: irregular}.
STEMS = {
    "knaitei": "knaj", "traitei": "trai", "suktei": "sug", "nēmūsei": "nēmw", "gnitei": "gnj", "etignitei": "etignj",
    "mettei": "med", "rūtei": "rū", "delftei": "delb", "auttei": "aud", "klāttei": "klād", "steftei": "steb",
    "geuftei": "geub", "urektei": "ureg", "ektei": "eg", "frnektei": "frneg", "tmttei": "tmd",
    "lūsei": "luw",  # luwa, lūte (Grammar page)
    "kmeis": "kmē", "knais": "knaj", "kerd": "kerd", "esanes": "esan", "kruwanes": "kruwan",
    "akrgēn": "akrgenes",  # as -gēn, -genes-
}
READ = {
    **{word: {"stem": stem} for word, stem in STEMS.items()},
    "waidusei": {"stem": "waid", "plural_stem": "wid"},
    "gjewar": {"stem": "gjewar", "plural_stem": "gjewan"},
    "krfas": {"stem": "krfas", "forms": {"neuter": {"plural": {"nominative": ["krefsā"], "accusative": ["krefsā"]}}}},
    "welas": {"comparatives": ["weljās", "badjās"]},
    # ēja “I went”, dā “I put” (Grammar page). What eitei's notes say is in 0032.
    "eitei": {"past_stem": "ēj"}, "dātei": {"past_stem": "da"},
}
# What of those is only part of what the notes say: still for an editor to look at.
IN_PART = {"dātei", "kerd"}

# Pronouns, all of whose forms are noted: {headword: {number: “nominative accusative genitive dative”}}.
PRONOUNS = {
    "mī": {"singular": "mī me mēn/men mai"}, "tū": {"singular": "tū te tūs/twi tai"},
    "wī": {"plural": "wī wi urām/uram uwe"}, "nī": {"plural": "nī ni nsrām/nsram nme"}, "jū": {"plural": "jū je iswām/iswam iswe"},
    "ēn": {"singular": "ēn enm ens eni", "plural": "enes enms enām enmas"},
    "anā": {"singular": "anā anām anās anai", "plural": "enes enms enām enmas"},
    "sī": {"singular": "sī sīm sīs sai"},
    "ed": {"singular": "ed ed ēs esi", "plural": "sā sā sās sai"},
    "qi": {"singular": "qi qim qes qei", "plural": "qī qims qām qimas"},
    "qad": {"singular": "qad qad qes qei", "plural": "qī qims qām qimas"},
}

_STEM = re.compile(r"([^\W\d_]+)[·-]*\s*(?:\((pl|compound|combining)\))?")
# About other words (feminines, neuters), duals and compounds.
_ASIDE = re.compile(r"[^\W\d_]+[·-]?\s*\((?:f|fem|n|neut|du|poetic, du|collective, f|compound|combining)\)")
_BREAK = re.compile(r"[\n;]|,(?![^(]*\))")
_AFFIX = re.compile(r"-([^\s·|]+)·(?:\s*\|\s*-([^\s·|]+)·\s*\(pl\))?")
_PLAIN = str.maketrans("āēīūjw", "aeiuiu")


def _resembles(stem, headword):
    plain = [re.sub("(i|u)\\1", r"\1", w.translate(_PLAIN)) for w in (stem, headword)]
    return plain[1] in (plain[0], plain[0] + "s")


def read(headword, stem_type, notes, affix=False):
    """The notes as ``irregular``, or None where they are not understood."""
    notes = unicodedata.normalize("NFC", notes).strip()
    if affix:
        m = _AFFIX.fullmatch(notes)
        return m and {k: v for k, v in zip(("stem", "plural_stem"), m.groups()) if v}
    if headword in READ:
        return READ[headword]
    stems = {}
    for note in filter(None, (n.strip() for n in _BREAK.split(notes))):
        if _ASIDE.fullmatch(note):
            continue
        m = _STEM.fullmatch(note)
        key = "plural_stem" if m and m[2] else "stem"
        if not m or key in stems or stem_type != "cons stem":
            return None
        stems[key] = m[1]
    if "stem" in stems and not _resembles(stems["stem"], headword) or set(stems) == {"plural_stem"}:
        return None
    return stems


def carry_over(apps, schema_editor):
    PartOfSpeech = apps.get_model("dictionary", "PartOfSpeech")
    for p in PartOfSpeech.objects.filter(irregular__isnull=True).exclude(inflection_notes="").select_related("entry"):
        entry, word = p.entry, p.entry.headword
        if p.pos == "pronoun" and word in PRONOUNS:
            found = {"forms": {p.gender: {
                number: {case: form.split("/") for case, form in zip(CASES, forms.split())}
                for number, forms in PRONOUNS[word].items()}}}
        else:
            found = read(word, p.stem, p.inflection_notes, affix=entry.kind == "affix")
        if entry.kind == "word" and found:
            p.number = p.number or NUMBERS.get(word, "")
        if found:
            p.irregular = found
            p.save(update_fields=["irregular", "number"])
        # A word that had a table worked out before this was looked at then, and marked if need be.
        if entry.kind == "word" and (found is None or word in IN_PART) and p.inflection is None:
            entry.review_note = f"{entry.review_note}\n• Irregular forms: check these old notes on them: {p.inflection_notes}".strip()
            entry.needs_review, entry.updated_at = True, timezone.now()
            entry.save(update_fields=["review_note", "needs_review", "updated_at"])


class Migration(migrations.Migration):

    dependencies = [
        ("dictionary", "0028_stative_past"),
    ]

    operations = [
        migrations.AlterField(
            model_name="partofspeech",
            name="inflection_notes",
            field=models.TextField(
                blank=True,
                help_text="What was written of irregular forms before there were fields for them. Nothing goes by it any more.",
            ),
        ),
        migrations.AlterField(
            model_name="partofspeech",
            name="irregular",
            field=models.JSONField(
                blank=True, null=True,
                help_text="Irregular stems and forms, as inflection.inflect and conjugation.conjugate take them.",
            ),
        ),
        migrations.RunPython(carry_over, migrations.RunPython.noop),
    ]
