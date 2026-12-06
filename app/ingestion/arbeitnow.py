"""Arbeitnow public job-board API (Europe-heavy, some remote). No auth.

https://www.arbeitnow.com/api/job-board-api
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.ingestion.base import PoliteClient, RawJob
from app.logging import get_logger, log_event

logger = get_logger("jobpilot.ingest.arbeitnow")
BASE = "https://www.arbeitnow.com/api/job-board-api"
PAGES = 2


def _parse_dt(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)) or str(value).isdigit():
        return datetime.fromtimestamp(float(value), tz=timezone.utc)
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def parse_item(item: dict[str, Any]) -> RawJob | None:
    job_id = item.get("slug")
    title = (item.get("title") or "").strip()
    company = (item.get("company_name") or "").strip()
    url = (item.get("url") or "").strip()
    if not (job_id and title and company and url):
        return None
    return RawJob(
        source="arbeitnow",
        external_id=str(job_id),
        title=title,
        company=company,
        description_raw=str(item.get("description") or ""),
        url=url,
        location=(item.get("location") or "").strip() or None,
        posted_at=_parse_dt(item.get("created_at")),
        remote_hint=bool(item.get("remote")),
        extra={"tags": item.get("tags"), "job_types": item.get("job_types")},
    )


def fetch(client: PoliteClient) -> list[RawJob]:
    out: list[RawJob] = []
    for page in range(1, PAGES + 1):
        data = client.get_json(BASE, params={"page": page})
        batch = [job for item in data.get("data", []) if (job := parse_item(item))]
        out.extend(batch)
        if len(data.get("data", [])) == 0:
            break
    log_event(logger, "source_fetched", source="arbeitnow", jobs=len(out))
    return out
