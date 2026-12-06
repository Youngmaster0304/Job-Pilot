"""Greenhouse public board API.

Docs/endpoint: https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true
Public, unauthenticated. We fetch only boards validated by scripts/validate_boards.py.
"""

from __future__ import annotations

import html
from datetime import datetime

from app.ingestion.base import PoliteClient, RawJob
from app.logging import get_logger, log_event

logger = get_logger("jobpilot.ingest.greenhouse")
BASE = "https://boards-api.greenhouse.io/v1/boards"


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def fetch_board(client: PoliteClient, token: str, company_name: str) -> list[RawJob]:
    data = client.get_json(f"{BASE}/{token}/jobs", params={"content": "true"})
    jobs: list[RawJob] = []
    for item in data.get("jobs", []):
        external_id = str(item.get("id"))
        location = (item.get("location") or {}).get("name")
        content = item.get("content") or ""
        # Greenhouse returns HTML-escaped markup in `content`.
        description = html.unescape(content) if "&lt;" in content else content
        jobs.append(
            RawJob(
                source="greenhouse",
                external_id=external_id,
                title=(item.get("title") or "").strip(),
                company=company_name,
                description_raw=description,
                url=item.get("absolute_url") or "",
                location=location,
                posted_at=_parse_dt(item.get("first_published") or item.get("updated_at")),
                employment_type=None,
                extra={"board": token, "updated_at": item.get("updated_at")},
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
            log_event(logger, "board_fetched", source="greenhouse", board=token, jobs=len(jobs))
        except Exception as exc:  # one bad board must not kill the run
            log_event(logger, "board_failed", level=30, source="greenhouse", board=token, error=str(exc)[:200])
    return out
