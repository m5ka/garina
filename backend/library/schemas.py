import datetime as dt
from typing import Literal

from ninja import Schema
from pydantic import Field

from dictionary.schemas import Id, PictureOut, ThumbnailOut

# characters. A page is a long article; a work may be a whole book, and still has to be within
# DATA_UPLOAD_MAX_MEMORY_SIZE (longer ones: as a PDF, or in parts)
MAX_PAGE = 200_000
MAX_WORK = 400_000
MAX_PREFACE = 20_000

Kind = Literal["translation", "original"]
Status = Literal["finished", "in_progress"]


class TextOut(Schema):
    slug: str
    title: str
    summary: str
    updated_at: dt.datetime


class FullText(TextOut):
    body: str
    pictures: list[PictureOut]  # the library pictures its body shows
    linked_words: dict[int, list[str]] = {}  # spellings of the entries its body links to


class PageOut(FullText):
    updated_at: dt.datetime | None  # None: nothing was written there yet


class PageIn(Schema):
    title: str = Field(max_length=200)
    summary: str = Field(default="", max_length=500)
    body: str = Field(default="", max_length=MAX_PAGE)
    # updated_at as the editor loaded it (see EntryIn.base_updated_at)
    base_updated_at: dt.datetime | None = None


class DocumentOut(Schema):
    id: int
    url: str
    filename: str
    size: int


class AuthorRef(Schema):
    slug: str
    title: str  # their name


class WorkFields(Schema):
    kind: Kind
    status: Status
    medium: str
    author: AuthorRef | None
    original_title: str
    translator: AuthorRef | None


class WorkSummary(TextOut, WorkFields):
    has_text: bool
    has_document: bool


class WorkOut(FullText, WorkFields):
    preface: str
    document: DocumentOut | None


class AuthorArticle(Schema):
    """The article on Culture about an author."""
    id: int
    section: str
    slug: str
    title: str
    opening: list[str]  # its first paragraphs, as plain text
    thumbnail: ThumbnailOut | None  # the first picture in its text


class AuthorSummary(TextOut):  # (summary: of someone with an article, its excerpt)
    work_count: int  # that they wrote or translated


class AuthorOut(FullText):
    article: AuthorArticle | None  # with one, summary and body are empty
    works: list[WorkSummary]  # that they wrote or translated


class AuthorIn(PageIn):
    slug: str = Field(default="", max_length=200)  # empty: made from the name
    article: Id | None = None  # an article on Culture, instead of a summary and body


class WorkIn(Schema):
    kind: Kind
    status: Status = "finished"
    title: str = Field(max_length=200)
    slug: str = Field(default="", max_length=200)  # empty: made from the title
    summary: str = Field(default="", max_length=500)
    medium: str = Field(default="", max_length=60)
    # names: someone there is no page about yet gets one
    author: str = Field(default="", max_length=200)
    original_title: str = Field(default="", max_length=200)
    translator: str = Field(default="", max_length=200)
    preface: str = Field(default="", max_length=MAX_PREFACE)
    body: str = Field(default="", max_length=MAX_WORK)
    document: Id | None = None  # an uploaded PDF
    base_updated_at: dt.datetime | None = None
