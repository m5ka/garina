"""Link entries as synonyms where they share a meaning: a gloss with the same text.

    manage.py link_synonyms            # add the links, then report
    manage.py link_synonyms --dry-run  # only report what would be linked

Only adds links: links made by hand stay, and nothing is unlinked. A link removed in the editor
comes back if the two entries still share a gloss when this is run again.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from dictionary.models import Entry
from dictionary.synonyms import find_pairs


class Command(BaseCommand):
    help = "Link entries that share a gloss as synonyms."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Report only; change nothing.")
        parser.add_argument("--show", type=int, default=15, help="How many new links to list (default 15).")

    def handle(self, *args, dry_run=False, show=15, **options):
        pairs = find_pairs()
        Through = Entry.synonyms.through
        existing = set(Through.objects.values_list("from_entry_id", "to_entry_id"))
        new = {pair: meanings for pair, meanings in pairs.items() if pair not in existing}
        names = dict(Entry.objects.values_list("pk", "headword"))

        self.stdout.write(f"{len(pairs)} pairs of entries share a gloss; {len(pairs) - len(new)} already linked.")
        for (a, b), meanings in sorted(new.items(), key=lambda kv: (names[kv[0][0]], names[kv[0][1]]))[:show]:
            self.stdout.write(f"  {names[a]} ~ {names[b]}: “{meanings[0]}”" + (f" (+{len(meanings) - 1})" if len(meanings) > 1 else ""))
        if len(new) > show:
            self.stdout.write(f"  … and {len(new) - show} more")

        if dry_run:
            self.stdout.write(f"Would link {len(new)} pairs (dry run: nothing changed).")
            return
        with transaction.atomic():
            Through.objects.bulk_create(
                [Through(from_entry_id=a, to_entry_id=b) for a, b in new]
                + [Through(from_entry_id=b, to_entry_id=a) for a, b in new],  # both ways: symmetrical
                ignore_conflicts=True,
            )
        self.stdout.write(self.style.SUCCESS(f"Linked {len(new)} pairs of synonyms."))
