import datetime as dt
import re
import tempfile
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from dictionary.models import Entry, Picture
from dictionary.tests import SignedInEditor

from . import files
from .models import Document, Page, TextRevision, Work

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
        self.assertIn("<title>About · Oderian dictionary</title>", self.client.get("/api/share/head/page/about").content.decode())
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
        for method, url in [("put", "/pages/about"), ("post", "/works"), ("put", "/works/poem"), ("delete", "/works/poem")]:
            r = self.send(method, url, {"title": "x", "kind": "original"})
            self.assertIn(r.status_code, (401, 403), f"{method} {url}")
        self.assertIn(self.upload().status_code, (401, 403))
        self.assertEqual(self.get("/works/poem")["title"], "Poem")
        self.assertEqual(self.stored(), [])

    # --- works

    def test_works(self):
        a = self.write("Zāwāl", medium="poem", body="Line\nline", author=" Nkufrītā ")
        self.assertEqual((a["slug"], a["medium"], a["status"], a["author"]), ("zawal", "Poem", "finished", "Nkufrītā"))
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
        self.assertIn("<title>A &lt;b&gt; · Works · Oderian dictionary</title>", head)
        self.assertIn('content="First words."', head)
        self.assertIn('/works/a-b"', head)
        self.assertIn("<title>Oderian dictionary</title>", self.client.get("/api/share/head/work/nothing").content.decode())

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
        self.assertIn("<title>Works · Oderian dictionary</title>", head)
        self.assertIn("2 works: A &lt;b&gt; and Kalendās.", head)
