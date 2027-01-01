import datetime as dt
from typing import Annotated, Literal

from ninja import Schema
from pydantic import Field

from .conjugation import SECTIONS, STEMS
from .spelling import classical

# Limits on what a save may contain: far above any real entry (the longest etymology is about 150
# characters, the most meanings in one part of speech 5), but small enough that a mistaken paste
# or a misbehaving client cannot make pages slow for everyone.
Id = Annotated[int, Field(ge=1, le=2_000_000_000)]
Short = Annotated[str, Field(max_length=120)]
Label = Annotated[str, Field(max_length=80)]


class PeriodOut(Schema):
    slug: str
    name: str
    emoji: str
    order: int
    start_year: int
    end_year: int | None
    description: str


class TagOut(Schema):
    id: int
    name: str
    emoji: str
    gloss_count: int = 0
    article_count: int = 0  # encyclopedia articles in this category
    culture_count: int = 0  # articles on Culture


class TagIn(Schema):
    name: str = Field(min_length=1, max_length=60)
    emoji: str = Field(default="", max_length=16)


class LabelOut(Schema):
    id: int
    name: str
    kind: str


class LabelIn(Schema):
    kind: str = Field(max_length=40)


class Choice(Schema):
    value: str
    label: str


class LanguageOut(Schema):
    id: int
    name: str
    aliases: list[str]
    ignored: bool
    entry_count: int = 0  # entries borrowed or calqued from it
    cognate_count: int = 0  # entries with a cognate in it
    wiktionary_name: str = ""  # as set; empty = the name, capitalised
    link_name: str = ""  # the name actually used in Wiktionary links
    strip_marks: bool = False
    ancestor: bool = False
    linked: int = 0  # after a save: words newly linked to it because of a name added


class LanguageIn(Schema):
    name: str = Field(min_length=1, max_length=80)
    wiktionary_name: str | None = Field(default=None, max_length=80)  # None: unchanged
    # other names and abbreviations (fr, frz.) it is recognised by; None: unchanged
    aliases: list[Label] | None = Field(default=None, max_length=100)
    ancestor: bool | None = None  # an ancestor of Oderian (PIE): its words are inherited
    strip_marks: bool | None = None


class LanguageMergeIn(Schema):
    into: Id


class BorrowingOut(Schema):
    language_id: int
    language: str
    kind: str


class BorrowingIn(Schema):
    language: str = Field(min_length=1, max_length=80)  # a name: existing (or merged alias) or new
    kind: Literal["borrowing", "calque", "inherited"] = "borrowing"


class CognateOut(Schema):
    id: int
    parent_id: int | None
    language_id: int
    language: str
    form: str
    gloss: str
    url: str  # a custom link, if any
    link: str  # the link to open: the custom one or the Wiktionary page
    page: str = "unchecked"  # custom / found / missing / unchecked: does Wiktionary have the page?


class WiktionaryWord(Schema):
    """A word in an etymology that links to its Wiktionary page (positions in UTF-16 units)."""

    start: int
    end: int
    form: str
    language: str
    url: str


class WiktionaryPreview(Schema):
    form: str
    language: str
    url: str
    status: str  # linked / missing / unchecked


class CognateIn(Schema):
    key: str = Field(max_length=40)  # the editor's id for this row, so children can name it
    parent: str | None = Field(default=None, max_length=40)  # key of an earlier row
    language: str = Field(min_length=1, max_length=80)
    form: str = Field(min_length=1, max_length=200)
    gloss: str = Field(default="", max_length=200)
    url: str = Field(default="", max_length=500)


class RootOut(Schema):
    id: int
    form: str
    meaning: str
    language: str
    url: str = ""
    count: int = 0  # words filed under it


class RootIn(Schema):
    form: str = Field(min_length=1, max_length=80)
    meaning: str = Field(default="", max_length=200)
    language_id: int | None = Field(default=None, ge=1, le=2_000_000_000)  # default: the (first) ancestor


