"""Normalize source-shaped postings into the canonical Job schema."""

from __future__ import annotations

from datetime import datetime, timezone

from app.ingestion.base import RawJob
from app.models import Job
from app.text import (
    content_hash,
    detect_country,
    detect_remote,
    extract_skills,
    infer_seniority,
    normalize_ws,
    strip_html,
)

MAX_DESCRIPTION_CHARS = 12_000
MAX_RAW_HTML_CHARS = 60_000
MIN_DESCRIPTION_CHARS = 80

BAD_COMPANIES = {"unknown", "n/a", "na", "", "-"}


def normalize(raw: RawJob) -> Job | None:
    """Return None when a posting is unusable (no title/description/url)."""
    title = normalize_ws(raw.title)[:300]
    if not title:
        return None

    # Bound HTML parsing cost: descriptions are truncated to 12k chars anyway.
    description = strip_html(raw.description_raw[:MAX_RAW_HTML_CHARS])[:MAX_DESCRIPTION_CHARS]
    if len(description) < MIN_DESCRIPTION_CHARS:
        return None

    company = normalize_ws(strip_html(raw.company))[:200]
    if company.lower() in BAD_COMPANIES:
        return None

    url = (raw.url or "").strip()
    if not url.startswith("http"):
        return None

    location = normalize_ws(raw.location or "")[:300] or None
    remote = raw.remote_hint if raw.remote_hint is not None else detect_remote(location, description, title)
    country = detect_country(location, remote, description)
    seniority = infer_seniority(title, description)
    skills = extract_skills(f"{title}\n{description}", limit=30)

    posted_at = raw.posted_at
    if posted_at is not None and posted_at.tzinfo is None:
        posted_at = posted_at.replace(tzinfo=timezone.utc)

    return Job(
        id=f"{raw.source}:{raw.external_id}",
        source=raw.source,
        external_id=str(raw.external_id),
        title=title,
        company=company,
        location=location,
        country=country,
        remote=remote,
        seniority=seniority,  # type: ignore[arg-type]
        skills=skills,
        description=description,
        url=url,
        posted_at=posted_at,
        status="open",
        content_hash=content_hash(title, company, description),
    )


def normalize_many(raws: list[RawJob]) -> tuple[list[Job], int]:
    """Normalize and de-duplicate by id (last write wins). Returns (jobs, skipped)."""
    by_id: dict[str, Job] = {}
    skipped = 0
    for raw in raws:
        job = normalize(raw)
        if job is None:
            skipped += 1
            continue
        by_id[job.id] = job
    return list(by_id.values()), skipped
