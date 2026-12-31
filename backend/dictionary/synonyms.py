"""Synonyms: entries with the same meaning, found by glosses with the same text.

Two entries are synonyms when one of their glosses reads the same, ignoring case, spacing and a
final full stop (“stream, brook, small river”). Entries spelled the same are left out (those are
homonyms, shown as such), as are a word and an affix with the same gloss.

They are linked in pairs (Entry.synonyms) or by a group (WordGroup), in which every word is a
synonym of every other. A pair that a group covers is not kept as well.

Words under “See also” are linked the same way: in pairs (Entry.see_also_entries) or by a group with
that relation. What is linked so is not suggested as synonyms, even with the same gloss: an editor
decided where it belongs.
"""

import re
import unicodedata
from collections import defaultdict
from itertools import combinations

from django.db.models import Count
from django.utils import timezone

from .models import Entry, Gloss, WordGroup
from .text import without_marks

MAX_GROUP = 200  # words in one group
# where the pairs of each relation are
PAIRS = {WordGroup.Relation.SYNONYM: "synonyms", WordGroup.Relation.SEE_ALSO: "see_also_entries"}


def gloss_key(text: str) -> str:
    text = unicodedata.normalize("NFC", without_marks(text)).lower()
    text = re.sub(r"\s*,\s*", ", ", re.sub(r"\s+", " ", text))
    return text.strip().rstrip(".;").strip()


def _by_meaning(glosses) -> dict[str, set[int]]:
    found = defaultdict(set)
    for entry_id, text in glosses:
        key = gloss_key(text)
        if key:
            found[key].add(entry_id)
    return found


def find_clusters() -> list[tuple[str, set[int]]]:
    """(gloss text, ids of the entries with it), where at least two are spelled differently.
    Words and affixes are kept apart."""
    entries = {pk: (headword, kind) for pk, headword, kind in Entry.objects.values_list("pk", "headword", "kind")}
    clusters = []
    for meaning, ids in _by_meaning(Gloss.objects.values_list("part_of_speech__entry_id", "text")).items():
        for kind in Entry.Kind.values:
            same = {pk for pk in ids if entries[pk][1] == kind}
            if len({entries[pk][0] for pk in same}) > 1:
                clusters.append((meaning, same))
    return clusters


def pairs_in(ids, headwords: dict[int, str]) -> set[tuple[int, int]]:
    """Every (lower id, higher id) of synonyms among these; homonyms are not each other's."""
    return {(a, b) for a, b in combinations(sorted(ids), 2) if headwords[a] != headwords[b]}


def touch(ids) -> None:
    """These entries changed too: someone editing one must not save an old version over it."""
    Entry.objects.filter(pk__in=ids).update(updated_at=timezone.now())


def members(group_ids) -> set[int]:
    """The ids of all entries in these groups."""
    return set(WordGroup.entries.through.objects.filter(wordgroup_id__in=group_ids)
               .values_list("entry_id", flat=True))


def drop_covered_pairs(group_ids) -> None:
    """Unlink the pairs that these groups make superfluous: those of the same relation."""
    for group_id, relation in WordGroup.objects.filter(pk__in=list(group_ids)).values_list("pk", "relation"):
        Pair = getattr(Entry, PAIRS[relation]).through
        ids = members([group_id])
        headwords = dict(Entry.objects.filter(pk__in=ids).values_list("pk", "headword"))
        Pair.objects.filter(pk__in=[
            pk for pk, a, b in Pair.objects.filter(from_entry__in=ids, to_entry__in=ids)
            .values_list("pk", "from_entry_id", "to_entry_id")
            if headwords[a] != headwords[b]  # a group doesn't link homonyms
        ]).delete()


def delete_small_groups() -> None:
    """A word alone is no group: delete the groups left with fewer than two."""
    small = WordGroup.objects.annotate(size=Count("entries")).filter(size__lt=2)
    WordGroup.objects.filter(pk__in=list(small.values_list("pk", flat=True))).delete()


def meaning_rank(text: str, query: str) -> int | None:
    """How well a meaning fits what is searched for: 0, one of its parts is just that (“river” in
    “stream, river”; “to go” for “go”); 1, it has it as a word; 2, a word starts with it; None, not
    at all."""
    key, query = gloss_key(text), gloss_key(query).removeprefix("to ")
    if not query:
        return None
    if query in {part.strip().removeprefix("to ") for part in re.split("[,;]", key)}:
        return 0
    if query not in key:  # most don't: no need for a closer look
        return None
    if re.search(rf"(?<!\w){re.escape(query)}(?!\w)", key):
        return 1
    return 2 if re.search(rf"(?<!\w){re.escape(query)}", key) else None


def with_meaning(query: str, *, exclude=(), limit: int = 12) -> list[tuple[int, str]]:
    """(entry id, the gloss that fits, with its emoji) for this meaning, the best first."""
    if len(query.strip()) < 2:
        return []
    best = {}
    for entry_id, headword, text, emoji in Gloss.objects.exclude(part_of_speech__entry__in=list(exclude)).values_list(
            "part_of_speech__entry_id", "part_of_speech__entry__headword", "text", "emoji"):
        rank = meaning_rank(text, query)
        if rank is not None:
            found = (rank, len(text), headword, entry_id, f"{emoji} {text}".strip())
            best[entry_id] = min(found, best.get(entry_id, found))
    return [(entry_id, gloss) for *_, entry_id, gloss in sorted(best.values())[:limit]]


def groups_for(entry_ids, query: str, *, relation: str = WordGroup.Relation.SYNONYM, limit: int = 6) -> list[WordGroup]:
    """Groups with this meaning, or with one of these entries, the best first."""
    entry_ids = set(entry_ids)
    found = []
    for group in WordGroup.objects.filter(relation=relation).prefetch_related("entries"):
        rank = meaning_rank(group.meaning, query) if len(query.strip()) > 1 else None
        has_entry = any(e.pk in entry_ids for e in group.entries.all())
        if rank is not None or has_entry:
            # just this meaning, then a word spelled so, then the rest
            found.append((0 if rank == 0 else 1 if has_entry else 1 + rank, group.meaning, group.pk, group))
    return [group for *_, group in sorted(found, key=lambda f: f[:3])[:limit]]


def groups_meaning(texts: list[str], *, kind: str = "word") -> list[WordGroup]:
    """Synonym groups of words (or affixes) whose meaning reads the same as one of ``texts``."""
    keys = {gloss_key(t) for t in texts} - {""}
    ids = [pk for pk, meaning in WordGroup.objects.filter(relation=WordGroup.Relation.SYNONYM)
           .values_list("pk", "meaning") if gloss_key(meaning) in keys]
    return list(WordGroup.objects.filter(pk__in=ids, entries__kind=kind).distinct().prefetch_related("entries"))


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
