from django.contrib import admin

from .models import Author, Document, Page, TextRevision, Work

# Texts are written in the app; the admin is for looking things up.


class ReadOnly(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Page)
class PageAdmin(ReadOnly):
    list_display = ("title", "slug", "updated_at")


@admin.register(Author)
class AuthorAdmin(ReadOnly):
    list_display = ("title", "slug", "article", "updated_at")
    list_select_related = ("article",)
    search_fields = ("title",)


@admin.register(Work)
class WorkAdmin(ReadOnly):
    list_display = ("title", "kind", "medium", "status", "updated_at")
    list_filter = ("kind", "status", "medium")
    search_fields = ("title", "original_title", "author__title", "translator__title")


@admin.register(TextRevision)
class TextRevisionAdmin(ReadOnly):
    list_display = ("title", "action", "user", "created_at")


@admin.register(Document)
class DocumentAdmin(ReadOnly):
    list_display = ("filename", "size", "uploaded_at", "uploaded_by")
