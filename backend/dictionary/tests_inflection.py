"""Declension: the Grammar page's paradigms and examples, and the editors' answers on hard cases."""

from importlib import import_module
from io import StringIO

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings

from . import paradigms
from .inflection import PLURAL, Withheld, automatic_stems, comparative, decline, inflect, join, stem_warning
from .models import Entry, InflectedForm, PartOfSpeech, Revision
from .tests import SignedInEditor


def forms(headword, gender, stem, given="", plural_stem="", *, pos="noun", number="", table=0):
    """{number: “nominative accusative genitive dative”} of one of the word's tables."""
    found = decline(headword, pos, gender, stem, number, {"stem": given, "plural_stem": plural_stem})["tables"][table]
    return {n: " ".join(f.values()) for n, f in found["numbers"].items()}


class JoinTests(SimpleTestCase):
    def test_semivowels(self):
        for stem, ending, word in [
            ("bruw", "s", "brūs"), ("bruw", "m", "brūm"), ("bruw", "es", "bruwes"), ("bruw", "i", "bruwi"),
            ("caw", "s", "caus"), ("caw", "m", "caum"), ("caw", "es", "cawes"),
            ("saqai", "m", "saqaim"), ("saqai", "es", "saqajes"), ("saqai", "ām", "saqajām"),
            ("cīw", "as", "cīwas"), ("cīw", "jās", "cijujās"), ("raidj", "jās", "raidijās"),
            ("frij", "as", "frijas"), ("frij", "jās", "frījās"),
            ("kna", "ī", "knaji"), ("kna", "jām", "knajām"), ("aw", "jām", "aujām"),
            ("kmē", "ei", "kmei"), ("kmē", "jām", "kmējām"), ("elja", "aus", "eljaus"), ("elja", "au", "eljau"),
        ]:
            with self.subTest(stem=stem, ending=ending):
                self.assertEqual(join(stem, ending), word)

    def test_the_rest_of_the_stem_is_left_alone(self):
        self.assertEqual(join("juwnk", "as"), "juwnkas")


