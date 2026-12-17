"""Synonyms: entries with the same meaning, found by glosses with the same text.

Two entries are synonyms when one of their glosses reads the same, ignoring case, spacing and a
final full stop (“stream, brook, small river”). Entries spelled the same are left out (those are
homonyms, shown as such), as are a word and an affix with the same gloss.
"""

import re
import unicodedata
from collections import defaultdict
from itertools import combinations

from .models import Entry, Gloss


def gloss_key(text: str) -> str:
    text = unicodedata.normalize("NFC", text or "").lower()
    text = re.sub(r"\s*,\s*", ", ", re.sub(r"\s+", " ", text))
    return text.strip().rstrip(".;").strip()


def _by_meaning(glosses) -> dict[str, set[int]]:
    found = defaultdict(set)
    for entry_id, text in glosses:
        key = gloss_key(text)
        if key:
            found[key].add(entry_id)
    return found


def find_pairs() -> dict[tuple[int, int], list[str]]:
    """(entry id, entry id) → the gloss texts they share, for every pair of synonyms."""
    rows = Gloss.objects.values_list("part_of_speech__entry_id", "text")
    entries = {pk: (headword, kind) for pk, headword, kind in Entry.objects.values_list("pk", "headword", "kind")}
    pairs: dict[tuple[int, int], list[str]] = defaultdict(list)
    for meaning, ids in _by_meaning(rows).items():
        for a, b in combinations(sorted(ids), 2):
            if entries[a][0] != entries[b][0] and entries[a][1] == entries[b][1]:
                pairs[(a, b)].append(meaning)
    return pairs


def suggest(texts: list[str], *, kind: str = "word", headword: str = "", exclude_id: int | None = None):
    """Entries with a gloss that reads the same as one of ``texts`` (for the editor)."""
    keys = {gloss_key(t) for t in texts} - {""}
    if not keys:
        return []
    ids = {entry_id for entry_id, text in Gloss.objects.filter(text__isnull=False)
           .values_list("part_of_speech__entry_id", "text") if gloss_key(text) in keys}
    found = Entry.objects.filter(pk__in=ids, kind=kind).exclude(headword=headword)
    if exclude_id:
        found = found.exclude(pk=exclude_id)
    return list(found.order_by("headword", "pk"))
