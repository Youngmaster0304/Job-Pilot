"""FastAPI application: search, job detail, health/readiness, index stats."""

from __future__ import annotations

import time
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.db import connection, ping
from app.models import JobDetail, SearchFilters, SearchResponse
from app.retrieval.search import search

VERSION = "0.1.0"

app = FastAPI(
    title="JobPilot API",
    version=VERSION,
    description="Hybrid job retrieval for AI/ML/software internships and entry-level roles.",
)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list or ["http://localhost:3000"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.middleware("http")
async def timing_middleware(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Response-Time-ms"] = f"{(time.perf_counter() - started) * 1000:.1f}"
    return response


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": VERSION}


@app.get("/ready")
def ready() -> JSONResponse:
    if not ping():
        return JSONResponse(status_code=503, content={"status": "not_ready", "db": False})
    with connection() as conn:
        row = conn.execute(
            "select count(*) as total, count(embedding) as embedded from jobs where status = 'open'"
        ).fetchone()
    assert row is not None
    ready_flag = row["embedded"] > 0
    return JSONResponse(
        status_code=200 if ready_flag else 503,
        content={
            "status": "ready" if ready_flag else "warming",
            "db": True,
            "open_jobs": row["total"],
            "embedded_jobs": row["embedded"],
        },
    )


@app.get("/search", response_model=SearchResponse)
def search_jobs(
    q: str = Query(..., min_length=1, max_length=300),
    k: int = Query(10, ge=1, le=100),
    mode: Literal["hybrid", "fts", "dense"] = "hybrid",
    country: str | None = Query(None, max_length=8),
    remote: bool | None = None,
    seniority: list[str] | None = Query(None),
    location: str | None = Query(None, max_length=80),
    posted_within_days: int | None = Query(None, ge=1, le=365),
    debug: bool = False,
) -> SearchResponse:
    allowed = {"intern", "entry", "mid", "senior", "unknown"}
    if seniority:
        bad = set(seniority) - allowed
        if bad:
            raise HTTPException(status_code=422, detail=f"invalid seniority: {sorted(bad)}")
    filters = SearchFilters(
        country=country.upper() if country else None,
        remote=remote,
        seniority=seniority,  # type: ignore[arg-type]
        location_contains=location,
        posted_within_days=posted_within_days,
    )
    return search(q, filters=filters, k=k, mode=mode, with_debug=debug)


@app.get("/jobs/{job_id}", response_model=JobDetail)
def get_job(job_id: str) -> JobDetail:
    with connection() as conn:
        row = conn.execute("select * from jobs where id = %s", (job_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="job not found")
    return JobDetail(
        id=row["id"],
        source=row["source"],
        external_id=row["external_id"],
        title=row["title"],
        company=row["company"],
        location=row["location"],
        country=row["country"],
        remote=row["remote"],
        seniority=row["seniority"],
        skills=row["skills"] or [],
        description=row["description"],
        url=row["url"],
        posted_at=row["posted_at"],
        status=row["status"],
        content_hash=row["content_hash"],
        first_seen=row["first_seen"],
        last_seen=row["last_seen"],
    )


@app.get("/stats")
def stats() -> dict:
    with connection() as conn:
        totals = conn.execute(
            """
            select count(*) as jobs,
                   count(embedding) as embedded,
                   count(*) filter (where status = 'open') as open_jobs,
                   count(*) filter (where country = 'IN') as india_jobs,
                   count(*) filter (where remote) as remote_jobs,
                   count(*) filter (where seniority in ('intern','entry')) as early_career
            from jobs
            """
        ).fetchone()
        by_source = conn.execute(
            "select source, count(*) as n from jobs group by source order by n desc"
        ).fetchall()
        by_seniority = conn.execute(
            "select seniority, count(*) as n from jobs group by seniority order by n desc"
        ).fetchall()
    return {
        "totals": totals,
        "by_source": by_source,
        "by_seniority": by_seniority,
    }
