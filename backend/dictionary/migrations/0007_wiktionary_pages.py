from django.db import migrations, models


def preset_wiktionary_names(apps, schema_editor):
    """Abbreviations from the sheets (agk, pgmc …) get Wiktionary's name for the language."""
    from dictionary.cognates import default_strip_marks, default_wiktionary_name

    Language = apps.get_model("dictionary", "Language")
    for lang in Language.objects.filter(wiktionary_name=""):
        name = default_wiktionary_name(lang.name) or next(
            (n for n in map(default_wiktionary_name, lang.aliases) if n), "")
        if name:
            lang.wiktionary_name = name
            lang.strip_marks = lang.strip_marks or default_strip_marks(lang.name)
            lang.save(update_fields=["wiktionary_name", "strip_marks"])


class Migration(migrations.Migration):
    dependencies = [("dictionary", "0006_cognates")]

    operations = [
        migrations.CreateModel(
            name="WiktionaryPage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=300)),
                ("section", models.CharField(blank=True, max_length=100)),
                ("exists", models.BooleanField()),
                ("found_title", models.CharField(blank=True, max_length=300)),
                ("checked_at", models.DateTimeField()),
            ],
            options={
                "constraints": [models.UniqueConstraint(fields=("title", "section"), name="unique_wiktionary_page")],
            },
        ),
        migrations.RunPython(preset_wiktionary_names, migrations.RunPython.noop),
    ]