class DeclensionTests(SimpleTestCase):
    maxDiff = None

    def test_a_stems(self):
        self.assertEqual(forms("weidas", "masculine", "a-stem"), {
            "singular": "weidas weidam weides weidei", "plural": "weidai weidams weidām weidamas"})
        self.assertEqual(forms("waisā", "feminine", "a-stem"), {
            "singular": "waisā waisām waisās waisai", "plural": "waisās waisāms waisām waisāmas"})
        self.assertEqual(forms("jugam", "neuter", "a-stem"), {
            "singular": "jugam jugam juges jugei", "plural": "jugā jugā jugās jugai"})

    def test_i_stems(self):
        plain = {"singular": "gentis gentim genteis gentei", "plural": "gentī gentims gentjām gentimas"}
        for gender in ("feminine", "masculine", "masc/fem", "variable"):
            self.assertEqual(forms("gentis", gender, "i-stem"), plain)
        self.assertEqual(forms("qanī", "feminine", "i-stem"), {
            "singular": "qanī qanīm qanīs qanjai", "plural": "qanjās qanjāms qanjām qanjāmas"})
        self.assertEqual(forms("mari", "neuter", "i-stem"), {
            "singular": "mari mari mareis marei", "plural": "marī marī marīs marjai"})
        self.assertEqual(forms("awis", "masculine", "i-stem")["plural"], "awī awims aujām awimas")

    def test_i_stem_after_a_vowel(self):
        self.assertEqual(forms("knais", "feminine", "i-stem", "knaj"), {
            "singular": "knais knaim knajeis knajei", "plural": "knaji knaims knajām knaimas"})
        self.assertEqual(forms("drais", "masculine", "i-stem"), {  # no j noted: -ei- is -i-
            "singular": "drais draim drais drai", "plural": "draji draims drajām draimas"})
        self.assertEqual(forms("kmeis", "feminine", "i-stem", "kmē"), {
            "singular": "kmeis kmeim kmeis kmei", "plural": "kmēji kmeims kmējām kmeimas"})

    def test_u_stem_after_a_vowel(self):
        self.assertEqual(forms("jaus", "masculine", "u-stem"), {
            "singular": "jaus jaum jaus jau", "plural": "jawu jaums jawām jaumas"})
        self.assertEqual(forms("kmaus", "", "u-stem", pos="adjective", table=1)["singular"], "kmau kmau kmaus kmau")

    def test_u_stems(self):
        self.assertEqual(forms("magus", "masculine", "u-stem"), {
            "singular": "magus magum magaus magau", "plural": "magū magums magwām magumas"})
        self.assertEqual(forms("ferqū", "feminine", "u-stem"), {
            "singular": "ferqū ferqūm ferqūs ferqwai", "plural": "ferqwās ferqwāms ferqwām ferqwāmas"})
        self.assertEqual(forms("aidu", "neuter", "u-stem"), {
            "singular": "aidu aidu aidaus aidau", "plural": "aidū aidū aidūs aidwai"})

    def test_consonant_stems(self):
        self.assertEqual(forms("fatār", "masculine", "cons stem"), {
            "singular": "fatār fatarm fatares fatari", "plural": "fatares fatarms fatarām fatarmas"})
        self.assertEqual(forms("brūs", "feminine", "cons stem", "bruw"), {
            "singular": "brūs brūm bruwes bruwi", "plural": "bruwes brūms bruwām brūmas"})
        self.assertEqual(forms("saqāi", "masculine", "cons stem"), {
            "singular": "saqāi saqaim saqajes saqaji", "plural": "saqajes saqaims saqajām saqaimas"})

    def test_shortened_stems(self):
        for headword, stem in [("mūs", "mus"), ("līnīn", "līnin"), ("krūs", "kruw"), ("sūs", "sū"),
                               ("gāns", "gans"), ("sūr", "sūr")]:
            with self.subTest(headword=headword):
                self.assertIn("singular", forms(headword, "masculine", "cons stem", stem))

    def test_neuter_consonant_stems(self):
        self.assertEqual(forms("nebas", "neuter", "cons stem"), {"both": "nebas nebas nebases nebasi"})
        self.assertEqual(forms("wadar", "neuter", "cons stem", "wadar", "wadan"), {
            "singular": "wadar wadar wadares wadari", "plural": "wadan wadan wadanes wadani"})

    def test_plural_only(self):
        self.assertEqual(forms("esanes", "masculine", "cons stem", number=PLURAL),
                         {"plural": "esanes esanms esanām esanmas"})
        self.assertEqual(forms("aisbergai", "masculine", "a-stem", number=PLURAL),
                         {"plural": "aisbergai aisbergams aisbergām aisbergamas"})
        # a feminine plural in -ī is one of those in -is
        self.assertEqual(forms("gentī", "feminine", "i-stem", number=PLURAL), {"plural": "gentī gentims gentjām gentimas"})
        self.assertEqual(forms("qanjās", "feminine", "i-stem", number=PLURAL),
                         {"plural": "qanjās qanjāms qanjām qanjāmas"})

    def test_genders_shown(self):
        def genders(*args, **kwargs):
            return [t["gender"] for t in decline(*args, **kwargs)["tables"]]

        self.assertEqual(genders("rasnas", "noun", "variable", "a-stem"), ["masculine", "feminine"])
        self.assertEqual(genders("urajas", "noun", "masc/fem", "a-stem"), ["masculine", "feminine"])
        self.assertEqual(genders("albis", "noun", "masc/fem", "i-stem"), ["masc/fem"])
        self.assertEqual(genders("welas", "adjective", "", "a-stem"), ["masculine", "feminine", "neuter"])
        self.assertEqual(genders("dubus", "adjective", "", "u-stem"), ["masc/fem", "neuter"])
        self.assertEqual(genders("alnas", "pronoun", "variable", "a-stem"), ["masculine", "feminine", "neuter"])

    def test_consonant_stem_adjectives(self):
        dwitan = {"pos": "adjective"}
        self.assertEqual(forms("dwitān", "", "cons stem", **dwitan)["singular"], "dwitān dwitanm dwitanes dwitani")
        self.assertEqual(forms("dwitān", "", "cons stem", table=1, **dwitan), {"both": "dwitan dwitan dwitanes dwitani"})
        participle = {"pos": "adjective"}
        self.assertEqual(forms("seqnts", "", "cons stem", **participle)["singular"], "seqnts seqntm seqntes seqnti")
        self.assertEqual(forms("seqnts", "", "cons stem", table=1, **participle)["singular"], "seqntī seqntīm seqntīs seqntjai")
        self.assertEqual(forms("seqnts", "", "cons stem", table=2, **participle)["both"], "seqnt seqnt seqntes seqnti")

    def test_genders_with_a_declension_of_their_own(self):
        def tables(headword, gender, stem_type, pos="determiner", number="", **irregular):
            found = decline(headword, pos, gender, stem_type, number, irregular)["tables"]
            return {t["gender"]: {n: " ".join(f.values()) for n, f in t["numbers"].items()} for t in found}

        faus = {"masculine": {"singular": "faus faum fawes fawi", "plural": "fawes faums fawām faumas"},
                "feminine": {"singular": "fawā fawām fawās fawai", "plural": "fawās fawāms fawām fawāmas"},
                "neuter": {"both": "fau fau fawes fawi"}}
        for gender in ("", "variable"):  # a determiner has no gender of its own, whether that is noted or not
            self.assertEqual(tables("faus", gender, "cons stem", stem="faw", by_gender={"feminine": {"stem_type": "a-stem"}}), faus)
        self.assertEqual(list(tables("faus", "", "cons stem", stem="faw")), ["masc/fem", "neuter"])
        plural = tables("fawes", "", "cons stem", number=PLURAL, by_gender={"feminine": {"stem_type": "a-stem"}})
        self.assertEqual(plural["feminine"], {"plural": "fawās fawāms fawām fawāmas"})

        # a stem alone keeps the endings; one for each number
        found = tables("welas", "", "a-stem", "adjective", by_gender={"feminine": {"stem": "wal"}, "neuter": {"plural_stem": "wol"}})
        self.assertEqual(found["masculine"]["singular"], "welas welam weles welei")
        self.assertEqual(found["feminine"]["plural"], "walās walāms walām walāmas")
        self.assertEqual(found["neuter"], {"singular": "welam welam weles welei", "plural": "wolā wolā wolās wolai"})
        # feminine i-stems are in -ī if they are said to be i-stems, though the word is one
        found = tables("klafnis", "", "i-stem", "adjective", by_gender={"feminine": {"stem_type": "i-stem"}})
        self.assertEqual(found["feminine"]["singular"], "klafnī klafnīm klafnīs klafnjai")
        # nouns for people, and participles that aren't declined like others
        found = tables("wittār", "variable", "cons stem", "noun", by_gender={"feminine": {"stem_type": "i-stem", "stem": "wittr"}})
        self.assertEqual({g: t["singular"].split()[0] for g, t in found.items()}, {"masculine": "wittār", "feminine": "wittrī"})
        found = tables("seqnts", "", "cons stem", "adjective", by_gender={"feminine": {"stem_type": "a-stem"}})
        self.assertEqual(found["feminine"]["singular"].split()[0], "seqntā")
        # it counts for nothing in a word of one gender
        self.assertEqual(tables("weidas", "masculine", "a-stem", "noun", by_gender={"feminine": {"stem": "x"}}),
                         tables("weidas", "masculine", "a-stem", "noun"))
        with self.assertRaisesMessage(Withheld, "feminine stem fa-"):
            tables("faus", "", "cons stem", stem="faw", by_gender={"feminine": {"stem": "fa"}})

    def test_comparatives(self):
        for stem, kind, form in [("wel", "a-stem", "weljās"), ("klafn", "i-stem", "klafnijās"), ("dub", "u-stem", "dubujās"),
                                 ("raidj", "a-stem", "raidijās"), ("cīw", "a-stem", "cijujās"),
                                 ("neqman", "cons stem", "neqmanjās")]:
            self.assertEqual(comparative(stem, kind)[0], form)
        found = decline("welas", "adjective", "", "a-stem")["comparative"]
        self.assertEqual(found["form"], "weljās")
        self.assertEqual(list(found["tables"][0]["numbers"]["singular"].values()), ["weljās", "weljasm", "weljases", "weljasi"])
        self.assertEqual(found["tables"][1]["numbers"]["both"]["nominative"], "weljas")


