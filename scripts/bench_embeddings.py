"""Embedding throughput benchmark (single process, no DB writes)."""

from __future__ import annotations

import sys
import time

from fastembed import TextEmbedding

from app.db import close_pool, fetch_all
from app.embeddings import job_embedding_text


def main() -> None:
    threads = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    batch = int(sys.argv[2]) if len(sys.argv) > 2 else 64
    rows = fetch_all(
        "select id, title, company, location, remote, seniority, skills, description "
        "from jobs where embedding is null order by id limit 256"
    )
    texts = [job_embedding_text(row) for row in rows]
    kwargs = {"model_name": "BAAI/bge-small-en-v1.5"}
    if threads:
        kwargs["threads"] = threads
    t0 = time.perf_counter()
    model = TextEmbedding(**kwargs)
    t_load = time.perf_counter() - t0
    t0 = time.perf_counter()
    n = 0
    for start in range(0, len(texts), batch):
        list(model.embed(texts[start : start + batch]))
        n += len(texts[start : start + batch])
        elapsed = time.perf_counter() - t0
        print(f"  batch {n}/{len(texts)} at {n/elapsed:.1f} docs/s")
    total = time.perf_counter() - t0
    print(f"threads={threads or 'default'} batch={batch} load={t_load:.1f}s "
          f"{n} docs in {total:.1f}s = {n/total:.1f} docs/s")
    close_pool()


if __name__ == "__main__":
    main()
