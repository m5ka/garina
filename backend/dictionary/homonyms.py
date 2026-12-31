"""Correcting which parts of speech belong together: splitting one off into an entry of its own
(a homonym), and merging an entry into a homonym as further parts of speech.

The parts of speech themselves move, so their meanings keep their examples, pictures and topics.
"""

import re

from django.db import transaction
from django.utils import timezone

from . import recordings
from .models import Borrowing, Entry, EntryRoot, EtymologyLink, Gloss, Revision, Variety, VarietyForms, WordOfDay
from .services import MAX_GLOSSES, EntryGone, ValidationFailed, _json_safe, entry_queryset, serialize_entry
from .synonyms import PAIRS, delete_small_groups, drop_covered_pairs, gloss_key, members
from .synonyms import touch as _touch

MAX_PARTS = 20  # parts of speech in one entry, as in schemas.EntryIn


def _record(entry_id: int, action: str, user) -> Entry:
    fresh = entry_queryset().get(pk=entry_id)
    Revision.objects.create(entry=fresh, headword=fresh.headword, user=user, action=action,
                            snapshot=_json_safe(serialize_entry(fresh, editor=True, tables=False)))
    return fresh


def _meanings(**lookup) -> set[str]:
    return {gloss_key(t) for t in Gloss.objects.filter(**lookup).values_list("text", flat=True)} - {""}


def _copy_origin(entry: Entry, new: Entry) -> None:
    """Give a new entry the etymology links, languages, roots and cognates of another."""
    EtymologyLink.objects.bulk_create([
        EtymologyLink(from_entry=new, to_entry_id=link.to_entry_id, derived=link.derived)
        for link in EtymologyLink.objects.filter(from_entry=entry).order_by("pk")
    ])
    Borrowing.objects.bulk_create([
        Borrowing(entry=new, language_id=b.language_id, kind=b.kind, order=b.order) for b in entry.borrowings.all()
    ])
    EntryRoot.objects.bulk_create([
        EntryRoot(entry=new, root_id=r.root_id, source=r.source, order=r.order) for r in entry.root_links.all()
    ])
    copies = {}
    for c in entry.cognates.all():  # parents come before their children
        old_id, c.pk, c.entry, c.parent = c.pk, None, new, copies.get(c.parent_id)
        c._state.adding = True
        c.save()
        copies[old_id] = c


def split_entry(entry_id: int, pos_id: int, *, etymology: str = "copy", user) -> Entry:
    """Move a part of speech into a new entry with the same spelling → the new entry.

    With etymology="copy", the new entry starts with a copy of the origin (etymology, links,
    languages, roots, cognates), as the importer only joins rows with the same etymology. With
    "derived", it is formed from the entry instead: its etymology is just the headword, linked to
    the entry, and the origin stays there. Synonyms, words under “See also” and groups follow the
    meaning they share. Notes, links to articles and sites, and the words derived from the entry
    stay with it.
    """
    with transaction.atomic():
        entry = Entry.objects.filter(pk=entry_id).first()
        if entry is None:
            raise EntryGone("This entry has been deleted in the meantime.")
        pos = entry.parts_of_speech.filter(pk=pos_id).first()
        if pos is None:
            raise ValidationFailed("This part of speech is no longer in the entry. Reload it and try again.")
        if not pos.glosses.exists():
            raise ValidationFailed("This part of speech has no meanings, so it can't be an entry of its own.")
        if not Gloss.objects.filter(part_of_speech__entry=entry).exclude(part_of_speech=pos).exists():
            raise ValidationFailed("This is the only part of speech with meanings: there is nothing to split.")

        coined = pos.glosses.exclude(date_added=None).order_by("date_added").values_list("date_added", flat=True).first()
        new = Entry.objects.create(
            kind=entry.kind, headword=entry.headword, recording=entry.recording, forms=entry.forms,
            etymology=entry.headword if etymology == "derived" else entry.etymology,
            date_added=coined or entry.date_added, source=entry.source, updated_by=user,
        )
        VarietyForms.objects.bulk_create([
            VarietyForms(entry=new, variety_id=v.variety_id, forms=v.forms).with_key() for v in entry.variety_forms.all()
        ])
        new.varieties.set(entry.varieties.all())
        pos.entry, pos.order = new, 0
        pos.save(update_fields=["entry", "order"])

        if etymology == "derived":
            EtymologyLink.objects.create(from_entry=new, to_entry=entry, derived=True)
        else:
            _copy_origin(entry, new)

        moved, left = _meanings(part_of_speech=pos), _meanings(part_of_speech__entry=entry)
        for pairs in PAIRS.values():
            for other in getattr(entry, pairs).all():
                shared = _meanings(part_of_speech__entry=other)
                if shared & moved:
                    getattr(new, pairs).add(other)
                    if not shared & left:
                        getattr(entry, pairs).remove(other)
                    _touch([other.pk])
        _split_groups(entry, new, moved, left)

        entry.updated_by = user
        entry.save()
        entry.refresh_search()
        new.refresh_search()
        _record(entry.pk, "split", user)
        return _record(new.pk, "created", user)


