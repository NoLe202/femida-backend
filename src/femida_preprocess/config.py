from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class CodebookConfig:
    codebook_id: str
    title: str
    match: str  # regex against filename (or relative path)
    language: str = "ru"
    drop_paragraph_patterns: tuple[str, ...] = ()

    def matches_path(self, path: Path) -> bool:
        target = str(path).replace("\\", "/")
        return re.search(self.match, target, flags=re.IGNORECASE) is not None


@dataclass(frozen=True)
class AppConfig:
    codebooks: tuple[CodebookConfig, ...]
    default_drop_paragraph_patterns: tuple[str, ...]

    max_chars: int = 3500
    max_approx_tokens: int = 700
    sentence_overlap: int = 1


def load_config(path: Path) -> AppConfig:
    raw: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))

    default_drop = tuple(raw.get("default_drop_paragraph_patterns", []) or [])
    codebooks_raw = raw.get("codebooks", []) or []
    codebooks: list[CodebookConfig] = []

    for c in codebooks_raw:
        codebooks.append(
            CodebookConfig(
                codebook_id=str(c["codebook_id"]),
                title=str(c["title"]),
                match=str(c["match"]),
                language=str(c.get("language", "ru")),
                drop_paragraph_patterns=tuple(c.get("drop_paragraph_patterns", []) or []),
            )
        )

    settings = raw.get("settings", {}) or {}
    return AppConfig(
        codebooks=tuple(codebooks),
        default_drop_paragraph_patterns=default_drop,
        max_chars=int(settings.get("max_chars", 3500)),
        max_approx_tokens=int(settings.get("max_approx_tokens", 700)),
        sentence_overlap=int(settings.get("sentence_overlap", 1)),
    )


def select_codebook(cfg: AppConfig, docx_path: Path) -> CodebookConfig:
    for cb in cfg.codebooks:
        if cb.matches_path(docx_path):
            return cb
    raise ValueError(
        f"Cannot determine codebook for file {docx_path}. "
        f"Add a matching entry to configs/codebooks.yml"
    )

