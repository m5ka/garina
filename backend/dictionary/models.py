"""
Lexicon data model.

    Entry            one etymology (homonyms with different origins are separate entries)
      PartOfSpeech   one grammatical use of that etymology (alnas adj. / alnas pron.)
        Gloss        one sense; owns its chronology, labels, tags, examples and citations
          Example    an example sentence for the sense
          Citation   a passage from a text that uses the sense, with its source and date

Chronology lives on the gloss: a gloss is attested from ``first_period``
until ``last_period`` (inclusive; empty means "still attested today").
An entry's own period is simply the earliest period of any of its glosses.
"""

from django.conf import settings
from django.db import models

from .text import headword_search_text, headword_sort_key, meaning_sort_key, normalise, without_marks


class Period(models.Model):
    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=50)
    emoji = models.CharField(max_length=16, blank=True)
    order = models.PositiveSmallIntegerField(unique=True)
    # Negative years are BC.
    start_year = models.IntegerField()
    end_year = models.IntegerField(null=True, blank=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["order"]

    def __str__(self):
        return self.name


class Tag(models.Model):
    """Topic category, e.g. 💻️ computing. Assigned per gloss."""

    name = models.CharField(max_length=60, unique=True)
    emoji = models.CharField(max_length=16, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.emoji} {self.name}".strip()


class Label(models.Model):
    """Usage label shown before a gloss, e.g. (poetic), (vulgar), (reflexive)."""

    class Kind(models.TextChoices):
        REGISTER = "register", "Register"
        CONNOTATION = "connotation", "Connotation"
        GRAMMAR = "grammar", "Grammar"
        VARIETY = "variety", "Variety / dialect"
        SENSE = "sense", "Sense"
        OTHER = "other", "Other"

    name = models.CharField(max_length=80, unique=True)
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.OTHER)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Entry(models.Model):
    class Source(models.TextChoices):
        CLASSICAL_SHEET = "classical", "Classical sheet"
        NEO_SHEET = "neo", "Neo-Oderian sheet"
        CLASSICAL_DERIVATIONS = "classical-derivations", "Classical derivations sheet"
        NEO_DERIVATIONS = "neo-derivations", "Neo-Oderian derivations sheet"
        MANUAL = "manual", "Added in the app"

    class Kind(models.TextChoices):
        WORD = "word", "word"
        # Prefixes and suffixes. Their parts of speech describe the words they form
        # (-tis: feminine i-stem nouns); words citing them in their etymology link to them.
        AFFIX = "affix", "affix"

    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.WORD, db_index=True)
    headword = models.CharField(max_length=120, db_index=True)
    # Other spellings of the same entry: “-i, -us, -u” for -is. Brace and bracket notation
    # (“-{t,d}{l,r}am”, “-(i)kas”) is expanded when matching etymologies.
    forms = models.JSONField(default=list, blank=True)
    etymology = models.TextField(blank=True)
    # Entries mentioned in the etymology (shown as links in it): mostly ones this word is formed
    # from, but also words only compared (“cf. crgān”); see EtymologyLink.derived.
    etymology_links = models.ManyToManyField(
        "self", symmetrical=False, blank=True, related_name="derivatives", through="EtymologyLink"
    )
    # Words with the same meaning, one pair at a time. Symmetrical: linking A to B links B to A (and
    # unlinking too), but says nothing about B's other synonyms: for that, see WordGroup.
    # `manage.py link_synonyms` links entries that share a gloss.
    synonyms = models.ManyToManyField("self", symmetrical=True, blank=True)
    # Words shown under “See also”: linked just like synonyms, in pairs or by a WordGroup. (Articles
    # and other sites shown there: SeeAlso.)
    see_also_entries = models.ManyToManyField("self", symmetrical=True, blank=True)
    notes = models.TextField(blank=True, help_text="Free text shown on the entry page (Markdown).")
    # The word belongs to these varieties, not to the standard language. (What a standard word is in
    # a variety: VarietyForms; a meaning it only has there: Gloss.varieties.)
    varieties = models.ManyToManyField("Variety", blank=True, related_name="entries")

    date_added = models.DateField(null=True, blank=True, help_text="Date the word was coined.")
    source = models.CharField(max_length=30, choices=Source.choices, default=Source.MANUAL)
    needs_review = models.BooleanField(default=False, db_index=True)
    review_note = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    # Diacritic-free, lower-case copies for searching.
    search_headword = models.CharField(max_length=120, db_index=True, editable=False, default="")
    search_text = models.TextField(editable=False, default="")
    # The headword spoken. (Homonyms split off from one another can share one.)
    recording = models.ForeignKey("Recording", null=True, blank=True, on_delete=models.SET_NULL, related_name="entries")

    # Kept up to date from the glosses, for fast sorting and filtering of the list.
    period_order = models.PositiveSmallIntegerField(null=True, db_index=True, editable=False)
    sort_meaning = models.CharField(max_length=120, db_index=True, editable=False, default="")

    class Meta:
        ordering = ["id"]
        verbose_name_plural = "entries"

    def __str__(self):
        return self.headword

    def refresh_search(self, save=True):
        """Recompute the search and sort helper fields from the entry's glosses."""
        senses = list(
            Gloss.objects.filter(part_of_speech__entry=self)
            .order_by("part_of_speech__order", "part_of_speech_id", "order", "id")
            .values_list("text", "note", "parent_id", "first_period__order")
        )
        self.search_headword = headword_sort_key(self.headword)
        in_varieties = [f for forms in self.variety_forms.values_list("forms", flat=True) for f in forms]
        self.search_text = " | ".join(
            [headword_search_text(self.headword, [*self.forms, *in_varieties])] + [normalise(f"{without_marks(t)} {n}") for t, n, _, _ in senses]
        )
        self.period_order = min((o for *_, o in senses), default=None)
        first = next((t for t, _, parent, _ in senses if parent is None), "")
        self.sort_meaning = meaning_sort_key(first)
        if save:
            Entry.objects.filter(pk=self.pk).update(
                search_headword=self.search_headword, search_text=self.search_text,
                period_order=self.period_order, sort_meaning=self.sort_meaning,
            )


