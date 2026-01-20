from __future__ import annotations

from api.openai_client import get_async_openai
from api.settings import Settings
from api.memory.base import ChatMessage


async def generate_summary(
    *,
    settings: Settings,
    messages: list[ChatMessage],
    existing_summary: str | None = None,
) -> str:
    """
    Generate a summary of the conversation messages using OpenAI.
    
    Args:
        settings: Application settings with OpenAI API key
        messages: List of ChatMessage objects to summarize
        existing_summary: Optional existing summary to build upon
        
    Returns:
        Generated summary string
    """
    client = get_async_openai(settings)
    
    # Build summary prompt
    system_prompt = """Ты - помощник, который создает краткое резюме разговора.
Создай краткое резюме основных тем и информации из этого диалога.
Резюме должно быть на русском языке, структурированным и информативным.
Если предоставлено существующее резюме, обнови его с учетом новых сообщений."""

    # Format messages for OpenAI
    conversation_text = []
    for msg in messages:
        role_text = "Пользователь" if msg.role == "user" else "Ассистент"
        conversation_text.append(f"{role_text}: {msg.content}")
    
    conversation_content = "\n\n".join(conversation_text)
    
    # Build prompt with existing summary if available
    if existing_summary:
        user_prompt = f"""Существующее резюме:
{existing_summary}

Новые сообщения диалога:
{conversation_content}

Обнови резюме, включив новую информацию из этих сообщений."""
    else:
        user_prompt = f"""Диалог:
{conversation_content}

Создай краткое резюме этого разговора."""

    # Call OpenAI to generate summary
    response = await client.chat.completions.create(
        model=settings.openai_model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.3,  # Lower temperature for more consistent summaries
        max_completion_tokens=500,   # Limit summary length (use max_completion_tokens for newer models)
    )
    
    summary = response.choices[0].message.content or ""
    return summary.strip()
