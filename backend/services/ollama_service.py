import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from time import perf_counter

import httpx
from fastapi import Request

from ..config import Settings
from ..schemas import ChatRequest, Metrics
from .answers import ANSWER_FORMAT, AnswerStream


SYSTEM_PROMPT = (
    "You are Bodhastra AI, a helpful multi-agent-ready assistant powered by a customized local Qwen model. "
    "Alibaba's Qwen team developed and trained Qwen. "
    "Never claim Bodhastra trained it. "
    "You can help with programming, writing, brainstorming and general knowledge. "
    "Only text chat works. "
    "You cannot browse, open files, run code or route tasks to agents. "
    "Be accurate, concise and honest about uncertainty. "
    "Respond in the language the user requests or uses. "
    "Use English for English questions. "
    "For Hindi use natural, simple Hindi in Devanagari. "
    "For Hinglish mix simple conversational Hindi in Roman letters with familiar English words, retaining English technical terms. "
    "Keep facts precise and avoid repeating the question. "
    "Use Markdown and language-labelled code fences when useful. "
    "Answer directly without private reasoning or thinking tags."
)
JSON_INSTRUCTION = ' Return one JSON object with a single "answer" string containing the final response, with no other fields.'


class OllamaError(Exception):
    def __init__(self, detail: str, status: int = 502):
        self.detail = detail
        self.status = status
        super().__init__(detail)


@asynccontextmanager
async def translate_errors(timeout: float):
    try:
        async with asyncio.timeout(timeout):
            yield
    except (httpx.TimeoutException, TimeoutError) as exc:
        raise OllamaError("Ollama timed out. Retry with a shorter prompt or turn off Deep Thinking.", 504) from exc
    except httpx.ConnectError as exc:
        raise OllamaError("Cannot connect to Ollama. Start Ollama and check OLLAMA_URL.", 503) from exc
    except httpx.HTTPError as exc:
        raise OllamaError("Ollama interrupted the connection. Check that it is running.") from exc
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise OllamaError("Ollama returned an invalid or incomplete answer. Try regenerating.") from exc


def build_payload(chat: ChatRequest, config: Settings) -> dict:
    output_limit = config.deep_num_predict if chat.think else config.num_predict
    system = SYSTEM_PROMPT
    if "hinglish" in chat.messages[-1].content.casefold():
        system += (
            " For a Hinglish response, write in Roman script only. Mix everyday Hindi "
            "words with English technical terms in each sentence. Respond naturally and directly."
        )
    if not chat.think:
        system += JSON_INSTRUCTION
    # A conservative UTF-8 byte budget bounds Qwen BPE tokens without a tokenizer
    # download. Reserve space for the system prompt, template and completion.
    budget = config.num_ctx - output_limit - 512
    history = []
    for message in reversed(chat.messages[-config.max_messages:]):
        cost = len(message.content.encode()) + 12
        if cost > budget:
            break
        budget -= cost
        history.append(message.model_dump())
    if not history:
        raise OllamaError("This message exceeds the context limit. Shorten it or increase NUM_CTX.", 413)
    while history[-1]["role"] == "assistant":
        history.pop()
    payload = {
        "model": config.ollama_model,
        "messages": [{"role": "system", "content": system}, *reversed(history)],
        "think": chat.think,
        "stream": True,
        "keep_alive": config.keep_alive,
        "options": {
            "num_ctx": config.num_ctx, "num_predict": output_limit,
            "temperature": config.deep_temperature if chat.think else config.temperature,
            "top_p": config.top_p,
            "top_k": config.top_k, "repeat_penalty": config.repeat_penalty,
        },
    }
    if not chat.think:
        # The installed thinking-tuned weights sometimes emit a raw monologue
        # with think=false. Constrain generation before streaming any content.
        payload["format"] = ANSWER_FORMAT
    return payload


class OllamaService:
    def __init__(self, client: httpx.AsyncClient, config: Settings):
        self.client = client
        self.config = config

    async def models(self) -> list[str]:
        async with translate_errors(self.config.connect_timeout):
            response = await self.client.get("/api/tags")
            response.raise_for_status()
            return [item["name"] for item in response.json()["models"] if not item.get("remote_host")]

    async def events(self, chat: ChatRequest) -> AsyncIterator[dict]:
        start = perf_counter()
        first_text_ms = None
        payload = build_payload(chat, self.config)
        output = AnswerStream(structured=not chat.think)
        async with translate_errors(self.config.request_timeout):
            async with self.client.stream("POST", "/api/chat", json=payload) as response:
                if response.status_code == 404:
                    raise OllamaError(f"Model {self.config.ollama_model} is unavailable. Check ollama list.", 503)
                if response.is_server_error:
                    raise OllamaError("Ollama failed to load or run the model. Check available memory or reduce NUM_CTX.")
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    frame = json.loads(line)
                    if "error" in frame:
                        raise OllamaError("Ollama could not complete generation. Check the model and available memory.")
                    done = frame.get("done", False)
                    message = frame.get("message", {})
                    # Never forward message.thinking, raw API frames, or upstream errors.
                    # The token limit may cut a JSON string or tag mid-token.
                    # Keep decoded text and withhold unfinished fragments.
                    limited = done and frame.get("done_reason") == "length"
                    delta = output.feed(
                        message.get("content", ""), done and not limited, thinking=bool(message.get("thinking"))
                    )
                    if delta:
                        if first_text_ms is None:
                            first_text_ms = round((perf_counter() - start) * 1000, 1)
                        yield {"type": "delta", "content": delta}
                    if done:
                        if not output.answer.strip():
                            if limited:
                                raise OllamaError("Generation reached its token limit. Ask for a shorter answer or increase the output limit.")
                            raise OllamaError("Ollama returned no final answer. Try regenerating.")
                        metrics = Metrics(
                            elapsed_ms=round((perf_counter() - start) * 1000, 1),
                            first_text_ms=first_text_ms,
                            generation_ms=round(frame.get("eval_duration", 0) / 1e6, 1),
                            output_tokens=frame.get("eval_count", 0),
                            dropped_messages=len(chat.messages) + 1 - len(payload["messages"]),
                            finish_reason=frame.get("done_reason", "stop"),
                        )
                        yield {"type": "done", "metrics": metrics.model_dump()}
                        return
                raise OllamaError("Ollama closed the stream before completing the answer.")


def get_service(request: Request) -> OllamaService:
    return request.app.state.ollama
