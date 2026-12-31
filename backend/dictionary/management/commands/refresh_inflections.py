"""Bring the stored inflection tables up to date with the rules (dictionary/inflection.py).

    manage.py refresh_inflections                # remake those that are out of date
    manage.py refresh_inflections --mark-review  # also mark entries whose grammar needs a look
    manage.py refresh_inflections --mark-review verb  # only of these parts of speech

Runs when the server starts; tables are otherwise remade as their entries are saved. Run
--mark-review by hand: an entry whose note was cleared but not its problem is marked again.
"""

from django.core.management.base import BaseCommand

from dictionary.paradigms import mark_for_review, refresh_all


class Command(BaseCommand):
    help = "Bring the stored inflection tables up to date with the rules."

    def add_arguments(self, parser):
        parser.add_argument("--mark-review", nargs="*", metavar="POS",
                            help="Also mark entries for review whose irregular forms or grammar were not understood.")

    def handle(self, *args, mark_review=None, **options):
        self.stdout.write(f"{refresh_all()} inflection tables brought up to date")
        if mark_review is not None:
            self.stdout.write(f"{len(mark_for_review(mark_review))} entries marked for review")
