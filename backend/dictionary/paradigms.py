"""Inflection tables kept with the words they are of (PartOfSpeech.inflection).

A stored table comes with a key made from all it was worked out from: the word, its grammar and the
rules themselves (the source of these modules). The forms can be searched by form_index.py. It is remade whenever
a part of speech is saved, and for every word by ``manage.py refresh_inflections``, which runs when
the server starts, so changed rules need nothing else. Should a stored table be out of date all the same (its entry was renamed in
the admin, say), the key gives it away and ``table_of`` works out the right one.
"""

import hashlib
import json
from pathlib import Path

from django.db import transaction
from django.utils import timezone

from . import conjugation, form_index, inflection
from .conjugation import STEMS, conjugate, regular_formed_stems, with_prefix
from .inflection import Withheld, inflect
from .models import Entry, EtymologyLink, PartOfSpeech

RULES = hashlib.sha256(b"".join(Path(f).read_bytes() for f in (inflection.__file__, conjugation.__file__, form_index.__file__, __file__))).hexdigest()
FIELDS = ["inflection", "inflection_key"]
VERB, STATIVE = PartOfSpeech.Pos.VERB, PartOfSpeech.Transitivity.STATIVE


# ---------------------------------------------------------------------------
# Verbs formed from others: kmeitei is conjugated like eitei
# ---------------------------------------------------------------------------

def _verbs(**lookup):
    return PartOfSpeech.objects.filter(pos=VERB, entry__kind=Entry.Kind.WORD, **lookup).select_related("entry").order_by("pk")


def _is_formed_from(word: str, base: str) -> bool:
    return len(base) < len(word) and word.endswith(base)


class Bases:
    """The verb that a verb is formed from: one its etymology derives it from, that it ends in.

    linked: the entries it is derived from, for a verb that isn't saved yet. known: the verbs that
    each verb is derived from, by entry, looked up beforehand when there are many to go through.
    """

    def __init__(self, linked=None, known=None):
        self.linked, self.known = linked, known

    @classmethod
    def of_all(cls):
        verbs, known = {}, {}
        for p in _verbs():
            verbs.setdefault(p.entry_id, p)
        links = EtymologyLink.objects.filter(derived=True).values_list("from_entry_id", "to_entry_id")
        for word, base in links:
            if word in verbs and base in verbs:
                known.setdefault(word, []).append(verbs[base])
        return cls(known=known)

    def base(self, p: PartOfSpeech) -> PartOfSpeech | None:
        if self.linked is not None:
            found = _verbs(entry__in=self.linked)
        elif self.known is not None:
            found = self.known.get(p.entry_id, [])
        else:
            found = _verbs(entry__in=EtymologyLink.objects.filter(from_entry=p.entry_id, derived=True).values("to_entry"))
        found = [b for b in found if _is_formed_from(p.entry.headword, b.entry.headword)]
        return max(found, key=lambda b: len(b.entry.headword), default=None)

    def irregular(self, p: PartOfSpeech) -> tuple[dict | None, PartOfSpeech | None]:
        """What is irregular about a verb, and the verb it has that from, if it isn't its own."""
        own = p.irregular
        if p.pos != VERB or p.entry.kind != Entry.Kind.WORD:
            return own, None
        if own and set(own) - {"past_stem"}:
            return own, None
        base = self.base(p)
        theirs = base and Bases(known=self.known).irregular(base)[0]
        if not theirs:
            return own, None
        prefix = p.entry.headword.removesuffix(base.entry.headword)
        return {**with_prefix(prefix, theirs), **(own or {})}, base


def update_compounds(base: PartOfSpeech) -> None:
    """Remake the stored tables of the verbs formed from one that was saved."""
    for p in _verbs(entry__in=EtymologyLink.objects.filter(to_entry=base.entry_id, derived=True).values("from_entry")):
        if _is_formed_from(p.entry.headword, base.entry.headword) and update(p):
            p.save(update_fields=FIELDS)  # and so on, for those formed from it


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------

def _key(p: PartOfSpeech, bases: Bases) -> str:
    basis = [RULES, p.entry.kind, p.entry.headword, p.pos, p.gender, p.transitivity, p.stem, p.number, p.stative_past,
             bases.irregular(p)[0]]
    return hashlib.sha256(json.dumps(basis, sort_keys=True).encode()).hexdigest()[:32]