class WithheldTests(SimpleTestCase):
    def reason(self, *args, review):
        with self.assertRaises(Withheld) as caught:
            decline(*args)
        self.assertEqual(caught.exception.review, review, caught.exception.reason)
        return caught.exception.reason

    def test_not_enough_information(self):
        self.reason("weidas", "noun", "masculine", "", review=False)
        self.reason("gadas", "noun", "", "a-stem", review=False)
        self.reason("druwides luttus", "noun", "masculine", "u-stem", review=False)
        self.reason("cemetei", "verb", "", "", review=False)

    def test_to_review(self):
        self.reason("attā", "noun", "masculine", "a-stem", review=True)
        self.reason("strgān", "noun", "masc/fem", "a-stem", review=True)
        self.reason("erlas", "noun", "masculine", "cons stem", review=True)
        self.reason("nerwjas", "noun", "masculine", "a-stem", review=True)
        self.reason("eljaus", "noun", "neuter", "u-stem", review=True)  # neuters are in -u
        self.assertIn("always plural", self.reason("esanes", "noun", "masculine", "cons stem", review=True))


class ReportTests(TestCase):
    def test_report(self):
        for headword, stem in [("fatār", "cons stem"), ("kelmān", ""), ("esanes", "cons stem")]:
            entry = Entry.objects.create(headword=headword)
            PartOfSpeech.objects.create(entry=entry, pos="noun", gender="masculine", stem=stem)
        out = StringIO()
        call_command("inflection_report", stdout=out)
        self.assertIn("1 have tables, 1 to review, 1 without enough information", out.getvalue())
        out = StringIO()
        call_command("inflection_report", words=["fatār"], stdout=out)
        self.assertIn("fatār, fatarm, fatares, fatari", out.getvalue())


