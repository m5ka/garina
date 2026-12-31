"""Business logic shared by the API and the import command."""

import re
from collections import defaultdict

from django.db import transaction
from django.db.models import Prefetch

from wiki.models import Article

from . import pictures as picture_files
from . import paradigms, recordings, wiktionary
from .borrowings import LanguageIndex, language_key
from .cognates import cognate_link, safe_url, wiktionary_page
from .models import Borrowing, Citation, Cognate, Entry, EntryRoot, EtymologyLink, Example, Gloss, GlossPicture, Label, PartOfSpeech, Period, Picture, Recording, Revision, Root, SeeAlso, Tag, Variety, VarietyForms, WordGroup
from .spelling import caption, classical, classical_etymology, classical_links, known_spellings, linked_words
from .synonyms import MAX_GROUP, PAIRS, delete_small_groups, drop_covered_pairs, members, touch
from .text import (
    etymology_mentions, expand_form, gloss_key, headword_search_text, headword_sort_key, meaning_sort_key,
    normalise, without_marks,
)


class ValidationFailed(Exception):
    """A save the API refuses: 400 by default; ``status``/``code`` for the other cases."""

    status = 400
    code = "invalid"


class EditConflict(ValidationFailed):
    status = 409
    code = "conflict"


class EntryGone(ValidationFailed):
    status = 404
    code = "gone"


def _ms(moment) -> int:
    # the API sends times to the millisecond; the database keeps microseconds
    return int(moment.timestamp() * 1000)


# ---------------------------------------------------------------------------
# Etymology links
# ---------------------------------------------------------------------------

class LinkIndex:
    """Which entries a word or affix mentioned in an etymology can refer to.

    Plain mentions resolve as before: by headword, a quoted gloss picking between homonyms.
    A word's other forms count only when no headword (or affix) is spelled that way.
    Affix mentions also match the affixes' other forms and spelled-out notation (-(i)kas →
    -ikas, -kas). When several affixes share a form (-ān: agent nouns, but also neo-Oderian
    “-one” and “-on”), the one that fits the citing word best wins: not newer than the word,
    forming its part of speech and gender, from its period, sharing a topic or matching an
    English suffix in its gloss (acetone ↔ “-one, ketone”). Among affixes from the same sheet
    that still tie, the first in the sheet wins (as with homonymous words); a tie between the
    classical and neo-Oderian sheets is reported, not guessed.
    """

    def __init__(self):
        self.by_form: dict[str, list[int]] = defaultdict(list)
        self.by_word_form: dict[str, list[int]] = defaultdict(list)  # words' other forms
        self.kind: dict[int, str] = {}
        self.source: dict[int, str] = {}
        self._hints = None
        self.period: dict[int, int | None] = {}
        self.grammar: dict[int, set[tuple[str, str]]] = defaultdict(set)
        self._gloss_keys: dict[int, list[str]] | None = None
        for pk, headword, kind, forms, order, source in Entry.objects.values_list(
            "pk", "headword", "kind", "forms", "period_order", "source"
        ):
            self.kind[pk] = kind
            self.source[pk] = source
            self.period[pk] = order
            spellings = dict.fromkeys(s for form in [headword, *(forms or [])] for s in (form, *expand_form(form)))
            for key in spellings:
                exact = key == headword or kind == Entry.Kind.AFFIX
                (self.by_form if exact else self.by_word_form)[key].append(pk)
        for entry_id, pos, gender in PartOfSpeech.objects.values_list("entry_id", "pos", "gender"):
            self.grammar[entry_id].add((pos, gender))

    def gloss_keys(self, pk: int) -> list[str]:
        if self._gloss_keys is None:
            self._gloss_keys = defaultdict(list)
            for entry_id, text in Gloss.objects.values_list("part_of_speech__entry_id", "text"):
                self._gloss_keys[entry_id].append(gloss_key(text))
        return self._gloss_keys[pk]

    def hints(self):
        """Per entry: its gloss words and topic tags; per affix: English suffixes in its glosses."""
        if self._hints is None:
            words, tags, suffixes = defaultdict(set), defaultdict(set), defaultdict(set)
            for entry_id, text in Gloss.objects.values_list("part_of_speech__entry_id", "text"):
                words[entry_id].update(re.findall(r"[a-z]+", normalise(text)))
                if self.kind.get(entry_id) == Entry.Kind.AFFIX:
                    suffixes[entry_id].update(re.findall(r"(?<![\w-])-([a-z]{2,})\b", normalise(text)))
            for entry_id, tag_id in Gloss.tags.through.objects.values_list(
                "gloss__part_of_speech__entry_id", "tag_id"
            ):
                tags[entry_id].add(tag_id)
            self._hints = (words, tags, suffixes)
        return self._hints

    def _meaning_score(self, affix: int, citing: int | None) -> float:
        if citing is None:
            return 0
        words, tags, suffixes = self.hints()
        score = 0.0
        if tags[affix] & tags[citing]:
            score += 2
        if any(w.endswith(sfx) and w != sfx for sfx in suffixes[affix] for w in words[citing]):
            score += 2
        return score

    def _affix_score(self, affix: int, period: int | None, grammar: set[tuple[str, str]]) -> float:
        score = 0.0
        affix_period = self.period.get(affix)
        if period is not None and affix_period is not None:
            if affix_period > period:
                return -100  # an affix can't form a word older than itself
            if affix_period == period:
                score += 1
        poses = {p for p, _ in grammar}
        for pos, gender in self.grammar.get(affix, ()):
            if pos and pos in poses:
                score += 2
                genders = {g for p, g in grammar if p == pos}
                if gender and (gender in genders or gender == PartOfSpeech.Gender.VARIABLE):
                    score += 1
                break
        return score

    def resolve(self, word: str, quoted: str, *, citing: int | None = None,
                period: int | None = None, grammar=frozenset()):
        """→ (entry id or None, list of tied candidates when the choice is ambiguous)."""
        candidates = [c for c in self.by_form.get(word, []) if c != citing]
        if not candidates:
            candidates = [c for c in self.by_word_form.get(word, []) if c != citing]
        if not candidates:
            return None, []
        if len(candidates) == 1:
            return candidates[0], []
        if quoted:
            key = gloss_key(quoted)
            match = next((c for c in candidates if any(key in g for g in self.gloss_keys(c))), None)
            if match:
                return match, []
        affixes = [c for c in candidates if self.kind[c] == Entry.Kind.AFFIX]
        if "-" in word and affixes:
            scores = {a: self._affix_score(a, period, grammar) for a in affixes}
            best = max(scores.values())
            tied = sorted(a for a, sc in scores.items() if sc == best)
            if len(tied) > 1:
                scores = {a: self._meaning_score(a, citing) for a in tied}
                best = max(scores.values())
                tied = sorted(a for a, sc in scores.items() if sc == best)
            if len({self.source[a] for a in tied}) > 1:
                return None, tied
            return tied[0], []
        words = [c for c in candidates if self.kind[c] == Entry.Kind.WORD]
        return (words or candidates)[0], []

    def links_for(self, text: str, mentions=etymology_mentions, **context):
        """→ ({linked entry id: derived}, in order; {mentioned form: tied candidate ids}).

        derived is False for a word only mentioned for comparison (“cf. crgān”): see
        etymology_mentions. A word mentioned both ways counts as derived.
        """
        found, ambiguous = {}, {}
        for word, quoted, derived in mentions(text):
            chosen, tied = self.resolve(word, quoted, **context)
            if tied:
                ambiguous[word] = tied
            elif chosen is not None:
                found[chosen] = found.get(chosen, False) or derived
        return found, ambiguous


