import importlib
import json

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django_otp.plugins.otp_totp.models import TOTPDevice

from accounts.tests import current_code
from dictionary.models import Entry, Example, Gloss, PartOfSpeech, Period, Revision, Tag, VarietyForms
from dictionary.services import refresh_all_search, relink_etymologies
from dictionary.synonyms import gloss_key
from dictionary.text import expand_form, headword_sort_key, normalise, parse_gloss_cell, split_forms, without_marks


class ParsingTests(TestCase):
    def test_without_marks(self):
        for text, bare in [("[+PST.PTC] *forms the **past** tense*", "[+PST.PTC] forms the past tense"),
                           ("***a*** **b**c _d_ e_f_g", "a bc d e_f_g"), ("eqwenis, *éowine", "eqwenis, *éowine"),
                           ("*a, *b", "*a, *b"), ("1 * 2 * 3", "1 * 2 * 3"), (r"\*a\*", "*a*"), ("", ""), (None, "")]:
            with self.subTest(text):
                self.assertEqual(without_marks(text), bare)

    def test_labels_periods_and_topics(self):
        [a, b] = parse_gloss_cell("📜 certificate, documentation\n📄 (neo) certificate (cryptography)")
        self.assertEqual((a.emoji, a.text, a.period), ("📜", "certificate, documentation", None))
        self.assertEqual((b.text, b.period, b.topics), ("certificate", "neo", ["cryptography"]))

    def test_register_labels_and_meaning_parens(self):
        [a, b] = parse_gloss_cell("🍇 (poetic, archaic) sourness\n🦴 (chewing) gum")
        self.assertEqual(a.labels, ["poetic", "archaic"])
        self.assertEqual((b.labels, b.text), ([], "(chewing) gum"))

    def test_nesting_and_notes(self):
        [root] = parse_gloss_cell("🏘️ of a house:\n    👪️ family member\n      (perhaps x)\n    📚️ property")
        self.assertEqual([c.text for c in root.children], ["family member", "property"])
        self.assertEqual(root.children[0].note, "(perhaps x)")

    def test_keycap_emoji(self):
        [g] = parse_gloss_cell("1️⃣ one")
        self.assertEqual((g.emoji, g.text), ("1️⃣", "one"))

    def test_normalise(self):
        self.assertEqual(normalise("Bāgs mediæval"), "bags mediaeval")


