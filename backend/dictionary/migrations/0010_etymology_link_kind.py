"""Etymology links get a `derived` flag: words only compared (“cf. crgān”) are not derived from.

The link table already exists (it was Django's automatic one): the model is only declared for it,
and the new column added. Existing links are then checked against the etymology text: a link to a
word that is only mentioned after a comparison cue (cf., compare, see also …) is no longer derived.
Nothing is deleted, so links added by hand stay.
"""

import django.db.models.deletion
from django.db import migrations, models


def mark_comparisons(apps, schema_editor):
    from dictionary.text import etymology_mentions  # a pure text function

    Entry = apps.get_model("dictionary", "Entry")
    Link = apps.get_model("dictionary", "EtymologyLink")
    texts = dict(Entry.objects.exclude(etymology="").values_list("pk", "etymology"))
    headwords = dict(Entry.objects.values_list("pk", "headword"))
    compared = []
    for link in Link.objects.filter(from_entry_id__in=texts).only("pk", "from_entry_id", "to_entry_id"):
        flags = [d for w, _, d in etymology_mentions(texts[link.from_entry_id]) if w == headwords[link.to_entry_id]]
        if flags and not any(flags):  # mentioned, and only ever for comparison
            compared.append(link.pk)
    Link.objects.filter(pk__in=compared).update(derived=False)


class Migration(migrations.Migration):

    dependencies = [
        ('dictionary', '0009_see_also'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[],
            state_operations=[
                migrations.CreateModel(
                    name='EtymologyLink',
                    fields=[
                        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                        ('from_entry', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='+', to='dictionary.entry')),
                        ('to_entry', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='+', to='dictionary.entry')),
                    ],
                    options={
                        'db_table': 'dictionary_entry_etymology_links',
                        'unique_together': {('from_entry', 'to_entry')},
                    },
                ),
                migrations.AlterField(
                    model_name='entry',
                    name='etymology_links',
                    field=models.ManyToManyField(blank=True, related_name='derivatives', through='dictionary.EtymologyLink', to='dictionary.entry'),
                ),
            ],
        ),
        migrations.AddField(
            model_name='etymologylink',
            name='derived',
            field=models.BooleanField(default=True),
        ),
        migrations.RunPython(mark_comparisons, migrations.RunPython.noop),
    ]
