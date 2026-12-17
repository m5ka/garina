"""Etymologies with square brackets (“w[i]- + jugatei”, “bad[jās] + aqjā”) are read again.

Brackets used to split a word in two: “bad[jās]” linked jās, and nothing linked badjās. Now they
are part of the word. For each such etymology the links the old reading made automatically are
replaced by the new reading's; links added by hand, and a link's from/cf. setting, are kept.
"""

import re

from django.db import migrations

# How words were found before this migration (dictionary.text.etymology_mentions without brackets)
_OLD_WORD = re.compile(r'(?<![\w₁₂₃ʰʷ*])(-?[a-zāēīū]+-?)(?![\w₁₂₃ʰʷ(])(?:\s+"([^"]+)")?')


def relink(apps, schema_editor):
    Entry = apps.get_model("dictionary", "Entry")
    Link = apps.get_model("dictionary", "EtymologyLink")
    texts = dict(Entry.objects.filter(etymology__contains="[").values_list("pk", "etymology"))
    if not texts:
        return  # also a new, empty database: nothing below runs on it

    # The current code finds the links; it matches the schema as of this migration.
    from dictionary.services import LinkIndex
    from dictionary.text import _ETY_STOPWORDS, etymology_mentions

    def old_mentions(text):
        for word, quoted in _OLD_WORD.findall(text):
            if word in _ETY_STOPWORDS or ("-" not in word and len(word) < 3 and not re.search("[āēīū]", word)):
                continue
            yield word, quoted, True

    index = LinkIndex()
    for pk, text in texts.items():
        context = {"citing": pk, "period": index.period.get(pk), "grammar": index.grammar.get(pk, set())}
        old_auto = set(index.links_for(text, mentions=old_mentions, **context)[0])
        final = dict(index.links_for(text, mentions=etymology_mentions, **context)[0])
        existing = dict(Link.objects.filter(from_entry_id=pk).values_list("to_entry_id", "derived"))
        for target, derived in existing.items():
            if target in final or target not in old_auto:  # still found, or added by hand
                final[target] = derived
        if final != existing:
            Link.objects.filter(from_entry_id=pk).delete()
            Link.objects.bulk_create([Link(from_entry_id=pk, to_entry_id=t, derived=d) for t, d in final.items()])


class Migration(migrations.Migration):

    dependencies = [
        ('dictionary', '0010_etymology_link_kind'),
    ]

    operations = [
        migrations.RunPython(relink, migrations.RunPython.noop),
    ]