class WordGroup(models.Model):
    """Words that belong together, so each is linked to all the others: as synonyms (they share one
    meaning), or under “See also” (the epithets of a god, say). Either can be turned into the other.

    An entry can be in several, one for each of its meanings; they are never joined by themselves.
    A pair in a group needs no link in Entry.synonyms (or Entry.see_also_entries), and a group of
    fewer than two is deleted (see synonyms.py).
    """

    class Relation(models.TextChoices):
        SYNONYM = "synonym", "synonyms"
        SEE_ALSO = "see_also", "see also"

    relation = models.CharField(max_length=10, choices=Relation.choices, default=Relation.SYNONYM, db_index=True)
    meaning = models.CharField(max_length=200, blank=True, help_text="What they share, e.g. “window”.")
    entries = models.ManyToManyField(Entry, related_name="word_groups")

    class Meta:
        ordering = ["meaning", "id"]

    def __str__(self):
        return self.meaning or f"{self.get_relation_display()} group {self.pk}"


class EtymologyLink(models.Model):
    """An entry mentioned in another's etymology.

    derived: the citing entry is formed from it (it appears under the linked entry's derived
    terms and counts for “formed from Oderian words”). Otherwise the word is only mentioned for
    comparison (“cf. crgān”, “see also …”): a link in the text, nothing more.
    """

    from_entry = models.ForeignKey(Entry, on_delete=models.CASCADE, related_name="+")
    to_entry = models.ForeignKey(Entry, on_delete=models.CASCADE, related_name="+")
    derived = models.BooleanField(default=True)

    class Meta:
        db_table = "dictionary_entry_etymology_links"  # the table from before this model existed
        unique_together = [("from_entry", "to_entry")]

    def __str__(self):
        return f"{self.from_entry_id} {'←' if self.derived else 'cf.'} {self.to_entry_id}"


class Variety(models.Model):
    """A variety (dialect) of Oderian other than the standard language, with a page about it."""

    name = models.CharField(max_length=80, unique=True)
    slug = models.CharField(max_length=120, unique=True, help_text="Its address: /variety/<slug>.")
    body = models.TextField(blank=True, help_text="Markdown, as in the wiki's articles.")
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    # Worked out from the body on every save (see varieties.save_variety).
    pictures = models.ManyToManyField("Picture", blank=True, editable=False, related_name="varieties")
    excerpt = models.CharField(max_length=300, blank=True, editable=False)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "varieties"

    def __str__(self):
        return self.name


