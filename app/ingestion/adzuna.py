"""Adzuna jobs API (free tier). Endpoint requires app_id + app_key.

https://api.adzuna.com/v1/api/jobs/{country}/search/{page}
Free tier is rate-limited (~250 calls/day historically); we paginate a small
number of pages across a few targeted queries and log usage.
If keys are absent the connector is skipped, never faked.
"""

from __future__ import annotations

from datetime import datetime

from app.config import get_settings
from app.ingestion.base import PoliteClient, RawJob
from app.logging import get_logger, log_event

logger = get_logger("jobpilot.ingest.adzuna")
BASE = "https://api.adzuna.com/v1/api/jobs"

QUERIES = (
    "machine learning internship",
    "data science internship",
    "software engineer fresher",
    "ai engineer",
    "python developer",
    "data analyst",
)


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def fetch(client: PoliteClient, pages: int | None = None) -> list[RawJob]:
    settings = get_settings()
    if not (settings.adzuna_app_id and settings.adzuna_app_key):
        log_event(logger, "adzuna_skipped_no_keys", level=30)
        return []
    pages = pages or settings.adzuna_pages
    country = settings.adzuna_country
    out: list[RawJob] = []
    seen: set[str] = set()
    for query in QUERIES:
        for page in range(1, pages + 1):
            params = {
                "app_id": settings.adzuna_app_id,
                "app_key": settings.adzuna_app_key,
                "results_per_page": settings.adzuna_results_per_page,
                "what": query,
                "content-type": "application/json",
            }
            try:
                data = client.get_json(f"{BASE}/{country}/search/{page}", params=params)
            except Exception as exc:
                log_event(logger, "adzuna_page_failed", level=30, query=query, page=page, error=str(exc)[:200])
                break
            results = data.get("results", [])
            for item in results:
                ext = str(item.get("id"))
                if ext in seen:
                    continue
                seen.add(ext)
                location = (item.get("location") or {}).get("display_name")
                out.append(
                    RawJob(
                        source="adzuna",
                        external_id=ext,
                        title=(item.get("title") or "").strip(),
                        company=((item.get("company") or {}).get("display_name") or "Unknown").strip(),
                        description_raw=item.get("description") or "",
                        url=item.get("redirect_url") or "",
                        location=location,
                        posted_at=_parse_dt(item.get("created")),
                        extra={"query": query, "adzuna_category": (item.get("category") or {}).get("label")},
                    )
                )
            if len(results) < settings.adzuna_results_per_page:
                break
    log_event(logger, "adzuna_fetched", jobs=len(out), queries=len(QUERIES), pages=pages)
    return out
