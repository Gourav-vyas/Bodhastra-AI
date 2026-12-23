"""Run separately from chat tests against an idle local Ollama."""
import asyncio

from backend.main import create_app
from backend.services.routing import EMBEDDER


async def run():
    app = create_app()
    async with app.router.lifespan_context(app):
        if EMBEDDER.name not in await app.state.ollama.models():
            print("SKIP unavailable", EMBEDDER.name)
            return
        vectors = await app.state.embedder.embed(["search_document: A blue sky", "search_query: sky"])
        assert len(vectors) == 2 and vectors[0] != vectors[1]
        print(EMBEDDER.name, len(vectors), "vectors of dimension", len(vectors[0]))


if __name__ == "__main__":
    asyncio.run(run())
