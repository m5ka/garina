import datetime as dt
from typing import Annotated

from ninja import Schema
from pydantic import Field

from dictionary.schemas import EntryLink, Id, PictureOut, ThumbnailOut

MAX_BODY = 100_000  # characters: a very long article, and well within the upload limit


class ArticleSummary(Schema):
    id: int
    section: str
    slug: str
    title: str
    translation: str  # the title in English; may be empty (always, on Culture)
    excerpt: str
    thumbnail: ThumbnailOut | None  # the first picture in its text
    tags: list[int]
    created_at: dt.datetime
    updated_at: dt.datetime


class ArticlePage(Schema):
    count: int
    offset: int
    items: list[ArticleSummary]


class ArticleLink(Schema):
    slug: str
    title: str


class ArticleOut(ArticleSummary):
    wikipedia: str  # title of its page on the English Wikipedia; may be empty
    wikipedia_url: str
    body: str
    pictures: list[PictureOut]  # the library pictures its body shows
    linked_words: dict[int, list[str]] = {}  # spellings of the entries its body links to
    entries: list[EntryLink]  # entries that link here under “See also”


class ArticleIn(Schema):
    # (translation and wikipedia are only kept in the encyclopedia)
    title: str = Field(max_length=200)
    slug: str = Field(default="", max_length=200)  # empty: made from the title
    translation: str = Field(default="", max_length=200)
    wikipedia: str = Field(default="", max_length=2000)  # a page title, or a link to the page
    body: str = Field(default="", max_length=MAX_BODY)
    tags: list[Id] = Field(default=[], max_length=50)
    # when updating: updated_at as the editor loaded it (see EntryIn.base_updated_at)
    base_updated_at: dt.datetime | None = None


class Activity(Schema):
    title: str
    slug: str | None  # None: deleted
    action: str
    created_at: dt.datetime
    user: str | None = None  # only editors are told who


class CategoryCount(Schema):
    id: int  # the topic
    count: Annotated[int, Field(ge=1)]


class SectionHome(Schema):
    count: int
    categories: list[CategoryCount]
    recent: list[ArticleSummary]
    activity: list[Activity]


class ArticleRevisionOut(Schema):
    id: int
    action: str
    user: str | None
    created_at: dt.datetime
