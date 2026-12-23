from pathlib import Path

from pydantic import Field, HttpUrl, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .services.routing import CODER, EMBEDDER, REASONER


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).with_name(".env"), extra="ignore")

    ollama_url: HttpUrl = HttpUrl("http://localhost:11434")
    ollama_model: str = Field("bodhastra:4b", min_length=1)
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    connect_timeout: float = Field(5, gt=0)
    request_timeout: float = Field(180, gt=0)
    keep_alive: str = "10m"
    num_ctx: int = Field(4096, ge=2048)
    max_messages: int = Field(32, ge=1)
    num_predict: int = Field(1536, ge=1)
    deep_num_predict: int = Field(2048, ge=1)
    temperature: float = Field(0.4, ge=0, le=2)
    deep_temperature: float = Field(0.6, ge=0, le=2)
    top_k: int = Field(20, ge=1)
    top_p: float = Field(0.95, gt=0, le=1)
    repeat_penalty: float = Field(1.05, gt=0)

    @model_validator(mode="after")
    def check_local_config(self):
        if self.ollama_url.host not in {"localhost", "127.0.0.1", "[::1]"}:
            raise ValueError("OLLAMA_URL must point to the local Ollama server")
        if self.ollama_model.endswith((":cloud", "-cloud")):
            raise ValueError("Select an installed local model")
        if ":" not in self.ollama_model:
            self.ollama_model += ":latest"
        if self.ollama_model in {CODER.name, REASONER.name, EMBEDDER.name}:
            raise ValueError("OLLAMA_MODEL must be a general chat model")
        if max(self.num_predict, self.deep_num_predict) + 1024 >= self.num_ctx:
            raise ValueError("Increase NUM_CTX or reduce the output token limits")
        return self