def _context(entry: Entry | None, index: LinkIndex) -> dict:
    if entry is None or entry.pk is None:
        return {}
    return {"citing": entry.pk, "period": index.period.get(entry.pk), "grammar": index.grammar.get(entry.pk, set())}


def suggest_links(text: str, exclude_id: int | None = None) -> list[Entry]:
    """Find entries mentioned in an etymology text (for the editor); each with .derived set."""
    known = known_spellings()
    text = classical_etymology(text, known, known)
    index = LinkIndex()
    entry = Entry.objects.filter(pk=exclude_id).first() if exclude_id else None
    found, ambiguous = index.links_for(text, **_context(entry, index))
    # For an ambiguous affix, offer every candidate: the editor picks.
    for tied in ambiguous.values():
        for t in tied:
            found.setdefault(t, True)
    entries = Entry.objects.in_bulk(list(found))
    result = []
    for pk, derived in found.items():
        if pk in entries:
            entries[pk].derived = derived
            result.append(entries[pk])
    return result


def relink_etymologies() -> tuple[int, dict[int, dict[str, list[int]]]]:
    """Recompute etymology links for every entry (used by the importer).

    Returns the number of links and, per entry, affix mentions that matched several affixes.
    """
    index = LinkIndex()
    Through = Entry.etymology_links.through
    Through.objects.all().delete()
    rows, ambiguous = [], {}
    for pk, text in Entry.objects.values_list("pk", "etymology"):
        context = {"citing": pk, "period": index.period.get(pk), "grammar": index.grammar.get(pk, set())}
        found, tied = index.links_for(text, **context)
        rows += [Through(from_entry_id=pk, to_entry_id=i, derived=d) for i, d in found.items()]
        if tied:
            ambiguous[pk] = tied
    Through.objects.bulk_create(rows, batch_size=1000)
    return len(rows), ambiguous


def refresh_all_search():
    texts = defaultdict(list)
    first_meaning: dict[int, str] = {}
    orders: dict[int, int] = {}
    rows = Gloss.objects.order_by("part_of_speech__order", "part_of_speech_id", "order", "id").values_list(
        "part_of_speech__entry_id", "text", "note", "parent_id", "first_period__order"
    )
    for entry_id, text, note, parent_id, order in rows:
        texts[entry_id].append(normalise(f"{without_marks(text)} {note}"))
        if parent_id is None and entry_id not in first_meaning:
            first_meaning[entry_id] = text
        orders[entry_id] = min(order, orders.get(entry_id, order))
    in_varieties = defaultdict(list)
    for entry_id, forms in VarietyForms.objects.values_list("entry_id", "forms"):
        in_varieties[entry_id] += forms
    entries = list(Entry.objects.only("id", "headword", "forms"))
    for e in entries:
        e.search_headword = headword_sort_key(e.headword)
        e.search_text = " | ".join([headword_search_text(e.headword, [*e.forms, *in_varieties[e.pk]])] + texts[e.pk])
        e.period_order = orders.get(e.pk)
        e.sort_meaning = meaning_sort_key(first_meaning.get(e.pk, ""))
    Entry.objects.bulk_update(
        entries, ["search_headword", "search_text", "period_order", "sort_meaning"], batch_size=1000
    )


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

