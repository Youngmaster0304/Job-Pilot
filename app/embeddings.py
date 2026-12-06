"""Local embeddings with fastembed (ONNX) — BAAI/bge-small-en-v1.5, 384-dim.

No embedding API: zero quota, zero key. bge v1.5 retrieval convention is a
short instruction prefix on the *query* only, not on documents.
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Iterable, Sequence
from functools import lru_cache

from fastembed import TextEmbedding

from app.config import get_settings
from app.db import connection, to_vector_literal
from app.logging import configure_logging, get_logger, log_event

logger = get_logger("jobpilot.embeddings")

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
# ONNX CPU throughput scales linearly with tokens (~0.2 ms/char on an i5-13420H),
# so 600 chars keeps a full corpus embed under ~15 min. Title/skills/location are
# placed before the description and carry most of the retrieval signal.
MAX_DOC_CHARS = 600


class Embedder:
    """Thin wrapper so tests can substitute deterministic vectors."""

    def __init__(self, model_name: str | None = None, threads: int | None = None) -> None:
        settings = get_settings()
        self.model_name = model_name or settings.embedding_model
        self._threads = threads or settings.embedding_threads
        self._model: TextEmbedding | None = None

    @property
    def model(self) -> TextEmbedding:
        if self._model is None:
            self._model = TextEmbedding(model_name=self.model_name, threads=self._threads)
        return self._model

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        return [list(map(float, vec)) for vec in self.model.embed(list(texts))]

    def embed_query(self, query: str) -> list[float]:
        return list(map(float, next(iter(self.model.query_embed(QUERY_PREFIX + query)))))


def job_embedding_text(job: dict) -> str:
    """Document text: high-signal fields first, description truncated to ~512 tokens."""
    skills = ", ".join(job.get("skills") or [])
    parts = [
        f"{job.get('title', '')} at {job.get('company', '')}",
        f"Location: {job.get('location') or 'unspecified'}"
        + (f" (remote)" if job.get("remote") else "")
        + f". Seniority: {job.get('seniority', 'unknown')}.",
        f"Skills: {skills}." if skills else "",
        (job.get("description") or "")[:MAX_DOC_CHARS],
    ]
    return "\n".join(p for p in parts if p)


def embed_missing_jobs(limit: int | None = None, batch_size: int | None = None) -> int:
    """Embed jobs where embedding is null. Resumable: safe to re-run."""
    settings = get_settings()
    batch_size = batch_size or settings.embedding_batch_size
    embedder = Embedder()
    total = 0
    started = time.perf_counter()
    while limit is None or total < limit:
        with connection() as conn:
            rows = conn.execute(
                """
                select id, title, company, location, remote, seniority, skills, description
                from jobs
                where embedding is null
                order by id
                limit %s
                """,
                (batch_size,),
            ).fetchall()
            if not rows:
                break
            vectors = embedder.embed_documents([job_embedding_text(row) for row in rows])
            with conn.cursor() as cur:
                cur.executemany(
                    "update jobs set embedding = %s::vector where id = %s",
                    [(to_vector_literal(vec), row["id"]) for vec, row in zip(vectors, rows, strict=True)],
                )
            conn.commit()
        total += len(rows)
        if total % (batch_size * 5) == 0 or len(rows) < batch_size:
            log_event(
                logger,
                "embed_progress",
                embedded=total,
                elapsed_s=round(time.perf_counter() - started, 1),
            )
        if limit is not None and total >= limit:
            break
    elapsed = round(time.perf_counter() - started, 1)
    log_event(logger, "embed_done", embedded=total, elapsed_s=elapsed, model=embedder.model_name)
    return total


def embed_texts(texts: Iterable[str]) -> list[list[float]]:
    return get_embedder().embed_documents(list(texts))


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    """Process-wide singleton: loading the ONNX session costs ~0.5 s.

    A fresh Embedder per search call added ~500 ms p50 latency in the first eval.
    """
    return Embedder()


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    parser = argparse.ArgumentParser(description="Embed jobs missing vectors")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--batch-size", type=int, default=None)
    args = parser.parse_args(argv)
    n = embed_missing_jobs(limit=args.limit, batch_size=args.batch_size)
    print(f"embedded {n} jobs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