@override_settings(GARINA_REQUIRE_2FA=True)
class EditingTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user("ed", password="a-very-long-password-1")
        device = TOTPDevice.objects.create(user=user, name="app", confirmed=True)
        self.client.get("/api/auth/session")
        self.client.post("/api/auth/login", {"username": "ed", "password": "a-very-long-password-1"},
                         content_type="application/json")
        self.client.post("/api/auth/verify", {"code": current_code(device)}, content_type="application/json")
        self.tag = Tag.objects.create(name="computing", emoji="💻")

    def put(self, url, data):
        return self.client.put(url, json.dumps(data), content_type="application/json")

    def create(self, **over):
        data = {
            "headword": "arnilaubam", "etymology": "arnis + laubam",
            "parts_of_speech": [{
                "pos": "noun", "gender": "neuter", "transitivity": "transitive", "stem": "a-stem",
                "glosses": [
                    {"emoji": "📜", "text": "certificate", "first_period": "medieval", "labels": ["formal"],
                     "examples": [{"text": "arnilaubam esti", "translation": "it is a certificate"}],
                     "subsenses": [{"text": "diploma", "first_period": "medieval"}]},
                    {"emoji": "📄", "text": "certificate", "first_period": "neo", "tags": [self.tag.id]},
                ]}],
        }
        data.update(over)
        r = self.client.post("/api/entries", data, content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def test_create_nested(self):
        e = self.create()
        p = e["parts_of_speech"][0]
        self.assertEqual(p["transitivity"], "")  # not a verb
        self.assertEqual(e["first_period"], "medieval")
        g = p["glosses"]
        self.assertEqual(g[0]["examples"][0]["translation"], "it is a certificate")
        self.assertEqual(g[0]["subsenses"][0]["text"], "diploma")
        self.assertEqual(g[1]["tags"], [self.tag.id])
        self.assertEqual(g[0]["tags"], [])

    def test_update_keeps_ids_and_deletes_missing(self):
        e = self.create()
        p = e["parts_of_speech"][0]
        first = p["glosses"][0]
        payload = {"headword": "arnilaubam", "parts_of_speech": [{
            "id": p["id"], "pos": "noun",
            "glosses": [{"id": first["id"], "text": "certificate!", "first_period": "biblical",
                         "last_period": "medieval"}]}]}
        r = self.put(f"/api/entries/{e['id']}", payload)
        self.assertEqual(r.status_code, 200, r.content)
        out = r.json()
        self.assertEqual(out["parts_of_speech"][0]["glosses"][0]["id"], first["id"])
        self.assertEqual((out["first_period"], out["last_period"]), ("biblical", "medieval"))
        self.assertEqual(Gloss.objects.count(), 1)

    def test_citations(self):
        cited = {"text": "arnilaubám esti", "translation": "it is a certificate", "date": "c. 1250", "author": "Marcus",
                 "source": "Urdian Chronicle", "locator": "book II", "url": "https://example.org/c", "note": "a copy"}

        def pos(citations, **ids):
            gloss = {"text": "certificate", "first_period": "medieval", "id": ids.get("gloss")}
            if citations is not None:
                gloss["citations"] = citations
            return [{"id": ids.get("pos"), "pos": "noun", "glosses": [gloss]}]

        e = self.create(parts_of_speech=pos([cited, {"text": "x", "source": "Letter"}, {"text": " ", "source": ""}]))
        self.create(headword="gentis", parts_of_speech=pos(None))
        p = e["parts_of_speech"][0]
        ids = {"pos": p["id"], "gloss": p["glosses"][0]["id"]}
        first, second = p["glosses"][0]["citations"]
        self.assertEqual(first, {**cited, "id": first["id"], "text": "arnilaubām esti", "recording": None})
        self.assertEqual([i["headword"] for i in self.client.get("/api/entries", {"citations": True}).json()["items"]], ["arnilaubam"])

        def save(citations):
            r = self.put(f"/api/entries/{e['id']}", {"headword": "arnilaubam", "parts_of_speech": pos(citations, **ids)})
            return r.status_code, r.json()

        def saved(citations):
            status, entry = save(citations)
            self.assertEqual(status, 200, entry)
            return [c["id"] for c in entry["parts_of_speech"][0]["glosses"][0]["citations"]]

        self.assertEqual(saved([second, first]), [second["id"], first["id"]])  # reordered
        self.assertEqual(saved(None), [second["id"], first["id"]])  # an older client: left alone
        for wrong in ({"source": ""}, {"text": ""}, {"url": "javascript:alert(1)"}):
            self.assertEqual(save([{**first, **wrong}])[0], 400, wrong)
        self.assertEqual(saved([first]), [first["id"]])
        self.assertEqual(saved([]), [])

    def test_period_order_validated(self):
        e = self.create()
        r = self.put(f"/api/entries/{e['id']}", {"headword": "x", "parts_of_speech": [{
            "pos": "noun", "glosses": [{"text": "y", "first_period": "neo", "last_period": "classical"}]}]})
        self.assertEqual(r.status_code, 400)

    def test_search_ranks_headword_and_gloss(self):
        self.create()
        self.create(headword="laubam", etymology="", parts_of_speech=[{"pos": "noun", "glosses": [
            {"text": "leaf, page", "first_period": "classical"}]}])
        self.client.logout()
        r = self.client.get("/api/entries", {"q": "laubam"}).json()
        self.assertEqual(r["items"][0]["headword"], "laubam")
        r = self.client.get("/api/entries", {"q": "page"}).json()
        self.assertEqual([i["headword"] for i in r["items"]], ["laubam"])
        r = self.client.get("/api/entries", {"period": "classical"}).json()
        self.assertEqual(r["count"], 1)
        r = self.client.get("/api/entries", {"tag": self.tag.id}).json()
        self.assertEqual(r["items"][0]["headword"], "arnilaubam")

    def test_exact_meaning_beats_headword_prefix(self):
        for hw, text in (("sunus", "son"), ("sawal", "sun, daylight")):
            self.create(headword=hw, etymology="", parts_of_speech=[{"pos": "noun", "glosses": [
                {"text": text, "first_period": "classical"}]}])
        r = self.client.get("/api/entries", {"q": "sun"}).json()
        self.assertEqual([i["headword"] for i in r["items"]], ["sawal", "sunus"])

    def test_save_affix_with_forms(self):
        saved = self.create(kind="affix", headword="-testis", forms=["-testi", " ", "-testis"], etymology="")
        self.assertEqual((saved["kind"], saved["forms"]), ("affix", ["-testi"]))  # blanks, headword dropped
        self.assertEqual(self.client.get("/api/entries", {"kind": "affix"}).json()["count"], 1)
        self.assertEqual(self.client.get("/api/entries").json()["count"], 0)

    def test_column_filters_and_sorts(self):
        self.create()  # arnilaubam: neuter a-stem noun, medieval, later neo meaning, example
        self.create(headword="gentis", etymology="", date_added="2025-01-05", parts_of_speech=[
            {"pos": "noun", "gender": "feminine", "stem": "i-stem", "glosses": [
                {"text": "(birth) cause", "first_period": "classical", "last_period": "biblical"}]}])
        self.create(headword="bugatei", etymology="", date_added="2024-03-01", parts_of_speech=[
            {"pos": "verb", "transitivity": "transitive", "glosses": [
                {"text": "to bend", "first_period": "classical", "labels": ["poetic"]}]}])
        self.client.logout()

        def words(**params):
            return [i["headword"] for i in self.client.get("/api/entries", params).json()["items"]]

        self.assertEqual(words(ends="tis"), ["gentis"])
        self.assertEqual(words(ends="-tei"), ["bugatei"])
        self.assertEqual(words(starts="ARNI"), ["arnilaubam"])
        self.assertEqual(words(contains="gat"), ["bugatei"])
        letters = lambda **params: list(self.client.get("/api/letters", params).json().items())
        self.assertEqual(letters(starts="b", sort="-headword"), [("a", 1), ("b", 1), ("g", 1)])
        self.assertEqual(letters(pos="verb"), [("b", 1)])
        self.assertEqual(letters(q="cause"), [("g", 1)])
        self.assertEqual(letters(kind="affix"), [])
        self.assertEqual(words(pos="verb,adverb"), ["bugatei"])
        # gender and valency share a column: either matches
        self.assertEqual(words(gender="feminine", transitivity="transitive", sort="headword"), ["bugatei", "gentis"])
        self.assertEqual(words(stem="i-stem,u-stem"), ["gentis"])
        self.assertEqual(words(meaning="bend"), ["bugatei"])
        self.assertEqual(words(label="poetic,vulgar"), ["bugatei"])
        self.assertEqual(words(examples=True), ["arnilaubam"])
        self.assertEqual(words(tag=str(self.tag.id)), ["arnilaubam"])
        self.assertEqual(words(origin="classical", sort="headword"), ["bugatei", "gentis"])
        self.assertEqual(words(origin="medieval,neo"), ["arnilaubam"])
        self.assertEqual(words(later=True), ["arnilaubam"])
        self.assertEqual(words(obsolete=True), ["gentis"])
        self.assertEqual(words(date_from="2025-01-01", date_to="2025-01-31"), ["gentis"])

        self.assertEqual(words(sort="pos"), ["arnilaubam", "gentis", "bugatei"])
        self.assertEqual(words(sort="-pos"), ["bugatei", "arnilaubam", "gentis"])
        # “(birth) cause” sorts under c; words without a stem always come last
        self.assertEqual(words(sort="meaning"), ["gentis", "arnilaubam", "bugatei"])
        self.assertEqual(words(sort="stem"), ["arnilaubam", "gentis", "bugatei"])
        self.assertEqual(words(sort="-stem"), ["gentis", "arnilaubam", "bugatei"])
        self.assertEqual(words(sort="period")[2], "arnilaubam")
        self.assertEqual(words(sort="-period")[0], "arnilaubam")
        self.assertEqual(words(sort="date")[:2], ["bugatei", "gentis"])
        self.assertEqual(words(sort="tags")[0], "arnilaubam")
        # an explicit sort overrides search relevance
        self.assertEqual(words(q="e", sort="-headword"), ["gentis", "bugatei", "arnilaubam"])

    def test_multiple_parts_of_speech_filter(self):
        def create(headword, *parts):
            self.create(headword=headword, etymology="", parts_of_speech=[
                {**p, "glosses": [{"text": "x", "first_period": "classical"}]} for p in parts])

        create("noun", {"pos": "noun"})
        create("twonouns", {"pos": "noun", "gender": "masculine"}, {"pos": "noun", "gender": "feminine"})
        create("nounadjective", {"pos": "noun"}, {"pos": "adjective"})
        create("verbadverb", {"pos": "verb"}, {"pos": "adverb"})

        def words(**params):
            r = self.client.get("/api/entries", {"multi_pos": "1", "sort": "headword", **params}).json()
            self.assertEqual(r["count"], len(r["items"]))
            return [i["headword"] for i in r["items"]]

        self.assertEqual(words(), ["nounadjective", "verbadverb"])
        self.assertEqual(words(pos="noun"), ["nounadjective"])  # a noun and something else

    def test_etymology_links_and_derivatives(self):
        base = self.create(headword="laubam", etymology="", parts_of_speech=[{"pos": "noun", "glosses": [
            {"text": "leaf", "first_period": "classical"}]}])
        e = self.create(etymology_link_ids=[base["id"]])
        self.assertEqual(e["etymology_links"][0]["headword"], "laubam")
        b = self.client.get(f"/api/entries/{base['id']}").json()
        self.assertEqual(b["derivatives"][0]["headword"], "arnilaubam")

    def test_etymology_links_give_the_other_forms(self):
        nas = Entry.objects.create(headword="-nas", kind=Entry.Kind.AFFIX, forms=["-as", "-(i)kas"])
        e = self.create(headword="banas", etymology="banus + -as", etymology_link_ids=[nas.pk])
        self.assertEqual(e["etymology_links"][0]["forms"], ["-as", "-(i)kas", "-ikas", "-kas"])

    def test_suggestions_match_other_forms_of_words(self):
        talka = Entry.objects.create(headword="talkā", forms=["talkas", "tal(i)kam"])
        exact = Entry.objects.create(headword="bergas")
        Entry.objects.create(headword="bargas", forms=["bergas"])

        def suggest(text):
            r = self.client.post("/api/etymology/suggest", {"text": text}, content_type="application/json")
            return [e["id"] for e in r.json()]

        self.assertEqual(suggest("talkas + -tis"), [talka.pk])
        self.assertEqual(suggest("talikam"), [talka.pk])
        self.assertEqual(suggest("bergas"), [exact.pk])  # a headword wins over another word's form

    def test_delete_records_revision(self):
        e = self.create()
        self.assertEqual(self.client.delete(f"/api/entries/{e['id']}").status_code, 204)
        self.assertFalse(Entry.objects.exists())


class AffixTests(TestCase):
    """Derivation sheets: affixes as entries of kind “affix”, linked from etymologies."""

    CLASSICAL = (
        'derivation,syntax,,morph,usage,irregular,etymology,example\n'
        ',role,inflexion,,,,,\n'
        '-tis,noun,feminine,i-stem,"☁️ abstract noun",,-tis,"kenetei → kentis\nto begin → beginning"\n'
        '-ān,noun,variable,cons stem,🔨 agent nouns,-an·,-ḗn,\n'
        '"-is, -i\n-us, -u",,,i-stem,🏷️ characteristic nouns,,-i(s),\n'
        'fi,,,,"🤏 by, near",,h₁pi-,\n'
        'fi-,,,,"🤏 by, near",,h₁pi,\n'
    )
    NEO = (
        'derivation,role,inflexion,morph,usage,irregular,etymology,example\n'
        '"-ēnas\n-ēntis","adjective\nnoun","\nfeminine","a-stem\ni-stem","-ist, -ism",,,\n'
        '-ān,noun,masculine,cons stem,"🧪 -one, ketone (chemistry)",-an·,,\n'
        '-ān,noun,masculine,cons stem,"🧩 -on, element (chemistry)",-an·,,\n'
    )

    def word(self, headword, etymology, gloss, period, gender, tags=()):
        entry = Entry.objects.create(headword=headword, etymology=etymology)
        pos = PartOfSpeech.objects.create(entry=entry, pos="noun", gender=gender)
        g = Gloss.objects.create(part_of_speech=pos, text=gloss, first_period=Period.objects.get(slug=period))
        g.tags.set(tags)
        return entry

    def import_sheets(self, tmp):
        from io import StringIO
        from pathlib import Path

        from dictionary.management.commands.import_sheets import Importer

        paths = []
        for name, text in (("classical.csv", self.CLASSICAL), ("neo.csv", self.NEO)):
            path = Path(tmp) / name
            path.write_text(text, encoding="utf-8")
            paths.append(str(path))
        importer = Importer(StringIO())
        importer.import_derivations(paths[0], "classical", Entry.Source.CLASSICAL_DERIVATIONS)
        importer.import_derivations(paths[1], "neo", Entry.Source.NEO_DERIVATIONS)
        refresh_all_search()
        _, ambiguous = relink_etymologies()
        importer.flag_ambiguous(ambiguous)
        return importer

    def test_notation(self):
        self.assertEqual(expand_form("-(i)kas"), ["-ikas", "-kas"])
        self.assertEqual(expand_form("-{t,d}{l,r}am"), ["-tlam", "-tram", "-dlam", "-dram"])
        self.assertEqual(expand_form("-an·"), ["-an"])
        self.assertEqual(split_forms("-{t,d}am, -x\n-y"), ["-{t,d}am", "-x", "-y"])
        self.assertEqual(headword_sort_key("-(i)kas"), "ikas")
        self.assertEqual(headword_sort_key("eti-"), "eti")

    def test_import_and_links(self):
        import tempfile

        chemistry = Tag.objects.create(name="chemistry")
        kentis = self.word("kentis", "kenetei + -tis", "beginning", "classical", "feminine")
        fatan = self.word("fatān", "fatis + -ān", "lord", "classical", "masculine")
        aketan = self.word("akētān", "akētam + -ān", "acetone", "neo", "masculine", [chemistry])
        karban = self.word("karbān", "karbō + -ān", "carbon", "neo", "masculine", [chemistry])
        with tempfile.TemporaryDirectory() as tmp:
            self.import_sheets(tmp)

        affixes = Entry.objects.filter(kind=Entry.Kind.AFFIX)
        tis = affixes.get(headword="-tis")
        self.assertEqual(tis.parts_of_speech.get().stem, "i-stem")
        example = Example.objects.get(gloss__part_of_speech__entry=tis)
        self.assertEqual((example.text, example.translation), ("kenetei → kentis", "to begin → beginning"))

        is_ = affixes.get(headword="-is")
        self.assertEqual(is_.forms, ["-i", "-us", "-u"])
        self.assertEqual(is_.parts_of_speech.get().inflection_notes, "i-stem")  # kept, not dropped

        # one line per form and role → separate affixes, single-line cells apply to both
        enas, entis = affixes.get(headword="-ēnas"), affixes.get(headword="-ēntis")
        self.assertEqual(enas.parts_of_speech.get().pos, "adjective")
        self.assertEqual((entis.parts_of_speech.get().gender, entis.parts_of_speech.get().stem),
                         ("feminine", "i-stem"))
        self.assertEqual(entis.parts_of_speech.get().glosses.get().first_period.slug, "neo")

        self.assertIn("No hyphen", affixes.get(headword="fi").review_note)
        self.assertIn("duplicate", affixes.get(headword="fi-").review_note)

        # links: the classical agent suffix for a classical word, the matching chemistry suffix for neo words
        agent, one, on = affixes.filter(headword="-ān").order_by("id")
        self.assertEqual(list(kentis.etymology_links.all()), [tis])
        self.assertEqual(list(fatan.etymology_links.all()), [agent])
        self.assertEqual(list(aketan.etymology_links.all()), [one])
        self.assertEqual(list(karban.etymology_links.all()), [on])
        self.assertEqual(list(tis.derivatives.all()), [kentis])

    def test_cross_sheet_tie_is_flagged(self):
        import tempfile

        # classical -ān fits by gender (variable), the neo ones by period: nothing decides
        word = self.word("gerān", "gera + -ān", "something", "neo", "feminine")
        with tempfile.TemporaryDirectory() as tmp:
            self.import_sheets(tmp)
        word.refresh_from_db()
        self.assertEqual(list(word.etymology_links.all()), [])
        self.assertTrue(word.needs_review)
        self.assertIn("matches several affixes", word.review_note)

    def test_api_sheets_and_search(self):
        import tempfile

        self.word("kentis", "kenetei + -tis", "beginning", "classical", "feminine")
        with tempfile.TemporaryDirectory() as tmp:
            self.import_sheets(tmp)

        def headwords(**params):
            return [i["headword"] for i in self.client.get("/api/entries", params).json()["items"]]

        self.assertEqual(headwords(), ["kentis"])  # the lexicon lists words only
        self.assertEqual(headwords(kind="affix")[:3], ["-ān", "-ān", "-ān"])  # sorted without hyphens
        self.assertEqual(headwords(kind="all", q="-tis")[0], "-tis")
        self.assertEqual(headwords(kind="affix", q="-us")[0], "-is")  # found by another form
        self.assertEqual(self.client.get("/api/meta").json()["affix_count"], 9)
        tis = Entry.objects.get(headword="-tis")
        self.assertEqual(headwords(formed_with=tis.pk), ["kentis"])
        detail = self.client.get(f"/api/entries/{Entry.objects.get(headword='-tis').pk}").json()
        self.assertEqual((detail["kind"], [d["headword"] for d in detail["derivatives"]]), ("affix", ["kentis"]))


class BorrowingDetectionTests(TestCase):
    def test_detect(self):
        from dictionary.borrowings import SEED_LANGUAGES, detect

        known = set(SEED_LANGUAGES)
        self.assertEqual(detect('romani ćhaj "girl"', known), [("romani", "borrowing")])
        self.assertEqual(detect("AGk. κορίαννον", known), [("agk", "borrowing")])
        self.assertEqual(detect("partial calque lat uncia; ainas + -kā", known), [("lat", "calque")])
        self.assertEqual(detect("rāds + mainas\ncalque latin rēspūblica", known), [("latin", "calque")])
        self.assertEqual(detect("koine greek κυριακόν", known), [("koine greek", "borrowing")])
        self.assertEqual(detect("via japanese 豆腐 tōfu", known), [("japanese", "borrowing")])
        self.assertEqual(detect("substrate, cf. latin cērā", known), [("substrate", "borrowing")])
        # Oderian words that look like language abbreviations
        self.assertEqual(detect("en + -dini", known), [])
        self.assertEqual(detect('en "into" + farmatei "to load"', known), [])
        self.assertEqual(detect("talkā + -ēnas", known), [])


class SignedInEditor:
    """Signs in an editor; helpers to create entries and list headwords."""

    def setUp(self):
        get_user_model().objects.create_user("ed", password="a-very-long-password-1")
        self.client.post("/api/auth/login", {"username": "ed", "password": "a-very-long-password-1"},
                         content_type="application/json")

    def make(self, headword, etymology, borrowings=None):
        data = {"headword": headword, "etymology": etymology, "borrowings": borrowings or [],
                "parts_of_speech": [{"pos": "noun", "glosses": [{"text": headword, "first_period": "classical"}]}]}
        r = self.client.post("/api/entries", data, content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def ids(self, **params):
        return [i["headword"] for i in self.client.get("/api/entries", params).json()["items"]]



@override_settings(GARINA_REQUIRE_2FA=False)
class BorrowingApiTests(SignedInEditor, TestCase):
    def test_list_has_etymologies(self):
        self.make("abāl", "pie *h₂ébōl", [])
        entry = self.make("abalēn", "abāl + -ēn", [])
        linked = [e["headword"] for e in entry["etymology_links"]]
        rows = {i["headword"]: i for i in self.client.get("/api/entries").json()["items"]}
        self.assertEqual(rows["abāl"]["etymology"], "pie *h₂ébōl")
        self.assertEqual(rows["abalēn"]["etymology"], "abāl + -ēn")
        self.assertEqual((rows["abāl"]["etymology_words"], rows["abalēn"]["etymology_words"]), ([], linked))

    def test_save_detect_filter_merge_ignore(self):
        from dictionary.models import Language

        a = self.make("karjannam", "AGk κορίαννον", [{"language": "agk"}])
        b = self.make("feluksān", "calque Ancient Greek πόλῠβος", [{"language": "Ancient Greek", "kind": "calque"}])
        c = self.make("sīlam", "pgmc *sīlą", [{"language": "pgmc"}])
        self.assertEqual(a["borrowings"], [{"language_id": a["borrowings"][0]["language_id"], "language": "agk",
                                           "kind": "borrowing"}])
        agk = Language.objects.get(name="agk")
        greek = Language.objects.get(name="Ancient Greek")

        detected = self.client.post("/api/etymology/languages", {"text": "calque agk. πόλῠβος"},
                                    content_type="application/json").json()
        self.assertEqual(detected, [{"language_id": agk.pk, "language": "agk", "kind": "calque"}])

        self.assertEqual(self.ids(language=agk.pk), ["karjannam"])
        self.assertEqual(self.ids(language=f"{agk.pk},{greek.pk}", borrow_kind="calque"), ["feluksān"])
        self.assertEqual(sorted(self.ids(borrowed=True)), ["feluksān", "karjannam", "sīlam"])

        # merge agk into Ancient Greek: words move, “agk” becomes an alias that is still recognised
        r = self.client.post(f"/api/languages/{agk.pk}/merge", {"into": greek.pk}, content_type="application/json")
        self.assertEqual((r.json()["aliases"], r.json()["entry_count"]), (["agk"], 2))
        self.assertFalse(Language.objects.filter(name="agk").exists())
        detected = self.client.post("/api/etymology/languages", {"text": "AGk κάρον"},
                                    content_type="application/json").json()
        self.assertEqual(detected[0]["language"], "Ancient Greek")

        # rename keeps the old name as an alias
        r = self.client.put(f"/api/languages/{greek.pk}", {"name": "Greek (ancient)"}, content_type="application/json")
        self.assertEqual(r.json()["aliases"], ["Ancient Greek", "agk"])

        # ignore: unlinked, and skipped by detection from now on
        pgmc = Language.objects.get(name="pgmc")
        self.client.post(f"/api/languages/{pgmc.pk}/ignore")
        self.assertEqual(self.client.get(f"/api/entries/{c['id']}").json()["borrowings"], [])
        detected = self.client.post("/api/etymology/languages", {"text": "pgmc *sīlą"},
                                    content_type="application/json").json()
        self.assertEqual(detected, [])
        self.client.post(f"/api/languages/{pgmc.pk}/restore")
        self.assertEqual(self.client.get(f"/api/entries/{c['id']}").json()["borrowings"][0]["language"], "pgmc")


@override_settings(GARINA_REQUIRE_2FA=False)
class OriginFilterAndSortTests(SignedInEditor, TestCase):
    """Filters and sorts on things the grid doesn't show: etymologies, borrowings, derivatives."""

    def make_linked(self, headword, etymology, links, glosses=1):
        data = {"headword": headword, "etymology": etymology, "etymology_link_ids": links,
                "parts_of_speech": [{"pos": "noun", "glosses": [
                    {"text": f"{headword} {i}", "first_period": "classical"} for i in range(glosses)]}]}
        r = self.client.post("/api/entries", data, content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def setUp(self):
        super().setUp()
        from dictionary.models import Language

        self.root = self.make("bāgs", "PIE *bʰeh₂ǵʰús")  # other
        self.make("karjannam", "AGk κορίαννον", [{"language": "agk"}])  # borrowing
        self.make("feluksān", "calque latin multiplex", [{"language": "latin", "kind": "calque"}])  # calque
        self.make("kortā", "latin cortex", [{"language": "latin"}])  # borrowing
        self.make_linked("bāgikas", "bāgs + -ikas", [self.root["id"]], glosses=3)  # derived
        self.make_linked("bāgitis", "bāgs + -tis", [self.root["id"]])  # derived
        self.make("nūnas", "")  # none
        self.latin = Language.objects.get(name="latin")

    def test_kind_of_origin(self):
        self.assertEqual(sorted(self.ids(etym_type="borrowing")), ["karjannam", "kortā"])
        self.assertEqual(self.ids(etym_type="calque"), ["feluksān"])
        self.assertEqual(sorted(self.ids(etym_type="derived")), ["bāgikas", "bāgitis"])
        self.assertEqual(self.ids(etym_type="other"), ["bāgs"])
        self.assertEqual(self.ids(etym_type="none"), ["nūnas"])
        self.assertEqual(sorted(self.ids(etym_type="calque,none")), ["feluksān", "nūnas"])
        # “calqued” + “from latin” = calques of latin; the entry page's link uses this
        self.assertEqual(self.ids(etym_type="calque", language=self.latin.pk), ["feluksān"])
        self.assertEqual(self.ids(etym_type="borrowing", language=self.latin.pk), ["kortā"])
        self.assertEqual(sorted(self.ids(language=self.latin.pk)), ["feluksān", "kortā"])
        self.assertEqual(self.ids(etymology="ʰeh₂"), ["bāgs"])

    def test_sorts(self):
        self.assertEqual(self.ids(sort="origin_type")[:4], ["karjannam", "kortā", "feluksān", "bāgikas"])
        self.assertEqual(self.ids(sort="-origin_type")[0], "nūnas")
        self.assertEqual(self.ids(sort="language")[:3], ["karjannam", "kortā", "feluksān"])  # borrowings before calques
        self.assertEqual(self.ids(sort="-language")[:2], ["feluksān", "kortā"])
        self.assertEqual(self.ids(sort="derived")[0], "bāgs")
        self.assertEqual(self.ids(sort="-derived")[-1], "bāgs")
        self.assertEqual(self.ids(sort="meanings")[0], "bāgikas")
        self.assertEqual(self.ids(sort="length")[0], "bāgs")
        self.assertEqual(self.ids(sort="-length")[0], "karjannam")
        self.assertEqual(self.ids(sort="etymology")[:2], ["karjannam", "bāgikas"])  # “agk …”, “bāgs + -ikas”
        self.assertEqual(self.ids(sort="etymology")[-1], "nūnas")  # no etymology last
        self.assertEqual(self.ids(sort="updated")[0], "nūnas")  # most recently edited first


@override_settings(GARINA_REQUIRE_2FA=False)
class ChosenIdTests(SignedInEditor, TestCase):
    def payload(self, headword, **extra):
        return {"headword": headword, **extra,
                "parts_of_speech": [{"pos": "noun", "glosses": [{"text": headword, "first_period": "classical"}]}]}

    def test_create_with_chosen_id(self):
        first = self.make("bāgs", "")
        check = self.client.get("/api/entries/id-check").json()
        self.assertEqual((check["available"], check["next_free"]), (False, first["id"] + 1))
        self.assertEqual(self.client.get("/api/entries/id-check", {"id": first["id"]}).json()["taken_by"], "bāgs")
        self.assertTrue(self.client.get("/api/entries/id-check", {"id": 5000}).json()["available"])

        r = self.client.post("/api/entries", self.payload("kortā", id=5000), content_type="application/json")
        self.assertEqual((r.status_code, r.json()["id"]), (201, 5000))
        # taken: refused, nothing created
        r = self.client.post("/api/entries", self.payload("sīlam", id=5000), content_type="application/json")
        self.assertEqual(r.status_code, 409)
        self.assertIn("kortā", r.json()["detail"])
        self.assertFalse(Entry.objects.filter(headword="sīlam").exists())
        # without a number: the next free one, after the chosen one
        r = self.client.post("/api/entries", self.payload("sīlam"), content_type="application/json")
        self.assertEqual(r.json()["id"], 5001)
        # an id sent when editing is ignored
        r = self.client.put(f"/api/entries/{first['id']}", self.payload("bāgs", id=9), content_type="application/json")
        self.assertEqual(r.json()["id"], first["id"])
        self.assertEqual(self.client.post("/api/entries", self.payload("x", id=0), content_type="application/json").status_code, 422)


class WiktionaryLinkTests(TestCase):
    def lang(self, name, **kw):
        from dictionary.models import Language
        return Language(name=name, **kw)

    def test_links(self):
        from dictionary.cognates import cognate_link, safe_url, wiktionary_url
        from dictionary.models import Cognate

        self.assertEqual(wiktionary_url(self.lang("Proto-Celtic"), "*abūl"),
                         "https://en.wiktionary.org/wiki/Reconstruction:Proto-Celtic/ab%C5%ABl")
        self.assertEqual(wiktionary_url(self.lang("welsh"), "afal"), "https://en.wiktionary.org/wiki/afal#Welsh")
        self.assertEqual(wiktionary_url(self.lang("old norse"), "epli"), "https://en.wiktionary.org/wiki/epli#Old_Norse")
        # a proto-language form without the asterisk is still a reconstruction
        self.assertEqual(wiktionary_url(self.lang("proto-germanic"), "aplaz"),
                         "https://en.wiktionary.org/wiki/Reconstruction:Proto-Germanic/aplaz")
        # Latin page titles leave out length marks; the set Wiktionary name wins over “lat”
        lat = self.lang("lat", wiktionary_name="Latin", strip_marks=True)
        self.assertEqual(wiktionary_url(lat, "mālum"), "https://en.wiktionary.org/wiki/malum#Latin")
        self.assertEqual(wiktionary_url(self.lang("ancient greek", strip_marks=True), "μῆλον"),
                         "https://en.wiktionary.org/wiki/%CE%BC%E1%BF%86%CE%BB%CE%BF%CE%BD#Ancient_Greek")
        self.assertEqual(wiktionary_url(self.lang("english"), "apple tree"),
                         "https://en.wiktionary.org/wiki/apple_tree#English")
        # custom links: only web addresses
        self.assertEqual(safe_url("javascript:alert(1)"), "")
        self.assertEqual(safe_url(" https://example.org/x "), "https://example.org/x")
        c = Cognate(language=self.lang("welsh"), form="afal", url="javascript:alert(1)")
        self.assertEqual(cognate_link(c), "https://en.wiktionary.org/wiki/afal#Welsh")


@override_settings(GARINA_REQUIRE_2FA=False)
class CognateApiTests(SignedInEditor, TestCase):
    def save(self, cognates, entry=None, headword="abāl", etymology="PIE *h₂ébōl"):
        data = {"headword": headword, "etymology": etymology, "cognates": cognates,
                "parts_of_speech": [{"pos": "noun", "glosses": [{"text": "apple", "first_period": "classical"}]}]}
        r = (self.client.put(f"/api/entries/{entry}", data, content_type="application/json") if entry
             else self.client.post("/api/entries", data, content_type="application/json"))
        return r

    def test_tree_links_filter_and_languages(self):
        from dictionary.borrowings import LanguageIndex
        from dictionary.models import Language

        r = self.save([
            {"key": "a", "language": "Proto-Celtic", "form": "*abūl", "gloss": "apple"},
            {"key": "b", "parent": "a", "language": "Welsh", "form": "afal"},
            {"key": "c", "parent": "a", "language": "Old Irish", "form": "ubull"},
            {"key": "d", "language": "latin", "form": "mālum", "url": ""},
            {"key": "e", "language": "PIE", "form": "*h₂ébōl", "url": "https://example.org/apple"},
        ])
        self.assertEqual(r.status_code, 201, r.content)
        entry = r.json()
        cognates = {c["form"]: c for c in entry["cognates"]}
        self.assertEqual([c["form"] for c in entry["cognates"]], ["*abūl", "afal", "ubull", "mālum", "*h₂ébōl"])
        self.assertEqual(cognates["afal"]["parent_id"], cognates["*abūl"]["id"])
        self.assertIsNone(cognates["*abūl"]["parent_id"])
        self.assertEqual(cognates["afal"]["link"], "https://en.wiktionary.org/wiki/afal#Welsh")
        self.assertEqual(cognates["mālum"]["link"], "https://en.wiktionary.org/wiki/malum#Latin")  # preset for Latin
        self.assertEqual(cognates["*h₂ébōl"]["link"], "https://example.org/apple")

        welsh = Language.objects.get(name="Welsh")
        self.assertEqual(self.ids(cognate=welsh.pk), ["abāl"])
        self.assertEqual(self.ids(sort="cognates")[0], "abāl")
        meta = {lang["name"]: lang for lang in self.client.get("/api/meta").json()["languages"]}
        self.assertEqual((meta["Welsh"]["cognate_count"], meta["Welsh"]["entry_count"]), (1, 0))
        self.assertEqual(meta["Proto-Celtic"]["link_name"], "Proto-Celtic")
        # a language only known from cognates is not taken for a borrowing source
        self.assertEqual(LanguageIndex().detect("Welsh afal"), [])
        # … but the ancestor is: its words are inherited
        pie = Language.objects.get(ancestor=True)
        self.assertEqual(LanguageIndex().detect("PIE *h₂ébōl"), [(pie, "pie", "inherited")])
        self.assertEqual(self.ids(borrowed=True), [])

        # Wiktionary name and length marks are set on the Languages page; merging moves cognates
        r = self.client.put(f"/api/languages/{welsh.pk}", {"name": "Welsh", "wiktionary_name": "Middle Welsh"},
                            content_type="application/json")
        self.assertEqual(r.json()["link_name"], "Middle Welsh")
        link = {c["form"]: c["link"] for c in self.client.get(f"/api/entries/{entry['id']}").json()["cognates"]}
        self.assertEqual(link["afal"], "https://en.wiktionary.org/wiki/afal#Middle_Welsh")
        cy = Language.objects.create(name="cy")
        self.client.post(f"/api/languages/{welsh.pk}/merge", {"into": cy.pk}, content_type="application/json")
        self.assertEqual(self.client.get(f"/api/entries/{entry['id']}").json()["cognates"][1]["language"], "cy")

        # saving again replaces the tree; a bad custom link is refused
        r = self.save([{"key": "x", "language": "Welsh", "form": "afal", "url": "javascript:alert(1)"}], entry["id"])
        self.assertEqual(r.status_code, 400)
        r = self.save([{"key": "x", "parent": "nope", "language": "Welsh", "form": "afal"}], entry["id"])
        self.assertEqual([(c["form"], c["parent_id"]) for c in r.json()["cognates"]], [("afal", None)])


class WiktionaryMentionTests(TestCase):
    """Language + word mentions in etymologies, and their Wiktionary page titles."""

    def setUp(self):
        from dictionary.borrowings import LanguageIndex

        index = LanguageIndex()
        for name in ["latin", "lat", "agk", "russian", "arabic", "pgmc", "spanish", "en", "etr", "substrate"]:
            index.get(name)

    def found(self, text):
        from dictionary.wiktionary import Finder

        return [(text[m.start:m.end], m.title, m.section) for m in Finder().find(text)]

    def test_finds_words_after_languages(self):
        self.assertEqual(self.found("calque latin professor; an- + swarā + -ān"),
                         [("professor", "professor", "Latin")])
        # abbreviations take Wiktionary's name; macrons go, accents stay; reconstructions
        self.assertEqual(self.found("? cf. Lat. mālum"), [("mālum", "malum", "Latin")])
        self.assertEqual(self.found("AGk φιλοσοφίᾱ \"love of wisdom\""), [("φιλοσοφίᾱ", "φιλοσοφία", "Ancient Greek")])
        self.assertEqual(self.found("pgmc *sīlą"), [("*sīlą", "Reconstruction:Proto-Germanic/sīlą", "")])
        # stress marks (Russian) and vowel signs (Arabic) are not in page titles
        self.assertEqual(self.found("partial calque russian сове́т, with"), [("сове́т", "совет", "Russian")])
        self.assertEqual(self.found("arabic الْكُحْل al-kuḥl"), [("الْكُحْل", "الكحل", "Arabic")])
        self.assertEqual(self.found("french vanille, from spanish vainilla"), [("vainilla", "vainilla", "Spanish")])

    def test_skips_what_is_not_a_foreign_word(self):
        self.assertEqual(self.found("en + -dini"), [])  # an Oderian word, not English
        self.assertEqual(self.found('en "into" + farmatei'), [])
        self.assertEqual(self.found("etr ← agk τύρσις"), [("τύρσις", "τύρσις", "Ancient Greek")])
        self.assertEqual(self.found("substrate, cf. lat. alcohol"), [("alcohol", "alcohol", "Latin")])
        self.assertEqual(self.found("substrate dléwkus"), [])  # not a language on Wiktionary
        self.assertEqual(self.found("latin and greek"), [])
        self.assertEqual(self.found('talkā "latin work" + -ēnas'), [])  # inside a gloss
        self.assertEqual(self.found("kalumbā + -jas"), [])


def fake_wiktionary(pages):
    """A stand-in for the API: ``pages`` maps (title, section) of existing pages."""
    asked = []

    def fetch(titles, section):
        asked.append((section, list(titles)))
        return {t: (t, section) in pages for t in titles}

    return fetch, asked


@override_settings(GARINA_REQUIRE_2FA=False)
class WiktionaryLinkApiTests(SignedInEditor, TestCase):
    def setUp(self):
        from dictionary.borrowings import LanguageIndex

        super().setUp()
        LanguageIndex().get("latin")

    def test_links_only_pages_that_exist(self):
        from unittest import mock

        from dictionary import wiktionary
        from dictionary.models import WiktionaryPage

        entry = self.make("answarān", "calque latin professor; latin nonsensus; via latin europa — cf. latin ἄλφα")
        # nothing is linked before the pages are checked
        self.assertEqual(self.client.get(f"/api/entries/{entry['id']}").json()["etymology_wiktionary"], [])
        fetch, asked = fake_wiktionary({("professor", "Latin"), ("Europa", "Latin")})
        queued = []
        with mock.patch.object(wiktionary, "fetch", fetch), self.settings(GARINA_WIKTIONARY_ONLINE=True), \
                mock.patch.object(wiktionary, "_enqueue", queued.extend):
            # the preview never asks Wiktionary itself: it queues the pages and answers at once
            r = self.client.post("/api/etymology/wiktionary", {"text": "calque latin professor; latin nonsensus"},
                                 content_type="application/json")
            self.assertEqual([(w["form"], w["status"]) for w in r.json()],
                             [("professor", "unchecked"), ("nonsensus", "unchecked")])
            self.assertEqual(asked, [])
            wiktionary.check(queued)  # what the background worker does
            r = self.client.post("/api/etymology/wiktionary", {"text": "calque latin professor; latin nonsensus"},
                                 content_type="application/json")
            self.assertEqual([(w["form"], w["status"]) for w in r.json()],
                             [("professor", "linked"), ("nonsensus", "missing")])
            wiktionary.check([("europa", "Latin"), ("ἄλφα", "Latin")])
        # one request for the batch; the lower-case miss is asked about capitalised
        self.assertEqual(asked[-1], ("Latin", ["Europa", "Ἄλφα"]))  # misses, asked once more, capitalised
        self.assertEqual(WiktionaryPage.objects.get(title="europa").found_title, "Europa")

        links = self.client.get(f"/api/entries/{entry['id']}").json()["etymology_wiktionary"]
        text = entry["etymology"]
        self.assertEqual([(w["form"], w["url"]) for w in links], [
            ("professor", "https://en.wiktionary.org/wiki/professor#Latin"),
            ("europa", "https://en.wiktionary.org/wiki/Europa#Latin"),
        ])
        self.assertEqual(text[links[0]["start"]:links[0]["end"]], "professor")

    def test_background_queue_is_deduplicated_and_bounded(self):
        from unittest import mock

        from dictionary import wiktionary

        started = []

        class NotStarted:
            def __init__(self, *a, **kw):
                started.append(1)

            def start(self):
                pass

        with mock.patch.object(wiktionary.threading, "Thread", NotStarted):
            wiktionary._queued.clear()
            wiktionary._worker = None
            wiktionary._enqueue([("a", "Latin"), ("b", "Latin")])
            wiktionary._enqueue([("a", "Latin"), ("c", "Latin")])
            self.assertEqual(list(wiktionary._queued), [("a", "Latin"), ("b", "Latin"), ("c", "Latin")])
            self.assertEqual(len(started), 1)  # one worker per process, not a thread per save
            wiktionary._enqueue([(str(i), "Latin") for i in range(5000)])
            self.assertEqual(len(wiktionary._queued), wiktionary.MAX_QUEUED)
        wiktionary._queued.clear()
        wiktionary._worker = None

    def test_positions_count_like_javascript(self):
        from dictionary.wiktionary import _utf16

        text = "phoen. 𐤔𐤐𐤍 šap̄ān; latin professor"
        self.assertEqual(_utf16(text, text.index("professor")), text.index("professor") + 3)  # 3 astral letters

    def test_cognate_page_status(self):
        from dictionary.models import WiktionaryPage
        from django.utils import timezone

        data = {"headword": "abāl", "etymology": "", "parts_of_speech": [
            {"pos": "noun", "glosses": [{"text": "apple", "first_period": "classical"}]}], "cognates": [
            {"key": "a", "language": "Welsh", "form": "afal"},
            {"key": "b", "language": "Welsh", "form": "nonesuch"},
            {"key": "c", "language": "Welsh", "form": "afall"},
            {"key": "d", "language": "Welsh", "form": "x", "url": "https://example.org/x"}]}
        WiktionaryPage.objects.create(title="afal", section="Welsh", exists=True, checked_at=timezone.now())
        WiktionaryPage.objects.create(title="nonesuch", section="Welsh", exists=False, checked_at=timezone.now())
        r = self.client.post("/api/entries", data, content_type="application/json")
        self.assertEqual([c["page"] for c in r.json()["cognates"]], ["found", "missing", "unchecked", "custom"])

    def test_command_reports_without_asking_on_dry_run(self):
        from io import StringIO
        from unittest import mock

        from django.core.management import call_command

        from dictionary import wiktionary

        self.make("answarān", "calque latin professor")
        out = StringIO()
        with mock.patch.object(wiktionary, "fetch", side_effect=AssertionError("no requests")):
            call_command("check_wiktionary", "--dry-run", stdout=out)
        self.assertIn("1 to check", out.getvalue())
        fetch, _ = fake_wiktionary({("professor", "Latin")})
        with mock.patch.object(wiktionary, "fetch", fetch):
            call_command("check_wiktionary", "--pause", "0", stdout=out)
        self.assertIn("1 words link to Wiktionary", out.getvalue())


@override_settings(GARINA_REQUIRE_2FA=False)
class SynonymTests(SignedInEditor, TestCase):
    def entry(self, headword, *glosses, kind="word"):
        data = {"headword": headword, "kind": kind, "parts_of_speech": [
            {"pos": "noun", "glosses": [{"text": g, "first_period": "classical"} for g in glosses]}]}
        r = self.client.post("/api/entries", data, content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def get(self, e):
        return self.client.get(f"/api/entries/{e['id']}").json()

    def test_bold_and_italics_do_not_count(self):
        a = self.entry("butei", "*forms the **past** tense*")
        self.assertEqual(a["parts_of_speech"][0]["glosses"][0]["text"], "*forms the **past** tense*")  # kept
        entry = Entry.objects.get(pk=a["id"])
        self.assertEqual((entry.search_text, entry.sort_meaning), ("butei | forms the past tense", "forms the past tense"))
        refresh_all_search()
        entry.refresh_from_db()
        self.assertEqual((entry.search_text, entry.sort_meaning), ("butei | forms the past tense", "forms the past tense"))
        self.assertEqual(gloss_key("**Window.**"), gloss_key("window"))

    def test_linked_both_ways_and_kept_when_not_sent(self):
        a = self.entry("aqnā", "window")
        b = self.entry("wintaqs", "opening", "Window.")
        full = {**{k: a[k] for k in ("headword", "kind")}, "parts_of_speech": [
            {"pos": "noun", "glosses": [{"text": "window", "first_period": "classical"}]}]}
        r = self.client.put(f"/api/entries/{a['id']}", {**full, "synonym_ids": [b["id"], a["id"]]},
                            content_type="application/json")
        self.assertEqual([s["headword"] for s in r.json()["synonyms"]], ["wintaqs"])  # never itself
        # the other side lists it too, with the meaning they share rather than its first one
        self.assertEqual(self.get(b)["synonyms"][0]["headword"], "aqnā")
        self.assertEqual(self.get(a)["synonyms"][0]["gloss"], "Window.")
        # a save without synonym_ids leaves them alone; an empty list unlinks both ways
        self.client.put(f"/api/entries/{a['id']}", full, content_type="application/json")
        self.assertEqual(len(self.get(b)["synonyms"]), 1)
        def words(**params):
            return sorted(i["headword"] for i in self.client.get("/api/entries", params).json()["items"])

        self.assertEqual(words(synonyms=True), ["aqnā", "wintaqs"])
        self.client.put(f"/api/entries/{a['id']}", {**full, "synonym_ids": []}, content_type="application/json")
        self.assertEqual(self.get(b)["synonyms"], [])
        self.assertEqual(words(synonyms=True), [])
        # homonyms: spelled the same as another entry
        self.entry("aqnā", "water")
        self.assertEqual(words(homonyms=True), ["aqnā", "aqnā"])

    def test_command_and_suggestions(self):
        from io import StringIO

        from django.core.management import call_command

        a = self.entry("a", "and")
        ja = self.entry("ja", "And ")
        self.entry("-qe", "and", kind="affix")  # an affix is not a word's synonym
        self.entry("ja", "and")  # spelled the same: a homonym, not a synonym
        self.entry("nau", "or")

        r = self.client.post("/api/synonyms/suggest", {"texts": ["and"], "headword": "a", "exclude_id": a["id"]},
                             content_type="application/json")
        self.assertEqual([e["headword"] for e in r.json()["entries"]], ["ja", "ja"])

        out = StringIO()
        call_command("link_synonyms", "--dry-run", stdout=out)
        self.assertIn("Would link 2 pairs", out.getvalue())  # a ~ ja, a ~ ja²
        self.assertEqual(self.get(a)["synonyms"], [])
        call_command("link_synonyms", stdout=out)
        self.assertEqual(sorted(s["id"] for s in self.get(ja)["synonyms"]), [a["id"]])
        call_command("link_synonyms", stdout=out)  # running again adds nothing
        self.assertIn("2 already linked", out.getvalue())


@override_settings(GARINA_REQUIRE_2FA=False)
class SynonymGroupTests(SignedInEditor, TestCase):
    def entry(self, headword, *glosses, **extra):
        data = {"headword": headword, "parts_of_speech": [
            {"pos": "noun", "glosses": [{"text": g, "first_period": "classical"}]} for g in glosses], **extra}
        r = self.client.post("/api/entries", data, content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def get(self, e):
        return self.client.get(f"/api/entries/{e['id']}").json()

    def save(self, e, status=200, **changes):
        """Save an entry as the editor would, with the groups it is in unless told otherwise."""
        now = self.get(e)
        r = self.client.put(f"/api/entries/{e['id']}", {
            "headword": now["headword"], "parts_of_speech": now["parts_of_speech"], **changes,
        }, content_type="application/json")
        self.assertEqual(r.status_code, status, r.content)
        return r.json()

    def words(self, e):
        return [s["headword"] for s in self.get(e)["synonyms"]]

    def pairs(self):
        return Entry.synonyms.through.objects.count() // 2

    def group(self, first, *others, meaning="window"):
        out = self.save(first, synonym_groups=[{"meaning": meaning, "add_ids": [o["id"] for o in others]}])
        return out["synonym_groups"][0]

    def test_all_are_synonyms_of_each_other_and_covered_pairs_go(self):
        a, b, c, d = (self.entry(w, "window") for w in "abcd")
        self.save(a, synonym_ids=[b["id"], d["id"]])
        group = self.group(a, b, c)
        self.assertEqual((group["meaning"], [e["headword"] for e in group["entries"]]), ("window", ["b", "c"]))
        self.assertEqual((self.words(a), self.words(b), self.words(c)), (["b", "c", "d"], ["a", "c"], ["a", "b"]))
        self.assertEqual([s["direct"] for s in self.get(a)["synonyms"]], [False, False, True])
        self.assertEqual(self.pairs(), 1)  # a ~ d; a ~ b is in the group
        # a client that knows nothing of groups sends all as pairs: nothing is doubled or lost
        self.save(a, synonym_ids=[b["id"], c["id"], d["id"]])
        self.assertEqual((self.pairs(), self.words(a)), (1, ["b", "c", "d"]))
        listed = self.client.get("/api/entries", {"synonyms": True}).json()["items"]
        self.assertEqual(sorted(i["headword"] for i in listed), ["a", "b", "c", "d"])

    def test_join_rename_and_leave(self):
        a, b, c, d = (self.entry(w, "window") for w in "abcd")
        group = self.group(a, b)
        before = self.get(b)["updated_at"]
        self.save(c, synonym_groups=[{"id": group["id"], "meaning": "opening", "add_ids": [d["id"]]}])
        self.assertEqual(self.words(b), ["a", "c", "d"])
        self.assertEqual(self.get(b)["synonym_groups"][0]["meaning"], "opening")
        # b changed too: someone who had it open can't save over that
        self.assertNotEqual(self.get(b)["updated_at"], before)
        self.save(b, 409, base_updated_at=before, synonym_groups=[])
        # leaving takes only the word itself out
        self.save(a, synonym_groups=[])
        self.assertEqual((self.words(a), self.words(b)), ([], ["c", "d"]))
        # two groups that share a word stay apart
        self.save(b, synonym_groups=[{"id": group["id"], "meaning": "opening"}, {"meaning": "eye", "add_ids": [a["id"]]}])
        self.assertEqual((self.words(a), self.words(b), self.words(c)), (["b"], ["a", "c", "d"], ["b", "d"]))

    def test_a_group_of_one_is_deleted(self):
        from dictionary.models import WordGroup

        a, b, c = (self.entry(w, "window") for w in "abc")
        group = self.group(a, b)
        self.save(a, synonym_groups=[])
        self.assertFalse(WordGroup.objects.exists())
        r = self.save(c, 400, synonym_groups=[{"id": group["id"], "meaning": "window"}])
        self.assertIn("no longer exists", r["detail"])
        self.save(a, synonym_groups=[{"meaning": "alone"}])  # needs another word
        self.assertFalse(WordGroup.objects.exists())
        self.group(a, b)
        self.client.delete(f"/api/entries/{b['id']}")
        self.assertFalse(WordGroup.objects.exists())
        self.assertEqual(self.get(a)["synonym_groups"], [])

    def test_homonyms_in_a_group_are_not_synonyms(self):
        a, a2, b = self.entry("a", "window"), self.entry("a", "window"), self.entry("b", "window")
        self.group(a, a2, b)
        self.assertEqual((self.words(a), self.words(b)), (["b"], ["a", "a"]))

    def test_split_and_merge(self):
        e = self.entry("alnas", "leaf", "window")
        b, c, d = self.entry("b", "window"), self.entry("c", "window"), self.entry("d", "leaf")
        self.save(e, synonym_groups=[
            {"meaning": "Window.", "add_ids": [b["id"], c["id"]]}, {"meaning": "", "add_ids": [d["id"]]},
            {"meaning": "something else", "add_ids": [b["id"], d["id"]]}])
        pos = self.get(e)["parts_of_speech"][1]["id"]
        r = self.client.post(f"/api/entries/{e['id']}/split", {"pos_id": pos}, content_type="application/json")
        new = r.json()
        self.assertEqual([s["headword"] for s in new["synonyms"]], ["b", "c"])
        # the group without a meaning goes by its words; the one that matches neither stays
        self.assertEqual(sorted(g["meaning"] for g in self.get(e)["synonym_groups"]), ["", "something else"])
        r = self.client.post(f"/api/entries/{new['id']}/merge", {"into": e["id"]}, content_type="application/json")
        self.assertEqual(len(r.json()["synonym_groups"]), 3)
        self.assertEqual(self.words(e), ["b", "c", "d"])

    def test_lookup_and_suggestions(self):
        a, b, c = self.entry("wintaqs", "window"), self.entry("aqna", "window"), self.entry("foo", "window")
        group = self.group(a, b)
        found = self.client.get("/api/synonyms/lookup", {"q": "wint"}).json()
        self.assertEqual([e["headword"] for e in found["entries"]], ["wintaqs"])
        self.assertEqual([e["headword"] for e in found["groups"][0]["entries"]], ["aqna", "wintaqs"])
        # by meaning: exactly that first, then with it as a word, then as the start of one
        for word, *glosses in (("d", "windowsill"), ("e", "glass", "big window"), ("f", "to see, window"), ("g", "bwindow")):
            self.entry(word, *glosses)
        found = self.client.get("/api/synonyms/lookup", {"q": "Window"}).json()
        self.assertEqual([(e["headword"], e["gloss"]) for e in found["entries"]], [
            ("aqna", "window"), ("foo", "window"), ("wintaqs", "window"), ("f", "to see, window"),
            ("e", "big window"), ("d", "windowsill")])
        self.assertEqual([g["id"] for g in found["groups"]], [group["id"]])
        # a word spelled so comes before those that mean it, and only once
        self.entry("windo", "window")
        found = self.client.get("/api/synonyms/lookup", {"q": "windo", "limit": 2}).json()
        self.assertEqual([e["headword"] for e in found["entries"]], ["windo", "aqna", "foo"])
        self.assertEqual(self.client.get("/api/synonyms/lookup", {"q": " "}).json(), {"entries": [], "groups": []})
        r = self.client.post("/api/synonyms/suggest", {"texts": ["Window."], "headword": "foo", "exclude_id": c["id"]},
                             content_type="application/json")
        self.assertEqual([g["id"] for g in r.json()["groups"]], [group["id"]])
        self.client.logout()
        self.assertEqual(self.client.get("/api/synonyms/lookup", {"q": "wint"}).status_code, 401)

    def test_command(self):
        from io import StringIO

        from django.core.management import call_command

        def run(*args):
            out = StringIO()
            call_command("link_synonyms", *args, stdout=out)
            return out.getvalue()

        a, b, c = (self.entry(w, "window") for w in "abc")
        x, y, z = (self.entry(w, "leaf") for w in "xyz")
        self.save(a, synonym_ids=[b["id"], c["id"]])
        self.save(b, synonym_ids=[a["id"], c["id"]])
        self.save(x, synonym_ids=[y["id"], z["id"]])  # y ~ z is missing
        self.assertIn("make 1 groups", run("--convert", "--dry-run"))
        self.assertEqual(self.pairs(), 5)
        run("--convert")
        self.assertEqual((self.pairs(), self.words(a), self.words(y)), (2, ["b", "c"], ["x"]))
        self.assertIn("make 0 groups", run("--convert", "--dry-run"))
        self.entry("d", "Window")
        self.assertIn("make 1 groups and add to 1", run("--dry-run"))
        run()
        self.assertEqual((self.pairs(), self.words(a), self.words(y)), (0, ["b", "c", "d"], ["x", "z"]))
        self.assertIn("Would link 0 pairs, make 0 groups and add to 0", run("--dry-run"))

    def see(self, e):
        return [s["headword"] for s in self.get(e)["see_also_entries"]]

    def test_words_under_see_also_work_like_synonyms(self):
        a, b, c, d = (self.entry(w, "window") for w in "abcd")
        self.save(a, see_also_entry_ids=[b["id"], d["id"], a["id"]])
        self.assertEqual((self.see(a), self.see(b), self.words(a)), (["b", "d"], ["a"], []))
        before = self.get(b)["updated_at"]
        out = self.save(a, see_also_groups=[{"meaning": "names", "add_ids": [b["id"], c["id"]]}])
        group = out["see_also_groups"][0]
        self.assertEqual((group["meaning"], [e["headword"] for e in group["entries"]]), ("names", ["b", "c"]))
        self.assertEqual([s["direct"] for s in out["see_also_entries"]], [False, False, True])  # a ~ b is covered
        self.assertEqual((self.see(b), self.see(c), self.words(c)), (["a", "c"], ["a", "b"], []))
        self.save(b, 409, base_updated_at=before)
        # not synonyms: not listed, found or suggested as such
        self.assertEqual(self.client.get("/api/entries", {"synonyms": True}).json()["items"], [])
        lookup = lambda **q: self.client.get("/api/synonyms/lookup", {"q": "names", **q})  # noqa: E731
        self.assertEqual(lookup().json()["groups"], [])
        self.assertEqual([g["id"] for g in lookup(relation="see_also").json()["groups"]], [group["id"]])
        self.assertEqual(lookup(relation="nonsense").status_code, 422)
        # saving only the synonyms leaves these alone, and the other way round
        self.save(a, synonym_ids=[], synonym_groups=[])
        self.assertEqual(self.see(a), ["b", "c", "d"])
        self.save(a, see_also_entry_ids=[], see_also_groups=[])
        self.assertEqual((self.see(a), self.see(b)), ([], ["c"]))

    def test_converting_a_group(self):
        a, b, c = (self.entry(w, "window") for w in "abc")
        group = self.group(a, b, c)
        self.save(b, see_also_entry_ids=[c["id"]])
        before = self.get(c)["updated_at"]
        same = {"id": group["id"], "meaning": "window"}
        self.save(a, synonym_groups=[], see_also_groups=[same])
        for e, others in ((a, ["b", "c"]), (b, ["a", "c"]), (c, ["a", "b"])):  # for all its words
            self.assertEqual((self.see(e), self.words(e)), (others, []))
        self.assertEqual(Entry.see_also_entries.through.objects.count(), 0)  # b ~ c is in the group now
        self.save(c, 409, base_updated_at=before)
        self.save(c, synonym_groups=[same], see_also_groups=[])
        self.assertEqual((self.words(a), self.see(a)), (["b", "c"], []))

    def test_split_and_merge_with_see_also(self):
        e = self.entry("alnas", "leaf", "window")
        b, c = self.entry("b", "window"), self.entry("c", "leaf")
        self.save(e, see_also_entry_ids=[c["id"]], see_also_groups=[{"meaning": "window", "add_ids": [b["id"]]}])
        pos = self.get(e)["parts_of_speech"][1]["id"]
        new = self.client.post(f"/api/entries/{e['id']}/split", {"pos_id": pos}, content_type="application/json").json()
        self.assertEqual((self.see(new), self.see(e)), (["b"], ["c"]))
        self.client.post(f"/api/entries/{new['id']}/merge", {"into": e["id"]}, content_type="application/json")
        self.assertEqual((self.see(e), self.words(e)), (["b", "c"], []))

    def test_command_leaves_see_also_alone(self):
        from io import StringIO

        from django.core.management import call_command

        a, b, c = (self.entry(w, "window") for w in "abc")
        self.save(a, see_also_groups=[{"meaning": "window", "add_ids": [b["id"], c["id"]]}])
        x, y, z = (self.entry(w, "leaf") for w in "xyz")
        self.save(x, see_also_entry_ids=[y["id"]])
        call_command("link_synonyms", stdout=StringIO())
        self.assertEqual((self.words(a), self.see(a)), ([], ["b", "c"]))
        self.assertEqual((self.words(x), self.words(z)), (["z"], ["x", "y"]))



@override_settings(GARINA_REQUIRE_2FA=False)
class SeeAlsoTests(SignedInEditor, TestCase):
    def post(self, see_also, **extra):
        data = {"headword": "aidrnjas", "see_also": see_also, **extra, "parts_of_speech": [
            {"pos": "noun", "glosses": [{"text": "edrinios", "first_period": "classical"}]}]}
        return self.client.post("/api/entries", data, content_type="application/json")

    def test_links_saved_in_order_and_kept_when_left_out(self):
        r = self.post([{"label": " Edrinios ", "url": "https://en.wikipedia.org/wiki/Edrinios"},
                       {"label": "", "url": "  "},  # empty row: left out
                       {"url": "https://example.org/calendar"}])
        self.assertEqual(r.status_code, 201, r.content)
        entry = r.json()
        self.assertEqual(entry["see_also"], [
            {"label": "Edrinios", "url": "https://en.wikipedia.org/wiki/Edrinios", "article": None},
            {"label": "", "url": "https://example.org/calendar", "article": None}])
        # a save without see_also (an older client) keeps them
        body = {**entry, "see_also": None, "etymology_link_ids": [], "borrowings": [], "cognates": []}
        body["parts_of_speech"] = [{"pos": "noun", "glosses": [{"text": "edrinios", "first_period": "classical"}]}]
        r = self.client.put(f"/api/entries/{entry['id']}", body, content_type="application/json")
        self.assertEqual(len(r.json()["see_also"]), 2, r.content)

    def test_only_web_links(self):
        r = self.post([{"label": "x", "url": "javascript:alert(1)"}])
        self.assertEqual(r.status_code, 400)
        self.assertIn("https://", r.json()["detail"])


@override_settings(GARINA_REQUIRE_2FA=False)
class EditConflictTests(SignedInEditor, TestCase):
    def body(self, entry, **changes):
        return {"headword": entry["headword"], "etymology": entry["etymology"],
                "base_updated_at": entry["updated_at"],
                "parts_of_speech": [{"pos": "noun", "glosses": [{"text": "first", "first_period": "classical"}]}],
                **changes}

    def put(self, entry_id, body):
        return self.client.put(f"/api/entries/{entry_id}", body, content_type="application/json")

    def test_stale_update_is_rejected(self):
        entry = self.make("tarnas", "")
        r = self.put(entry["id"], self.body(entry, etymology="editor A"))
        self.assertEqual(r.status_code, 200, r.content)
        # editor B still has the version from before A's save
        r = self.put(entry["id"], self.body(entry, etymology="editor B"))
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["code"], "conflict")
        self.assertEqual(self.client.get(f"/api/entries/{entry['id']}").json()["etymology"], "editor A")
        # "save mine anyway" sends no base version
        r = self.put(entry["id"], self.body(entry, etymology="editor B", base_updated_at=None))
        self.assertEqual(r.status_code, 200)

    def test_linking_a_synonym_changes_the_other_entry_too(self):
        a, b = self.make("akmas", ""), self.make("bakmas", "")
        r = self.put(a["id"], self.body(a, synonym_ids=[b["id"]]))
        self.assertEqual(r.status_code, 200, r.content)
        # an editor who opened b before the link was made would drop it: refused
        r = self.put(b["id"], self.body(b, synonym_ids=[]))
        self.assertEqual(r.status_code, 409)

    def test_update_of_deleted_entry_is_404(self):
        entry = self.make("gonas", "")
        self.client.delete(f"/api/entries/{entry['id']}")
        self.assertEqual(self.put(entry["id"], self.body(entry)).status_code, 404)
        self.assertFalse(Entry.objects.filter(pk=entry["id"]).exists())


@override_settings(GARINA_REQUIRE_2FA=False)
class InputLimitTests(SignedInEditor, TestCase):
    def post(self, **changes):
        data = {"headword": "limas", "parts_of_speech": [
            {"pos": "noun", "glosses": [{"text": "x", "first_period": "classical"}]}], **changes}
        return self.client.post("/api/entries", data, content_type="application/json")

    def test_oversized_input_is_refused(self):
        self.assertEqual(self.post(etymology="a" * 5001).status_code, 422)
        self.assertEqual(self.post(synonym_ids=list(range(1, 300))).status_code, 422)
        self.assertEqual(self.post(etymology_link_ids=[10**20]).status_code, 422)
        many = [{"text": f"m{i}", "first_period": "classical",
                 "subsenses": [{"text": f"s{i}.{j}", "first_period": "classical"} for j in range(5)]}
                for i in range(100)]
        r = self.post(parts_of_speech=[{"pos": "noun", "glosses": many}])
        self.assertEqual(r.status_code, 400)
        self.assertIn("at most", r.json()["detail"])
        cognates = [{"key": str(i), "language": f"Lang{i}", "form": "x"} for i in range(25)]
        self.assertEqual(self.post(cognates=cognates).status_code, 400)
        self.assertEqual(self.post(etymology="a" * 5000).status_code, 201)

    def test_huge_numbers_in_queries_are_not_server_errors(self):
        self.assertEqual(self.client.get("/api/entries", {"offset": "99999999999999999999"}).status_code, 422)
        self.assertEqual(self.client.get("/api/entries", {"formed_with": "99999999999999999999"}).status_code, 422)
        r = self.client.get("/api/entries/id-check", {"id": "99999999999999999999"})
        self.assertNotEqual(r.status_code, 500)

    def test_expanding_forms_stays_fast(self):
        import time

        start = time.perf_counter()
        self.assertEqual(expand_form("x" + "()" * 59), ["x"])
        expand_form("x" + "(a)" * 40)
        self.assertLess(time.perf_counter() - start, 0.5)
        self.assertEqual(self.post(headword="x" + "()" * 59).status_code, 201)

    def test_positions_for_many_mentions(self):
        from dictionary.wiktionary import _utf16, _utf16_positions

        text = "phoen. 𐤔𐤐𐤍 šap̄ān; 🏛️ latin professor " * 3
        js = _utf16_positions(text)
        self.assertEqual([js(i) for i in range(len(text) + 1)], [_utf16(text, i) for i in range(len(text) + 1)])


class ImportGuardTests(TestCase):
    def test_replace_refuses_to_discard_app_edits(self):
        from django.core.management import CommandError, call_command

        entry = Entry.objects.create(headword="kept", source=Entry.Source.MANUAL)
        with self.assertRaisesMessage(CommandError, "--discard-app-edits"):
            call_command("import_sheets", classical="/nonexistent.csv", neo="/nonexistent.csv", replace=True)
        self.assertTrue(Entry.objects.filter(pk=entry.pk).exists())


@override_settings(GARINA_REQUIRE_2FA=False)
class BulkTagTests(SignedInEditor, TestCase):
    def setUp(self):
        super().setUp()
        self.tag = Tag.objects.create(name="name", emoji="🏷️")
        self.a = self.make("marānā", "")
        self.b = self.make("bāgs", "")
        self.c1, self.c2 = self.make("lūnas", ""), self.make("lunas", "")
        self.homonym = self.make("bāgs", "")

    def post(self, text, apply):
        return self.client.post(f"/api/tags/{self.tag.pk}/words", {"text": text, "apply": apply},
                                content_type="application/json")

    def test_preview_changes_nothing_then_apply_tags_and_records(self):
        text = "marānā\n# a comment\nbags, nowhere\n\nluna\nlunas\nMarānā\n"
        r = self.post(text, False)
        self.assertEqual(r.status_code, 200, r.content)
        p = r.json()
        self.assertEqual(p["missing"], ["nowhere", "luna"])
        self.assertEqual(p["homonyms"], ["bags"])
        self.assertEqual(p["unaccented"], [{"word": "bags", "headword": "bāgs"}])
        self.assertEqual(p["meanings_to_tag"], 4)  # marānā, both bāgs, lunas (exact, not lūnas)
        self.assertEqual((p["words"], p["words_found"], p["entries"]), (6, 4, 4))  # Marānā repeats marānā; bags is 2 entries
        self.assertEqual(self.tag.glosses.count(), 0)

        before = self.client.get(f"/api/entries/{self.a['id']}").json()["updated_at"]
        r = self.post(text, True)
        self.assertEqual(r.json()["entries_to_change"], 4)
        self.assertEqual(self.tag.glosses.count(), 4)
        self.assertNotEqual(self.client.get(f"/api/entries/{self.a['id']}").json()["updated_at"], before)
        self.assertEqual(Revision.objects.filter(entry_id=self.a["id"], action="updated").count(), 1)
        # again: nothing new
        self.assertEqual(self.post(text, True).json()["meanings_to_tag"], 0)

    def test_unticked_meanings_are_skipped(self):
        p = self.post("bāgs", False).json()
        rows = p["to_confirm"]  # both homonyms offered
        self.assertEqual([r["homonym"] for r in rows], [True, True])
        skip = [rows[1]["meanings"][0]["id"]]
        r = self.client.post(f"/api/tags/{self.tag.pk}/words", {"text": "bāgs", "apply": True, "skip": skip},
                             content_type="application/json").json()
        self.assertEqual((r["meanings_to_tag"], r["skipped"], r["entries_to_change"]), (1, 1, 1))
        self.assertEqual(list(self.tag.glosses.values_list("pk", flat=True)), [rows[0]["meanings"][0]["id"]])

    def test_ambiguous_without_accents_is_left_out(self):
        p = self.post("lunás", False).json()  # matches neither exactly; lūnas and lunas both loosely
        self.assertEqual(p["ambiguous"], ["lunás"])
        self.assertEqual(p["meanings_to_tag"], 0)

    def test_editors_only(self):
        self.client.post("/api/auth/logout", content_type="application/json")
        self.assertIn(self.post("marānā", True).status_code, (401, 403))
        self.assertEqual(self.tag.glosses.count(), 0)


class CompareMentionTests(TestCase):
    def test_cues_mark_words_as_compared_until_the_clause_ends(self):
        from dictionary.text import etymology_mentions

        def compared(text):
            return [w for w, _, derived in etymology_mentions(text) if not derived]

        self.assertEqual(compared('grgas "jagged, fierce" + -ān, cf. crgān'), ["crgān"])
        self.assertEqual(compared("cf. talkā; bāgs + -is"), ["talkā"])
        self.assertEqual(compared("bāgs (compare crgān) + -is"), ["crgān"])
        self.assertEqual(compared("see also nwaldas, marānā"), ["nwaldas", "marānā"])
        self.assertEqual(compared("bāgs + -is\nCf crgān"), ["crgān"])
        self.assertEqual(compared("akin to marānā; from bāgs"), ["marānā"])
        self.assertEqual(compared("bāgs + -is"), [])

    def test_square_brackets_belong_to_the_word(self):
        from dictionary.text import etymology_mentions

        words = lambda text: [w for w, _, _ in etymology_mentions(text)]
        self.assertEqual(words('w[i]- + jugatei "to join"'), ["wi-", "jugatei"])
        self.assertEqual(words("bad[jās] + aqjā"), ["badjās", "aqjā"])  # not jās
        self.assertEqual(words("tan + [a]na; ferqunjā + -[e]ts"), ["tan", "ana", "ferqunjā", "-ets"])
        self.assertEqual([d for _, _, d in etymology_mentions("grgas, cf. w[i]-")], [True, False])


@override_settings(GARINA_REQUIRE_2FA=False)
class CompareLinkTests(SignedInEditor, TestCase):
    def setUp(self):
        super().setUp()
        self.grgas, self.an, self.crgan = self.make("grgas", ""), self.make("-ān", ""), self.make("crgān", "")

    def test_suggestions_and_saving_keep_the_kind(self):
        text = 'grgas "jagged" + -ān, cf. crgān'
        r = self.client.post("/api/etymology/suggest", {"text": text}, content_type="application/json").json()
        self.assertEqual({s["headword"]: s["derived"] for s in r}, {"grgas": True, "-ān": True, "crgān": False})

        data = {"headword": "grgān", "etymology": text,
                "etymology_link_ids": [s["id"] for s in r], "etymology_compare_ids": [self.crgan["id"]],
                "parts_of_speech": [{"pos": "noun", "glosses": [{"text": "x", "first_period": "classical"}]}]}
        made = self.client.post("/api/entries", data, content_type="application/json").json()
        self.assertEqual({l["headword"]: l["derived"] for l in made["etymology_links"]},
                         {"grgas": True, "-ān": True, "crgān": False})
        # derived terms: only where it is formed from the word
        get = lambda e: self.client.get(f"/api/entries/{e['id']}").json()
        self.assertEqual([d["headword"] for d in get(self.grgas)["derivatives"]], ["grgān"])
        self.assertEqual(get(self.crgan)["derivatives"], [])
        self.assertEqual(self.ids(formed_with=self.crgan["id"]), [])
        self.assertEqual(self.ids(formed_with=self.grgas["id"]), ["grgān"])

    def test_relink_and_migration_mark_comparisons(self):
        from django.apps import apps
        from dictionary.models import EtymologyLink

        mark = importlib.import_module("dictionary.migrations.0010_etymology_link_kind").mark_comparisons
        entry = Entry.objects.create(headword="grgān", etymology="grgas + -ān, cf. crgān")
        relink_etymologies()
        flags = lambda: dict(EtymologyLink.objects.filter(from_entry=entry).values_list("to_entry__headword", "derived"))
        self.assertEqual(flags(), {"grgas": True, "-ān": True, "crgān": False})
        # links made before the flag existed were all "derived": the migration sorts them out
        EtymologyLink.objects.update(derived=True)
        mark(apps, None)
        self.assertEqual(flags(), {"grgas": True, "-ān": True, "crgān": False})


@override_settings(GARINA_REQUIRE_2FA=False)
class LanguageAliasTests(SignedInEditor, TestCase):
    def test_added_name_links_existing_words_and_clashes_are_refused(self):
        from dictionary.models import Language

        french = Language.objects.create(name="French")
        Language.objects.create(name="Latin")
        word = self.make("akrgēn", "calque fr oxygène; akras + -gēn")
        self.make("frmān", "fr- + mān")  # the Oderian prefix, not French
        put = lambda body: self.client.put(f"/api/languages/{french.pk}", {"name": "French", **body},
                                           content_type="application/json")
        r = put({"aliases": ["fr."]})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((r.json()["aliases"], r.json()["linked"]), (["fr"], 1))
        self.assertEqual([(b["language"], b["kind"]) for b in self.client.get(f"/api/entries/{word['id']}").json()["borrowings"]],
                         [("French", "calque")])
        self.assertEqual(put({"aliases": ["fr"]}).json()["linked"], 0)  # nothing new
        r = put({"aliases": ["fr", "latin"]})
        self.assertEqual(r.status_code, 400)
        self.assertIn("Latin", r.json()["detail"])
        # renaming keeps the old name as another name
        r = self.client.put(f"/api/languages/{french.pk}", {"name": "Français", "aliases": ["fr"]},
                            content_type="application/json").json()
        self.assertEqual(r["aliases"], ["French", "fr"])


class PieRewriteTests(TestCase):
    def test_bare_pie_forms_get_the_language_and_an_asterisk(self):
        from dictionary.text import add_pie_prefix as f

        cases = {
            "swéḱruh₂": "pie *swéḱruh₂",
            "h̥₁gʷnis ← h₁n̥gʷnís": "pie *h̥₁gʷnis ← *h₁n̥gʷnís",
            "h₁és-; bʰ(e)wh₂-": "pie *h₁és-; pie *bʰ(e)wh₂-",
            "h₂éh₂th₂el- + -ām": "pie *h₂éh₂th₂el- + -ām",
            "? (*wis(s)léh₂)": "? pie (*wis(s)léh₂)",
            "Hé/óliseh₂ (substrate?)": "pie *Hé/óliseh₂ (substrate?)",
            "*h₂wes-": "pie *h₂wes-",
            # left alone: other languages, Oderian words, unstarred non-PIE starts
            "pgmc *sīlą": "pgmc *sīlą",
            "mari + -eh₂neh₂": "mari + -eh₂neh₂",
            "*ersitei ← h₁erséye-": "*ersitei ← h₁erséye-",
            "calque fr oxygène": "calque fr oxygène",
            "pie *h₂wes-": "pie *h₂wes-",
        }
        for before, after in cases.items():
            self.assertEqual(f(before), after, before)
            self.assertEqual(f(after), after, after)  # running it again changes nothing

    def test_root_key_ignores_accents_and_asterisk(self):
        from dictionary.text import root_key

        self.assertEqual(root_key("*h₂wés-"), root_key("h₂wes-"))
        self.assertNotEqual(root_key("*ḱewh₁-"), root_key("*kewh₁-"))  # a palatal is another sound


class RootParsingTests(TestCase):
    def test_roots_are_read_from_wiktionary_templates(self):
        from dictionary.roots import parse_root

        self.assertEqual(parse_root("{{etymon|ine-pro|id=water|:af|*wed-<id:water>|*-r̥<id:mass nouns>|pos=word}}", "*wódr̥"),
                         ("root", "*wed-", "water"))
        self.assertEqual(parse_root("{{etymon|ine-pro|id=dwell|pos=root}}", "*h₂wes-"), ("root", "*h₂wes-", "dwell"))
        self.assertEqual(parse_root("From {{suffix|ine-pro|*ǵenh₁-|*-tis|t1=to produce|pos2=x}}.", "*ǵénh₁tis"),
                         ("root", "*ǵenh₁-", "to produce"))
        self.assertEqual(parse_root("{{etymon|ine-pro|:af|*swéḱuros<id:father-in-law>|*-eh₂}}", "*sweḱrúh₂"),
                         ("word", "*swéḱuros", ""))
        self.assertIsNone(parse_root("{{etymon|ine-pro|id=father-in-law|pos=word}}", "*swéḱuros"))
        self.assertIsNone(parse_root(None, "*x"))


@override_settings(GARINA_REQUIRE_2FA=False)
class RootApiTests(SignedInEditor, TestCase):
    def setUp(self):
        super().setUp()
        from dictionary.models import Language

        self.pie = Language.objects.get(ancestor=True)
        self.word = self.make("wesus", "pie *h₂wésus")
        self.other = self.make("wastam", "pie *h₂wéstu")

    def test_inherited_roots_filters_and_merging(self):
        word = self.client.get(f"/api/entries/{self.word['id']}").json()
        self.assertEqual([(b["language"], b["kind"]) for b in word["borrowings"]], [])  # detection is the editor's choice
        r = self.client.post("/api/roots", {"form": "h₂wes-", "meaning": "to dwell"}, content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        root = r.json()
        self.assertEqual(root["form"], "*h₂wes-")
        dup = self.client.post("/api/roots", {"form": "*h₂wés-"}, content_type="application/json")
        self.assertEqual(dup.status_code, 400)  # the same root, accents aside

        body = {"headword": "wesus", "etymology": "pie *h₂wésus", "base_updated_at": word["updated_at"],
                "borrowings": [{"language": "pie", "kind": "borrowing"}], "root_ids": [root["id"]],
                "parts_of_speech": [{"pos": "noun", "glosses": [{"text": "x", "first_period": "classical"}]}]}
        saved = self.client.put(f"/api/entries/{self.word['id']}", body, content_type="application/json").json()
        self.assertEqual([r["form"] for r in saved["roots"]], ["*h₂wes-"])
        # PIE is an ancestor: whatever was chosen, the word is inherited
        self.assertEqual([(b["language"], b["kind"]) for b in saved["borrowings"]], [("Proto-Indo-European", "inherited")])
        self.assertEqual(self.ids(root=root["id"]), ["wesus"])
        self.assertEqual(self.ids(etym_type="inherited"), ["wesus"])
        self.assertEqual(self.ids(no_root=True), [])

        # a second spelling, merged into the first
        other = self.client.post("/api/roots", {"form": "*h₂ews-"}, content_type="application/json").json()
        r = self.client.post(f"/api/roots/{other['id']}/words", {"text": "wastam\nnowhere", "apply": True},
                             content_type="application/json").json()
        self.assertEqual((r["to_add"], r["missing"]), (1, ["nowhere"]))
        merged = self.client.post(f"/api/roots/{other['id']}/merge", {"into": root["id"]}, content_type="application/json").json()
        self.assertEqual((merged["form"], merged["count"]), ("*h₂wes-", 2))
        self.assertEqual(self.ids(root=root["id"]), ["wastam", "wesus"])

    def test_pie_migration_rewrites_and_marks_inherited(self):
        from django.apps import apps
        from dictionary.models import Borrowing, Revision

        rewrite = importlib.import_module("dictionary.migrations.0013_pie_etymologies").rewrite
        bare = Entry.objects.create(headword="swekrū", etymology="swéḱruh₂")
        rewrite(apps, None)
        bare.refresh_from_db()
        self.assertEqual(bare.etymology, "pie *swéḱruh₂")
        self.assertEqual(set(Borrowing.objects.filter(kind="inherited").values_list("entry__headword", flat=True)),
                         {"swekrū", "wesus", "wastam"})
        self.assertTrue(Revision.objects.filter(entry=bare, action="updated").exists())


@override_settings(GARINA_REQUIRE_2FA=False)
class HomonymousRootTests(SignedInEditor, TestCase):
    def post(self, form, meaning=""):
        return self.client.post("/api/roots", {"form": form, "meaning": meaning}, content_type="application/json")

    def test_roots_with_one_form_are_told_apart_by_meaning(self):
        from dictionary.models import Language
        from dictionary.roots import get_or_create_root

        self.assertEqual(self.post("h₃ed-").status_code, 201)
        r = self.post("h₃ed-", "to smell")  # the first has no meaning yet: ambiguous
        self.assertEqual(r.status_code, 400)
        self.assertIn("without a meaning", r.json()["detail"])
        bite = self.client.get("/api/roots").json()[0]
        self.client.put(f"/api/roots/{bite['id']}", {"form": "*h₃ed-", "meaning": "to bite"}, content_type="application/json")
        smell = self.post("*h₃éd-", "to smell")
        self.assertEqual(smell.status_code, 201, smell.content)
        self.assertEqual(self.post("h₃ed-", "smell").status_code, 400)  # the same meaning
        self.assertEqual(self.post("h₃ed-").status_code, 400)  # a third needs a meaning
        # Wiktionary's short meanings pick the right one; a new one makes a third
        pie = Language.objects.get(ancestor=True)
        self.assertEqual(get_or_create_root(pie, "*h₃ed-", "bite")[0].pk, bite["id"])
        self.assertEqual(get_or_create_root(pie, "*h₃ed-", "smell")[0].pk, smell.json()["id"])
        self.assertEqual(get_or_create_root(pie, "*h₃ed-", ""), (None, False))
        self.assertTrue(get_or_create_root(pie, "*h₃ed-", "hate")[1])


class WiktionaryAnswerTests(TestCase):
    def test_answers_reach_every_title_asked(self):
        from dictionary.wiktionary import asked_titles

        query = {
            "normalized": [{"fromencoded": True, "from": "Reconstruction%3AProto-Indo-European%2Fh%E2%82%83ewg%CC%81-",
                            "to": "Reconstruction:Proto-Indo-European/h₃ewǵ-"}],
            "redirects": [{"from": "Reconstruction:Proto-Indo-European/h₂ógeh₂", "to": "Reconstruction:Proto-Indo-European/h₂ógr̥"}],
        }
        asked = ["Reconstruction:Proto-Indo-European/h₂ógr̥", "Reconstruction:Proto-Indo-European/h₂ógeh₂",
                 "Reconstruction:Proto-Indo-European/h₃ewǵ-"]
        answers = asked_titles(query, asked)
        self.assertEqual(answers["Reconstruction:Proto-Indo-European/h₂ógr̥"], asked[:2])
        self.assertEqual(answers["Reconstruction:Proto-Indo-European/h₃ewǵ-"], [asked[2]])


@override_settings(GARINA_REQUIRE_2FA=False)
class PictureTests(SignedInEditor, TestCase):
    def setUp(self):
        import tempfile

        super().setUp()
        self.folder = tempfile.TemporaryDirectory()
        self.settings = override_settings(GARINA_PICTURES_DIR=self.folder.name)
        self.settings.enable()

    def tearDown(self):
        self.settings.disable()
        self.folder.cleanup()

    def upload(self, data, name="p.jpg"):
        from django.core.files.uploadedfile import SimpleUploadedFile

        return self.client.post("/api/pictures", {"file": SimpleUploadedFile(name, data)})

    def photo(self, size=(3000, 2000), fmt="JPEG", **save):
        from io import BytesIO
        from PIL import Image

        out = BytesIO()
        Image.new("RGB", size, (90, 140, 60)).save(out, fmt, **save)
        return out.getvalue()

    def save_with(self, entry, pictures):
        entry = self.client.get(f"/api/entries/{entry['id']}").json()
        gloss = entry["parts_of_speech"][0]["glosses"][0]
        body = {"headword": entry["headword"], "base_updated_at": entry["updated_at"],
                "parts_of_speech": [{"id": entry["parts_of_speech"][0]["id"], "pos": "noun", "glosses": [
                    {"id": gloss["id"], "text": gloss["text"], "first_period": "classical", "pictures": pictures}]}]}
        r = self.client.put(f"/api/entries/{entry['id']}", body, content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()["parts_of_speech"][0]["glosses"][0]["pictures"]

    def test_library_upload_use_and_delete(self):
        from PIL import Image
        from dictionary import pictures
        from dictionary.models import Picture

        exif = Image.Exif()
        exif[0x010F] = "PhoneMaker"  # camera make: must not survive
        r = self.upload(self.photo(exif=exif.tobytes()), "henbane_in-flower.jpg")
        self.assertEqual(r.status_code, 201, r.content)
        up = r.json()
        self.assertEqual((up["width"], up["height"], up["title"]), (1600, 1067, "henbane in flower"))
        self.assertEqual(max(up["thumb_width"], up["thumb_height"]), 480)
        served = self.client.get(up["url"])
        self.assertEqual((served.status_code, served["Content-Type"]), (200, "image/webp"))
        stored = Image.open(pictures.path_for(Picture.objects.get().name))
        self.assertEqual((stored.format, len(stored.getexif())), ("WEBP", 0))

        details = {"title": "Henbane", "description": "Henbane in flower", "translation": "x", "author": "Jane Doe",
                   "licence": "CC BY-SA 4.0", "licence_url": "https://creativecommons.org/licenses/by-sa/4.0/",
                   "source_url": "https://commons.wikimedia.org/wiki/File:Henbane.jpg"}
        self.assertEqual(self.client.put(f"/api/pictures/{up['id']}", {**details, "licence_url": "javascript:x"},
                                         content_type="application/json").status_code, 400)
        self.client.put(f"/api/pictures/{up['id']}", details, content_type="application/json")

        # one picture, two meanings; a meaning's own caption, else the description
        a, b = self.make("belās", ""), self.make("belenā", "")
        first = self.save_with(a, [{"id": up["id"]}])[0]
        self.assertEqual((first["default_caption"], first["default_translation"]), ("Henbane in flower", "x"))
        shown = self.save_with(b, [{"id": up["id"], "caption": " raudas **abāl** ", "translation": "red **apple**"}, {"id": 999999}])
        self.assertEqual([(p["caption"], p["caption_translation"], p["author"], p["licence"]) for p in shown],
                         [("raudas **abāl**", "red **apple**", "Jane Doe", "CC BY-SA 4.0")])
        listed = self.client.get("/api/pictures", {"q": "henbane"}).json()
        self.assertEqual({u["headword"] for u in listed["items"][0]["uses"]}, {"belās", "belenā"})
        self.assertEqual(self.client.get("/api/pictures", {"unused": True}).json()["count"], 0)

        # off a meaning, it stays in the library; deleting it takes it off everywhere
        self.assertEqual(self.save_with(a, []), [])
        self.assertEqual(Picture.objects.count(), 1)
        self.assertEqual(self.client.delete(f"/api/pictures/{up['id']}").status_code, 204)
        self.assertEqual(self.client.get(f"/api/entries/{b['id']}").json()["parts_of_speech"][0]["glosses"][0]["pictures"], [])
        self.assertEqual(self.client.get(up["url"]).status_code, 404)

    def test_replacing_the_file_updates_every_use(self):
        import os
        from django.core.files.uploadedfile import SimpleUploadedFile

        def replace(picture_id, data):
            return self.client.post(f"/api/pictures/{picture_id}/file", {"file": SimpleUploadedFile("new.png", data)})

        def card(entry):
            head = self.client.get(f"/api/share/head/entry/{entry['id']}").content.decode()
            return head.split("/card?v=")[1].split('"')[0]

        up = self.upload(self.photo((800, 600)), "henbane.jpg").json()
        self.client.put(f"/api/pictures/{up['id']}", {"title": "Henbane", "author": "Jane Doe", "licence": "CC0 1.0"},
                        content_type="application/json")
        a, b = self.make("belās", ""), self.make("belenā", "")
        self.save_with(a, [{"id": up["id"], "caption": "own caption"}])
        self.save_with(b, [{"id": up["id"]}])
        old_card = card(a)

        # a file that is refused changes nothing
        self.assertEqual(replace(up["id"], b"not a picture").status_code, 400)
        self.assertEqual(self.client.get(up["url"]).status_code, 200)

        r = replace(up["id"], self.photo((300, 500), "PNG"))
        self.assertEqual(r.status_code, 200, r.content)
        new = r.json()
        self.assertEqual((new["id"], new["title"], new["author"], new["licence"]), (up["id"], "Henbane", "Jane Doe", "CC0 1.0"))
        self.assertEqual((new["width"], new["height"], new["thumb_width"], new["thumb_height"]), (300, 500, 288, 480))
        self.assertEqual({u["headword"] for u in new["uses"]}, {"belās", "belenā"})
        self.assertNotEqual(new["url"], up["url"])  # browsers keep the old address for good
        for entry, caption in ((a, "own caption"), (b, "")):
            shown = self.client.get(f"/api/entries/{entry['id']}").json()["parts_of_speech"][0]["glosses"][0]["pictures"]
            self.assertEqual([(p["url"], p["thumb"], p["caption"]) for p in shown], [(new["url"], new["thumb"], caption)])
        self.assertNotEqual(card(a), old_card)  # link previews are drawn again
        self.assertEqual(self.client.get(new["url"]).status_code, 200)
        self.assertEqual(self.client.get(up["url"]).status_code, 404)
        self.assertEqual(len(os.listdir(self.folder.name)), 2)

        self.assertEqual(replace(999999, self.photo((40, 30))).status_code, 404)
        self.client.post("/api/auth/logout", content_type="application/json")
        self.assertIn(replace(up["id"], self.photo((40, 30))).status_code, (401, 403))

    def test_only_real_pictures_are_taken(self):
        svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
        self.assertEqual(self.upload(svg, "x.svg").status_code, 400)
        self.assertEqual(self.upload(b"GIF89a not really", "x.gif").status_code, 400)
        self.assertEqual(self.upload(self.photo((40, 30), "PNG"), "x.png").status_code, 201)
        self.assertEqual(self.client.get("/api/picture-files/../../db.sqlite3").status_code, 404)
        self.client.post("/api/auth/logout", content_type="application/json")
        self.assertIn(self.upload(self.photo((40, 30))).status_code, (401, 403))
        self.assertIn(self.client.get("/api/pictures").status_code, (401, 403))

    def test_commons_import_reads_the_credit(self):
        from unittest import mock
        from dictionary import commons

        api = {"query": {"pages": [{"title": "File:Hyoscyamus niger.jpg", "imagerepository": "local", "imageinfo": [{
            "thumburl": "https://thumb.wikimedia.org/wikipedia/commons/thumb/a/ab/H.jpg/1920px-H.jpg?utm_source=x",
            "extmetadata": {
                "Artist": {"value": '<a href="//commons.wikimedia.org/wiki/User:Jane">Jane&nbsp;Doe</a>'},
                "LicenseShortName": {"value": "CC BY-SA 4.0"},
                "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/4.0"},
                "ImageDescription": {"value": "<div lang='en'>Henbane <b>in flower</b></div>"},
                "Restrictions": {"value": "personality"},
            }}]}]}}
        photo = self.photo((2000, 1500))

        def fake_get(url, *, limit=None):
            return json.dumps(api).encode() if "api.php" in url else photo

        with mock.patch.object(commons, "_get", side_effect=fake_get):
            r = self.client.post("/api/pictures/commons", {"url": "https://en.wikipedia.org/wiki/Henbane#/media/File:Hyoscyamus_niger.jpg"},
                                 content_type="application/json")
            self.assertEqual(r.status_code, 200, r.content)
            out = r.json()
            again = self.client.post("/api/pictures/commons", {"url": "File:Hyoscyamus niger.jpg"}, content_type="application/json").json()
        p = out["picture"]
        self.assertEqual((p["author"], p["licence"], p["description"]), ("Jane Doe", "CC BY-SA 4.0", "Henbane in flower"))
        self.assertEqual(p["source_url"], "https://commons.wikimedia.org/wiki/File:Hyoscyamus_niger.jpg")
        self.assertTrue(out["new"] and out["warnings"])
        self.assertEqual((again["new"], again["picture"]["id"]), (False, p["id"]))  # not imported twice
        self.assertEqual(self.client.post("/api/pictures/commons", {"url": "https://example.com/x.jpg"},
                                          content_type="application/json").status_code, 400)


@override_settings(GARINA_REQUIRE_2FA=False)
class ShareTests(SignedInEditor, TestCase):
    def test_link_preview_tags_and_card(self):
        from io import BytesIO
        from PIL import Image

        from dictionary.share import MISSING

        word = self.make("abāl", "pie *h₂ébōl")
        self.client.post("/api/auth/logout", content_type="application/json")  # visitors' view
        head = self.client.get(f"/api/share/head/entry/{word['id']}")
        self.assertEqual(head.status_code, 200)
        text = head.content.decode()
        self.assertIn("<title>abāl · Oderian</title>", text)
        self.assertIn('<meta property="og:title" content="abāl" />', text)
        self.assertIn('og:description" content="abāl (noun) · Classical word, first attested', text)
        self.assertIn(f"https://testserver/api/share/entry/{word['id']}/card?v=", text)
        self.assertIn("from pie *h₂ébōl", text)
        self.assertIn('name="theme-color" content="#8a3ffc"', text)

        gone = self.client.get("/api/share/head/entry/999999")  # the site's tags, never an error
        self.assertEqual(gone.status_code, 200)
        self.assertIn("<title>Oderian</title>", gone.content.decode())
        # … but marked, so that the web server answers 404; only what is missing is
        self.assertTrue(gone.content.decode().startswith(MISSING))
        self.assertFalse(text.startswith(MISSING))
        for path, missing in (("", False), ("/section/works", False), ("/section/Works", False), ("/page/About", False),
                              ("/article/nothing", True), ("/category/nothing", True), ("/work/nothing", True),
                              ("/author/nothing", True), ("/variety/nothing", True), ("/page/nothing", True)):
            with self.subTest(path):
                tags = self.client.get(f"/api/share/head{path}")
                self.assertEqual((tags.status_code, tags.content.decode().startswith(MISSING)), (200, missing))

        card = self.client.get(f"/api/share/entry/{word['id']}/card")
        self.assertEqual((card.status_code, card["Content-Type"]), (200, "image/png"))
        self.assertEqual(Image.open(BytesIO(card.content)).size, (1200, 630))
        self.assertEqual(self.client.get("/api/share/card").status_code, 200)
        self.assertEqual(self.client.get("/api/share/entry/999999/card").status_code, 404)

    def test_text_is_escaped(self):
        from dictionary.share import head_tags

        data = {"headword": 'a"<b>', "homonym": 2, "first_period": None, "parts_of_speech": [], "borrowings": [], "etymology": ""}

        class E:
            id, updated_at = 5, __import__("django.utils.timezone", fromlist=["now"]).now()

        tags = head_tags(base="https://x", entry=E, data=data)
        self.assertIn('content="a&quot;&lt;b&gt;²"', tags)
        self.assertNotIn("<b>", tags)


@override_settings(GARINA_REQUIRE_2FA=False)
class SplitAndMergeTests(SignedInEditor, TestCase):
    def post(self, url, data, status):
        r = self.client.post(url, data, content_type="application/json")
        self.assertEqual(r.status_code, status, r.content)
        return r.json()

    def entry(self, headword, *parts, **over):
        data = {"headword": headword, "parts_of_speech": [
            {"pos": pos, "glosses": [{"text": text, "first_period": period}]} for pos, text, period in parts], **over}
        return self.post("/api/entries", data, 201)

    def get(self, entry_id):
        return self.client.get(f"/api/entries/{entry_id}").json()

    def test_split(self):
        base = self.entry("base", ("noun", "base", "classical"))
        other = self.entry("wīdis", ("noun", "sight", "neo"))
        both = self.entry("same", ("noun", "leaf", "neo"))
        e = self.entry(
            "alnas", ("adjective", "other", "classical"), ("noun", "sight", "neo"),
            etymology="base + -nas", etymology_link_ids=[base["id"]], notes="A note",
            borrowings=[{"language": "latin"}], synonym_ids=[other["id"], both["id"]],
            cognates=[{"key": "a", "language": "Proto-Celtic", "form": "*alnos"},
                      {"key": "b", "parent": "a", "language": "Welsh", "form": "all"}])
        noun = e["parts_of_speech"][1]
        new = self.post(f"/api/entries/{e['id']}/split", {"pos_id": noun["id"]}, 201)
        old = self.get(e["id"])
        self.assertEqual([p["id"] for p in new["parts_of_speech"]], [noun["id"]])
        self.assertEqual(new["parts_of_speech"][0]["glosses"][0]["id"], noun["glosses"][0]["id"])
        self.assertEqual([p["pos"] for p in old["parts_of_speech"]], ["adjective"])
        self.assertEqual((old["homonym"], new["homonym"]), (1, 2))
        self.assertEqual((old["first_period"], new["first_period"]), ("classical", "neo"))
        for x in (old, new):
            self.assertEqual(x["etymology"], "base + -nas")
            self.assertEqual([b["language"] for b in x["borrowings"]], ["latin"])
            self.assertEqual([link["id"] for link in x["etymology_links"]], [base["id"]])
            self.assertEqual([c["form"] for c in x["cognates"]], ["*alnos", "all"])
            self.assertEqual(x["cognates"][1]["parent_id"], x["cognates"][0]["id"])
        self.assertEqual((old["notes"], new["notes"]), ("A note", ""))
        # the synonym goes with the meaning it shares; one linked for another reason stays
        self.assertEqual([s["id"] for s in new["synonyms"]], [other["id"]])
        self.assertEqual([s["id"] for s in old["synonyms"]], [both["id"]])
        # found by its own meaning only
        self.assertEqual([i["id"] for i in self.client.get("/api/entries", {"q": "sight", "period": "neo"}).json()["items"]
                          if i["headword"] == "alnas"], [new["id"]])
        self.assertEqual(Revision.objects.get(entry=e["id"], action="split").snapshot["headword"], "alnas")
        # one part of speech left: nothing to split; nor another entry's part
        self.post(f"/api/entries/{e['id']}/split", {"pos_id": old["parts_of_speech"][0]["id"]}, 400)
        self.post(f"/api/entries/{e['id']}/split", {"pos_id": noun["id"]}, 400)

    def test_split_as_derived(self):
        base = self.entry("base", ("noun", "base", "classical"))
        e = self.entry(
            "alnas", ("adjective", "other", "classical"), ("noun", "sight", "neo"),
            etymology="base + -nas", etymology_link_ids=[base["id"]], borrowings=[{"language": "latin"}],
            cognates=[{"key": "a", "language": "Welsh", "form": "all"}])
        body = {"pos_id": e["parts_of_speech"][1]["id"], "etymology": "derived"}
        self.post(f"/api/entries/{e['id']}/split", {**body, "etymology": "other"}, 422)
        new = self.post(f"/api/entries/{e['id']}/split", body, 201)
        self.assertEqual(new["etymology"], "alnas")
        self.assertEqual([(link["id"], link["derived"]) for link in new["etymology_links"]], [(e["id"], True)])
        self.assertEqual((new["borrowings"], new["cognates"]), ([], []))
        # the origin stays with the original, which lists the new entry under its derived terms
        old = self.get(e["id"])
        for field in ("etymology", "borrowings", "cognates"):
            self.assertEqual(old[field], e[field], field)
        self.assertEqual([link["id"] for link in old["etymology_links"]], [base["id"]])
        self.assertEqual([d["id"] for d in old["derivatives"]], [new["id"]])
        # merging undoes it
        back = self.post(f"/api/entries/{new['id']}/merge", {"into": e["id"]}, 200)
        for field in ("parts_of_speech", "etymology", "borrowings", "cognates", "derivatives", "homonyms"):
            self.assertEqual(back[field], e[field], field)

    def test_split_then_merge_restores_the_entry(self):
        e = self.entry("alnas", ("adjective", "other", "classical"), ("noun", "sight", "neo"), etymology="latin alius",
                       borrowings=[{"language": "latin"}], cognates=[{"key": "a", "language": "Welsh", "form": "all"}])
        new = self.post(f"/api/entries/{e['id']}/split", {"pos_id": e["parts_of_speech"][1]["id"]}, 201)
        back = self.post(f"/api/entries/{new['id']}/merge", {"into": e["id"]}, 200)
        for field in ("parts_of_speech", "etymology", "borrowings", "cognates", "homonyms", "homonym", "first_period"):
            self.assertEqual(back[field], e[field], field)

    def test_merge(self):
        from wiki.models import Article, ArticleRevision

        base = self.entry("base", ("noun", "base", "classical"))
        syn = self.entry("other", ("noun", "sight", "neo"))
        into = self.entry("alnas", ("adjective", "other", "neo"), etymology="base", etymology_link_ids=[base["id"]],
                          etymology_compare_ids=[base["id"]], date_added="2024-01-01", forms=["alna"],
                          cognates=[{"key": "a", "language": "Proto-Celtic", "form": "*alnos"}])
        gone = self.entry("alnas", ("noun", "sight", "classical"), etymology="latin alius", notes="A note",
                          etymology_link_ids=[base["id"], into["id"]], date_added="2025-01-01", forms=["alna", "alni"],
                          borrowings=[{"language": "latin"}], synonym_ids=[syn["id"], into["id"]],
                          cognates=[{"key": "a", "language": "Proto-Celtic", "form": "*alnos"},
                                    {"key": "b", "parent": "a", "language": "Welsh", "form": "all"}])
        derived = self.entry("alnatus", ("noun", "x", "neo"), etymology="alnas + -tus", etymology_link_ids=[gone["id"]],
                             notes=f"See [alnas](/entry/{gone['id']}) and [b](/entry/{gone['id']}0)")
        article = Article.objects.create(title="A", slug="a", body=f"[alnas](/entry/{gone['id']})")
        out = self.post(f"/api/entries/{gone['id']}/merge", {"into": into["id"]}, 200)

        self.assertEqual(out["id"], into["id"])
        self.assertEqual([p["pos"] for p in out["parts_of_speech"]], ["adjective", "noun"])
        self.assertEqual((out["homonym"], out["homonyms"], out["first_period"]), (None, [], "classical"))
        self.assertEqual((out["etymology"], out["notes"]), ("base; latin alius", "A note"))
        self.assertEqual((out["forms"], out["date_added"]), (["alna", "alni"], "2024-01-01"))
        self.assertEqual(out["parts_of_speech"][1]["glosses"][0]["date_added"], "2025-01-01")
        self.assertEqual([(x["id"], x["derived"]) for x in out["etymology_links"]], [(base["id"], True)])
        self.assertEqual([x["id"] for x in out["synonyms"]], [syn["id"]])
        self.assertEqual([x["id"] for x in out["derivatives"]], [derived["id"]])
        self.assertEqual([b["language"] for b in out["borrowings"]], ["latin"])
        self.assertEqual([c["form"] for c in out["cognates"]], ["*alnos", "all"])
        self.assertEqual(out["cognates"][1]["parent_id"], out["cognates"][0]["id"])

        self.assertEqual(self.client.get(f"/api/entries/{gone['id']}").status_code, 404)
        self.assertEqual(self.get(derived["id"])["notes"],
                         f"See [alnas](/entry/{into['id']}) and [b](/entry/{gone['id']}0)")
        article.refresh_from_db()
        self.assertEqual(article.body, f"[alnas](/entry/{into['id']})")
        self.assertEqual(ArticleRevision.objects.get(article=article).snapshot["body"], article.body)
        self.assertEqual(Revision.objects.get(action="merged away").snapshot["id"], gone["id"])
        # someone who had the derived word open can't save the old link over the new one
        r = self.client.put(f"/api/entries/{derived['id']}", json.dumps({
            "headword": "alnatus", "base_updated_at": derived["updated_at"],
            "parts_of_speech": [{"pos": "noun", "glosses": [{"text": "x", "first_period": "neo"}]}]}),
            content_type="application/json")
        self.assertEqual(r.status_code, 409)

    def test_merge_drops_an_etymology_that_is_the_word_itself(self):
        into = self.entry("alnas", ("adjective", "other", "classical"), etymology="latin alius")
        gone = self.entry("alnas", ("pronoun", "another", "classical"), etymology="alnas", etymology_link_ids=[into["id"]])
        out = self.post(f"/api/entries/{gone['id']}/merge", {"into": into["id"]}, 200)
        self.assertEqual((out["etymology"], out["etymology_links"], out["derivatives"]), ("latin alius", [], []))

    def test_what_cannot_be_merged(self):
        a = self.entry("alnas", ("noun", "x", "neo"))
        b = self.entry("bāgs", ("noun", "x", "neo"))
        self.post(f"/api/entries/{a['id']}/merge", {"into": b["id"]}, 400)
        self.post(f"/api/entries/{a['id']}/merge", {"into": a["id"]}, 400)
        self.post(f"/api/entries/{a['id']}/merge", {"into": 99999}, 404)
        self.client.logout()
        self.post(f"/api/entries/{a['id']}/merge", {"into": b["id"]}, 401)
        self.post(f"/api/entries/{a['id']}/split", {"pos_id": 1}, 401)


@override_settings(GARINA_REQUIRE_2FA=False)
class VarietyTests(SignedInEditor, TestCase):
    def send(self, method, url, data, status):
        r = getattr(self.client, method)(url, data, content_type="application/json")
        self.assertEqual(r.status_code, status, r.content)
        return r.json()

    def variety(self, name, status=201, **over):
        return self.send("post", "/api/varieties", {"name": name, **over}, status)

    def entry(self, headword, variety_forms, **over):
        return self.send("post", "/api/entries", {
            "headword": headword, "variety_forms": variety_forms,
            "parts_of_speech": [{"pos": "noun", "glosses": [{"text": "father", "first_period": "classical"}]}], **over}, 201)

    def get(self, url):
        return self.client.get(f"/api{url}").json()

    def test_pages(self):
        v = self.variety(" Glatēsian ", body="# About\n\nSpoken in the **north**.")
        self.assertEqual((v["name"], v["slug"], v["excerpt"]), ("Glatēsian", "glatesian", "Spoken in the north."))
        head = self.client.get("/api/share/head/variety/glatesian").content.decode()
        self.assertIn("<title>Glatēsian · Oderian</title>", head)
        self.assertIn('og:description" content="A variety of Oderian\nSpoken in the north."', head)
        self.variety("glatēsian", 400)
        self.variety("Other", 400, slug="glatesian")
        self.variety("New", 400)
        self.variety("  ", 400)
        saved = self.send("put", "/api/varieties/glatesian",
                          {"name": "Northern", "slug": "glatesian", "body": "x", "base_updated_at": v["updated_at"]}, 200)
        self.assertEqual((saved["name"], saved["slug"]), ("Northern", "glatesian"))
        r = self.send("put", "/api/varieties/glatesian", {"name": "Mine", "base_updated_at": v["updated_at"]}, 409)
        self.assertEqual(r["code"], "conflict")
        self.client.post("/api/auth/logout")
        self.assertEqual(self.get("/varieties/glatesian")["body"], "x")
        self.assertEqual([x["name"] for x in self.get("/meta")["varieties"]], ["Northern"])
        self.assertEqual(self.client.get("/api/varieties/nowhere").status_code, 404)
        self.variety("Eastern", 401)
        self.assertEqual(self.client.delete("/api/varieties/glatesian").status_code, 401)

    def test_forms_of_a_word(self):
        west, east = self.variety("Western"), self.variety("Eastern")
        e = self.entry("fātar", [{"variety_id": west["id"], "forms": [" patrs ", "vádar", "", "patrs"]},
                                 {"variety_id": east["id"], "forms": ["atar"]}, {"variety_id": 999, "forms": ["x"]}])
        self.assertEqual(e["variety_forms"], [
            {"variety_id": east["id"], "variety": "Eastern", "slug": "eastern", "forms": ["atar"]},
            {"variety_id": west["id"], "variety": "Western", "slug": "western", "forms": ["patrs", "vādar"]}])
        self.assertEqual(self.ids(q="vadar"), ["fātar"])
        refresh_all_search()
        self.assertEqual(self.ids(q="vadar"), ["fātar"])
        self.assertEqual(self.get("/varieties/western")["entry_count"], 1)
        self.assertEqual([(v["name"], v["entry_count"]) for v in self.get("/meta")["varieties"]], [("Eastern", 1), ("Western", 1)])

        # a save without them (an older client) keeps them; an empty list takes them off
        body = {"headword": "fātar", "parts_of_speech": [{"glosses": [{"text": "father", "first_period": "classical"}]}]}
        self.assertEqual(len(self.send("put", f"/api/entries/{e['id']}", body, 200)["variety_forms"]), 2)
        self.assertEqual(self.client.delete("/api/varieties/western").status_code, 204)
        self.assertEqual([v["variety"] for v in self.get(f"/entries/{e['id']}")["variety_forms"]], ["Eastern"])
        self.assertEqual(self.ids(q="vadar"), [])
        self.assertEqual(self.send("put", f"/api/entries/{e['id']}", {**body, "variety_forms": []}, 200)["variety_forms"], [])

    def test_list_in_a_variety(self):
        west = self.variety("Western")["id"]
        self.entry("fātar", [{"variety_id": west, "forms": ["pātrs", "atrs"]}])
        self.entry("gards", [])
        self.entry("zals", [{"variety_id": west, "forms": ["ālz"]}])

        def shown(**params):
            r = self.client.get("/api/entries", {"variety": "western", **params})
            self.assertEqual(r.status_code, 200, r.content)
            page = r.json()
            self.assertEqual(page["count"], len(page["items"]))
            return [(i["variety_forms"] or [i["headword"]])[0] for i in page["items"]]

        # in the order of what is shown, words without a form in between
        self.assertEqual(shown(), ["ālz", "gards", "pātrs"])
        self.assertEqual(shown(sort="-headword"), ["pātrs", "gards", "ālz"])
        self.assertEqual(shown(sort="length"), ["ālz", "gards", "pātrs"])
        self.assertEqual(shown(variety_only=True), ["ālz", "pātrs"])
        self.assertEqual(self.ids(), ["fātar", "gards", "zals"])
        self.assertEqual(self.ids(variety_only=True), ["fātar", "gards", "zals"])  # of no variety
        # filtered by what is shown, too
        for respelled in (False, True):
            self.assertEqual(shown(starts="pat", respelled=respelled), ["pātrs"])
            self.assertEqual(shown(starts="pā", respelled=respelled), ["pātrs"])
            self.assertEqual(shown(ends="ar", respelled=respelled), [])
            self.assertEqual(shown(q="fatar", respelled=respelled), ["pātrs"])  # the standard word finds it still
        self.assertEqual(shown(q="alz"), ["ālz"])
        self.assertEqual(self.get("/letters?variety=western"), {"a": 1, "g": 1, "p": 1})
        items = self.get("/entries?variety=western")["items"]
        self.assertEqual([i["variety_forms"] for i in items], [["ālz"], [], ["pātrs", "atrs"]])
        self.assertEqual(self.client.get("/api/entries?variety=nowhere").status_code, 404)

    def test_words_and_meanings_of_a_variety(self):
        west, east = self.variety("Western")["id"], self.variety("Eastern")["id"]

        def meaning(text, **over):
            return {"text": text, "first_period": "classical", **over}

        def word(headword, *glosses, **over):
            return self.entry(headword, [], parts_of_speech=[{"pos": "noun", "glosses": list(glosses)}], **over)

        a = word("alnas", meaning("elbow"), variety_ids=[west, 999])
        word("bergas", meaning("mountain", subsenses=[meaning("hill", variety_ids=[west])]))
        word("dagas", meaning("day"), variety_ids=[east])
        word("gards", meaning("house"))
        self.assertEqual(a["varieties"], [{"id": west, "slug": "western", "name": "Western"}])

        self.assertEqual(self.ids(), ["alnas", "bergas", "dagas", "gards"])
        self.assertEqual(self.ids(variety="western"), ["alnas", "bergas", "gards"])  # not another variety's
        self.assertEqual(self.ids(variety="western", variety_only=True), ["alnas", "bergas"])
        self.assertEqual({v["name"]: v["entry_count"] for v in self.get("/meta")["varieties"]}, {"Western": 2, "Eastern": 1})
        row = self.get("/entries?q=alnas")["items"][0]
        self.assertEqual([v["name"] for v in row["varieties"]], ["Western"])

        # a save that doesn't mention them (an older client) keeps them, on the word and its meanings
        gloss = a["parts_of_speech"][0]["glosses"][0]
        body = {"headword": "alnas", "parts_of_speech": [{"id": a["parts_of_speech"][0]["id"], "pos": "noun", "glosses": [
            meaning("elbow", id=gloss["id"], variety_ids=[east])]}]}
        self.send("put", f"/api/entries/{a['id']}", body, 200)
        del body["parts_of_speech"][0]["glosses"][0]["variety_ids"]
        saved = self.send("put", f"/api/entries/{a['id']}", body, 200)
        self.assertEqual([v["name"] for v in saved["varieties"]], ["Western"])
        self.assertEqual([v["name"] for v in saved["parts_of_speech"][0]["glosses"][0]["varieties"]], ["Eastern"])
        self.assertEqual(self.send("put", f"/api/entries/{a['id']}", {**body, "variety_ids": []}, 200)["varieties"], [])

        # deleting a variety keeps its words, and an editor who has one open is told it changed
        before = Entry.objects.get(headword="dagas").updated_at
        self.assertEqual(self.client.delete("/api/varieties/eastern").status_code, 204)
        self.assertEqual(self.ids(), ["alnas", "bergas", "dagas", "gards"])
        self.assertGreater(Entry.objects.get(headword="dagas").updated_at, before)

    def test_merging_words_of_varieties(self):
        west, east = self.variety("Western")["id"], self.variety("Eastern")["id"]

        def merged(ours, theirs):
            into, other = (self.entry("alnas", [], variety_ids=ids)["id"] for ids in (ours, theirs))
            e = self.send("post", f"/api/entries/{other}/merge", {"into": into}, 200)
            Entry.objects.all().delete()
            return ([v["id"] for v in e["varieties"]],
                    [[v["id"] for v in p["glosses"][0]["varieties"]] for p in e["parts_of_speech"]])

        self.assertEqual(merged([west], [west]), ([west], [[], []]))
        self.assertEqual(merged([], [west]), ([], [[], [west]]))  # the standard meaning stays standard
        self.assertEqual(merged([west], []), ([], [[west], []]))
        self.assertEqual(merged([west], [east]), ([east, west], [[west], [east]]))

    def test_split_and_merge(self):
        west, east = self.variety("Western")["id"], self.variety("Eastern")["id"]
        a = self.entry("alnas", [{"variety_id": west, "forms": ["alns"]}])
        b = self.entry("alnas", [{"variety_id": west, "forms": ["alns", "olnas"]}, {"variety_id": east, "forms": ["elnas"]}])
        self.send("put", "/api/varieties/eastern", {"name": "Eastern", "body": f"[alnas](/entry/{b['id']})"}, 200)
        merged = self.send("post", f"/api/entries/{b['id']}/merge", {"into": a["id"]}, 200)
        self.assertEqual([v["forms"] for v in merged["variety_forms"]], [["elnas"], ["alns", "olnas"]])
        self.assertEqual(self.get("/varieties/eastern")["body"], f"[alnas](/entry/{a['id']})")
        self.assertEqual(self.ids(q="elnas"), ["alnas"])
        new = self.send("post", f"/api/entries/{a['id']}/split", {"pos_id": merged["parts_of_speech"][1]["id"]}, 201)
        self.assertEqual(new["variety_forms"], merged["variety_forms"])
        keys = VarietyForms.objects.filter(entry=new["id"]).values_list("search_form", flat=True)
        self.assertEqual(sorted(keys), ["alns", "elnas"])
