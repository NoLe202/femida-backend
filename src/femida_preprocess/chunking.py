from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

from razdel import sentenize


@dataclass(frozen=True)
class ChunkSettings:
    max_chars: int = 3500
    max_approx_tokens: int = 700
    sentence_overlap: int = 1


_UUID_NAMESPACE = uuid.UUID("d3d2dc8f-3e50-45d1-a44f-2b8b1fca7b7f")


def stable_id(value: str) -> str:
    return str(uuid.uuid5(_UUID_NAMESPACE, value))


_WORD_RE = re.compile(r"\w+", flags=re.UNICODE)


def approx_tokens(text: str) -> int:
    # Very rough: ~0.75 tokens per word for ru; fall back to chars.
    words = len(_WORD_RE.findall(text))
    if words:
        return max(1, int(words * 0.75))
    return max(1, int(len(text) / 4))


def split_text(text: str, settings: ChunkSettings) -> list[str]:
    t = text.strip()
    if not t:
        return [""]

    if len(t) <= settings.max_chars and approx_tokens(t) <= settings.max_approx_tokens:
        return [t]

    sents = [s.text.strip() for s in sentenize(t) if s.text.strip()]
    if not sents:
        return _fallback_split(t, settings.max_chars)

    parts: list[str] = []
    buf: list[str] = []

    def flush() -> None:
        nonlocal buf
        if not buf:
            return
        parts.append(" ".join(buf).strip())
        buf = []

    for s in sents:
        if not buf:
            buf = [s]
            continue

        candidate = " ".join(buf + [s]).strip()
        if len(candidate) <= settings.max_chars and approx_tokens(candidate) <= settings.max_approx_tokens:
            buf.append(s)
            continue

        flush()
        if len(s) > settings.max_chars:
            parts.extend(_fallback_split(s, settings.max_chars))
        else:
            buf = [s]

    flush()

    # Apply sentence overlap
    if settings.sentence_overlap > 0 and len(parts) > 1:
        overlapped: list[str] = []
        prev_sents_cache: list[list[str]] = []
        for part in parts:
            prev_sents_cache.append([s.text.strip() for s in sentenize(part) if s.text.strip()])

        for i, part in enumerate(parts):
            if i == 0:
                overlapped.append(part)
                continue
            prev = prev_sents_cache[i - 1]
            take = prev[-settings.sentence_overlap :] if prev else []
            if take:
                overlapped.append((" ".join(take) + " " + part).strip())
            else:
                overlapped.append(part)
        parts = overlapped

    # Ensure no empty parts
    parts = [p for p in parts if p.strip()]
    return parts or [t]


def _fallback_split(text: str, max_chars: int) -> list[str]:
    # Split by whitespace boundaries; worst-case split hard.
    t = text.strip()
    if len(t) <= max_chars:
        return [t]
    out: list[str] = []
    cur = t
    while len(cur) > max_chars:
        cut = cur.rfind(" ", 0, max_chars + 1)
        if cut <= 0:
            cut = max_chars
        out.append(cur[:cut].strip())
        cur = cur[cut:].strip()
    if cur:
        out.append(cur)
    return out


