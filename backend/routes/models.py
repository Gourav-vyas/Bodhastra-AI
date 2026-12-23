from fastapi import APIRouter, Depends

from ..schemas import Models
from ..services.ollama_service import OllamaService, get_service

router = APIRouter()


@router.get("/models")
async def models(service: OllamaService = Depends(get_service)) -> Models:
    return Models(active_model=service.config.ollama_model, models=await service.models())
