"""Reading and saving articles."""

from django.db import transaction
from django.db.models import Count, Prefetch

from accounts.models import display_name
from dictionary import pictures as picture_files
from dictionary.homonyms import relink
from dictionary.models import Picture, Tag
from dictionary.services import (
    EditConflict, EntryGone, ValidationFailed, _json_safe, _ms, entry_queryset, homonym_numbers, link_summary,
)
from dictionary.spelling import classical_links, linked_words
from dictionary.text import normalise

from .models import Article, ArticleRevision, FormerSlug, Section
from .text import RESERVED_SLUGS, excerpt, picture_ids, plain_text, slugify
from .wikipedia import wikipedia_title, wikipedia_url

RECENT = 6
ACTIVITY = 10


def article_queryset():
    return Article.objects.select_related("thumbnail").prefetch_related(Prefetch("tags", queryset=Tag.objects.only("id", "name")))


def find_article(slug: str, section: str) -> Article | None:
    """The article at an address in a section, or that used to be there."""
    qs = article_queryset().filter(section=section)
    return qs.filter(slug=slug).first() or qs.filter(former_slugs__slug=slug).first()


def summary(article: Article) -> dict:
    return {"id": article.id, "section": article.section, "slug": article.slug, "title": article.title,
            "translation": article.translation, "excerpt": article.excerpt,
            "thumbnail": picture_files.serialize_thumbnail(article.thumbnail), "tags": [t.id for t in article.tags.all()],
            "created_at": article.created_at, "updated_at": article.updated_at}


def serialize_article(article: Article) -> dict:
    entries = list(entry_queryset().filter(see_also__article=article).distinct().order_by("search_headword", "id"))
    numbers = homonym_numbers({e.headword for e in entries})
    return {
        **summary(article), "wikipedia": article.wikipedia, "wikipedia_url": wikipedia_url(article.wikipedia),
        "body": article.body, "linked_words": linked_words(article.body),
        "pictures": [picture_files.serialize(p) for p in article.pictures.all()],
        "entries": [link_summary(e, numbers) for e in entries],
    }


def article_counts(section: str) -> dict[int, int]:
    """{topic id: how many articles of the section are in it}"""
    rows = Article.tags.through.objects.filter(article__section=section).values("tag_id").annotate(n=Count("id"))
    return {r["tag_id"]: r["n"] for r in rows}


def recent_activity(section: str, *, editor: bool) -> list[dict]:
    """The latest change to each of the section's articles changed last. Deletions, and who made a change,
    are shown to editors only (as with the dictionary's revisions)."""
    revisions = ArticleRevision.objects.select_related("article", "user").defer("snapshot", "article__body", "article__search_text")
    revisions = revisions.filter(section=section)
    if not editor:
        revisions = revisions.filter(article__isnull=False)
    out, seen = [], set()
    for r in revisions[:200]:
        if r.article_id in seen:
            continue
        if r.article_id is None and r.action != "deleted":
            continue  # earlier changes to an article deleted since
        if r.article_id is not None:
            seen.add(r.article_id)
        out.append({
            "title": r.article.title if r.article else r.title, "slug": r.article.slug if r.article else None,
            "action": r.action, "created_at": r.created_at,
            "user": display_name(r.user) if editor else None,
        })
        if len(out) == ACTIVITY:
            break
    return out


def _snapshot(article: Article) -> dict:
    fields = {k: v for k, v in summary(article).items() if k != "thumbnail"}  # (the body says which it is)
    return _json_safe({**fields, "wikipedia": article.wikipedia, "body": article.body,
                       "categories": [t.name for t in article.tags.all()]})


