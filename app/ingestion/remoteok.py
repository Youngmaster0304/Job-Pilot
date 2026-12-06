"""RemoteOK public JSON feed. No auth; first element is a legal notice.

https://remoteok.com/api
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.ingestion.base import PoliteClient, RawJob
from app.logging import get_logger, log_event

logger = get_logger("jobpilot.ingest.remoteok")
BASE = "https://remoteok.com/api"


def _parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def parse_item(item: dict[str, Any]) -> RawJob | None:
    job_id = item.get("id")
    title = (item.get("position") or "").strip()
    company = (item.get("company") or "").strip()
    url = (item.get("url") or item.get("apply_url") or "").strip()
    if not (job_id and title and company and url):
        return None
    return RawJob(
        source="remoteok",
        external_id=str(job_id),
        title=title,
        company=company,
        description_raw=str(item.get("description") or ""),
        url=url,
        location=(item.get("location") or "Remote").strip() or "Remote",
        posted_at=_parse_dt(item.get("date")),
        remote_hint=True,
        extra={"tags": item.get("tags")},
    )


def fetch(client: PoliteClient) -> list[RawJob]:
    data = client.get_json(BASE)
    out = [job for item in data if isinstance(item, dict) and (job := parse_item(item))]
    log_event(logger, "source_fetched", source="remoteok", jobs=len(out))
    return out
