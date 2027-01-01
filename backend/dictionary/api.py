import datetime as dt
import re
from collections import Counter
from typing import Annotated, Literal

from django.db.models import (
    Case, Count, Exists, F, IntegerField, OuterRef, Q, Subquery, TextField, Value, When,
)
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import Coalesce, Concat, Left, Length, Lower, NullIf, StrIndex, Substr, TruncMonth
from django.db import IntegrityError, transaction
from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.http import FileResponse, Http404
from ninja import File, Query, Router, Schema
from ninja.files import UploadedFile
from ninja.errors import HttpError
from pydantic import Field

from accounts.models import display_name
from accounts.security import editor_auth
from accounts.security import is_editor as _is_editor
from library.files import file_response
from library.models import Author, Page, Work
from library.services import list_works
from wiki.models import Article, Section
from wiki.services import article_counts, delete_picture as delete_library_picture

from . import daily, form_index, paradigms
from . import pictures as picture_files
from . import recordings
from . import wiktionary
from .bulk import MAX_WORDS, match_words, parse_word_list, tag_words
from .homonyms import merge_entry, split_entry
from .roots import fill_status, root_clash, serialize_roots, starred, start_fill
from .borrowings import LanguageIndex, detect, language_key
from .cognates import wiktionary_name
from .inflection import DECLINED
from .models import Borrowing, Citation, Cognate, Entry, EntryRoot, EtymologyLink, Example, Gloss, Label, Language, PartOfSpeech, Period, Revision, Root, Tag, Variety, VarietyForms, WordGroup
from .schemas import (
    DetectedBorrowing, EntryIdCheck, EntryIn, HomeOut, RootIn, RootOut, EntryLink, EntryOut, EntryPage, EntryRow, InflectionPreviewIn, InflectionPreviewOut, LabelIn, LabelOut, LanguageIn,
    CommonsIn, LanguageMergeIn, LanguageOut, MetaOut, PictureDetailsIn, PictureOut, RecordingOut, RevisionOut, TagIn, TagOut, VarietyIn, VarietyOut, VarietyPage,
    WiktionaryPreview, WordDayIn, WordDaysOut, WordsFound,
)
from .services import (
    delete_entry, entry_queryset, homonym_numbers, link_summary, save_entry, serialize_entry,
    serialize_groups, serialize_row, suggest_links,
)
from .spelling import caption, classical, f_for_p, loose, loose_column, spellings
from .text import normalise
from .varieties import delete_variety, find_variety, save_variety, serialize_varieties, serialize_variety

router = Router(tags=["dictionary"])


def is_editor(request) -> bool:
    return _is_editor(request.user)


def choices(enum) -> list[dict]:
    return [{"value": c.value, "label": c.label} for c in enum]


# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------

@router.get("/health", include_in_schema=False)
def health(request):
    """Used by container healthchecks; also checks the database is reachable."""
    return {"ok": True, "periods": Period.objects.count()}


def _tags() -> list[Tag]:
    tags = list(Tag.objects.annotate(gloss_count=Count("glosses")))
    articles, culture = article_counts(Section.WIKI), article_counts(Section.CULTURE)
    for tag in tags:
        tag.article_count, tag.culture_count = articles.get(tag.id, 0), culture.get(tag.id, 0)
    return tags


@router.get("/meta", response=MetaOut)
def meta(request):
    return {
        "periods": list(Period.objects.all()),
        "tags": _tags(),
        "labels": list(Label.objects.all()),
        "label_kinds": choices(Label.Kind),
        "pos": [c for c in choices(PartOfSpeech.Pos) if c["value"]],
        "genders": choices(PartOfSpeech.Gender),
        "transitivities": choices(PartOfSpeech.Transitivity),
        "stems": choices(PartOfSpeech.Stem),
        "gendered_pos": sorted(PartOfSpeech.GENDERED),
        "stemmed_pos": sorted(PartOfSpeech.STEMMED),
        "inflected_pos": sorted([*DECLINED, *PartOfSpeech.VERBAL]),
        "verbal_pos": sorted(PartOfSpeech.VERBAL),
        "entry_count": Entry.objects.filter(kind=Entry.Kind.WORD).count(),
        "affix_count": Entry.objects.filter(kind=Entry.Kind.AFFIX).count(),
        "roots": serialize_roots(Root.objects.select_related("language").annotate(word_count=Count("entry_links"))),
        "languages": [
            _language_out(lang)
            for lang in Language.objects.annotate(entry_count=Count("borrowings__entry", distinct=True),
                                                  cognate_count=Count("cognates__entry", distinct=True))
        ],
        "varieties": serialize_varieties(),
    }


# ---------------------------------------------------------------------------
# Browsing & search
# ---------------------------------------------------------------------------

class EntryFilters(Schema):
    """List filters. Multi-value filters take comma-separated values (pos=noun,verb)."""

    q: str = ""
    # the site shows another spelling (p for f, u and i for w and j): also find words by that
    respelled: bool = False
    # which sheet: "word" (the lexicon), "affix" (derivations) or "all"
    kind: str = "word"
    # address of a variety to show the words in: a word with a form in it is shown, sorted and
    # filtered by that form, any other by its headword. Words of other varieties are left out.
    variety: str = ""
    # leave out standard words too, unless they have a form or a meaning in the variety
    variety_only: bool = False
    # word
    starts: str = ""
    ends: str = ""
    contains: str = ""
    # grammar
    pos: str = ""
    multi_pos: bool = False  # more than one part of speech, e.g. both noun and adjective
    gender: str = ""
    transitivity: str = ""
    stem: str = ""
    # meanings
    meaning: str = ""
    label: str = ""
    examples: bool = False
    citations: bool = False
    synonyms: bool = False  # linked to at least one synonym
    homonyms: bool = False  # spelled the same as another entry
    tag: str = ""
    # chronology
    origin: str = ""  # first attested in one of these periods
    period: str = ""  # in use during this period
    later: bool = False  # has meanings newer than the word itself
    obsolete: bool = False  # no meaning is still in use
    date_from: dt.date | None = None
    date_to: dt.date | None = None
    review: bool = False
    formed_with: int | None = Field(default=None, ge=1, le=2_000_000_000)  # words whose etymology links to this entry (e.g. an affix)
    language: str = ""  # borrowed or calqued from one of these language ids
    borrow_kind: str = ""  # with language/borrowed: only "borrowing" or only "calque"
    borrowed: bool = False  # any borrowing or calque
    etymology: str = ""  # etymology text contains
    # kind of origin, any of: inherited (from an ancestor: PIE), derived (from other Oderian
    # entries), borrowing, calque, other (an etymology without links) and none (no etymology)
    etym_type: str = ""
    cognate: str = ""  # has a cognate in one of these language ids
    root: str = ""  # comes from one of these root ids
    no_root: bool = False  # editors: inherited, but filed under no root yet
    # "" = relevance when searching, otherwise alphabetical by headword
    sort: str = ""
    offset: int = Field(default=0, ge=-1_000_000_000, le=1_000_000_000)  # clamped below
    limit: int = Field(default=100, ge=-1_000_000, le=1_000_000)  # clamped to 1–200


