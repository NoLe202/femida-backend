from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path

import typer
from tqdm import tqdm

from femida_preprocess.config import load_config, select_codebook
from femida_preprocess.docx_reader import read_docx_paragraphs
from femida_preprocess.models import ChunkRecord
from femida_preprocess.normalize import filter_service_paragraphs, normalize_paragraph_text
from femida_preprocess.structure_detect import build_norm_tree

app = typer.Typer(add_completion=False, no_args_is_help=True)


def _iter_docx_files(input_path: Path) -> list[Path]:
    if input_path.is_file():
        if input_path.suffix.lower() != ".docx":
            raise typer.BadParameter("Input file must be .docx")
        return [input_path]
    if not input_path.is_dir():
        raise typer.BadParameter("Input path must be a .docx file or a directory")
    return sorted(p for p in input_path.rglob("*.docx") if p.is_file())


@app.command("parse")
def parse_cmd(
    input: Path = typer.Option(..., "--input", "-i", exists=True, path_type=Path),
    config: Path = typer.Option(..., "--config", "-c", exists=True, path_type=Path),
    output: Path = typer.Option(..., "--output", "-o", path_type=Path),
    skip_unknown: bool = typer.Option(
        False,
        "--skip-unknown",
        help="Skip DOCX files that do not match any codebook in config (do not fail the whole run).",
    ),
    max_chars: int | None = typer.Option(None, "--max-chars"),
    max_approx_tokens: int | None = typer.Option(None, "--max-approx-tokens"),
    sentence_overlap: int | None = typer.Option(None, "--sentence-overlap"),
) -> None:
    """
    Parse DOCX codes into JSONL chunk records.
    """
    cfg = load_config(config)
    if max_chars is not None:
        cfg = replace(cfg, max_chars=max_chars)
    if max_approx_tokens is not None:
        cfg = replace(cfg, max_approx_tokens=max_approx_tokens)
    if sentence_overlap is not None:
        cfg = replace(cfg, sentence_overlap=sentence_overlap)

    files = _iter_docx_files(input)
    output.parent.mkdir(parents=True, exist_ok=True)

    with output.open("w", encoding="utf-8") as f:
        skipped: list[str] = []
        for docx_path in tqdm(files, desc="Parsing DOCX", unit="file"):
            try:
                cb = select_codebook(cfg, docx_path)
            except ValueError:
                if skip_unknown:
                    skipped.append(str(docx_path))
                    continue
                raise

            paras = read_docx_paragraphs(docx_path)
            paras = [p.model_copy(update={"text": normalize_paragraph_text(p.text)}) for p in paras]

            drop_patterns = cfg.default_drop_paragraph_patterns + cb.drop_paragraph_patterns
            paras = filter_service_paragraphs(paras, drop_patterns)

            chunks: list[ChunkRecord] = build_norm_tree(
                codebook_id=cb.codebook_id,
                codebook_title=cb.title,
                docx_path=docx_path,
                paragraphs=paras,
                settings=cfg,
            )

            for rec in chunks:
                f.write(rec.model_dump_json(ensure_ascii=False) + "\n")

    if skip_unknown and skipped:
        typer.echo(f"Skipped {len(skipped)} unknown DOCX file(s):")
        for p in skipped[:50]:
            typer.echo(f"  - {p}")
        if len(skipped) > 50:
            typer.echo(f"  ... and {len(skipped) - 50} more")


@app.command("validate")
def validate_cmd(
    input: Path = typer.Option(..., "--input", "-i", exists=True, path_type=Path),
    report: Path | None = typer.Option(None, "--report", "-r", path_type=Path),
    fail_on_warnings: bool = typer.Option(False, "--fail-on-warnings"),
) -> None:
    """
    Validate JSONL chunk records and exit non-zero on errors.
    """
    from femida_preprocess.validators import validate_jsonl

    res = validate_jsonl(input)
    if report is not None:
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(json.dumps(res.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

    if res.errors:
        raise typer.Exit(code=2)
    if fail_on_warnings and res.warnings:
        raise typer.Exit(code=3)


@app.command("report")
def report_cmd(
    input: Path = typer.Option(..., "--input", "-i", exists=True, path_type=Path),
) -> None:
    """
    Print a short stats report for JSONL chunk records.
    """
    total = 0
    by_codebook: dict[str, int] = {}
    by_article: dict[str, int] = {}
    total_chars = 0

    with input.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            obj = json.loads(line)
            total += 1
            cb = obj["codebook_id"]
            by_codebook[cb] = by_codebook.get(cb, 0) + 1
            art = f'{cb}:{obj["hierarchy"]["article_num"]}'
            by_article[art] = by_article.get(art, 0) + 1
            total_chars += len(obj.get("text", ""))

    avg_chars = int(total_chars / total) if total else 0
    top_articles = sorted(by_article.items(), key=lambda kv: kv[1], reverse=True)[:10]

    typer.echo(f"chunks_total: {total}")
    typer.echo(f"avg_chars_per_chunk: {avg_chars}")
    typer.echo("chunks_by_codebook:")
    for k, v in sorted(by_codebook.items(), key=lambda kv: kv[0]):
        typer.echo(f"  {k}: {v}")
    typer.echo("top_10_articles_by_chunk_count:")
    for k, v in top_articles:
        typer.echo(f"  {k}: {v}")

