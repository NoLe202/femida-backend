from __future__ import annotations

from openai import AsyncOpenAI

from api.settings import Settings


def get_async_openai(settings: Settings) -> AsyncOpenAI:
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not set")
    return AsyncOpenAI(api_key=settings.openai_api_key)

