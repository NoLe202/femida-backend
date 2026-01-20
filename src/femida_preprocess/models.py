from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ClausePathItem(BaseModel):
    type: Literal["p", "pp", "lit"]  # пункт / подпункт / буквенный элемент
    num: str


class SourceMeta(BaseModel):
    file_name: str
    file_sha256: str
    paragraph_span: tuple[int, int] | None = None  # [start_idx, end_idx] after filtering


class SplitMeta(BaseModel):
    group_id: str
    part_index: int = 0
    part_count: int = 1
    prev_chunk_id: str | None = None
    next_chunk_id: str | None = None
    overlap_sentences: int = 0


class StatsMeta(BaseModel):
    char_len: int
    approx_tokens: int


class HierarchyMeta(BaseModel):
    part: str | None = None
    section: str | None = None
    chapter: str | None = None
    paragraph: str | None = None

    article_num: str
    article_title: str | None = None
    clause_path: list[ClausePathItem] = Field(default_factory=list)


class ChunkRecord(BaseModel):
    chunk_id: str
    codebook_id: str
    codebook_title: str
    source: SourceMeta
    hierarchy: HierarchyMeta
    norm_ref: str
    text: str
    split: SplitMeta
    stats: StatsMeta
    extra: dict[str, Any] = Field(default_factory=dict)

