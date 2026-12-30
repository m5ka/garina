"""
The encyclopedia: articles about topics, beside the dictionary's entries about words.

Articles are Markdown. They use the dictionary's topics (Tag) as categories and its picture
library: ``![caption](picture:12)`` shows picture 12. Links to entries are ordinary links to their
pages (``[bāgs](/entry/12)``); entries link to articles under “See also” (dictionary.SeeAlso).
"""

from django.conf import settings
from django.db import models


class Article(models.Model):
    title = models.CharField(max_length=200)
    slug = models.CharField(max_length=120, unique=True, help_text="Its address: /wiki/<slug>.")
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
    excerpt = models.CharField(max_length=300, blank=True, editable=False)
    sort_title = models.CharField(max_length=200, db_index=True, editable=False, default="")
    search_text = models.TextField(editable=False, default="")

    class Meta:
        ordering = ["sort_title", "id"]

    def __str__(self):
        return self.title


class FormerSlug(models.Model):
    """An address an article had before it was given another one: it still leads there."""

    slug = models.CharField(max_length=120, unique=True)
    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name="former_slugs")

    def __str__(self):
        return self.slug


class ArticleRevision(models.Model):
    """A snapshot of an article taken every time it is saved or deleted."""

    article = models.ForeignKey(Article, null=True, on_delete=models.SET_NULL, related_name="revisions")
    title = models.CharField(max_length=200)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    action = models.CharField(max_length=20)  # created / updated / deleted
    snapshot = models.JSONField()

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.title} ({self.action})"
