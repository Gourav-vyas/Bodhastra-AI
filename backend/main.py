from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import Settings
from .routes import chat, health, models
from .services.embeddings import OllamaEmbedder
from .services.ollama_service import OllamaError, OllamaService


def create_app(settings: Settings | None = None, transport=None) -> FastAPI:
    config = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with httpx.AsyncClient(
            base_url=str(config.ollama_url),
            timeout=httpx.Timeout(config.request_timeout, connect=config.connect_timeout),
            trust_env=False,
            transport=transport,
        ) as client:
            app.state.ollama = OllamaService(client, config)
            app.state.embedder = OllamaEmbedder(app.state.ollama)
            yield

    app = FastAPI(title="Bodhastra AI", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @app.exception_handler(OllamaError)
    async def ollama_error(request: Request, exc: OllamaError):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status)

    for module in (health, models, chat):
        app.include_router(module.router, prefix="/api")
    return app


app = create_app()