class VarietyForms(models.Model):
    """What an entry's word is in a variety: one or more forms, as in Entry.forms."""

    entry = models.ForeignKey(Entry, on_delete=models.CASCADE, related_name="variety_forms")
    variety = models.ForeignKey(Variety, on_delete=models.CASCADE, related_name="entry_forms")
    forms = models.JSONField(default=list)
    # sort and search key of the first form, as Entry.search_headword is of the headword
    search_form = models.TextField(default="", editable=False)

    class Meta:
        ordering = ["entry", "variety__name"]
        verbose_name_plural = "variety forms"
        constraints = [models.UniqueConstraint(fields=["entry", "variety"], name="unique_entry_variety")]

    def __str__(self):
        return f"{self.entry} ({self.variety}): {', '.join(self.forms)}"

    def with_key(self):
        """Itself with search_form filled in, for bulk_create (which doesn't call save)."""
        self.search_form = headword_sort_key(self.forms[0]) if self.forms else ""
        return self

    def save(self, *args, update_fields=None, **kwargs):
        self.with_key()
        if update_fields is not None and "forms" in update_fields:
            update_fields = {*update_fields, "search_form"}
        super().save(*args, update_fields=update_fields, **kwargs)


class WordOfDay(models.Model):
    """The word the homepage shows on a day: picked by itself on that day, or queued by an editor
    (see daily.py), from dusk on that date until the next. A day whose word is deleted gets another."""

    date = models.DateField(unique=True)
    entry = models.ForeignKey(Entry, on_delete=models.CASCADE, related_name="+")
    queued = models.BooleanField(default=False, help_text="Chosen by an editor.")
    queued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["-date"]
        verbose_name_plural = "words of the day"

    def __str__(self):
        return f"{self.date}: {self.entry}"


class PartOfSpeech(models.Model):
    class Pos(models.TextChoices):
        NOUN = "noun", "noun"
        ADJECTIVE = "adjective", "adjective"
        VERB = "verb", "verb"
        ADVERB = "adverb", "adverb"
        PRONOUN = "pronoun", "pronoun"
        DETERMINER = "determiner", "determiner"
        NUMERAL = "numeral", "numeral"
        PREPOSITION = "preposition", "preposition"
        POSTPOSITION = "postposition", "postposition"
        CIRCUMPOSITION = "circumposition", "circumposition"
        CONJUNCTION = "conjunction", "conjunction"
        PARTICLE = "particle", "particle"
        INTERJECTION = "interjection", "interjection"
        AFFIX = "affix", "affix"
        PHRASE = "phrase", "phrase"
        UNKNOWN = "", "—"

    class Gender(models.TextChoices):
        MASCULINE = "masculine", "masculine"
        FEMININE = "feminine", "feminine"
        NEUTER = "neuter", "neuter"
        COMMON = "masc/fem", "masc/fem"
        VARIABLE = "variable", "variable"

    class Transitivity(models.TextChoices):
        TRANSITIVE = "transitive", "transitive"
        INTRANSITIVE = "intransitive", "intransitive"
        AMBITRANSITIVE = "ambitransitive", "ambitransitive"
        STATIVE = "stative", "stative"

    class Stem(models.TextChoices):
        A = "a-stem", "a-stem"
        I = "i-stem", "i-stem"  # noqa: E741
        U = "u-stem", "u-stem"
        CONSONANT = "cons stem", "consonant stem"

    class Number(models.TextChoices):
        PLURAL = "plural", "plural only"
        SINGULAR = "singular", "singular only"

    # Which grammatical fields make sense for which part of speech.
    GENDERED = {"noun", "pronoun", "determiner", "numeral"}
    STEMMED = {"noun", "adjective", "pronoun", "determiner", "numeral"}
    VERBAL = {"verb"}

    entry = models.ForeignKey(Entry, on_delete=models.CASCADE, related_name="parts_of_speech")
    order = models.PositiveSmallIntegerField(default=0)
    pos = models.CharField("part of speech", max_length=20, choices=Pos.choices, blank=True)
    gender = models.CharField(max_length=20, choices=Gender.choices, blank=True)
    transitivity = models.CharField(max_length=20, choices=Transitivity.choices, blank=True)
    stem = models.CharField(max_length=20, choices=Stem.choices, blank=True)
    inflection_notes = models.TextField(
        blank=True, help_text="What was written of irregular forms before there were fields for them. Nothing goes by it any more.",
    )
    number = models.CharField(
        max_length=10, choices=Number.choices, blank=True,
        help_text="For words that are only plural (or singular). The headword is then in that number.",
    )
    irregular = models.JSONField(
        null=True, blank=True,
        help_text="Irregular stems and forms, as inflection.inflect and conjugation.conjugate take them.",
    )
    stative_past = models.BooleanField(
        default=False, help_text="An active verb with a past tense that has the stative endings (saqa “I said”).",
    )
    # The word's tables and what they were worked out from (see paradigms.py, and use its table_of).
    inflection = models.JSONField(null=True, editable=False)
    inflection_key = models.CharField(max_length=32, default="", editable=False)

    class Meta:
        ordering = ["entry", "order", "id"]
        verbose_name_plural = "parts of speech"

    def __str__(self):
        return f"{self.entry.headword} ({self.pos or '?'})"

    def clean_grammar(self):
        """Drop grammatical values that don't apply to the part of speech."""
        if self.pos not in self.GENDERED:
            self.gender = ""
        if self.pos not in self.VERBAL:
            self.transitivity = ""
            self.stative_past = False
        if self.pos not in self.STEMMED:
            self.stem = ""
            self.number = ""

    def save(self, *args, update_fields=None, **kwargs):
        from . import form_index, paradigms

        changed = paradigms.update(self)
        if changed and update_fields is not None:
            update_fields = {*update_fields, *paradigms.FIELDS}
        super().save(*args, update_fields=update_fields, **kwargs)
        if changed:
            form_index.index([self])
        if self.pos == self.Pos.VERB:
            paradigms.update_compounds(self)


