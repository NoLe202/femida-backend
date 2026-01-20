from __future__ import annotations

import asyncio
from collections import defaultdict, deque

from api.memory.base import ChatMessage, MemoryStore


class InMemoryMemoryStore(MemoryStore):
    """
    Stub memory store for local development.

    Behavior notes:
    - Stores per-conversation message history in RAM.
    - Stores per-conversation summary in RAM.
    - Not durable; intended only for running the server without DB.
    """

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._messages: dict[str, deque[ChatMessage]] = defaultdict(deque)
        self._summaries: dict[str, str] = {}

    async def get_summary(self, conversation_id: str) -> str | None:
        async with self._lock:
            return self._summaries.get(conversation_id)

    async def get_recent_messages(self, conversation_id: str, limit: int) -> list[ChatMessage]:
        async with self._lock:
            msgs = list(self._messages.get(conversation_id, deque()))
        return msgs[-limit:] if limit > 0 else []

    async def get_message_count(self, conversation_id: str) -> int:
        """Get total number of messages for a conversation."""
        async with self._lock:
            return len(self._messages.get(conversation_id, deque()))

    async def get_all_messages(self, conversation_id: str) -> list[ChatMessage]:
        """Get all messages for a conversation (for summarization)."""
        async with self._lock:
            return list(self._messages.get(conversation_id, deque()))

    async def append_message(self, conversation_id: str, message: ChatMessage) -> None:
        async with self._lock:
            self._messages[conversation_id].append(message)

    async def set_summary(self, conversation_id: str, summary: str) -> None:
        async with self._lock:
            self._summaries[conversation_id] = summary

