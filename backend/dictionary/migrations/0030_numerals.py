from django.db import migrations

# The numerals that have forms for gender (they have no others: the number is what they mean).
GENDERS = {
    "ainas": {"masculine": ["ainas"], "feminine": ["ainā"], "neuter": ["ainam"]},
    "dwai": {"masculine": ["dwai"], "feminine": ["dwās"], "neuter": ["dwā"]},
}


def fill_in(apps, schema_editor):
    for p in apps.get_model("dictionary", "PartOfSpeech").objects.filter(
            pos="numeral", entry__kind="word", entry__headword__in=GENDERS).select_related("entry"):
        if not p.irregular:
            p.irregular = {"genders": GENDERS[p.entry.headword]}
            p.save(update_fields=["irregular"])


class Migration(migrations.Migration):

    dependencies = [
        ("dictionary", "0029_notes_on_forms"),
    ]

    operations = [
        migrations.RunPython(fill_in, migrations.RunPython.noop),
    ]
