from django.db import migrations, models

# The verbs that have a stative past, and the stem of it where it isn't the verb's own and is known
# (staitei: stā, stas, stai …; saqitei: saqa, saqte). An editor can change either.
STATIVE_PAST = {"butei": "", "staitei": "sta", "dātei": "", "eitei": "", "gnitei": "", "saqitei": "saq"}


def tick(apps, schema_editor):
    for p in apps.get_model("dictionary", "PartOfSpeech").objects.filter(
            pos="verb", entry__kind="word", entry__headword__in=STATIVE_PAST).select_related("entry"):
        p.stative_past = True
        past_stem = STATIVE_PAST[p.entry.headword]
        if past_stem and p.irregular is None:
            p.irregular = {"past_stem": past_stem}
        p.save(update_fields=["stative_past", "irregular"])


class Migration(migrations.Migration):

    dependencies = [
        ("dictionary", "0027_inflection"),
    ]

    operations = [
        migrations.AddField(
            model_name="partofspeech",
            name="stative_past",
            field=models.BooleanField(
                default=False, help_text="An active verb with a past tense that has the stative endings (saqa “I said”).",
            ),
        ),
        migrations.RunPython(tick, migrations.RunPython.noop),
    ]