class IrregularTests(SimpleTestCase):
    def cells(self, *args, table=0, **kwargs):
        return inflect(*args, **kwargs)["tables"][table]["numbers"]

    def test_stems_are_taken_at_their_word(self):
        with self.assertRaises(Withheld):
            inflect("freus", "noun", "masculine", "a-stem")
        cells = self.cells("freus", "noun", "masculine", "a-stem", irregular={"stem": "frew"})
        self.assertEqual((cells["singular"]["nominative"], cells["singular"]["genitive"]), (["freus"], ["frewes"]))
        cells = self.cells("wadar", "noun", "neuter", "cons stem", irregular={"stem": "wadar", "plural_stem": "wadan"})
        self.assertEqual(cells["plural"]["dative"], ["wadani"])

    def test_a_stem_for_a_word_with_only_its_nominative_irregular(self):
        with self.assertRaises(Withheld):
            inflect("qi", "pronoun", "variable", "i-stem")
        cells = self.cells("qi", "pronoun", "variable", "i-stem", irregular={"stem": "q"})
        self.assertEqual({n: " ".join(f for forms in c.values() for f in forms) for n, c in cells.items()}, {
            "singular": "qi qim qeis qei", "plural": "qī qims qjām qimas"})

    def test_single_forms(self):
        cells = self.cells("weidas", "noun", "masculine", "a-stem", irregular={
            "forms": {"masculine": {"singular": {"genitive": ["weides", "weidas"], "dative": []}}}})
        self.assertEqual(cells["singular"], {
            "nominative": ["weidas"], "accusative": ["weidam"], "genitive": ["weides", "weidas"], "dative": []})
        self.assertEqual(cells["plural"]["nominative"], ["weidai"])

    def test_a_plural_form_splits_a_shared_column(self):
        cells = self.cells("krfas", "noun", "neuter", "cons stem", irregular={
            "stem": "krfas", "forms": {"neuter": {"plural": {"nominative": ["krefsā"]}}}})
        self.assertEqual(set(cells), {"singular", "plural"})
        self.assertEqual((cells["singular"]["nominative"], cells["plural"]["nominative"]), (["krfas"], ["krefsā"]))

    def test_forms_for_masculine_and_feminine_once_they_differ(self):
        found = inflect("faus", "determiner", "", "cons stem", irregular={
            "stem": "faw", "by_gender": {"feminine": {"stem_type": "a-stem"}},
            "forms": {"masc/fem": {"singular": {"dative": ["x"]}}}})["tables"]
        self.assertEqual([(t["gender"], t["numbers"].get("singular", {}).get("dative")) for t in found],
                         [("masculine", ["x"]), ("feminine", ["fawai"]), ("neuter", None)])

    def test_a_form_for_both_numbers(self):
        both = {"neuter": {"both": {"dative": ["x"]}}}
        cells = self.cells("nebas", "noun", "neuter", "cons stem", irregular={"stem": "nebas", "forms": both})
        self.assertEqual(cells["both"]["dative"], ["x"])
        cells = self.cells("wadar", "noun", "neuter", "cons stem",
                           irregular={"stem": "wadar", "plural_stem": "wadan", "forms": both})
        self.assertEqual({n: c["dative"] for n, c in cells.items()}, {"singular": ["x"], "plural": ["x"]})

    def test_automatic_stems(self):
        for headword, stem in [("fatār", "fatar"), ("bāgs", "bāg"), ("saqāi", "saqai"), ("tumās", "tumas"), ("wadar", "wadar"),
                               ("crāwān", "crāwan"), ("nakts", "nakt")]:
            self.assertEqual(automatic_stems(headword, "masculine")[0], stem)
        self.assertEqual(automatic_stems("esanes", "masculine", PLURAL), ("esan", ""))
        self.assertEqual(automatic_stems("lāwar", "neuter"), ("lāwar", "lāwan"))
        self.assertEqual(automatic_stems("nebas", "neuter"), ("nebas", ""))
        self.assertEqual(self.cells("lāwar", "noun", "neuter", "cons stem")["plural"]["genitive"], ["lāwanes"])
        # one that is given counts for both numbers
        self.assertEqual(set(self.cells("agmar", "noun", "neuter", "cons stem", irregular={"stem": "agmar"})), {"both"})

    def test_warnings(self):
        self.assertEqual(stem_warning("fatār", "cons stem", "", {"stem": "fatar"}), "")
        self.assertIn("always plural", stem_warning("esanes", "cons stem", "", {"stem": "esan"}))
        self.assertEqual(stem_warning("esanes", "cons stem", PLURAL, {"stem": "esan"}), "")
        self.assertIn("Is it right", stem_warning("kengetarīgs", "cons stem", "", {"stem": "kengatarīg"}))

    def test_all_forms_given(self):
        forms = {"nominative": ["sī"], "accusative": ["sīm"], "genitive": ["sīs"], "dative": ["sai"]}
        given = {"forms": {"feminine": {"singular": forms}}}
        self.assertEqual(self.cells("sī", "pronoun", "feminine", "", irregular=given), {"singular": forms})
        del forms["dative"]
        with self.assertRaises(Withheld):
            inflect("sī", "pronoun", "feminine", "", irregular=given)

    def test_personal_pronouns(self):
        shared = {"nominative": ["mī"], "accusative": ["me"], "dative": ["mai"]}
        given = {"forms": {"": {"both": {**shared, "genitive": ["mēn"]}}, "neuter": {"both": {"genitive": ["men"]}}}, "possessive": "mēn"}
        found = inflect("mī", "pronoun", "", "", irregular=given)
        self.assertTrue(found["personal"])
        self.assertEqual(found["tables"], [
            {"gender": "", "numbers": {"both": shared}},
            {"gender": "masc/fem", "numbers": {"both": {"genitive": ["mēn"]}}},
            {"gender": "neuter", "numbers": {"both": {"genitive": ["men"]}}}])
        possessive = found["possessive"]
        self.assertEqual(possessive["form"], "mēn")
        self.assertEqual(possessive["tables"], inflect("mēn", "determiner", "variable", "cons stem")["tables"])
        self.assertEqual([t["gender"] for t in possessive["tables"]], ["masc/fem", "neuter"])
        self.assertEqual(possessive["tables"][0]["numbers"]["singular"]["genitive"], ["menes"])
        found = inflect("mī", "pronoun", "", "", irregular={**given, "possessive_stem": "mēn"})
        self.assertEqual(found["possessive"]["tables"][0]["numbers"]["singular"]["genitive"], ["mēnes"])

    def test_personal_pronouns_with_forms_for_one_number(self):
        forms = {"nominative": ["wī"], "accusative": ["wi"], "genitive": ["urām", "uram"], "dative": ["uwe"]}
        found = inflect("wī", "pronoun", "", "", "plural", {"forms": {"": {"plural": forms}}})
        self.assertEqual(found, {"personal": True, "tables": [{"gender": "", "numbers": {"both": forms}}]})
        del forms["dative"]
        with self.assertRaises(Withheld):
            inflect("wī", "pronoun", "", "", "plural", {"forms": {"": {"plural": forms}}})

    def test_other_pronouns_are_not_personal(self):
        self.assertNotIn("personal", inflect("alnas", "pronoun", "variable", "a-stem"))

    def test_numerals(self):
        with self.assertRaises(Withheld) as caught:
            inflect("trīs", "numeral", "", "")
        self.assertFalse(caught.exception.review)
        found = inflect("dwai", "numeral", "variable", "a-stem", irregular={"genders": {"feminine": ["dwās"], "neuter": ["dwā"]}})
        self.assertEqual(found, {"tables": [], "genders": {"masculine": ["dwai"], "feminine": ["dwās"], "neuter": ["dwā"]}})

    def test_comparatives(self):
        def found(irregular):
            return inflect("welas", "adjective", "", "a-stem", irregular=irregular)["comparatives"]

        self.assertEqual([c["form"] for c in found({})], ["weljās"])
        self.assertEqual(found({"comparatives": []}), [])
        both = found({"comparatives": ["weljās", "badjās"]})
        self.assertEqual([c["form"] for c in both], ["weljās", "badjās"])
        self.assertEqual(both[1]["tables"][0]["numbers"]["singular"]["accusative"], ["badjasm"])


