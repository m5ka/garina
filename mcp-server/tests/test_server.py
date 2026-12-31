import json
import unittest

import httpx2
from mcp import Client
from starlette.testclient import TestClient

import garina_mcp
from garina_mcp import Api, Budget

META = {"tags": [{"id": 7, "name": "animals"}], "varieties": [
    {"id": 1, "slug": "coastal", "name": "Coastal", "excerpt": "Spoken by the sea.", "entry_count": 3}]}
GLOSS = {"emoji": "🐕", "text": "dog", "first_period": "classical", "last_period": None}
ROW = {
    "id": 12, "headword": "qān", "homonym": None, "forms": [], "variety_forms": [], "varieties": [],
    "parts_of_speech": [{"pos": "noun", "gender": "masculine", "transitivity": "", "stem": ""}],
    "glosses": [{**GLOSS, "pos": "noun", "labels": ["poetic"], "varieties": []}], "needs_review": False,
}
LINK = {"id": 13, "headword": "qānis", "homonym": 1, "gloss": "🐕 of a dog"}
ENTRY = {
    "id": 12, "kind": "word", "headword": "qān", "homonym": None, "forms": [], "variety_forms": [], "varieties": [],
    "etymology": "from PIE", "etymology_links": [{**LINK, "derived": True, "forms": []},
                                                 {**LINK, "id": 14, "derived": False, "forms": []}],
    "synonyms": [], "homonyms": [], "derivatives": [{**LINK, "id": 100 + n, "derived": None} for n in range(60)],
    "borrowings": [], "cognates": [], "roots": [], "notes": "",
    "see_also": [{"label": "", "url": "", "article": {"id": 1, "section": "wiki", "slug": "dogs", "title": "Dogs"}},
                 {"label": "", "url": "", "article": {"id": 2, "section": "culture", "slug": "dogs", "title": "Dogs in myth"}}],
    "see_also_entries": [{**LINK, "direct": True}],
    "parts_of_speech": [{
        "pos": "noun", "gender": "masculine", "transitivity": "", "stem": "", "inflection_notes": "", "glosses": [{
            **GLOSS, "note": "", "origin": "", "labels": [{"name": "poetic", "kind": "register"}], "tags": [7],
            "varieties": [], "subsenses": [], "examples": [{"id": 1, "text": "qān esti", "translation": "it is a dog", "note": ""}],
            "citations": [{"id": 1, "text": "qān lātrat", "translation": "", "date": "c. 150 BC", "author": "", "source": "Dog stele",
                           "locator": "line 2", "url": "", "note": ""}],
        }],
    }],
    "needs_review": False, "review_note": "SECRET",
}
ARTICLE = {"slug": "dogs", "title": "Dogs", "tags": [7], "updated_at": "2026-12-01T00:00:00Z",
           "body": "x" * 25_000, "entries": [LINK]}


class ToolTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.requests = []
        self.answers = {"/api/meta": META, "/api/entries": {"count": 1, "offset": 0, "items": [ROW]},
                        "/api/entries/12": ENTRY, "/api/wiki/articles/dogs": ARTICLE}
        self.use(budget=None)

    def use(self, budget):
        original = garina_mcp.api
        self.addCleanup(setattr, garina_mcp, "api", original)
        garina_mcp.api = Api(httpx2.MockTransport(self.answer), budget)

    def answer(self, request):
        self.requests.append(request)
        data = self.answers.get(request.url.path)
        if isinstance(data, Exception):
            raise data
        return httpx2.Response(200, json=data) if data is not None else httpx2.Response(404, json={"detail": "no"})

    async def call(self, tool, **arguments):
        async with Client(garina_mcp.mcp) as client:
            result = await client.call_tool(tool, arguments)
        text = result.content[0].text
        return text if result.is_error else json.loads(text)

    async def test_every_tool_is_marked_read_only(self):
        async with Client(garina_mcp.mcp) as client:
            tools = (await client.list_tools()).tools
        self.assertEqual({t.name for t in tools},
                         {"search_words", "get_entry", "list_varieties", "search_wiki", "get_article"})
        self.assertTrue(all(t.annotations.read_only_hint for t in tools))

    async def test_search_passes_filters_and_trims_rows(self):
        found = await self.call("search_words", query=" dog ", part_of_speech="noun", period="neo", variety="coastal")
        params = dict(self.requests[0].url.params)
        self.assertEqual((params["q"], params["pos"], params["period"], params["variety"]),
                         ("dog", "noun", "neo", "coastal"))
        self.assertEqual(found["words"], [{
            "id": 12, "url": "http://localhost:5173/entry/12", "headword": "qān", "grammar": ["noun, masculine"],
            "meanings": [{"text": "dog", "pos": "noun", "since": "classical", "labels": ["poetic"]}],
        }])

    async def test_search_without_results_tries_other_spellings(self):
        self.answers["/api/entries"] = {"count": 0, "offset": 0, "items": []}
        self.assertEqual((await self.call("search_words", query="patar"))["total"], 0)
        self.assertEqual([r.url.params.get("respelled") for r in self.requests], [None, "true"])

    async def test_entry(self):
        text = json.dumps(entry := await self.call("get_entry", entry_id=12))
        self.assertEqual([e["id"] for e in entry["derived_from"]], [13])
        self.assertEqual([e["id"] for e in entry["compared_with"]], [14])
        self.assertEqual((len(entry["derived_words"]), entry["derived_words_total"]), (50, 60))
        self.assertEqual(entry["parts_of_speech"][0]["meanings"][0]["topics"], ["animals"])
        self.assertEqual(entry["parts_of_speech"][0]["meanings"][0]["citations"],
                         [{"text": "qān lātrat", "date": "c. 150 BC", "source": "Dog stele", "locator": "line 2"}])
        self.assertEqual(entry["see_also"], [{"title": "Dogs", "slug": "dogs"},
                                             {"title": "Dogs in myth", "url": "http://localhost:5173/culture/dogs"}])
        self.assertEqual([e["id"] for e in entry["see_also_words"]], [13])
        self.assertNotIn("SECRET", text)
        self.assertNotIn("review", text)

    async def test_long_article_comes_in_parts(self):
        first = await self.call("get_article", slug="dogs")
        self.assertEqual((len(first["text"]), first["next_offset"]), (20_000, 20_000))
        second = await self.call("get_article", slug="dogs", offset=20_000)
        self.assertEqual(len(second["text"]), 5_000)
        self.assertNotIn("next_offset", second)

    async def test_varieties_come_from_the_kept_names(self):
        for _ in range(3):
            self.assertEqual((await self.call("list_varieties"))["varieties"][0]["slug"], "coastal")
        self.assertEqual(len(self.requests), 1)

    async def test_input_cannot_leave_its_place_in_the_address(self):
        for slug in ("../../auth/session", "dogs/revisions", "dogs?x=1", "dogs\n", "%2e%2e", ""):
            self.assertIn("slug", await self.call("get_article", slug=slug), slug)
        self.assertIn("entry_id", await self.call("get_entry", entry_id="12/revisions"))
        self.assertIn("limit", await self.call("search_words", limit=1000))
        self.assertEqual(self.requests, [])

    async def test_only_anonymous_get_requests(self):
        await self.call("search_words", query="dog")
        await self.call("get_entry", entry_id=12)
        await self.call("get_article", slug="dogs")
        for r in self.requests:
            self.assertEqual(r.method, "GET")
            self.assertFalse({"cookie", "authorization", "x-csrftoken"} & set(r.headers))

    async def test_errors_are_explained_without_details(self):
        self.assertIn("no entry with the id 99", await self.call("get_entry", entry_id=99))
        self.answers["/api/entries"] = httpx2.ConnectError("backend:8000 refused")
        error = await self.call("search_words", query="dog")
        self.assertIn("not answering", error)
        self.assertNotIn("8000", error)

    async def test_budget_stops_requests_to_the_backend(self):
        now = [0.0]
        self.use(Budget(rate=5, burst=2, clock=lambda: now[0]))
        for _ in range(2):
            self.assertEqual((await self.call("search_words", query="dog"))["total"], 1)
        self.assertIn("too many requests", await self.call("search_words", query="dog"))
        self.assertEqual(len(self.requests), 2)
        now[0] += 0.2
        self.assertEqual((await self.call("search_words", query="dog"))["total"], 1)


class HttpTests(unittest.TestCase):
    LIST = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}

    @classmethod
    def setUpClass(cls):
        cls.http = cls.enterClassContext(TestClient(garina_mcp.create_app(), base_url="http://localhost:8080"))

    def post(self, body=None, **headers):
        return self.http.post("/mcp", json=body or self.LIST, headers={
            "Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2025-06-18", **headers})

    def test_client_of_an_older_protocol_version(self):
        response = self.post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["result"]["tools"]), 5)
        self.assertNotIn("mcp-session-id", response.headers)

    def test_other_origins_and_hosts_are_refused(self):
        self.assertEqual(self.post(Origin="https://evil.example").status_code, 403)
        self.assertEqual(self.post(Origin="http://localhost:5173").status_code, 200)
        self.assertEqual(self.post(Host="evil.example").status_code, 421)

    def test_no_open_streams_and_no_large_bodies(self):
        self.assertEqual(self.http.get("/mcp", headers={"Accept": "text/event-stream"}).status_code, 405)
        self.assertEqual(self.post({**self.LIST, "params": {"x": "x" * 70_000}}).status_code, 413)
