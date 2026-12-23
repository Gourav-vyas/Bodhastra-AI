"""Offline checks. No Ollama process, downloads, or persistent state required."""
import asyncio
import json
import unittest
from contextlib import asynccontextmanager

import httpx

from backend.config import Settings
from backend.main import create_app
from backend.schemas import ChatRequest
from backend.services.answers import AnswerStream
from backend.services.ollama_service import OllamaService, build_payload


BODY = {"messages": [{"role": "user", "content": "Hello"}]}


def frames(*messages, done=True):
    lines = [{"message": message, "done": False} for message in messages]
    if done:
        lines.append({"done": True, "eval_duration": 123000000, "eval_count": 5})
    return httpx.Response(200, text="".join(json.dumps(line) + "\n" for line in lines))


def with_default_model(handler):
    def dispatch(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "bodhastra:4b"}]})
        return handler(request)
    return dispatch


@asynccontextmanager
async def client_for(handler, *, discovery=False):
    if not discovery:
        handler = with_default_model(handler)
    app = create_app(Settings(_env_file=None, ollama_model="bodhastra:4b"), httpx.MockTransport(handler))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            yield client


class ChatTests(unittest.IsolatedAsyncioTestCase):
    async def test_health_models_and_cors(self):
        def tags(request):
            self.assertEqual(request.url.path, "/api/tags")
            return httpx.Response(200, json={"models": [{"name": "bodhastra:4b"}]})

        async with client_for(tags, discovery=True) as client:
            origin = "http://localhost:5173"
            health = await client.get("/api/health", headers={"Origin": origin})
            self.assertEqual(health.headers["access-control-allow-origin"], origin)
            self.assertTrue(health.json()["model_available"])
            self.assertEqual((await client.get("/api/models")).json()["models"], ["bodhastra:4b"])

    async def test_missing_model(self):
        def handler(request):
            if request.method == "GET":
                return httpx.Response(200, json={"models": []})
            return httpx.Response(404)

        async with client_for(handler, discovery=True) as client:
            health = (await client.get("/api/health")).json()
            self.assertTrue(health["ollama_connected"])
            self.assertFalse(health["model_available"])
            self.assertEqual((await client.post("/api/chat", json=BODY)).status_code, 503)

    async def test_offline_and_timeout(self):
        for error, status in [(httpx.ConnectError, 503), (httpx.ReadTimeout, 504)]:
            def fail(request):
                raise error("internal diagnostic")

            async with client_for(fail, discovery=True) as client:
                health = (await client.get("/api/health")).json()
                self.assertFalse(health["ollama_connected"])
                self.assertEqual((await client.get("/api/models")).status_code, status)
                self.assertEqual((await client.post("/api/chat", json=BODY)).status_code, status)
                event = (await client.post("/api/chat/stream", json=BODY)).json()
                self.assertEqual(event["status"], status)
                self.assertNotIn("internal diagnostic", str(event))

    async def test_normal_and_streamed_answers(self):
        calls = []

        def handler(request):
            calls.append(json.loads(request.content))
            return frames({"thinking": "private"}, {"content": '{"answer":"नम'},
                          {"content": 'स्ते\\nBodhastra"}'})

        async with client_for(handler) as client:
            result = (await client.post("/api/chat", json=BODY)).json()
            self.assertEqual(result["message"]["content"], "नमस्ते\nBodhastra")
            self.assertEqual(result["metrics"]["generation_ms"], 123)
            response = await client.post("/api/chat/stream", json=BODY)
            events = [json.loads(line) for line in response.text.splitlines()]
            self.assertEqual([item["type"] for item in events], ["delta", "delta", "done"])
            self.assertNotIn("private", response.text)
        self.assertEqual(len(calls), 2)
        self.assertFalse(calls[0]["think"])
        self.assertEqual(calls[0]["messages"][0]["role"], "system")
        self.assertEqual(calls[0]["model"], "bodhastra:4b")

    async def test_deep_thinking_never_streams_reasoning(self):
        def handler(request):
            self.assertTrue(json.loads(request.content)["think"])
            return frames({"thinking": "private"}, {"content": "<thi"},
                          {"content": "nk>hidden</th"}, {"content": "ink>Paris"})

        async with client_for(handler) as client:
            response = await client.post("/api/chat/stream", json={**BODY, "think": True})
            self.assertNotIn("private", response.text)
            self.assertNotIn("hidden", response.text)
            self.assertEqual(json.loads(response.text.splitlines()[0])["content"], "Paris")

    async def test_implicit_thinking_prefix_stays_private(self):
        def handler(request):
            return frames({"content": "private"}, {"content": " details</thi"},
                          {"content": "nk>final "}, {"content": "answer"})

        async with client_for(handler) as client:
            response = await client.post("/api/chat/stream", json={**BODY, "think": True})
            events = [json.loads(line) for line in response.text.splitlines()]
            self.assertEqual([e["content"] for e in events[:-1]], ["final ", "answer"])
            self.assertEqual(events[-1]["type"], "done")
            self.assertNotIn("private", response.text)

    async def test_unseparated_deep_output_fails_closed(self):
        async with client_for(lambda req: frames({"content": "private"})) as client:
            response = await client.post("/api/chat/stream", json={**BODY, "think": True})
            self.assertNotIn("private", response.text)
            self.assertEqual(response.json()["type"], "error")

    async def test_invalid_input_and_partial_response(self):
        async with client_for(lambda req: frames({"content": "unstructured text"}, done=False)) as client:
            for body in [{"messages": []}, {"messages": [{"role": "system", "content": "test"}]},
                         {**BODY, "think": "false"}, {"messages": [{"role": "user", "content": " "}]}]:
                self.assertEqual((await client.post("/api/chat", json=body)).status_code, 422)
            response = await client.post("/api/chat/stream", json=BODY)
            self.assertNotIn("unstructured text", response.text)
            self.assertEqual(response.json()["type"], "error")
            long_body = {"messages": [{"role": "user", "content": "x" * 40000}]}
            self.assertEqual((await client.post("/api/chat", json=long_body)).status_code, 413)

    async def test_token_limit_keeps_decoded_answer_only(self):
        for think, start, end in [
            (False, {'content': '{"answer":"Hello'}, {'content': r'!\u09'}),
            (True, {"thinking": "private"}, {"content": "Hello!<thi"}),
        ]:
            def handler(request):
                lines = [{"message": start, "done": False},
                         {"message": end, "done": True, "done_reason": "length"}]
                return httpx.Response(200, text="\n".join(map(json.dumps, lines)))

            async with client_for(handler) as client:
                body = {**BODY, "think": think}
                response = await client.post("/api/chat/stream", json=body)
                events = [json.loads(line) for line in response.text.splitlines()]
                self.assertEqual("".join(e["content"] for e in events[:-1]), "Hello!")
                self.assertEqual(events[-1]["type"], "done")
                self.assertEqual(events[-1]["metrics"]["finish_reason"], "length")
                result = (await client.post("/api/chat", json=body)).json()
                self.assertEqual(result["message"]["content"], "Hello!")
                self.assertEqual(result["metrics"]["finish_reason"], "length")

    async def test_cancel_closes_ollama_while_thinking(self):
        started, closed = asyncio.Event(), asyncio.Event()

        class WaitingStream(httpx.AsyncByteStream):
            async def __aiter__(self):
                started.set()
                yield b'{"message":{"thinking":"private"}}\n'
                await asyncio.Event().wait()

            async def aclose(self):
                closed.set()

        transport = httpx.MockTransport(with_default_model(lambda req: httpx.Response(200, stream=WaitingStream())))
        async with httpx.AsyncClient(base_url="http://test", transport=transport) as client:
            service = OllamaService(client, Settings(_env_file=None))
            events = service.events(ChatRequest(**BODY, think=True))
            task = asyncio.create_task(anext(events))
            await asyncio.wait_for(started.wait(), timeout=2)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertTrue(closed.is_set())

    async def test_server_error_and_token_limit(self):
        for response, expected in [
            (httpx.Response(500, text="internal failure"), "memory"),
            (httpx.Response(200, json={"done": True, "done_reason": "length"}), "token limit"),
        ]:
            async with client_for(lambda req: response) as client:
                result = await client.post("/api/chat/stream", json=BODY)
                self.assertIn(expected, result.json()["detail"])
                self.assertNotIn("internal failure", result.text)

    async def test_disconnected_browser_cancels_stream(self):
        started, closed = asyncio.Event(), asyncio.Event()

        class WaitingStream(httpx.AsyncByteStream):
            async def __aiter__(self):
                started.set()
                yield b'{"message":{"thinking":"private"}}\n'
                await asyncio.Event().wait()

            async def aclose(self):
                closed.set()

        app = create_app(Settings(_env_file=None), httpx.MockTransport(
            with_default_model(lambda req: httpx.Response(200, stream=WaitingStream()))
        ))
        request_body = json.dumps({**BODY, "think": True}).encode()
        scope = {
            "type": "http", "method": "POST", "path": "/api/chat/stream",
            "headers": [(b"content-type", b"application/json")], "query_string": b"",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
        }
        sent = False

        async def receive():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": request_body}
            await started.wait()
            return {"type": "http.disconnect"}

        async def send(event):
            self.assertNotIn(b"private", event.get("body", b""))

        async with app.router.lifespan_context(app):
            await asyncio.wait_for(app(scope, receive, send), timeout=3)
        self.assertTrue(closed.is_set())

    def test_history_limits_keep_whole_turns(self):
        messages = [{"role": role, "content": str(i)} for i, role in enumerate(
            ["user", "assistant", "user", "assistant", "user"])]
        config = Settings(_env_file=None, max_messages=4)
        payload = build_payload(ChatRequest(messages=messages), config)
        self.assertEqual(payload["messages"][1:], messages[-3:])

    def test_json_escapes_and_split_tags(self):
        stream = AnswerStream(structured=True)
        raw = json.dumps({"answer": 'हिंदी\n"hello" 😀<think>secret</think>!'})
        output = "".join(stream.feed(char, False) for char in raw)
        self.assertEqual(output + stream.feed("", True), 'हिंदी\n"hello" 😀!')
