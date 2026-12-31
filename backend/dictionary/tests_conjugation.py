"""Conjugation: the Grammar page's paradigms and examples, and the editors' answers on hard cases."""

from io import StringIO

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from . import paradigms
from .conjugation import PERSONS, conjugate, regular_formed_stems, with_prefix
from .inflection import Withheld
from .models import Entry, EtymologyLink, PartOfSpeech
from .tests import SignedInEditor


def sections(headword, **grammar):
    """{section: “its forms in order”}"""
    return {s["name"]: " ".join("/".join(f) for f in s["forms"].values()) for s in conjugate(headword, **grammar)["sections"]}


class ActiveTests(SimpleTestCase):
    def test_basic(self):
        found = sections("cemetei")
        self.assertEqual(found, {
            "present": "cememi cemesi cemeti cemawa cemama cemata cemanti",
            "intentional": "cemsemi cemsesi cemseti cemsawa cemsama cemsata cemsanti",
            "optative": "cemjēmi cemjēsi cemjēti cemjēwa cemjēma cemjēta cemjēnti",
            "imperative": "ceme cemata",
            "present_participle": "cemants cemantī cemant",
            "past_participle": "cemelas cemelā cemelam",
        })

    def test_endings_right_after_the_stem(self):
        found = sections("dawatei")
        self.assertEqual(found["present"], "dawami dawasi dawati dawāwa dawāma dawāta dawānti")
        self.assertEqual(found["imperative"], "dawa dawāta")
        self.assertEqual(found["present_participle"], "dawānts dawāntī dawānt")
        self.assertEqual(found["past_participle"], "dawalas dawalā dawalam")
        self.assertTrue(found["intentional"].startswith("dawasemi "))

    def test_voiced_plosives_before_t(self):
        found = sections("suktei", irregular={"stem": "sug"})
        self.assertEqual(found["present"], "sugmi sugsi sukti sugwa sugma sukta sugnti")
        self.assertEqual(found["imperative"], "sug sukta")
        self.assertEqual(sections("steftei", irregular={"stem": "steb"})["present"].split()[1:3], ["stebsi", "stefti"])


class StativeTests(SimpleTestCase):
    def test_regular(self):
        found = sections("magusei", stative=True)
        self.assertEqual(found["present"], "maga magas mage magwe magme makte magre")
        self.assertEqual(found["present_participle"], "magunts maguntī magunt")
        self.assertEqual(found["past_participle"], "magūl magūl magul")
        self.assertNotIn("imperative", found)
        self.assertTrue(found["intentional"].startswith("magsemi "))

    def test_stem_in_w(self):
        found = sections("nēmūsei", stative=True)
        self.assertEqual(found["present"], "nēmwa nēmwas nēmwe nēmuwe nēmume nēmute nēmure")
        self.assertEqual(found["past_participle"].split()[0], "nēmwūl")

    def test_plural_stem(self):
        given = {"stem": "waid", "plural_stem": "wid"}
        self.assertEqual(sections("waidusei", stative=True, irregular=given)["present"], "waida waidas waide widwe widme witte widre")


class StativePastTests(SimpleTestCase):
    def test_stem_of_its_own(self):
        found = sections("staitei", stative_past=True, irregular={"past_stem": "sta"})
        self.assertEqual(found["past"], "stā stas stai stawe stame state stare")
        self.assertEqual(found["present"].split()[2], "staiti")

    def test_the_verbs_stem(self):
        self.assertEqual(sections("gnitei", stative_past=True, irregular={"stem": "gnj"})["past"].split()[0], "gnja")

    def test_only_when_marked(self):
        self.assertNotIn("past", sections("staitei", irregular={"past_stem": "sta"}))


class IrregularTests(SimpleTestCase):
    def test_withheld(self):
        for headword, grammar, reason in (
            ("butei", {"stative": True}, "doesn't end in -usei"),
            ("annusei", {}, "not marked as stative"),
        ):
            with self.assertRaisesRegex(Withheld, reason) as caught:
                conjugate(headword, **grammar)
            self.assertTrue(caught.exception.review, headword)
        self.assertEqual(sections("lūsei", stative=True, irregular={"stem": "luw"})["present"].split()[0], "luwa")

    def test_single_forms(self):
        given = {"verb_forms": {"present": {"1sg": ["cemi", "cemim"], "2sg": []}}}
        self.assertTrue(sections("cemetei", irregular=given)["present"].startswith("cemi/cemim  cemeti"))

    def test_participle_stems(self):
        stems = {"present_participle_stem": "ja", "past_participle_stem": "i"}
        found = sections("eitei", irregular=stems)
        self.assertEqual((found["present_participle"], found["past_participle"]), ("jants jantī jant", "ilas ilā ilam"))
        self.assertEqual(found["present"], sections("eitei")["present"])
        self.assertEqual(sections("kmeitei", irregular=with_prefix("km", stems))["past_participle"], "kmilas kmilā kmilam")
        self.assertEqual(sections("fjeitei", irregular=with_prefix("fj", stems))["present_participle"], "fijants fijantī fijant")
        for headword, stative, regular in [("cemetei", False, ["cems", "cemjē", "cema", "ceme"]), ("dawatei", False, ["dawas", "dawajē", "dawā", "dawa"]),
                                           ("magusei", True, ["mags", "magjē", "mag", "mag"]), ("butei", True, [])]:
            self.assertEqual(list(regular_formed_stems(headword, stative, None).values()), regular)

    def test_mood_stems(self):
        stems = {"intentional_stem": "gams", "optative_stem": "gamjē"}
        found, regular = sections("cemetei", irregular=stems), sections("cemetei")
        self.assertEqual(found["intentional"], regular["intentional"].replace("cem", "gam"))
        self.assertEqual(found["optative"], regular["optative"].replace("cem", "gam"))
        self.assertEqual({k: v for k, v in found.items() if k not in ("intentional", "optative")},
                         {k: v for k, v in regular.items() if k not in ("intentional", "optative")})
        self.assertEqual(sections("cemetei", irregular={"intentional_stem": "cems", "optative_stem": "cemjē"}), regular)
        self.assertTrue(sections("kmcemetei", irregular=with_prefix("km", stems))["optative"].startswith("kmgamjēmi "))
        # also of a verb whose present has to be given
        given = {"verb_forms": {"present": {p: ["x"] for p in PERSONS}}, "optative_stem": "bujē"}
        self.assertTrue(sections("butei", stative=True, irregular=given)["optative"].startswith("bujēmi "))

    def test_all_forms_given(self):
        present = {p: [f"b{i}"] for i, p in enumerate(PERSONS)}
        given = {"verb_forms": {"present": present, "imperative": {"2sg": ["bu"]}}}
        self.assertEqual(sections("butei", stative=True, irregular=given), {"present": "b0 b1 b2 b3 b4 b5 b6", "imperative": "bu"})
        with self.assertRaises(Withheld):
            conjugate("butei", stative=True, irregular={"verb_forms": {"present": {"1sg": ["esmi"]}}})