class DetectedBorrowing(Schema):
    language_id: int | None  # None: not in the dictionary yet; created when the entry is saved
    language: str
    kind: str


class VarietyOut(Schema):
    id: int
    slug: str
    name: str
    excerpt: str  # the start of its page
    entry_count: int = 0  # words that belong to it, or have a form or a meaning in it


class VarietyIn(Schema):
    name: str = Field(max_length=80)
    slug: str = Field(default="", max_length=200)  # empty: made from the name
    body: str = Field(default="", max_length=100_000)
    # when updating: updated_at as the editor loaded it (see EntryIn.base_updated_at)
    base_updated_at: dt.datetime | None = None


class VarietyRef(Schema):
    id: int
    slug: str
    name: str


class VarietyFormsOut(Schema):
    variety_id: int
    variety: str
    slug: str
    forms: list[str]


class VarietyFormsIn(Schema):
    variety_id: Id
    forms: list[Short] = Field(default=[], max_length=50)


class MetaOut(Schema):
    periods: list[PeriodOut]
    tags: list[TagOut]
    labels: list[LabelOut]
    label_kinds: list[Choice]
    pos: list[Choice]
    genders: list[Choice]
    transitivities: list[Choice]
    stems: list[Choice]
    gendered_pos: list[str]
    stemmed_pos: list[str]
    inflected_pos: list[str]  # those that are declined or conjugated
    verbal_pos: list[str]
    entry_count: int
    affix_count: int
    languages: list[LanguageOut]
    roots: list[RootOut] = []
    varieties: list[VarietyOut] = []


# --- list rows -------------------------------------------------------------

class RowPos(Schema):
    pos: str
    gender: str
    transitivity: str
    stem: str


class RowGloss(Schema):
    emoji: str
    text: str
    pos: str
    first_period: str
    last_period: str | None
    labels: list[str]
    varieties: list[VarietyRef] = []


class InflectedMatch(Schema):
    form: str
    labels: list[str]  # genitive plural …


class EntryRow(Schema):
    id: int
    kind: str
    headword: str
    forms: list[str]
    variety_forms: list[str] = []  # in the variety the list is shown in
    varieties: list[VarietyRef] = []  # the word belongs to these
    homonym: int | None
    parts_of_speech: list[RowPos]
    glosses: list[RowGloss]
    first_period: str | None
    last_period: str | None
    tags: list[int]
    date_added: dt.date | None
    etymology: str
    inflected: list[InflectedMatch] = []  # the forms of the word that were searched for
    etymology_words: list[str]  # the Oderian ones in it, as spelled there or otherwise
    needs_review: bool


class EntryPage(Schema):
    count: int
    offset: int
    items: list[EntryRow]


# --- entry detail ------------------------------------------------------------

class PictureUse(Schema):
    entry_id: int
    headword: str
    homonym: int | None = None
    meaning: str


class PictureArticle(Schema):
    slug: str
    title: str


class ThumbnailOut(Schema):
    """The small version of a picture of the library."""
    url: str
    width: int
    height: int


class PictureOut(Schema):
    """A picture of the library."""
    id: int
    url: str
    thumb: str
    width: int
    height: int
    thumb_width: int
    thumb_height: int
    title: str
    description: str
    translation: str = ""
    author: str
    licence: str
    licence_url: str
    source_url: str
    attribution_required: bool
    uses: list[PictureUse] | None = None
    articles: list[PictureArticle] | None = None  # encyclopedia articles showing it
    culture: list[PictureArticle] | None = None  # articles on Culture showing it
    varieties: list[PictureArticle] | None = None  # pages of varieties showing it
    pages: list[PictureArticle] | None = None  # the About and Grammar pages, if they show it
    works: list[PictureArticle] | None = None
    authors: list[PictureArticle] | None = None  # pages about authors showing it


class VarietyPage(VarietyOut):
    body: str
    updated_at: dt.datetime
    pictures: list[PictureOut]  # the library pictures its body shows
    linked_words: dict[int, list[str]] = {}  # spellings of the entries its body links to