class InflectedForm(models.Model):
    """A form of a word other than the headword, to find the word by (see form_index.py)."""

    part_of_speech = models.ForeignKey(PartOfSpeech, on_delete=models.CASCADE, related_name="+")
    key = models.CharField(max_length=200, db_index=True)

    def __str__(self):
        return self.key


class Gloss(models.Model):
    part_of_speech = models.ForeignKey(PartOfSpeech, on_delete=models.CASCADE, related_name="glosses")
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.CASCADE, related_name="subsenses",
        help_text="Set for a sub-sense nested under another gloss.",
    )
    order = models.PositiveSmallIntegerField(default=0)
    emoji = models.CharField(max_length=32, blank=True)
    text = models.TextField()
    note = models.TextField(blank=True, help_text="Extra explanation shown under the gloss.")
    origin = models.TextField(
        blank=True, help_text="How this particular sense arose, e.g. “calque english byte”."
    )

    first_period = models.ForeignKey(Period, on_delete=models.PROTECT, related_name="+")
    last_period = models.ForeignKey(
        Period, null=True, blank=True, on_delete=models.PROTECT, related_name="+",
        help_text="Last period in which the sense is attested. Empty means it is still in use.",
    )
    labels = models.ManyToManyField(Label, blank=True, related_name="glosses")
    tags = models.ManyToManyField(Tag, blank=True, related_name="glosses")
    varieties = models.ManyToManyField(
        Variety, blank=True, related_name="glosses", help_text="The word has this meaning only in these varieties."
    )
    date_added = models.DateField(null=True, blank=True, help_text="Date this sense was coined.")

    class Meta:
        ordering = ["part_of_speech", "order", "id"]
        verbose_name_plural = "glosses"

    def __str__(self):
        return f"{self.emoji} {self.text}".strip()


