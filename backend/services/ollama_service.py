import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import aclosing, asynccontextmanager
from time import perf_counter

import httpx
from fastapi import Request

from ..config import Settings
from ..schemas import ChatRequest, Metrics
from .answers import ANSWER_FORMAT, AnswerStream
from .routing import Model, registry, select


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


class ModelLoadError(OllamaError):
    """Retryable only before any generation frames have been received."""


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


def build_payload(chat: ChatRequest, config: Settings, model: Model | None = None) -> dict:
    model = model or registry(config.ollama_model)[0]
    think = model.thinking == "always" or (model.thinking == "optional" and chat.think)
    structured = model.thinking == "optional" and not think
    output_limit = config.deep_num_predict if think else config.num_predict
    system = SYSTEM_PROMPT
    if model.role != "general":
        system = (
            f"You are Bodhastra AI's local {model.role} assistant running {model.name}. "
            "Answer accurately in the requested language, matching English, Hindi or Hinglish. "
            "Use Markdown and labelled code fences where useful. You cannot run code or browse."
        )
    if "hinglish" in chat.messages[-1].content.casefold():
        system += (
            " For a Hinglish response, write in Roman script only. Mix everyday Hindi "
            "words with English technical terms in each sentence. Respond naturally and directly."
        )
    if structured:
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
        "model": model.name,
        "messages": [{"role": "system", "content": system}, *reversed(history)],
        "stream": True,
        "keep_alive": config.keep_alive,
        "options": {
            "num_ctx": config.num_ctx, "num_predict": output_limit,
            "temperature": config.deep_temperature if think else config.temperature,
            "top_p": config.top_p,
            "top_k": config.top_k, "repeat_penalty": config.repeat_penalty,
        },
    }
    if model.thinking != "off":
        payload["think"] = think
    if structured:
        # The installed thinking-tuned weights sometimes emit a raw monologue
        # with think=false. Constrain generation before streaming any content.
        payload["format"] = ANSWER_FORMAT
    return payload


class OllamaService:
    def __init__(self, client: httpx.AsyncClient, config: Settings):
        self.client = client
        self.config = config
        self.inference = asyncio.Lock()
        self.last_model = None

    async def models(self) -> list[str]:
        async with translate_errors(self.config.connect_timeout):
            response = await self.client.get("/api/tags")
            response.raise_for_status()
            names = []
            for item in response.json()["models"]:
                name = item["name"]
                if not item.get("remote_host") and not name.endswith((":cloud", "-cloud")):
                    names.append(name if ":" in name else name + ":latest")
            return names

    async def events(self, chat: ChatRequest) -> AsyncIterator[dict]:
        start = perf_counter()
        default = self.config.ollama_model
        try:
            target = select(chat, default)
        except ValueError as exc:
            raise OllamaError("Choose Auto or a registered chat model.", 422) from exc
        if self.inference.locked() and chat.progress:
            yield {"type": "queued"}
        async with self.inference:
            installed = await self.models()
            candidates = [target]
            if chat.model == "auto" and target.role != "general":
                candidates.append(registry(default)[0])
            for model in candidates:
                if model.name not in installed:
                    continue
                payload = build_payload(chat, self.config, model)
                route = {
                    "model": model.name,
                    "fallback_from": target.name if model != target else None,
                    "think": payload.get("think", False),
                }
                if chat.progress:
                    yield {"type": "route", **route,
                           "switching": self.last_model not in (None, model.name)}
                # A tag can disappear or a large model can fail to load after
                # discovery. Never mix a second model into a partial answer.
                try:
                    async with aclosing(self._generate(chat, payload, start)) as events:
                        async for event in events:
                            if event["type"] == "done":
                                event.update(route)
                            yield event
                    return
                except ModelLoadError:
                    if model == candidates[-1] or default not in installed:
                        raise
            raise OllamaError(f"{candidates[-1].name} is unavailable. Check installed models or choose another model.", 503)

    async def _generate(self, chat: ChatRequest, payload: dict, start: float) -> AsyncIterator[dict]:
        first_text_ms = None
        output = AnswerStream(structured="format" in payload, implicit=payload.get("think", False))
        async with translate_errors(self.config.request_timeout):
            async with self.client.stream("POST", "/api/chat", json=payload) as response:
                if response.status_code == 404:
                    raise ModelLoadError(f"Model {payload['model']} is unavailable. Check ollama list.", 503)
                if response.is_server_error:
                    raise ModelLoadError("Ollama failed to load or run the model. Check available memory or reduce NUM_CTX.")
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    frame = json.loads(line)
                    if "error" in frame:
                        raise OllamaError("Ollama could not complete generation. Check the model and available memory.")
                    if not isinstance(frame.get("done", False), bool):
                        raise ValueError("Invalid stream status")
                    if frame.get("model", payload["model"]) != payload["model"]:
                        raise OllamaError("Ollama returned an unexpected model. Check the installed tags.")
                    self.last_model = payload["model"]
                    done = frame.get("done", False)
                    message = frame.get("message", {})
                    # Only explicitly opted-in clients receive separate thinking events.
                    # The token limit may cut a JSON string or tag mid-token.
                    # Keep decoded text and withhold unfinished fragments.
                    limited = done and frame.get("done_reason") == "length"
                    previous = len(output.reasoning)
                    thinking = message.get("thinking", "")
                    if not isinstance(thinking, str):
                        raise ValueError("Invalid thinking field")
                    delta = output.feed(
                        message.get("content", ""), done and not limited, thinking=bool(thinking)
                    )
                    if chat.include_thinking:
                        reasoning = thinking + output.reasoning[previous:]
                        if reasoning:
                            yield {"type": "thinking", "content": reasoning}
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
