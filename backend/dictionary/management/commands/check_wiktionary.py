"""Check which words named in etymologies (and cognates) have a Wiktionary page.

Words only link to Wiktionary once their page is known to exist. This asks Wiktionary about every
page not checked yet (and pages found missing more than 30 days ago), 50 titles a request with a
pause between requests, then reports per language how many words link.

    manage.py check_wiktionary            # check what is new, then report
    manage.py check_wiktionary --dry-run  # only report; no requests
    manage.py check_wiktionary --all      # check every page again
"""

import time
from collections import Counter, defaultdict

from django.core.management.base import BaseCommand

from dictionary import wiktionary
from dictionary.cognates import safe_url, wiktionary_name, wiktionary_page
from dictionary.models import Cognate, Entry, WiktionaryPage


class Command(BaseCommand):
    help = "Check which words in etymologies and cognates have a Wiktionary page."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Report only; ask Wiktionary nothing.")
        parser.add_argument("--all", action="store_true", help="Check every page again, not only new ones.")
        parser.add_argument("--pause", type=float, default=2.0, help="Seconds between requests (default 2).")
        parser.add_argument("--list-missing", action="store_true", help="List the words without a page.")

    def handle(self, *args, dry_run=False, all=False, pause=2.0, list_missing=False, **options):
        finder = wiktionary.Finder()
        # page → [(language, form, where)] for the report
        uses: dict[tuple[str, str], list] = defaultdict(list)
        for headword, text in Entry.objects.exclude(etymology="").values_list("headword", "etymology"):
            for m in finder.find(text):
                uses[m.page].append((m.language, m.form, headword))
        cognate_pages = set()
        for c in Cognate.objects.select_related("language", "entry"):
            page = None if safe_url(c.url) else wiktionary_page(c.language, c.form)
            if page:
                uses[page[:2]].append((c.language, c.form, f"{c.entry.headword} (cognate)"))
                cognate_pages.add(page[:2])

        pending = wiktionary.to_check(uses, recheck_all=all)
        self.stdout.write(f"{len(uses)} Wiktionary pages named ({len(cognate_pages)} by cognates); "
                          f"{len(pending)} to check.")

        if pending and not dry_run:
            done = 0

            def progress(section, batch, found):
                nonlocal done
                done += len(batch)
                self.stdout.write(f"  {done}/{len(pending)}  {section or 'Reconstruction'}: "
                                  f"{sum(found.values())} of {len(batch)} found")

            try:
                self._check(pending, pause, progress)
            except wiktionary.Unavailable as e:
                self.stderr.write(self.style.WARNING(f"Stopped: {e}. Run the command again later."))

        if not dry_run:
            stale = WiktionaryPage.objects.exclude(pk__in=self._used_ids(uses))
            removed = stale.count()
            if removed:
                stale.delete()
                self.stdout.write(f"Forgot {removed} pages no etymology or cognate names any more.")

        self._report(uses, list_missing)

    def _check(self, pending, pause, progress, tries=6):
        """Check in batches. When Wiktionary asks to slow down, wait as long as it says and carry
        on with what is left (answers so far are kept), slowing down a little each time."""
        for attempt in range(tries):
            try:
                wiktionary.check(pending, pause=pause, on_batch=progress)
                return
            except wiktionary.Unavailable as e:
                if not e.retry_after or attempt == tries - 1:
                    raise
                wait = min(max(e.retry_after, 10), 120)
                self.stdout.write(f"  Wiktionary asked to wait ({e}); carrying on in {wait:.0f}s…")
                time.sleep(wait)
                pause *= 1.5
                pending = wiktionary.to_check(pending)

    def _used_ids(self, uses):
        ids = []
        titles = {t for t, _ in uses}
        for pk, t, s in WiktionaryPage.objects.filter(title__in=titles).values_list("pk", "title", "section"):
            if (t, s) in uses:
                ids.append(pk)
        return ids

    def _report(self, uses, list_missing):
        exists = wiktionary.known(uses)
        rows: dict = defaultdict(Counter)
        names = {}
        missing = defaultdict(list)
        for page, found in uses.items():
            for lang, form, where in found:
                names[lang.pk] = lang
                status = "unchecked" if page not in exists else "linked" if exists[page] else "missing"
                rows[lang.pk][status] += 1
                if status == "missing":
                    missing[lang.pk].append(f"{form} ({where})")

        self.stdout.write("\nlanguage → Wiktionary name: linked / missing / unchecked")
        total = Counter()
        for pk in sorted(rows, key=lambda pk: -sum(rows[pk].values())):
            lang, c = names[pk], rows[pk]
            total.update(c)
            note = ""
            if not c["linked"] and c["missing"] >= 2:
                note = "  ← no pages found: is the Wiktionary name right? (Languages page)"
            self.stdout.write(f"  {lang.name} → {wiktionary_name(lang)}: "
                              f"{c['linked']} / {c['missing']} / {c['unchecked']}{note}")
            if list_missing and missing[pk]:
                self.stdout.write("      missing: " + ", ".join(sorted(missing[pk])))
        self.stdout.write(self.style.SUCCESS(
            f"\n{total['linked']} words link to Wiktionary; {total['missing']} have no page; "
            f"{total['unchecked']} not checked yet."))