class GlossPictureOut(PictureOut):
    """A picture as a meaning shows it."""
    caption: str  # its own caption for this meaning ('' : the picture's description)
    caption_translation: str = ""
    default_caption: str
    default_translation: str = ""


class PictureDetailsIn(Schema):
    title: str = Field(default="", max_length=300)
    description: str = Field(default="", max_length=1000)
    translation: str = Field(default="", max_length=1000)
    author: str = Field(default="", max_length=500)
    licence: str = Field(default="", max_length=100)
    licence_url: str = Field(default="", max_length=500)
    source_url: str = Field(default="", max_length=500)
    attribution_required: bool = True


class CommonsIn(Schema):
    url: str = Field(min_length=1, max_length=1000)


class PictureIn(Schema):
    id: Id
    caption: str = Field(default="", max_length=500)
    translation: str = Field(default="", max_length=500)


class RecordingOut(Schema):
    id: int
    url: str
    duration: int  # milliseconds


class ExampleSchema(Schema):
    id: Id | None = None
    text: str = Field(max_length=2000)
    translation: str = Field(default="", max_length=2000)
    note: str = Field(default="", max_length=2000)


class CitationSchema(Schema):
    id: Id | None = None
    text: str = Field(max_length=5000)
    translation: str = Field(default="", max_length=5000)
    date: str = Field(default="", max_length=60)  # as written: “1605”, “c. 150 BC”
    author: str = Field(default="", max_length=200)
    source: str = Field(max_length=300)
    locator: str = Field(default="", max_length=200)  # where in the source: “book II, line 14”
    url: str = Field(default="", max_length=500)
    note: str = Field(default="", max_length=2000)


class ExampleOut(ExampleSchema):
    recording: RecordingOut | None = None


class CitationOut(CitationSchema):
    recording: RecordingOut | None = None


# In what is saved, null takes a recording off; one not mentioned at all is left as it is.
class ExampleIn(ExampleSchema):
    recording_id: Id | None = None


class CitationIn(CitationSchema):
    recording_id: Id | None = None


class LabelRef(Schema):
    name: str
    kind: str


class GlossOut(Schema):
    id: int
    emoji: str
    text: str
    note: str
    origin: str
    first_period: str
    last_period: str | None
    labels: list[LabelRef]
    tags: list[int]
    varieties: list[VarietyRef] = []  # it has this meaning only in these
    date_added: dt.date | None
    examples: list[ExampleOut]
    citations: list[CitationOut] = []
    pictures: list[GlossPictureOut] = []
    subsenses: list["GlossOut"]


class InflectionTable(Schema):
    gender: str  # empty for a word without one
    numbers: dict[str, dict[str, list[str]]]  # singular, plural or both → case → forms


class Comparative(Schema):
    form: str
    tables: list[InflectionTable]


class Possessive(Schema):
    form: str
    tables: list[InflectionTable]


class VerbSection(Schema):
    name: str  # present, past, intentional …: conjugation.SECTIONS
    forms: dict[str, list[str]]  # person, or gender of a participle → forms


class InflectionOut(Schema):
    tables: list[InflectionTable]
    comparatives: list[Comparative] = []
    personal: bool = False  # a personal pronoun: a table without gender or number, and, if they differ, one for each gender of the genitive
    possessive: Possessive | None = None  # of a personal pronoun
    genders: dict[str, list[str]] = {}  # of a numeral, which has nothing else
    sections: list[VerbSection] = []  # of a verb, which has nothing else


class PosOut(Schema):
    id: int
    pos: str
    gender: str
    transitivity: str
    stem: str
    inflection_notes: str  # from before there were fields for irregular forms; for editors, and only to read
    number: str = ""
    irregular: dict | None = None
    stative_past: bool = False
    inflection: InflectionOut | None = None
    inflection_withheld: str = ""  # why there are no tables, for editors
    stems: dict[str, str] = {}  # conjugation.STEMS: irregular ones, and those of consonant stems
    glosses: list[GlossOut]


