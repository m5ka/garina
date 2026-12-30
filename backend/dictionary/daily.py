"""What changes from day to day on the homepage: the word of the day and the sentence of the day.

The word of the day needs nobody to choose it. The first visit of a day picks one and keeps it
(WordOfDay), so that it stays the same until the next whatever is added or edited. An editor can
queue a word for a day to come, or replace today's; that day then has that word.

The days are Oderian ones: nights, which begin at dusk by the visitor's clock (frontend/src/lib/night.js)
and are known by the common date on which they begin. So the browser says which night it is.
"""

import datetime as dt

from django.db import IntegrityError, transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from .models import Entry, Example, Gloss, Label, WordOfDay
from .services import EntryGone, ValidationFailed, entry_queryset, homonym_numbers, link_summary

DUSK_HOUR = 18  # as in frontend/src/lib/night.js
REST = dt.timedelta(days=730)  # before a word can come up by itself again
FARTHEST = dt.timedelta(days=730)  # that a word can be queued ahead
SHOWN_PAST = 14
# not what greets everyone who opens the site; an editor can still queue such a word
UNSUITED_LABELS = Q(kind=Label.Kind.CONNOTATION) | Q(name__in=["vulgar", "of genitals"])
UNSUITED_TOPICS = ["sexuality"]


def tonight(told: dt.date | None = None) -> dt.date:
    """The night it is for a visitor: the one their browser told, if it is that anywhere on earth now
    (nobody is to see the words to come), else the one in UTC."""
    since_dusk = timezone.now().astimezone(dt.UTC) - dt.timedelta(hours=DUSK_HOUR)
    first, last = ((since_dusk + dt.timedelta(hours=offset)).date() for offset in (-12, 14))
    return told if told and first <= told <= last else since_dusk.date()


def _candidates():
    """Words of the standard language that are ready to be shown."""
    meanings = Gloss.objects.filter(part_of_speech__entry=OuterRef("pk"))
    unsuited = meanings.filter(Q(labels__in=Label.objects.filter(UNSUITED_LABELS)) | Q(tags__name__in=UNSUITED_TOPICS))
    return Entry.objects.filter(
        Exists(meanings), ~Exists(unsuited), kind=Entry.Kind.WORD, needs_review=False, varieties=None)


def _pick(day: dt.date) -> Entry | None:
    lately = WordOfDay.objects.filter(date__gt=day - REST).values("entry")  # with those queued
    return (_candidates().exclude(pk__in=lately).order_by("?").first()
            or _candidates().order_by("?").first())


def word_of_the_day(day: dt.date) -> Entry | None:
    """The word of a day, picked now if there is none yet. None: no word is fit to be shown."""
    entry_id = WordOfDay.objects.filter(date=day).values_list("entry", flat=True).first()
    if entry_id is None:
        entry = _pick(day)
        if entry is None:
            return None
        try:
            with transaction.atomic():
                WordOfDay.objects.create(date=day, entry=entry)
        except IntegrityError:
            pass  # another visit was first: its word is the one
        entry_id = WordOfDay.objects.filter(date=day).values_list("entry", flat=True).first()
    return entry_queryset().filter(pk=entry_id).first()


def _check_day(day: dt.date, today: dt.date) -> None:
    if day < today:
        raise ValidationFailed("This day is over. Choose today or a day to come.")
    if day > today + FARTHEST:
        raise ValidationFailed("Choose a day within the next two years.")


def queue_word(day: dt.date, entry_id: int, *, today: dt.date, user) -> None:
    """Make a word the word of a day, instead of another if that day has one."""
    _check_day(day, today)
    entry = Entry.objects.filter(pk=entry_id).first()
    if entry is None:
        raise EntryGone("This entry has been deleted in the meantime.")
    if entry.kind != Entry.Kind.WORD:
        raise ValidationFailed("Only words can be the word of the day, not affixes.")
    WordOfDay.objects.update_or_create(date=day, defaults={"entry": entry, "queued": True, "queued_by": user})


def unqueue_word(day: dt.date, *, today: dt.date) -> None:
    """Leave a day to chance again. Today gets another word at the next visit."""
    _check_day(day, today)
    WordOfDay.objects.filter(date=day).delete()


def serialize_days(day: dt.date) -> dict:
    """Today, the days to come that have a word, and the last few."""
    word_of_the_day(day)
    rows = [*WordOfDay.objects.filter(date__gte=day).order_by("date"),
            *WordOfDay.objects.filter(date__lt=day).order_by("-date")[:SHOWN_PAST]]
    entries = {e.pk: e for e in entry_queryset().filter(pk__in={r.entry_id for r in rows})}
    numbers = homonym_numbers({e.headword for e in entries.values()})
    days = [{"date": r.date, "queued": r.queued, "word": link_summary(entries[r.entry_id], numbers)} for r in rows]
    return {
        "today": day,
        "upcoming": [d for d in days if d["date"] >= day],
        "past": [d for d in days if d["date"] < day],
    }


def sentence_of_the_day(day: dt.date) -> dict | None:
    """An example sentence with its translation: the next one each day, all of them in turn."""
    # (examples of affixes show how they form a word: “meditei → trameditei”)
    sentences = (Example.objects.filter(text__contains=" ", gloss__part_of_speech__entry__kind=Entry.Kind.WORD)
                 .exclude(translation="").exclude(text__contains="→")
                 .exclude(gloss__part_of_speech__entry__needs_review=True).order_by("id"))
    count = sentences.count()
    if not count:
        return None
    # (steps of more than one: those of one entry have numbers next to each other)
    example = sentences.select_related("gloss__part_of_speech__entry")[day.toordinal() * _stride(count) % count]
    entry = example.gloss.part_of_speech.entry
    return {"text": example.text, "translation": example.translation, "entry_id": entry.pk, "headword": entry.headword}


def _stride(count: int) -> int:
    """A step that comes to every one of them before any comes again: prime, and no factor of their number."""
    return next((p for p in (37, 41, 43, 47, 53) if count % p), 1)
