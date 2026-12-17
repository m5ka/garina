"""
Link entries to the languages their etymologies name, without re-importing:

    uv run python manage.py detect_borrowings

Only adds links; existing ones (also those set by hand) are kept. Ignored languages are skipped.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from dictionary.borrowings import LanguageIndex
from dictionary.models import Borrowing, Entry


class Command(BaseCommand):
    help = "Detect borrowings and calques in all etymologies (adds links, keeps existing ones)."

    def handle(self, *args, **opts):
        before = Borrowing.objects.count()
        with transaction.atomic():
            index = LanguageIndex()
            for entry in Entry.objects.exclude(etymology=""):
                index.apply(entry)
        added = Borrowing.objects.count() - before
        self.stdout.write(self.style.SUCCESS(f"Added {added} borrowing links ({before + added} in total)."))
