from __future__ import annotations

import hashlib
from pathlib import Path

from docx import Document
from pydantic import BaseModel, Field


class DocxParagraph(BaseModel):
    idx: int
    text: str
    style_name: str | None = None
    is_bold: bool = False
    is_all_caps: bool = False
    left_indent_pt: float | None = None
    first_line_indent_pt: float | None = None
    meta: dict = Field(default_factory=dict)


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_docx_paragraphs(path: Path) -> list[DocxParagraph]:
    doc = Document(str(path))
    out: list[DocxParagraph] = []
    for i, p in enumerate(doc.paragraphs):
        text = p.text or ""
        style = getattr(p.style, "name", None) if getattr(p, "style", None) is not None else None

        runs = list(getattr(p, "runs", []) or [])
        is_bold = any(bool(getattr(r, "bold", False)) for r in runs if (r.text or "").strip())
        letters = "".join(ch for ch in text if ch.isalpha())
        is_all_caps = bool(letters) and letters.upper() == letters

        fmt = getattr(p, "paragraph_format", None)
        left_indent_pt = None
        first_line_indent_pt = None
        if fmt is not None:
            if fmt.left_indent is not None:
                left_indent_pt = float(fmt.left_indent.pt)
            if fmt.first_line_indent is not None:
                first_line_indent_pt = float(fmt.first_line_indent.pt)

        out.append(
            DocxParagraph(
                idx=i,
                text=text,
                style_name=style,
                is_bold=is_bold,
                is_all_caps=is_all_caps,
                left_indent_pt=left_indent_pt,
                first_line_indent_pt=first_line_indent_pt,
            )
        )
    return out

