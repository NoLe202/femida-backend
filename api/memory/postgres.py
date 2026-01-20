from __future__ import annotations

import asyncio
import uuid
from typing import Callable, TypeVar

import psycopg2
from psycopg2.extras import DictCursor

from api.memory.base import ChatMessage, MemoryStore

T = TypeVar("T")


class PostgresMemoryStore(MemoryStore):
    """
    Postgres-backed implementation of MemoryStore using psycopg2 (sync).

    We keep the public API async to match FastAPI handlers, but run blocking DB calls in a thread
    via asyncio.to_thread().
    """

    def __init__(self, db_dsn: str) -> None:
        self._db_dsn = db_dsn

    async def get_summary(self, conversation_id: str) -> str | None:
        return await asyncio.to_thread(self._get_summary_sync, conversation_id)

    async def get_recent_messages(self, conversation_id: str, limit: int) -> list[ChatMessage]:
        return await asyncio.to_thread(self._get_recent_messages_sync, conversation_id, limit)

    async def get_message_count(self, conversation_id: str) -> int:
        """Get total number of messages for a conversation."""
        return await asyncio.to_thread(self._get_message_count_sync, conversation_id)

    async def get_all_messages(self, conversation_id: str) -> list[ChatMessage]:
        """Get all messages for a conversation (for summarization)."""
        return await asyncio.to_thread(self._get_all_messages_sync, conversation_id)

    async def append_message(self, conversation_id: str, message: ChatMessage) -> None:
        await asyncio.to_thread(self._append_message_sync, conversation_id, message)

    async def set_summary(self, conversation_id: str, summary: str) -> None:
        await asyncio.to_thread(self._set_summary_sync, conversation_id, summary)

    def _connect(self):
        # Connection is short-lived per operation. This is simplest and avoids thread-safety pitfalls.
        return psycopg2.connect(self._db_dsn, cursor_factory=DictCursor)

    def _append_message_sync(self, conversation_id: str, message: ChatMessage) -> None:
        msg_id = uuid.uuid4()
        with self._connect() as conn:
            with conn.cursor() as cur:
                # Ensure chat_session exists to satisfy FK(chat_message.session_id -> chat_session.id)
                cur.execute(
                    """
                    INSERT INTO chat_session (id)
                    VALUES (%s)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (conversation_id,),
                )
                cur.execute(
                    """
                    INSERT INTO chat_message (id, session_id, role, content, created_at)
                    VALUES (%s, %s, %s, %s, NOW())
                    """,
                    (str(msg_id), conversation_id, message.role, message.content),
                )

    def _get_recent_messages_sync(self, conversation_id: str, limit: int) -> list[ChatMessage]:
        if limit <= 0:
            return []
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT role, content
                    FROM chat_message
                    WHERE session_id = %s
                    ORDER BY created_at DESC
                    LIMIT %s
                    """,
                    (conversation_id, limit),
                )
                rows = cur.fetchall() or []

        # rows are newest-first; return chronological order
        rows.reverse()
        return [ChatMessage(role=str(r["role"]), content=str(r["content"])) for r in rows]

    def _get_summary_sync(self, conversation_id: str) -> str | None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT summary
                    FROM chat_summary
                    WHERE session_id = %s
                    """,
                    (conversation_id,),
                )
                row = cur.fetchone()
                if not row:
                    return None
                return str(row["summary"])

    def _set_summary_sync(self, conversation_id: str, summary: str) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO chat_summary (session_id, summary, updated_at)
                    VALUES (%s, %s, NOW())
                    ON CONFLICT (session_id) DO UPDATE
                    SET summary = EXCLUDED.summary,
                        updated_at = EXCLUDED.updated_at
                    """,
                    (conversation_id, summary),
                )

    def _get_message_count_sync(self, conversation_id: str) -> int:
        """Get total count of messages for a conversation."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT COUNT(*)
                    FROM chat_message
                    WHERE session_id = %s
                    """,
                    (conversation_id,),
                )
                row = cur.fetchone()
                return int(row[0]) if row else 0

    def _get_all_messages_sync(self, conversation_id: str) -> list[ChatMessage]:
        """Get all messages for a conversation in chronological order."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT role, content
                    FROM chat_message
                    WHERE session_id = %s
                    ORDER BY created_at ASC
                    """,
                    (conversation_id,),
                )
                rows = cur.fetchall() or []
                return [ChatMessage(role=str(r["role"]), content=str(r["content"])) for r in rows]

