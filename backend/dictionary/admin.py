from django.contrib import admin

from .models import Entry, Example, Gloss, Label, PartOfSpeech, Period, Revision, SeeAlso, Tag


class PartOfSpeechInline(admin.TabularInline):
    model = PartOfSpeech
    extra = 0


class SeeAlsoInline(admin.TabularInline):
    model = SeeAlso
    extra = 0


@admin.register(Entry)
class EntryAdmin(admin.ModelAdmin):
    list_display = ("id", "headword", "date_added", "source", "needs_review")
    list_filter = ("source", "needs_review")
    search_fields = ("headword", "search_text")
    inlines = [PartOfSpeechInline, SeeAlsoInline]
    filter_horizontal = ("etymology_links",)


@admin.register(Gloss)
class GlossAdmin(admin.ModelAdmin):
    list_display = ("id", "emoji", "text", "part_of_speech", "first_period", "last_period")
    list_filter = ("first_period", "last_period", "tags")
    search_fields = ("text",)
    raw_id_fields = ("part_of_speech", "parent")


admin.site.register([Period, Tag, Label, Example])


@admin.register(Revision)
class RevisionAdmin(admin.ModelAdmin):
    list_display = ("headword", "action", "user", "created_at")
    readonly_fields = ("entry", "headword", "user", "action", "snapshot", "created_at")
