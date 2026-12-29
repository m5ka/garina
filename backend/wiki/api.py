from django.db.models import Case, IntegerField, Value, When
from django.http import HttpResponse
from ninja import Router
from ninja.errors import HttpError

from accounts.models import display_name
from accounts.security import editor_auth, is_editor
from dictionary.text import normalise

from .models import Article, ArticleRevision
from .schemas import ArticleIn, ArticleLink, ArticleOut, ArticlePage, ArticleRevisionOut, WikiHome
from .services import (
    RECENT, article_counts, article_queryset, delete_article, find_article, recent_activity, save_article,
    serialize_article, summary,
)
from .text import picture_ids

router = Router(tags=["wiki"])


def _get(slug: str) -> Article:
    article = find_article(slug)
    if article is None:
        raise HttpError(404, "There is no article at this address.")
    return article


@router.get("/home", response=WikiHome)
def home(request):
    return {
        "count": Article.objects.count(),
        "categories": [{"id": tag, "count": n} for tag, n in article_counts().items()],
        "recent": [summary(a) for a in article_queryset().order_by("-created_at", "-id")[:RECENT]],
        "activity": recent_activity(editor=is_editor(request.user)),
    }


@router.get("/random", response=ArticleLink)
def random_article(request, exclude: str = ""):
    """A random article; not the one being read, if there is another."""
    qs = Article.objects.order_by("?")
    article = qs.exclude(slug=exclude).first() or qs.first()
    if article is None:
        raise HttpError(404, "The encyclopedia has no articles yet.")
    return article


@router.get("/articles", response=ArticlePage)
def list_articles(request, q: str = "", category: int | None = None, offset: int = 0, limit: int = 100):
    """Articles by title; with ``q``, those with all its words, matching titles first."""
    qs = article_queryset()
    if category is not None:
        qs = qs.filter(tags=category)
    needle = normalise(q[:120])
    for word in needle.split()[:8]:
        qs = qs.filter(search_text__contains=word)
    offset, limit = max(0, min(offset, 1_000_000_000)), max(1, min(limit, 200))
    count = qs.count()
    if needle:
        qs = qs.annotate(rank=Case(
            When(sort_title__startswith=needle, then=Value(0)), When(sort_title__contains=needle, then=Value(1)),
            default=Value(2), output_field=IntegerField())).order_by("rank", "sort_title", "id")
    return {"count": count, "offset": offset, "items": [summary(a) for a in qs[offset:offset + limit]]}


@router.post("/articles", response={201: ArticleOut}, auth=editor_auth)
def create_article(request, data: ArticleIn):
    return 201, serialize_article(save_article(data, user=request.auth))


# An article is also found under addresses it used to have; the answer carries its current slug.
@router.get("/articles/{slug}", response=ArticleOut)
def get_article(request, slug: str):
    return serialize_article(_get(slug))


@router.put("/articles/{slug}", response=ArticleOut, auth=editor_auth)
def update_article(request, slug: str, data: ArticleIn):
    return serialize_article(save_article(data, user=request.auth, article=_get(slug)))


@router.delete("/articles/{slug}", response={204: None}, auth=editor_auth)
def remove_article(request, slug: str):
    delete_article(_get(slug), user=request.auth)
    return 204, None


@router.get("/articles/{slug}/revisions", response=list[ArticleRevisionOut], auth=editor_auth)
def revisions(request, slug: str):
    return [
        {"id": r.id, "action": r.action, "user": display_name(r.user), "created_at": r.created_at}
        for r in ArticleRevision.objects.filter(article=_get(slug)).select_related("user").defer("snapshot")[:50]
    ]


@router.get("/share/head/{slug}", include_in_schema=False)
def share_head(request, slug: str):
    """<title> and <meta> tags for an article's page (see dictionary.share). Always answers: the
    site's tags for an article that is not there."""
    from dictionary import share
    from dictionary.api import _site_base

    article, base = find_article(slug), _site_base(request)
    if article is None:
        tags = share.head_tags(base=base)
    else:
        order = picture_ids(article.body)
        picture = min(article.pictures.all(), key=lambda p: order.index(p.id) if p.id in order else len(order), default=None)
        tags = share.article_head_tags(base=base, article=article, picture=picture)
    response = HttpResponse(tags, content_type="text/html; charset=utf-8")
    response["Cache-Control"] = "no-cache"
    return response
