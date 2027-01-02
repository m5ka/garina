import time
from importlib import import_module

from django.apps import apps
from django.test import TestCase, override_settings

from dictionary.models import Entry, Picture, Tag
from dictionary.tests import SignedInEditor

from .models import Article, ArticleRevision, FormerSlug
from .text import excerpt, opening, picture_ids, plain_text, slugify
from .wikipedia import wikipedia_title, wikipedia_url


class TextTests(TestCase):
    # keep in step with frontend/src/lib/slug.test.js
    def test_slugs(self):
        for title, slug in [
            ("Wadgarinas Urdabāgs", "wadgarinas-urdabags"),
            ("  The king's  “road” (north) ", "the-kings-road-north"),
            ("Mediæval Þing — 1200", "mediaeval-thing-1200"),
            ("āēīōū Ǖ", "aeiou-u"),
            ("𐌀𐌁", ""),
        ]:
            self.assertEqual(slugify(title), slug)

    def test_pictures_in_a_body(self):
        body = 'a ![x](picture:12) ![b [c] d\\]](picture:3 "left") ![](picture:12) ![](https://x/1.png) picture:9'
        self.assertEqual(picture_ids(body), [12, 3])

    def test_excerpt(self):
        body = "![Map](picture:1)\n\n# History\n\n- a list\n\n## Early\nThe **old** [bāgs](/entry/12) _was_ snake_case.\nNext line.\n\nMore."
        self.assertEqual(excerpt(body), "The old bāgs was snake_case. Next line.")
        self.assertEqual(excerpt(""), "")
        long = excerpt("word " * 100)
        self.assertTrue(len(long) <= 241 and long.endswith("word…"))
        self.assertIn("a list", plain_text(body))

    def test_opening(self):
        body = ":::infobox\nA: b\n:::\n\n# Life\nThe **old** one.\n\n![Map](picture:1)\n\nMore."
        self.assertEqual(opening(body), ["The old one.", "More."])
        for after in ("## Later\nText.", "- a list", "| a |\n|---|", "---"):
            self.assertEqual(opening(f"{body}\n\n{after}\n\nRest."), ["The old one.", "More."])
        long = opening("\n\n".join(["word " * 60] * 5))
        self.assertEqual([p.endswith("…") for p in long], [False, False, True])
        self.assertLessEqual(sum(map(len, long)), 701)
        self.assertEqual(len(opening("\n\n".join(["word " * 130] * 2))), 1)  # not a few words of the next
        self.assertEqual((opening(""), opening("- a")), ([], []))

    def test_glosses(self):
        body = "> welas esti\n>: good-NOM.SG be-3SG\n> It is good."
        self.assertEqual(excerpt(body), "welas esti It is good.")
        self.assertEqual(plain_text(body), "welas esti good-NOM.SG be-3SG It is good.")

    def test_subscript_and_superscript(self):
        self.assertEqual(excerpt("C~17~H~18~F~3~NO, SO~4~^2-^, H<sub>2</sub>O, x^a~1~^ and a<br>b"), "C17H18F3NO, SO42-, H2O, xa1 and a b")
        self.assertEqual(excerpt(r"x^2 + y^2, ~5 or ~6, a\~b\~, a\^b\^, ~~gone~~"), "x^2 + y^2, ~5 or ~6, a~b~, a^b^, gone")

    def test_infoboxes(self):
        body = ("Intro\n:::infobox Urdia\n![x](picture:4) ![y](picture:5)\n## Land\nCapital: Edrinios\n:::\nUrdia is a land.\n\n"
                ":::\n\n:::infobox never closed\nA: b")
        self.assertEqual(picture_ids(body), [4, 5])
        self.assertEqual(excerpt(body.removeprefix("Intro\n")), "Urdia is a land.")
        self.assertEqual(plain_text(body), "Intro Urdia Land Capital: Edrinios Urdia is a land. ::: :::infobox never closed A: b")

    def test_awkward_text_is_quick(self):
        for text in ("![" * 50_000, "![[" * 33_000, "![[a]" * 20_000, "[](" * 33_000, "\n" * 100_000, "- " * 50_000, "#" * 100_000, "```\n~~~\n" * 12_000,
                     ":::infobox\n" * 9_000, ":::infobox\n:::\n" * 6_000, ":::\n" * 25_000, "~a" * 50_000, "^" * 100_000, "^~" * 50_000, "~" + "a" * 100_000):
            start = time.monotonic()
            picture_ids(text), excerpt(text), opening(text), plain_text(text)
            self.assertLess(time.monotonic() - start, 3, repr(text[:6]))

    def test_wikipedia_pages(self):
        for given, title, url in [
            ("", "", ""),
            (" fluoxetine ", "fluoxetine", "fluoxetine"),
            ("https://en.wikipedia.org/wiki/Fluoxetine", "Fluoxetine", "Fluoxetine"),
            ("en.m.wikipedia.org/wiki/Mercury_(planet)?x=1", "Mercury (planet)", "Mercury_(planet)"),
            ("https://en.wikipedia.org/w/index.php?title=River_Thames&action=edit", "River Thames", "River_Thames"),
            ("https://en.wikipedia.org/wiki/Caf%C3%A9#In_France", "Café#In France", "Caf%C3%A9#In_France"),
            ("https://en.wikipedia.org/wiki/Dog#:~:text=The%20dog", "Dog", "Dog"),
            ("AC/DC", "AC/DC", "AC/DC"),
            ("Who's Afraid of Virginia Woolf?", "Who's Afraid of Virginia Woolf?", "Who%27s_Afraid_of_Virginia_Woolf%3F"),
        ]:
            self.assertEqual(wikipedia_title(given), title)
            self.assertEqual(wikipedia_url(title), url and f"https://en.wikipedia.org/wiki/{url}")
        for wrong in ("https://de.wikipedia.org/wiki/Hund", "de.wikipedia.org/wiki/Hund", "https://example.org/wiki/Dog",
                      "https://en.wikipedia.org/", "https://[x/wiki/Dog", "#History", "a|b", "x" * 301):
            with self.assertRaises(ValueError, msg=wrong):
                wikipedia_title(wrong)