class EntryLink(Schema):
    id: int
    headword: str
    homonym: int | None
    gloss: str
    derived: bool | None = None  # etymology links: False for a word only compared (“cf. crgān”)


class RelatedWord(EntryLink):
    """A synonym, or a word under “See also”."""

    direct: bool = True  # linked as a pair; False: only by a group both are in


class WordGroupOut(Schema):
    id: int
    meaning: str
    entries: list[EntryLink]  # without the entry it is shown for


class WordsFound(Schema):
    """What can be added as a synonym or under “See also”: single words, and groups to join."""

    entries: list[EntryLink]
    groups: list[WordGroupOut]


class EtymologyLinkOut(EntryLink):
    forms: list[str] = []  # its other spellings, written out: a mention of one links to it too


class ArticleRef(Schema):
    id: int
    section: str  # wiki | culture
    slug: str
    title: str


class SeeAlsoOut(Schema):
    label: str
    url: str  # empty for an article
    article: ArticleRef | None = None  # an article of the encyclopedia or on Culture


class SeeAlsoIn(Schema):
    label: str = Field(default="", max_length=200)
    url: str = Field(default="", max_length=500)
    article_id: Id | None = None  # an article, instead of a url


class EntryOut(Schema):
    id: int
    kind: str
    headword: str
    recording: RecordingOut | None = None  # the headword spoken
    forms: list[str]
    variety_forms: list[VarietyFormsOut] = []
    varieties: list[VarietyRef] = []  # the word belongs to these, not to the standard language
    homonym: int | None
    etymology: str
    etymology_links: list[EtymologyLinkOut]
    etymology_wiktionary: list[WiktionaryWord] = []
    # linked as a pair or by a group, each with the meaning it shares with this entry, if any
    synonyms: list[RelatedWord] = []
    synonym_groups: list[WordGroupOut] = []
    derivatives: list[EntryLink]
    homonyms: list[EntryLink]
    borrowings: list[BorrowingOut]
    cognates: list[CognateOut] = []
    see_also: list[SeeAlsoOut] = []  # articles and other sites
    see_also_entries: list[RelatedWord] = []  # words, as synonyms
    see_also_groups: list[WordGroupOut] = []
    roots: list[RootOut] = []
    notes: str
    linked_words: dict[int, list[str]] = {}  # spellings of the entries the notes link to
    date_added: dt.date | None
    source: str
    first_period: str | None
    last_period: str | None
    updated_at: dt.datetime
    parts_of_speech: list[PosOut]
    needs_review: bool
    review_note: str


class GlossIn(Schema):
    id: Id | None = None
    emoji: str = Field(default="", max_length=32)
    text: str = Field(max_length=1000)
    note: str = Field(default="", max_length=4000)
    origin: str = Field(default="", max_length=4000)
    first_period: str = Field(max_length=40)
    last_period: str | None = Field(default=None, max_length=40)
    labels: list[Label] = Field(default=[], max_length=20)
    tags: list[Id] = Field(default=[], max_length=50)
    variety_ids: list[Id] | None = Field(default=None, max_length=50)  # None: leave them as they are
    date_added: dt.date | None = None
    examples: list[ExampleIn] = Field(default=[], max_length=50)
    citations: list[CitationIn] | None = Field(default=None, max_length=50)  # None: leave them as they are
    pictures: list[PictureIn] | None = Field(default=None, max_length=20)
    subsenses: list["GlossIn"] = Field(default=[], max_length=50)


Forms = Annotated[list[Annotated[str, Field(min_length=1, max_length=120)]], Field(max_length=8)]


class GenderDeclensionIn(Schema):
    """How one gender of a word is declined, where that is not as the rest of it. Empty: the same."""

    stem_type: Literal["", "a-stem", "i-stem", "u-stem", "cons stem"] = ""
    stem: Short = ""
    plural_stem: Short = ""


