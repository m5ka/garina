"""Oderian typed in another spelling is stored in the classical one."""

from django.test import TestCase, override_settings

from .models import Entry, Language, Picture
from .spelling import classical, classical_forms
from .tests import SignedInEditor


class ClassicalTests(TestCase):
    def test_words(self):
        for typed, stored in [("pátar", "fātar"), ("Pa\u0301tar", "Fātar"), ("fātar", "fātar"), ("-{p,d}ám", "-{f,d}ām"),
                              ("ćhaj", "ćhaj"), ("wadjas", "wadjas"), ("", ""), (None, "")]:
            self.assertEqual(classical(typed), stored)

    def test_irregular_forms(self):
        self.assertEqual(classical_forms("pl. pátres, past pepar·, i-stem"), "pl. fātres, past fefar·, i-stem")


@override_settings(GARINA_REQUIRE_2FA=False)
class SpellingApiTests(SignedInEditor, TestCase):
    def word(self, headword, **over):
        gloss = {"text": over.pop("text", "thing"), "first_period": "classical", **over.pop("gloss", {})}
        pos = {"pos": "noun", "glosses": [gloss], **over.pop("pos", {})}
        r = self.client.post("/api/entries", {"headword": headword, "parts_of_speech": [pos], **over},
                             content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def test_oderian_fields(self):
        picture = Picture.objects.create(name="a", width=1, height=1, thumb_width=1, thumb_height=1)
        e = self.word("pátar", forms=["páter", "fātar"], pos={"inflection_notes": "pl. pátres"}, text="papa, père", gloss={
            "examples": [{"text": "Pátar esti", "translation": "papa is"}],
            "pictures": [{"id": picture.id, "caption": "**pátar**", "translation": "a papa"}]})
        g = e["parts_of_speech"][0]["glosses"][0]
        self.assertEqual((e["headword"], e["forms"]), ("fātar", ["fāter"]))
        self.assertEqual(e["parts_of_speech"][0]["inflection_notes"], "pl. fātres")
        self.assertEqual((g["text"], g["examples"][0]["text"], g["examples"][0]["translation"]), ("papa, père", "Fātar esti", "papa is"))
        self.assertEqual(g["pictures"][0]["caption"], "**fātar**")

    def test_untranslated_caption_is_kept(self):
        picture = Picture.objects.create(name="a", width=1, height=1, thumb_width=1, thumb_height=1)
        r = self.client.put(f"/api/pictures/{picture.id}", {"description": "A café, Paris"}, content_type="application/json")
        self.assertEqual(r.json()["description"], "A café, Paris")
        r = self.client.put(f"/api/pictures/{picture.id}", {"description": "pátar", "translation": "papa"}, content_type="application/json")
        self.assertEqual(r.json()["description"], "fātar")

    def test_etymology(self):
        Language.objects.get_or_create(name="latin")
        father = self.word("fātar")
        self.word("fart")
        self.word("fater")
        self.word("-fis", kind="affix")
        for typed, stored in [
            ('pátar "papa pátar" + -pis', 'fātar "papa pátar" + -fis'),
            ("p[á]tar + -pis; cf. pátar", "f[ā]tar + -fis; cf. fātar"),
            ("latin pater; pie *ph₂tḗr", "latin pater; pie *ph₂tḗr"),
            ("part of a compound, perhaps pátar", "part of a compound, perhaps pátar"),
            ("nopar + pátar", "nopar + fātar"),
        ]:
            self.assertEqual(self.word("x", etymology=typed)["etymology"], stored)
        e = self.word("y", etymology="perhaps from pátar, in part", etymology_link_ids=[father["id"]])
        self.assertEqual(e["etymology"], "perhaps from fātar, in part")
        r = self.client.post("/api/etymology/suggest", {"text": "from pátar"}, content_type="application/json")
        self.assertEqual([x["id"] for x in r.json()], [father["id"]])

    def test_links_in_markdown(self):
        father = self.word("fātar")["id"]
        text = f"[pátar](/entry/{father}), [the papa word](/entry/{father}), [pátar](https://a.example), pátar"
        fixed = text.replace("[pátar](/entry", "[fātar](/entry")
        e = self.word("x", notes=text)
        self.assertEqual(e["notes"], fixed)
        self.assertEqual(e["linked_words"], {str(father): ["fātar"]})
        r = self.client.post("/api/wiki/articles", {"title": "Papa", "body": text}, content_type="application/json").json()
        self.assertEqual((r["body"], r["linked_words"]), (fixed, {str(father): ["fātar"]}))

    def test_search_as_shown(self):
        self.word("fātar", forms=["fjuwas"])
        self.word("wādjas")
        self.word("kalam", text="pen, uia")

        def words(url="/api/entries", **params):
            data = self.client.get(url, params).json()
            return [i["headword"] for i in (data["items"] if "items" in data else data)]

        self.assertEqual(words(q="patar"), [])
        self.assertEqual(words(q="patar", respelled=True), ["fātar"])
        self.assertEqual(words(q="piuuas", respelled=True), ["fātar"])
        self.assertEqual(words(q="uádias", respelled=True), ["wādjas"])
        self.assertEqual(words(q="fen", respelled=True), [])  # meanings are English
        self.assertEqual(words(starts="pá"), ["fātar"])
        self.assertEqual(words(starts="uá", respelled=True), ["wādjas"])
        self.assertEqual(words(contains="dia", respelled=True), ["wādjas"])
        self.assertEqual(words("/api/lookup", q="pát"), ["fātar"])
        self.assertEqual(words("/api/lookup", q="uad"), [])
        self.assertEqual(words("/api/lookup", q="uad", respelled=True), ["wādjas"])

    def test_pasted_words(self):
        self.word("fātar")
        from .bulk import match_words

        found = match_words(["pátar", "patar", "nopa"])
        pk = Entry.objects.get().pk
        self.assertEqual((found["found"], found["missing"]), ({"pátar": [pk], "patar": [pk]}, ["nopa"]))