class Picture(models.Model):
    """A picture in the dictionary's library, with what is needed to credit it.

    Uploaded, or imported from Wikimedia Commons (author, licence and source filled in from
    there). Meanings use pictures through ``GlossPicture``: one picture can illustrate several
    meanings. The server keeps two re-encoded WebP files named after ``name`` (a random hex
    string): the picture (at most 1600 px) and a thumbnail.
    """

    name = models.CharField(max_length=32, unique=True, editable=False)
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    thumb_width = models.PositiveIntegerField()
    thumb_height = models.PositiveIntegerField()
    title = models.CharField(max_length=300, blank=True, help_text="What it shows, for finding it again.")
    description = models.CharField(max_length=1000, blank=True, help_text="The caption, unless a meaning gives its own. **bold**, *italics*.")
    translation = models.CharField(max_length=1000, blank=True, help_text="The caption's translation, shown under it.")
    author = models.CharField(max_length=500, blank=True)
    licence = models.CharField(max_length=100, blank=True, help_text="e.g. CC BY-SA 4.0, public domain.")
    licence_url = models.URLField(max_length=500, blank=True)
    source_url = models.URLField(max_length=500, blank=True, db_index=True, help_text="Where it comes from (its Commons page).")
    attribution_required = models.BooleanField(default=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-uploaded_at", "-id"]

    def __str__(self):
        return self.title or self.name


class GlossPicture(models.Model):
    """A picture illustrating a meaning, in order, with an optional caption of its own."""

    gloss = models.ForeignKey(Gloss, on_delete=models.CASCADE, related_name="picture_links")
    picture = models.ForeignKey(Picture, on_delete=models.CASCADE, related_name="uses")
    order = models.PositiveSmallIntegerField(default=0)
    caption = models.CharField(max_length=500, blank=True)  # **bold**, *italics*
    translation = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["order", "id"]
        constraints = [models.UniqueConstraint(fields=["gloss", "picture"], name="unique_gloss_picture")]


class Recording(models.Model):
    """A headword, example sentence or citation spoken by an editor, kept as an MP3 file named after
    ``name`` (a random hex string). See recordings.py; deleted once nothing uses it."""

    name = models.CharField(max_length=32, unique=True, editable=False)
    duration = models.PositiveIntegerField(help_text="In milliseconds.")
    uploaded_at = models.DateTimeField(auto_now_add=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-uploaded_at", "-id"]

    def __str__(self):
        return self.name


class Example(models.Model):
    gloss = models.ForeignKey(Gloss, on_delete=models.CASCADE, related_name="examples")
    order = models.PositiveSmallIntegerField(default=0)
    text = models.TextField(help_text="The sentence in Oderian.")
    translation = models.TextField(blank=True)
    note = models.TextField(blank=True)
    recording = models.ForeignKey("Recording", null=True, blank=True, on_delete=models.SET_NULL, related_name="examples")

    class Meta:
        ordering = ["gloss", "order", "id"]

    def __str__(self):
        return self.text[:60]


class Citation(models.Model):
    """A passage from a text that uses the sense: an example with a source, and a date if known."""

    gloss = models.ForeignKey(Gloss, on_delete=models.CASCADE, related_name="citations")
    order = models.PositiveSmallIntegerField(default=0)
    text = models.TextField(help_text="The passage in Oderian.")
    translation = models.TextField(blank=True)
    # As written: “1605”, “c. 150 BC”, “12 May 1890”, “3rd century”.
    date = models.CharField(max_length=60, blank=True, help_text="When it was written, e.g. “c. 150 BC”.")
    author = models.CharField(max_length=200, blank=True)
    source = models.CharField(max_length=300, help_text="The work it is from: a book, an inscription, a letter …")
    locator = models.CharField(max_length=200, blank=True, help_text="Where in the source, e.g. “book II, line 14”.")
    url = models.URLField(max_length=500, blank=True, help_text="Where the source can be read.")
    note = models.TextField(blank=True)
    recording = models.ForeignKey("Recording", null=True, blank=True, on_delete=models.SET_NULL, related_name="citations")

    class Meta:
        ordering = ["gloss", "order", "id"]

    def __str__(self):
        return f"{self.source}: {self.text[:60]}"


class Language(models.Model):
    """A language words are borrowed or calqued from (agk, latin, romani …), or that has cognates.

    ``aliases`` keeps the names of languages merged into this one (merging “agk” into “Ancient
    Greek” adds “agk”), so that re-imports and etymology detection still recognise them.
    """

    name = models.CharField(max_length=80, unique=True)
    aliases = models.JSONField(default=list, blank=True)
    # “Not a borrowing source”: kept so that imports and detection skip it instead of creating it
    # again. (An ancestor is not a borrowing source either, but is not ignored: see below.)
    ignored = models.BooleanField(default=False)
    # An ancestor of Oderian (Proto-Indo-European): its words are inherited, not borrowed. An
    # etymology naming it (“pie *h₁n̥gʷnís”) links to Wiktionary and counts as inherited.
    ancestor = models.BooleanField(default=False)
    # Its name in Wiktionary page titles and section anchors (“Proto-Celtic”, “Welsh”); empty = the
    # name, capitalised.
    wiktionary_name = models.CharField(max_length=80, blank=True)
    # Wiktionary leaves length marks out of page titles for some languages (Latin mālum → malum).
    strip_marks = models.BooleanField(default=False)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Borrowing(models.Model):
    """“Borrowed from romani”, “calque of latin”: an entry's link to a source language."""

    class Kind(models.TextChoices):
        BORROWING = "borrowing", "borrowed from"
        CALQUE = "calque", "calque of"
        INHERITED = "inherited", "inherited from"  # from an ancestor language (Language.ancestor)

    entry = models.ForeignKey(Entry, on_delete=models.CASCADE, related_name="borrowings")
    language = models.ForeignKey(Language, on_delete=models.CASCADE, related_name="borrowings")
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.BORROWING)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["entry", "order", "id"]
        constraints = [
            models.UniqueConstraint(fields=["entry", "language", "kind"], name="unique_borrowing"),
        ]

    def __str__(self):
        return f"{self.entry} ← {self.language} ({self.kind})"


class Root(models.Model):
    """A root in an ancestor language (PIE *h₂wes- “to dwell”) that inherited words come from.

    ``key`` identifies it whatever the accents: *h₂wés- and h₂wes- are the same root. Roots that
    sound the same (*h₃ed- “to bite”, *h₃ed- “to smell”) are told apart by their meaning.
    """

    language = models.ForeignKey(Language, on_delete=models.CASCADE, related_name="roots")
    form = models.CharField(max_length=80)  # as written, with its asterisk: *h₂wes-
    key = models.CharField(max_length=80, editable=False)
    meaning = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["key"]
        constraints = [models.UniqueConstraint(fields=["language", "key", "meaning"], name="unique_root")]

    def save(self, *args, **kwargs):
        from .text import root_key

        self.key = root_key(self.form)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.form


class EntryRoot(models.Model):
    class Source(models.TextChoices):
        MANUAL = "manual", "added by an editor"
        WIKTIONARY = "wiktionary", "found on Wiktionary"

    entry = models.ForeignKey(Entry, on_delete=models.CASCADE, related_name="root_links")
    root = models.ForeignKey(Root, on_delete=models.CASCADE, related_name="entry_links")
    source = models.CharField(max_length=12, choices=Source.choices, default=Source.MANUAL)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["entry", "order", "id"]
        constraints = [models.UniqueConstraint(fields=["entry", "root"], name="unique_entry_root")]


class Cognate(models.Model):
    """A cognate of an entry in another language (Proto-Celtic *abūl), possibly nested under
    another cognate (Welsh afal under *abūl). Links to Wiktionary unless ``url`` is given."""

    entry = models.ForeignKey(Entry, on_delete=models.CASCADE, related_name="cognates")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE, related_name="children")
    language = models.ForeignKey(Language, on_delete=models.PROTECT, related_name="cognates")
    form = models.CharField(max_length=200)  # a leading * marks a reconstruction
    gloss = models.CharField(max_length=200, blank=True)
    url = models.URLField(max_length=500, blank=True, help_text="Instead of the Wiktionary page.")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["entry", "order", "id"]

    def __str__(self):
        return f"{self.entry} ~ {self.language} {self.form}"


