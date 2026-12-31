from django.db import migrations

STEMS = {"present_participle_stem": "ja", "past_participle_stem": "i"}  # eitei: jants, ilas


def fill_in(apps, schema_editor):
    for p in apps.get_model("dictionary", "PartOfSpeech").objects.filter(
            pos="verb", entry__kind="word", entry__headword="eitei"):
        p.irregular = STEMS | (p.irregular or {})  # what an editor filled in stays
        p.save(update_fields=["irregular"])


class Migration(migrations.Migration):

    dependencies = [
        ("dictionary", "0031_inflected_forms"),
    ]

    operations = [
        migrations.RunPython(fill_in, migrations.RunPython.noop),
    ]
