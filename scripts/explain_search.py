"""EXPLAIN ANALYZE the two retrieval branches to verify index use."""

from __future__ import annotations

from app.db import connection, close_pool
from app.embeddings import Embedder
from app.db import to_vector_literal


def main() -> None:
    vec = to_vector_literal(Embedder().embed_query("python machine learning internship"))
    with connection() as conn:
        print("--- dense plan ---")
        plan = conn.execute(
            "explain (analyze, buffers, costs off) "
            "select id from jobs j where j.status = 'open' and j.embedding is not null "
            "order by j.embedding <=> %s::vector limit 50",
            (vec,),
        ).fetchall()
        for row in plan:
            print(row["QUERY PLAN"])
        print("\n--- fts plan ---")
        plan = conn.execute(
            "explain (analyze, buffers, costs off) "
            "select id from jobs j where j.status = 'open' "
            "and j.fts @@ websearch_to_tsquery('english', %s) "
            "order by ts_rank_cd(j.fts, websearch_to_tsquery('english', %s), 32) desc limit 50",
            ("python machine learning internship", "python machine learning internship"),
        ).fetchall()
        for row in plan:
            print(row["QUERY PLAN"])
        print("\n--- settings ---")
        for row in conn.execute(
            "select name, setting from pg_settings where name like 'hnsw%' or name like 'maintenance_work_mem'"
        ).fetchall():
            print(row)
    close_pool()


if __name__ == "__main__":
    main()