class IrregularIn(Schema):
    """Irregular stems and forms, taking the place of regular ones (see inflection.inflect)."""

    stem: Short = ""
    plural_stem: Short = ""
    forms: dict[
        Literal["", "masculine", "feminine", "neuter", "masc/fem"],
        dict[Literal["singular", "plural", "both"], dict[Literal["nominative", "accusative", "genitive", "dative"], Forms]],
    ] = {}
    by_gender: dict[Literal["feminine", "neuter"], GenderDeclensionIn] = {}
    comparatives: Forms | None = None  # None: the regular one; empty: it has none
    genders: dict[Literal["masculine", "feminine", "neuter"], Forms] = {}  # numerals
    possessive: Short = ""  # personal pronouns
    possessive_stem: Short = ""
    # verbs (see conjugation.conjugate)
    past_stem: Short = ""
    intentional_stem: Short = ""
    optative_stem: Short = ""
    present_participle_stem: Short = ""
    past_participle_stem: Short = ""
    verb_forms: dict[
        Literal["present", "past", "intentional", "optative", "imperative", "present_participle", "past_participle"],
        dict[Literal["1sg", "2sg", "3sg", "1pl_incl", "1pl_excl", "2pl", "3pl", "masculine", "feminine", "neuter"], Forms],
    ] = {}

    def stored(self) -> dict:
        """Without what is empty, and in the dictionary's spelling."""
        def spelled(words):
            return list(dict.fromkeys(w for w in (classical(w).strip() for w in words) if w))

        def stem(text):
            return classical(text).strip(" ·-")

        by_gender = {g: {k: v for k, v in (("stem_type", own.stem_type), ("stem", stem(own.stem)), ("plural_stem", stem(own.plural_stem))) if v}
                     for g, own in self.by_gender.items()}
        data = {**{k: stem(getattr(self, k)) for k in STEMS},
                "by_gender": {g: own for g, own in by_gender.items() if own},
                "possessive": classical(self.possessive).strip(), "possessive_stem": stem(self.possessive_stem),
                "genders": {g: spelled(f) for g, f in self.genders.items()},
                "verb_forms": {s: {c: spelled(f) for c, f in cells.items() if c in SECTIONS[s]}
                               for s, cells in self.verb_forms.items() if set(cells) & set(SECTIONS[s])},
                "forms": {g: {n: {c: spelled(f) for c, f in cases.items()} for n, cases in numbers.items() if cases}
                          for g, numbers in self.forms.items() if any(numbers.values())}}
        data = {k: v for k, v in data.items() if v}
        if self.comparatives is not None:
            data["comparatives"] = spelled(self.comparatives)
        return data


class PosIn(Schema):
    id: Id | None = None
    pos: str = Field(default="", max_length=40)
    gender: str = Field(default="", max_length=40)
    transitivity: str = Field(default="", max_length=40)
    stem: str = Field(default="", max_length=40)
    # None: a client that doesn't know of these
    number: Literal["", "plural", "singular"] | None = None
    irregular: IrregularIn | None = None
    stative_past: bool | None = None
    glosses: list[GlossIn] = Field(default=[], max_length=200)


class InflectionPreviewIn(Schema):
    kind: Literal["word", "affix"] = "word"
    headword: Short
    pos: str = Field(default="", max_length=40)
    gender: str = Field(default="", max_length=40)
    stem: str = Field(default="", max_length=40)
    number: Literal["", "plural", "singular"] = ""
    irregular: IrregularIn | None = None
    transitivity: str = Field(default="", max_length=40)
    stative_past: bool = False
    derived_from: list[Id] = Field(default=[], max_length=200)  # the entries it is formed from


class InflectionPreviewOut(Schema):
    inflection: InflectionOut | None
    withheld: str  # why there are no tables
    review: bool  # that is because something looks wrong, not because too little is said
    regular: InflectionOut | None  # the tables without the single irregular forms
    automatic: dict[str, str]  # stems that count while none are given: of a consonant stem, of participles
    warning: str
    like: str  # the verb it is conjugated like, being formed from it


