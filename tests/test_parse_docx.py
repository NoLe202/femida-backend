from __future__ import annotations

import json
from pathlib import Path

from docx import Document

from femida_preprocess.config import AppConfig, CodebookConfig
from femida_preprocess.docx_reader import read_docx_paragraphs
from femida_preprocess.normalize import filter_service_paragraphs, normalize_paragraph_text
from femida_preprocess.structure_detect import build_norm_tree
from femida_preprocess.validators import validate_jsonl


def _write_docx(path: Path, lines: list[str]) -> None:
    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    doc.save(str(path))


def _cfg() -> AppConfig:
    return AppConfig(
        codebooks=(CodebookConfig(codebook_id="ГК РК", title="Гражданский кодекс РК", match=r".*"),),
        default_drop_paragraph_patterns=(r"^\s*Сноска\.",),
        max_chars=3500,
        max_approx_tokens=700,
        sentence_overlap=1,
    )


def test_parse_articles_and_clauses(tmp_path: Path) -> None:
    docx = tmp_path / "gk.docx"
    _write_docx(
        docx,
        [
            "ОБЩАЯ ЧАСТЬ",
            "Раздел 1. Общие положения",
            "Глава 1. Регулирование гражданско-правовых отношений",
            "Статья 1. Отношения, регулируемые гражданским законодательством",
            "1. Гражданским законодательством регулируются товарно-денежные и иные ...",
            "2. Личные неимущественные отношения ...",
            "Сноска. это надо выкинуть",
            "Статья 2. Основные начала гражданского законодательства",
            "1. Гражданское законодательство основывается ...",
            "а) первый буквенный элемент",
            "б) второй буквенный элемент",
        ],
    )

    cfg = _cfg()
    cb = cfg.codebooks[0]

    paras = read_docx_paragraphs(docx)
    paras = [p.model_copy(update={"text": normalize_paragraph_text(p.text)}) for p in paras]
    paras = filter_service_paragraphs(paras, cfg.default_drop_paragraph_patterns + cb.drop_paragraph_patterns)

    chunks = build_norm_tree(
        codebook_id=cb.codebook_id,
        codebook_title=cb.title,
        docx_path=docx,
        paragraphs=paras,
        settings=cfg,
    )

    assert chunks, "Expected some chunks"
    assert all(c.codebook_id == "ГК РК" for c in chunks)

    # No chunk should reference both articles; group-level article must be stable.
    groups = {}
    for c in chunks:
        groups.setdefault(c.split.group_id, set()).add(c.hierarchy.article_num)
    assert all(len(v) == 1 for v in groups.values())

    # Ensure 'Сноска' paragraph was removed from text
    full_text = "\n".join(c.text for c in chunks)
    assert "Сноска" not in full_text


def test_long_norm_splits_and_validates(tmp_path: Path) -> None:
    docx = tmp_path / "gk_long.docx"
    long_sent = "Гражданское законодательство основывается на признании равенства участников регулируемых им отношений."
    long_text = " ".join([long_sent] * 200)  # long enough to split

    _write_docx(
        docx,
        [
            "Статья 10. Длинная статья",
            "1. " + long_text,
        ],
    )

    cfg = _cfg()
    cfg = AppConfig(
        codebooks=cfg.codebooks,
        default_drop_paragraph_patterns=cfg.default_drop_paragraph_patterns,
        max_chars=800,
        max_approx_tokens=250,
        sentence_overlap=1,
    )
    cb = cfg.codebooks[0]

    paras = read_docx_paragraphs(docx)
    paras = [p.model_copy(update={"text": normalize_paragraph_text(p.text)}) for p in paras]
    chunks = build_norm_tree(
        codebook_id=cb.codebook_id,
        codebook_title=cb.title,
        docx_path=docx,
        paragraphs=paras,
        settings=cfg,
    )

    # Should split into multiple parts for the same group
    assert any(c.split.part_count > 1 for c in chunks)

    jsonl = tmp_path / "out.jsonl"
    with jsonl.open("w", encoding="utf-8") as f:
        for c in chunks:
            f.write(c.model_dump_json(ensure_ascii=False) + "\n")

    res = validate_jsonl(jsonl)
    assert res.errors == [], f"Expected no validation errors, got: {json.dumps(res.to_dict(), ensure_ascii=False)}"