def _claim_slug(wanted: str, title: str, article: Article) -> str:
    slug = slugify(wanted) or slugify(title)
    if not slug:
        raise ValidationFailed("Give the article an address: its title has no letters from a to z to make one from.")
    if slug in RESERVED_SLUGS:
        raise ValidationFailed(f"“{slug}” is used by the site itself: choose another address.")
    taken = Article.objects.filter(section=article.section, slug=slug).exclude(pk=article.pk).first()
    if taken:
        raise ValidationFailed(f"There is already an article at /{article.section}/{slug}: “{taken.title}”. Choose another address.")
    return slug


def _first_picture(body: str) -> Picture | None:
    """The first picture in the text that is (still) in the library."""
    ids = picture_ids(body)
    found = Picture.objects.in_bulk(ids)
    return next((found[pk] for pk in ids if pk in found), None)


def delete_picture(picture: Picture) -> None:
    """Delete a picture from the library. Articles that had it as their thumbnail get the next one in their text."""
    with transaction.atomic():
        articles = list(Article.objects.filter(thumbnail=picture).only("id", "body"))
        picture_files.delete(picture)
        for article in articles:  # (not an edit: updated_at stays)
            Article.objects.filter(pk=article.pk).update(thumbnail=_first_picture(article.body))


def save_article(data, *, user, section: str, article: Article | None = None) -> Article:
    """Save a new article of the section, or changes to one of its articles."""
    title = " ".join(data.title.split())
    if not title:
        raise ValidationFailed("The article needs a title.")
    try:
        wikipedia = wikipedia_title(data.wikipedia) if section == Section.WIKI else ""
    except ValueError as e:
        raise ValidationFailed(str(e)) from e
    with transaction.atomic():
        created = article is None
        if not created:
            current = Article.objects.filter(pk=article.pk).values_list("updated_at", flat=True).first()
            if current is None:
                raise EntryGone("This article has been deleted in the meantime.")
            if data.base_updated_at and _ms(current) != _ms(data.base_updated_at):
                raise EditConflict(
                    "Someone else saved this article after you opened it. Your changes have not been "
                    "saved yet: reload to see theirs, or save yours over them.")
        article = article or Article(section=section)
        old_slug = article.slug
        article.slug = _claim_slug(data.slug, title, article)
        article.title = title
        article.translation = " ".join(data.translation.split()) if section == Section.WIKI else ""
        article.wikipedia = wikipedia
        article.body = classical_links(data.body.replace("\r\n", "\n").strip())
        article.excerpt = excerpt(article.body)
        article.thumbnail = _first_picture(article.body)
        article.sort_title = normalise(title)[:200]
        article.search_text = normalise(f"{title} {article.translation} {plain_text(article.body)}")
        article.updated_by = user
        article.save(force_insert=created, force_update=not created)

        # an article's own address goes before one another article used to have
        FormerSlug.objects.filter(slug=article.slug, article__section=section).delete()
        if old_slug and old_slug != article.slug:
            FormerSlug.objects.create(slug=old_slug, article=article)

        article.tags.set(Tag.objects.filter(pk__in=data.tags))
        article.pictures.set(Picture.objects.filter(pk__in=picture_ids(article.body)))
        fresh = article_queryset().get(pk=article.pk)
        ArticleRevision.objects.create(article=fresh, section=section, title=fresh.title, user=user,
                                       action="created" if created else "updated", snapshot=_snapshot(fresh))
    return fresh


def relink_entry(old: int, new: int, *, user) -> None:
    """An entry was merged into another: lead the articles' links to it there."""
    for article in Article.objects.filter(body__contains=f"/entry/{old}"):
        body = relink(article.body, old, new)
        if body != article.body:
            article.body, article.updated_by = body, user
            article.save(update_fields=["body", "updated_by", "updated_at"])
            ArticleRevision.objects.create(article=article, section=article.section, title=article.title, user=user,
                                           action="updated", snapshot=_snapshot(article))


def delete_article(article: Article, *, user) -> None:
    with transaction.atomic():
        ArticleRevision.objects.create(article=None, section=article.section, title=article.title, user=user,
                                       action="deleted", snapshot=_snapshot(article))
        article.delete()
