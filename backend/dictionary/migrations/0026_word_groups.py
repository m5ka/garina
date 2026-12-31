from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("dictionary", "0025_synonym_groups"),
    ]

    operations = [
        migrations.RenameModel(old_name="SynonymGroup", new_name="WordGroup"),
        migrations.AlterField(
            model_name="wordgroup",
            name="entries",
            field=models.ManyToManyField(related_name="word_groups", to="dictionary.entry"),
        ),
        migrations.AlterField(
            model_name="wordgroup",
            name="meaning",
            field=models.CharField(blank=True, help_text="What they share, e.g. “window”.", max_length=200),
        ),
        migrations.AddField(
            model_name="wordgroup",
            name="relation",
            field=models.CharField(
                choices=[("synonym", "synonyms"), ("see_also", "see also")],
                db_index=True, default="synonym", max_length=10,
            ),
        ),
        migrations.AddField(
            model_name="entry",
            name="see_also_entries",
            field=models.ManyToManyField(blank=True, to="dictionary.entry"),
        ),
    ]
