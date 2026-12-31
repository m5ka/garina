from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("dictionary", "0026_word_groups"),
    ]

    operations = [
        migrations.AddField(
            model_name="partofspeech",
            name="number",
            field=models.CharField(
                blank=True, choices=[("plural", "plural only"), ("singular", "singular only")], max_length=10,
                help_text="For words that are only plural (or singular). The headword is then in that number.",
            ),
        ),
        migrations.AddField(
            model_name="partofspeech",
            name="irregular",
            field=models.JSONField(
                blank=True, null=True,
                help_text="Irregular stems and forms, as inflection.inflect takes them. Empty: go by the notes.",
            ),
        ),
        migrations.AddField(
            model_name="partofspeech",
            name="inflection",
            field=models.JSONField(editable=False, null=True),
        ),
        migrations.AddField(
            model_name="partofspeech",
            name="inflection_key",
            field=models.CharField(default="", editable=False, max_length=32),
        ),
    ]
