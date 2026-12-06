"""Lever public postings API.

Endpoint: https://api.lever.co/v0/postings/{company}?mode=json
Public, unauthenticated. Postings include HTML plus a plain-text description.
"""

from __future__ import annotations

from datetime import datetime, timezone

from app.ingestion.base import PoliteClient, RawJob
from app.logging import get_logger, log_event

logger = get_logger("jobpilot.ingest.lever")
BASE = "https://api.lever.co/v0/postings"


def _parse_epoch_ms(value: object) -> datetime | None:
    if not isinstance(value, (int, float)):
        return None
    try:
        return datetime.fromtimestamp(value / 1000.0, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def fetch_company(client: PoliteClient, token: str, company_name: str) -> list[RawJob]:
    data = client.get_json(f"{BASE}/{token}", params={"mode": "json"})
    if not isinstance(data, list):
        return []
    jobs: list[RawJob] = []
    for item in data:
        categories = item.get("categories") or {}
        description = item.get("descriptionPlain") or item.get("description") or ""
        jobs.append(
            RawJob(
                source="lever",
                external_id=str(item.get("id")),
                title=(item.get("text") or "").strip(),
                company=company_name,
                description_raw=str(description),
                url=item.get("hostedUrl") or "",
                location=categories.get("location"),
                posted_at=_parse_epoch_ms(item.get("createdAt")),
                employment_type=categories.get("commitment"),
                extra={"team": categories.get("team"), "board": token},
            )
        )
    return jobs


def fetch(client: PoliteClient, boards: list[dict[str, str]]) -> list[RawJob]:
    out: list[RawJob] = []
    for board in boards:
        token = board["token"]
        name = board.get("name") or token
        try:
            jobs = fetch_company(client, token, name)
            out.extend(jobs)
            log_event(logger, "board_fetched", source="lever", board=token, jobs=len(jobs))
        except Exception as exc:
            log_event(logger, "board_failed", level=30, source="lever", board=token, error=str(exc)[:200])
    return out
