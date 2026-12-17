"""Add a tag (topic) to the meanings of a list of words. The same as “Add to many words” on the
Topics page, for use from a terminal.

    manage.py tag_words name words.txt --dry-run   # one word per line; check first
    manage.py tag_words name words.txt

See dictionary/bulk.py for how words are matched.
"""

import sys

from django.core.management.base import BaseCommand, CommandError

from dictionary.bulk import MAX_WORDS, parse_word_list, tag_words
from dictionary.models import Tag


class Command(BaseCommand):
    help = "Add a tag to the meanings of the words in a list (a file, or pasted)."

    def add_arguments(self, parser):
        parser.add_argument("tag", help="Name of an existing tag, e.g. name")
        parser.add_argument("file", nargs="?", help="Text file with one word per line (default: read standard input)")
        parser.add_argument("--dry-run", action="store_true", help="Report only; change nothing.")

    def handle(self, *args, tag, file=None, dry_run=False, **options):
        try:
            tag_obj = Tag.objects.get(name__iexact=tag.strip())
        except Tag.DoesNotExist:
            raise CommandError(f"There is no tag “{tag}”. Tags: " + ", ".join(Tag.objects.values_list("name", flat=True)))
        if file:
            with open(file, encoding="utf-8") as handle:
                text = handle.read()
        else:
            if sys.stdin.isatty():
                self.stderr.write("Paste the words, one per line, then press Ctrl-D on an empty line.")
            text = sys.stdin.read()
        words = parse_word_list(text)
        if not words:
            raise CommandError("No words given.")
        if len(words) > MAX_WORDS:
            raise CommandError(f"At most {MAX_WORDS} words at a time.")

        r = tag_words(tag_obj, words, apply=not dry_run)
        sections = [
            ("Not found", r["missing"]),
            ("Several entries match without accents (write the accents)", r["ambiguous"]),
            ("Matched ignoring accents", [f"{u['word']} → {u['headword']}" for u in r["unaccented"]]),
            ("Homonyms (all tagged)", r["homonyms"]),
            ("Several meanings or homonyms (all tagged)",
             [f"{s['headword']}: " + " / ".join(m["text"] for m in s["meanings"]) for s in r["to_confirm"]]),
        ]
        for title, items in sections:
            if items:
                self.stdout.write(self.style.WARNING(f"{title} ({len(items)}):"))
                for item in items:
                    self.stdout.write(f"  {item}")
        summary = (f"{r['words']} words, {r['entries']} entries found: {r['meanings_to_tag']} meanings in "
                   f"{r['entries_to_change']} entries {'to tag' if dry_run else 'tagged'} “{r['tag']}”; "
                   f"{r['already_tagged']} already had it.")
        if dry_run:
            self.stdout.write(summary + " Dry run: nothing changed.")
        else:
            self.stdout.write(self.style.SUCCESS(summary))
