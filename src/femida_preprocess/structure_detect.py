from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from femida_preprocess.config import AppConfig
from femida_preprocess.chunking import ChunkSettings, approx_tokens, split_text, stable_id
from femida_preprocess.docx_reader import DocxParagraph, file_sha256
from femida_preprocess.models import (
    ChunkRecord,
    ClausePathItem,
    HierarchyMeta,
    SourceMeta,
    SplitMeta,
    StatsMeta,
)


@dataclass(frozen=True)
class ParseContext:
    codebook_id: str
    codebook_title: str
    docx_path: Path
    file_sha: str


_RE_PART = re.compile(r"^\s*Раздел\s+(.+)$", flags=re.IGNORECASE)
_RE_SECTION = re.compile(r"^\s*Подраздел\s+(.+)$", flags=re.IGNORECASE)
_RE_CHAPTER = re.compile(r"^\s*Глава\s+(.+)$", flags=re.IGNORECASE)
_RE_PARAGRAPH = re.compile(r"^\s*Параграф\s+(.+)$", flags=re.IGNORECASE)

_RE_ARTICLE = re.compile(r"^\s*Статья\s+(\d+(?:-\d+)*)\.?\s*(.*)$", flags=re.IGNORECASE)

_RE_P = re.compile(r"^\s*(\d+)\.\s*(.*)$")  # 1.
_RE_PP = re.compile(r"^\s*(\d+)\)\s*(.*)$")  # 1)
_RE_LIT = re.compile(r"^\s*([а-яё])\)\s*(.*)$", flags=re.IGNORECASE)  # а)


