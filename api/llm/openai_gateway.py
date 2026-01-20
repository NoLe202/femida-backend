from __future__ import annotations

import warnings
from collections.abc import AsyncIterator
from typing import Any

from api.openai_client import get_async_openai
from api.settings import Settings


def _extract_delta(event: Any) -> str | None:
    """
    Best-effort extraction of text delta from OpenAI Responses API stream events.

    We keep this permissive because SDK event shapes can evolve; the key requirement is to proxy text deltas.
    Returns None if no delta found, or the delta string (only once per event).
    """
    # Strategy: Try the most specific/extracted formats first, then fall back
    # This ensures we only return one delta per event
    
    # 1. Try direct attribute access (most common case)
    et = getattr(event, "type", None)
    if et in ("response.output_text.delta", "response.refusal.delta"):
        d = getattr(event, "delta", None)
        if isinstance(d, str) and d:
            return d
    
    # 2. Try nested output_text attribute
    if hasattr(event, "output_text"):
        output_text = getattr(event, "output_text", None)
        if output_text:
            delta = getattr(output_text, "delta", None)
            if isinstance(delta, str) and delta:
                return delta
    
    # 3. Fallback: try dict access (if event is dict-like)
    if isinstance(event, dict):
        et = event.get("type")
        if et in ("response.output_text.delta", "response.refusal.delta"):
            d = event.get("delta")
            if isinstance(d, str) and d:
                return d
        
        # Try nested dict structure
        if "output_text" in event and isinstance(event["output_text"], dict):
            delta = event["output_text"].get("delta")
            if isinstance(delta, str) and delta:
                return delta
    
    # 4. Final fallback: try model_dump() with suppressed warnings
    # Only if all above methods failed
    dump = getattr(event, "model_dump", None)
    if callable(dump):
        try:
            # Suppress Pydantic serialization warnings
            with warnings.catch_warnings():
                warnings.filterwarnings("ignore", message=".*PydanticSerializationUnexpectedValue.*")
                warnings.filterwarnings("ignore", category=UserWarning, module="pydantic")
                
                # Try to get the raw dict representation
                try:
                    obj = dump(mode='python')
                except (TypeError, ValueError):
                    obj = dump()
                
                if isinstance(obj, dict):
                    # Try type-based extraction
                    et = obj.get("type")
                    if et in ("response.output_text.delta", "response.refusal.delta"):
                        d = obj.get("delta")
                        if isinstance(d, str) and d:
                            return d
                    
                    # Try nested structure
                    if "output_text" in obj and isinstance(obj["output_text"], dict):
                        delta = obj["output_text"].get("delta")
                        if isinstance(delta, str) and delta:
                            return delta
        except Exception:
            # Silently ignore any extraction errors
            pass

    return None


async def stream_response_text(
    *,
    settings: Settings,
    input_messages: list[dict[str, Any]],
) -> AsyncIterator[str]:
    """
    Stream assistant response text via OpenAI Responses API.
    Yields plain text deltas (already extracted).
    """
    client = get_async_openai(settings)

    # OpenAI Responses API: stream events and proxy deltas.
    async with client.responses.stream(
        model=settings.openai_model,
        input=input_messages,
    ) as stream:
        async for event in stream:
            delta = _extract_delta(event)
            if delta:
                yield delta

