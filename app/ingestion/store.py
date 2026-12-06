"""Upsert normalized jobs and record ingestion runs.

Dedupe contract:
- new id                         -> insert
- same id, same content_hash     -> bump last_seen only (no re-embed)
- same id, new content_hash      -> update fields and NULL the embedding so the
                                    embed worker re-embeds only changed rows
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Sequence

from app.db import connection
from app.models import IngestStats, Job
from app.logging import get_logger, log_event

logger = get_logger("jobpilot.store")

_COLUMNS = (
    "id, source, external_id, title, company, location, country, remote, seniority, "
    "skills, description, url, posted_at, status, content_hash"
)

_UPSERT_SQL = f"""
insert into jobs ({_COLUMNS})
values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'open', %s)
on conflict (id) do update set
  title        = excluded.title,
  company      = excluded.company,
  location     = excluded.location,
  country      = excluded.country,
  remote       = excluded.remote,
  seniority    = excluded.seniority,
  skills       = excluded.skills,
  description  = excluded.description,
  url          = excluded.url,
  posted_at    = coalesce(excluded.posted_at, jobs.posted_at),
  status       = 'open',
  content_hash = excluded.content_hash,
  last_seen    = now(),
  embedding    = case
                   when jobs.content_hash = excluded.content_hash then jobs.embedding
                   else null
                 end
"""


def _row(job: Job) -> tuple[Any, ...]:
    return (
        job.id,
        job.source,
        job.external_id,
        job.title,
        job.company,
        job.location,
        job.country,
        job.remote,
        job.seniority,
        job.skills,
        job.description,
        job.url,
        job.posted_at,
        job.content_hash,
    )


def upsert_jobs(jobs: Sequence[Job], conn: Any | None = None) -> IngestStats:
    """Upsert in chunks. Returns counts (source is filled by the caller)."""
    stats = IngestStats(source="")
    if not jobs:
        return stats
    chunk_size = 500
    owned = conn is None
    ctx = connection() if owned else None
    try:
        active = ctx.__enter__() if ctx is not None else conn
        for start in range(0, len(jobs), chunk_size):
            chunk = jobs[start : start + chunk_size]
            ids = [j.id for j in chunk]
            existing = {
                row["id"]: row["content_hash"]
                for row in active.execute(
                    "select id, content_hash from jobs where id = any(%s)", (ids,)
                ).fetchall()
            }
            for job in chunk:
                previous = existing.get(job.id)
                if previous is None:
                    stats.inserted += 1
                elif previous == job.content_hash:
                    stats.unchanged += 1
                else:
                    stats.updated += 1
            # executemany pipelines the round trips; per-row execute was the
            # slowest part of the first full ingest.
            with active.cursor() as cur:
                cur.executemany(_UPSERT_SQL, [_row(job) for job in chunk])
            if owned:
                active.commit()
    finally:
        if ctx is not None:
            ctx.__exit__(None, None, None)
    return stats


def record_run(stats: IngestStats, started_at: datetime, notes: str = "") -> None:
    with connection() as conn:
        conn.execute(
            """
            insert into ingestion_runs
                (source, started_at, finished_at, fetched, inserted, updated, unchanged, skipped, errors, notes)
            values (%s, %s, now(), %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                stats.source,
                started_at,
                stats.fetched,
                stats.inserted,
                stats.updated,
                stats.unchanged,
                stats.skipped,
                stats.errors,
                notes or stats.notes,
            ),
        )
        conn.commit()
    log_event(
        logger,
        "ingestion_run_recorded",
        source=stats.source,
        inserted=stats.inserted,
        updated=stats.updated,
        unchanged=stats.unchanged,
        skipped=stats.skipped,
        fetched=stats.fetched,
    )
