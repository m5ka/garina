"""Varieties (dialects) of Oderian and the pages about them."""

from collections import Counter

from django.db import transaction
from django.utils import timezone

from wiki.text import excerpt, picture_ids, slugify

from . import pictures as picture_files
from .models import Entry, Gloss, Picture, Variety, VarietyForms
from .services import EditConflict, EntryGone, ValidationFailed, _ms
from .spelling import classical_links, linked_words

RESERVED_SLUGS = {"new"}  # an address the app uses itself: /variety/new


def find_variety(slug: str) -> Variety:
    variety = Variety.objects.filter(slug=slug).first()
    if variety is None:
        raise EntryGone("There is no variety at this address.")
    return variety


def _summary(variety: Variety, count: int) -> dict:
    return {"id": variety.id, "slug": variety.slug, "name": variety.name, "excerpt": variety.excerpt,
            "entry_count": count}


def _words(**lookup) -> set[tuple[int, int]]:
    """(variety id, entry id) of the words that belong to a variety, or have a form or meaning in it."""
    return {
        *VarietyForms.objects.filter(**lookup).values_list("variety_id", "entry_id"),
        *Entry.varieties.through.objects.filter(**lookup).values_list("variety_id", "entry_id"),
        *Gloss.varieties.through.objects.filter(**lookup).values_list("variety_id", "gloss__part_of_speech__entry_id"),
    }


def serialize_varieties() -> list[dict]:
    counts = Counter(variety_id for variety_id, _ in _words())
    return [_summary(v, counts[v.pk]) for v in Variety.objects.defer("body")]


def serialize_variety(variety: Variety) -> dict:
    return {
        **_summary(variety, len(_words(variety=variety))), "body": variety.body, "updated_at": variety.updated_at,
        "linked_words": linked_words(variety.body),
        "pictures": [picture_files.serialize(p) for p in variety.pictures.all()],
    }


def save_variety(data, *, user, variety: Variety | None = None) -> Variety:
    name = " ".join(data.name.split())
    if not name:
        raise ValidationFailed("The variety needs a name.")
    slug = slugify(data.slug) or slugify(name)
    if not slug:
        raise ValidationFailed("Give the variety an address: its name has no letters from a to z to make one from.")
    if slug in RESERVED_SLUGS:
        raise ValidationFailed(f"“{slug}” is used by the site itself: choose another address.")
    with transaction.atomic():
        created = variety is None
        if not created:
            current = Variety.objects.filter(pk=variety.pk).values_list("updated_at", flat=True).first()
            if current is None:
                raise EntryGone("This variety has been deleted in the meantime.")
            if data.base_updated_at and _ms(current) != _ms(data.base_updated_at):
                raise EditConflict(
                    "Someone else saved this variety after you opened it. Your changes have not been "
                    "saved yet: reload to see theirs, or save yours over them.")
        variety = variety or Variety()
        for other in Variety.objects.exclude(pk=variety.pk).only("name", "slug"):
            if other.name.casefold() == name.casefold():
                raise ValidationFailed(f"There is already a variety called “{other.name}”.")
            if other.slug == slug:
                raise ValidationFailed(f"“{other.name}” already has the address /variety/{slug}: choose another one.")
        variety.name, variety.slug, variety.updated_by = name, slug, user
        variety.body = classical_links(data.body.replace("\r\n", "\n").strip())
        variety.excerpt = excerpt(variety.body)
        variety.save(force_insert=created, force_update=not created)
        variety.pictures.set(Picture.objects.filter(pk__in=picture_ids(variety.body)))
    return variety


def delete_variety(variety: Variety) -> None:
    """Delete a variety and the forms in it; its words and meanings stay, without the mark."""
    with transaction.atomic():
        entries = list(Entry.objects.filter(pk__in=[entry_id for _, entry_id in _words(variety=variety)]))
        variety.delete()
        for entry in entries:
            entry.refresh_search()
        # they changed too: someone editing one must not save an old version over it
        Entry.objects.filter(pk__in=[e.pk for e in entries]).update(updated_at=timezone.now())
