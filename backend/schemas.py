from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=65536)

    @field_validator("content")
    @classmethod
    def nonempty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("A message cannot be blank")
        return value


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    messages: list[Message] = Field(min_length=1, max_length=256)
    think: bool = Field(default=False, strict=True)
    model: str = Field(default="auto", min_length=1, max_length=128)
    previous_model: str | None = Field(default=None, max_length=128)
    include_thinking: bool = Field(default=False, strict=True)
    progress: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def check_last_message(self):
        if self.messages[-1].role != "user":
            raise ValueError("The final message must be from the user")
        return self


class Metrics(BaseModel):
    elapsed_ms: float
    first_text_ms: float
    generation_ms: float
    output_tokens: int
    dropped_messages: int
    finish_reason: str


class ChatResponse(BaseModel):
    model: str
    fallback_from: str | None = None
    thinking: str | None = None
    message: Message
    metrics: Metrics


class Health(BaseModel):
    backend: Literal["ok"] = "ok"
    ollama_connected: bool
    active_model: str
    model_available: bool
    detail: str | None = None


class ModelStatus(BaseModel):
    name: str
    role: str
    thinking: str
    available: bool


class Models(BaseModel):
    active_model: str
    models: list[str]
    registry: list[ModelStatus]
