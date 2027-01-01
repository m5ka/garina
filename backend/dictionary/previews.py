"""Link previews of the pages that are not about a word: what each says in Discord, WhatsApp and
the like (share.py writes the tags and draws the cards).

``find`` looks a page up by its kind and name, which are what the web server matched in its address
(frontend/Caddyfile, frontend/vite.config.js):

    article    /wiki/<slug>             section    /dictionary, /wiki, /wiki/all, /works, /authors,
    category   /wiki/category/<name>               /culture, /culture/all
    culture    /culture/<slug>          work       /works/<slug>
    culture-category  /culture/category/<name>
    variety    /variety/<slug>          author     /authors/<slug>
    page       /about, /grammar
"""

from functools import partial
from urllib.parse import quote

from library.models import Author, Page, Work
from library.services import find_page, list_works, pictures_of
from wiki.models import Article, Section
from wiki.services import find_article
from wiki.text import excerpt, picture_ids

from .models import Entry, Tag, Variety
from .share import Preview
from .varieties import serialize_variety

LISTED = 5  # titles named in the description of a list
WORKS, VARIETIES = "Works", "Varieties"


def _count(n: int, one: str) -> str:
    return f"{n:,} {one}{'' if n == 1 else 's'}"


def _titles(queryset, count: int) -> str:
    """“Batatā, Mrkū and 5 more”"""
    titles = list(queryset.values_list("title", flat=True)[:LISTED])
    if count > len(titles):
        return f"{', '.join(titles)} and {count - len(titles):,} more"
    return " and ".join(filter(None, [", ".join(titles[:-1]), *titles[-1:]]))


def _first_picture(pictures, *texts: str):
    """The picture that comes first in the texts."""
    order = picture_ids("\n\n".join(texts))
    return min(pictures, key=lambda p: order.index(p.id) if p.id in order else len(order), default=None)


def _article(slug: str, section: Section = Section.WIKI) -> Preview | None:
    article = find_article(slug, section)
    if article is None:
        return None
    topics = ", ".join(t.name for t in article.tags.all())
    label, fallback = {
        Section.WIKI: ("Encyclopedia article", "An article in the encyclopedia."),
        Section.CULTURE: ("Culture", "An article on the culture of the Oderians."),
    }[section]
    return Preview(
        path=f"/{section}/{article.slug}", title=article.title, section=section.label,
        label=f"{label} · {topics}" if topics else label, text=article.excerpt, fallback=fallback,
        picture=_first_picture(article.pictures.all(), article.body), kind="article")


def _category(name: str, section: Section = Section.WIKI) -> Preview | None:
    tag = Tag.objects.filter(name=name).first()
    if tag is None:
        return None
    articles = Article.objects.filter(section=section, tags=tag)
    count = articles.count()
    listed = f": {_titles(articles, count)}" if count else ""
    return Preview(
        path=f"/{section}/category/{quote(tag.name, safe='')}", title=tag.name, section=section.label,
        label=f"{section.label} category", text=f"{_count(count, 'article')} in this category{listed}.")


def _section(name: str) -> Preview | None:
    name = name.lower()  # the app takes /Works for /works
    if name == "dictionary":
        count = Entry.objects.filter(kind=Entry.Kind.WORD).count()
        return Preview(path="/dictionary", title="Dictionary", facts="Words of Oderian, from Classical to Neo-Oderian.",
                       text=f"{_count(count, 'word')}, with their meanings, etymologies and the periods they were in use.")
    if name == "works":
        count = Work.objects.count()
        lead = "Translations into Oderian, and stories, poems and other writing in it."
        return Preview(path="/works", title="Works",
                       facts=lead, text=f"{_count(count, 'work')}: {_titles(Work.objects.all(), count)}." if count else "")
    if name == "authors":
        count = Author.objects.count()
        return Preview(path="/authors", title="Authors", section=WORKS, facts="Those who wrote or translated the works in Oderian.",
                       text=f"{_count(count, 'author')}: {_titles(Author.objects.all(), count)}." if count else "")
    section, _, listing = name.partition("/")
    if section not in Section.values or listing not in ("", "all") or name.endswith("/"):
        return None
    section = Section(section)
    articles = Article.objects.filter(section=section)
    count = articles.count()
    if not listing:
        newest = _titles(articles.order_by("-created_at", "-id"), count)
        facts = {Section.WIKI: "The encyclopedia beside the Oderian dictionary.",
                 Section.CULTURE: "Articles in English on the culture of the Oderians."}[section]
        return Preview(path=f"/{section}", title=section.label, facts=facts,
                       text=f"{_count(count, 'article')}{', newest first' if count > 1 else ''}: {newest}." if count else "")
    return Preview(path=f"/{section}/all", title="All articles", section=section.label,
                   text=f"{_count(count, 'article')}: {_titles(articles, count)}." if count else "",
                   fallback="All articles of the encyclopedia." if section == Section.WIKI else "All articles on Culture.")


