from __future__ import annotations

from typing import Any

from api.memory.base import ChatMessage
from api.prompts.system import format_legal_context, format_memory, system_prompt
from api.retrieval.base import RetrievedChunk


def build_input_messages(
    *,
    summary: str | None,
    history: list[ChatMessage],
    legal_chunks: list[RetrievedChunk],
    user_message: str,
) -> list[dict[str, Any]]:
    """
    Single place to construct model input.

    This function is intentionally pure and side-effect free.
    It should remain stable when swapping stub memory/retrieval for Postgres+pgvector implementations.
    """
    history_payload = [{"role": m.role, "content": m.content} for m in history]
    legal_blocks = [c.to_context_block() for c in legal_chunks]

    sys = system_prompt()
    mem_block = format_memory(summary, history_payload)
    rag_block = format_legal_context(legal_blocks)
    system_content = "\n\n".join([x for x in (sys, mem_block, rag_block) if x]).strip()

    input_messages: list[dict[str, Any]] = [{"role": "system", "content": system_content}]
    input_messages.append({"role": "user", "content": user_message})
    return input_messages

