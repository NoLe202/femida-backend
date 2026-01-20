from __future__ import annotations

import re
from typing import Iterable

from femida_preprocess.docx_reader import DocxParagraph


_NBSP = "\u00A0"
_WS_RE = re.compile(r"[ \t]+")


def normalize_paragraph_text(text: str) -> str:
    """
    Normalize paragraph text without changing legal meaning:
    - unify whitespace
    - strip outer whitespace
    - normalize common dash variants around article numbers like 21-1
    """
    t = text.replace(_NBSP, " ")
    t = _WS_RE.sub(" ", t).strip()
    # normalize dash variants between digits: 21–1 / 21 — 1 -> 21-1
    t = re.sub(r"(\d)\s*[–—]\s*(\d)", r"\1-\2", t)
    return t


def filter_service_paragraphs(
    paragraphs: list[DocxParagraph], drop_patterns: Iterable[str]
) -> list[DocxParagraph]:
    regs = [re.compile(pat, flags=re.IGNORECASE) for pat in drop_patterns]
    out: list[DocxParagraph] = []
    for p in paragraphs:
        if not p.text.strip():
            continue
        if any(r.search(p.text) for r in regs):
            continue
        out.append(p)
    return out