def _split_groups(entry: Entry, new: Entry, moved: set[str], left: set[str]) -> None:
    """Put a split-off entry in the groups for the meanings it took along; the entry stays
    in those it still has the meaning of, and in those whose meaning is in neither."""
    for group in list(entry.word_groups.all()):
        others = members([group.pk]) - {entry.pk}
        shared = {gloss_key(group.meaning)} - {""}
        if not shared:  # it doesn't say: what all the others have in common
            shared = set.intersection(*(_meanings(part_of_speech__entry=pk) for pk in others)) if others else set()
        if shared & moved:
            new.word_groups.add(group)
            if not shared & left:
                entry.word_groups.remove(group)
            _touch(others)


def merge_entry(entry_id: int, into_id: int, *, user) -> Entry:
    """Move everything of an entry into its homonym, and delete it → the homonym.

    Nothing is lost: what both have is joined, and links to the entry (from etymologies, synonyms,
    “See also”, notes, wiki articles, pages, works and their authors) lead to the homonym instead.
    """
    from library.services import relink_entry as relink_texts  # these import this app
    from wiki.services import relink_entry

    with transaction.atomic():
        entry, into = (Entry.objects.filter(pk=pk).first() for pk in (entry_id, into_id))
        if entry is None or into is None:
            raise EntryGone("One of these entries has been deleted in the meantime.")
        if entry.pk == into.pk:
            raise ValidationFailed("Choose a different entry to merge into.")
        if entry.headword != into.headword or entry.kind != into.kind:
            raise ValidationFailed("Only entries of the same kind that are spelled the same can be merged.")
        parts = list(into.parts_of_speech.all())
        added = list(entry.parts_of_speech.all())
        if len(parts) + len(added) > MAX_PARTS:
            raise ValidationFailed(f"An entry can have at most {MAX_PARTS} parts of speech.")
        if Gloss.objects.filter(part_of_speech__entry__in=[entry, into]).count() > MAX_GLOSSES:
            raise ValidationFailed(f"An entry can have at most {MAX_GLOSSES} meanings.")

        Revision.objects.create(entry=None, headword=entry.headword, user=user, action="merged away",
                                snapshot=_json_safe(serialize_entry(entry_queryset().get(pk=entry.pk), editor=True, tables=False)))

        # meanings without a date of their own were coined with their entry: keep that date
        coined = min((e.date_added for e in (entry, into) if e.date_added), default=None)
        for e in (entry, into):
            if e.date_added and e.date_added != coined:
                Gloss.objects.filter(part_of_speech__entry=e, date_added=None).update(date_added=e.date_added)
        _join_varieties(entry, into)
        start = max((p.order for p in parts), default=-1) + 1
        for i, pos in enumerate(added):
            pos.entry, pos.order = into, start + i
            pos.save(update_fields=["entry", "order"])

        def joined(field, separator):
            texts = (getattr(e, field).strip() for e in (into, entry))
            return separator.join(dict.fromkeys(t for t in texts if t))

        # an etymology that is just the word itself pointed at the other entry
        for e in (entry, into):
            if e.etymology.strip() == e.headword:
                e.etymology = ""
        into.etymology = joined("etymology", "; ")
        into.notes = joined("notes", "\n\n")
        into.review_note = joined("review_note", "\n")
        into.needs_review = into.needs_review or entry.needs_review
        into.forms = list(dict.fromkeys([*into.forms, *entry.forms]))
        into.date_added = coined
        into.recording = into.recording or entry.recording  # they are spelled the same: one is enough
        into.updated_by = user
        into.save()

        _move_etymology_links(entry, into)
        for pairs in PAIRS.values():
            others = list(getattr(entry, pairs).exclude(pk=into.pk))
            getattr(into, pairs).remove(entry)
            getattr(into, pairs).add(*others)
            _touch([o.pk for o in others])
        groups = list(entry.word_groups.values_list("pk", flat=True))
        _touch(members(groups) - {entry.pk, into.pk})
        into.word_groups.add(*groups)
        _move_rows(entry.borrowings.all(), into.borrowings.all(), into, lambda b: (b.language_id, b.kind))
        _move_rows(entry.root_links.all(), into.root_links.all(), into, lambda r: r.root_id)
        _move_rows(entry.see_also.all(), into.see_also.all(), into, lambda s: (s.url, s.article_id))
        _move_cognates(entry, into)
        _join_variety_forms(entry, into)
        relink_entry(entry.pk, into.pk, user=user)
        relink_texts(entry.pk, into.pk, user=user)
        for other in Entry.objects.filter(notes__contains=f"/entry/{entry.pk}"):
            notes = relink(other.notes, entry.pk, into.pk)
            if notes != other.notes:
                Entry.objects.filter(pk=other.pk).update(notes=notes, updated_at=timezone.now())
        for variety in Variety.objects.filter(body__contains=f"/entry/{entry.pk}"):
            body = relink(variety.body, entry.pk, into.pk)
            if body != variety.body:
                variety.body, variety.updated_by = body, user
                variety.save(update_fields=["body", "updated_by", "updated_at"])

        WordOfDay.objects.filter(entry=entry).update(entry=into)

        entry.delete()
        delete_small_groups()
        drop_covered_pairs(into.word_groups.values_list("pk", flat=True))
        recordings.delete_unused({entry.recording_id})
        into.refresh_search()
        return _record(into.pk, "merged", user)


