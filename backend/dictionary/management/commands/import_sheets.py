"""
Import the classical and neo-Oderian Google Sheets CSV exports.

    uv run python manage.py import_sheets --classical oderian.csv --neo neo-oderian.csv \
        --classical-derivations classical-derivations.csv --neo-derivations neo-derivations.csv

Rows are imported in the sheets' “#” order (classical first), so entry IDs keep
the order in which words were coined. The derivation sheets follow: each prefix or
suffix becomes an entry of kind “affix”. Anything the importer had to guess is
marked “needs review” with an explanation, so it can be checked in the app.
"""

import csv
import datetime as dt
import io
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from dictionary.models import Citation, Entry, Example, Gloss, Label, Language, PartOfSpeech, Period, Revision, Tag, Variety, WordGroup
from dictionary.borrowings import LanguageIndex
from dictionary.services import refresh_all_search, relink_etymologies
from dictionary.text import add_pie_prefix, flatten, gloss_key, label_kind, normalise, parse_gloss_cell, split_forms
from library.models import Author, Page, Work
from library.services import linking_to_entries
from wiki.models import Article, Section

POS_VALUES = {c.value for c in PartOfSpeech.Pos}
GENDER_VALUES = {c.value for c in PartOfSpeech.Gender}
TRANSITIVITY_VALUES = {c.value for c in PartOfSpeech.Transitivity}
STEM_VALUES = {c.value for c in PartOfSpeech.Stem}

NEO_PERIODS = {"📖 biblical": "biblical", "🌾 mediæval": "medieval", "🌆 neo": "neo"}


def open_source(source: str):
    """A local CSV path, or an http(s) URL such as a Google Sheets CSV export link."""
    if source.startswith(("http://", "https://")):
        with urllib.request.urlopen(source, timeout=60) as response:
            return io.StringIO(response.read().decode("utf-8-sig"))
    path = Path(source)
    if not path.exists():
        raise CommandError(f"File not found: {source}")
    return path.open(encoding="utf-8")


def parse_date(value: str):
    value = (value or "").strip()
    if not value:
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        return None


