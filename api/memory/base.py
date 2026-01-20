from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ChatMessage:
    role: str  # "user" | "assistant" | "system"
    content: str


class MemoryStore(Protocol):
    """
    Interface for chat memory storage.

    IMPORTANT: This interface is designed to match the future Postgres-backed implementation.
    Switching from in-memory → Postgres must not require endpoint or business-logic changes.
    """

    async def get_summary(self, conversation_id: str) -> str | None: ...

    async def get_recent_messages(self, conversation_id: str, limit: int) -> list[ChatMessage]: ...

    async def get_message_count(self, conversation_id: str) -> int: ...

    async def get_all_messages(self, conversation_id: str) -> list[ChatMessage]: ...

    async def append_message(self, conversation_id: str, message: ChatMessage) -> None: ...

    async def set_summary(self, conversation_id: str, summary: str) -> None: ...

