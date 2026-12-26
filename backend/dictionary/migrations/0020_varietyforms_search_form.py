from django.db import migrations, models


def fill(apps, schema_editor):
    from dictionary.text import headword_sort_key

    rows = list(apps.get_model("dictionary", "VarietyForms").objects.all())
    for row in rows:
        row.search_form = headword_sort_key(row.forms[0]) if row.forms else ""
    apps.get_model("dictionary", "VarietyForms").objects.bulk_update(rows, ["search_form"], batch_size=500)


class Migration(migrations.Migration):

    dependencies = [("dictionary", "0019_varieties")]

    operations = [
        migrations.AddField(
            model_name="varietyforms",
            name="search_form",
            field=models.TextField(default="", editable=False),
        ),
        migrations.RunPython(fill, migrations.RunPython.noop),
    ]
