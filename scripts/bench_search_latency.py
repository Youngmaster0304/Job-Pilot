"""Break down dense/hybrid search latency components."""

from __future__ import annotations

import time

from app.db import close_pool, connection
from app.embeddings import get_embedder, get_settings
from app.retrieval.search import dense_search, search

queries = [
    "python machine learning internship",
    "remote data science intern",
    "llm rag engineer",
    "sql data analyst entry level",
    "pytorch nlp fresher bengaluru",
]
embedder = get_embedder()
embedder.embed_query("warmup")
dense_search("warmup", k=10)

for label, fn in (
    ("embed only", lambda q: embedder.embed_query(q)),
    ("dense_search", lambda q: dense_search(q, k=50)),
    ("hybrid search", lambda q: search(q, k=10)),
):
    times = []
    for _ in range(3):
        for q in queries:
            t0 = time.perf_counter()
            fn(q)
            times.append((time.perf_counter() - t0) * 1000)
    times.sort()
    print(f"{label}: p50={times[len(times) // 2]:.1f}ms max={times[-1]:.1f}ms")

with connection() as conn:
    print(conn.execute("select count(*) as n from jobs where embedding is not null").fetchone())
close_pool()
