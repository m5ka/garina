"""Etymologies that are a bare PIE form (“swéḱruh₂”) are written like other languages':
“pie *swéḱruh₂” (see dictionary.text.add_pie_prefix), and every word whose etymology names an
ancestor language is recorded as inherited from it. Each rewritten entry gets a revision.
"""

from django.db import migrations


def rewrite(apps, schema_editor):
    Entry = apps.get_model("dictionary", "Entry")
    if not Entry.objects.exclude(etymology="").exists():
        return  # a new, empty database

    # The current code does the work; it matches the schema as of this migration.
    from dictionary.borrowings import LanguageIndex
    from dictionary.models import Borrowing, Revision
    from dictionary.models import Entry as CurrentEntry
    from dictionary.services import _json_safe, entry_queryset, serialize_entry
    from dictionary.text import add_pie_prefix

    changed = []
    for pk, text in Entry.objects.exclude(etymology="").values_list("pk", "etymology"):
        new = add_pie_prefix(text)
        if new != text:
            Entry.objects.filter(pk=pk).update(etymology=new)
            changed.append(pk)

    index = LanguageIndex()
    inherited = set()
    for entry in CurrentEntry.objects.exclude(etymology="").only("pk", "etymology"):
        for order, (lang, _key, kind) in enumerate(index.detect(entry.etymology)):
            if lang is not None and kind == Borrowing.Kind.INHERITED:
                Borrowing.objects.get_or_create(entry_id=entry.pk, language=lang, kind=kind,
                                                defaults={"order": order})
                inherited.add(entry.pk)

    for entry in entry_queryset().filter(pk__in=changed):
        Revision.objects.create(entry=entry, headword=entry.headword, user=None, action="updated",
                                snapshot=_json_safe(serialize_entry(entry, editor=True)))


class Migration(migrations.Migration):

    dependencies = [
        ('dictionary', '0012_ancestors_and_roots'),
    ]

    operations = [
        migrations.RunPython(rewrite, migrations.RunPython.noop),
    ]
