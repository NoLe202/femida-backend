from __future__ import annotations

import asyncio
import logging
import time
import warnings
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware

from api.deps import get_memory_store, get_retriever, get_settings
from api.llm.openai_gateway import stream_response_text
from api.llm.summarizer import generate_summary
from api.memory.base import ChatMessage, MemoryStore
from api.prompts.builder import build_input_messages
from api.retrieval.base import LegalRetriever
from api.schemas import ChatStreamRequest, ChatMessagesResponse, ChatMessageResponse, HealthzResponse
from api.settings import Settings
from api.streaming.sse import KeepAlive, sse_event

# Suppress Pydantic serialization warnings from OpenAI SDK
warnings.filterwarnings("ignore", message=".*PydanticSerializationUnexpectedValue.*")
warnings.filterwarnings("ignore", category=UserWarning, module="pydantic")

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = FastAPI(title="Femida API", version="0.1.0")

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "http://localhost:4000", "http://localhost:8080"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Force initialization of memory store on startup to test connection
@app.on_event("startup")
async def startup_event():
    logger.info("Starting up Femida API...")
    # This will trigger the connection test and log results
    get_memory_store()


@app.get("/healthz", response_model=HealthzResponse)
async def healthz() -> HealthzResponse:
    return HealthzResponse(ok=True)


@app.get("/chat/{conversation_id}/messages", response_model=ChatMessagesResponse)
async def get_chat_messages(
    conversation_id: str,
    memory: MemoryStore = Depends(get_memory_store),
) -> ChatMessagesResponse:
    """
    Retrieve all messages for a conversation.
    """
    logger.info(f"Fetching messages for conversation {conversation_id}")
    
    # Get all messages for the conversation
    messages = await memory.get_all_messages(conversation_id)
    
    # Convert ChatMessage to ChatMessageResponse
    message_responses = [
        ChatMessageResponse(role=msg.role, content=msg.content)
        for msg in messages
    ]
    
    logger.info(f"Retrieved {len(message_responses)} messages for conversation {conversation_id}")
    
    return ChatMessagesResponse(
        conversation_id=conversation_id,
        messages=message_responses
    )


@app.post("/chat/stream")
async def chat_stream(
    payload: ChatStreamRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    memory: MemoryStore = Depends(get_memory_store),
    retriever: LegalRetriever = Depends(get_retriever),
) -> StreamingResponse:
    """
    Main assistant endpoint (ChatGPT-like) with streaming via SSE.

    Contract:
    - input: conversation_id + user message
    - output: SSE stream of delta events

    DB/RAG are stubbed, but the architecture and call sites match future Postgres+pgvector integration.
    """
    if not settings.openai_api_key:
        raise HTTPException(status_code=503, detail="OPENAI_API_KEY is not configured")

    conv_id = payload.conversation_id.strip()
    user_text = payload.message.strip()

    logger.info(f"Processing chat request for conversation {conv_id}, message length: {len(user_text)}")

    # Retrieve memory (summary + last N messages) BEFORE saving the new user message
    # This avoids including the current message in history when building the prompt
    summary = await memory.get_summary(conv_id)
    history_msgs = await memory.get_recent_messages(conv_id, settings.history_last_n)

    # Persist user message AFTER retrieving history
    await memory.append_message(conv_id, ChatMessage(role="user", content=user_text))
    logger.debug(f"Saved user message. History now has {len(history_msgs) + 1} messages")

    # Retrieve legal context (stub -> [])
    retrieved = await retriever.retrieve(user_text, conv_id)

    # Build model input in one place (prompt builder)
    input_messages = build_input_messages(
        summary=summary,
        history=history_msgs,
        legal_chunks=retrieved,
        user_message=user_text,
    )

    keepalive = KeepAlive(settings.sse_keepalive_seconds)

    async def event_generator() -> Any:
        # Immediately acknowledge stream start
        yield sse_event("start", {"conversation_id": conv_id})
        last_ping = time.time()
        assistant_buf: list[str] = []

        try:
            async for delta in stream_response_text(settings=settings, input_messages=input_messages):
                if await request.is_disconnected():
                    raise asyncio.CancelledError()

                assistant_buf.append(delta)
                yield sse_event("delta", {"text": delta})

                if keepalive.should_ping(last_ping):
                    last_ping = time.time()
                    yield sse_event("ping", {"ts": int(last_ping)})

            # Persist assistant message (stub memory)
            assistant_text = "".join(assistant_buf).strip()
            if assistant_text:
                # Only save if we have content and haven't already saved it
                # Check if this exact message was already saved (avoid duplicates)
                recent = await memory.get_recent_messages(conv_id, 1)
                if not recent or recent[-1].content != assistant_text or recent[-1].role != "assistant":
                    logger.info(f"Saving assistant message for conversation {conv_id}")
                    await memory.append_message(conv_id, ChatMessage(role="assistant", content=assistant_text))
                    
                    # Check if we need to generate a summary (every 1 message for testing - change to 26 for production)
                    message_count = await memory.get_message_count(conv_id)
                    logger.debug(f"Message count for conversation {conv_id}: {message_count}")
                    
                    if message_count % 26 == 0:  # For testing: every message. Change to 26 for production
                        logger.info(f"Generating summary for conversation {conv_id} (message count: {message_count})")
                        try:
                            # Get last 20 messages for summarization (based on same session_id)
                            recent_messages = await memory.get_recent_messages(conv_id, 20)
                            existing_summary = await memory.get_summary(conv_id)
                            
                            # Generate summary using OpenAI based on last 20 messages
                            new_summary = await generate_summary(
                                settings=settings,
                                messages=recent_messages,
                                existing_summary=existing_summary,
                            )
                            
                            # Save the summary to the summary column
                            await memory.set_summary(conv_id, new_summary)
                            logger.info(f"Summary generated and saved for conversation {conv_id} based on last {len(recent_messages)} messages")
                        except Exception as e:
                            logger.error(f"Failed to generate summary for conversation {conv_id}: {e}")
                else:
                    logger.warning(f"Skipping duplicate assistant message for conversation {conv_id}")

            yield sse_event("done", {"conversation_id": conv_id})
        except asyncio.CancelledError:
            # Client disconnected; stop quietly.
            return
        except Exception as e:
            # Surface error to client in-band; still a 200 with SSE stream.
            yield sse_event("error", {"message": str(e)})

    return StreamingResponse(event_generator(), media_type="text/event-stream")