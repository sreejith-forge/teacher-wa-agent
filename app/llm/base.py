from dataclasses import dataclass
from typing import Protocol

@dataclass
class ChatMessage:
    role: str  # "system" | "user" | "assistant"
    content: str

@dataclass
class ChatResult:
    text: str
    model: str
    provider: str

class LLMProvider(Protocol):
    async def complete(
        self,
        messages: list[ChatMessage],
        *,
        model: str | None = None,
        temperature: float = 0.0,
        json_mode: bool = False,
        timeout_seconds: float = 10.0,
    ) -> ChatResult: ...