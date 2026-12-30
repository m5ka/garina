from django.contrib import admin

from .models import Article, ArticleRevision, FormerSlug

# Articles are written in the app, which also works out their excerpt, search text and pictures;
# the admin is for looking things up.


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "created_at", "updated_at")
    list_filter = ("tags",)
    search_fields = ("title", "slug", "search_text")
    readonly_fields = ("title", "slug", "translation", "wikipedia", "body", "tags", "updated_by", "created_at", "updated_at")

    def has_add_permission(self, request):
        return False


@admin.register(ArticleRevision)
class ArticleRevisionAdmin(admin.ModelAdmin):
    list_display = ("title", "action", "user", "created_at")
    readonly_fields = ("article", "title", "user", "action", "snapshot", "created_at")


admin.site.register(FormerSlug)
