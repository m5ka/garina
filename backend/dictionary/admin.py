from django.contrib import admin

from .models import Citation, Entry, EtymologyLink, Example, Gloss, Label, PartOfSpeech, Period, Revision, SeeAlso, Tag, Variety, VarietyForms, WordGroup, WordOfDay


class PartOfSpeechInline(admin.TabularInline):
    model = PartOfSpeech
    extra = 0
    readonly_fields = ("inflection_notes",)


class EtymologyLinkInline(admin.TabularInline):
    model = EtymologyLink
    fk_name = "from_entry"
    raw_id_fields = ("to_entry",)
    extra = 0
    verbose_name = "etymology link"


class SeeAlsoInline(admin.TabularInline):
    model = SeeAlso
    extra = 0


class VarietyFormsInline(admin.TabularInline):
    model = VarietyForms
    extra = 0


@admin.register(Entry)
class EntryAdmin(admin.ModelAdmin):
    list_display = ("id", "headword", "date_added", "source", "needs_review")
    list_filter = ("source", "needs_review")
    search_fields = ("headword", "search_text")
    inlines = [PartOfSpeechInline, EtymologyLinkInline, VarietyFormsInline, SeeAlsoInline]


@admin.register(Gloss)
class GlossAdmin(admin.ModelAdmin):
    list_display = ("id", "emoji", "text", "part_of_speech", "first_period", "last_period")
    list_filter = ("first_period", "last_period", "tags")
    search_fields = ("text",)
    raw_id_fields = ("part_of_speech", "parent")


@admin.register(WordGroup)
class WordGroupAdmin(admin.ModelAdmin):
    list_display = ("id", "relation", "meaning")
    list_filter = ("relation",)
    search_fields = ("meaning", "entries__headword")
    raw_id_fields = ("entries",)


admin.site.register([Period, Tag, Label, Example, Citation, Variety])


@admin.register(Revision)
class RevisionAdmin(admin.ModelAdmin):
    list_display = ("headword", "action", "user", "created_at")
    readonly_fields = ("entry", "headword", "user", "action", "snapshot", "created_at")


@admin.register(WordOfDay)
class WordOfDayAdmin(admin.ModelAdmin):
    list_display = ("date", "entry", "queued", "queued_by")
    raw_id_fields = ("entry",)
