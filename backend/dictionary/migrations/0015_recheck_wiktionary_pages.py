"""Forget pages recorded as missing, so they are checked again.

Two bugs made existing pages look missing: a page asked for under two titles in one request (a
title and a redirect to it, *h₂ógr̥ and *h₂ógeh₂) counted only under one, and a title Wiktionary
normalised (ḱ written as k + accent) was not matched back. Titles are now sent as NFC, so records
under non-NFC titles are dropped too.
"""

import unicodedata

from django.db import migrations


def forget(apps, schema_editor):
    WiktionaryPage = apps.get_model("dictionary", "WiktionaryPage")
    WiktionaryPage.objects.filter(exists=False).delete()
    odd = [pk for pk, title in WiktionaryPage.objects.values_list("pk", "title")
           if unicodedata.normalize("NFC", title) != title]
    WiktionaryPage.objects.filter(pk__in=odd).delete()


class Migration(migrations.Migration):
    dependencies = [("dictionary", "0014_homonymous_roots")]
    operations = [migrations.RunPython(forget, migrations.RunPython.noop)]