class StoredTests(TestCase):
    def pos(self, headword="fatār", stem="cons stem", **fields):
        return PartOfSpeech.objects.create(
            entry=Entry.objects.create(headword=headword), **{"pos": "noun", "gender": "masculine", "stem": stem, **fields})

    def genitive(self, pos):
        return paradigms.table_of(pos)["tables"][0]["numbers"]["singular"]["genitive"]

    def test_kept_with_the_word(self):
        pos = PartOfSpeech.objects.select_related("entry").get(pk=self.pos().pk)
        self.assertEqual(pos.inflection["tables"][0]["numbers"]["singular"]["genitive"], ["fatares"])
        self.assertEqual(pos.inflection["stems"], {"stem": "fatar"})
        with self.assertNumQueries(0):
            self.genitive(pos)
        self.assertEqual(paradigms.refresh_all(), 0)

    def test_old_notes_count_for_nothing(self):
        pos = self.pos(inflection_notes="fatr·")
        self.assertEqual((pos.irregular, self.genitive(pos)), (None, ["fatares"]))

    def test_stems_shown(self):
        self.assertEqual(self.pos("wadar", gender="neuter").inflection["stems"], {"stem": "wadar", "plural_stem": "wadan"})
        self.assertEqual(self.pos("kmeis", "i-stem", irregular={"stem": "kmē"}).inflection["stems"], {"stem": "kmē"})
        self.assertEqual(self.pos("weidas", "a-stem").inflection["stems"], {})

    def test_renamed_elsewhere(self):
        pos = self.pos("weidas", "a-stem")
        Entry.objects.filter(pk=pos.entry_id).update(headword="basas")
        pos = PartOfSpeech.objects.select_related("entry").get(pk=pos.pk)
        self.assertEqual(self.genitive(pos), ["bases"])  # though what is stored is old
        self.assertEqual(paradigms.refresh_all(), 1)
        pos.refresh_from_db()
        self.assertEqual(pos.inflection["tables"][0]["numbers"]["singular"]["genitive"], ["bases"])

    def test_changed_rules(self):
        self.pos()
        rules, paradigms.RULES = paradigms.RULES, "others"
        self.addCleanup(setattr, paradigms, "RULES", rules)
        self.assertEqual((paradigms.refresh_all(), paradigms.refresh_all()), (1, 0))

    def test_mark_for_review(self):
        good, bad = self.pos().entry, self.pos("strgān", "a-stem").entry
        Entry.objects.filter(pk=bad.pk).update(review_note="Check the date")
        self.assertEqual(paradigms.mark_for_review(), [bad])
        self.assertEqual(paradigms.mark_for_review(), [])
        good.refresh_from_db()
        bad.refresh_from_db()
        self.assertFalse(good.needs_review)
        self.assertTrue(bad.needs_review)
        self.assertRegex(bad.review_note, "^Check the date\n• Declension: ")