def _work_out(p: PartOfSpeech, bases: Bases) -> dict:
    """The tables, or {"withheld": why there are none, "review": whether an editor should look}, and
    in either the word's special stems, by the names they have in ``irregular``."""
    irregular, _ = bases.irregular(p)
    stems = {k: irregular[k] for k in STEMS if (irregular or {}).get(k)}
    try:
        if p.entry.kind == Entry.Kind.AFFIX:
            raise Withheld("an affix")
        if p.pos == VERB:
            table = conjugate(p.entry.headword, stative=p.transitivity == STATIVE,
                              stative_past=p.stative_past, irregular=irregular)
        else:
            table = inflect(p.entry.headword, p.pos, p.gender, p.stem, p.number, irregular)
            stems = _automatic_stems(p) | stems
    except Withheld as e:
        table = {"withheld": e.reason, "review": e.review}
    return table | {"stems": stems}


def _automatic_stems(p: PartOfSpeech) -> dict:
    """The stems of a consonant stem that has none given."""
    if p.stem != PartOfSpeech.Stem.CONSONANT or (p.irregular or {}).get("stem"):
        return {}
    return {k: v for k, v in zip(STEMS, inflection.automatic_stems(p.entry.headword, p.gender, p.number)) if v}


def table_of(p: PartOfSpeech) -> dict:
    bases = Bases()
    return p.inflection if p.inflection is not None and p.inflection_key == _key(p, bases) else _work_out(p, bases)


def preview(*, kind: str, headword: str, irregular: dict | None, derived_from=(), **grammar) -> dict:
    """What the tables would be, for the editor. regular: without the single irregular forms;
    automatic: the stems that count while none are given, of a consonant stem, or of a verb's moods and participles
    and what it has from another verb; like: that verb;
    derived_from: the ids of the entries it is formed from."""
    p = PartOfSpeech(entry=Entry(kind=kind, headword=headword), irregular=irregular, **grammar)
    bases = Bases(linked=derived_from)
    table = _work_out(p, bases)
    theirs, like = bases.irregular(p)
    automatic = _automatic_stems(p) if headword.isalpha() else {}
    if p.pos == VERB:
        automatic = regular_formed_stems(headword, p.transitivity == STATIVE, theirs)
        if like:
            automatic |= {k: theirs[k] for k in STEMS if theirs.get(k)}
    if irregular is not None:
        p.irregular = {k: v for k, v in irregular.items() if k in STEMS or k == "by_gender"}
    regular = _work_out(p, bases)
    return {
        "inflection": None if "withheld" in table else table, "withheld": table.get("withheld", ""),
        "review": table.get("review", False),
        "regular": None if "withheld" in regular else regular, "automatic": automatic,
        "warning": inflection.stem_warning(headword, p.stem, p.number, irregular),
        "like": like.entry.headword if like else "",
    }


def update(p: PartOfSpeech, bases: Bases | None = None) -> bool:
    """Bring the word's stored table up to date, without saving → whether it wasn't."""
    bases = bases or Bases()
    key = _key(p, bases)
    if p.inflection is not None and p.inflection_key == key:
        return False
    p.inflection, p.inflection_key = _work_out(p, bases), key
    return True


def refresh_all() -> int:
    """Bring every stored table up to date → how many weren't."""
    with transaction.atomic():
        bases = Bases.of_all()
        stale = [p for p in PartOfSpeech.objects.select_related("entry").defer("entry__search_text", "entry__notes")
                 if update(p, bases)]
        PartOfSpeech.objects.bulk_update(stale, FIELDS, batch_size=200)
        form_index.index(stale)
    return len(stale)


def mark_for_review(pos=()) -> list[Entry]:
    """Mark the entries whose grammar or irregular forms look wrong or were not understood, saying
    why in the review note → those newly marked. One that has the same reason noted is left as it is.
    pos: only these parts of speech."""
    marked = {}
    words = PartOfSpeech.objects.select_related("entry").order_by("entry_id", "order")
    with transaction.atomic():
        for p in words.filter(pos__in=pos) if pos else words:
            table = table_of(p)
            if not table.get("review"):
                continue
            entry = marked.get(p.entry_id, p.entry)
            reason = f"• {'Conjugation' if p.pos == VERB else 'Declension'}: {table['withheld']}"
            if reason in entry.review_note:
                continue
            entry.review_note = f"{entry.review_note}\n{reason}".strip()
            entry.needs_review, entry.updated_at = True, timezone.now()  # so an open editor can't save over it
            marked[entry.pk] = entry
        Entry.objects.bulk_update(marked.values(), ["review_note", "needs_review", "updated_at"], batch_size=200)
    return list(marked.values())