def _list(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def _first(model_qs, field):
    """Value of ``field`` on an entry's first part of speech / first meaning (for sorting)."""
    return NullIf(Subquery(model_qs.values(field)[:1]), Value(""), output_field=TextField())


DEFAULT_SORT = "headword"
ETYM_TYPES = ("inherited", "borrowing", "calque", "derived", "other", "none")  # also the “kind of origin” sort order

# sort key → (fields the direction applies to, tie-breakers that always ascend)
SORTS = {
    "id": (["id"], []),
    "headword": (["search_headword", "headword"], ["id"]),
    "length": (["sort_length"], ["search_headword", "id"]),
    "meanings": (["sort_meanings"], ["search_headword", "id"]),
    "origin_type": (["sort_origin", "sort_language"], ["search_headword", "id"]),
    "language": (["sort_language", "sort_borrow_kind"], ["search_headword", "id"]),
    "etymology": (["sort_etymology"], ["search_headword", "id"]),
    "derived": (["sort_derived"], ["search_headword", "id"]),
    "updated": (["updated_at"], ["id"]),
    "cognates": (["sort_cognates"], ["search_headword", "id"]),
    "date": (["date_added"], ["id"]),
    "period": (["period_order"], ["id"]),
    "pos": (["sort_pos"], ["search_headword", "id"]),
    "gender": (["sort_gender", "sort_transitivity"], ["search_headword", "id"]),
    "stem": (["sort_stem"], ["search_headword", "id"]),
    "meaning": (["sort_meaning_key"], ["search_headword", "id"]),
    "tags": (["sort_tags"], ["search_headword", "id"]),
}


def _has_borrowing(kind=None):
    rows = Borrowing.objects.filter(entry=OuterRef("pk"))
    return Exists(rows.filter(kind=kind) if kind else rows)


def _has_links():
    return Exists(EtymologyLink.objects.filter(from_entry=OuterRef("pk"), derived=True))


def _origin_q(kind: str) -> Q:
    """Entries with one kind of origin (see EntryFilters.etym_type)."""
    if kind in Borrowing.Kind.values:
        return Q(_has_borrowing(kind))
    if kind == "derived":
        return Q(_has_links())
    unexplained = ~Q(_has_links()) & ~Q(_has_borrowing())
    if kind == "other":
        return unexplained & ~Q(etymology="")
    if kind == "none":
        return unexplained & Q(etymology="")
    return Q()


def entries_with(*args, **lookups):
    """IDs of entries having at least one gloss matching the lookups (fast IN-subquery)."""
    return Gloss.objects.filter(*args, **lookups).values("part_of_speech__entry_id")


def _word_columns(f: EntryFilters) -> tuple[str, str]:
    """The columns with the word as the list shows it, and its sort key."""
    return ("shown_word", "shown_key") if f.variety else ("headword", "search_headword")


def _word_filter(field_value: str, lookup: str, f: EntryFilters) -> Q:
    """Accent-insensitive unless the user typed accents (so “-ā” differs from “-a”)."""
    word, key = _word_columns(f)
    # headword keys carry no affix hyphens (see headword_sort_key)
    typed = field_value.strip().strip("-")
    value = classical(typed)
    if normalise(value) != value.lower():
        value = value.lower()
        exact = Q(**{f"{word}__i{lookup}": value}) | Q(**{f"{word}__i{lookup}": f_for_p(value)})
        loose_name = "loose_headword"
    else:
        value = normalise(value)
        exact = Q(**{f"{key}__{lookup}": value}) | Q(**{f"{key}__{lookup}": f_for_p(value)})
        loose_name = "loose_search_headword"
    return exact | Q(**{f"{loose_name}__{lookup}": loose(value)}) if f.respelled else exact


def filtered_entries(request, f: EntryFilters):
    qs = Entry.objects.all()
    word, key = _word_columns(f)
    if f.variety:
        variety = find_variety(f.variety)
        rows = VarietyForms.objects.filter(entry=OuterRef("pk"), variety=variety)
        qs = qs.alias(
            shown_word=Coalesce(Subquery(rows.values(form=KeyTextTransform("0", "forms"))[:1]), "headword", output_field=TextField()),
            shown_key=Coalesce(Subquery(rows.values("search_form")[:1]), "search_headword", output_field=TextField()),
        )
        of_varieties = Entry.varieties.through.objects
        here = (Q(Exists(rows)) | Q(pk__in=of_varieties.filter(variety=variety).values("entry_id"))
                | Q(pk__in=entries_with(varieties=variety)))
        qs = qs.filter(here if f.variety_only else here | ~Q(pk__in=of_varieties.values("entry_id")))
    if f.respelled:
        qs = qs.alias(
            loose_headword=loose_column(word), loose_search_headword=loose_column(key),
            # the headword and other forms: search_text up to the first meaning
            loose_forms=loose_column(Substr("search_text", 1, StrIndex("search_text", Value(" | ")))),
        )
    if f.kind in Entry.Kind.values:
        qs = qs.filter(kind=f.kind)
    glosses = Gloss.objects.filter(part_of_speech__entry=OuterRef("pk"))
    poses = PartOfSpeech.objects.filter(entry=OuterRef("pk"))

    # -- word
    if f.starts:
        qs = qs.filter(_word_filter(f.starts, "startswith", f))
    if f.ends:
        qs = qs.filter(_word_filter(f.ends, "endswith", f))
    if f.contains:
        qs = qs.filter(_word_filter(f.contains, "contains", f))
    if f.homonyms:  # same spelling as another entry, as homonym_numbers counts them
        qs = qs.filter(Exists(Entry.objects.filter(headword=OuterRef("headword")).exclude(pk=OuterRef("pk"))))

    # -- grammar
    if f.pos:
        qs = qs.filter(Exists(poses.filter(pos__in=_list(f.pos))))
    if f.multi_pos:  # different ones: two noun sections (say, of different genders) don't count
        qs = qs.filter(pk__in=PartOfSpeech.objects.exclude(pos="").values("entry_id")
                       .annotate(kinds=Count("pos", distinct=True)).filter(kinds__gt=1).values("entry_id"))
    if f.gender or f.transitivity:
        # one column (bugatis): picking “feminine” and “transitive” shows either
        qs = qs.filter(Exists(poses.filter(
            Q(gender__in=_list(f.gender)) | Q(transitivity__in=_list(f.transitivity)))))
    if f.stem:
        qs = qs.filter(Exists(poses.filter(stem__in=_list(f.stem))))

    # -- meanings
    if f.meaning:
        qs = qs.filter(pk__in=entries_with(text__icontains=f.meaning.strip()))
    if f.label:
        label_ids = list(Label.objects.filter(name__in=_list(f.label)).values_list("id", flat=True))
        qs = qs.filter(pk__in=entries_with(labels__in=label_ids))
    if f.examples:
        qs = qs.filter(pk__in=Example.objects.values("gloss__part_of_speech__entry_id"))
    if f.citations:
        qs = qs.filter(pk__in=Citation.objects.values("gloss__part_of_speech__entry_id"))
    if f.synonyms:  # symmetrical, so every link has a row from each side; or in a group
        qs = qs.filter(Q(pk__in=Entry.synonyms.through.objects.values("from_entry_id"))
                       | Q(pk__in=WordGroup.entries.through.objects.filter(
                           wordgroup__relation=WordGroup.Relation.SYNONYM).values("entry_id")))
    if f.tag:
        ids = [int(t) for t in _list(f.tag) if t.isdigit()]
        qs = qs.filter(pk__in=entries_with(tags__in=ids))

    # -- chronology
    if f.origin:
        orders = list(Period.objects.filter(slug__in=_list(f.origin)).values_list("order", flat=True))
        qs = qs.filter(period_order__in=orders)
    if f.period:
        p = get_object_or_404(Period, slug=f.period)
        qs = qs.filter(pk__in=entries_with(
            Q(last_period__isnull=True) | Q(last_period__order__gte=p.order),
            first_period__order__lte=p.order))
    if f.later:
        qs = qs.filter(Exists(glosses.filter(first_period__order__gt=OuterRef("period_order"))))
    if f.obsolete:
        qs = qs.exclude(pk__in=entries_with(last_period__isnull=True))
    if f.date_from:
        qs = qs.filter(date_added__gte=f.date_from)
    if f.date_to:
        qs = qs.filter(date_added__lte=f.date_to)
    if f.formed_with:
        qs = qs.filter(pk__in=EtymologyLink.objects.filter(to_entry=f.formed_with, derived=True).values("from_entry"))
    origin_types = [t for t in _list(f.etym_type) if t in ETYM_TYPES]
    if origin_types:
        either = Q()
        for kind in origin_types:
            either |= _origin_q(kind)
        qs = qs.filter(either)
    if f.root:
        ids = [int(x) for x in _list(f.root) if x.isdigit()]
        qs = qs.filter(pk__in=EntryRoot.objects.filter(root__in=ids).values("entry_id"))
    if f.no_root and is_editor(request):
        qs = qs.filter(_has_borrowing(Borrowing.Kind.INHERITED)).exclude(pk__in=EntryRoot.objects.values("entry_id"))
    if f.cognate:
        ids = [int(x) for x in _list(f.cognate) if x.isdigit()]
        qs = qs.filter(pk__in=Cognate.objects.filter(language__in=ids).values("entry_id"))
    if f.etymology.strip():
        qs = qs.filter(etymology__icontains=f.etymology.strip())
    if f.language or f.borrowed:
        sources = Borrowing.objects.all()
        if f.language:
            sources = sources.filter(language__in=[int(x) for x in _list(f.language) if x.isdigit()])
        # “calques” + “from latin” means calques of latin
        kinds = [k for k in origin_types if k in Borrowing.Kind.values]
        if f.borrow_kind in Borrowing.Kind.values:
            kinds = [f.borrow_kind]
        if kinds and f.language:
            sources = sources.filter(kind__in=kinds)
        qs = qs.filter(pk__in=sources.values("entry_id"))
    if f.review and is_editor(request):
        qs = qs.filter(needs_review=True)

    needle = normalise(f.q)
    if needle:
        term = re.escape(needle)
        head = needle.strip("-") or needle  # “-tis” finds the suffix by its key “tis”
        found, is_word = Q(search_text__contains=needle), Q(**{key: head})
        starts, inside = Q(**{f"{key}__startswith": head}), Q(**{f"{key}__contains": head})
        if f.respelled:
            found |= Q(loose_forms__contains=loose(needle))
            is_word |= Q(loose_search_headword=loose(head))
            starts |= Q(loose_search_headword__startswith=loose(head))
            inside |= Q(loose_search_headword__contains=loose(head))
        # an inflected form, whole: wadanes finds wadar
        inflected = Q(pk__in=form_index.entries_with_form(f.q))
        qs = qs.filter(found | inflected).annotate(
            rank=Case(
                When(is_word, then=Value(0)),
                # a meaning that is exactly the search term: “sun” → sāwāl before sūnus
                When(search_text__regex=rf"(^|\| |, ){term}(,|;| \||$)", then=Value(1)),
                When(inflected, then=Value(2)),
                When(starts, then=Value(3)),
                # whole word inside a meaning: “dog” ranks qān above words glossed “dogma”
                When(search_text__regex=rf"(^|[^a-z]){term}($|[^a-z])", then=Value(4)),
                When(inside, then=Value(5)),
                default=Value(6),
                output_field=IntegerField(),
            )
        )
        if not f.sort:
            return qs.order_by("rank", Length(word), "id")

    return apply_sort(qs, f.sort or DEFAULT_SORT, word, key)


def apply_sort(qs, sort: str, word: str = "headword", word_key: str = "search_headword"):
    """word and word_key: the columns to sort words by (see _word_columns)."""
    key = sort.lstrip("-")
    descending = sort.startswith("-")
    if key not in SORTS:
        key, descending = DEFAULT_SORT, False
    first_pos = PartOfSpeech.objects.filter(entry=OuterRef("pk")).order_by("order", "id")
    if key == "pos":
        qs = qs.annotate(sort_pos=_first(first_pos, "pos"))
    elif key == "gender":
        qs = qs.annotate(sort_gender=_first(first_pos, "gender"),
                         sort_transitivity=_first(first_pos, "transitivity"))
    elif key == "stem":
        qs = qs.annotate(sort_stem=_first(first_pos, "stem"))
    elif key == "meaning":
        qs = qs.annotate(sort_meaning_key=NullIf(F("sort_meaning"), Value("")))
    elif key == "tags":
        qs = qs.annotate(sort_tags=Count("parts_of_speech__glosses__tags", distinct=True))
        descending = not descending  # most-tagged first reads more naturally
    elif key == "length":
        qs = qs.annotate(sort_length=Length(word_key))
    elif key == "meanings":
        qs = qs.annotate(sort_meanings=Coalesce(Subquery(
            Gloss.objects.filter(part_of_speech__entry=OuterRef("pk")).values("part_of_speech__entry")
            .annotate(n=Count("id")).values("n")[:1], output_field=IntegerField()), 0))
        descending = not descending  # most meanings first
    elif key == "derived":
        qs = qs.annotate(sort_derived=Coalesce(Subquery(
            EtymologyLink.objects.filter(to_entry=OuterRef("pk"), derived=True).values("to_entry")
            .annotate(n=Count("id")).values("n")[:1], output_field=IntegerField()), 0))
        descending = not descending  # most derivatives first
    elif key == "cognates":
        qs = qs.annotate(sort_cognates=Coalesce(Subquery(
            Cognate.objects.filter(entry=OuterRef("pk")).values("entry")
            .annotate(n=Count("id")).values("n")[:1], output_field=IntegerField()), 0))
        descending = not descending  # most cognates first
    elif key == "updated":
        descending = not descending  # most recently edited first
    elif key == "etymology":
        qs = qs.annotate(sort_etymology=NullIf(Lower("etymology"), Value(""), output_field=TextField()))
    if key in ("language", "origin_type"):
        first = Borrowing.objects.filter(entry=OuterRef("pk")).order_by("order", "id")
        qs = qs.annotate(
            sort_language=Lower(Subquery(first.values("language__name")[:1])),
            sort_borrow_kind=Subquery(first.values("kind")[:1]),
        )
    if key == "origin_type":
        qs = qs.annotate(sort_origin=Case(
            When(_has_borrowing(Borrowing.Kind.INHERITED), then=Value(0)),
            When(_has_borrowing(Borrowing.Kind.BORROWING), then=Value(1)),
            When(_has_borrowing(Borrowing.Kind.CALQUE), then=Value(2)),
            When(_has_links(), then=Value(3)),
            When(~Q(etymology=""), then=Value(4)),
            default=Value(5),
            output_field=IntegerField(),
        ))
    shown = {"headword": word, "search_headword": word_key}
    primary, tiebreak = ([shown.get(n, n) for n in names] for names in SORTS[key])
    # empty values (no gender, no date …) always go last
    ordering = [F(n).desc(nulls_last=True) if descending else F(n).asc(nulls_last=True) for n in primary]
    return qs.order_by(*ordering, *tiebreak)


@router.get("/entries", response=EntryPage)
def list_entries(request, f: Query[EntryFilters]):
    limit = max(1, min(f.limit, 200))
    offset = max(0, f.offset)
    qs = filtered_entries(request, f)
    count = qs.count()
    ids = list(qs.values_list("pk", flat=True)[offset: offset + limit])
    entries = {e.pk: e for e in entry_queryset().filter(pk__in=ids)}
    numbers = homonym_numbers({e.headword for e in entries.values()})
    tags = {t.pk: t for t in Tag.objects.all()}
    in_variety = dict(VarietyForms.objects.filter(variety__slug=f.variety, entry__in=ids).values_list("entry_id", "forms")
                      if f.variety else ())
    inflected = set(form_index.entries_with_form(f.q))
    editor = is_editor(request)
    items = []
    for pk in ids:
        row = serialize_row(entries[pk], numbers, tags, in_variety.get(pk, ()))
        if pk in inflected:
            row["inflected"] = [m for p in entries[pk].parts_of_speech.all()
                                for m in form_index.matches(p, paradigms.table_of(p), f.q)]
        if not editor:
            row["needs_review"] = False
        items.append(row)
    return {"count": count, "offset": offset, "items": items}


@router.get("/words/exact", response=list[EntryRow])
def exact_words(request, q: str = "", respelled: bool = False):
    """The words that are spelled just like this, or have a form that is: for a word met in a text.
    Unlike in a search, long vowels count (bags is not bāgs), but capitals do not."""
    def key(text: str) -> str:
        text = classical(text.strip()).lower()
        return loose(text) if respelled else text

    word, plain = key(q[:120]), loose(normalise(q[:120]))
    if not word or not plain:
        return []
    # first all that could be it, without accents and in any spelling
    could_be = Entry.objects.alias(
        loose_word=loose_column("search_headword"),
        # “, headword, other form ,”: search_text up to the first meaning, to find whole forms in. (Parts of
        # them would do too, but “a” is part of nearly every word, and what is found is looked at one by one.)
        loose_forms=Concat(Value(", "), loose_column(Substr(
            "search_text", 1, StrIndex(Concat("search_text", Value(" | ")), Value(" | ")))), Value(","), output_field=TextField()),
    ).filter(
        Q(loose_word=plain) | Q(loose_forms__contains=f", {plain},") | Q(loose_forms__contains=f", {plain} ")
        | Q(pk__in=form_index.entries_with_form(q[:120])),
        kind=Entry.Kind.WORD,
    )
    found = []
    for entry in entry_queryset().filter(pk__in=could_be.values("pk")).order_by("id"):
        in_varieties = [form for v in entry.variety_forms.all() for form in v.forms]
        if any(key(s) == word for s in spellings(entry.headword, [*entry.forms, *in_varieties])):
            found.append((entry, []))
            continue
        forms = [m for p in entry.parts_of_speech.all()
                 for m in form_index.exact_forms(paradigms.table_of(p), lambda form: key(form) == word)]
        if forms:
            found.append((entry, forms))
    found.sort(key=lambda pair: bool(pair[1]))  # the word itself before forms of others
    numbers = homonym_numbers({entry.headword for entry, _ in found})
    tags = {t.pk: t for t in Tag.objects.all()}
    editor = is_editor(request)
    return [{**row, "inflected": forms, "needs_review": editor and row["needs_review"]}
            for entry, forms in found for row in [serialize_row(entry, numbers, tags)]]


@router.get("/letters", response=dict[str, int])
def list_letters(request, f: Query[EntryFilters]):
    """{first letter: how many entries}, in order, under the same filters but ``starts``."""
    f.starts, f.sort = "", DEFAULT_SORT
    _, key = _word_columns(f)
    first = filtered_entries(request, f).values_list(Left(key, 1), flat=True)
    return Counter(letter for letter in first if letter.isalpha())


@router.get("/emoji-uses", response=list[str], auth=editor_auth)
def emoji_uses(request, q: str = "", typing: bool = False):
    """The emoji that meanings with one of these words have, the most fitting first. While they are
    being typed: with every one of them, the last of which may be only the beginning of a word."""
    words = list(dict.fromkeys(re.findall(r"[^\W\d_]+", q[:200].lower())))[:6]
    if not words:
        return []
    whole = [re.compile(rf"\b{word}(s|es)?\b") for word in words]
    begun = re.compile(rf"\b{words[-1]}") if typing and len(words[-1]) > 1 else None
    either = Q()
    for word in words:
        either |= Q(text__icontains=word)
    scores = Counter()
    for text, emoji in Gloss.objects.filter(either).exclude(emoji="").values_list("text", "emoji"):
        text = text.lower()
        found = [bool(p.search(text)) for p in whole]
        if typing and not all(found):
            if all(found[:-1]) and begun and begun.search(text):
                scores[emoji] += 1
        elif any(found):
            scores[emoji] += 100 * sum(found)  # whole words come before any number of beginnings
    return [emoji for emoji, _ in scores.most_common(16)]


@router.get("/entries/random", response=EntryLink)
def random_entry(request):
    entry = entry_queryset().filter(kind=Entry.Kind.WORD).order_by("?").first()
    if entry is None:
        raise HttpError(404, "The dictionary is empty.")
    return link_summary(entry, homonym_numbers({entry.headword}))


def next_free_id() -> int:
    last = Entry.objects.order_by("-pk").values_list("pk", flat=True).first()
    return (last or 0) + 1


@router.get("/entries/id-check", response=EntryIdCheck, auth=editor_auth)
def check_entry_id(request, id: int | None = None):
    """Whether a new entry can have this number (#id)."""
    if id is not None and not 1 <= id <= 2_000_000_000:
        return {"id": id, "available": False, "taken_by": None, "next_free": next_free_id()}
    taken = Entry.objects.filter(pk=id).values_list("headword", flat=True).first() if id else None
    return {"id": id, "available": bool(id and id >= 1 and taken is None), "taken_by": taken,
            "next_free": next_free_id()}


@router.get("/entries/{entry_id}", response=EntryOut)
def get_entry(request, entry_id: int):
    entry = get_object_or_404(entry_queryset(), pk=entry_id)
    return serialize_entry(entry, editor=is_editor(request))


def _spelled(q: str, limit: int, respelled: bool) -> list[int]:
    """IDs of the entries with a headword or other form (also of a variety) that starts with this,
    the best first: just this, then the same but for hyphens, then the rest, the shortest first.
    Hyphens that are typed count (“-is” finds only affixes); “is” finds “-is” too."""
    typed = normalise(q[:120])
    bare = typed.strip("- ")
    if not bare:
        return []
    # “, headword, other form, ”: search_text up to the first meaning, to find whole forms in
    forms = Concat(Value(", "), Substr(
        "search_text", 1, StrIndex(Concat("search_text", Value(" | ")), Value(" | ")) - 1), Value(", "), output_field=TextField())
    if respelled:
        forms, spelled_as = loose_column(forms), {loose}
    else:
        spelled_as = {str, f_for_p}

    def having(lookup: str, *patterns: str) -> Q:
        texts = {f", {spell(pattern)}" for pattern in patterns for spell in spelled_as}
        return Q(*((f"its_forms__{lookup}", text) for text in sorted(texts)), _connector=Q.OR)

    begun = [typed] if typed != bare else [bare, f"-{bare}"]
    rank = Case(
        When(headword=classical(q.strip()), then=Value(0)),  # long vowels too: -ā before -a
        When(having("startswith", f"{typed}, "), then=Value(1)),  # the headword comes first
        When(having("contains", f"{typed}, "), then=Value(2)),
        *([When(having("contains", f"-{bare}, ", f"{bare}-, ", f"-{bare}-, "), then=Value(3))] if typed == bare else []),
        When(having("startswith", *begun), then=Value(4)),
        default=Value(5), output_field=IntegerField(),
    )
    return list(Entry.objects.alias(its_forms=forms).filter(having("contains", *begun))
                .order_by(rank, Length("headword"), "id").values_list("pk", flat=True)[: max(1, min(limit, 50))])


@router.get("/lookup", response=list[EntryLink])
def lookup(request, q: str = "", limit: int = 15, respelled: bool = False):
    """Quick search by spelling, e.g. for picking etymology links."""
    ids = _spelled(q, limit, respelled)
    entries = entry_queryset().in_bulk(ids)
    numbers = homonym_numbers({e.headword for e in entries.values()})
    return [link_summary(entries[pk], numbers) for pk in ids if pk in entries]


@router.get("/stats")
def stats(request):
    """Counts for the overview page, including the history of coinage dates."""
    words = Entry.objects.filter(kind=Entry.Kind.WORD)
    first = words.values_list("period_order", flat=True)
    by_order = Counter(first)
    periods = list(Period.objects.all())
    months = (words.exclude(date_added=None).annotate(month=TruncMonth("date_added"))
              .values("month").annotate(n=Count("id")).order_by("month"))
    senses = (Gloss.objects.exclude(date_added=None).annotate(month=TruncMonth("date_added"))
              .values("month").annotate(n=Count("id")).order_by("month"))
    return {
        "entries": words.count(),
        "affixes": Entry.objects.filter(kind=Entry.Kind.AFFIX).count(),
        "glosses": Gloss.objects.count(),
        "examples": Gloss.objects.filter(examples__isnull=False).distinct().count(),
        "by_period": [{"slug": p.slug, "count": by_order.get(p.order, 0)} for p in periods],
        "by_pos": list(PartOfSpeech.objects.values("pos").annotate(n=Count("id")).order_by("-n")),
        "words_per_month": [{"month": m["month"].strftime("%Y-%m"), "count": m["n"]} for m in months],
        "senses_per_month": [{"month": m["month"].strftime("%Y-%m"), "count": m["n"]} for m in senses],
    }


# ---------------------------------------------------------------------------
# Editing (signed-in editors with a verified second factor only)
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# The homepage
# ---------------------------------------------------------------------------

HOME_WORDS, HOME_ARTICLES, HOME_WORKS = 7, 3, 3


@router.get("/home", response=HomeOut)
def home(request, night: dt.date | None = None):
    today = daily.tonight(night)
    word = daily.word_of_the_day(today)
    newest = (Entry.objects.filter(kind=Entry.Kind.WORD, period_order__isnull=False)
              .order_by(F("date_added").desc(nulls_last=True), "-pk").values_list("pk", flat=True)[:HOME_WORDS])
    recent = sorted(entry_queryset().filter(pk__in=list(newest)), key=lambda e: (e.date_added or dt.date.min, e.pk), reverse=True)
    numbers = homonym_numbers({e.headword for e in recent})
    works = sorted(list_works(), key=lambda w: w["updated_at"], reverse=True)

    def newest_articles(section):
        articles = Article.objects.filter(section=section).order_by("-created_at", "-id")
        return list(articles.values("slug", "title", "excerpt")[:HOME_ARTICLES])

    return {
        "word": serialize_entry(word) if word else None,
        "sentence": daily.sentence_of_the_day(today),
        "recent": [{**serialize_row(e, numbers, {}), "needs_review": False} for e in recent],
        "articles": newest_articles(Section.WIKI),
        "culture": newest_articles(Section.CULTURE),
        "works": works[:HOME_WORKS],
    }


@router.get("/word-of-the-day", response=WordDaysOut, auth=editor_auth)
def word_days(request, night: dt.date | None = None):
    """The words of the days: today's, those queued, and the last ones."""
    return daily.serialize_days(daily.tonight(night))


@router.put("/word-of-the-day/{day}", response=WordDaysOut, auth=editor_auth)
def queue_word_day(request, day: dt.date, data: WordDayIn, night: dt.date | None = None):
    today = daily.tonight(night)
    daily.queue_word(day, data.entry_id, today=today, user=request.auth)
    return daily.serialize_days(today)


@router.delete("/word-of-the-day/{day}", response=WordDaysOut, auth=editor_auth)
def unqueue_word_day(request, day: dt.date, night: dt.date | None = None):
    today = daily.tonight(night)
    daily.unqueue_word(day, today=today)
    return daily.serialize_days(today)


@router.post("/entries", response={201: EntryOut}, auth=editor_auth)
def create_entry(request, data: EntryIn):
    if data.id is not None:
        taken = Entry.objects.filter(pk=data.id).values_list("headword", flat=True).first()
        if taken is not None:
            raise HttpError(409, f"#{data.id} is already taken by “{taken}”. Pick another number or leave it empty.")
    try:
        entry = save_entry(data, user=request.auth, new_id=data.id)
    except IntegrityError as exc:  # another entry took the number at the same moment
        raise HttpError(409, f"#{data.id} has just been taken. Pick another number.") from exc
    wiktionary.check_later(wiktionary.entry_pages(entry))
    return 201, serialize_entry(entry, editor=True)


@router.put("/entries/{entry_id}", response=EntryOut, auth=editor_auth)
def update_entry(request, entry_id: int, data: EntryIn):
    entry = get_object_or_404(Entry, pk=entry_id)
    entry = save_entry(data, user=request.auth, entry=entry)
    wiktionary.check_later(wiktionary.entry_pages(entry))
    return serialize_entry(entry, editor=True)


@router.delete("/entries/{entry_id}", response={204: None}, auth=editor_auth)
def remove_entry(request, entry_id: int):
    delete_entry(get_object_or_404(Entry, pk=entry_id), user=request.auth)
    return 204, None


class SplitIn(Schema):
    pos_id: int = Field(ge=1, le=2_000_000_000)
    # the new entry's origin: the same as the entry's, or formed from the entry
    etymology: Literal["copy", "derived"] = "copy"


@router.post("/entries/{entry_id}/split", response={201: EntryOut}, auth=editor_auth)
def split_off(request, entry_id: int, data: SplitIn):
    """Make one of the entry's parts of speech an entry of its own → the new entry."""
    return 201, serialize_entry(split_entry(entry_id, data.pos_id, etymology=data.etymology, user=request.auth), editor=True)


class EntryMergeIn(Schema):
    into: int = Field(ge=1, le=2_000_000_000)


@router.post("/entries/{entry_id}/merge", response=EntryOut, auth=editor_auth)
def merge_into_homonym(request, entry_id: int, data: EntryMergeIn):
    """Merge the entry into a homonym as further parts of speech → the homonym."""
    entry = merge_entry(entry_id, data.into, user=request.auth)
    wiktionary.check_later(wiktionary.entry_pages(entry))
    return serialize_entry(entry, editor=True)


@router.get("/entries/{entry_id}/revisions", response=list[RevisionOut], auth=editor_auth)
def revisions(request, entry_id: int):
    return [
        {"id": r.id, "action": r.action, "user": display_name(r.user),
         "created_at": r.created_at}
        for r in Revision.objects.filter(entry_id=entry_id).select_related("user")[:50]
    ]


@router.post("/inflection/preview", response=InflectionPreviewOut, auth=editor_auth)
def preview_inflection(request, data: InflectionPreviewIn):
    """The tables a word would have, while it is being edited."""
    return paradigms.preview(
        kind=data.kind, headword=classical(data.headword).strip(), pos=data.pos, gender=data.gender, stem=data.stem,
        number=data.number, transitivity=data.transitivity, stative_past=data.stative_past,
        derived_from=data.derived_from, irregular=data.irregular.stored() if data.irregular else None)


class SuggestIn(Schema):
    text: str = Field(max_length=5000)
    exclude_id: int | None = Field(default=None, ge=1, le=2_000_000_000)


@router.post("/etymology/suggest", response=list[EntryLink], auth=editor_auth)
def suggest(request, data: SuggestIn):
    found = suggest_links(data.text, data.exclude_id)
    entries = {e.pk: e for e in entry_queryset().filter(pk__in=[e.pk for e in found])}
    numbers = homonym_numbers({e.headword for e in found})
    return [{**link_summary(entries[e.pk], numbers), "derived": e.derived} for e in found]


@router.post("/tags", response={201: TagOut}, auth=editor_auth)
def create_tag(request, data: TagIn):
    name = data.name.strip().lower()
    if Tag.objects.filter(name=name).exists():
        raise HttpError(400, f"There is already a tag called “{name}”.")
    tag = Tag.objects.create(name=name, emoji=data.emoji.strip())
    return 201, {"id": tag.id, "name": tag.name, "emoji": tag.emoji, "gloss_count": 0}


@router.put("/tags/{tag_id}", response=TagOut, auth=editor_auth)
def update_tag(request, tag_id: int, data: TagIn):
    tag = get_object_or_404(Tag, pk=tag_id)
    name = data.name.strip().lower()
    if Tag.objects.filter(name=name).exclude(pk=tag.pk).exists():
        raise HttpError(400, f"There is already a tag called “{name}”.")
    tag.name, tag.emoji = name, data.emoji.strip()
    tag.save()
    return {"id": tag.id, "name": tag.name, "emoji": tag.emoji, "gloss_count": tag.glosses.count(),
            "article_count": tag.articles.filter(section=Section.WIKI).count(),
            "culture_count": tag.articles.filter(section=Section.CULTURE).count()}


class TagWordsIn(Schema):
    text: str = Field(max_length=200_000)  # the pasted list: one word per line
    apply: bool = False  # False: only preview
    skip: list[int] = Field(default=[], max_length=20_000)  # meanings unticked in the preview


@router.post("/tags/{tag_id}/words", auth=editor_auth)
def tag_many_words(request, tag_id: int, data: TagWordsIn):
    tag = get_object_or_404(Tag, pk=tag_id)
    words = parse_word_list(data.text)
    if not words:
        raise HttpError(400, "Paste some words first, one per line.")
    if len(words) > MAX_WORDS or max(map(len, words)) > 120:
        raise HttpError(400, f"At most {MAX_WORDS} words at a time, each up to 120 characters.")
    return tag_words(tag, words, apply=data.apply, user=request.auth, skip=data.skip)


@router.delete("/tags/{tag_id}", response={204: None}, auth=editor_auth)
def delete_tag(request, tag_id: int):
    get_object_or_404(Tag, pk=tag_id).delete()
    return 204, None


@router.put("/labels/{label_id}", response=LabelOut, auth=editor_auth)
def update_label(request, label_id: int, data: LabelIn):
    label = get_object_or_404(Label, pk=label_id)
    if data.kind not in Label.Kind.values:
        raise HttpError(400, "Unknown label kind.")
    label.kind = data.kind
    label.save()
    return label





# ---------------------------------------------------------------------------
# Borrowings: source languages
# ---------------------------------------------------------------------------

class EtymologyText(Schema):
    text: str = Field(max_length=5000)


@router.post("/etymology/languages", response=list[DetectedBorrowing], auth=editor_auth)
def detect_languages(request, data: EtymologyText):
    """Languages an etymology names as its source (“romani ćhaj”, “calque latin …”)."""
    index = LanguageIndex()
    return [
        {"language_id": lang.id if lang else None, "language": lang.name if lang else key, "kind": kind}
        for lang, key, kind in index.detect(data.text)
    ]


class WiktionaryPreviewIn(Schema):
    text: str = Field(default="", max_length=5000)
    check: bool = True


class SynonymSuggestIn(Schema):
    texts: list[Annotated[str, Field(max_length=1000)]] = Field(default=[], max_length=200)  # the glosses
    kind: str = Field(default="word", max_length=20)
    headword: str = Field(default="", max_length=120)
    exclude_id: int | None = Field(default=None, ge=1, le=2_000_000_000)


def _words_found(entries: list[Entry], groups: list[WordGroup]) -> dict:
    """Words and groups that can be added to an entry, as WordsFound."""
    ids = {e.pk for e in entries} | {e.pk for g in groups for e in g.entries.all()}
    full = {e.pk: e for e in entry_queryset().filter(pk__in=ids)}
    numbers = homonym_numbers({e.headword for e in full.values()})
    return {"entries": [link_summary(full[e.pk], numbers) for e in entries],
            "groups": serialize_groups(groups, full, numbers)}


@router.get("/synonyms/lookup", response=WordsFound, auth=editor_auth)
def lookup_synonyms(request, q: str = "", limit: int = 12, respelled: bool = False,
                    relation: WordGroup.Relation = WordGroup.Relation.SYNONYM):
    """Words by their spelling, then by their meaning (each with the meaning that fits), and the
    groups of this relation (synonyms, or “See also”) for this meaning or with a word spelled so."""
    from .synonyms import groups_for, with_meaning

    limit = max(1, min(limit, 50))
    text = q[:120].strip()
    ids = _spelled(text, limit, respelled)
    meaning = "" if text.startswith("-") or text.endswith("-") else text  # “-is” is an affix, not “is”
    glosses = dict(with_meaning(meaning, exclude=ids, limit=limit))
    entries = Entry.objects.in_bulk([*ids, *glosses])
    found = _words_found([entries[pk] for pk in [*ids, *glosses] if pk in entries], groups_for(ids, meaning, relation=relation))
    for link in found["entries"]:
        link["gloss"] = glosses.get(link["id"], link["gloss"])
    return found


@router.post("/synonyms/suggest", response=WordsFound, auth=editor_auth)
def suggest_synonyms(request, data: SynonymSuggestIn):
    """Entries with a gloss that reads the same as one of these, and synonym groups with that
    meaning (for the editor)."""
    from .synonyms import groups_meaning, suggest

    found = suggest(data.texts[:200], kind=data.kind, headword=classical(data.headword.strip()), exclude_id=data.exclude_id)
    return _words_found(found, groups_meaning(data.texts, kind=data.kind))


@router.post("/etymology/wiktionary", response=list[WiktionaryPreview], auth=editor_auth)
def wiktionary_preview(request, data: WiktionaryPreviewIn):
    """Words in an etymology that link to Wiktionary, and whether each page exists; unchecked
    pages are queued for the background check."""
    return wiktionary.preview(data.text[:5000], check_now=data.check)


def _check_language_later(lang: Language) -> None:
    """A language's Wiktionary name or marks changed: its words' pages may be new ones."""
    finder = wiktionary.Finder()
    pages = []
    for text in Entry.objects.exclude(etymology="").values_list("etymology", flat=True):
        pages += [m.page for m in finder.find(text) if m.language.pk == lang.pk]
    for c in Cognate.objects.filter(language=lang).select_related("language"):
        page = wiktionary.wiktionary_page(c.language, c.form)
        if page and not c.url:
            pages.append(page[:2])
    wiktionary.check_later(pages, limit=wiktionary.MAX_QUEUED)  # a whole language, paced in the background


def _language_out(lang: Language) -> dict:
    counts = {
        "entry_count": getattr(lang, "entry_count", None),
        "cognate_count": getattr(lang, "cognate_count", None),
    }
    if counts["entry_count"] is None:
        counts["entry_count"] = lang.borrowings.values("entry").distinct().count()
    if counts["cognate_count"] is None:
        counts["cognate_count"] = lang.cognates.values("entry").distinct().count()
    return {"id": lang.id, "name": lang.name, "aliases": lang.aliases, "ignored": lang.ignored, **counts,
            "wiktionary_name": lang.wiktionary_name, "link_name": wiktionary_name(lang),
            "strip_marks": lang.strip_marks, "ancestor": lang.ancestor}


def _link_names(lang: Language, keys: set[str]) -> int:
    """Link the words whose etymology names the language by one of these names (language keys)
    as borrowed or calqued from it. → how many words were newly linked."""
    linked = 0
    for entry_id, text in Entry.objects.exclude(etymology="").values_list("pk", "etymology"):
        for order, (key, kind) in enumerate(detect(text, keys)):
            if lang.ancestor:
                kind = Borrowing.Kind.INHERITED
            _, made = Borrowing.objects.get_or_create(entry_id=entry_id, language=lang, kind=kind,
                                                      defaults={"order": order})
            linked += made
    return linked


def _clean_language_name(name: str) -> str:
    return re.sub(r"\s+", " ", name or "").strip().rstrip(".").strip()


@router.put("/languages/{language_id}", response=LanguageOut, auth=editor_auth)
def rename_language(request, language_id: int, data: LanguageIn):
    """Rename, and set the other names it is known by. The old name is kept as another name so
    imports still recognise it; a name added links the words whose etymology uses it."""
    lang = get_object_or_404(Language, pk=language_id)
    name = data.name.strip()
    index = LanguageIndex()
    clash = index.get(name, create=False)
    if clash and clash.pk != lang.pk:
        raise HttpError(400, f"“{clash.name}” already exists: merge into it instead.")
    before = {language_key(n) for n in [lang.name, *lang.aliases]}
    if data.aliases is not None:
        aliases = {}
        for alias in map(_clean_language_name, data.aliases):
            key = language_key(alias)
            if not key or key == language_key(name):
                continue
            other = index.by_key.get(key)
            if other and other.pk != lang.pk:
                raise HttpError(400, f"“{alias}” is already a language (“{other.name}”): merge it into this one instead.")
            aliases.setdefault(key, alias)
        lang.aliases = sorted(aliases.values())
    if language_key(name) != language_key(lang.name):
        lang.aliases = sorted({*lang.aliases, lang.name})
    lang.aliases = [a for a in lang.aliases if language_key(a) != language_key(name)]
    lang.name = name
    if data.wiktionary_name is not None:
        lang.wiktionary_name = data.wiktionary_name.strip()
    if data.strip_marks is not None:
        lang.strip_marks = data.strip_marks
    became_ancestor = data.ancestor is True and not lang.ancestor
    if data.ancestor is not None:
        lang.ancestor = data.ancestor
        if lang.ancestor:
            lang.ignored = False
    with transaction.atomic():
        lang.save()
        if became_ancestor:  # its words were inherited all along
            lang.borrowings.update(kind=Borrowing.Kind.INHERITED)
        elif data.ancestor is False:
            lang.borrowings.filter(kind=Borrowing.Kind.INHERITED).update(kind=Borrowing.Kind.BORROWING)
        added = {language_key(n) for n in [lang.name, *lang.aliases]} - before
        linked = _link_names(lang, added) if added and not lang.ignored else 0
    _check_language_later(lang)
    return {**_language_out(lang), "linked": linked}


@router.post("/languages/{language_id}/merge", response=LanguageOut, auth=editor_auth)
def merge_language(request, language_id: int, data: LanguageMergeIn):
    """Merge this language into another (agk → Ancient Greek): its words move over and its
    names become aliases of the other, so future imports file them there too."""
    lang = get_object_or_404(Language, pk=language_id)
    into = get_object_or_404(Language, pk=data.into)
    if into.pk == lang.pk:
        raise HttpError(400, "Choose a different language to merge into.")
    with transaction.atomic():
        for b in lang.borrowings.all():
            if not Borrowing.objects.filter(entry=b.entry_id, language=into, kind=b.kind).exists():
                b.language = into
                b.save(update_fields=["language"])
        lang.cognates.update(language=into)
        into.aliases = sorted({*into.aliases, lang.name, *lang.aliases} - {into.name})
        into.ignored = into.ignored and lang.ignored
        into.wiktionary_name = into.wiktionary_name or lang.wiktionary_name
        into.strip_marks = into.strip_marks or lang.strip_marks
        into.save()
        lang.delete()
    _check_language_later(into)
    return _language_out(into)


@router.post("/languages/{language_id}/ignore", response=LanguageOut, auth=editor_auth)
def ignore_language(request, language_id: int):
    """Not a source of borrowings: unlink its words; imports and detection skip it from now on."""
    lang = get_object_or_404(Language, pk=language_id)
    lang.borrowings.all().delete()
    lang.ignored = True
    lang.save(update_fields=["ignored"])
    return _language_out(lang)


@router.post("/languages/{language_id}/restore", response=LanguageOut, auth=editor_auth)
def restore_language(request, language_id: int):
    """Recognise an ignored language again and relink the words whose etymology names it."""
    lang = get_object_or_404(Language, pk=language_id)
    lang.ignored = False
    lang.save(update_fields=["ignored"])
    index = LanguageIndex()
    keys = {language_key(n) for n in [lang.name, *lang.aliases]}
    for entry in Entry.objects.exclude(etymology=""):
        for order, (found, key, kind) in enumerate(index.detect(entry.etymology)):
            if key in keys:
                Borrowing.objects.get_or_create(entry=entry, language=lang, kind=kind, defaults={"order": order})
    return _language_out(lang)


# ---------------------------------------------------------------------------
# Roots (PIE *h₂wes-) of inherited words
# ---------------------------------------------------------------------------

def _root_out(root: Root) -> dict:
    return serialize_roots([root])[0]


def _ancestor(language_id: int | None) -> Language:
    qs = Language.objects.filter(ancestor=True)
    lang = qs.filter(pk=language_id).first() if language_id else qs.order_by("id").first()
    if lang is None:
        raise HttpError(400, "Mark a language as an ancestor on the Languages page first.")
    return lang


@router.get("/roots", response=list[RootOut])
def list_roots(request):
    return serialize_roots(Root.objects.select_related("language").annotate(word_count=Count("entry_links")))


@router.post("/roots", response={201: RootOut}, auth=editor_auth)
def create_root(request, data: RootIn):
    language = _ancestor(data.language_id)
    if problem := root_clash(language, data.form, data.meaning):
        raise HttpError(400, problem)
    root = Root.objects.create(language=language, form=starred(data.form), meaning=data.meaning.strip())
    return 201, _root_out(root)


@router.put("/roots/{root_id}", response=RootOut, auth=editor_auth)
def update_root(request, root_id: int, data: RootIn):
    root = get_object_or_404(Root, pk=root_id)
    if problem := root_clash(root.language, data.form, data.meaning, exclude=root):
        raise HttpError(400, problem + " To make them one root, merge them instead.")
    root.form, root.meaning = starred(data.form), data.meaning.strip()
    root.save()
    return _root_out(root)


class RootMergeIn(Schema):
    into: int = Field(ge=1, le=2_000_000_000)


@router.post("/roots/{root_id}/merge", response=RootOut, auth=editor_auth)
def merge_root(request, root_id: int, data: RootMergeIn):
    """Merge a root into another (two spellings of one root): its words move over."""
    root = get_object_or_404(Root, pk=root_id)
    into = get_object_or_404(Root, pk=data.into)
    if into.pk == root.pk:
        raise HttpError(400, "Choose a different root to merge into.")
    with transaction.atomic():
        already = set(into.entry_links.values_list("entry_id", flat=True))
        root.entry_links.exclude(entry_id__in=already).update(root=into)
        into.meaning = into.meaning or root.meaning
        into.save(update_fields=["meaning"])
        root.delete()
    return _root_out(into)


@router.delete("/roots/{root_id}", response={204: None}, auth=editor_auth)
def delete_root(request, root_id: int):
    get_object_or_404(Root, pk=root_id).delete()
    return 204, None


class RootWordsIn(Schema):
    text: str = Field(max_length=200_000)  # one word per line
    apply: bool = False  # False: only preview
    skip: list[int] = Field(default=[], max_length=20_000)  # entry ids unticked in the preview


@router.post("/roots/{root_id}/words", auth=editor_auth)
def root_many_words(request, root_id: int, data: RootWordsIn):
    """File many words under a root at once (pasted list; preview first, as for topics)."""
    root = get_object_or_404(Root, pk=root_id)
    words = parse_word_list(data.text)
    if not words:
        raise HttpError(400, "Paste some words first, one per line.")
    if len(words) > MAX_WORDS or max(map(len, words)) > 120:
        raise HttpError(400, f"At most {MAX_WORDS} words at a time, each up to 120 characters.")
    match = match_words(words)
    already = set(root.entry_links.values_list("entry_id", flat=True))
    rows = [
        {"id": e.pk, "headword": e.headword, "gloss": (e.sort_meaning or "")[:80],
         "homonym": len(match["found"][w]) > 1, "already": e.pk in already}
        for w, ids in match["found"].items() for e in Entry.objects.filter(pk__in=ids).order_by("id")
    ]
    rows = list({r["id"]: r for r in rows}.values())
    todo = [r["id"] for r in rows if not r["already"] and r["id"] not in set(data.skip)]
    if data.apply and todo:
        with transaction.atomic():
            for entry_id in todo:
                order = EntryRoot.objects.filter(entry_id=entry_id).count()
                EntryRoot.objects.get_or_create(entry_id=entry_id, root=root, defaults={"order": order})
            Entry.objects.filter(pk__in=todo).update(updated_at=timezone.now())
    return {"root": root.form, "applied": data.apply, "words": len(words), "entries": rows,
            "to_add": len(todo), "missing": match["missing"], "ambiguous": match["ambiguous"],
            "unaccented": match["unaccented"]}


@router.get("/root-lookup", auth=editor_auth)
def roots_fill_status(request):
    from .roots import inherited_without_root

    return {**fill_status(), "without_root": inherited_without_root().count()}


@router.post("/root-lookup", auth=editor_auth)
def roots_fill(request):
    """Look up the roots of inherited words without one on Wiktionary, in the background."""
    if not settings.GARINA_WIKTIONARY_ONLINE:
        raise HttpError(400, "Requests to Wiktionary are turned off on this server.")
    if not start_fill():
        raise HttpError(409, "Already looking: wait for it to finish.")
    return fill_status()


# ---------------------------------------------------------------------------
# Varieties (dialects) of Oderian, each with a page about it
# ---------------------------------------------------------------------------

@router.get("/varieties", response=list[VarietyOut])
def list_varieties(request):
    return serialize_varieties()


@router.post("/varieties", response={201: VarietyPage}, auth=editor_auth)
def create_variety(request, data: VarietyIn):
    return 201, serialize_variety(save_variety(data, user=request.auth))


@router.get("/varieties/{slug}", response=VarietyPage)
def get_variety(request, slug: str):
    return serialize_variety(find_variety(slug))


@router.put("/varieties/{slug}", response=VarietyPage, auth=editor_auth)
def update_variety(request, slug: str, data: VarietyIn):
    return serialize_variety(save_variety(data, user=request.auth, variety=find_variety(slug)))


@router.delete("/varieties/{slug}", response={204: None}, auth=editor_auth)
def remove_variety(request, slug: str):
    delete_variety(find_variety(slug))
    return 204, None


# ---------------------------------------------------------------------------
# The picture library (pictures for meanings)
# ---------------------------------------------------------------------------

def _picture_uses(pictures) -> dict[int, list[dict]]:
    """{picture id: [{entry_id, headword, homonym, meaning}]}: where each picture is used."""
    from .models import GlossPicture

    links = list(GlossPicture.objects.filter(picture__in=pictures).select_related("gloss__part_of_speech__entry")
                 .order_by("gloss__part_of_speech__entry__headword", "id"))
    homonyms = homonym_numbers({link.gloss.part_of_speech.entry.headword for link in links})
    uses: dict[int, list[dict]] = {}
    for link in links:
        entry = link.gloss.part_of_speech.entry
        uses.setdefault(link.picture_id, []).append(
            {"entry_id": entry.id, "headword": entry.headword, "homonym": homonyms.get(entry.id), "meaning": link.gloss.text[:120]})
    return uses


def _picture_out(picture) -> dict:
    return _pictures_out([picture])[0]


def _pictures_out(pictures) -> list[dict]:
    """Library pictures with the meanings, articles, varieties, pages, works and authors that show them."""
    uses, texts = _picture_uses(pictures), {}
    for key, showing, title, order in (("articles", Article.objects.filter(section=Section.WIKI), "title", "sort_title"),
                                       ("culture", Article.objects.filter(section=Section.CULTURE), "title", "sort_title"),
                                       ("varieties", Variety.objects, "name", "name"), ("pages", Page.objects, "title", "title"),
                                       ("works", Work.objects, "title", "sort_title"), ("authors", Author.objects, "title", "sort_title")):
        for picture_id, slug, name in (showing.filter(pictures__in=pictures).order_by(order)
                                       .values_list("pictures", "slug", title)):
            texts.setdefault((key, picture_id), []).append({"slug": slug, "title": name})
    return [{**picture_files.serialize(p, uses=uses.get(p.id, [])),
             **{key: texts.get((key, p.id), []) for key in ("articles", "culture", "varieties", "pages", "works", "authors")}} for p in pictures]


class PicturePage(Schema):
    items: list[PictureOut]
    count: int


@router.get("/pictures", response=PicturePage, auth=editor_auth)
def list_pictures(request, q: str = "", unused: bool = False, no_licence: bool = False, offset: int = 0, limit: int = 60):
    from .models import Picture

    qs = Picture.objects.all()
    for word in q.split()[:8]:
        qs = qs.filter(Q(title__icontains=word) | Q(description__icontains=word) | Q(author__icontains=word)
                       | Q(uses__gloss__text__icontains=word) | Q(uses__gloss__part_of_speech__entry__headword__icontains=word)
                       | Q(articles__title__icontains=word) | Q(varieties__name__icontains=word)
                       | Q(pages__title__icontains=word) | Q(works__title__icontains=word)
                       | Q(authors__title__icontains=word))
    if unused:
        qs = qs.filter(uses__isnull=True, articles__isnull=True, varieties__isnull=True,
                       pages__isnull=True, works__isnull=True, authors__isnull=True)
    if no_licence:
        qs = qs.filter(licence="")
    qs = qs.distinct()
    offset, limit = max(0, offset), max(1, min(limit, 200))
    items = list(qs[offset:offset + limit])
    return {"items": _pictures_out(items), "count": qs.count()}


@router.post("/pictures", response={201: PictureOut}, auth=editor_auth)
def upload_picture(request, file: UploadedFile = File(...)):
    """Upload a picture into the library (its title from the file name)."""
    title = re.sub(r"[_-]+", " ", (file.name or "").rsplit(".", 1)[0]).strip()[:300]
    try:
        picture = picture_files.store_upload(file, user=request.auth, title=title)
    except picture_files.PictureError as e:
        raise HttpError(400, str(e)) from e
    return 201, _picture_out(picture)


class CommonsOut(Schema):
    picture: PictureOut
    new: bool
    warnings: list[str]


@router.post("/pictures/commons", response=CommonsOut, auth=editor_auth)
def import_from_commons(request, data: CommonsIn):
    """Import a file from Wikimedia Commons with its author, licence and source (the library's
    copy if it was imported before)."""
    from .commons import CommonsError, import_file

    try:
        picture, new, warnings = import_file(data.url, user=request.auth)
    except (CommonsError, picture_files.PictureError) as e:
        raise HttpError(400, str(e)) from e
    return {"picture": _picture_out(picture), "new": new, "warnings": warnings}


@router.get("/pictures/{picture_id}", response=PictureOut, auth=editor_auth)
def get_picture(request, picture_id: int):
    from .models import Picture

    return _picture_out(get_object_or_404(Picture, pk=picture_id))


@router.put("/pictures/{picture_id}", response=PictureOut, auth=editor_auth)
def update_picture(request, picture_id: int, data: PictureDetailsIn):
    from .models import Picture

    picture = get_object_or_404(Picture, pk=picture_id)
    for field in ("licence_url", "source_url"):
        value = getattr(data, field).strip()
        if value and not re.match(r"https?://\S+$", value):
            raise HttpError(400, "Links must start with https:// (or http://).")
    for field in picture_files.DETAILS:
        value = getattr(data, field)
        setattr(picture, field, value.strip() if field in ("description", "translation") else " ".join(value.split()))
    picture.description = caption(picture.description, picture.translation)
    picture.attribution_required = data.attribution_required
    picture.save()
    return _picture_out(picture)


@router.post("/pictures/{picture_id}/file", response=PictureOut, auth=editor_auth)
def replace_picture_file(request, picture_id: int, file: UploadedFile = File(...)):
    """Replace a picture's file everywhere it is used, keeping its details."""
    from .models import Picture

    picture = get_object_or_404(Picture, pk=picture_id)
    try:
        picture_files.replace_file(picture, file)
    except picture_files.PictureError as e:
        raise HttpError(400, str(e)) from e
    return _picture_out(picture)


@router.delete("/pictures/{picture_id}", response={204: None}, auth=editor_auth)
def delete_picture(request, picture_id: int):
    """Delete a picture (and take it off the meanings using it; articles no longer show it)."""
    from .models import Picture

    delete_library_picture(get_object_or_404(Picture, pk=picture_id))
    return 204, None


_PICTURE_FILE = re.compile(r"([0-9a-f]{32})(-t)?\.webp")


@router.get("/picture-files/{filename}", include_in_schema=False)
def picture_file(request, filename: str):
    match = _PICTURE_FILE.fullmatch(filename)
    if not match:
        raise Http404
    path = picture_files.path_for(match[1], thumb=bool(match[2]))
    if not path.is_file():
        raise Http404
    response = FileResponse(path.open("rb"), content_type="image/webp")
    response["Cache-Control"] = "public, max-age=31536000, immutable"  # the name never changes
    response["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return response


# ---------------------------------------------------------------------------
# Recordings of headwords, example sentences and citations
# ---------------------------------------------------------------------------

@router.post("/recordings", response={201: RecordingOut}, auth=editor_auth)
def upload_recording(request, file: UploadedFile = File(...)):
    """Upload a recording; saving an entry with its id then makes it the word's or a sentence's."""
    try:
        return 201, recordings.serialize(recordings.store_upload(file, user=request.auth))
    except recordings.RecordingError as e:
        raise HttpError(400, str(e)) from None


_RECORDING_FILE = re.compile(r"([0-9a-f]{32})\.mp3")


@router.get("/recording-files/{filename}", include_in_schema=False)
def recording_file(request, filename: str):
    match = _RECORDING_FILE.fullmatch(filename)
    if not match:
        raise Http404
    path = recordings.path_for(match[1])
    if not path.is_file():
        raise Http404
    response = file_response(request, path, "audio/mpeg")
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return response


# ---------------------------------------------------------------------------
# Link previews (Discord, WhatsApp, Slack …): included into the page by the web server
# ---------------------------------------------------------------------------

def _site_base(request) -> str:
    # behind the proxy in production the site is always https
    scheme = request.scheme if settings.DEBUG else "https"
    return f"{scheme}://{request.get_host()}"


@router.get("/share/head/entry/{entry_id}", include_in_schema=False)
def share_head_entry(request, entry_id: int):
    """<title> and <meta> tags for a word's page. Always answers (for a word that is
    gone with the site's tags, marked as missing), since the web server builds the page around it."""
    from django.http import HttpResponse

    from . import share

    entry = entry_queryset().filter(pk=entry_id).first()
    base = _site_base(request)
    tags = share.head_tags(base=base, entry=entry, data=serialize_entry(entry)) if entry else share.missing_tags(base=base)
    response = HttpResponse(tags, content_type="text/html; charset=utf-8")
    response["Cache-Control"] = "no-cache"
    return response


@router.get("/share/head", include_in_schema=False)
def share_head_site(request):
    from django.http import HttpResponse

    from . import share

    response = HttpResponse(share.head_tags(base=_site_base(request)), content_type="text/html; charset=utf-8")
    response["Cache-Control"] = "no-cache"
    return response


@router.get("/share/entry/{entry_id}/card", include_in_schema=False)
def share_card_entry(request, entry_id: int):
    from django.http import HttpResponse

    from . import share

    entry = get_object_or_404(entry_queryset(), pk=entry_id)
    data, kind = share.cached_card(entry, serialize_entry(entry))
    response = HttpResponse(data, content_type=kind)
    response["Cache-Control"] = "public, max-age=86400"  # the link carries a version
    return response


@router.get("/share/card", include_in_schema=False)
def share_card_site(request):
    from django.core.cache import cache
    from django.http import HttpResponse

    from . import share

    data, kind = cache.get("share-card:site:5") or share.card(None)
    cache.set("share-card:site:5", (data, kind), 60 * 60 * 24 * 30)
    response = HttpResponse(data, content_type=kind)
    response["Cache-Control"] = "public, max-age=86400"
    return response


@router.get("/share/head/{kind}/{path:name}", include_in_schema=False)
def share_head_preview(request, kind: str, name: str):
    """<title> and <meta> tags for a page that is not about a word (see previews.py). Always
    answers, with the site's tags, marked as missing, for what is not there."""
    from django.http import HttpResponse

    from . import previews, share

    preview, base = previews.find(kind, name), _site_base(request)
    tags = share.preview_tags(preview, base=base) if preview else share.missing_tags(base=base)
    response = HttpResponse(tags, content_type="text/html; charset=utf-8")
    response["Cache-Control"] = "no-cache"
    return response


@router.get("/share/card/{kind}/{path:name}", include_in_schema=False)
def share_card_preview(request, kind: str, name: str):
    from django.http import HttpResponse

    from . import previews, share

    preview = previews.find(kind, name)
    if preview is None:
        raise Http404
    response = HttpResponse(share.cached_text_card(preview), content_type="image/png")
    response["Cache-Control"] = "public, max-age=86400"  # the link carries a version
    return response
