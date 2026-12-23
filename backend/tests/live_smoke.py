"""Opt-in end-to-end checks against the running local API and Ollama."""

import json
import re
from time import perf_counter

import httpx


def ask(client, label, prompt, *, history=(), stream=True, think=False):
    payload = {"messages": [*history, {"role": "user", "content": prompt}], "think": think}
    start = perf_counter()
    parts = []
    metrics = None
    if stream:
        with client.stream("POST", "/api/chat/stream", json=payload) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                event = json.loads(line)
                if event["type"] == "error":
                    raise RuntimeError(event["detail"])
                if event["type"] == "delta":
                    parts.append(event["content"])
                elif event["type"] == "done":
                    metrics = event["metrics"]
                else:
                    raise AssertionError("Unexpected stream event")
    else:
        result = client.post("/api/chat", json=payload).raise_for_status().json()
        assert set(result["message"]) == {"role", "content"}
        parts.append(result["message"]["content"])
        metrics = result["metrics"]
    total = (perf_counter() - start) * 1000
    answer = "".join(parts).strip()
    assert metrics and answer and metrics["finish_reason"] == "stop", label
    assert not re.search(r"</?(think|analysis|reasoning)", answer, re.I), label
    print(f"{label:14} first text {metrics['first_text_ms']:7.1f} ms  "
          f"generation {metrics['generation_ms']:7.1f} ms  "
          f"client total {total:7.1f} ms  pieces {len(parts)}")
    return answer


def run():
    with httpx.Client(base_url="http://127.0.0.1:8000", timeout=200, trust_env=False) as client:
        health = client.get("/api/health").raise_for_status().json()
        models = client.get("/api/models").raise_for_status().json()
        assert health["ollama_connected"] and health["model_available"], health
        assert health["active_model"] in models["models"]
        print("Local model", health["active_model"])
        first = "Remember the project codeword MARIGOLD. Reply only with OK."
        ack = ask(client, "Non-streaming", first, stream=False)
        history = [{"role": "user", "content": first}, {"role": "assistant", "content": ack}]
        recall = ask(client, "Context", "Give just the project codeword.", history=history)
        assert "MARIGOLD" in recall.upper()
        identity = ask(client, "Identity", "Who are you and who developed your model? One sentence.")
        assert "bodhastra" in identity.lower() and "qwen" in identity.lower()
        hindi = ask(client, "Hindi", "भारत की राजधानी क्या है? केवल हिंदी में उत्तर दो।")
        assert "दिल्ली" in hindi
        hinglish = ask(client, "Hinglish", "Hinglish mein batao ki laptop kya hota hai. Sirf ek short sentence.")
        assert re.search(r"\b(hai|hain|hota|ek|ka|ki|mein)\b", hinglish, re.I)
        assert not re.search(r"[\u0900-\u097f]", hinglish)
        for deep in (False, True):
            answer = ask(client, "Deep Thinking" if deep else "Normal",
                         "What is the capital of France? Give only the city name.", think=deep)
            assert answer.strip(" .*").lower() == "paris"


if __name__ == "__main__":
    run()
