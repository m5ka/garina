"""
Articles about topics, beside the dictionary's entries about words. They are in two sections of the
site: the encyclopedia, which is in Oderian, and Culture, which is in English.

Articles are Markdown. They use the dictionary's topics (Tag) as categories and its picture
library: ``![caption](picture:12)`` shows picture 12. Links to entries are ordinary links to their
pages (``[bāgs](/entry/12)``); entries link to articles under “See also” (dictionary.SeeAlso).
"""

from django.conf import settings
from django.db import models


class Section(models.TextChoices):
    """A section's value is also its address on the site, and in the API."""

    WIKI = "wiki", "Encyclopedia"
    CULTURE = "culture", "Culture"


class Article(models.Model):
    section = models.CharField(max_length=20, choices=Section, default=Section.WIKI)
    title = models.CharField(max_length=200)
    slug = models.CharField(max_length=120, help_text="Its address: /<section>/<slug>.")
    # (these two only in the encyclopedia: articles on Culture are in English)
    translation = models.CharField(max_length=200, blank=True, help_text="The title in English.")
    wikipedia = models.CharField(
        max_length=300, blank=True, help_text="Title of the page about it on the English Wikipedia.")
    body = models.TextField(blank=True, help_text="Markdown.")
    tags = models.ManyToManyField("dictionary.Tag", blank=True, related_name="articles")

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    # Worked out from the title and body on every save (see services.save_article).
    pictures = models.ManyToManyField("dictionary.Picture", blank=True, editable=False, related_name="articles")
    thumbnail = models.ForeignKey(  # the first of them in the text
        "dictionary.Picture", null=True, blank=True, editable=False, on_delete=models.SET_NULL, related_name="+")
    excerpt = models.CharField(max_length=300, blank=True, editable=False)
    sort_title = models.CharField(max_length=200, db_index=True, editable=False, default="")
    search_text = models.TextField(editable=False, default="")

    class Meta:
        ordering = ["sort_title", "id"]
        constraints = [models.UniqueConstraint(fields=["section", "slug"], name="unique_article_address")]

    def __str__(self):
        return self.title


class FormerSlug(models.Model):
    """An address an article had before it was given another one: it still leads there. There is
    only one of each in a section (see services.save_article)."""

    slug = models.CharField(max_length=120, db_index=True)
    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name="former_slugs")

    def __str__(self):
        return self.slug


class ArticleRevision(models.Model):
    """A snapshot of an article taken every time it is saved or deleted."""

    article = models.ForeignKey(Article, null=True, on_delete=models.SET_NULL, related_name="revisions")
    section = models.CharField(max_length=20, choices=Section, default=Section.WIKI)  # also of a deleted article
    title = models.CharField(max_length=200)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    action = models.CharField(max_length=20)  # created / updated / deleted
    snapshot = models.JSONField()

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.title} ({self.action})"
