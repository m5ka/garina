"""File inherited words without a root under the root Wiktionary gives for their form.

    manage.py fill_roots --dry-run   # report how many would get a root
    manage.py fill_roots

The same as “Find roots on Wiktionary” in the menu of the Roots page. About one request per 50 words.
"""

from django.core.management.base import BaseCommand

from dictionary.roots import fill_from_wiktionary


class Command(BaseCommand):
    help = "Find the roots of inherited words on Wiktionary."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Report only; change nothing.")

    def handle(self, *args, dry_run=False, **options):
        stats = fill_from_wiktionary(dry_run=dry_run)
        self.stdout.write(
            f"{stats['entries']} inherited words without a root ({stats['forms']} forms): "
            f"{stats['with_root']} {'would get' if dry_run else 'got'} a root"
            + ("" if dry_run else f", {stats['new_roots']} roots new") + "."
        )
        if dry_run and stats.get("root_forms"):
            self.stdout.write(f"{len(stats['root_forms'])} roots, e.g. " + ", ".join(stats["root_forms"][:25]))
