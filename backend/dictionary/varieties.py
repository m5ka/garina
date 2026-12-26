"""Varieties (dialects) of Oderian: their pages, and the words that have a form in them."""

from django.db import transaction
from django.db.models import Count, Prefetch
from django.utils import timezone

from wiki.text import excerpt, picture_ids, slugify

from . import pictures as picture_files
from .models import Entry, Picture, Variety, VarietyForms
from .services import EditConflict, EntryGone, ValidationFailed, _ms, homonym_numbers, link_summary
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


def serialize_varieties() -> list[dict]:
    return [_summary(v, v.n) for v in Variety.objects.defer("body").annotate(n=Count("entry_forms")).order_by("name")]


def serialize_variety(variety: Variety) -> dict:
    words = Entry.objects.filter(variety_forms__variety=variety).order_by("search_headword", "id").prefetch_related(
        "parts_of_speech__glosses",
        Prefetch("variety_forms", queryset=VarietyForms.objects.filter(variety=variety), to_attr="here"),
    )
    words = list(words)
    numbers = homonym_numbers({e.headword for e in words})
    return {
        **_summary(variety, len(words)), "body": variety.body, "updated_at": variety.updated_at,
        "linked_words": linked_words(variety.body),
        "pictures": [picture_files.serialize(p) for p in variety.pictures.all()],
        "words": [{**link_summary(e, numbers), "forms": e.here[0].forms} for e in words],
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
    """Delete a variety and the forms in it; the words themselves stay."""
    with transaction.atomic():
        entries = list(Entry.objects.filter(variety_forms__variety=variety))
        variety.delete()
        for entry in entries:
            entry.refresh_search()
        # they changed too: someone editing one must not save an old version over it
        Entry.objects.filter(pk__in=[e.pk for e in entries]).update(updated_at=timezone.now())