def _varieties():
    return Prefetch("varieties", queryset=Variety.objects.defer("body"))


def _variety_refs(thing: Entry | Gloss) -> list[dict]:
    return [{"id": v.id, "slug": v.slug, "name": v.name} for v in thing.varieties.all()]


def entry_queryset():
    gloss_qs = Gloss.objects.select_related("first_period", "last_period").prefetch_related(
        "labels", "tags", _varieties(),
        Prefetch("examples", queryset=Example.objects.select_related("recording")),
        Prefetch("citations", queryset=Citation.objects.select_related("recording")),
        Prefetch("picture_links", queryset=GlossPicture.objects.select_related("picture")),
    )
    return Entry.objects.select_related("recording").prefetch_related(
        _varieties(),
        Prefetch("parts_of_speech", queryset=PartOfSpeech.objects.prefetch_related(
            Prefetch("glosses", queryset=gloss_qs)
        )),
        "etymology_links",
        "synonyms",
        "see_also_entries",
        "derivatives",
        Prefetch("borrowings", queryset=Borrowing.objects.select_related("language")),
        Prefetch("cognates", queryset=Cognate.objects.select_related("language")),
        Prefetch("variety_forms", queryset=VarietyForms.objects.select_related("variety").defer("variety__body")),
        Prefetch("see_also", queryset=SeeAlso.objects.select_related("article").defer("article__body", "article__search_text")),
    )


def homonym_numbers(headwords: set[str]) -> dict[int, int]:
    """Superscript numbers for words spelled the same (bergas¹, bergas²)."""
    numbers: dict[int, int] = {}
    groups = defaultdict(list)
    for pk, hw in Entry.objects.filter(headword__in=headwords).values_list("pk", "headword").order_by("id"):
        groups[hw].append(pk)
    for pks in groups.values():
        if len(pks) > 1:
            for i, pk in enumerate(pks, 1):
                numbers[pk] = i
    return numbers


def _gloss_tree(glosses):
    by_parent = defaultdict(list)
    for g in glosses:
        by_parent[g.parent_id].append(g)

    def build(parent_id):
        return [
            {
                "id": g.id,
                "emoji": g.emoji,
                "text": g.text,
                "note": g.note,
                "origin": g.origin,
                "first_period": g.first_period.slug,
                "last_period": g.last_period.slug if g.last_period else None,
                "labels": [{"name": lbl.name, "kind": lbl.kind} for lbl in g.labels.all()],
                "tags": [t.id for t in g.tags.all()],
                "varieties": _variety_refs(g),
                "date_added": g.date_added,
                "examples": [
                    {"id": ex.id, "text": ex.text, "translation": ex.translation, "note": ex.note,
                     "recording": recordings.serialize(ex.recording)}
                    for ex in g.examples.all()
                ],
                "citations": [
                    {"id": c.id, "text": c.text, "translation": c.translation, "date": c.date, "author": c.author,
                     "source": c.source, "locator": c.locator, "url": c.url, "note": c.note,
                     "recording": recordings.serialize(c.recording)}
                    for c in g.citations.all()
                ],
                "pictures": [picture_files.serialize_use(link) for link in g.picture_links.all()],
                "subsenses": build(g.id),
            }
            for g in by_parent[parent_id]
        ]

    return build(None)


def _period_span(entry: Entry):
    first = last = None
    still_used = False
    for pos in entry.parts_of_speech.all():
        for g in pos.glosses.all():
            if first is None or g.first_period.order < first.order:
                first = g.first_period
            if g.last_period is None:
                still_used = True
            elif last is None or g.last_period.order > last.order:
                last = g.last_period
    return first, (None if still_used else last)


def other_spellings(e: Entry) -> list[str]:
    """Everything the entry may be written as besides its headword, notation spelled out."""
    spellings = [s for form in [e.headword, *(e.forms or [])] for s in (form, *expand_form(form))]
    return [s for s in dict.fromkeys(spellings) if s != e.headword]


def link_summary(e: Entry, numbers: dict[int, int]):
    first_gloss = None
    for pos in e.parts_of_speech.all():
        for g in pos.glosses.all():
            first_gloss = g
            break
        if first_gloss:
            break
    return {
        "id": e.id,
        "headword": e.headword,
        "homonym": numbers.get(e.id),
        "gloss": f"{first_gloss.emoji} {first_gloss.text}".strip() if first_gloss else "",
    }