class CompoundTests(TestCase):
    def verb(self, headword, base=None, **fields):
        entry = Entry.objects.create(headword=headword)
        if base:
            EtymologyLink.objects.create(from_entry=entry, to_entry=base.entry)
        return PartOfSpeech.objects.create(entry=entry, pos="verb", **fields)

    def past(self, p):
        p = PartOfSpeech.objects.select_related("entry").get(pk=p.pk)
        self.assertEqual(p.inflection, paradigms.table_of(p))  # what is stored is up to date
        return next((s["forms"]["1sg"] for s in p.inflection.get("sections", ()) if s["name"] == "past"), None)

    def test_like_the_verb_it_is_formed_from(self):
        base = self.verb("staitei", stative_past=True, irregular={"past_stem": "sta"})
        compound = self.verb("fistaitei", base, stative_past=True)
        further = self.verb("enfistaitei", compound, stative_past=True)
        self.assertEqual([self.past(p) for p in (compound, further)], [["fistā"], ["enfistā"]])
        base.irregular = {"past_stem": "stō"}
        base.save()
        self.assertEqual([self.past(p) for p in (compound, further)], [["fistōa"], ["enfistōa"]])
        self.assertEqual(paradigms.refresh_all(), 0)
        paradigms.RULES, rules = "others", paradigms.RULES
        self.addCleanup(setattr, paradigms, "RULES", rules)
        self.assertEqual((paradigms.refresh_all(), paradigms.refresh_all()), (3, 0))

    def test_review(self):
        base = self.verb("butei", transitivity="stative")
        self.assertEqual(paradigms.mark_for_review(["noun"]), [])
        self.assertEqual(paradigms.mark_for_review(["verb"]), [base.entry])
        base.entry.refresh_from_db()
        self.assertIn("• Conjugation: “butei”", base.entry.review_note)

    def test_report(self):
        self.verb("cemetei")
        out = StringIO()
        call_command("inflection_report", words=["cemetei"], stdout=out)
        self.assertRegex(out.getvalue(), r"present +cememi, cemesi")


class ApiTests(SignedInEditor, TestCase):
    def post(self, url, data):
        r = self.client.post(url, data, content_type="application/json")
        self.assertIn(r.status_code, (200, 201), r.content)
        return r.json()

    def save(self, headword, links=(), **pos):
        pos = {"pos": "verb", "glosses": [{"text": "stand", "first_period": "classical"}], **pos}
        return self.post("/api/entries", {"headword": headword, "parts_of_speech": [pos], "etymology_link_ids": list(links)})

    def test_saved_and_previewed(self):
        entry = self.save("staitei", stative_past=True, irregular={"past_stem": "sta·", "verb_forms": {
            "present": {"1sg": ["stámi"]}, "imperative": {"1sg": ["no"]}}})
        pos = entry["parts_of_speech"][0]
        self.assertEqual(pos["irregular"], {"past_stem": "sta", "verb_forms": {"present": {"1sg": ["stāmi"]}}})
        self.assertTrue(pos["stative_past"])
        found = {s["name"]: s["forms"] for s in pos["inflection"]["sections"]}
        self.assertEqual((found["present"]["1sg"], found["past"]["1sg"]), (["stāmi"], ["stā"]))

        ask = {"headword": "fistaitei", "pos": "verb", "stative_past": True}
        self.assertEqual(self.post("/api/inflection/preview", ask)["like"], "")
        found = self.post("/api/inflection/preview", {**ask, "derived_from": [entry["id"]]})
        self.assertEqual(found["like"], "staitei")
        self.assertEqual(found["inflection"]["sections"][0]["forms"]["1sg"], ["fistāmi"])
        # saved with its etymology: the same
        saved = self.save("fistaitei", [entry["id"]], stative_past=True)["parts_of_speech"][0]
        self.assertEqual(saved["inflection"], found["inflection"])

    def test_only_verbs_have_a_stative_past(self):
        self.assertFalse(self.save("weidas", pos="noun", stative_past=True)["parts_of_speech"][0]["stative_past"])