def relink(markdown: str, old: int, new: int) -> str:
    """Markdown with its links to one entry, [bāgs](/entry/12), leading to another."""
    return re.sub(rf"(\]\(\s*<?/entry/){old}(?!\d)", rf"\g<1>{new}", markdown)


def _move_etymology_links(entry: Entry, into: Entry) -> None:
    """Links from and to the entry; one that both have counts as derived if either does."""
    for near, far in (("from_entry", "to_entry"), ("to_entry", "from_entry")):
        have = {getattr(link, f"{far}_id"): link for link in EtymologyLink.objects.filter(**{near: into})}
        for link in EtymologyLink.objects.filter(**{near: entry}).order_by("pk"):
            other = getattr(link, f"{far}_id")
            if near == "to_entry" and other != into.pk:
                _touch([other])
            if other == into.pk:
                continue  # between the two: goes with the entry
            if other in have:
                if link.derived and not have[other].derived:
                    EtymologyLink.objects.filter(pk=have[other].pk).update(derived=True)
            else:
                EtymologyLink.objects.filter(pk=link.pk).update(**{near: into})


def _move_rows(rows, existing, into: Entry, key) -> None:
    """Move an entry's rows after those its homonym has, leaving out what is there already."""
    existing = list(existing)
    have = {key(r) for r in existing}
    order = max((r.order for r in existing), default=-1) + 1
    for row in rows:
        if key(row) not in have:
            row.entry, row.order = into, order
            row.save(update_fields=["entry", "order"])
            order += 1


def _join_varieties(entry: Entry, into: Entry) -> None:
    """If the two belong to different varieties (or one to none), say so of their meanings, before
    these are joined: else the standard ones would become dialectal, or the other way round."""
    theirs, ours = set(entry.varieties.all()), set(into.varieties.all())
    if theirs == ours:
        return
    for e, varieties in ((entry, theirs), (into, ours)):
        for gloss in Gloss.objects.filter(part_of_speech__entry=e, parent=None, varieties=None):
            gloss.varieties.set(varieties)
    into.varieties.set(theirs | ours if theirs and ours else ())


def _join_variety_forms(entry: Entry, into: Entry) -> None:
    have = {v.variety_id: v for v in into.variety_forms.all()}
    for row in entry.variety_forms.all():
        same = have.get(row.variety_id)
        if same:
            same.forms = list(dict.fromkeys([*same.forms, *row.forms]))
            same.save(update_fields=["forms"])
        else:
            row.entry = into
            row.save(update_fields=["entry"])


def _move_cognates(entry: Entry, into: Entry) -> None:
    """As _move_rows, for a tree: cognates under one that is there already go under that one."""
    existing = list(into.cognates.all())
    have = {(c.parent_id, c.language_id, c.form): c.pk for c in existing}
    order = max((c.order for c in existing), default=-1) + 1
    now = {None: None}  # id in the entry → id in the homonym
    for c in entry.cognates.all():  # parents come before their children
        parent = now.get(c.parent_id)
        same = have.get((parent, c.language_id, c.form))
        now[c.pk] = same or c.pk
        if same is None:
            c.entry, c.parent_id, c.order = into, parent, order
            c.save(update_fields=["entry", "parent", "order"])
            order += 1
