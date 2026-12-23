import asyncio
import json
from contextlib import aclosing

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from ..schemas import ChatRequest, ChatResponse, Message
from ..services.ollama_service import OllamaError, OllamaService, get_service

router = APIRouter()


async def collect(chat: ChatRequest, service: OllamaService) -> ChatResponse:
    parts = []
    thinking = []
    async with aclosing(service.events(chat)) as events:
        async for event in events:
            if event["type"] == "done":
                return ChatResponse(
                    model=event["model"], fallback_from=event["fallback_from"],
                    thinking="".join(thinking) or None,
                    message=Message(role="assistant", content="".join(parts)),
                    metrics=event["metrics"],
                )
            if event["type"] == "delta":
                parts.append(event["content"])
            elif event["type"] == "thinking":
                thinking.append(event["content"])
    raise OllamaError("Generation ended without an answer.")


@router.post("/chat")
async def chat(body: ChatRequest, request: Request, service: OllamaService = Depends(get_service)) -> ChatResponse:
    # A regular response, unlike StreamingResponse, needs its own disconnect watcher.
    task = asyncio.create_task(collect(body, service))
    try:
        while not task.done():
            await asyncio.wait([task], timeout=0.2)
            if await request.is_disconnected():
                raise OllamaError("Client disconnected.", 499)
        return task.result()
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


@router.post("/chat/stream", response_class=StreamingResponse)
async def stream(body: ChatRequest, service: OllamaService = Depends(get_service)):
    """Stream newline-delimited JSON. A client disconnect closes the upstream request."""
    async def lines():
        try:
            async with aclosing(service.events(body)) as events:
                async for event in events:
                    yield json.dumps(event, ensure_ascii=False) + "\n"
        except OllamaError as exc:
            yield json.dumps({"type": "error", "detail": exc.detail, "status": exc.status}) + "\n"

    return StreamingResponse(
        lines(), media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
