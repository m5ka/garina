"""Reading and saving the site's pages and the works."""

from django.db import transaction
from django.db.models import BooleanField, Case, Q, Value, When

from dictionary import pictures as picture_files
from dictionary.homonyms import relink
from dictionary.models import Picture
from dictionary.services import EditConflict, EntryGone, ValidationFailed, _json_safe, _ms
from dictionary.spelling import classical_links, linked_words
from dictionary.text import normalise
from wiki.text import picture_ids, slugify

from . import files
from .models import Document, Page, Text, TextRevision, Work

RESERVED_SLUGS = {"new"}  # an address the app uses itself: /works/new
WORK_FIELDS = ("kind", "status", "medium", "author", "original_title", "translator")


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _summary(text: Text) -> dict:
    return {"slug": text.slug, "title": text.title, "summary": text.summary, "updated_at": text.updated_at}


def _parts(text: Text) -> list[str]:
    """The names of its fields in Markdown."""
    return ["body"] if isinstance(text, Page) else ["preface", "body"]


def _markdown(text: Text) -> list[str]:
    return [getattr(text, part) for part in _parts(text)]


def _full(text: Text) -> dict:
    return {**_summary(text), **dict(zip(_parts(text), _markdown(text))), "linked_words": linked_words(*_markdown(text)),
            "pictures": [picture_files.serialize(p) for p in pictures_of(text)]}


def find_page(slug: str) -> Page | None:
    """One of the site's pages, not in the database yet if nothing was written there."""
    if slug not in Page.TITLES:
        return None
    return Page.objects.filter(slug=slug).first() or Page(slug=slug, title=Page.TITLES[slug])


def pictures_of(text: Text) -> list[Picture]:
    return list(text.pictures.all()) if text.pk else []


def serialize_page(page: Page) -> dict:
    return _full(page)


def _work_fields(work: Work) -> dict:
    return {f: getattr(work, f) for f in WORK_FIELDS}


def serialize_work(work: Work) -> dict:
    return {**_full(work), **_work_fields(work), "document": files.serialize(work.document)}


def list_works() -> list[dict]:
    works = Work.objects.defer("body", "preface").annotate(
        has_text=Case(When(body="", then=Value(False)), default=Value(True), output_field=BooleanField()))
    return [{**_summary(w), **_work_fields(w), "has_text": w.has_text, "has_document": w.document_id is not None}
            for w in works]


def _record(text: Text, action: str, *, user) -> None:
    is_page = isinstance(text, Page)
    snapshot = {**_summary(text), **dict(zip(_parts(text), _markdown(text)))}
    if not is_page:
        snapshot |= {**_work_fields(text), "document": text.document.filename if text.document else None}
    link = {} if action == "deleted" else {"page" if is_page else "work": text}
    TextRevision.objects.create(**link, title=text.title, user=user, action=action, snapshot=_json_safe(snapshot))


def _check_unchanged(text: Text, base_updated_at, what: str) -> None:
    """Refuse to save over changes made since the editor opened the text."""
    current = type(text).objects.filter(pk=text.pk).values_list("updated_at", flat=True).first()
    if current is None:
        raise EntryGone(f"This {what} has been deleted in the meantime.")
    if base_updated_at and _ms(current) != _ms(base_updated_at):
        raise EditConflict(
            f"Someone else saved this {what} after you opened it. Your changes have not been "
            "saved yet: reload to see theirs, or save yours over them.")


def _fill(text: Text, data, *, user) -> None:
    text.title = _one_line(data.title)
    if not text.title:
        raise ValidationFailed("It needs a title.")
    text.summary = _one_line(data.summary)
    for part in _parts(text):
        setattr(text, part, classical_links(getattr(data, part).replace("\r\n", "\n").strip()))
    text.updated_by = user


def _set_pictures(text: Text) -> None:
    text.pictures.set(Picture.objects.filter(pk__in=picture_ids("\n\n".join(_markdown(text)))))


def save_page(page: Page, data, *, user) -> Page:
    with transaction.atomic():
        created = page.pk is None
        if not created:
            _check_unchanged(page, data.base_updated_at, "page")
        _fill(page, data, user=user)
        page.save(force_insert=created, force_update=not created)
        _set_pictures(page)
        _record(page, "created" if created else "updated", user=user)
    return page


def _claim_slug(data, work: Work) -> str:
    slug = slugify(data.slug) or slugify(data.title)
    if not slug:
        raise ValidationFailed("Give the work an address: its title has no letters from a to z to make one from.")
    if slug in RESERVED_SLUGS:
        raise ValidationFailed(f"“{slug}” is used by the site itself: choose another address.")
    taken = Work.objects.filter(slug=slug).exclude(pk=work.pk).first()
    if taken:
        raise ValidationFailed(f"There is already a work at /works/{slug}: “{taken.title}”. Choose another address.")
    return slug


def _medium(name: str) -> str:
    """The media type as other works write it: “poem” joins the Poems."""
    name = _one_line(name)
    for known in Work.objects.exclude(medium="").values_list("medium", flat=True).distinct():
        if known.casefold() == name.casefold():
            return known
    return name[:1].upper() + name[1:]


def _document(pk: int | None, work: Work) -> Document | None:
    if pk is None:
        return None
    document = Document.objects.filter(pk=pk).first()
    if document is None:
        raise ValidationFailed("The PDF is no longer there: upload it again.")
    if Work.objects.filter(document=document).exclude(pk=work.pk).exists():
        raise ValidationFailed("The PDF belongs to another work.")
    return document


def save_work(data, *, user, work: Work | None = None) -> Work:
    with transaction.atomic():
        created = work is None
        if not created:
            _check_unchanged(work, data.base_updated_at, "work")
        work = work or Work()
        before = work.document
        _fill(work, data, user=user)
        work.slug = _claim_slug(data, work)
        work.sort_title = normalise(work.title)[:200]
        work.kind, work.status, work.medium = data.kind, data.status, _medium(data.medium)
        work.author, work.translator = _one_line(data.author), _one_line(data.translator)
        work.original_title = _one_line(data.original_title)
        work.document = _document(data.document, work)
        work.save(force_insert=created, force_update=not created)
        _set_pictures(work)
        _record(work, "created" if created else "updated", user=user)
        if before and before != work.document:
            transaction.on_commit(lambda: files.delete(before))
    return work


def delete_work(work: Work, *, user) -> None:
    with transaction.atomic():
        _record(work, "deleted", user=user)
        document = work.document
        work.delete()
        if document:
            transaction.on_commit(lambda: files.delete(document))


def linking_to_entries(model, address: str = "(/entry/"):
    """The pages or works with this in their Markdown."""
    where = Q(body__contains=address)
    if model is Work:
        where |= Q(preface__contains=address)
    return model.objects.filter(where)


def relink_entry(old: int, new: int, *, user) -> None:
    """An entry was merged into another: lead the texts' links to it there."""
    for model in (Page, Work):
        for text in linking_to_entries(model, f"/entry/{old}"):
            before = _markdown(text)
            for part in _parts(text):
                setattr(text, part, relink(getattr(text, part), old, new))
            if _markdown(text) != before:
                text.updated_by = user
                text.save(update_fields=[*_parts(text), "updated_by", "updated_at"])
                _record(text, "updated", user=user)