def _work_facts(work: Work) -> str:
    """“Literature · A Christmas Carol by Charles Dickens, translated by … · In progress”: as on
    its page (byline in frontend/src/lib/works.js)."""
    by = f"by {work.author.title}" if work.author else ""
    if work.kind == Work.Kind.TRANSLATION:
        original = " ".join(filter(None, [work.original_title, by]))
        translator = f"translated by {work.translator.title}" if work.translator else ""
        by = ", ".join(filter(None, [original, translator])) or "Translation into Oderian"
    status = work.get_status_display() if work.status == Work.Status.IN_PROGRESS else ""
    return " · ".join(filter(None, [work.medium, by, status]))


def _work(slug: str) -> Preview | None:
    work = Work.objects.select_related("author", "translator").filter(slug=slug).first()
    if work is None:
        return None
    return Preview(
        path=f"/works/{work.slug}", title=work.title, section=WORKS, label=work.get_kind_display(),
        facts=_work_facts(work), text=work.summary or excerpt(work.preface) or excerpt(work.body[:20_000]),
        fallback="A work in Oderian.", picture=_first_picture(pictures_of(work), work.preface, work.body), kind="article")


def _author(slug: str) -> Preview | None:
    author = Author.objects.select_related("article").filter(slug=slug).first()
    if author is None:
        return None
    about = author.article or author  # who is written about on Culture has no text here
    works = [w["title"] for w in list_works(author)]
    more = f" and {len(works) - LISTED:,} more" if len(works) > LISTED else ""
    return Preview(
        path=f"/authors/{author.slug}", title=author.title, section=WORKS, label="Author",
        facts=f"{_count(len(works), 'work')}: {', '.join(works[:LISTED])}{more}" if works else "",
        text=author.summary or excerpt(about.body[:20_000]), fallback="An author of works in Oderian.",
        picture=_first_picture(pictures_of(about), about.body), kind="article")


def _variety(slug: str) -> Preview | None:
    variety = Variety.objects.filter(slug=slug).first()
    if variety is None:
        return None
    count = serialize_variety(variety)["entry_count"]
    facts = "A variety of Oderian" + (f" · {_count(count, 'word')} in the dictionary" if count else "")
    return Preview(
        path=f"/variety/{variety.slug}", title=variety.name, section=VARIETIES, label="Variety of Oderian",
        facts=facts, text=variety.excerpt, picture=_first_picture(variety.pictures.all(), variety.body), kind="article",
        page_title=variety.name)


def _page(slug: str) -> Preview | None:
    page: Page | None = find_page(slug.lower())
    if page is None:
        return None
    return Preview(
        path=f"/{page.slug}", title=page.title, text=page.summary or excerpt(page.body[:20_000]),
        picture=_first_picture(pictures_of(page), page.body), kind="article")


KINDS = {"article": _article, "category": _category, "section": _section,
         "culture": partial(_article, section=Section.CULTURE),
         "culture-category": partial(_category, section=Section.CULTURE),
         "work": _work, "author": _author, "variety": _variety, "page": _page}


def find(kind: str, name: str) -> Preview | None:
    look_up = KINDS.get(kind)
    preview = look_up(name) if look_up else None
    if preview:
        preview.card_path = f"{kind}/{quote(name)}"
    return preview
