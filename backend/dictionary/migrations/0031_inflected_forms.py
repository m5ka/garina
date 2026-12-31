import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    # (filled by manage.py refresh_inflections, which runs when the server starts)

    dependencies = [
        ("dictionary", "0030_numerals"),
    ]

    operations = [
        migrations.CreateModel(
            name="InflectedForm",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("key", models.CharField(db_index=True, max_length=200)),
                ("part_of_speech", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE, related_name="+", to="dictionary.partofspeech")),
            ],
        ),
    ]
