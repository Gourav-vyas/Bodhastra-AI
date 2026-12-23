"""Offline routing and inference contract tests with a mocked Ollama."""
import asyncio
import json
import unittest

import httpx

from backend.config import Settings
from backend.schemas import ChatRequest
from backend.services.embeddings import OllamaEmbedder
from backend.services.ollama_service import OllamaError, OllamaService
from backend.services.routing import intent
from backend.tests.test_api import client_for, frames


GENERAL, CODE, DEEP, EMBED = "bodhastra:4b", "qwen2.5-coder:7b", "deepseek-r1:7b", "nomic-embed-text:latest"


def body(prompt, **options):
    return {"messages": [{"role": "user", "content": prompt}], **options}


class FakeOllama:
    def __init__(self):
        self.names = [GENERAL, CODE, DEEP, EMBED]
        self.calls = []
        self.fail = None
        self.vectors = [[1.0, 0.5], [0.5, 0.25]]

    def __call__(self, request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [
                *({"name": name} for name in self.names),
                {"name": "remote", "remote_host": "example.invalid"},
            ]})
        payload = json.loads(request.content)
        self.calls.append(payload)
        model = payload["model"]
        if request.url.path == "/api/embed":
            return httpx.Response(200, json={"model": model, "embeddings": self.vectors})
        assert request.url.path == "/api/chat"
        if model == self.fail:
            return httpx.Response(500)
        if model == GENERAL:
            return frames({"content": '{"answer":"hello"}'})
        if model == CODE:
            return frames({"content": "print("}, {"content": "42)"})
        if model == DEEP:
            return frames({"thinking": "one "}, {"content": "<thi"},
                          {"content": "nk>two</th"}, {"content": "ink>42"})
        raise AssertionError(model)


class RoutingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.fake = FakeOllama()

    def test_languages(self):
        for expected, prompts in {
            "general": ["Hello, how are you?", "Explain AWS EC2 in Hindi.",
                        "आप कैसे हैं?", "Mera naam kya hai?", "What is my project codeword?",
                        "Plan my trip for 2026-12-30", "Where is the space program based?"],
            "coding": ["Write a Python calculator program.", "Debug this Python function.",
                       "Mujhe Python mein ek REST API bana kar do.", "कोड में बग ठीक करो",
                       "Fix a bug in my code", "C# examples", "Write a program to sort numbers",
                       "पायथन प्रोग्राम लिखो", "Help me build a polished React component."],
            "reasoning": ["Solve a complex mathematical reasoning problem.", "Prove this theorem",
                          "यह तार्किक पहेली हल करो", "ganit ki paheli solve karo", "2 + 3 * 4"],
        }.items():
            for prompt in prompts:
                with self.subTest(prompt=prompt):
                    self.assertEqual(intent(prompt), expected)

    async def test_catalog_refresh_and_fallback(self):
        async with client_for(self.fake, discovery=True) as client:
            self.fake.names.remove(CODE)
            data = (await client.get("/api/models")).json()
            self.assertEqual(data["models"], self.fake.names)
            self.assertFalse(next(m["available"] for m in data["registry"] if m["name"] == CODE))
            response = await client.post("/api/chat/stream", json=body("Debug Python", progress=True))
            route, delta, done = map(json.loads, response.text.splitlines())
            for event in (route, done):
                self.assertEqual((event["model"], event["fallback_from"]), (GENERAL, CODE))
            self.assertEqual(delta["content"], "hello")
            self.fake.names.append(CODE)
            result = (await client.post("/api/chat", json=body("Debug Python", think=True))).json()
            self.assertEqual(result["model"], CODE)
            self.assertNotIn("think", self.fake.calls[-1])
            self.assertNotIn("format", self.fake.calls[-1])

    async def test_manual_selection_and_missing(self):
        async with client_for(self.fake, discovery=True) as client:
            for tag in (CODE, DEEP, GENERAL):
                result = (await client.post("/api/chat", json=body("Logic puzzle", model=tag))).json()
                self.assertEqual(result["model"], tag)
                self.assertEqual(self.fake.calls[-1]["model"], tag)
            self.fake.names.remove(DEEP)
            for tag, status in [(DEEP, 503), (EMBED, 422), ("unregistered", 422)]:
                response = await client.post("/api/chat", json=body("hi", model=tag))
                self.assertEqual(response.status_code, status)
            self.assertEqual(len(self.fake.calls), 3)

    async def test_load_failure_only_falls_back_in_auto(self):
        self.fake.fail = DEEP
        async with client_for(self.fake, discovery=True) as client:
            result = (await client.post("/api/chat", json=body("Prove X"))).json()
            self.assertEqual((result["model"], result["fallback_from"]), (GENERAL, DEEP))
            response = await client.post("/api/chat", json=body("hi", model=DEEP))
            self.assertEqual(response.status_code, 502)
            self.assertEqual([p["model"] for p in self.fake.calls], [DEEP, GENERAL, DEEP])

    async def test_reasoning_and_history(self):
        async with client_for(self.fake, discovery=True) as client:
            request = body("Write Python")
            request["messages"].extend([{"role": "assistant", "content": "print(42)"},
                                        {"role": "user", "content": "Prove a theorem"}])
            response = await client.post("/api/chat", json={**request, "include_thinking": True})
            data = response.json()
            self.assertEqual(data["thinking"], "one two")
            self.assertEqual(data["message"]["content"], "42")
            self.assertTrue(self.fake.calls[-1]["think"])
            self.assertEqual(self.fake.calls[-1]["messages"][1:], request["messages"])
            request["messages"][-1]["content"] = "Continue"
            result = await client.post("/api/chat", json={**request, "previous_model": CODE})
            self.assertEqual(result.json()["model"], CODE)
            response = await client.post("/api/chat/stream", json=body("Logic puzzle", include_thinking=True))
            events = list(map(json.loads, response.text.splitlines()))
            self.assertEqual("".join(e["content"] for e in events if e["type"] == "thinking"), "one two")
            self.assertEqual("".join(e["content"] for e in events if e["type"] == "delta"), "42")

    async def test_embed_validation(self):
        self.fake.names[-1] = "nomic-embed-text"
        async with httpx.AsyncClient(base_url="http://test", transport=httpx.MockTransport(self.fake)) as client:
            embedder = OllamaEmbedder(OllamaService(client, Settings(_env_file=None)))
            texts = ["one", "two"]
            self.assertEqual(await embedder.embed(texts), self.fake.vectors)
            self.assertEqual(self.fake.calls[-1]["input"], texts)
            self.assertFalse(self.fake.calls[-1]["truncate"])
            with self.assertRaises(ValueError):
                await embedder.embed([" "])
            for vectors in ([], [[1]], [[], []], [[1], [2, 3]], [[True], [2]], [[1], ["x"]]):
                self.fake.vectors = vectors
                with self.assertRaises(OllamaError):
                    await embedder.embed(texts)
            self.fake.names.pop()
            with self.assertRaises(OllamaError) as error:
                await embedder.embed(texts)
            self.assertEqual(error.exception.status, 503)

    async def test_serial_execution_and_cancel_queued(self):
        async with httpx.AsyncClient(base_url="http://test", transport=httpx.MockTransport(self.fake)) as client:
            service = OllamaService(client, Settings(_env_file=None))
            first = service.events(ChatRequest(**body("hello")))
            self.assertEqual((await anext(first))["type"], "delta")
            queued = service.events(ChatRequest(**body("Debug Python", progress=True)))
            self.assertEqual((await anext(queued))["type"], "queued")
            task = asyncio.create_task(anext(queued))
            embed = asyncio.create_task(OllamaEmbedder(service).embed(["a", "b"]))
            await asyncio.sleep(0)
            self.assertFalse(embed.done())
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            await first.aclose()
            self.assertEqual(await asyncio.wait_for(embed, 2), self.fake.vectors)
            self.assertEqual([p["model"] for p in self.fake.calls], [GENERAL, EMBED])
