"""Remotive public remote-jobs API. No auth, attribution requested.

https://remotive.com/api/remote-jobs
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.ingestion.base import PoliteClient, RawJob
from app.logging import get_logger, log_event

logger = get_logger("jobpilot.ingest.remotive")
BASE = "https://remotive.com/api/remote-jobs"
LIMIT = 200


def _parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def parse_item(item: dict[str, Any]) -> RawJob | None:
    job_id = item.get("id")
    title = (item.get("title") or "").strip()
    company = (item.get("company_name") or "").strip()
    url = (item.get("url") or "").strip()
    if not (job_id and title and company and url):
        return None
    return RawJob(
        source="remotive",
        external_id=str(job_id),
        title=title,
        company=company,
        description_raw=str(item.get("description") or ""),
        url=url,
        location=(item.get("candidate_required_location") or "Remote").strip() or "Remote",
        posted_at=_parse_dt(item.get("publication_date")),
        remote_hint=True,
        employment_type=item.get("job_type"),
        extra={"category": item.get("category"), "tags": item.get("tags")},
    )


def fetch(client: PoliteClient) -> list[RawJob]:
    data = client.get_json(BASE, params={"limit": LIMIT})
    out = [job for item in data.get("jobs", []) if (job := parse_item(item))]
    log_event(logger, "source_fetched", source="remotive", jobs=len(out))
    return out
