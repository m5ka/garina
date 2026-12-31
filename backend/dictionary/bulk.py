"""Adding a tag (topic) to many words at once: the Topics page and `manage.py tag_words`."""

import re
from collections import defaultdict

from django.db import transaction
from django.utils import timezone

from .models import Entry, Gloss, Revision, Tag
from .services import _json_safe, entry_queryset, serialize_entry
from .spelling import classical, f_for_p
from .text import normalise

MAX_WORDS = 5000


def parse_word_list(text: str) -> list[str]:
    """One word per line (commas and semicolons also separate); blank lines and # comments skipped."""
    words = []
    for line in (text or "").splitlines():
        if line.lstrip().startswith("#"):
            continue
        for part in re.split(r"[,;\t]", line):
            word = part.strip()
            if word and word not in words:
                words.append(word)
    return words


def match_words(words: list[str]) -> dict:
    """Find the entries of pasted headwords: exactly, or ignoring accents and case if that leaves
    one spelling (several: “ambiguous”, left out). Homonyms all match.
    → {found: {word: [entry ids]}, unaccented: [{word, headword}], missing, ambiguous}"""
    exact, loose = defaultdict(list), defaultdict(set)
    for pk, headword in Entry.objects.values_list("pk", "headword"):
        exact[headword.strip()].append(pk)
        loose[normalise(headword)].add(headword.strip())

    found, unaccented, missing, ambiguous = {}, [], [], []
    for word in words:
        ids = next((exact[w] for w in (word, word.lower(), classical(word), classical(word.lower()), f_for_p(word), f_for_p(word.lower())) if w in exact), None)
        if not ids:
            spellings = loose.get(normalise(word)) or loose.get(normalise(f_for_p(word)), set())
            if len(spellings) > 1:
                ambiguous.append(word)  # several accented spellings: don't guess
                continue
            if spellings:
                spelling = next(iter(spellings))
                ids = exact[spelling]
                unaccented.append({"word": word, "headword": spelling})
        if ids:
            found[word] = ids
        else:
            missing.append(word)
    return {"found": found, "unaccented": unaccented, "missing": missing, "ambiguous": ambiguous}


def tag_words(tag: Tag, words: list[str], *, apply: bool, user=None, skip=()) -> dict:
    """Find the words' entries and add the tag to each top-level meaning (sub-senses keep theirs).

    Words are matched by exact headword first; failing that, ignoring accents and case if that
    leaves one spelling. Homonyms are all tagged. With apply=False nothing changes: the result is the
    preview, whose `to_confirm` lists the meanings of homonyms and of words with several meanings,
    for the editor to untick; their ids go in `skip`. Only adds: running it again changes nothing.
    """
    match = match_words(words)
    found, missing, ambiguous = match["found"], match["missing"], match["ambiguous"]

    entry_ids = {pk for ids in found.values() for pk in ids}
    glosses = list(
        Gloss.objects.filter(part_of_speech__entry_id__in=entry_ids, parent__isnull=True)
        .order_by("part_of_speech__order", "order", "id")
        .values_list("pk", "part_of_speech__entry_id", "text")
    )
    tagged = set(tag.glosses.filter(pk__in=[g for g, _, _ in glosses]).values_list("pk", flat=True))
    skip = set(skip)
    new = [(g, e) for g, e, _ in glosses if g not in tagged and g not in skip]
    meanings = defaultdict(list)
    for g, e, text in glosses:
        meanings[e].append({"id": g, "text": text, "tagged": g in tagged})
    homonym_ids = {pk for ids in found.values() if len(ids) > 1 for pk in ids}
    headwords = dict(Entry.objects.filter(pk__in=entry_ids).values_list("pk", "headword"))
    changed = sorted({e for _, e in new})

    if apply and new:
        with transaction.atomic():
            Gloss.tags.through.objects.bulk_create(
                [Gloss.tags.through(gloss_id=g, tag_id=tag.pk) for g, _ in new], ignore_conflicts=True
            )
            # Anyone with one of these open in the editor gets the usual "changed meanwhile" warning.
            Entry.objects.filter(pk__in=changed).update(updated_at=timezone.now())
            for entry in entry_queryset().filter(pk__in=changed):
                Revision.objects.create(
                    entry=entry, headword=entry.headword, user=user, action="updated",
                    snapshot=_json_safe(serialize_entry(entry, editor=True, tables=False)),
                )

    return {
        "tag": tag.name,
        "applied": apply,
        "words": len(words),
        "words_found": len(found),
        "entries": len(entry_ids),
        "meanings_to_tag": len(new),
        "entries_to_change": len(changed),
        "already_tagged": len(tagged),
        "skipped": len(skip & {g for g, _, _ in glosses} - tagged),
        "missing": missing,
        "ambiguous": ambiguous,
        "unaccented": match["unaccented"],
        "homonyms": [w for w, ids in found.items() if len(ids) > 1],
        # Entries whose meanings are offered as checkboxes before applying.
        "to_confirm": sorted(
            ({"id": e, "headword": headwords[e], "homonym": e in homonym_ids, "meanings": m}
             for e, m in meanings.items() if len(m) > 1 or e in homonym_ids),
            key=lambda row: (normalise(row["headword"]), row["id"]),
        ),
    }