def _serialize_related(entry: Entry, pairs, groups: list[WordGroup], linked: dict, numbers: dict) -> list[dict]:
    """Synonyms or words under “See also”, linked as a pair or by a group, alphabetically; each shows
    the meaning it shares with this entry when there is one (otherwise its first meaning)."""
    from .synonyms import gloss_key

    own = {gloss_key(g.text) for p in entry.parts_of_speech.all() for g in p.glosses.all()}
    direct = {s.pk: s for s in pairs}
    # homonyms can be in the same group, but are shown as homonyms
    grouped = {e.pk: e for g in groups for e in g.entries.all() if e.headword != entry.headword}
    out = []
    for s in sorted({**grouped, **direct}.values(), key=lambda e: (e.headword, e.pk)):
        summary = {**link_summary(linked[s.id], numbers), "direct": s.id in direct}
        shared = next((g for p in linked[s.id].parts_of_speech.all() for g in p.glosses.all()
                       if gloss_key(g.text) in own), None)
        if shared:
            summary["gloss"] = f"{shared.emoji} {shared.text}".strip()
        out.append(summary)
    return out


def serialize_groups(groups, linked: dict, numbers: dict, *, without: int | None = None) -> list[dict]:
    """Groups with their words, alphabetically; ``without``: the entry they are shown for."""
    return [
        {"id": g.id, "meaning": g.meaning, "entries": [
            link_summary(linked[e.id], numbers)
            for e in sorted(g.entries.all(), key=lambda e: (e.headword, e.pk)) if e.pk != without
        ]}
        for g in groups
    ]


def _serialize_cognates(entry: Entry) -> list[dict]:
    """Cognates with their link and whether Wiktionary has the page: “custom” (own link),
    “found”, “missing” or “unchecked”."""
    cognates = list(entry.cognates.all())
    pages = {c.id: (None if safe_url(c.url) else wiktionary_page(c.language, c.form)) for c in cognates}
    urls = wiktionary.known(p[:2] for p in pages.values() if p)
    out = []
    for c in cognates:
        page, link = pages[c.id], cognate_link(c)
        if safe_url(c.url):
            status = "custom"
        elif not page or page[:2] not in urls:
            status = "unchecked"
        elif urls[page[:2]]:
            status, link = "found", urls[page[:2]]  # possibly capitalised: europa → Europa
        else:
            status = "missing"
        out.append({"id": c.id, "parent_id": c.parent_id, "language_id": c.language_id,
                    "language": c.language.name, "form": c.form, "gloss": c.gloss, "url": c.url,
                    "link": link, "page": status})
    return out


def _serialize_entry_roots(entry: Entry) -> list[dict]:
    from .roots import serialize_roots

    links = list(entry.root_links.select_related("root__language"))
    return serialize_roots([link.root for link in links])


def _serialize_inflection(p: PartOfSpeech, editor: bool) -> dict:
    table = paradigms.table_of(p)
    withheld = table.get("withheld", "")
    return {"inflection": None if withheld else table, "inflection_withheld": withheld if editor else "",
            "stems": table["stems"]}


def serialize_entry(entry: Entry, *, editor: bool = False, tables: bool = True) -> dict:
    """tables: with the inflection tables, which revisions do without (they follow from the rest)."""
    # Links to words only compared (“cf. crgān”) are not derivations either way.
    derived = dict(EtymologyLink.objects.filter(from_entry=entry).values_list("to_entry_id", "derived"))
    formed_from_this = set(EtymologyLink.objects.filter(to_entry=entry, derived=True).values_list("from_entry_id", flat=True))
    derivatives = [e for e in entry.derivatives.all() if e.id in formed_from_this]
    groups = list(entry.word_groups.prefetch_related("entries"))
    synonym_groups = [g for g in groups if g.relation == WordGroup.Relation.SYNONYM]
    see_also_groups = [g for g in groups if g.relation == WordGroup.Relation.SEE_ALSO]
    related = (list(entry.etymology_links.all()) + derivatives
               + list(entry.synonyms.all()) + list(entry.see_also_entries.all())
               + [e for g in groups for e in g.entries.all() if e.pk != entry.pk])
    homonyms = list(Entry.objects.filter(headword=entry.headword).exclude(pk=entry.pk))
    numbers = homonym_numbers({entry.headword} | {r.headword for r in related})
    related_ids = [e.id for e in related + homonyms]
    linked = {e.id: e for e in entry_queryset().filter(pk__in=related_ids)}
    first, last = _period_span(entry)
    data = {
        "id": entry.id,
        "kind": entry.kind,
        "headword": entry.headword,
        "recording": recordings.serialize(entry.recording),
        "forms": entry.forms,
        "variety_forms": [
            {"variety_id": v.variety_id, "variety": v.variety.name, "slug": v.variety.slug, "forms": v.forms}
            for v in entry.variety_forms.all()
        ],
        "varieties": _variety_refs(entry),
        "homonym": numbers.get(entry.id),
        "etymology": entry.etymology,
        "etymology_links": [
            {**link_summary(linked[e.id], numbers), "derived": derived.get(e.id, True), "forms": other_spellings(e)}
            for e in entry.etymology_links.all()
        ],
        "etymology_wiktionary": wiktionary.etymology_links(entry.etymology),
        "synonyms": _serialize_related(entry, entry.synonyms.all(), synonym_groups, linked, numbers),
        "synonym_groups": serialize_groups(synonym_groups, linked, numbers, without=entry.pk),
        "derivatives": [link_summary(linked[e.id], numbers) for e in derivatives],
        "homonyms": [link_summary(linked[e.id], numbers) for e in homonyms],
        "borrowings": [
            {"language_id": b.language_id, "language": b.language.name, "kind": b.kind}
            for b in entry.borrowings.all()
        ],
        "cognates": _serialize_cognates(entry),
        "see_also": [
            {"label": s.label, "url": s.url,
             "article": {"id": s.article.id, "section": s.article.section, "slug": s.article.slug, "title": s.article.title} if s.article else None}
            for s in entry.see_also.all()
        ],
        "see_also_entries": _serialize_related(entry, entry.see_also_entries.all(), see_also_groups, linked, numbers),
        "see_also_groups": serialize_groups(see_also_groups, linked, numbers, without=entry.pk),
        "roots": _serialize_entry_roots(entry),
        "notes": entry.notes,
        "linked_words": linked_words(entry.notes),
        "date_added": entry.date_added,
        "source": entry.source,
        "first_period": first.slug if first else None,
        "last_period": last.slug if last else None,
        "updated_at": entry.updated_at,
        "parts_of_speech": [
            {
                "id": p.id,
                "pos": p.pos,
                "gender": p.gender,
                "transitivity": p.transitivity,
                "stem": p.stem,
                "inflection_notes": p.inflection_notes if editor else "",
                "number": p.number,
                "irregular": p.irregular,
                "stative_past": p.stative_past,
                **(_serialize_inflection(p, editor) if tables else {}),
                "glosses": _gloss_tree(p.glosses.all()),
            }
            for p in entry.parts_of_speech.all()
        ],
        "needs_review": entry.needs_review if editor else False,
        "review_note": entry.review_note if editor else "",
    }
    return data