class SeeAlso(models.Model):
    """A link about an entry, shown under “See also”: to an article (of the encyclopedia or on Culture), or to a page on
    another site (a Wikipedia article on the concept, say). Without a label, the article's title or
    the site's address is shown. (Other words shown there: Entry.see_also_entries and WordGroup.)"""

    entry = models.ForeignKey(Entry, on_delete=models.CASCADE, related_name="see_also")
    label = models.CharField(max_length=200, blank=True)
    url = models.URLField(max_length=500, blank=True)  # empty for an article
    article = models.ForeignKey("wiki.Article", null=True, blank=True, on_delete=models.CASCADE, related_name="see_also_links")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["entry", "order", "id"]
        verbose_name = "see-also link"

    def __str__(self):
        return f"{self.entry} → {self.label or self.article or self.url}"


class WiktionaryPage(models.Model):
    """Whether Wiktionary has an entry: a page with a section for the language (``section``), or
    a Reconstruction: page (no section). Filled in by the check_wiktionary command and when
    entries are saved; words in etymologies only become links once their page is known to exist.
    """

    title = models.CharField(max_length=300)
    section = models.CharField(max_length=100, blank=True)
    exists = models.BooleanField()
    # the page found, when it is not ``title`` itself: proper nouns written in lower case in
    # etymologies (europa) are found under their capitalised title (Europa)
    found_title = models.CharField(max_length=300, blank=True)
    checked_at = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["title", "section"], name="unique_wiktionary_page")]

    def __str__(self):
        return f"{self.title}#{self.section}" if self.section else self.title


class Revision(models.Model):
    """A snapshot of an entry taken every time it is saved through the API."""

    entry = models.ForeignKey(Entry, null=True, on_delete=models.SET_NULL, related_name="revisions")
    headword = models.CharField(max_length=120)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    action = models.CharField(max_length=20)  # created / updated / deleted
    snapshot = models.JSONField()

    class Meta:
        ordering = ["-created_at"]
