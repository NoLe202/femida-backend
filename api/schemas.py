from __future__ import annotations

from pydantic import BaseModel, Field


class ChatStreamRequest(BaseModel):
    conversation_id: str = Field(..., description="Conversation ID (UUID or app-generated string)")
    message: str = Field(..., min_length=1, description="User message text")


class ChatMessageResponse(BaseModel):
    role: str
    content: str


class ChatMessagesResponse(BaseModel):
    conversation_id: str
    messages: list[ChatMessageResponse]


class HealthzResponse(BaseModel):
    ok: bool = True

