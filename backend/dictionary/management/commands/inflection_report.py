"""What the rules of declension and conjugation (dictionary/inflection.py, conjugation.py) make of the
dictionary. Changes nothing.

    manage.py inflection_report                    # how many words have tables, and those to review
    manage.py inflection_report --missing          # also those whose entry doesn't say enough
    manage.py inflection_report --words knais cīwas  # the tables of these words
"""

from collections import Counter

from django.core.management.base import BaseCommand

from dictionary.inflection import CASES, DECLINED
from dictionary.models import Entry, PartOfSpeech
from dictionary.paradigms import table_of


class Command(BaseCommand):
    help = "Report which words can be declined or conjugated, and which need an editor's review. Changes nothing."

    def add_arguments(self, parser):
        parser.add_argument("--missing", action="store_true", help="Also list words whose entry doesn't say enough.")
        parser.add_argument("--words", nargs="+", metavar="WORD", help="Show the tables of these words instead.")

    def handle(self, *args, missing=False, words=None, **options):
        found = PartOfSpeech.objects.filter(entry__kind=Entry.Kind.WORD, pos__in=[*DECLINED, "verb"]).select_related("entry")
        if words:
            found = found.filter(entry__headword__in=words)
        declined, review, too_little = 0, [], []
        for p in found.order_by("entry__search_headword", "entry_id", "order"):
            line = f"#{p.entry_id} {p.entry.headword} ({', '.join(filter(None, (p.pos, p.gender, p.transitivity, p.stem)))})"
            result = table_of(p)
            if reason := result.get("withheld"):
                (review if result["review"] else too_little).append((line, reason))
                if words:
                    self.stdout.write(f"{line}\n  no table: {reason}\n")
                continue
            declined += 1
            if words:
                self.stdout.write(line)
                self.show(result["tables"])
                for section in result.get("sections", ()):
                    forms = ", ".join(" / ".join(f) or "—" for f in section["forms"].values())
                    self.stdout.write(f"  {section['name']:<18} {forms}")
                for comparative in result.get("comparatives", ()):
                    self.stdout.write(f"  comparative: {comparative['form']}")
                    self.show(comparative["tables"])
        if words:
            return
        self.stdout.write(f"{declined} have tables, {len(review)} to review, {len(too_little)} without enough information")
        self.stdout.write("\nTo review:")
        for line, reason in review:
            self.stdout.write(f"  {line}: {reason}")
        self.stdout.write("\nWithout enough information:")
        for reason, n in Counter(reason for _, reason in too_little).most_common():
            self.stdout.write(f"  {n} × {reason}")
        if missing:
            for line, reason in too_little:
                self.stdout.write(f"  {line}: {reason}")

    def show(self, tables):
        for table in tables:
            for number, forms in table["numbers"].items():
                self.stdout.write(f"  {table['gender']:<10} {number:<9} " + ", ".join(" / ".join(forms.get(c, [])) or "—" for c in CASES))
