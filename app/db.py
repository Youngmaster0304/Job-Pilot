"""Postgres access layer (psycopg3 + pool).

Raw SQL by design: pgvector + generated tsvector are the core of retrieval and
an ORM would hide exactly the parts we need to reason about.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

from psycopg import Connection, Cursor
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import REPO_ROOT, get_settings

_pool: ConnectionPool | None = None


def get_pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        settings = get_settings()
        _pool = ConnectionPool(
            conninfo=settings.database_url,
            min_size=1,
            max_size=8,
            open=True,
            timeout=10,
            kwargs={
                "row_factory": dict_row,
                # pgvector + prepared statements: a generic plan can fall back to a
                # sequential scan (~250 ms vs ~5 ms). Disable auto-prepare.
                "prepare_threshold": None,
                # ef_search=40 (default) silently capped dense candidates at 40,
                # so top-100 requests returned 40. Raise it and let filtered HNSW
                # scans keep looking for matches (pgvector >= 0.8).
                "options": (
                    "-c hnsw.ef_search=200 "
                    "-c hnsw.iterative_scan=strict_order "
                    "-c plan_cache_mode=force_custom_plan"
                ),
            },
        )
    return _pool


def close_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextlib.contextmanager
def connection() -> Iterator[Connection[dict[str, Any]]]:
    with get_pool().connection() as conn:
        yield conn


def init_schema(conn: Connection[Any] | None = None) -> None:
    """Apply sql/*.sql in lexical order. Idempotent."""
    schema_dir = REPO_ROOT / "sql"
    files = sorted(schema_dir.glob("*.sql"))
    if not files:
        raise FileNotFoundError(f"no SQL migrations in {schema_dir}")
    if conn is not None:
        for path in files:
            conn.execute(path.read_text(encoding="utf-8"))
        conn.commit()
        return
    with connection() as own_conn:
        for path in files:
            own_conn.execute(path.read_text(encoding="utf-8"))
        own_conn.commit()


def fetch_all(
    sql: str, params: Sequence[Any] | None = None, conn: Connection[Any] | None = None
) -> list[dict[str, Any]]:
    if conn is not None:
        return conn.execute(sql, params).fetchall()
    with connection() as own:
        return own.execute(sql, params).fetchall()


def fetch_one(
    sql: str, params: Sequence[Any] | None = None, conn: Connection[Any] | None = None
) -> dict[str, Any] | None:
    if conn is not None:
        return conn.execute(sql, params).fetchone()
    with connection() as own:
        return own.execute(sql, params).fetchone()


def execute(
    sql: str, params: Sequence[Any] | None = None, conn: Connection[Any] | None = None
) -> int:
    if conn is not None:
        cur: Cursor[Any] = conn.execute(sql, params)
        return cur.rowcount
    with connection() as own:
        cur = own.execute(sql, params)
        own.commit()
        return cur.rowcount


def ping() -> bool:
    try:
        with connection() as conn:
            conn.execute("select 1")
        return True
    except Exception:
        return False


def to_vector_literal(vec: Sequence[float]) -> str:
    """pgvector text literal; avoids relying on optional pgvector-python adapters."""
    return "[" + ",".join(f"{float(x):.7f}" for x in vec) + "]"


def schema_path(name: str) -> Path:
    return REPO_ROOT / "sql" / name