def parse_number(value: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 10**9  # rows without a number go last


def split_tag(raw: str) -> tuple[str, str]:
    """“💻️ computing” -> (“💻️”, “computing”)."""
    raw = raw.strip()
    first, _, rest = raw.partition(" ")
    if rest and not any(c.isalpha() for c in first):
        return first, rest.strip()
    return "", raw


class Importer:
    def __init__(self, stdout):
        self.stdout = stdout
        self.periods = {p.slug: p for p in Period.objects.all()}
        self.order = {p.slug: p.order for p in self.periods.values()}
        self.tags: dict[str, Tag] = {t.name: t for t in Tag.objects.all()}
        self.labels: dict[str, Label] = {lbl.name: lbl for lbl in Label.objects.all()}
        self.by_headword: dict[str, list[Entry]] = defaultdict(list)
        self.affix_keys: dict[tuple[str, str], Entry] = {}
        self.stats = Counter()

    # -- lookups -----------------------------------------------------------
    def tag(self, name: str, emoji: str = "") -> Tag:
        tag = self.tags.get(name)
        if tag is None:
            tag = self.tags[name] = Tag.objects.create(name=name, emoji=emoji)
        elif emoji and not tag.emoji:
            tag.emoji = emoji
            tag.save(update_fields=["emoji"])
        return tag

    def label(self, name: str) -> Label:
        label = self.labels.get(name)
        if label is None:
            label = self.labels[name] = Label.objects.create(name=name, kind=label_kind(name))
        return label

    # -- helpers -----------------------------------------------------------
    @staticmethod
    def flag(entry: Entry, reason: str):
        entry.needs_review = True
        entry.review_note = f"{entry.review_note}\n• {reason}".strip()

    def grammar(self, entry: Entry, pos: str, bugatis: str, qrtus: str, glosses) -> PartOfSpeech:
        pos = pos.strip()
        bugatis = bugatis.strip()
        qrtus = qrtus.strip()
        if pos and pos not in POS_VALUES:
            self.flag(entry, f"Unknown part of speech “{pos}” in sheet.")
            pos = ""
        if not pos:
            first_text = glosses[0].text if glosses else ""
            if bugatis in GENDER_VALUES:
                pos = "noun"
            elif bugatis in TRANSITIVITY_VALUES or first_text.startswith("to "):
                pos = "verb"
            self.flag(entry, f"Part of speech missing in sheet{'; guessed ' + pos if pos else ''}.")

        p = PartOfSpeech(entry=entry, pos=pos, stem=qrtus if qrtus in STEM_VALUES else "")
        if bugatis in GENDER_VALUES:
            p.gender = bugatis
        elif bugatis in TRANSITIVITY_VALUES:
            p.transitivity = bugatis
        p.clean_grammar()
        lost = [v for v, kept in ((bugatis, p.gender or p.transitivity), (qrtus, p.stem)) if v and not kept]
        if lost:
            self.flag(entry, f"Sheet value(s) {', '.join(lost)} don't apply to a {pos or 'word'} and were dropped.")
        return p

    def find_merge_target(self, headword: str, etymology: str) -> Entry | None:
        """Same headword and same etymology (or etymology = the word itself) → same entry."""
        ety = etymology.strip()
        for candidate in reversed(self.by_headword.get(headword, [])):
            if ety == headword or (ety and ety == candidate.etymology.strip()):
                return candidate
        return None

    def new_entry(self, headword, etymology, date_added, source) -> Entry:
        entry = Entry.objects.create(
            headword=headword, etymology=etymology.strip(), date_added=date_added, source=source
        )
        self.by_headword[headword].append(entry)
        self.stats["entries"] += 1
        return entry

    def save_glosses(self, pos: PartOfSpeech, parsed, *, default_period, date_added,
                     tags=(), tag_filter=None, origin="", skip_keys=frozenset()):
        order = pos.glosses.count()
        created = []

        def save(items, parent):
            nonlocal order
            for g in items:
                if gloss_key(g.text) in skip_keys and parent is None:
                    self.stats["glosses_already_present"] += 1
                    continue
                period = self.periods[g.period or default_period]
                gloss = Gloss.objects.create(
                    part_of_speech=pos, parent=parent, order=order, emoji=g.emoji, text=g.text,
                    note=g.note, origin=origin, first_period=period, date_added=date_added,
                )
                order += 1
                self.stats["glosses"] += 1
                if g.labels:
                    gloss.labels.set([self.label(n) for n in g.labels])
                gloss_tags = [self.tag(t) for t in g.topics]
                if tag_filter is None or tag_filter(g):
                    gloss_tags += list(tags)
                if gloss_tags:
                    gloss.tags.set(gloss_tags)
                created.append(gloss)
                save(g.children, gloss)

        save(parsed, None)
        return created

    # -- classical sheet ---------------------------------------------------
    def import_classical(self, source: str):
        rows = list(csv.reader(open_source(source)))
        header_at = next(i for i, r in enumerate(rows) if r[:2] == ["rasnas", "sraumnnas"])
        header = rows[header_at]
        col = {name: header.index(name) for name in header}
        data = [r for r in rows[header_at + 1:] if len(r) > 1 and r[col["sraumnnas"]].strip()]
        data.sort(key=lambda r: parse_number(r[col["#"]]))

        for r in data:
            headword = r[col["sraumnnas"]].strip()
            etymology = add_pie_prefix(r[col["urāds"]])  # “swéḱruh₂” → “pie *swéḱruh₂”
            date_added = parse_date(r[col["deinas"]])
            parsed = parse_gloss_cell(r[col["meinam"]])

            entry = self.find_merge_target(headword, etymology)
            if entry is None:
                entry = self.new_entry(headword, etymology, date_added, Entry.Source.CLASSICAL_SHEET)
                if not date_added:
                    self.flag(entry, "No date in the classical sheet.")
            else:
                self.stats["merged_parts_of_speech"] += 1

            pos = self.grammar(entry, r[col["aktis"]], r[col["bugatis"]], r[col["qrtus"]], parsed)
            pos.order = entry.parts_of_speech.count()
            pos.inflection_notes = r[col["nsaditis"]].strip()
            pos.save()
            self.save_glosses(pos, parsed, default_period="classical", date_added=date_added)
            entry.save()
            self.stats["classical_rows"] += 1

    # -- derivation sheets ---------------------------------------------------
    # Columns (both sheets): derivation, role, inflexion, morph, usage, irregular, etymology,
    # example. The classical sheet has a second header row (“syntax” spans role + inflexion).
    def import_derivations(self, source: str, period: str, entry_source: str):
        rows = list(csv.reader(open_source(source)))
        start = next(i for i, r in enumerate(rows) if r and r[0].strip() == "derivation") + 1
        if start < len(rows) and not rows[start][0].strip() and "role" in rows[start]:
            start += 1
        for r in rows[start:]:
            r = (r + [""] * 8)[:8]
            if not r[0].strip():
                continue
            derivation, role, inflexion, morph, usage, irregular, etymology, example = r
            etymology = add_pie_prefix(etymology)
            lines = [line.strip() for line in derivation.splitlines() if line.strip()]
            roles = _cell_lines(role)
            grammar_lines = [_cell_lines(c) for c in (role, inflexion, morph)]
            if len(lines) > 1 and any(len(c) == len(lines) for c in grammar_lines):
                # One line per form (“-ēnas / -ēntis”: adjective / noun; “-futān / -futnī”:
                # variable cons stem / feminine i-stem): separate affixes. A single-line cell
                # (“noun”) applies to every line.
                irregulars = _cell_lines(irregular)
                for i, line in enumerate(lines):
                    ro, infl, mrph = (_line(c, i, len(lines), broadcast=True) for c in grammar_lines)
                    irr = _line(irregulars, i, len(lines))  # notes belong to their own line only
                    self.add_affix(line, [(ro, infl, mrph, irr)], usage, etymology, example,
                                   period, entry_source)
            else:
                grammar = [(role.strip(), inflexion.strip(), morph.strip(), irregular.strip())]
                if len(roles) > 1:  # several roles but one form: several parts of speech
                    columns = [_cell_lines(c) for c in (inflexion, morph, irregular)]
                    grammar = [(ro, *(_line(c, i, len(roles)) for c in columns)) for i, ro in enumerate(roles)]
                self.add_affix(derivation, grammar, usage, etymology, example, period, entry_source)

    def add_affix(self, derivation, grammar, usage, etymology, example, period, entry_source):
        forms = split_forms(derivation)
        headword, others = forms[0], forms[1:]
        entry = Entry.objects.create(
            kind=Entry.Kind.AFFIX, headword=headword, forms=others, etymology=etymology.strip(),
            source=entry_source,
        )
        self.stats["affixes"] += 1
        parsed = parse_gloss_cell(usage)
        if not ("-" in headword):
            self.flag(entry, "No hyphen in the sheet: is this a prefix or a suffix?")
        if "???" in usage or not parsed:
            self.flag(entry, "The usage in the sheet is unfinished or missing.")

        first_pos = None
        for order, (role, inflexion, morph, irregular) in enumerate(grammar):
            pos = PartOfSpeech(entry=entry, order=order, pos=role if role in POS_VALUES else "")
            notes = [irregular] if irregular else []
            if role and role not in POS_VALUES:
                notes.insert(0, role)
                self.flag(entry, f"Unknown role “{role}” in the sheet; kept in the inflection notes.")
            if inflexion in GENDER_VALUES:
                pos.gender = inflexion
            elif inflexion in TRANSITIVITY_VALUES:
                pos.transitivity = inflexion
            if morph in STEM_VALUES:
                pos.stem = morph
            pos.clean_grammar()
            # Values that don't fit the part of speech (a stem on a prefix …) stay visible as notes.
            for value, kept in ((inflexion, pos.gender or pos.transitivity), (morph, pos.stem)):
                if value and not kept:
                    notes.insert(0, value)
            pos.inflection_notes = "\n".join(notes)
            pos.save()
            first_pos = first_pos or pos

        glosses = self.save_glosses(first_pos, parsed, default_period=period, date_added=None)
        for extra in Entry.objects.get(pk=entry.pk).parts_of_speech.exclude(pk=first_pos.pk):
            # The same usage applies to each role of the affix.
            self.save_glosses(extra, parsed, default_period=period, date_added=None)

        pairs = _cell_lines(example)
        pairs = [line for line in pairs if line]
        if glosses and pairs:
            for i in range(0, len(pairs), 2):
                Example.objects.create(
                    gloss=glosses[0], order=i // 2, text=pairs[i],
                    translation=pairs[i + 1] if i + 1 < len(pairs) else "",
                )
                self.stats["affix_examples"] += 1

        # Same affix listed twice (“fi” and “fi-”)?
        key = (normalise(headword).strip("-"), gloss_key(parsed[0].text) if parsed else "")
        twin = self.affix_keys.get(key)
        if twin:
            self.flag(entry, f"Looks like a duplicate of “{twin.headword}” (#{twin.pk}).")
        else:
            self.affix_keys[key] = entry
        entry.save()

    def flag_ambiguous(self, ambiguous: dict[int, dict[str, list[int]]]):
        for entry in Entry.objects.filter(pk__in=ambiguous):
            for form, tied in ambiguous[entry.pk].items():
                options = ", ".join(f"#{t}" for t in tied)
                self.flag(entry, f"Etymology mentions {form}, which matches several affixes ({options}); "
                                 "link the right one.")
                self.stats["ambiguous_affix_mentions"] += 1
            entry.save(update_fields=["needs_review", "review_note"])

    # -- neo sheet ---------------------------------------------------------
    def import_neo(self, source: str):
        rows = list(csv.reader(open_source(source)))
        header = rows[0]
        word_col = next(i for i, h in enumerate(header) if h.startswith("urdam"))
        col = {name: header.index(name) for name in header}
        data = [r for r in rows[1:] if len(r) > 1 and r[word_col].strip()]
        data.sort(key=lambda r: parse_number(r[col["#"]]))

        for r in data:
            headword = r[word_col].strip()
            kind = r[col["neujam qē"]].strip()
            etymology = add_pie_prefix(r[col["uráds"]])
            date_added = parse_date(r[col["deinas"]])
            parsed = parse_gloss_cell(r[col["meinam"]])
            period = NEO_PERIODS.get(r[col["laiqam"]].strip())
            tags = [self.tag(name, emoji) for emoji, name in
                    (split_tag(t) for t in r[col["genai"]].split(",") if t.strip())]
            self.stats["neo_rows"] += 1

            if kind == "new meaning":
                if self.add_meaning(r, col, headword, etymology, date_added, parsed, period, tags):
                    continue
            entry = self.find_merge_target(headword, etymology)
            if entry is None:
                entry = self.new_entry(headword, etymology, date_added, Entry.Source.NEO_SHEET)
            else:
                self.stats["merged_parts_of_speech"] += 1
            if kind == "new meaning":
                self.flag(entry, "Marked “new meaning” in the neo sheet, but no earlier word with this spelling was found.")
            if not date_added:
                self.flag(entry, "No date in the neo sheet.")
            if not period:
                period = "neo"
                self.flag(entry, "No period (laiqam) in the neo sheet; assumed neo.")

            pos = self.grammar(entry, r[col["aktis"]], r[col["bugatis"]], r[col["qrtus"]], parsed)
            pos.order = entry.parts_of_speech.count()
            pos.inflection_notes = r[col["nsaditis"]].strip()
            pos.save()
            tag_filter = self.tag_filter(entry, parsed, period, tags)
            self.save_glosses(pos, parsed, default_period=period, date_added=date_added,
                              tags=tags, tag_filter=tag_filter)
            entry.save()

    def tag_filter(self, entry, parsed, period, tags):
        """If a row mixes periods (a medieval word with a “(neo)” sense), the topic
        tags in the sheet usually belong to the later sense only (e.g. arnilaubam)."""
        later = [g for g in flatten(parsed) if g.period and self.order[g.period] > self.order[period]]
        if not later or not tags:
            return None
        self.flag(entry, "Row mixes periods; its category tags were put on the later sense(s) only. Please check.")
        later_ids = {id(g) for g in later}
        return lambda g: id(g) in later_ids

    def add_meaning(self, r, col, headword, etymology, date_added, parsed, period, tags) -> bool:
        candidates = self.by_headword.get(headword, [])
        if not candidates:
            return False
        pos_value = r[col["aktis"]].strip()
        matches = [
            (e, p) for e in candidates for p in e.parts_of_speech.all()
            if not pos_value or p.pos == pos_value
        ]
        if not matches:
            entry = candidates[0]
            pos = self.grammar(entry, pos_value, r[col["bugatis"]], r[col["qrtus"]], parsed)
            pos.order = entry.parts_of_speech.count()
            pos.save()
            self.flag(entry, f"Neo sheet added a {pos_value or 'new'} sense; created a new part of speech for it.")
        else:
            entry, pos = matches[0]
            if len({e.pk for e, _ in matches}) > 1:
                self.flag(entry, "Neo sheet “new meaning” could belong to more than one homonym; attached here.")
        if not period:
            period = "neo"
            self.flag(entry, "No period (laiqam) in the neo sheet for a new meaning; assumed neo.")

        existing = {gloss_key(t) for t in Gloss.objects.filter(part_of_speech__entry=entry).values_list("text", flat=True)}
        tag_filter = self.tag_filter(entry, parsed, period, tags)
        created = self.save_glosses(
            pos, parsed, default_period=period, date_added=date_added, tags=tags,
            tag_filter=tag_filter, origin=etymology.strip(), skip_keys=existing,
        )
        if r[col["nsaditis"]].strip() and not pos.inflection_notes:
            pos.inflection_notes = r[col["nsaditis"]].strip()
            pos.save()
        entry.save()
        self.stats["new_meanings"] += len(created)
        return True


def _cell_lines(cell: str) -> list[str]:
    """Lines of a cell, keeping empty lines in the middle (they align with other columns)."""
    lines = [line.strip() for line in (cell or "").split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    return lines


def _line(lines: list[str], i: int, count: int, broadcast: bool = False) -> str:
    """Line i of a column aligned with ``count`` lines. Otherwise the whole cell: for the first
    line only, or for every line with ``broadcast`` when the cell has a single line."""
    if len(lines) == count:
        return lines[i]
    if broadcast and len(lines) == 1:
        return lines[0]
    return "\n".join(lines).strip() if i == 0 else ""


def reset_ids():
    """Start numbering from 1 again so that entry IDs follow the sheets' order."""
    if connection.vendor != "sqlite":
        return
    tables = [m._meta.db_table for m in (Entry, PartOfSpeech, Gloss, Tag, Label, Example, Citation)]
    tables.append(Entry.etymology_links.through._meta.db_table)
    with connection.cursor() as cursor:
        cursor.execute(
            f"DELETE FROM sqlite_sequence WHERE name IN ({', '.join(['%s'] * len(tables))})", tables
        )


class Command(BaseCommand):
    help = "Import the classical and neo-Oderian sheets (CSV exports)."

    def add_arguments(self, parser):
        parser.add_argument("--classical", required=True,
                            help="Classical sheet: CSV file path or CSV export URL")
        parser.add_argument("--neo", required=True,
                            help="Neo-Oderian sheet: CSV file path or CSV export URL")
        parser.add_argument("--classical-derivations",
                            help="Classical derivations sheet (prefixes and suffixes): CSV path or URL")
        parser.add_argument("--neo-derivations",
                            help="Neo-Oderian derivations sheet: CSV path or URL")
        parser.add_argument("--replace", action="store_true",
                            help="Delete all existing entries (with everything added to them in the app: "
                                 "cognates, links, synonyms, tags, labels) before importing. Languages and "
                                 "the revision log are kept. A backup is taken first.")
        parser.add_argument("--discard-app-edits", action="store_true",
                            help="With --replace: go ahead even though entries were created or edited in "
                                 "the app (that work is lost, apart from the backup and the revision log).")

    def handle(self, *args, **opts):
        if Entry.objects.exists() and not opts["replace"]:
            raise CommandError("The dictionary already has entries. Pass --replace to wipe and re-import.")
        if opts["replace"] and Entry.objects.exists():
            edited = Revision.objects.count()
            created = Entry.objects.filter(source=Entry.Source.MANUAL).count()
            if (edited or created) and not opts["discard_app_edits"]:
                raise CommandError(
                    f"Entries were edited in the app ({edited} saves in the revision log, {created} entries "
                    "created there). --replace would throw that work away. If that is really what you "
                    "want, add --discard-app-edits.")
            articles = Article.objects.count()
            culture = Article.objects.filter(section=Section.CULTURE).count()
            if articles and not opts["discard_app_edits"]:
                raise CommandError(
                    f"The encyclopedia has {articles - culture} articles and Culture {culture}. --replace gives entries and topics new numbers, so "
                    "the articles would lose their categories and their links to entries could lead to "
                    "other words. If that is really what you want, add --discard-app-edits.")
            varieties = Variety.objects.count()
            if varieties and not opts["discard_app_edits"]:
                raise CommandError(
                    f"There are {varieties} varieties of Oderian. --replace would delete what "
                    "the words are in them, and links to entries on their pages could lead to other words. If that is really "
                    "what you want, add --discard-app-edits.")
            linking = [t.title for model in (Page, Author, Work) for t in linking_to_entries(model).only("title")]
            if linking and not opts["discard_app_edits"]:
                raise CommandError(
                    f"These pages, authors and works link to entries: {', '.join(linking)}. --replace gives entries new "
                    "numbers, so the links could lead to other words. If that is really what you want, add "
                    "--discard-app-edits.")
            call_command("backup_db", label="pre-import", stdout=self.stdout)

        with transaction.atomic():
            if opts["replace"]:
                Entry.objects.all().delete()
                WordGroup.objects.all().delete()
                Tag.objects.all().delete()
                Label.objects.all().delete()
                reset_ids()
            importer = Importer(self.stdout)
            importer.import_classical(opts["classical"])
            importer.import_neo(opts["neo"])
            if opts["classical_derivations"]:
                importer.import_derivations(opts["classical_derivations"], "classical",
                                            Entry.Source.CLASSICAL_DERIVATIONS)
            if opts["neo_derivations"]:
                importer.import_derivations(opts["neo_derivations"], "neo", Entry.Source.NEO_DERIVATIONS)
            refresh_all_search()  # periods are needed to choose between affixes
            links, ambiguous = relink_etymologies()
            importer.flag_ambiguous(ambiguous)
            languages = LanguageIndex()
            borrowings = sum(languages.apply(e) for e in Entry.objects.exclude(etymology=""))

        s = importer.stats
        self.stdout.write(self.style.SUCCESS(
            f"Imported {s['classical_rows']} classical and {s['neo_rows']} neo rows → "
            f"{s['entries']} entries, {s['glosses']} glosses "
            f"({s['new_meanings']} new meanings added to older words, "
            f"{s['merged_parts_of_speech']} rows merged as extra parts of speech, "
            f"{s['glosses_already_present']} repeated glosses skipped), {links} etymology links."
        ))
        self.stdout.write(
            f"Borrowings: {borrowings} links to {Language.objects.filter(borrowings__isnull=False).distinct().count()} "
            "source languages (rename and merge them on the Languages page)."
        )
        if s["affixes"]:
            affix_links = Entry.etymology_links.through.objects.filter(to_entry__kind=Entry.Kind.AFFIX, derived=True).count()
            self.stdout.write(
                f"Derivations: {s['affixes']} affixes, {s['affix_examples']} examples; "
                f"{affix_links} words link to an affix, {s['ambiguous_affix_mentions']} affix mentions "
                "matched several affixes and were left for review."
            )
        flagged = Entry.objects.filter(needs_review=True).count()
        self.stdout.write(f"{flagged} entries are marked “needs review”; filter by it in the app.")
        unknown = Label.objects.filter(kind="other").values_list("name", flat=True)
        if unknown:
            self.stdout.write("Labels without a known kind: " + ", ".join(sorted(unknown)))

