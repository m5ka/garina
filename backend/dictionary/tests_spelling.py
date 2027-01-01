"""Oderian is stored as typed, but with macrons for acutes; searches also know its other spellings."""

from django.test import TestCase, override_settings

from .models import Entry, Language, Picture
from .spelling import classical
from .tests import SignedInEditor


class ClassicalTests(TestCase):
    def test_words(self):
        for typed, stored in [("pátar", "pātar"), ("Pa\u0301tar", "Pātar"), ("fātar", "fātar"), ("-{p,d}ám", "-{p,d}ām"),
                              ("ćhaj", "ćhaj"), ("wadjas", "wadjas"), ("", ""), (None, "")]:
            self.assertEqual(classical(typed), stored)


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
        e = self.word("pátar", forms=["páter", "fātar"], text="papa, père", gloss={
            "examples": [{"text": "Pátar esti", "translation": "papa is"}],
            "pictures": [{"id": picture.id, "caption": "**pátar**", "translation": "a papa"}]})
        g = e["parts_of_speech"][0]["glosses"][0]
        self.assertEqual((e["headword"], e["forms"]), ("pātar", ["pāter", "fātar"]))
        self.assertEqual((g["text"], g["examples"][0]["text"], g["examples"][0]["translation"]), ("papa, père", "Pātar esti", "papa is"))
        self.assertEqual(g["pictures"][0]["caption"], "**pātar**")

    def test_untranslated_caption_is_kept(self):
        picture = Picture.objects.create(name="a", width=1, height=1, thumb_width=1, thumb_height=1)
        r = self.client.put(f"/api/pictures/{picture.id}", {"description": "A café, Paris"}, content_type="application/json")
        self.assertEqual(r.json()["description"], "A café, Paris")
        r = self.client.put(f"/api/pictures/{picture.id}", {"description": "pátar", "translation": "papa"}, content_type="application/json")
        self.assertEqual(r.json()["description"], "pātar")

    def test_etymology(self):
        Language.objects.get_or_create(name="latin")
        father = self.word("fātar")
        self.word("fart")
        self.word("fater")
        self.word("-fis", kind="affix")
        for typed, stored in [
            ('fátar "papa fátar" + -pis', 'fātar "papa fátar" + -pis'),
            ("f[á]tar + -fis; cf. fátar", "f[ā]tar + -fis; cf. fātar"),
            ("patar + -pis; cf. pātar", "patar + -pis; cf. pātar"),
            ("latin pater; pie *ph₂tḗr", "latin pater; pie *ph₂tḗr"),
            ("part of a compound, perhaps fátar", "part of a compound, perhaps fátar"),
            ("nopar + fátar", "nopar + fātar"),
        ]:
            self.assertEqual(self.word("x", etymology=typed)["etymology"], stored)
        e = self.word("y", etymology="perhaps from fátar, in part", etymology_link_ids=[father["id"]])
        self.assertEqual(e["etymology"], "perhaps from fātar, in part")
        r = self.client.post("/api/etymology/suggest", {"text": "from fátar"}, content_type="application/json")
        self.assertEqual([x["id"] for x in r.json()], [father["id"]])

    def test_links_in_markdown(self):
        father = self.word("fātar")["id"]
        text = (f"[fátar](/entry/{father}), [the papa word](/entry/{father}), [patar](/entry/{father}), "
                "[fátar](https://a.example), fátar")
        fixed = text.replace("[fátar](/entry", "[fātar](/entry")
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

    def test_lookup_by_spelling(self):
        for word in ("is", "isk", "iskar", "bris"):
            self.word(word, text="what is")
        for affix, forms in (("-iskas", []), ("-is", ["-us"]), ("-ā", []), ("-a", []), ("ti-", []), ("-(i)kas", []), ("-tis", ["-dis"])):
            self.word(affix, kind="affix", forms=forms)
        self.word("talkā", forms=["usal"])

        def words(q, **params):
            return [e["headword"] for e in self.client.get("/api/lookup", {"q": q, **params}).json()]

        for respelled in (False, True):
            with self.subTest(respelled=respelled):
                self.assertEqual(words("-is", respelled=respelled), ["-is", "-iskas"])
                self.assertEqual(words("is", respelled=respelled), ["is", "-is", "isk", "iskar", "-iskas"])
                self.assertEqual(words("is", limit=2, respelled=respelled), ["is", "-is"])
                self.assertEqual(words("-us", respelled=respelled), ["-is"])  # another form of it
                self.assertEqual(words("us", respelled=respelled), ["-is", "talkā"])
                self.assertEqual(words("-kas", respelled=respelled), ["-(i)kas"])
                self.assertEqual(words("-ikas", respelled=respelled), ["-(i)kas"])
                self.assertEqual(words("ti-", respelled=respelled), ["ti-"])
                self.assertEqual(words("-di", respelled=respelled), ["-tis"])
                self.assertEqual(words("-ā", respelled=respelled)[:2], ["-ā", "-a"])
                self.assertEqual(words("-a", respelled=respelled)[:2], ["-a", "-ā"])
                for nothing in ("", "-", " - ", "%", "what"):
                    self.assertEqual(words(nothing, respelled=respelled), [])
        # an affix is not looked for in meanings (“what is”)
        found = self.client.get("/api/synonyms/lookup", {"q": "-is"}).json()
        self.assertEqual([e["headword"] for e in found["entries"]], ["-is", "-iskas"])

    def test_emoji_used_for_a_word(self):
        def word(headword, text, emoji):
            self.word(headword, parts_of_speech=[
                {"pos": "noun", "glosses": [{"text": text, "emoji": emoji, "first_period": "classical"}]}])

        word("a", "river", "🏞️")
        word("b", "Rivers; stream", "🏞️")
        word("c", "river spirit", "🚣")
        word("d", "driver", "🚗")
        word("e", "stream", "💧")
        word("f", "river mouth", "")
        uses = lambda **q: self.client.get("/api/emoji-uses", q).json()
        self.assertEqual(uses(q="River"), ["🏞️", "🚣"])
        self.assertEqual(uses(q="river, spirit"), ["🏞️", "🚣"])
        self.assertEqual(uses(q="river spirit", typing=True), ["🚣"])
        for begun in ("ri", "riv", "rive", "river"):
            self.assertEqual(uses(q=begun, typing=True), ["🏞️", "🚣"])
        self.assertEqual(uses(q="river sp", typing=True), ["🚣"])
        self.assertEqual(uses(q="riv"), [])
        self.assertEqual(uses(q=" (.*"), [])
        self.client.logout()
        self.assertEqual(self.client.get("/api/emoji-uses", {"q": "river"}).status_code, 401)

    def test_words_with_a_p(self):
        self.word("pātar")
        self.word("fātar")
        for respelled in (False, True):
            for q in ("pā", "pá"):
                found = self.client.get("/api/entries", {"starts": q, "respelled": respelled}).json()["items"]
                self.assertEqual({i["headword"] for i in found}, {"pātar", "fātar"})
        self.assertEqual(self.ids(starts="fā"), ["fātar"])
        self.assertEqual(self.ids(q="patar"), ["pātar"])
        from .bulk import match_words

        by_id = dict(Entry.objects.values_list("pk", "headword"))
        self.assertEqual([by_id[pk] for pk in match_words(["pátar"])["found"]["pátar"]], ["pātar"])

    def test_pasted_words(self):
        self.word("fātar")
        from .bulk import match_words

        found = match_words(["pátar", "patar", "nopa"])
        pk = Entry.objects.get().pk
        self.assertEqual((found["found"], found["missing"]), ({"pátar": [pk], "patar": [pk]}, ["nopa"]))