class WordGroupIn(Schema):
    """A group of words the entry is in, or joins. Other words can be added, but not removed: they
    leave a group from their own entry. A synonym group sent as a see-also group becomes one, for
    all its words, and the other way round."""

    id: Id | None = None  # None: a new group, of this entry and add_ids
    meaning: str = Field(default="", max_length=200)
    add_ids: list[Id] = Field(default=[], max_length=200)


class EntryIn(Schema):
    # only when creating: the entry's number (#id); empty = the next free one
    id: int | None = Field(default=None, ge=1, le=2_000_000_000)
    kind: Literal["word", "affix"] = "word"
    headword: str = Field(max_length=120)
    recording_id: Id | None = None  # null: none; not given at all: leave it as it is
    forms: list[Short] = Field(default=[], max_length=50)
    variety_forms: list[VarietyFormsIn] | None = Field(default=None, max_length=100)  # None: leave them as they are
    variety_ids: list[Id] | None = Field(default=None, max_length=50)  # that it belongs to; None: as above
    etymology: str = Field(default="", max_length=5000)
    etymology_link_ids: list[Id] = Field(default=[], max_length=100)
    # those of etymology_link_ids only mentioned for comparison (“cf. crgān”), not derived from
    etymology_compare_ids: list[Id] = Field(default=[], max_length=100)
    root_ids: list[Id] | None = Field(default=None, max_length=20)  # None: leave the roots as they are
    synonym_ids: list[Id] | None = Field(default=None, max_length=200)  # pairs; None: leave them as they are
    # all the groups it is to be in (it leaves the others); None: leave them as they are
    synonym_groups: list[WordGroupIn] | None = Field(default=None, max_length=20)
    # words under “See also”, the same way
    see_also_entry_ids: list[Id] | None = Field(default=None, max_length=200)
    see_also_groups: list[WordGroupIn] | None = Field(default=None, max_length=20)
    borrowings: list[BorrowingIn] = Field(default=[], max_length=50)
    cognates: list[CognateIn] = Field(default=[], max_length=200)
    see_also: list[SeeAlsoIn] | None = Field(default=None, max_length=50)  # None: leave the links as they are
    notes: str = Field(default="", max_length=20000)
    date_added: dt.date | None = None
    needs_review: bool = False
    review_note: str = Field(default="", max_length=2000)
    parts_of_speech: list[PosIn] = Field(max_length=20)
    # when updating: the entry's updated_at as the editor loaded it. If the entry has been saved
    # since, the save is refused (409) rather than silently undoing the other change.
    base_updated_at: dt.datetime | None = None


class EntryIdCheck(Schema):
    id: int | None
    available: bool
    taken_by: str | None = None  # headword of the entry that has this number
    next_free: int  # the number a new entry gets when none is given


class RevisionOut(Schema):
    id: int
    action: str
    user: str | None
    created_at: dt.datetime


class Message(Schema):
    detail: str


GlossOut.model_rebuild()
GlossIn.model_rebuild()


# --- homepage ----------------------------------------------------------------

class Sentence(Schema):
    text: str
    translation: str
    entry_id: int
    headword: str


class HomeArticle(Schema):
    slug: str
    title: str
    excerpt: str


class Credit(Schema):
    slug: str
    title: str


class HomeWork(Schema):
    """As in the list of works (library), with what its byline needs."""

    slug: str
    title: str
    kind: str
    original_title: str
    author: Credit | None
    translator: Credit | None


class HomeOut(Schema):
    word: EntryOut | None  # of the day
    sentence: Sentence | None  # of the day
    recent: list[EntryRow]  # words coined last
    articles: list[HomeArticle]  # the newest of the encyclopedia
    culture: list[HomeArticle]  # the newest on Culture
    works: list[HomeWork]  # changed last


class WordDay(Schema):
    date: dt.date
    queued: bool  # by an editor
    word: EntryLink


class WordDaysOut(Schema):
    today: dt.date
    upcoming: list[WordDay]  # from today on
    past: list[WordDay]  # the last ones first


class WordDayIn(Schema):
    entry_id: int = Field(ge=1, le=2_000_000_000)
