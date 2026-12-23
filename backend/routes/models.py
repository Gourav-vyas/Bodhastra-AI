from fastapi import APIRouter, Depends

from ..schemas import ModelStatus, Models
from ..services.routing import registry
from ..services.ollama_service import OllamaService, get_service

router = APIRouter()


@router.get("/models")
async def models(service: OllamaService = Depends(get_service)) -> Models:
    names = await service.models()
    default = service.config.ollama_model
    return Models(active_model=default, models=names, registry=[
        ModelStatus(name=m.name, role=m.role, thinking=m.thinking, available=m.name in names)
        for m in registry(default)
    ])
