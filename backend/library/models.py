"""
The long texts of the site: its two pages (About and Grammar), the works, which are translations
into Oderian and original writing in it, and the pages about those who wrote or translated them.

All are Markdown as in the wiki (pictures of the library, links to entries, tables with merged
cells). A work can also be, or come with, a PDF.
"""

from django.conf import settings
from django.db import models


class Text(models.Model):
    """What pages, authors and works have in common."""

    title = models.CharField(max_length=200)
    summary = models.CharField(max_length=500, blank=True, help_text="A sentence or two, shown below the title.")
    body = models.TextField(blank=True, help_text="Markdown.")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    # Worked out from the body on every save (see services._save).
    pictures = models.ManyToManyField("dictionary.Picture", blank=True, editable=False, related_name="%(class)ss")

    class Meta:
        abstract = True

    def __str__(self):
        return self.title


class Page(Text):
    """A page of the site at an address of its own, /<slug>. There are only those the app has a
    place for: each is empty until it is first saved (see services.find_page), and never deleted."""

    TITLES = {"about": "About", "grammar": "Grammar"}  # until an editor gives it another

    slug = models.CharField(max_length=40, unique=True)

    class Meta:
        ordering = ["slug"]


class Document(models.Model):
    """An uploaded PDF (see files.py)."""

    name = models.CharField(max_length=32, unique=True, help_text="Its file's name: a random hex string.")
    filename = models.CharField(max_length=200, help_text="What it was called when it was uploaded.")
    size = models.PositiveIntegerField(help_text="In bytes.")
    uploaded_at = models.DateTimeField(auto_now_add=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    def __str__(self):
        return self.filename


class Author(Text):
    """Someone who wrote or translated works, with a page about them. Their name is the title.

    What there is to say about them is either written here (summary and body) or in an article on
    Culture, never both: with an article, summary and body are empty (see services.save_author)."""

    slug = models.CharField(max_length=120, unique=True, help_text="Its address: /authors/<slug>.")
    article = models.ForeignKey(
        "wiki.Article", null=True, blank=True, on_delete=models.SET_NULL, related_name="authors",
        help_text="The article on Culture about them, instead of a text here.")
    sort_title = models.CharField(max_length=200, editable=False, default="")

    class Meta:
        ordering = ["sort_title", "id"]


class Work(Text):
    class Kind(models.TextChoices):
        TRANSLATION = "translation", "Translation"
        ORIGINAL = "original", "Original work"

    class Status(models.TextChoices):
        FINISHED = "finished", "Finished"
        IN_PROGRESS = "in_progress", "In progress"

    slug = models.CharField(max_length=120, unique=True, help_text="Its address: /works/<slug>.")
    kind = models.CharField(max_length=20, choices=Kind)
    status = models.CharField(max_length=20, choices=Status, default=Status.FINISHED)
    medium = models.CharField(max_length=60, blank=True, help_text="What sort of text it is: Poem, Literature … Any name will do.")
    preface = models.TextField(blank=True, help_text="Markdown: about the work (its background, notes on the translation), not part of it.")
    author = models.ForeignKey(Author, null=True, blank=True, on_delete=models.PROTECT, related_name="works")
    original_title = models.CharField(max_length=200, blank=True, help_text="Of a translation.")
    translator = models.ForeignKey(Author, null=True, blank=True, on_delete=models.PROTECT, related_name="translations")
    document = models.OneToOneField(Document, null=True, blank=True, on_delete=models.SET_NULL, related_name="work")
    sort_title = models.CharField(max_length=200, editable=False, default="")

    class Meta:
        ordering = ["sort_title", "id"]


class TextRevision(models.Model):
    """A snapshot of a page, author or work taken every time it is saved or deleted."""

    page = models.ForeignKey(Page, null=True, on_delete=models.SET_NULL, related_name="revisions")
    work = models.ForeignKey(Work, null=True, on_delete=models.SET_NULL, related_name="revisions")
    author = models.ForeignKey(Author, null=True, on_delete=models.SET_NULL, related_name="revisions")
    title = models.CharField(max_length=200)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    action = models.CharField(max_length=20)  # created / updated / deleted
    snapshot = models.JSONField()

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.title} ({self.action})"
