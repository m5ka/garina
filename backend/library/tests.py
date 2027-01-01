import datetime as dt
import re
import tempfile
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from dictionary.models import Entry, Picture
from dictionary.tests import SignedInEditor
from wiki.models import Article

from . import files
from .models import Author, Document, Page, TextRevision, Work

PDF = b"%PDF-1.7\n%test"


@override_settings(GARINA_REQUIRE_2FA=False)
class LibraryTests(SignedInEditor, TestCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        changed = override_settings(GARINA_DOCUMENTS_DIR=folder.name)
        changed.enable()
        self.addCleanup(changed.disable)

    def send(self, method, url, data=None):
        return getattr(self.client, method)(f"/api{url}", data, content_type="application/json")

    def get(self, url):
        return self.client.get(f"/api{url}").json()

    def write(self, title, **extra):
        r = self.send("post", "/works", {"title": title, "kind": "original", **extra})
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def upload(self, data=PDF, name="Biblja draft.pdf"):
        return self.client.post("/api/work-files", {"file": SimpleUploadedFile(name, data)})

    def stored(self):
        return sorted(p.name for p in self.folder.iterdir())

    def sign_out(self):
        self.client.post("/api/auth/logout", content_type="application/json")

    # --- pages

    def test_pages_are_empty_until_written(self):
        self.assertFalse(Page.objects.exists() or Work.objects.exists())  # migrations write no texts
        for slug, title in [("about", "About"), ("grammar", "Grammar")]:
            page = self.get(f"/pages/{slug}")
            self.assertEqual((page["title"], page["body"], page["updated_at"]), (title, "", None))
        self.assertIn("<title>About · Oderian</title>", self.client.get("/api/share/head/page/about").content.decode())
        self.assertEqual(self.client.get("/api/pages/nothing").status_code, 404)
        self.assertEqual(self.send("put", "/pages/nothing", {"title": "x"}).status_code, 404)
        self.assertFalse(Page.objects.exists())  # reading makes none
        self.assertEqual(self.send("put", "/pages/about", {"title": "About Oderian", "body": "x"}).status_code, 200)
        self.assertEqual((Page.objects.get().title, TextRevision.objects.get().action), ("About Oderian", "created"))

    def test_editing_a_page(self):
        picture = Picture.objects.create(name="a" * 32, width=1, height=1, thumb_width=1, thumb_height=1)
        before = self.send("put", "/pages/grammar", {"title": "Grammar"}).json()
        data = {"title": " Grammar  of Oderian ", "summary": "s", "body": f"a\r\n![x](picture:{picture.id})\n",
                "base_updated_at": before["updated_at"]}
        after = self.send("put", "/pages/grammar", data).json()
        self.assertEqual((after["title"], after["slug"], after["body"]),
                         ("Grammar of Oderian", "grammar", f"a\n![x](picture:{picture.id})"))
        self.assertEqual([p["id"] for p in after["pictures"]], [picture.id])
        # the library knows it is used
        self.assertEqual(self.get("/pictures")["items"][0]["pages"], [{"slug": "grammar", "title": "Grammar of Oderian"}])
        self.assertEqual(self.get("/pictures?unused=true")["count"], 0)
        # someone else's changes are not saved over
        r = self.send("put", "/pages/grammar", data)
        self.assertEqual((r.status_code, r.json()["code"]), (409, "conflict"))
        self.assertEqual(self.send("put", "/pages/grammar", {**data, "base_updated_at": None}).status_code, 200)
        self.assertEqual(TextRevision.objects.filter(page__slug="grammar").count(), 3)
        self.assertEqual(self.send("put", "/pages/grammar", {"title": " "}).status_code, 400)

    def test_only_editors_write(self):
        self.write("Poem")
        self.sign_out()
        for method, url in [("put", "/pages/about"), ("post", "/works"), ("put", "/works/poem"), ("delete", "/works/poem"),
                            ("post", "/authors"), ("put", "/authors/x"), ("delete", "/authors/x")]:
            r = self.send(method, url, {"title": "x", "kind": "original"})
            self.assertIn(r.status_code, (401, 403), f"{method} {url}")
        self.assertIn(self.upload().status_code, (401, 403))
        self.assertEqual(self.get("/works/poem")["title"], "Poem")
        self.assertEqual(self.stored(), [])

    # --- works

    def test_works(self):
        a = self.write("Zāwāl", medium="poem", body="Line\nline", author=" Nkufrītā ")
        self.assertEqual((a["slug"], a["medium"], a["status"], a["author"]),
                         ("zawal", "Poem", "finished", {"slug": "nkufrita", "title": "Nkufrītā"}))
        self.assertEqual(self.write("Ālnas", medium=" POEM ", status="in_progress")["medium"], "Poem")
        listed = self.get("/works")
        self.assertEqual([w["title"] for w in listed], ["Ālnas", "Zāwāl"])
        self.assertEqual([(w["has_text"], w["has_document"]) for w in listed], [(False, False), (True, False)])
        self.assertNotIn("body", listed[0])
        for data, message in [({"title": "Zawal"}, "already a work"), ({"title": "New"}, "used by the site"), ({"title": "𐌀"}, "address")]:
            r = self.send("post", "/works", {"kind": "original", **data})
            self.assertEqual(r.status_code, 400)
            self.assertIn(message, r.json()["detail"])
        self.assertEqual(self.send("post", "/works", {"title": "x", "kind": "novel"}).status_code, 422)
        self.assertEqual(self.send("delete", "/works/zawal").status_code, 204)
        self.assertEqual(self.client.get("/api/works/zawal").status_code, 404)
        self.assertEqual(TextRevision.objects.get(action="deleted").snapshot["body"], "Line\nline")

    # --- authors

    def test_authors_and_translators_are_the_same_people(self):
        self.write("Poem", author="Keunfritus")
        self.write("Carol", kind="translation", author="Charles Dickens", translator=" keunfritus ")
        self.write("Own", kind="translation", author="Keunfritus", translator="Keunfritus")
        self.assertEqual([(a["slug"], a["title"], a["work_count"]) for a in self.get("/authors")],
                         [("charles-dickens", "Charles Dickens", 1), ("keunfritus", "Keunfritus", 3)])
        page = self.get("/authors/keunfritus")
        self.assertEqual([w["title"] for w in page["works"]], ["Carol", "Own", "Poem"])
        self.assertEqual(page["works"][0]["translator"], {"slug": "keunfritus", "title": "Keunfritus"})
        # a new name shows on all their works
        r = self.send("put", "/authors/keunfritus", {"title": "Keunfrītus", "slug": "k", "base_updated_at": page["updated_at"]})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.get("/works/poem")["author"], {"slug": "k", "title": "Keunfrītus"})
        self.assertEqual(self.get("/works/carol")["translator"], {"slug": "k", "title": "Keunfrītus"})
        # a work no longer theirs leaves them their page
        self.send("put", "/works/carol", {"title": "Carol", "kind": "translation"})
        self.assertEqual(self.get("/authors/charles-dickens")["works"], [])

    def test_addresses_of_new_authors(self):
        for title, name, slug in [("a", "New", "new-2"), ("b", "Ālan", "alan"), ("c", "Alan", "alan-2"), ("d", "𐌀", "author")]:
            self.assertEqual(self.write(title, author=name)["author"], {"slug": slug, "title": name})
        # a work that is not saved makes no author
        self.assertEqual(self.send("post", "/works", {"title": "e", "kind": "original", "author": "Z", "document": 999}).status_code, 400)
        self.assertFalse(Author.objects.filter(title="Z").exists())

    def test_editing_authors(self):
        picture = Picture.objects.create(name="a" * 32, width=1, height=1, thumb_width=1, thumb_height=1)
        word, into = self.make("bāgs", ""), self.make("bāgs", "x")
        body = f"Wrote [bāgs](/entry/{word['id']}).\n\n![x](picture:{picture.id})"
        r = self.send("post", "/authors", {"title": "Keunfritus", "body": body})
        self.assertEqual(r.status_code, 201, r.content)
        author = r.json()
        self.assertEqual((author["slug"], author["body"], [p["id"] for p in author["pictures"]]), ("keunfritus", body, [picture.id]))
        self.assertIn(str(word["id"]), author["linked_words"])
        self.assertEqual(self.get("/pictures")["items"][0]["authors"], [{"slug": "keunfritus", "title": "Keunfritus"}])
        self.assertEqual(self.get("/pictures?unused=true")["count"], 0)
        for data, message in [({"title": " "}, "needs a name"), ({"title": "KEUNFRITUS", "slug": "b"}, "already an author called"),
                              ({"title": "Other", "slug": "keunfritus"}, "already an author at"), ({"title": "New"}, "used by the site")]:
            r = self.send("post", "/authors", data)
            self.assertEqual(r.status_code, 400)
            self.assertIn(message, r.json()["detail"])
        from dictionary.homonyms import merge_entry

        merge_entry(word["id"], into["id"], user=None)
        self.assertIn(f"(/entry/{into['id']})", self.get("/authors/keunfritus")["body"])
        r = self.send("put", "/authors/keunfritus", {"title": "K", "base_updated_at": author["updated_at"]})
        self.assertEqual((r.status_code, r.json()["code"]), (409, "conflict"))
        # not deleted while a work names them
        self.write("Poem", kind="translation", translator="Keunfritus")
        r = self.send("delete", "/authors/keunfritus")
        self.assertEqual(r.status_code, 400)
        self.assertIn("“Poem”", r.json()["detail"])
        self.send("delete", "/works/poem")
        self.assertEqual(self.send("delete", "/authors/keunfritus").status_code, 204)
        self.assertEqual(self.client.get("/api/authors/keunfritus").status_code, 404)
        self.assertEqual([r.action for r in TextRevision.objects.filter(title="Keunfritus")], ["deleted", "updated", "created"])

    def test_author_previews(self):
        self.write("Carol", kind="translation", author="Charles Dickens", translator="Keunfritus")
        self.send("put", "/authors/keunfritus", {"title": "Keunfritus", "body": "A *poet*."})
        head = self.client.get("/api/share/head/author/keunfritus").content.decode()
        self.assertIn("<title>Keunfritus · Works · Oderian</title>", head)
        self.assertIn('og:description" content="1 work: Carol\nA poet."', head)
        self.assertIn('/authors/keunfritus"', head)
        self.assertEqual(self.client.get("/api/share/card/author/keunfritus").status_code, 200)
        self.assertIn("2 authors: Charles Dickens and Keunfritus.", self.client.get("/api/share/head/section/authors").content.decode())

    def test_authors_with_an_article(self):
        picture = Picture.objects.create(name="a" * 32, width=1, height=1, thumb_width=1, thumb_height=1)
        about = self.send("post", "/culture/articles", {
            "title": "Glatēs", "body": f"![x](picture:{picture.id})\n\nA *poet* of old.\n\nFrom Urdia.\n\n## Life\n\nLong."}).json()
        in_wiki = self.send("post", "/wiki/articles", {"title": "Glatēs"}).json()
        self.write("Poem", author="Glatēs")
        written = self.send("put", "/authors/glates", {"title": "Glatēs", "summary": "s", "body": f"b ![x](picture:{picture.id})"}).json()
        self.assertIsNone(written["article"])

        # an article takes the place of what was written here; the history still has that
        r = self.send("put", "/authors/glates", {"title": "Glatēs", "summary": "s", "body": "b", "article": about["id"]})
        self.assertEqual(r.status_code, 200, r.content)
        author = self.get("/authors/glates")
        self.assertEqual((author["summary"], author["body"], author["pictures"]), ("", "", []))
        self.assertEqual(author["article"], {
            "id": about["id"], "section": "culture", "slug": "glates", "title": "Glatēs", "opening": ["A poet of old.", "From Urdia."],
            "thumbnail": {"url": f"/api/picture-files/{'a' * 32}-t.webp", "width": 1, "height": 1}})
        self.assertEqual([w["title"] for w in author["works"]], ["Poem"])
        self.assertEqual(self.get("/authors")[0]["summary"], "A poet of old.")
        after, before = TextRevision.objects.filter(author__slug="glates")[:2]
        self.assertEqual((after.snapshot["article"]["slug"], before.snapshot["summary"]), ("glates", "s"))
        head = self.client.get("/api/share/head/author/glates").content.decode()
        self.assertIn('og:description" content="1 work: Poem\nA poet of old."', head)
        self.assertIn("a" * 32, head)  # the article's picture

        # only one on Culture
        for pk in (in_wiki["id"], 999_999):
            r = self.send("put", "/authors/glates", {"title": "Glatēs", "article": pk})
            self.assertEqual(r.status_code, 400)
            self.assertIn("no such article", r.json()["detail"])

        # back to a text here
        r = self.send("put", "/authors/glates", {"title": "Glatēs", "body": "b"}).json()
        self.assertEqual((r["article"], r["body"]), (None, "b"))

        # without their article, authors stay
        self.send("put", "/authors/glates", {"title": "Glatēs", "article": about["id"]})
        self.assertEqual(self.send("delete", "/culture/articles/glates").status_code, 204)
        self.assertIsNone(self.get("/authors/glates")["article"])

    def test_prefaces(self):
        picture = Picture.objects.create(name="a" * 32, width=1, height=1, thumb_width=1, thumb_height=1)
        word = self.make("bāgs", "")
        work = self.write("Poem", preface=f"About [bāgs](/entry/{word['id']}).\r\n\n![x](picture:{picture.id})", body="Line")
        self.assertEqual((work["body"], work["preface"].startswith("About [")), ("Line", True))
        self.assertEqual([p["id"] for p in work["pictures"]], [picture.id])
        self.assertIn(str(word["id"]), work["linked_words"])
        self.assertNotIn("preface", self.get("/works")[0])
        self.assertIn('content="About bāgs."', self.client.get("/api/share/head/work/poem").content.decode())
        from .services import relink_entry

        relink_entry(word["id"], 777, user=None)
        self.assertIn("(/entry/777)", Work.objects.get(slug="poem").preface)
        self.assertEqual(TextRevision.objects.filter(work__slug="poem").first().snapshot["body"], "Line")

    def test_pdfs(self):
        for data, message in [(b"<html>", "not a PDF"), (b"", "")]:
            r = self.upload(data)
            self.assertIn(r.status_code, (400, 422))
            self.assertIn(message, str(r.json()["detail"]))
        first = self.upload().json()
        self.assertEqual((first["filename"], first["size"]), ("Biblja draft.pdf", len(PDF)))
        work = self.write("Biblja", kind="translation", status="in_progress", document=first["id"])
        self.assertEqual(work["document"], first)
        self.sign_out()
        served = self.client.get(first["url"])
        self.assertEqual(b"".join(served.streaming_content), PDF)
        self.assertEqual((served["Content-Type"], served["X-Frame-Options"], served["X-Content-Type-Options"]),
                         ("application/pdf", "DENY", "nosniff"))
        self.assertIn('inline; filename="biblja.pdf"', served["Content-Disposition"])
        for name in ("x.pdf", "a" * 32 + ".pdf", "..%2Fdb.sqlite3"):
            self.assertEqual(self.client.get(f"/api/work-files/{name}").status_code, 404)

    def test_parts_of_pdfs(self):
        data = PDF + bytes(range(256)) * 1000
        url, size = self.upload(data).json()["url"], len(data)
        self.assertEqual(self.client.get(url)["Accept-Ranges"], "bytes")
        for asked, start, end in [("0-9", 0, 9), ("5-5", 5, 5), ("100-199999", 100, 199_999), ("9-", 9, size - 1),
                                  ("-7", size - 7, size - 1), (f"9-{size * 2}", 9, size - 1), (f"-{size * 2}", 0, size - 1)]:
            r = self.client.get(url, headers={"Range": f"bytes={asked}"})
            self.assertEqual((r.status_code, r["Content-Range"], r["Content-Length"]),
                             (206, f"bytes {start}-{end}/{size}", str(end - start + 1)), asked)
            self.assertEqual(b"".join(r.streaming_content), data[start:end + 1])
        for asked in ("bytes=9-2", "bytes=-", "bytes=0-1,5-6", "lines=1-2", "bytes=a-b"):
            r = self.client.get(url, headers={"Range": asked})
            self.assertEqual((r.status_code, len(b"".join(r.streaming_content))), (200, size), asked)
        for asked in (f"bytes={size}-", "bytes=-0"):
            self.assertEqual(self.client.get(url, headers={"Range": asked}).status_code, 416, asked)

    def test_replaced_and_unused_pdfs_go(self):
        first, second = self.upload().json(), self.upload().json()
        data = {"title": "Biblja", "kind": "translation"}
        self.write(**data, document=first["id"])
        self.assertEqual(self.send("post", "/works", {**data, "title": "Other", "document": first["id"]}).status_code, 400)
        self.assertEqual(self.send("put", "/works/biblja", {**data, "document": 99999}).status_code, 400)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.send("put", "/works/biblja", {**data, "document": second["id"]}).json()["document"], second)
        self.assertEqual(self.stored(), [second["url"].rsplit("/", 1)[1]])
        # saving again with the same one keeps it
        with self.captureOnCommitCallbacks(execute=True):
            self.send("put", "/works/biblja", {**data, "document": second["id"]})
        self.assertEqual(len(self.stored()), 1)
        # one never saved with a work is cleared a day later, and one in use is not
        self.upload()
        Document.objects.update(uploaded_at=timezone.now() - dt.timedelta(days=2))
        third = self.upload().json()
        self.assertEqual({d.pk for d in Document.objects.all()}, {second["id"], third["id"]})
        with self.captureOnCommitCallbacks(execute=True):
            self.send("delete", "/works/biblja")
        self.assertEqual(self.stored(), [third["url"].rsplit("/", 1)[1]])

    def test_size_limit(self):
        class Huge:
            size = files.MAX_BYTES + 1
        with self.assertRaises(files.DocumentError):
            files.store_upload(Huge())

    # --- with the dictionary

    def test_merging_entries_leads_links_on(self):
        a, b = self.make("bāgs", ""), self.make("bāgs", "x")
        self.write("Poem", body=f"[bāgs](/entry/{a['id']}) [x](/entry/{a['id']}9)")
        from dictionary.homonyms import merge_entry

        merge_entry(a["id"], b["id"], user=None)
        self.assertEqual(Work.objects.get(slug="poem").body, f"[bāgs](/entry/{b['id']}) [x](/entry/{a['id']}9)")
        self.assertFalse(Entry.objects.filter(pk=a["id"]).exists())

    def test_link_previews(self):
        self.write("A <b>", body="First *words*.\n\nMore.")
        head = self.client.get("/api/share/head/work/a-b").content.decode()
        self.assertIn("<title>A &lt;b&gt; · Works · Oderian</title>", head)
        self.assertIn('content="First words."', head)
        self.assertIn('/works/a-b"', head)
        self.assertIn("<title>Oderian</title>", self.client.get("/api/share/head/work/nothing").content.decode())

        self.write("Kalendās", kind="translation", medium="Literature", status="in_progress", author="Charles Dickens",
                   original_title="A Christmas Carol", translator="N", summary="A tale.")
        head = self.client.get("/api/share/head/work/kalendas").content.decode()
        self.assertIn('og:description" content="Literature · A Christmas Carol by Charles Dickens, translated by N · In progress\nA tale."', head)
        self.assertIn('og:site_name" content="Wadgarinas Urdabāgs · Works"', head)
        card = re.search(r'og:image" content="https://testserver(/api/share/card/work/kalendas\?v=\w+)"', head)[1]
        r = self.client.get(card)
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "image/png"))
        self.assertEqual(self.client.get("/api/share/card/work/nothing").status_code, 404)

        head = self.client.get("/api/share/head/section/works").content.decode()
        self.assertIn("<title>Works · Oderian</title>", head)
        self.assertIn("2 works: A &lt;b&gt; and Kalendās.", head)


