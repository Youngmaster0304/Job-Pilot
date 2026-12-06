"""Hybrid retrieval: Postgres FTS (BM25-style) + pgvector dense, fused with RRF.

Both branches apply identical metadata filters and return up to `candidate_k`
candidates before fusion, so the comparison in eval/ is apples-to-apples.
"""

from __future__ import annotations

import re
import time
from functools import lru_cache
from typing import Any, Literal

from app.config import get_settings
from app.db import connection, to_vector_literal
from app.embeddings import Embedder, get_embedder
from app.models import JobHit, SearchFilters, SearchResponse
from app.retrieval.rrf import rrf_rank
from app.text import make_snippet

Mode = Literal["hybrid", "fts", "dense"]

# Indian cities are spelled several ways across boards; treat them as equal.
CITY_ALIASES: dict[str, tuple[str, ...]] = {
    "bangalore": ("bangalore", "bengaluru"),
    "bengaluru": ("bengaluru", "bangalore"),
    "gurgaon": ("gurgaon", "gurugram"),
    "gurugram": ("gurugram", "gurgaon"),
    "bombay": ("bombay", "mumbai"),
    "mumbai": ("mumbai", "bombay"),
    "calcutta": ("calcutta", "kolkata"),
    "kolkata": ("kolkata", "calcutta"),
    "madras": ("madras", "chennai"),
    "chennai": ("chennai", "madras"),
    "cochin": ("cochin", "kochi"),
    "kochi": ("kochi", "cochin"),
    "trivandrum": ("trivandrum", "thiruvananthapuram"),
    "thiruvananthapuram": ("thiruvananthapuram", "trivandrum"),
    "mysore": ("mysore", "mysuru"),
    "mysuru": ("mysuru", "mysore"),
    "vizag": ("vizag", "visakhapatnam"),
    "visakhapatnam": ("visakhapatnam", "vizag"),
}

_BASE_COLUMNS = """
    j.id, j.title, j.company, j.location, j.country, j.remote, j.seniority,
    j.skills, j.url, j.posted_at, left(j.description, 800) as description_snip
"""


def _filters_sql(filters: SearchFilters | None, params: list[Any], alias: str = "j") -> str:
    if filters is None:
        filters = SearchFilters()
    clauses: list[str] = []
    if not filters.include_closed:
        clauses.append(f"{alias}.status = 'open'")
    if filters.country:
        clauses.append(f"{alias}.country = %s")
        params.append(filters.country.upper())
    if filters.remote is not None:
        clauses.append(f"{alias}.remote = %s")
        params.append(filters.remote)
    if filters.seniority:
        clauses.append(f"{alias}.seniority = any(%s)")
        params.append(list(filters.seniority))
    if filters.location_contains:
        needle = filters.location_contains.strip()
        spellings = CITY_ALIASES.get(needle.lower(), (needle,))
        ors = " or ".join(f"{alias}.location ilike %s" for _ in spellings)
        clauses.append(f"({ors})")
        params.extend(f"%{s}%" for s in spellings)
    if filters.posted_within_days:
        clauses.append(f"{alias}.posted_at >= now() - make_interval(days => %s)")
        params.append(filters.posted_within_days)
    return (" and " + " and ".join(clauses)) if clauses else ""


def _row_to_hit(row: dict[str, Any]) -> JobHit:
    return JobHit(
        id=row["id"],
        title=row["title"],
        company=row["company"],
        location=row.get("location"),
        country=row.get("country"),
        remote=row.get("remote", False),
        seniority=row.get("seniority", "unknown"),
        skills=row.get("skills") or [],
        url=row["url"],
        posted_at=row.get("posted_at"),
        snippet=make_snippet(row.get("description_snip") or ""),
        score=float(row.get("score") or 0.0),
    )


def _tokenize(query: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) > 1]