def serialize_row(entry: Entry, numbers: dict[int, int], tags: dict[int, Tag], variety_forms=()) -> dict:
    """Compact form for the spreadsheet-style list; variety_forms: in the variety it is shown in."""
    first, last = _period_span(entry)
    tag_ids: list[int] = []
    glosses = []
    poses = []
    for p in entry.parts_of_speech.all():
        poses.append({"pos": p.pos, "gender": p.gender, "transitivity": p.transitivity, "stem": p.stem})
        for g in p.glosses.all():
            for t in g.tags.all():
                if t.id not in tag_ids:
                    tag_ids.append(t.id)
            if g.parent_id is None:
                glosses.append({
                    "emoji": g.emoji,
                    "text": g.text,
                    "pos": p.pos,
                    "first_period": g.first_period.slug,
                    "last_period": g.last_period.slug if g.last_period else None,
                    "labels": [lbl.name for lbl in g.labels.all()],
                    "varieties": _variety_refs(g),
                })
    return {
        "id": entry.id,
        "kind": entry.kind,
        "headword": entry.headword,
        "forms": entry.forms,
        "variety_forms": list(variety_forms),
        "varieties": _variety_refs(entry),
        "homonym": numbers.get(entry.id),
        "parts_of_speech": poses,
        "glosses": glosses,
        "first_period": first.slug if first else None,
        "last_period": last.slug if last else None,
        "tags": tag_ids,
        "date_added": entry.date_added,
        "etymology": entry.etymology,
        "etymology_words": [w for e in entry.etymology_links.all() for w in (e.headword, *e.forms)],
        "needs_review": entry.needs_review,
    }


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------

def _clean(value: str | None) -> str:
    return (value or "").strip()


def save_see_also(entry, rows) -> None:
    """Replace an entry's see-also links; rows without an address or an article are left out
    (also those to an article deleted in the meantime)."""
    entry.see_also.all().delete()
    articles = set(Article.objects.filter(pk__in=[r.article_id for r in rows if r.article_id]).values_list("pk", flat=True))
    for order, row in enumerate(r for r in rows if r.article_id or r.url.strip()):
        if row.article_id:
            if row.article_id in articles:
                SeeAlso.objects.create(entry=entry, label=_clean(row.label), article_id=row.article_id, order=order)
            continue
        url = safe_url(row.url)
        if not url:
            raise ValidationFailed(f"The link “{row.label.strip() or row.url.strip()}” must start with https://.")
        SeeAlso.objects.create(entry=entry, label=_clean(row.label), url=url, order=order)


def save_word_groups(entry, wanted_groups: dict) -> None:
    """Put an entry in these groups and no others, with the words added to them. A new group needs
    another word. ``wanted_groups``: relation → rows; one that is left out stays as it is. A group
    listed under another relation than it has is converted, for all its words."""
    before = set(entry.word_groups.filter(relation__in=wanted_groups).values_list("pk", flat=True))
    rows = [(relation, row) for relation, listed in wanted_groups.items() for row in listed]
    known = {g.pk: g for g in WordGroup.objects.filter(pk__in=[r.id for _, r in rows if r.id])}
    kept, changed = set(), set()
    for relation, row in rows:
        meaning = _clean(row.meaning)
        added = set(Entry.objects.filter(pk__in=row.add_ids).exclude(pk=entry.pk).values_list("pk", flat=True))
        if row.id is None:
            if not added:
                continue
            group = WordGroup.objects.create(relation=relation, meaning=meaning)
        elif row.id in known:
            group = known[row.id]
        else:
            raise ValidationFailed(f"The group “{meaning}” no longer exists. Remove it here, then save again.")
        have = members([group.pk])
        wanted = have | added | {entry.pk}
        if wanted != have:
            if len(wanted) > MAX_GROUP:
                raise ValidationFailed(f"A group can have at most {MAX_GROUP} words.")
            group.entries.add(*(wanted - have))
            changed.add(group.pk)
        if (group.meaning, group.relation) != (meaning, relation):
            group.meaning, group.relation = meaning, relation
            group.save(update_fields=["meaning", "relation"])
            changed.add(group.pk)
        kept.add(group.pk)
    left = before - kept
    # groups are shared: the other words in them changed too
    touch(members(changed | left) - {entry.pk})
    entry.word_groups.remove(*left)
    delete_small_groups()


