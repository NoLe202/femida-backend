from __future__ import annotations

from api.retrieval.base import LegalRetriever, RetrievedChunk


class StubLegalRetriever(LegalRetriever):
    """
    Stub retrieval: returns empty context.

    This preserves architecture and call sites; swapping to pgvector retrieval won't change API contracts.
    """

    async def retrieve(self, query: str, conversation_id: str) -> list[RetrievedChunk]:
        _ = query
        _ = conversation_id
        return []

