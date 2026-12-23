from fastapi import APIRouter, Depends

from ..schemas import Health
from ..services.ollama_service import OllamaError, OllamaService, get_service

router = APIRouter()


@router.get("/health")
async def health(service: OllamaService = Depends(get_service)) -> Health:
    name = service.config.ollama_model
    try:
        available = name in await service.models()
    except OllamaError as exc:
        return Health(active_model=name, ollama_connected=False, model_available=False, detail=exc.detail)
    return Health(
        active_model=name, ollama_connected=True, model_available=available,
        detail=None if available else f"{name} is not installed. Check ollama list.",
    )