def save_variety_forms(entry, rows) -> None:
    """Replace what an entry is in the varieties. Rows without a form, or for a variety deleted in
    the meantime, are left out; two for one variety are joined."""
    known = set(Variety.objects.filter(pk__in=[r.variety_id for r in rows]).values_list("pk", flat=True))
    wanted = defaultdict(list)
    for row in rows:
        if row.variety_id in known:
            wanted[row.variety_id] += [f for f in (classical(_clean(f)) for f in row.forms) if f]
    entry.variety_forms.all().delete()
    VarietyForms.objects.bulk_create([
        VarietyForms(entry=entry, variety_id=pk, forms=list(dict.fromkeys(forms))).with_key()
        for pk, forms in wanted.items() if forms
    ])


def save_cognates(entry, rows, languages) -> None:
    """Replace an entry's cognates. Rows come in display order; a row's ``parent`` names the
    ``key`` of an earlier row (an unknown or later key puts it at the top level)."""
    entry.cognates.all().delete()
    made = {}
    for order, row in enumerate(rows):
        form = _clean(row.form)
        if not form:
            continue
        language = languages.get(row.language)
        if language is None:
            raise ValidationFailed(f"Give the language of the cognate “{form}”.")
        url = (row.url or "").strip()
        if url and not safe_url(url):
            raise ValidationFailed(f"The link of “{form}” must start with https:// (or http://).")
        made[row.key] = Cognate.objects.create(
            entry=entry, parent=made.get(row.parent) if row.parent else None, language=language,
            form=form, gloss=_clean(row.gloss or ""), url=url, order=order,
        )


def set_recording(thing: Entry | Example | Citation, data) -> None:
    """Give a word or sentence the recording in what is saved, or none; one an older client did not
    mention stays."""
    if "recording_id" not in data.model_fields_set or data.recording_id == thing.recording_id:
        return
    if data.recording_id is not None and not Recording.objects.filter(pk=data.recording_id).exists():
        what = thing.headword if isinstance(thing, Entry) else thing.text
        raise ValidationFailed(f"The recording of “{what}” is no longer there. Remove it or record it again.")
    thing.recording_id = data.recording_id


def save_citations(gloss, rows) -> None:
    """Replace a meaning's citations: those with a known id are updated. Empty rows are left out."""
    old = {c.id: c for c in gloss.citations.all()}
    kept = set()
    for order, row in enumerate(rows):
        fields = {
            "text": classical(row.text.strip()), "translation": row.translation.strip(), "date": _clean(row.date),
            "author": _clean(row.author), "source": _clean(row.source), "locator": _clean(row.locator),
            "url": row.url.strip(), "note": row.note.strip(),
        }
        if not any(fields.values()):
            continue
        if not fields["text"]:
            raise ValidationFailed(f"“{gloss.text}”: a citation needs the passage it quotes.")
        if not fields["source"]:
            raise ValidationFailed(f"“{gloss.text}”: a citation needs a source.")
        if fields["url"] and not safe_url(fields["url"]):
            raise ValidationFailed(f"The link of “{fields['source']}” must start with https:// (or http://).")
        citation = old.pop(row.id, None) or Citation(gloss=gloss)
        for name, value in fields.items():
            setattr(citation, name, value)
        citation.order = order
        set_recording(citation, row)
        citation.save()
        kept.add(citation.pk)
    gloss.citations.exclude(pk__in=kept).delete()


MAX_GLOSSES = 500  # meanings and sub-senses in one entry
MAX_NEW_LANGUAGES = 20  # languages one save may create (from borrowings and cognates)


