import datetime as dt
import os
import struct
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from .models import Recording, Revision
from .recordings import MAX_SECONDS, RATE
from .tests import SignedInEditor


def wav(seconds=1.0, *, rate=RATE, channels=1, codec=1, bits=16, claimed=None):
    samples = b"\x00\x10\x00\xf0" * int(seconds * rate / 2)
    size = len(samples) if claimed is None else claimed
    return struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + size, b"WAVE", b"fmt ", 16, codec, channels, rate,
                       rate * channels * bits // 8, channels * bits // 8, bits, b"data", size) + samples


@override_settings(GARINA_REQUIRE_2FA=False)
class RecordingTests(SignedInEditor, TestCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        settings = override_settings(GARINA_RECORDINGS_DIR=self.folder)
        settings.enable()
        self.addCleanup(settings.disable)

    def upload(self, data):
        return self.client.post("/api/recordings", {"file": SimpleUploadedFile("r.wav", data)})

    def record(self, seconds=1.0):
        r = self.upload(wav(seconds))
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def send(self, method, url, data=None, status=200):
        with self.captureOnCommitCallbacks(execute=True):
            r = getattr(self.client, method)(url, data, content_type="application/json")
        self.assertEqual(r.status_code, status, r.content)
        return r.json() if r.content else None

    def body(self, entry=None, *, word=None, example=None, citation=None):
        """An entry as the form sends it; the arguments are recording ids (or {} to not mention one)."""
        def given(value):
            return {} if value == {} else {"recording_id": value}

        gloss = {"text": "apple", "first_period": "classical"}
        ex, cit = {"text": "raudas abāl"}, {"text": "abāl est", "source": "A stone"}
        pos = {"pos": "noun"}
        if entry:
            old = entry["parts_of_speech"][0]
            pos["id"], gloss["id"] = old["id"], old["glosses"][0]["id"]
            ex["id"], cit["id"] = (old["glosses"][0][k][0]["id"] for k in ("examples", "citations"))
        gloss |= {"examples": [ex | given(example)], "citations": [cit | given(citation)]}
        return {"headword": "abāl", **given(word), "parts_of_speech": [{**pos, "glosses": [gloss]}]}

    def ids(self, entry):
        gloss = entry["parts_of_speech"][0]["glosses"][0]
        return [r and r["id"] for r in (entry["recording"], gloss["examples"][0]["recording"], gloss["citations"][0]["recording"])]

    def files(self):
        return len(os.listdir(self.folder))

    def test_served_as_mp3_whole_and_in_parts(self):
        up = self.record(2)
        self.assertEqual(up["duration"], 2000)
        whole = self.client.get(up["url"])
        data = b"".join(whole.streaming_content)
        self.assertEqual((whole["Content-Type"], whole["Accept-Ranges"]), ("audio/mpeg", "bytes"))
        self.assertIn("immutable", whole["Cache-Control"])
        self.assertIn("sandbox", whole["Content-Security-Policy"])
        self.assertEqual(data[0], 0xFF)  # an MPEG frame
        self.assertAlmostEqual(len(data), 16_000, delta=1500)  # 64 kbit/s
        # what Safari asks first
        part = self.client.get(up["url"], headers={"Range": "bytes=0-1"})
        self.assertEqual((part.status_code, part["Content-Range"]), (206, f"bytes 0-1/{len(data)}"))
        self.assertEqual(b"".join(part.streaming_content), data[:2])
        self.assertEqual(self.client.get(up["url"], headers={"Range": "bytes=999999-"}).status_code, 416)
        self.assertEqual(self.client.get("/api/recording-files/../../db.sqlite3").status_code, 404)
        self.assertEqual(self.client.get(f"/api/recording-files/{'0' * 32}.mp3").status_code, 404)

    def test_only_recordings_of_the_one_shape_are_taken(self):
        for bad in (b"", b"ID3 something", b"\x1aE\xdf\xa3webm", wav(rate=44_100), wav(channels=2), wav(codec=3), wav(bits=8),
                    wav(claimed=10), wav(claimed=10**6), wav() + b"x", wav(0.01), wav(MAX_SECONDS + 0.1)):
            self.assertEqual(self.upload(bad).status_code, 400, bad[:44])
        self.assertEqual((Recording.objects.count(), self.files()), (0, 0))
        self.assertEqual(self.record(MAX_SECONDS)["duration"], MAX_SECONDS * 1000)

    def test_only_editors_record(self):
        up = self.record()
        self.client.post("/api/auth/logout", content_type="application/json")
        self.assertIn(self.upload(wav()).status_code, (401, 403))
        self.assertEqual(self.client.get(up["url"]).status_code, 200)

    def test_saved_with_a_word_and_its_sentences(self):
        a, b, c = (self.record()["id"] for _ in range(3))
        entry = self.send("post", "/api/entries", self.body(word=a, example=b, citation=c), 201)
        self.assertEqual(self.ids(entry), [a, b, c])
        url = f"/api/entries/{entry['id']}"
        self.assertEqual(self.ids(self.client.get(url).json()), [a, b, c])

        # an older client does not mention them: they stay
        self.assertEqual(self.ids(self.send("put", url, self.body(entry, word={}, example={}, citation={}))), [a, b, c])
        # another take, one taken off, one kept: what is not used any more goes, file and all
        d = self.record()["id"]
        self.assertEqual(self.ids(self.send("put", url, self.body(entry, word=d, example=None, citation=c))), [d, None, c])
        self.assertEqual(set(Recording.objects.values_list("pk", flat=True)), {c, d})
        self.assertEqual(self.files(), 2)
        # one that is gone is refused, and nothing changes
        self.send("put", url, self.body(entry, word=a, example=None, citation=None), 400)
        self.assertEqual(self.ids(self.client.get(url).json()), [d, None, c])
        self.assertEqual(self.files(), 2)

        self.send("delete", url, status=204)
        self.assertEqual((Recording.objects.count(), self.files()), (0, 0))
        self.assertEqual(Revision.objects.get(action="deleted").snapshot["recording"]["id"], d)

    def test_split_shares_and_merge_keeps_one(self):
        a = self.record()["id"]
        data = {"headword": "abāl", "recording_id": a, "parts_of_speech": [
            {"pos": pos, "glosses": [{"text": pos, "first_period": "classical"}]} for pos in ("noun", "verb")]}
        old = self.send("post", "/api/entries", data, 201)
        new = self.send("post", f"/api/entries/{old['id']}/split", {"pos_id": old["parts_of_speech"][1]["id"]}, 201)
        self.assertEqual(new["recording"]["id"], a)
        self.send("delete", f"/api/entries/{new['id']}", status=204)  # the other still has it
        self.assertEqual(self.files(), 1)

        b = self.record()["id"]
        other = self.send("post", "/api/entries", {**data, "recording_id": b}, 201)
        merged = self.send("post", f"/api/entries/{other['id']}/merge", {"into": old["id"]})
        self.assertEqual((merged["recording"]["id"], self.files()), (a, 1))
        bare = self.send("post", "/api/entries", {**data, "recording_id": None}, 201)
        merged = self.send("post", f"/api/entries/{old['id']}/merge", {"into": bare["id"]})
        self.assertEqual((merged["recording"]["id"], self.files()), (a, 1))

    def test_abandoned_takes_are_cleared(self):
        old, fresh, used = (self.record()["id"] for _ in range(3))
        self.send("post", "/api/entries", self.body(word=used), 201)
        Recording.objects.filter(pk__in=[old, used]).update(uploaded_at=timezone.now() - dt.timedelta(days=2))
        with self.captureOnCommitCallbacks(execute=True):
            last = self.record()["id"]
        self.assertEqual(set(Recording.objects.values_list("pk", flat=True)), {fresh, used, last})
        self.assertEqual(self.files(), 3)
