"""Ashby public job board API.

Endpoint: https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true
Public, unauthenticated.
"""

from __future__ import annotations

from datetime import datetime

from app.ingestion.base import PoliteClient, RawJob
from app.logging import get_logger, log_event

logger = get_logger("jobpilot.ingest.ashby")
BASE = "https://api.ashbyhq.com/posting-api/job-board"


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def fetch_board(client: PoliteClient, token: str, company_name: str) -> list[RawJob]:
    data = client.get_json(f"{BASE}/{token}", params={"includeCompensation": "true"})
    jobs: list[RawJob] = []
    for item in data.get("jobs", []):
        secondary = item.get("secondaryLocations") or []
        loc_parts = [item.get("location") or ""] + [
            str(s.get("location") or "") for s in secondary if isinstance(s, dict)
        ]
        location = " / ".join(p for p in loc_parts if p) or None
        description = (
            item.get("descriptionPlain")
            or item.get("descriptionHtml")
            or item.get("description")  # some boards use a different key
            or ""
        )
        jobs.append(
            RawJob(
                source="ashby",
                external_id=str(item.get("id")),
                title=(item.get("title") or "").strip(),
                company=company_name,
                description_raw=str(description),
                url=item.get("jobUrl") or item.get("applyUrl") or "",
                location=location,
                posted_at=_parse_dt(item.get("publishedAt") or item.get("updatedAt")),
                remote_hint=item.get("isRemote") if isinstance(item.get("isRemote"), bool) else None,
                employment_type=item.get("employmentType"),
                extra={"board": token, "department": item.get("department")},
            )
        )
    return jobs


def fetch(client: PoliteClient, boards: list[dict[str, str]]) -> list[RawJob]:
    out: list[RawJob] = []
    for board in boards:
        token = board["token"]
        name = board.get("name") or token
        try:
            jobs = fetch_board(client, token, name)
            out.extend(jobs)
            log_event(logger, "board_fetched", source="ashby", board=token, jobs=len(jobs))
        except Exception as exc:
            log_event(logger, "board_failed", level=30, source="ashby", board=token, error=str(exc)[:200])
    return out
