from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from razdel import sentenize


@dataclass
class ValidationResult:
    errors: list[str]
    warnings: list[str]
    stats: dict[str, int]

    def to_dict(self) -> dict:
        return {"errors": self.errors, "warnings": self.warnings, "stats": self.stats}


def validate_jsonl(path: Path) -> ValidationResult:
    errors: list[str] = []
    warnings: list[str] = []

    by_group: dict[str, list[dict]] = {}
    chunks_total = 0
    with path.open("r", encoding="utf-8") as f:
        for i, line in enumerate(f, start=1):
            if not line.strip():
                continue
            chunks_total += 1
            try:
                obj = json.loads(line)
            except Exception as e:
                errors.append(f"Line {i}: invalid JSON: {e}")
                continue
            for k in ("chunk_id", "codebook_id", "text", "hierarchy", "split", "extra"):
                if k not in obj:
                    errors.append(f"Line {i}: missing required field: {k}")
            if "split" in obj and isinstance(obj["split"], dict) and "group_id" in obj["split"]:
                gid = obj["split"]["group_id"]
                if isinstance(gid, str) and gid:
                    by_group.setdefault(gid, []).append(obj)

    # Group-level validations
    for gid, items in by_group.items():
        # required: part_count consistency, unique indices
        part_counts = {it.get("split", {}).get("part_count") for it in items}
        if len(part_counts) != 1:
            errors.append(f"group {gid}: inconsistent part_count values: {sorted(part_counts)}")
            continue
        try:
            part_count = int(next(iter(part_counts)))
        except Exception:
            errors.append(f"group {gid}: invalid part_count")
            continue

        indices = [it.get("split", {}).get("part_index") for it in items]
        if any(ix is None for ix in indices):
            errors.append(f"group {gid}: missing part_index")
            continue
        try:
            indices_int = [int(ix) for ix in indices]
        except Exception:
            errors.append(f"group {gid}: non-integer part_index present")
            continue

        if len(set(indices_int)) != len(indices_int):
            errors.append(f"group {gid}: duplicate part_index values: {sorted(indices_int)}")
            continue

        expected = set(range(part_count))
        if set(indices_int) != expected:
            errors.append(
                f"group {gid}: part_index set mismatch; expected {sorted(expected)} got {sorted(set(indices_int))}"
            )
            continue

        # Check prev/next links match index ordering
        sorted_items = sorted(items, key=lambda it: int(it["split"]["part_index"]))
        chunk_ids = [it["chunk_id"] for it in sorted_items]
        for j, it in enumerate(sorted_items):
            prev_expected = chunk_ids[j - 1] if j > 0 else None
            next_expected = chunk_ids[j + 1] if j + 1 < len(chunk_ids) else None
            if it["split"].get("prev_chunk_id") != prev_expected:
                errors.append(f"group {gid}: wrong prev_chunk_id at part_index={j}")
            if it["split"].get("next_chunk_id") != next_expected:
                errors.append(f"group {gid}: wrong next_chunk_id at part_index={j}")

        # Boundary sanity: same article and codebook within group
        codebooks = {it.get("codebook_id") for it in items}
        if len(codebooks) != 1:
            errors.append(f"group {gid}: multiple codebook_id values: {sorted(codebooks)}")

        articles = {it.get("hierarchy", {}).get("article_num") for it in items}
        if len(articles) != 1:
            errors.append(f"group {gid}: multiple article_num values: {sorted(articles)}")

        # Reassemble check vs stored hash
        overlap = int(sorted_items[0].get("split", {}).get("overlap_sentences") or 0)
        expected_hash = sorted_items[0].get("extra", {}).get("group_text_sha256")
        if expected_hash:
            reconstructed = _reassemble_group([it["text"] for it in sorted_items], overlap)
            if _sha256_text(_canon_text(reconstructed)) != expected_hash:
                errors.append(f"group {gid}: reassemble hash mismatch (overlap={overlap})")
        else:
            warnings.append(f"group {gid}: missing extra.group_text_sha256 (cannot reassemble-check)")

    stats = {
        "chunks_total": chunks_total,
        "groups_total": len(by_group),
        "errors_total": len(errors),
        "warnings_total": len(warnings),
    }
    return ValidationResult(errors=errors, warnings=warnings, stats=stats)


_WS = re.compile(r"\s+")


def _canon_text(s: str) -> str:
    return _WS.sub(" ", (s or "").strip())


def _sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _drop_overlap_prefix(text: str, overlap_sentences: int) -> str:
    if overlap_sentences <= 0:
        return text.strip()
    sents = [s.text.strip() for s in sentenize(text) if s.text.strip()]
    if not sents:
        return text.strip()
    return " ".join(sents[overlap_sentences:]).strip()


def _reassemble_group(parts: list[str], overlap_sentences: int) -> str:
    if not parts:
        return ""
    out = parts[0].strip()
    prev = parts[0].strip()
    for part in parts[1:]:
        cur = part.strip()
        if overlap_sentences > 0 and prev:
            # Prefer exact-prefix removal based on the previous chunk's last N sentences.
            # This mirrors how overlap is produced in split_text() and avoids edge cases where
            # sentence segmentation of the current chunk differs.
            prev_sents = [s.text.strip() for s in sentenize(prev) if s.text.strip()]
            prefix_sents = prev_sents[-overlap_sentences:] if prev_sents else []
            prefix = " ".join(prefix_sents).strip()
            if prefix and cur.startswith(prefix):
                cur = cur[len(prefix) :].lstrip()
            else:
                cur = _drop_overlap_prefix(cur, overlap_sentences)
        elif overlap_sentences > 0:
            cur = _drop_overlap_prefix(cur, overlap_sentences)

        if cur:
            out = (out + " " + cur).strip()
        prev = part.strip()
    return out

