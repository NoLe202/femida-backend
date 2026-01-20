from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class RetrievedChunk:
    """
    A single legal chunk, prepared for inclusion into model context.
    """

    norm_ref: str
    text: str

    def to_context_block(self) -> str:
        return f"[{self.norm_ref}]\n{self.text}"


class LegalRetriever(Protocol):
    """
    Interface for Small-to-Big legal retrieval.

    Future Postgres+pgvector implementation will:
    - vector search (topK)
    - expansion by group_id (small-to-big)
    - assembly and ordering
    """

    async def retrieve(self, query: str, conversation_id: str) -> list[RetrievedChunk]: ...