@override_settings(GARINA_REQUIRE_2FA=False)
class ArticleTests(SignedInEditor, TestCase):
    def setUp(self):
        super().setUp()
        self.topic = Tag.objects.create(name="religion")

    def send(self, method, url, data=None):
        return getattr(self.client, method)(f"/api/wiki{url}", data, content_type="application/json")

    def write(self, title, body="Text.", **extra):
        r = self.send("post", "/articles", {"title": title, "body": body, **extra})
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def sign_out(self):
        self.client.post("/api/auth/logout", content_type="application/json")

    def get(self, url, **params):
        return self.client.get(f"/api/wiki{url}", params).json()

    def test_write_read_and_permissions(self):
        a = self.write("  Urdabāgs   ōn ", "First.\r\n\r\nSecond.", tags=[self.topic.id, 999])
        self.assertEqual((a["title"], a["slug"], a["body"], a["excerpt"], a["tags"]),
                         ("Urdabāgs ōn", "urdabags-on", "First.\n\nSecond.", "First.", [self.topic.id]))
        self.sign_out()
        self.assertEqual(self.get("/articles/urdabags-on")["title"], "Urdabāgs ōn")
        self.assertEqual(self.client.get("/api/wiki/articles/nothing").status_code, 404)
        for method, url in [("post", "/articles"), ("put", "/articles/urdabags-on"), ("delete", "/articles/urdabags-on"),
                            ("get", "/articles/urdabags-on/revisions")]:
            r = self.send(method, url, {"title": "x"})
            self.assertIn(r.status_code, (401, 403), f"{method} {url}")
        self.assertEqual(Article.objects.get().title, "Urdabāgs ōn")

    def test_addresses(self):
        self.write("Edrinios")
        for data, message in [({"title": "Édriniōs"}, "already an article"), ({"title": "New"}, "used by the site"),
                              ({"title": "𐌀"}, "address"), ({"title": "  "}, "title")]:
            r = self.send("post", "/articles", data)
            self.assertEqual(r.status_code, 400)
            self.assertIn(message, r.json()["detail"])
        # a title change keeps the address; another address leaves the old one leading there
        r = self.send("put", "/articles/edrinios", {"title": "The calendar", "slug": "edrinios"})
        self.assertEqual(r.json()["slug"], "edrinios")
        r = self.send("put", "/articles/edrinios", {"title": "The calendar", "slug": "Cālendar"})
        self.assertEqual(r.json()["slug"], "calendar")
        self.assertEqual(self.get("/articles/edrinios")["slug"], "calendar")
        # and back again
        self.send("put", "/articles/calendar", {"title": "The calendar", "slug": "edrinios"})
        self.assertEqual(self.get("/articles/calendar")["slug"], "edrinios")
        self.assertEqual(FormerSlug.objects.count(), 1)
        # a new article may take over an address that is no longer used
        new = self.write("Calendar")
        self.assertEqual(self.get("/articles/calendar")["id"], new["id"])

    def test_conflicting_saves(self):
        a = self.write("Runes")
        data = {"title": "Runes", "body": "mine", "base_updated_at": a["updated_at"]}
        self.assertEqual(self.send("put", "/articles/runes", data).status_code, 200)
        r = self.send("put", "/articles/runes", data)
        self.assertEqual((r.status_code, r.json()["code"]), (409, "conflict"))
        self.assertEqual(self.send("put", "/articles/runes", {**data, "base_updated_at": None}).status_code, 200)

    def test_home(self):
        self.assertEqual(self.get("/home"), {"count": 0, "categories": [], "recent": [], "activity": []})
        self.assertEqual(self.client.get("/api/wiki/random").status_code, 404)
        for i in range(8):
            self.write(f"Article {i}", tags=[self.topic.id] if i < 3 else [])
        self.send("put", "/articles/article-0", {"title": "Article 0", "body": "edited", "tags": [self.topic.id]})
        self.send("delete", "/articles/article-5")
        home = self.get("/home")
        self.assertEqual((home["count"], home["categories"]), (7, [{"id": self.topic.id, "count": 3}]))
        self.assertEqual([a["title"] for a in home["recent"]], [f"Article {i}" for i in (7, 6, 4, 3, 2, 1)])
        self.assertEqual([(a["title"], a["action"], a["slug"], a["user"]) for a in home["activity"][:3]],
                         [("Article 5", "deleted", None, "an editor"), ("Article 0", "updated", "article-0", "an editor"),
                          ("Article 7", "created", "article-7", "an editor")])
        self.sign_out()
        activity = self.get("/home")["activity"]
        self.assertEqual(len(activity), 7)
        self.assertEqual({a["user"] for a in activity}, {None})
        self.assertNotIn("Article 5", [a["title"] for a in activity])
        for _ in range(5):
            self.assertNotEqual(self.get("/random", exclude="article-1")["slug"], "article-1")

    def test_lists_and_topic_counts(self):
        self.write("Zāwāl", "About the sun.", tags=[self.topic.id])
        self.write("Ālnas", "Nothing on zawal here.")
        self.write("Moon", "Dark.")
        titles = lambda **p: [a["title"] for a in self.get("/articles", **p)["items"]]  # noqa: E731
        self.assertEqual(titles(), ["Ālnas", "Moon", "Zāwāl"])
        self.assertEqual(titles(category=self.topic.id), ["Zāwāl"])
        self.assertEqual(titles(q="zawal"), ["Zāwāl", "Ālnas"])
        self.assertEqual(titles(q="SUN about"), ["Zāwāl"])
        self.assertEqual(self.client.get("/api/meta").json()["tags"][0]["article_count"], 1)

    def test_translation_and_wikipedia(self):
        a = self.write("Runes")
        self.assertEqual((a["translation"], a["wikipedia"], a["wikipedia_url"]), ("", "", ""))
        self.write("Aspirīn", "Not fluoxetine.")
        data = {"title": "Flautsatīn", "translation": " Fluoxetine ", "wikipedia": "https://en.wikipedia.org/wiki/Fluoxetine"}
        a = self.write(**data)
        self.assertEqual((a["translation"], a["wikipedia"], a["wikipedia_url"]),
                         ("Fluoxetine", "Fluoxetine", "https://en.wikipedia.org/wiki/Fluoxetine"))
        # found by its translation, before articles that only mention it
        found = self.get("/articles", q="fluoxetine")["items"]
        self.assertEqual([(f["title"], f["translation"]) for f in found], [("Flautsatīn", "Fluoxetine"), ("Aspirīn", "")])
        snapshot = ArticleRevision.objects.get(article=a["id"]).snapshot
        self.assertEqual((snapshot["translation"], snapshot["wikipedia"]), ("Fluoxetine", "Fluoxetine"))
        r = self.send("put", "/articles/flautsatin", {**data, "wikipedia": "https://example.org/x"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("English Wikipedia", r.json()["detail"])

    def test_revisions(self):
        self.write("Runes")
        self.send("put", "/articles/runes", {"title": "Runes", "body": "two"})
        self.assertEqual([r["action"] for r in self.get("/articles/runes/revisions")], ["updated", "created"])
        self.send("delete", "/articles/runes")
        last = ArticleRevision.objects.first()
        self.assertEqual((last.action, last.snapshot["body"]), ("deleted", "two"))

    def test_see_also_links_entries_to_articles(self):
        a = self.write("Edrinios")
        word = {"headword": "aidrnjas", "parts_of_speech": [
            {"pos": "noun", "glosses": [{"text": "calendar", "first_period": "classical"}]}]}
        see = [{"article_id": a["id"]}, {"article_id": 999}, {"url": "https://example.org/x"}]
        r = self.client.post("/api/entries", {**word, "see_also": see}, content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        entry = r.json()
        self.assertEqual(entry["see_also"], [
            {"label": "", "url": "", "article": {"id": a["id"], "section": "wiki", "slug": "edrinios", "title": "Edrinios"}},
            {"label": "", "url": "https://example.org/x", "article": None}])
        self.assertEqual([(e["id"], e["headword"]) for e in self.get("/articles/edrinios")["entries"]], [(entry["id"], "aidrnjas")])
        self.send("delete", "/articles/edrinios")
        self.assertEqual(len(self.client.get(f"/api/entries/{entry['id']}").json()["see_also"]), 1)
        self.assertTrue(Entry.objects.filter(pk=entry["id"]).exists())

    def test_pictures_and_link_preview(self):
        make = lambda n: Picture.objects.create(name=n * 32, width=800, height=600, thumb_width=480, thumb_height=360)  # noqa: E731
        one, two = make("a"), make("b")
        a = self.write('Henbane "x"', f"![](picture:{two.id}) ![](picture:{one.id})\n\nA <b>plant</b>.")
        self.assertEqual({p["id"] for p in a["pictures"]}, {one.id, two.id})
        library = {p["id"]: p for p in self.client.get("/api/pictures").json()["items"]}
        self.assertEqual(library[one.id]["articles"], [{"slug": "henbane-x", "title": 'Henbane "x"'}])
        self.assertEqual(self.client.get("/api/pictures", {"unused": "true"}).json()["count"], 0)
        self.assertEqual(self.client.get("/api/pictures", {"q": "henbane"}).json()["count"], 2)

        self.sign_out()
        head = self.client.get("/api/share/head/article/henbane-x").content.decode()
        self.assertIn("<title>Henbane &quot;x&quot; · Encyclopedia · Oderian</title>", head)
        self.assertIn(f'og:image" content="https://testserver/api/picture-files/{two.name}.webp"', head)
        self.assertIn('og:type" content="article"', head)
        self.assertIn('og:image:width" content="800"', head)
        self.assertNotIn("<b>", head)
        gone = self.client.get("/api/share/head/article/nothing")
        self.assertEqual(gone.status_code, 200)
        self.assertIn("<title>Oderian</title>", gone.content.decode())

    def test_thumbnails(self):
        make = lambda n: Picture.objects.create(name=n * 32, width=800, height=600, thumb_width=480, thumb_height=360)  # noqa: E731
        one, two = make("a"), make("b")
        thumb = lambda p: {"url": f"/api/picture-files/{p.name}-t.webp", "width": 480, "height": 360}  # noqa: E731
        listed = lambda: {a["title"]: a["thumbnail"] for a in self.get("/articles")["items"]}  # noqa: E731
        # (one that is not in the library does not count)
        body = f":::infobox\n![](picture:999999)\n![](picture:{two.id})\n:::\n\nText. ![](picture:{one.id})"
        a = self.write("With", body)
        self.write("Without")
        self.assertEqual(a["thumbnail"], thumb(two))
        self.assertEqual(listed(), {"With": thumb(two), "Without": None})
        self.assertEqual({r["title"]: r["thumbnail"] for r in self.get("/home")["recent"]}, listed())

        # articles from before there were thumbnails
        Article.objects.update(thumbnail=None)
        import_module("wiki.migrations.0004_article_thumbnail").set_thumbnails(apps, None)
        self.assertEqual(listed(), {"With": thumb(two), "Without": None})

        # a deleted picture makes way for the next, which is not an edit
        self.assertEqual(self.client.delete(f"/api/pictures/{two.id}").status_code, 204)
        after = self.get("/articles/with")
        self.assertEqual((after["thumbnail"], after["updated_at"]), (thumb(one), a["updated_at"]))
        self.assertEqual(self.client.delete(f"/api/pictures/{one.id}").status_code, 204)
        self.assertIsNone(listed()["With"])

    def test_link_previews_of_lists(self):
        head = lambda path: self.client.get(f"/api/share/head/{path}").content.decode()  # noqa: E731
        self.assertIn("<title>Encyclopedia · Oderian</title>", head("section/wiki"))  # empty
        tag = Tag.objects.create(name="food & drink", emoji="🍲")
        for title in "ABCDEF":
            self.write(title, tags=[tag.id])
        self.write("Welēs", "Weles (богъ) x.")
        self.assertIn("7 articles, newest first: Welēs, F, E, D, C and 2 more.", head("section/wiki"))
        self.assertIn("7 articles: A, B, C, D, E and 2 more.", head("section/wiki%2Fall"))
        category = head("category/food%20%26%20drink")
        self.assertIn("<title>food &amp; drink · Encyclopedia · Oderian</title>", category)
        self.assertIn("6 articles in this category: A, B, C, D, E and 1 more.", category)
        self.assertIn('og:url" content="https://testserver/wiki/category/food%20%26%20drink"', category)
        for path in ("category/nothing", "section/nothing", "nothing/x"):
            self.assertIn("<title>Oderian</title>", head(path))
            self.assertEqual(self.client.get(f"/api/share/card/{path}").status_code, 404)
        for path in ("category/food%20%26%20drink", "section/wiki%2Fall", "article/weles"):
            self.assertIn(f"/api/share/card/{path.replace('%2F', '/')}?v=", head(path))
            self.assertEqual(self.client.get(f"/api/share/card/{path}").status_code, 200)

    def test_reimport_refuses_to_break_articles(self):
        from django.core.management import CommandError, call_command

        self.write("Runes")
        Entry.objects.create(headword="x", source=Entry.Source.CLASSICAL_SHEET)
        with self.assertRaisesMessage(CommandError, "The encyclopedia has 1"):
            call_command("import_sheets", classical="/nonexistent.csv", neo="/nonexistent.csv", replace=True)


@override_settings(GARINA_REQUIRE_2FA=False)
class CultureTests(SignedInEditor, TestCase):
    """Culture has the encyclopedia's articles, in English and at addresses of its own."""

    def setUp(self):
        super().setUp()
        self.topic = Tag.objects.create(name="religion")

    def send(self, method, url, data=None):
        return getattr(self.client, method)(f"/api{url}", data, content_type="application/json")

    def write(self, section, title, body="Text.", **extra):
        r = self.send("post", f"/{section}/articles", {"title": title, "body": body, **extra})
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def get(self, url, **params):
        return self.client.get(f"/api{url}", params).json()

    def test_sections_are_apart(self):
        self.write("wiki", "Welēs", tags=[self.topic.id])
        self.write("culture", "Weles", "An English text.", tags=[self.topic.id])  # the same address
        self.write("culture", "Festivals")
        self.assertEqual([self.get(f"/{s}/articles/weles")["title"] for s in ("wiki", "culture")], ["Welēs", "Weles"])
        self.assertEqual([a["title"] for a in self.get("/wiki/articles")["items"]], ["Welēs"])
        self.assertEqual([a["title"] for a in self.get("/culture/articles")["items"]], ["Festivals", "Weles"])
        self.assertEqual([a["title"] for a in self.get("/culture/articles", category=self.topic.id)["items"]], ["Weles"])
        self.assertEqual(self.client.get("/api/wiki/articles/festivals").status_code, 404)
        r = self.send("post", "/culture/articles", {"title": "Weles"})
        self.assertIn("already an article at /culture/weles", r.json()["detail"])

        home = self.get("/culture/home")
        self.assertEqual((home["count"], home["categories"]), (2, [{"id": self.topic.id, "count": 1}]))
        self.assertEqual([a["title"] for a in home["recent"]], ["Festivals", "Weles"])
        self.assertEqual([a["title"] for a in home["activity"]], ["Festivals", "Weles"])
        self.assertEqual(self.get("/culture/random", exclude="weles")["slug"], "festivals")
        front = self.get("/home")
        self.assertEqual([[a["title"] for a in front[key]] for key in ("articles", "culture")], [["Welēs"], ["Festivals", "Weles"]])
        tag = self.get("/meta")["tags"][0]
        self.assertEqual((tag["article_count"], tag["culture_count"]), (1, 1))

        # deleting one leaves the other, and shows only in its own section
        self.send("delete", "/culture/articles/weles")
        self.assertEqual(self.get("/wiki/articles/weles")["title"], "Welēs")
        self.assertEqual(self.get("/culture/home")["activity"][0]["action"], "deleted")
        self.assertEqual([a["action"] for a in self.get("/wiki/home")["activity"]], ["created"])

    def test_former_addresses(self):
        for section in ("wiki", "culture"):
            self.write(section, "Rites")
            self.send("put", f"/{section}/articles/rites", {"title": "Rites", "slug": f"{section}-rites"})
        for section in ("wiki", "culture"):
            self.assertEqual(self.get(f"/{section}/articles/rites")["slug"], f"{section}-rites")
        self.write("culture", "Rites")  # takes the address over, in its own section only
        self.assertEqual(self.get("/culture/articles/rites")["slug"], "rites")
        self.assertEqual(self.get("/wiki/articles/rites")["slug"], "wiki-rites")

    def test_no_translation_or_wikipedia(self):
        a = self.write("culture", "Festivals", translation="x", wikipedia="https://example.org/x")
        self.assertEqual((a["section"], a["translation"], a["wikipedia"], a["wikipedia_url"]), ("culture", "", "", ""))

    def test_only_editors_write(self):
        self.write("culture", "Festivals")
        self.client.post("/api/auth/logout", content_type="application/json")
        for method, url in [("post", ""), ("put", "/festivals"), ("delete", "/festivals"), ("get", "/festivals/revisions")]:
            self.assertIn(self.send(method, f"/culture/articles{url}", {"title": "x"}).status_code, (401, 403), f"{method} {url}")
        self.assertEqual(self.get("/culture/articles/festivals")["title"], "Festivals")

    def test_see_also_pictures_and_previews(self):
        picture = Picture.objects.create(name="a" * 32, width=800, height=600, thumb_width=480, thumb_height=360)
        a = self.write("culture", "Festivals", f"![](picture:{picture.id})\n\nThey dance.", tags=[self.topic.id])
        r = self.send("post", "/entries", {"headword": "plinsas", "see_also": [{"article_id": a["id"]}], "parts_of_speech": [
            {"pos": "noun", "glosses": [{"text": "dance", "first_period": "classical"}]}]})
        self.assertEqual(r.json()["see_also"][0]["article"],
                         {"id": a["id"], "section": "culture", "slug": "festivals", "title": "Festivals"})
        self.assertEqual([e["headword"] for e in self.get("/culture/articles/festivals")["entries"]], ["plinsas"])
        shown = self.get("/pictures")["items"][0]
        self.assertEqual((shown["articles"], shown["culture"]), ([], [{"slug": "festivals", "title": "Festivals"}]))

        head = lambda path: self.client.get(f"/api/share/head/{path}").content.decode()  # noqa: E731
        article = head("culture/festivals")
        self.assertIn("<title>Festivals · Culture · Oderian</title>", article)
        self.assertIn('og:url" content="https://testserver/culture/festivals"', article)
        self.assertIn("They dance.", article)
        self.assertIn("<title>Culture · Oderian</title>", head("section/culture"))
        self.assertIn("1 article: Festivals.", head("section/culture%2Fall"))
        self.assertIn("<title>religion · Culture · Oderian</title>", head("culture-category/religion"))
        for path in ("article/festivals", "culture/nothing", "section/culture%2Fnothing"):
            self.assertIn("<title>Oderian</title>", head(path))
        for path in ("culture/festivals", "culture-category/religion", "section/culture%2Fall"):
            self.assertEqual(self.client.get(f"/api/share/card/{path}").status_code, 200, path)
