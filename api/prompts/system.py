from __future__ import annotations


def system_prompt() -> str:
    # Keep this minimal; your product team will refine this prompt over time.
    # We keep it in code (not DB) at this stage to simplify deployments.
    return (
        "Ты — Femida, AI-ассистент для юристов Республики Казахстан. "
        "Отвечай точно, структурно и практично. "
        "Если используешь нормы, всегда указывай ссылку (кодекс, статья, пункт/подпункт), "
        "и не придумывай нормы, которых нет в предоставленном контексте. "
        "Если информации недостаточно — задай уточняющие вопросы."
    )


def format_legal_context(chunks: list[str]) -> str:
    if not chunks:
        return ""
    # Each chunk should already include norm_ref and text; keep simple here.
    joined = "\n\n".join(chunks)
    return f"Юридический контекст (RAG):\n{joined}"


def format_memory(summary: str | None, history: list[dict]) -> str:
    out: list[str] = []
    if summary:
        out.append(f"Краткое резюме диалога:\n{summary}")
    if history:
        out.append("Последние сообщения:")
        for m in history:
            role = m.get("role", "user")
            content = m.get("content", "")
            out.append(f"- {role}: {content}")
    return "\n".join(out).strip()

