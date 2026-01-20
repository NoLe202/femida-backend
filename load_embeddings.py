import json
import os
import time
from typing import List, Dict, Any, Iterable

import psycopg2
from psycopg2.extras import execute_values, Json
from openai import OpenAI

# ====== CONFIG ======
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
DB_DSN = os.getenv("DB_DSN")
FILE_PATH = os.getenv("JSONL_PATH", r"out\all_codes.jsonl")
BATCH_SIZE = int(os.getenv("BATCH_SIZE", "100"))
MODEL = "text-embedding-3-small"
MAX_RETRIES = 6
# ====================

if not OPENAI_API_KEY:
    raise RuntimeError("OPENAI_API_KEY is not set")
if not DB_DSN:
    raise RuntimeError("DB_DSN is not set")
if not os.path.isfile(FILE_PATH):
    raise FileNotFoundError(f"JSONL file not found: {FILE_PATH}")

client = OpenAI(api_key=OPENAI_API_KEY)


def iter_jsonl(path: str) -> Iterable[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            yield json.loads(line)


def get_embeddings(texts: List[str]) -> List[List[float]]:
    delay = 1.0
    for attempt in range(MAX_RETRIES):
        try:
            resp = client.embeddings.create(input=texts, model=MODEL)
            return [e.embedding for e in resp.data]
        except Exception:
            if attempt == MAX_RETRIES - 1:
                raise
            time.sleep(delay)
            delay *= 2


def to_pgvector_literal(vec: List[float]) -> str:
    return "[" + ",".join(f"{x:.8f}" for x in vec) + "]"


def flush_batch(cur, batch_chunks: List[Dict[str, Any]], vectors: List[List[float]]) -> None:
    rows = []
    for c, v in zip(batch_chunks, vectors):
        rows.append(
            (
                c["chunk_id"],
                c["text"],
                Json(c),
                to_pgvector_literal(v),
            )
        )

    execute_values(
        cur,
        """
        INSERT INTO public.law_embeddings (id, content, metadata, embedding)
        VALUES %s
        ON CONFLICT (id) DO UPDATE
        SET content = EXCLUDED.content,
            metadata = EXCLUDED.metadata,
            embedding = EXCLUDED.embedding
        """,
        rows,
        template="(%s, %s, %s, %s::vector)",
    )


def upload() -> None:
    total = 0
    batch_chunks: List[Dict[str, Any]] = []
    batch_texts: List[str] = []

    conn = psycopg2.connect(DB_DSN)
    cur = conn.cursor()

    try:
        for chunk in iter_jsonl(FILE_PATH):
            batch_chunks.append(chunk)
            batch_texts.append(chunk["text"])

            if len(batch_texts) >= BATCH_SIZE:
                vectors = get_embeddings(batch_texts)
                flush_batch(cur, batch_chunks, vectors)
                conn.commit()

                total += len(batch_chunks)
                print(f"Загружено: {total}")

                batch_chunks.clear()
                batch_texts.clear()

        if batch_texts:
            vectors = get_embeddings(batch_texts)
            flush_batch(cur, batch_chunks, vectors)
            conn.commit()

            total += len(batch_chunks)
            print(f"Загружено: {total}")

    finally:
        cur.close()
        conn.close()

    print("Готово: все чанки загружены и заэмбеддены.")


if __name__ == "__main__":
    upload()