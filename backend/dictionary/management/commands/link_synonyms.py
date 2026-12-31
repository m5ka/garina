"""Link entries as synonyms where they share a meaning: a gloss with the same text.

    manage.py link_synonyms            # add the links, then report
    manage.py link_synonyms --dry-run  # only report what would be linked
    manage.py link_synonyms --convert  # link nothing new, only make groups of words already linked

Three or more words with the same gloss become a synonym group (or join the one there is for that
meaning); two are linked as a pair. Pairs that a group covers are dropped, as it says the same.

With --convert, only words that are all linked to each other already are made into a group. Where a
link between two of them is missing, perhaps on purpose, the pairs are left as they are.

Words linked under “See also”, as a pair or in a group, are not made synonyms as well: an editor
decided they belong there.

Otherwise this only adds: links made by hand stay, and nothing is unlinked. A link removed in the
editor comes back if the two entries still share a gloss when this is run again.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from dictionary.models import Entry, WordGroup
from dictionary.synonyms import drop_covered_pairs, find_clusters, gloss_key, pairs_in, touch

MEANING_LENGTH = WordGroup._meta.get_field("meaning").max_length


class Command(BaseCommand):
    help = "Link entries that share a gloss as synonyms."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Report only; change nothing.")
        parser.add_argument("--convert", action="store_true",
                            help="Link nothing new: only make groups of words that are all linked to each other.")
        parser.add_argument("--show", type=int, default=15, help="How many new links and groups to list (default 15).")

    @transaction.atomic
    def handle(self, *args, dry_run=False, convert=False, show=15, **options):
        names = dict(Entry.objects.values_list("pk", "headword"))
        Pair = Entry.synonyms.through
        linked = {(a, b) for a, b in Pair.objects.values_list("from_entry_id", "to_entry_id") if a < b}
        # [group or None, meaning, ids now, ids to be]
        groups = []
        See = Entry.see_also_entries.through
        see_also = {(a, b) for a, b in See.objects.values_list("from_entry_id", "to_entry_id") if a < b}
        for g in WordGroup.objects.prefetch_related("entries"):
            ids = {e.pk for e in g.entries.all()}
            if g.relation == WordGroup.Relation.SEE_ALSO:
                see_also |= pairs_in(ids, names)
                continue
            groups.append([g, g.meaning, ids, set(ids)])
            linked |= pairs_in(ids, names)

        clusters = find_clusters()
        meanings = {}  # pair → the first gloss it shares
        for meaning, ids in clusters:
            for pair in pairs_in(ids, names):
                meanings.setdefault(pair, meaning)

        # the largest first: a smaller one within it needs no group of its own
        for meaning, ids in sorted(clusters, key=lambda c: (-len(c[1]), c[0])):
            if len({names[pk] for pk in ids}) < 3 or any(ids <= g[3] for g in groups):
                continue
            if pairs_in(ids, names) & see_also:
                continue  # a group would link these too: the others are linked in pairs
            if convert and not pairs_in(ids, names) <= linked:
                continue
            label = meaning[:MEANING_LENGTH].strip()
            same = [g for g in groups if gloss_key(g[1]) == gloss_key(label) and g[3] & ids
                    and (not convert or g[3] <= ids)]
            if same:
                max(same, key=lambda g: len(g[3] & ids))[3].update(ids)
            else:
                groups.append([None, label, set(), set(ids)])
        changed = [g for g in groups if g[2] != g[3]]
        covered = set().union(*(pairs_in(g[3], names) for g in groups))
        new = {} if convert else {p: m for p, m in meanings.items() if p not in linked | covered | see_also}

        self.stdout.write(f"{len(meanings)} pairs of entries share a gloss; {len(linked & set(meanings))} already linked.")
        for group, meaning, before, after in sorted(changed, key=lambda g: g[1])[:show]:
            words = ", ".join(sorted(names[pk] for pk in after - before))
            self.stdout.write(f"  “{meaning}”: " + (f"+ {words}" if group else words))
        if len(changed) > show:
            self.stdout.write(f"  … and {len(changed) - show} more groups")
        for (a, b), meaning in sorted(new.items(), key=lambda kv: (names[kv[0][0]], names[kv[0][1]]))[:show]:
            self.stdout.write(f"  {names[a]} ~ {names[b]}: “{meaning}”")
        if len(new) > show:
            self.stdout.write(f"  … and {len(new) - show} more pairs")

        made = sum(g[0] is None for g in changed)
        summary = f"{len(new)} pairs, make {made} groups and add to {len(changed) - made}"
        if dry_run:
            self.stdout.write(f"Would link {summary} (dry run: nothing changed).")
            return
        Pair.objects.bulk_create(
            [Pair(from_entry_id=a, to_entry_id=b) for a, b in new]
            + [Pair(from_entry_id=b, to_entry_id=a) for a, b in new],  # both ways: symmetrical
            ignore_conflicts=True,
        )
        for row in changed:
            group, meaning, before, after = row
            row[0] = group = group or WordGroup.objects.create(meaning=meaning)
            group.entries.add(*(after - before))
        touch({pk for g in changed for pk in g[3]} | {pk for pair in new for pk in pair})
        drop_covered_pairs([g[0].pk for g in groups])
        self.stdout.write(self.style.SUCCESS(
            f"Linked {len(new)} pairs of synonyms, made {made} groups and added to {len(changed) - made}."))