class AuthorMigrationTests(TransactionTestCase):
    def migrate(self, name):
        executor = MigrationExecutor(connection)
        executor.migrate([("library", name)])
        return MigrationExecutor(connection).loader.project_state([("library", name)]).apps

    def test_names_become_authors_and_back(self):
        self.addCleanup(self.migrate, "0003_author_article")
        Work = self.migrate("0001_initial").get_model("library", "Work")
        Work.objects.create(title="a", slug="a", kind="original", author="Keunfritus")
        Work.objects.create(title="b", slug="b", kind="translation", author="New", translator="keunfritus")
        Work.objects.create(title="c", slug="c", kind="original")
        edited = Work.objects.get(slug="a").updated_at
        apps = self.migrate("0002_authors")
        Work = apps.get_model("library", "Work")
        a, b, c = Work.objects.order_by("slug")
        self.assertEqual((a.author.slug, a.author.title, a.updated_at), ("keunfritus", "Keunfritus", edited))
        self.assertEqual((b.author.slug, b.translator_id, c.author_id), ("new-2", a.author_id, None))
        self.assertEqual(apps.get_model("library", "Author").objects.count(), 2)
        Work = self.migrate("0001_initial").get_model("library", "Work")
        self.assertEqual(list(Work.objects.order_by("slug").values_list("author", "translator")),
                         [("Keunfritus", ""), ("New", "Keunfritus"), ("", "")])
