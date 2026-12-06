"""Himalayas public job-board API. No auth.

https://himalayas.app/jobs/api?limit=100
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.ingestion.base import PoliteClient, RawJob
from app.logging import get_logger, log_event

logger = get_logger("jobpilot.ingest.himalayas")
BASE = "https://himalayas.app/jobs/api"
LIMIT = 100


def _parse_dt(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        # Himalayas uses epoch seconds for pubDate.
        return datetime.fromtimestamp(float(value), tz=timezone.utc)
    text = str(value)
    if text.isdigit():
        return datetime.fromtimestamp(float(text), tz=timezone.utc)
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def parse_item(item: dict[str, Any]) -> RawJob | None:
    job_id = item.get("guid") or item.get("id")
    title = (item.get("title") or "").strip()
    company = (item.get("companyName") or "").strip()
    url = (item.get("applicationLink") or item.get("guid") or "").strip()
    if not (job_id and title and company and url.startswith("http")):
        return None
    restrictions = item.get("locationRestrictions") or []
    location = ", ".join(str(x) for x in restrictions if x) or "Remote"
    seniority = item.get("seniority") or []
    return RawJob(
        source="himalayas",
        external_id=str(job_id),
        title=title,
        company=company,
        description_raw=str(item.get("description") or ""),
        url=url,
        location=location,
        posted_at=_parse_dt(item.get("pubDate")),
        remote_hint=True,
        employment_type=item.get("employmentType"),
        extra={"seniority_hint": seniority, "categories": item.get("categories")},
    )


def fetch(client: PoliteClient) -> list[RawJob]:
    data = client.get_json(BASE, params={"limit": LIMIT})
    out = [job for item in data.get("jobs", []) if (job := parse_item(item))]
    log_event(logger, "source_fetched", source="himalayas", jobs=len(out))
    return out