@override_settings(GARINA_REQUIRE_2FA=False)
class InflectionApiTests(SignedInEditor, TestCase):
    def save(self, headword="fatār", entry=None, **pos):
        pos = {"pos": "noun", "gender": "masculine", "stem": "cons stem",
               "glosses": [{"text": "father", "first_period": "classical"}], **pos}
        data = {"headword": headword, "parts_of_speech": [pos]}
        if entry:
            pos["id"] = entry["parts_of_speech"][0]["id"]
            r = self.client.put(f"/api/entries/{entry['id']}", data, content_type="application/json")
        else:
            r = self.client.post("/api/entries", data, content_type="application/json")
        self.assertIn(r.status_code, (200, 201), r.content)
        return r.json()

    def genitive(self, entry):
        return entry["parts_of_speech"][0]["inflection"]["tables"][0]["numbers"]["singular"]["genitive"]

    def test_saved_with_the_entry(self):
        entry = self.save()
        self.assertEqual(self.genitive(entry), ["fatares"])
        self.assertNotIn("inflection", Revision.objects.first().snapshot["parts_of_speech"][0])
        self.assertEqual(self.genitive(self.save("brātār", entry)), ["brātares"])

    def test_old_notes_are_for_editors_to_read(self):
        entry = self.save(inflection_notes="new")
        self.assertEqual(entry["parts_of_speech"][0]["inflection_notes"], "")
        PartOfSpeech.objects.update(inflection_notes="fatar·")
        self.assertEqual(self.save(entry=entry, inflection_notes="new")["parts_of_speech"][0]["inflection_notes"], "fatar·")
        self.client.logout()
        pos = self.client.get(f"/api/entries/{entry['id']}").json()["parts_of_speech"][0]
        self.assertEqual((pos["inflection_notes"], pos["stems"]), ("", {"stem": "fatar"}))

    def test_irregular_forms(self):
        entry = self.save(irregular={"stem": "fátar·", "forms": {"masculine": {"singular": {"genitive": ["fatrés"]}}}})
        self.assertEqual(entry["parts_of_speech"][0]["irregular"]["stem"], "fātar")
        self.assertEqual(self.genitive(entry), ["fatrēs"])
        self.assertEqual(self.genitive(self.save(entry=entry)), ["fatrēs"])  # not sent: left alone

    def test_declension_by_gender(self):
        irregular = {"stem": "faw", "by_gender": {"feminine": {"stem_type": "a-stem", "stem": "fáw·"}, "neuter": {"stem": " "}}}
        pos = self.save("faus", pos="determiner", gender="", irregular=irregular)["parts_of_speech"][0]
        self.assertEqual(pos["irregular"], {"stem": "faw", "by_gender": {"feminine": {"stem_type": "a-stem", "stem": "fāw"}}})
        self.assertEqual([t["gender"] for t in pos["inflection"]["tables"]], ["masculine", "feminine", "neuter"])
        found = self.preview(headword="faus", pos="determiner", gender="", irregular=irregular)
        self.assertEqual(found["regular"]["tables"], pos["inflection"]["tables"])

    def test_numeral(self):
        pos = self.save("dwai", pos="numeral", stem="", irregular={"genders": {"feminine": ["dwās"], "neuter": ["dwá"]}})["parts_of_speech"][0]
        self.assertEqual(pos["irregular"], {"genders": {"feminine": ["dwās"], "neuter": ["dwā"]}})
        self.assertEqual(pos["inflection"]["genders"]["masculine"], ["dwai"])

    def test_plural_only(self):
        found = self.save("esanes", number="plural")["parts_of_speech"][0]["inflection"]["tables"]
        self.assertEqual(list(found[0]["numbers"]), ["plural"])

    def test_reason_is_for_editors(self):
        entry = self.save("esanes")
        self.assertIn("always plural", entry["parts_of_speech"][0]["inflection_withheld"])
        self.client.logout()
        pos = self.client.get(f"/api/entries/{entry['id']}").json()["parts_of_speech"][0]
        self.assertEqual((pos["inflection"], pos["inflection_withheld"]), (None, ""))

    def preview(self, **data):
        r = self.client.post("/api/inflection/preview", {"pos": "noun", "gender": "masculine", "stem": "cons stem", **data},
                             content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def test_preview(self):
        found = self.preview(headword="fatār")
        self.assertEqual((found["withheld"], found["automatic"]), ("", {"stem": "fatar"}))
        found = self.preview(headword="fatār", irregular={"stem": "fatar", "forms": {"masculine": {"singular": {"genitive": ["fatrēs"]}}}})
        genitive = [found[k]["tables"][0]["numbers"]["singular"]["genitive"] for k in ("inflection", "regular")]
        self.assertEqual(genitive, [["fatrēs"], ["fatares"]])
        self.assertEqual(Entry.objects.count(), 0)

    def test_preview_tells_a_strange_word_from_an_incomplete_entry(self):
        for fields, review in [({}, True), ({"irregular": {"stem": "q"}}, False), ({"gender": ""}, False)]:
            with self.subTest(fields=fields):
                found = self.preview(**{"headword": "qi", "pos": "pronoun", "gender": "variable", "stem": "i-stem", **fields})
                self.assertEqual(found["review"], review)

    def test_preview_is_for_editors(self):
        self.client.logout()
        r = self.client.post("/api/inflection/preview", {"headword": "fatār"}, content_type="application/json")
        self.assertEqual(r.status_code, 401)


class OldNotesTests(SimpleTestCase):
    """How the migration read the old notes on irregular forms."""

    def test_read(self):
        read = import_module("dictionary.migrations.0029_notes_on_forms").read
        for headword, stem_type, notes, found in [
            ("fatār", "cons stem", "fatar·", {"stem": "fatar"}), ("wadar", "cons stem", "wadar·\r\nwadan· (pl)", {"stem": "wadar", "plural_stem": "wadan"}),
            ("sāwāl", "cons stem", "sāwal·\nsaul· (compound)", {"stem": "sāwal"}), ("brūs", "cons stem", "bruw·\nbrūwā (du)", {"stem": "bruw"}),
            ("ainas", "a-stem", "ainā (f), ainam (n)", {}), ("suktei", "", "sug·", {"stem": "sug"}),
            ("wātis", "i-stem", "wātī", None), ("kengetarīgs", "cons stem", "kengatarīg·", None), ("tradātei", "", "trada·; tradē·", None),
        ]:
            with self.subTest(headword):
                self.assertEqual(read(headword, stem_type, notes), found)
        self.assertEqual(read("-ān", "cons stem", "-an·", affix=True), {"stem": "an"})
        self.assertEqual(read("-l", "cons stem", "-l· | -n· (pl)", affix=True), {"stem": "l", "plural_stem": "n"})
        self.assertIsNone(read("-is", "", "i-stem", affix=True))


class SearchTests(SignedInEditor, TestCase):
    def word(self, headword, meaning="thing", **pos):
        r = self.client.post("/api/entries", {"headword": headword, "parts_of_speech": [
            {"pos": "noun", **pos, "glosses": [{"text": meaning, "first_period": "classical"}]}]}, content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def find(self, q, **params):
        return [(e["headword"], {m["form"]: m["labels"] for m in e["inflected"]})
                for e in self.client.get("/api/entries", {"q": q, **params}).json()["items"]]

    def test_nouns(self):
        self.word("wadar", gender="neuter", stem="cons stem")
        self.assertEqual(self.find("wadanes"), [("wadar", {"wadanes": ["genitive plural"]})])
        self.assertEqual(self.find("uadanes")[0][0], "wadar")
        self.assertEqual(self.find("wadane"), [])  # only whole forms
        self.assertEqual(self.find("wadar"), [("wadar", {})])

    def test_long_vowels_and_spellings(self):
        self.word("fatis", gender="masculine", stem="i-stem")
        self.assertEqual(self.find("patjām"), [("fatis", {"fatjām": ["genitive plural"]})])
        self.word("waisā", gender="feminine", stem="a-stem")
        self.assertEqual(self.find("waisam")[0][1].keys(), {"waisām"})

    def test_verbs(self):
        self.word("staitei", pos="verb", stative_past=True, irregular={"past_stem": "sta"})
        self.assertEqual(self.find("stame"), [("staitei", {"stame": ["stative past, 1st person plural exclusive"]})])
        self.assertEqual(self.find("staintes"), [("staitei", {"staintes": [
            "present participle, genitive singular masculine", "present participle, nominative plural masculine",
            "present participle, genitive neuter"]})])
        self.assertEqual(self.find("stailai")[0][0], "staitei")

    def test_adjectives_and_numerals(self):
        self.word("welas", pos="adjective", stem="a-stem", irregular={"comparatives": ["weljās", "badjās"]})
        self.assertEqual(self.find("badjasm")[0][0], "welas")
        self.word("dwai", pos="numeral", irregular={"genders": {"feminine": ["dwās"], "neuter": ["dwā"]}})
        self.assertEqual(self.find("dwās"), [("dwai", {"dwās": ["feminine"]})])

    def test_personal_pronouns(self):
        entry = self.word("mī", pos="pronoun", irregular={"possessive": " mēn ", "forms": {"": {
            "both": {"nominative": ["mī"], "accusative": ["me"], "genitive": ["mēn"], "dative": ["mai"]}},
            "neuter": {"both": {"genitive": ["men"]}}}})
        inflection = entry["parts_of_speech"][0]["inflection"]
        self.assertEqual((inflection["personal"], inflection["possessive"]["form"]), (True, "mēn"))
        self.assertEqual(self.find("mai"), [("mī", {"mai": ["dative"]})])
        self.assertEqual(self.find("menes")[0][1]["menes"][0], "possessive, genitive singular masculine or feminine")
        self.assertIn("possessive determiner", self.find("mēn")[0][1]["mēn"])
        self.assertIn("genitive masculine or feminine", self.find("mēn")[0][1]["mēn"])
        self.assertIn("genitive neuter", self.find("men")[0][1]["men"])

    def test_order(self):
        self.word("wadar", gender="neuter", stem="cons stem")
        self.word("wadanestis", gender="feminine", stem="i-stem")
        self.word("kalam", "wadanes", gender="neuter", stem="a-stem")
        self.word("wadanes", pos="adverb")
        self.assertEqual([w for w, _ in self.find("wadanes")], ["wadanes", "kalam", "wadar", "wadanestis"])

    def exact(self, q, **params):
        r = self.client.get("/api/words/exact", {"q": q, **params})
        self.assertEqual(r.status_code, 200, r.content)
        return [(e["headword"], [m["form"] for m in e["inflected"]]) for e in r.json()]

    def test_exact_words(self):
        self.word("wadar", "wadanestis", gender="neuter", stem="cons stem")
        self.word("wadanestis", gender="feminine", stem="i-stem")
        self.assertEqual(self.exact("wadar"), [("wadar", [])])
        self.assertEqual(self.exact("Wadanes"), [("wadar", ["wadanes"])])
        self.assertEqual(self.exact("wadanestis"), [("wadanestis", [])])  # not by a meaning
        for q in ("wada", "wadane", "thing", "", " ", "-"):
            with self.subTest(q):
                self.assertEqual(self.exact(q), [])
        self.word("wadanes", pos="adverb")
        self.assertEqual(self.exact("wadanes"), [("wadanes", []), ("wadar", ["wadanes"])])

    def test_exact_words_by_other_forms(self):
        for headword, forms in [("bāgs", ["bagas", "bāks"]), ("a", ["ak"]), ("kalam", [])]:
            r = self.client.post("/api/entries", {"headword": headword, "forms": forms, "parts_of_speech": [
                {"pos": "adverb", "glosses": [{"text": "thing", "first_period": "classical"}]}]}, content_type="application/json")
            self.assertEqual(r.status_code, 201, r.content)
        for q, found in [("bagas", ["bāgs"]), ("bāks", ["bāgs"]), ("baks", []), ("A", ["a"]), ("ak", ["a"]), ("ag", [])]:
            with self.subTest(q):
                self.assertEqual([w for w, _ in self.exact(q)], found)

    def test_exact_words_have_the_same_long_vowels(self):
        self.word("waisā", gender="feminine", stem="a-stem")
        self.assertEqual(self.exact("waisā"), [("waisā", [])])
        self.assertEqual(self.exact("waisá"), [("waisā", [])])
        self.assertEqual(self.exact("waisa"), [])
        self.assertEqual(self.exact("waisām"), [("waisā", ["waisām"])])
        self.assertEqual(self.exact("waisam"), [])
        self.assertEqual(self.exact("uaisám"), [])
        self.assertEqual(self.exact("uaisám", respelled=True), [("waisā", ["waisām"])])

    def test_kept_up_to_date(self):
        entry = self.word("fatār", gender="masculine", stem="cons stem")
        pos = PartOfSpeech.objects.get(entry=entry["id"])
        pos.irregular = {"stem": "fatr"}
        pos.save()
        self.assertEqual((self.find("fatares"), len(self.find("fatres"))), ([], 1))
        InflectedForm.objects.all().delete()
        rules, paradigms.RULES = paradigms.RULES, "others"
        self.addCleanup(setattr, paradigms, "RULES", rules)
        paradigms.refresh_all()
        self.assertEqual(len(self.find("fatres")), 1)
        pos.entry.delete()
        self.assertEqual(InflectedForm.objects.count(), 0)