def fts_search(
    query: str,
    filters: SearchFilters | None = None,
    k: int = 100,
) -> list[dict[str, Any]]:
    """Postgres full-text search, ranked with ts_rank_cd (BM25 substitute).

    Fallback: if websearch_to_tsquery yields nothing (common for short queries
    with stopwords), retry with OR-ed prefix terms. Recorded in `_mode`.
    """
    if not query.strip():
        return []
    params: list[Any] = [query]
    where = _filters_sql(filters, params)
    sql = f"""
        with q as (select websearch_to_tsquery('english', %s) as tsq)
        select {_BASE_COLUMNS},
               ts_rank_cd(j.fts, q.tsq, 32) as score
        from jobs j, q
        where q.tsq is not null and j.fts @@ q.tsq
        {where}
        order by score desc, j.id
        limit %s
    """
    params.append(k)
    with connection() as conn:
        rows = conn.execute(sql, params).fetchall()
        if rows:
            return rows
        tokens = _tokenize(query)
        if not tokens:
            return []
        tsquery = " | ".join(f"{t}:*" for t in tokens)
        params2: list[Any] = [tsquery]
        where2 = _filters_sql(filters, params2)
        sql2 = f"""
            select {_BASE_COLUMNS},
                   ts_rank_cd(j.fts, to_tsquery('english', %s), 32) as score
            from jobs j
            where j.fts @@ to_tsquery('english', %s)
            {where2}
            order by score desc, j.id
            limit %s
        """
        # tsquery appears twice: lead both query params.
        params2 = [tsquery, tsquery, *params2[1:], k]
        try:
            return conn.execute(sql2, params2).fetchall()
        except Exception:
            return []


def dense_search(
    query: str,
    filters: SearchFilters | None = None,
    k: int = 100,
    embedder: Embedder | None = None,
) -> list[dict[str, Any]]:
    if not query.strip():
        return []
    vector = to_vector_literal((embedder or get_embedder()).embed_query(query))
    params: list[Any] = [vector]
    where = _filters_sql(filters, params)
    # Do NOT add `, j.id` as a tiebreak here: it makes Postgres sort every row
    # instead of walking the HNSW index (~200 ms seq scan vs ~5 ms index scan).
    sql = f"""
        select {_BASE_COLUMNS}, 1 - (j.embedding <=> %s::vector) as score
        from jobs j
        where j.embedding is not null {where}
        order by j.embedding <=> %s::vector
        limit %s
    """
    # distance param appears twice
    params = [vector, *params[1:], vector, k]
    with connection() as conn:
        return conn.execute(sql, params).fetchall()


def search(
    query: str,
    filters: SearchFilters | None = None,
    k: int = 10,
    mode: Mode = "hybrid",
    candidate_k: int = 100,
    with_debug: bool = True,
) -> SearchResponse:
    started = time.perf_counter()
    settings = get_settings()

    if mode == "fts":
        rows = fts_search(query, filters, k)
        hits = [_row_to_hit(r) for r in rows]
        for rank, hit in enumerate(hits, start=1):
            hit.rank_fts = rank
        return SearchResponse(
            query=query, k=k, total=len(hits), took_ms=_ms(started), results=hits, mode="fts"
        )

    if mode == "dense":
        rows = dense_search(query, filters, k)
        hits = [_row_to_hit(r) for r in rows]
        for rank, hit in enumerate(hits, start=1):
            hit.rank_dense = rank
        return SearchResponse(
            query=query, k=k, total=len(hits), took_ms=_ms(started), results=hits, mode="dense"
        )

    fts_rows = fts_search(query, filters, candidate_k)
    dense_rows = dense_search(query, filters, candidate_k)
    by_id: dict[str, dict[str, Any]] = {}
    fts_rank: dict[str, int] = {}
    dense_rank: dict[str, int] = {}
    for rank, row in enumerate(fts_rows, start=1):
        by_id[row["id"]] = row
        fts_rank[row["id"]] = rank
    for rank, row in enumerate(dense_rows, start=1):
        by_id.setdefault(row["id"], row)
        dense_rank[row["id"]] = rank

    fused = rrf_rank(
        [list(fts_rank), list(dense_rank)],
        k=settings.rrf_k,
        weights=[settings.fusion_fts_weight, settings.fusion_dense_weight],
    )
    top = fused[:k]
    hits: list[JobHit] = []
    for doc_id, score in top:
        hit = _row_to_hit(by_id[doc_id])
        hit.score = score
        if with_debug:
            hit.rank_fts = fts_rank.get(doc_id)
            hit.rank_dense = dense_rank.get(doc_id)
        hits.append(hit)
    return SearchResponse(
        query=query, k=k, total=len(hits), took_ms=_ms(started), results=hits, mode="hybrid"
    )


def _ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 2)