def _canon_text(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _norm_ref(codebook_id: str, article_num: str, clause_path: list[ClausePathItem]) -> str:
    ref = f"{codebook_id}, ст. {article_num}"
    # Map: p -> п., pp/lit -> подп.
    for item in clause_path:
        if item.type == "p":
            ref += f" п. {item.num}"
        else:
            ref += f" подп. {item.num}"
    return ref


@dataclass
class _NodeAcc:
    # Accumulates text for a single norm node within an article.
    part: str | None
    section: str | None
    chapter: str | None
    paragraph: str | None

    article_num: str
    article_title: str | None
    clause_path: list[ClausePathItem]
    parts: list[str]
    span_start: int
    span_end: int

    def add_paragraph(self, p: DocxParagraph, text: str) -> None:
        self.parts.append(text)
        self.span_end = max(self.span_end, p.idx)

    def text(self) -> str:
        return "\n".join([x for x in self.parts if x.strip()]).strip()


def _update_clause_path(
    current: list[ClausePathItem], marker_type: str, marker_num: str
) -> list[ClausePathItem]:
    if marker_type == "p":
        return [ClausePathItem(type="p", num=marker_num)]

    if marker_type == "pp":
        if current and current[0].type == "p":
            return [current[0], ClausePathItem(type="pp", num=marker_num)]
        return [ClausePathItem(type="pp", num=marker_num)]

    # lit
    if current:
        # prefer nesting under pp (if present)
        if any(x.type == "pp" for x in current):
            base = [x for x in current if x.type in ("p", "pp")]
            return base + [ClausePathItem(type="lit", num=marker_num)]
        if current[0].type == "p":
            return [current[0], ClausePathItem(type="lit", num=marker_num)]
    return [ClausePathItem(type="lit", num=marker_num)]


def build_norm_tree(
    *,
    codebook_id: str,
    codebook_title: str,
    docx_path: Path,
    paragraphs: list[DocxParagraph],
    settings: AppConfig,
) -> list[ChunkRecord]:
    """
    Parse paragraphs into a structured legal tree and return chunk records (JSONL-ready).

    Implemented in subsequent steps.
    """
    ctx = ParseContext(
        codebook_id=codebook_id,
        codebook_title=codebook_title,
        docx_path=docx_path,
        file_sha=file_sha256(docx_path),
    )

    chunk_settings = ChunkSettings(
        max_chars=settings.max_chars,
        max_approx_tokens=settings.max_approx_tokens,
        sentence_overlap=settings.sentence_overlap,
    )

    # Current high-level headings (metadata only)
    cur_part: str | None = None
    cur_section: str | None = None
    cur_chapter: str | None = None
    cur_paragraph: str | None = None

    # Current article
    cur_article_num: str | None = None
    cur_article_title: str | None = None

    # Current node within article
    cur_clause_path: list[ClausePathItem] = []
    nodes: list[_NodeAcc] = []
    cur_node: _NodeAcc | None = None

    def start_node(p: DocxParagraph, clause_path: list[ClausePathItem]) -> _NodeAcc:
        nonlocal cur_node
        acc = _NodeAcc(
            part=cur_part,
            section=cur_section,
            chapter=cur_chapter,
            paragraph=cur_paragraph,
            article_num=cur_article_num or "UNKNOWN",
            article_title=cur_article_title,
            clause_path=[ClausePathItem(type=x.type, num=x.num) for x in clause_path],
            parts=[],
            span_start=p.idx,
            span_end=p.idx,
        )
        nodes.append(acc)
        cur_node = acc
        return acc

    def ensure_node(p: DocxParagraph) -> _NodeAcc:
        nonlocal cur_node
        if cur_node is None:
            return start_node(p, cur_clause_path)
        return cur_node

    def close_article() -> None:
        nonlocal cur_article_num, cur_article_title, cur_clause_path, cur_node
        cur_article_num = None
        cur_article_title = None
        cur_clause_path = []
        cur_node = None

    for p in paragraphs:
        text = p.text.strip()
        if not text:
            continue

        # Headings (metadata)
        m = _RE_PART.match(text)
        if m:
            cur_part = text
            continue
        m = _RE_SECTION.match(text)
        if m:
            cur_section = text
            continue
        m = _RE_CHAPTER.match(text)
        if m:
            cur_chapter = text
            continue
        m = _RE_PARAGRAPH.match(text)
        if m:
            cur_paragraph = text
            continue

        # Article start
        m = _RE_ARTICLE.match(text)
        if m:
            # New article starts; reset intra-article state.
            cur_article_num = m.group(1)
            title = (m.group(2) or "").strip()
            cur_article_title = title or None
            cur_clause_path = []
            cur_node = None
            continue

        # Skip everything until we see the first article.
        if cur_article_num is None:
            continue

        # Clause detection within article
        m = _RE_P.match(text)
        if m:
            cur_clause_path = _update_clause_path(cur_clause_path, "p", m.group(1))
            acc = start_node(p, cur_clause_path)
            acc.add_paragraph(p, m.group(2).strip() or m.group(0).strip())
            continue

        m = _RE_PP.match(text)
        if m:
            cur_clause_path = _update_clause_path(cur_clause_path, "pp", m.group(1))
            acc = start_node(p, cur_clause_path)
            acc.add_paragraph(p, m.group(2).strip() or m.group(0).strip())
            continue

        m = _RE_LIT.match(text)
        if m:
            cur_clause_path = _update_clause_path(cur_clause_path, "lit", m.group(1))
            acc = start_node(p, cur_clause_path)
            acc.add_paragraph(p, m.group(2).strip() or m.group(0).strip())
            continue

        # Continuation
        acc = ensure_node(p)
        acc.add_paragraph(p, text)

    # Emit chunks
    out: list[ChunkRecord] = []
    for node in nodes:
        group_text = _canon_text(node.text())
        if not group_text:
            continue

        group_hash = _sha256_text(group_text)
        # Deterministic group id based on legal location.
        # Important:
        # - include the source DOCX identity to avoid collisions when a codebook is split into multiple files
        #   where numbering may restart (e.g., "особенная часть");
        # - include paragraph position to avoid collisions in rare cases where numbering repeats inside an article
        #   (e.g., multiple separate lists each starting from "1)").
        path_str = "/".join(f"{x.type}:{x.num}" for x in node.clause_path)
        group_id = stable_id(
            f"{codebook_id}|{ctx.file_sha}|p{node.span_start}|{node.article_num}|{path_str}"
        )

        parts = split_text(group_text, chunk_settings)
        part_count = len(parts)
        chunk_ids = [stable_id(f"{group_id}|{i}") for i in range(part_count)]

        for i, part_text in enumerate(parts):
            prev_id = chunk_ids[i - 1] if i > 0 else None
            next_id = chunk_ids[i + 1] if i + 1 < part_count else None

            hierarchy = HierarchyMeta(
                part=node.part,
                section=node.section,
                chapter=node.chapter,
                paragraph=node.paragraph,
                article_num=node.article_num,
                article_title=node.article_title,
                clause_path=node.clause_path,
            )

            rec = ChunkRecord(
                chunk_id=chunk_ids[i],
                codebook_id=codebook_id,
                codebook_title=codebook_title,
                source=SourceMeta(
                    file_name=ctx.docx_path.name,
                    file_sha256=ctx.file_sha,
                    paragraph_span=(node.span_start, node.span_end),
                ),
                hierarchy=hierarchy,
                norm_ref=_norm_ref(codebook_id, node.article_num, node.clause_path),
                text=part_text,
                split=SplitMeta(
                    group_id=group_id,
                    part_index=i,
                    part_count=part_count,
                    prev_chunk_id=prev_id,
                    next_chunk_id=next_id,
                    overlap_sentences=chunk_settings.sentence_overlap,
                ),
                stats=StatsMeta(char_len=len(part_text), approx_tokens=approx_tokens(part_text)),
                extra={"group_text_sha256": group_hash},
            )
            out.append(rec)

    close_article()
    return out

