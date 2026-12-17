from django.db import migrations

PERIODS = [
    ("classical", "Classical", "🏛️", 1, -600, 100, "Classical Oderian, ca. 600 BC – 100 AD."),
    ("biblical", "Biblical", "📖", 2, 101, 700, "Biblical Oderian, 101 – 700 AD."),
    ("medieval", "Mediæval", "🌾", 3, 701, 1400, "Mediæval Oderian, 701 – 1400 AD."),
    ("neo", "Neo-Oderian", "🌆", 4, 1401, None, "Neo-Oderian, 1401 AD – today."),
]


def seed(apps, schema_editor):
    Period = apps.get_model("dictionary", "Period")
    for slug, name, emoji, order, start, end, desc in PERIODS:
        Period.objects.update_or_create(
            slug=slug,
            defaults=dict(name=name, emoji=emoji, order=order, start_year=start, end_year=end, description=desc),
        )


class Migration(migrations.Migration):
    dependencies = [("dictionary", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
