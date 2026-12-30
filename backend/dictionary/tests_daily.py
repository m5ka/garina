import datetime as dt
from unittest.mock import patch

from django.test import TestCase, override_settings

from dictionary import daily
from dictionary.models import Entry, Example, Gloss, Label, WordOfDay
from dictionary.tests import SignedInEditor

DAY = dt.date(2027, 3, 1)


def on(day):
    return patch("dictionary.daily.tonight", return_value=day)


@override_settings(GARINA_REQUIRE_2FA=False)
class WordOfDayTests(SignedInEditor, TestCase):
    def word(self):
        return self.client.get("/api/home").json()["word"]

    def put(self, day, entry_id):
        return self.client.put(f"/api/word-of-the-day/{day}", {"entry_id": entry_id}, content_type="application/json")

    def test_picks_by_itself_and_keeps_the_word_all_day(self):
        with on(DAY):
            self.assertIsNone(self.word())  # an empty dictionary
            for w in ("abāl", "bāgs", "qān"):
                self.make(w, "")
            first = self.word()
            self.make("wadrā", "")
            self.assertEqual({self.word()["id"] for _ in range(5)}, {first["id"]})
        self.assertFalse(WordOfDay.objects.get(date=DAY).queued)

    def test_changes_at_dusk_where_the_visitor_is(self):
        for w in ("abāl", "bāgs", "qān"):
            self.make(w, "")

        def ask(night):
            return self.client.get("/api/home", {"night": night} if night else {}).json()["word"]["id"]

        def at(*time):
            return patch("django.utils.timezone.now", return_value=dt.datetime(2027, 3, *time, tzinfo=dt.UTC))

        with at(2, 9):  # past dusk in New Zealand, not yet in Europe
            before, after = ask("2027-03-01"), ask("2027-03-02")
            self.assertNotEqual(before, after)
            self.assertEqual(ask(None), before)  # as in UTC
            self.assertEqual(ask("2027-03-03"), before)  # night nowhere yet: not told
            self.assertEqual(ask("2020-01-01"), before)
        with at(2, 17, 59):
            self.assertEqual(ask(None), before)
        with at(2, 18):
            self.assertEqual((ask(None), ask("2027-03-02"), ask("2027-03-01")), (after, after, before))
        self.assertEqual(WordOfDay.objects.count(), 2)

    def test_no_word_comes_again_while_there_are_others(self):
        words = {self.make(w, "")["id"] for w in ("abāl", "bāgs", "qān")}
        seen = []
        for i in range(4):
            with on(DAY + dt.timedelta(days=i)):
                seen.append(self.word()["id"])
        self.assertEqual(set(seen[:3]), words)
        self.assertIn(seen[3], words)  # all have been: it goes on all the same

    def test_leaves_out_what_is_not_fit(self):
        rude, review, affix = (self.make(w, "")["id"] for w in ("abāl", "bāgs", "-tis"))
        Gloss.objects.get(part_of_speech__entry=rude).labels.add(Label.objects.create(name="offensive", kind="connotation"))
        Entry.objects.filter(pk=review).update(needs_review=True)
        Entry.objects.filter(pk=affix).update(kind="affix")
        with on(DAY):
            self.assertIsNone(self.word())
            self.assertEqual(self.put(DAY, affix).status_code, 400)
            self.assertEqual(self.put(DAY, rude).status_code, 200)  # an editor may
            self.assertEqual(self.word()["id"], rude)

    def test_a_queued_word_has_its_day(self):
        a, b, c = (self.make(w, "")["id"] for w in ("abāl", "bāgs", "qān"))
        with on(DAY):
            later = DAY + dt.timedelta(days=1)
            r = self.put(later, a)
            self.assertEqual([(d["date"], d["queued"], d["word"]["id"]) for d in r.json()["upcoming"]][1:], [(str(later), True, a)])
            self.assertNotEqual(self.word()["id"], a)  # not spent before its day
            self.assertEqual(self.put(DAY - dt.timedelta(days=1), b).status_code, 400)
            self.assertEqual(self.put(DAY + dt.timedelta(days=4000), b).status_code, 400)
            self.assertEqual(self.put(later, 999999).status_code, 404)
            self.put(later, c)  # instead
        with on(later):
            self.assertEqual(self.word()["id"], c)
            days = self.client.get("/api/word-of-the-day").json()
            self.assertEqual([d["date"] for d in days["past"]], [str(DAY)])
            self.assertEqual(self.client.delete(f"/api/word-of-the-day/{DAY}").status_code, 400)
            r = self.client.delete(f"/api/word-of-the-day/{later}")
            self.assertFalse(r.json()["upcoming"][0]["queued"])

    def test_only_editors_queue(self):
        a = self.make("abāl", "")["id"]
        self.client.logout()
        self.assertEqual(self.put(DAY, a).status_code, 401)
        self.assertEqual(self.client.get("/api/word-of-the-day").status_code, 401)
        self.assertEqual(self.client.delete(f"/api/word-of-the-day/{DAY}").status_code, 401)

    def test_deleted_and_merged_words(self):
        a, b, into = (self.make(w, "")["id"] for w in ("abāl", "bāgs", "bāgs"))
        with on(DAY):
            self.put(DAY, b)
            r = self.client.post(f"/api/entries/{b}/merge", {"into": into}, content_type="application/json")
            self.assertEqual(r.status_code, 200, r.content)
            self.assertEqual(self.word()["id"], into)
            Entry.objects.get(pk=into).delete()
            self.assertEqual(self.word()["id"], a)

    def test_the_rest_of_the_homepage(self):
        entry = self.make("abāl", "")
        gloss = Gloss.objects.get(part_of_speech__entry=entry["id"])
        for i in range(37):
            Example.objects.create(gloss=gloss, text=f"sentence {i}", translation="t")
        Example.objects.create(gloss=gloss, text="not translated")
        Example.objects.create(gloss=gloss, text="meditei → trameditei", translation="to think → to wonder")
        seen = set()
        for i in range(37):
            seen.add(daily.sentence_of_the_day(DAY + dt.timedelta(days=i))["text"])
        self.assertEqual(len(seen), 37)  # each once before any comes again
        home = self.client.get("/api/home").json()
        self.assertEqual([r["headword"] for r in home["recent"]], ["abāl"])
        self.assertEqual((home["articles"], home["works"]), ([], []))

    def test_preview_of_the_dictionary(self):
        head = self.client.get("/api/share/head/section/dictionary").content.decode()
        self.assertIn("<title>Dictionary · Oderian dictionary</title>", head)
        self.assertIn('/dictionary" />', head)
