"""Entry point: python -m app.ingestion.run --source all

Fetches from public JSON APIs, normalizes, upserts, records ingestion_runs.
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml

from app.config import REPO_ROOT, get_settings
from app.db import init_schema, ping
from app.ingestion import (
    adzuna,
    arbeitnow,
    ashby,
    greenhouse,
    himalayas,
    hn,
    jobicy,
    lever,
    remotive,
    remoteok,
    smartrecruiters,
)
from app.ingestion.base import PoliteClient, RawJob
from app.ingestion.normalize import normalize_many
from app.ingestion.store import record_run, upsert_jobs
from app.logging import configure_logging, get_logger, log_event
from app.models import IngestStats

logger = get_logger("jobpilot.ingest.run")


def load_boards() -> dict[str, list[dict[str, str]]]:
    settings = get_settings()
    path = Path(settings.greenhouse_boards_file)
    if not path.is_absolute():
        path = REPO_ROOT / path
    if not path.exists():
        return {"greenhouse": [], "lever": [], "ashby": []}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {k: data.get(k) or [] for k in ("greenhouse", "lever", "ashby")}


def _fetch_source(source: str, client: PoliteClient, boards: dict[str, list[dict[str, str]]]) -> tuple[list[RawJob], str]:
    notes = ""
    if source == "greenhouse":
        return greenhouse.fetch(client, boards["greenhouse"]), notes
    if source == "lever":
        return lever.fetch(client, boards["lever"]), notes
    if source == "ashby":
        return ashby.fetch(client, boards["ashby"]), notes
    if source == "hn":
        jobs, counts = hn.fetch(client)
        notes = f"hn parse: {counts}"
        return jobs, notes
    if source == "adzuna":
        jobs = adzuna.fetch(client)
        if not jobs:
            notes = "adzuna skipped or returned 0 (keys missing / quota / no results)"
        return jobs, notes
    if source == "remotive":
        return remotive.fetch(client), notes
    if source == "remoteok":
        return remoteok.fetch(client), notes
    if source == "himalayas":
        return himalayas.fetch(client), notes
    if source == "arbeitnow":
        return arbeitnow.fetch(client), notes
    if source == "jobicy":
        return jobicy.fetch(client), notes
    if source == "smartrecruiters":
        return smartrecruiters.fetch(client), notes
    raise ValueError(f"unknown source {source}")


def run(sources: list[str], dry_run: bool = False) -> int:
    configure_logging()
    if not ping():
        logger.error("database unreachable at %s", get_settings().database_url)
        return 2
    init_schema()
    boards = load_boards()
    total = 0
    with PoliteClient() as client:
        for source in sources:
            started = datetime.now(timezone.utc)
            log_event(logger, "source_start", source=source)
            t_fetch = time.perf_counter()
            try:
                raws, notes = _fetch_source(source, client, boards)
            except Exception as exc:
                log_event(logger, "source_failed", level=40, source=source, error=str(exc)[:300])
                record_run(
                    IngestStats(source=source, errors=1),
                    started,
                    notes=f"fetch failed: {exc}"[:500],
                )
                continue
            fetch_s = round(time.perf_counter() - t_fetch, 2)
            t_norm = time.perf_counter()
            jobs, skipped = normalize_many(raws)
            norm_s = round(time.perf_counter() - t_norm, 2)
            if dry_run:
                log_event(
                    logger,
                    "dry_run",
                    source=source,
                    fetched=len(raws),
                    normalized=len(jobs),
                    skipped=skipped,
                    fetch_s=fetch_s,
                    normalize_s=norm_s,
                )
                continue
            t_up = time.perf_counter()
            stats = upsert_jobs(jobs)
            up_s = round(time.perf_counter() - t_up, 2)
            stats.source = source
            stats.fetched = len(raws)
            stats.skipped = skipped
            stats.notes = notes
            record_run(stats, started, notes)
            total += stats.inserted + stats.updated
            log_event(
                logger,
                "source_done",
                source=source,
                fetched=stats.fetched,
                inserted=stats.inserted,
                updated=stats.updated,
                unchanged=stats.unchanged,
                skipped=stats.skipped,
                fetch_s=fetch_s,
                normalize_s=norm_s,
                upsert_s=up_s,
            )
    log_event(logger, "ingest_complete", sources=sources, changed=total)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="JobPilot ingestion")
    parser.add_argument(
        "--source",
        default="all",
        help=(
            "all | greenhouse | lever | ashby | hn | adzuna | remotive | remoteok | "
            "himalayas | arbeitnow | jobicy | smartrecruiters (comma separated ok)"
        ),
    )
    parser.add_argument("--dry-run", action="store_true", help="fetch+normalize, no DB writes")
    args = parser.parse_args(argv)
    known = {
        "greenhouse",
        "lever",
        "ashby",
        "hn",
        "adzuna",
        "remotive",
        "remoteok",
        "himalayas",
        "arbeitnow",
        "jobicy",
        "smartrecruiters",
    }
    if args.source == "all":
        sources = sorted(known)
    else:
        sources = [s.strip() for s in args.source.split(",") if s.strip()]
        unknown = set(sources) - known
        if unknown:
            parser.error(f"unknown sources: {sorted(unknown)}")
    t0 = time.perf_counter()
    code = run(sources, dry_run=args.dry_run)
    log_event(logger, "run_finished", seconds=round(time.perf_counter() - t0, 2), code=code)
    return code


if __name__ == "__main__":
    sys.exit(main())
