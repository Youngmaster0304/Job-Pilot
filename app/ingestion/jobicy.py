"""Jobicy public remote-jobs API. No auth.

https://jobicy.com/api/v2/remote-jobs?count=50
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.ingestion.base import PoliteClient, RawJob
from app.logging import get_logger, log_event

logger = get_logger("jobpilot.ingest.jobicy")
BASE = "https://jobicy.com/api/v2/remote-jobs"
COUNT = 50


def _parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def parse_item(item: dict[str, Any]) -> RawJob | None:
    job_id = item.get("id")
    title = (item.get("jobTitle") or "").strip()
    company = (item.get("companyName") or "").strip()
    url = (item.get("url") or "").strip()
    if not (job_id and title and company and url):
        return None
    return RawJob(
        source="jobicy",
        external_id=str(job_id),
        title=title,
        company=company,
        description_raw=str(item.get("jobDescription") or ""),
        url=url,
        location=(item.get("jobGeo") or "Remote").strip() or "Remote",
        posted_at=_parse_dt(item.get("pubDate")),
        remote_hint=True,
        employment_type=", ".join(item.get("jobType") or []) or None,
        extra={"level": item.get("jobLevel"), "industry": item.get("jobIndustry")},
    )


def fetch(client: PoliteClient) -> list[RawJob]:
    data = client.get_json(BASE, params={"count": COUNT})
    out = [job for item in data.get("jobs", []) if (job := parse_item(item))]
    log_event(logger, "source_fetched", source="jobicy", jobs=len(out))
    return out
