"""Authors and translators of works, until now names written on each work, become objects with a page
of their own. The same name (whatever its capitals) is the same person, on either side."""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from dictionary.text import normalise
from wiki.text import slugify

CREDITS = ("author", "translator")


def names_to_authors(apps, schema_editor):
    Author, Work = apps.get_model("library", "Author"), apps.get_model("library", "Work")
    known, slugs = {}, {"new"}
    for work in Work.objects.order_by("pk"):
        found = {}
        for credit in CREDITS:
            name = " ".join(getattr(work, f"{credit}_name").split())
            if not name:
                continue
            if name.casefold() not in known:
                base = slugify(name)[:110] or "author"
                slug, n = base, 2
                while slug in slugs:
                    slug, n = f"{base}-{n}", n + 1
                slugs.add(slug)
                known[name.casefold()] = Author.objects.create(title=name, slug=slug, sort_title=normalise(name)[:200])
            found[credit] = known[name.casefold()]
        if found:
            Work.objects.filter(pk=work.pk).update(**found)  # (leaves updated_at as it is)


def authors_to_names(apps, schema_editor):
    Work = apps.get_model("library", "Work")
    for work in Work.objects.select_related(*CREDITS):
        Work.objects.filter(pk=work.pk).update(
            **{f"{credit}_name": person.title for credit in CREDITS if (person := getattr(work, credit))})


class Migration(migrations.Migration):

    dependencies = [
        ("dictionary", "0022_citations"),
        ("library", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Author",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=200)),
                ("summary", models.CharField(blank=True, help_text="A sentence or two, shown below the title.", max_length=500)),
                ("body", models.TextField(blank=True, help_text="Markdown.")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("slug", models.CharField(help_text="Its address: /authors/<slug>.", max_length=120, unique=True)),
                ("sort_title", models.CharField(default="", editable=False, max_length=200)),
                ("pictures", models.ManyToManyField(blank=True, editable=False, related_name="%(class)ss", to="dictionary.picture")),
                ("updated_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["sort_title", "id"]},
        ),
        migrations.AddField(
            model_name="textrevision",
            name="author",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="revisions", to="library.author"),
        ),
        migrations.RenameField(model_name="work", old_name="author", new_name="author_name"),
        migrations.RenameField(model_name="work", old_name="translator", new_name="translator_name"),
        migrations.AddField(
            model_name="work",
            name="author",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="works", to="library.author"),
        ),
        migrations.AddField(
            model_name="work",
            name="translator",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="translations", to="library.author"),
        ),
        migrations.RunPython(names_to_authors, authors_to_names),
        migrations.RemoveField(model_name="work", name="author_name"),
        migrations.RemoveField(model_name="work", name="translator_name"),
    ]
