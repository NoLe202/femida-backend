from __future__ import annotations

from femida_preprocess.docx_reader import DocxParagraph
from femida_preprocess.normalize import filter_service_paragraphs, normalize_paragraph_text


def test_normalize_paragraph_text_basic() -> None:
    assert normalize_paragraph_text("  А  Б\tВ  ") == "А Б В"
    assert normalize_paragraph_text("Статья 21–1") == "Статья 21-1"
    assert normalize_paragraph_text("21 — 1") == "21-1"


def test_filter_service_paragraphs() -> None:
    paras = [
        DocxParagraph(idx=0, text="Сноска. что-то", style_name=None),
        DocxParagraph(idx=1, text="Нормальный текст", style_name=None),
        DocxParagraph(idx=2, text="(Сноска) еще", style_name=None),
    ]
    out = filter_service_paragraphs(paras, [r"^\s*Сноска\.", r"^\s*\(\s*Сноска"])
    assert [p.idx for p in out] == [1]