def save_entry(data, *, user, entry: Entry | None = None, new_id: int | None = None) -> Entry:
    """Create or update an entry together with all of its nested objects.

    ``data`` is the validated EntryIn schema. Nested objects that carry an ``id``
    are updated in place, new ones are created and missing ones are deleted.
    """
    periods = {p.slug: p for p in Period.objects.all()}
    tag_map = {t.id: t for t in Tag.objects.all()}

    # Oderian is stored as typed, but with macrons for acutes (see spelling.py)
    headword = classical(_clean(data.headword))
    if not headword:
        raise ValidationFailed("The word itself (headword) can't be empty.")
    if not data.parts_of_speech:
        raise ValidationFailed("Add at least one part of speech.")
    if not any(p.glosses for p in data.parts_of_speech):
        raise ValidationFailed("Add at least one gloss; the word's chronology comes from its glosses.")

    def count(glosses):
        return sum(1 + count(g.subsenses) for g in glosses)

    if sum(count(p.glosses) for p in data.parts_of_speech) > MAX_GLOSSES:
        raise ValidationFailed(f"An entry can have at most {MAX_GLOSSES} meanings.")
    languages = LanguageIndex()
    named = {language_key(n) for n in [b.language for b in data.borrowings] + [c.language for c in data.cognates]}
    if len(named - set(languages.by_key)) > MAX_NEW_LANGUAGES:
        raise ValidationFailed(f"One save can add at most {MAX_NEW_LANGUAGES} new languages.")

    with transaction.atomic():
        created = entry is None
        if not created:
            # inside the (IMMEDIATE, so already exclusive) transaction: nobody can save in between
            current = Entry.objects.filter(pk=entry.pk).values_list("updated_at", flat=True).first()
            if current is None:
                raise EntryGone("This entry has been deleted in the meantime.")
            if data.base_updated_at and _ms(current) != _ms(data.base_updated_at):
                raise EditConflict(
                    "Someone else saved this entry after you opened it. Your changes have not been "
                    "saved yet: reload to see theirs, or save yours over them.")
        elif new_id is not None and Entry.objects.filter(pk=new_id).exists():
            raise EditConflict(f"#{new_id} has just been taken by another entry. Pick another number.")
        varieties = set(Variety.objects.values_list("pk", flat=True))
        entry = entry or Entry(pk=new_id, source=Entry.Source.MANUAL)
        old_recordings = set() if created else recordings.used_by(entry)
        entry.headword = headword
        set_recording(entry, data)
        entry.kind = data.kind
        entry.forms = [f for f in (classical(_clean(f)) for f in data.forms) if f and f != headword]
        entry.etymology = classical_etymology(
            data.etymology, known_spellings(pk__in=data.etymology_link_ids), known_spellings())
        entry.notes = classical_links(data.notes or "")
        entry.date_added = data.date_added
        entry.needs_review = data.needs_review
        entry.review_note = data.review_note or ""
        entry.updated_by = user
        # never quietly turn an update into an insert (or the other way round)
        entry.save(force_insert=created, force_update=not created)

        links = Entry.objects.filter(pk__in=data.etymology_link_ids).exclude(pk=entry.pk).values_list("pk", flat=True)
        compared = set(data.etymology_compare_ids)
        EtymologyLink.objects.filter(from_entry=entry).delete()
        EtymologyLink.objects.bulk_create([
            EtymologyLink(from_entry=entry, to_entry_id=pk, derived=pk not in compared)
            for pk in sorted(links, key=data.etymology_link_ids.index)
        ])
        for relation, ids in ((WordGroup.Relation.SYNONYM, data.synonym_ids),
                              (WordGroup.Relation.SEE_ALSO, data.see_also_entry_ids)):
            if ids is None:
                continue
            pairs = getattr(entry, PAIRS[relation])
            before = set(pairs.values_list("pk", flat=True))
            pairs.set(Entry.objects.filter(pk__in=ids).exclude(pk=entry.pk))
            changed = before ^ set(pairs.values_list("pk", flat=True))
            if changed:
                # these links are shared: the other entries changed too, so an editor who has one
                # of them open must not save an old list over this
                touch(changed)
        save_word_groups(entry, {relation: rows for relation, rows in (
            (WordGroup.Relation.SYNONYM, data.synonym_groups), (WordGroup.Relation.SEE_ALSO, data.see_also_groups),
        ) if rows is not None})
        drop_covered_pairs(entry.word_groups.values_list("pk", flat=True))

        entry.borrowings.all().delete()
        seen = set()
        for order, b in enumerate(data.borrowings):
            language = languages.get(b.language)
            if language is None or (language.pk, b.kind) in seen:
                continue
            seen.add((language.pk, b.kind))
            if language.ignored:  # chosen deliberately: it is a source after all
                language.ignored = False
                language.save(update_fields=["ignored"])
            # words come from an ancestor by inheritance, never by borrowing
            kind = Borrowing.Kind.INHERITED if language.ancestor else b.kind
            Borrowing.objects.create(entry=entry, language=language, kind=kind, order=order)

        if data.root_ids is not None:
            kept = {link.root_id: link for link in entry.root_links.all()}
            wanted = list(dict.fromkeys(data.root_ids))
            EntryRoot.objects.filter(entry=entry).exclude(root_id__in=wanted).delete()
            for order, root_id in enumerate(wanted):
                if root_id in kept:
                    EntryRoot.objects.filter(pk=kept[root_id].pk).update(order=order)
                elif Root.objects.filter(pk=root_id).exists():
                    EntryRoot.objects.create(entry=entry, root_id=root_id, order=order)

        save_cognates(entry, data.cognates, languages)
        if data.variety_forms is not None:
            save_variety_forms(entry, data.variety_forms)
        if data.variety_ids is not None:
            entry.varieties.set(varieties & set(data.variety_ids))
        if data.see_also is not None:
            save_see_also(entry, data.see_also)

        old_pos = {p.id: p for p in entry.parts_of_speech.all()}
        old_glosses = {g.id: g for g in Gloss.objects.filter(part_of_speech__entry=entry)}
        old_examples = {e.id: e for e in Example.objects.filter(gloss__part_of_speech__entry=entry)}
        kept_pos, kept_glosses, kept_examples = set(), set(), set()


        def save_gloss(gdata, pos, parent, order):
            text = _clean(gdata.text)
            if not text:
                raise ValidationFailed("A gloss can't be empty.")
            first = periods.get(gdata.first_period)
            if first is None:
                raise ValidationFailed(f"Unknown period “{gdata.first_period}”.")
            last = periods.get(gdata.last_period) if gdata.last_period else None
            if gdata.last_period and last is None:
                raise ValidationFailed(f"Unknown period “{gdata.last_period}”.")
            if last and last.order < first.order:
                raise ValidationFailed(f"“{text}”: the last period can't be before the first.")

            g = old_glosses.get(gdata.id) if gdata.id else None
            g = g or Gloss()
            g.part_of_speech = pos
            g.parent = parent
            g.order = order
            g.emoji = _clean(gdata.emoji)
            g.text = text
            g.note = gdata.note or ""
            g.origin = gdata.origin or ""
            g.first_period = first
            g.last_period = last
            g.date_added = gdata.date_added
            g.save()
            kept_glosses.add(g.id)

            labels = []
            for name in gdata.labels:
                name = _clean(name)
                if name:
                    labels.append(Label.objects.get_or_create(name=name)[0])
            g.labels.set(labels)
            g.tags.set([tag_map[t] for t in gdata.tags if t in tag_map])
            if gdata.variety_ids is not None:
                g.varieties.set(varieties & set(gdata.variety_ids))

            for i, exdata in enumerate(gdata.examples):
                if not _clean(exdata.text):
                    continue
                ex = (old_examples.get(exdata.id) if exdata.id else None) or Example()
                ex.gloss = g
                ex.order = i
                ex.text = classical(exdata.text.strip())
                ex.translation = exdata.translation or ""
                ex.note = exdata.note or ""
                set_recording(ex, exdata)
                ex.save()
                kept_examples.add(ex.id)

            if gdata.citations is not None:
                save_citations(g, gdata.citations)

            if gdata.pictures is not None:  # None: an older client, leave them as they are
                wanted = [p for p in gdata.pictures]
                known = set(Picture.objects.filter(pk__in=[p.id for p in wanted]).values_list("pk", flat=True))
                links = {link.picture_id: link for link in g.picture_links.all()} if g.pk else {}
                kept = set()
                for i, pdata in enumerate(wanted):
                    if pdata.id not in known or pdata.id in kept:
                        continue
                    kept.add(pdata.id)
                    link = links.get(pdata.id) or GlossPicture(gloss=g, picture_id=pdata.id)
                    link.order, link.translation = i, _clean(pdata.translation)
                    link.caption = caption(_clean(pdata.caption), link.translation)
                    link.save()
                GlossPicture.objects.filter(gloss=g).exclude(picture_id__in=kept).delete()

            for i, sub in enumerate(gdata.subsenses):
                save_gloss(sub, pos, g, i)

        for i, pdata in enumerate(data.parts_of_speech):
            p = (old_pos.get(pdata.id) if pdata.id else None) or PartOfSpeech()
            p.entry = entry
            p.order = i
            p.pos = pdata.pos or ""
            p.gender = pdata.gender or ""
            p.transitivity = pdata.transitivity or ""
            p.stem = pdata.stem or ""
            if pdata.number is not None:
                p.number = pdata.number
            if pdata.stative_past is not None:
                p.stative_past = pdata.stative_past
            if pdata.irregular is not None:
                p.irregular = pdata.irregular.stored() or None
            for field, choices in (("pos", PartOfSpeech.Pos), ("gender", PartOfSpeech.Gender), ("number", PartOfSpeech.Number),
                                   ("transitivity", PartOfSpeech.Transitivity), ("stem", PartOfSpeech.Stem)):
                value = getattr(p, field)
                if value and value not in choices.values:
                    raise ValidationFailed(f"“{value}” is not a valid {field}.")
            p.clean_grammar()
            p.save()
            kept_pos.add(p.id)
            for j, gdata in enumerate(pdata.glosses):
                save_gloss(gdata, p, None, j)

        Example.objects.filter(pk__in=set(old_examples) - kept_examples).delete()
        Gloss.objects.filter(pk__in=set(old_glosses) - kept_glosses).delete()
        PartOfSpeech.objects.filter(pk__in=set(old_pos) - kept_pos).delete()
        recordings.delete_unused(old_recordings)

        entry.refresh_search()
        fresh = entry_queryset().get(pk=entry.pk)
        Revision.objects.create(
            entry=fresh, headword=fresh.headword, user=user,
            action="created" if created else "updated",
            snapshot=_json_safe(serialize_entry(fresh, editor=True, tables=False)),
        )
    return fresh


def delete_entry(entry: Entry, *, user):
    with transaction.atomic():
        snapshot = _json_safe(serialize_entry(entry_queryset().get(pk=entry.pk), editor=True, tables=False))
        Revision.objects.create(entry=None, headword=entry.headword, user=user,
                                action="deleted", snapshot=snapshot)
        old_recordings = recordings.used_by(entry)
        touch(members(entry.word_groups.values_list("pk", flat=True)) - {entry.pk})
        entry.delete()
        delete_small_groups()
        recordings.delete_unused(old_recordings)


def _json_safe(value):
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value
