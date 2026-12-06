"""SmartRecruiters public postings API (no auth).

Two calls per company: a paginated list of postings, then one detail call per
posting that has not been filtered out. Detail calls are deliberately limited
and rate-limited: the free endpoint is public but we stay polite.

https://api.smartrecruiters.com/v1/companies/{company}/postings
"""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any

from app.ingestion.base import PoliteClient, RawJob
from app.logging import get_logger, log_event

logger = get_logger("jobpilot.ingest.smartrecruiters")
BASE = "https://api.smartrecruiters.com/v1/companies"

# Verified live 2026-12-06; identifiers are case-sensitive.
COMPANIES: tuple[tuple[str, str], ...] = (
    ("Swiggy", "Swiggy"),
    ("Freshworks", "Freshworks"),
    ("DeliveryHero", "Delivery Hero"),
    ("Unacademy", "Unacademy"),
    ("Upstox", "Upstox"),
    ("Cars24", "Cars24"),
    ("NoBroker", "NoBroker"),
)

PAGE_SIZE = 100
MAX_PAGES = 10
MAX_DETAILS_PER_COMPANY = 260
DETAIL_WORKERS = 6

TECH_MARKERS = (
    "engineer", "developer", "software", "data", "machine learning", "ml",
    "ai", "artificial intelligence", "scientist", "analyst", "backend",
    "frontend", "full stack", "fullstack", "devops", "platform", "cloud",
    "security", "architect", "qa", "sre", "mobile", "android", "ios",
    "python", "java", "golang", "rust", "intern", "graduate", "fresher",
    "junior", "associate", "trainee", "product manager", "program manager",
)

INDIA_HINTS = ("india", "bengaluru", "bangalore", "hyderabad", "pune", "chennai",
               "mumbai", "delhi", "noida", "gurgaon", "gurugram", "kolkata")


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _is_relevant(item: dict[str, Any]) -> bool:
    title = (item.get("name") or "").lower()
    location = item.get("location") or {}
    full = f"{location.get('fullLocation') or ''} {location.get('city') or ''}".lower()
    if any(h in full for h in INDIA_HINTS):
        return True
    return any(m in title for m in TECH_MARKERS)


def _sections_to_text(job_ad: dict[str, Any]) -> str:
    sections = (job_ad or {}).get("sections") or {}
    parts: list[str] = []
    for key in ("companyDescription", "jobDescription", "qualifications", "additionalInformation"):
        block = sections.get(key) or {}
        text = block.get("text") or ""
        title = block.get("title") or ""
        if text:
            parts.append(f"<h3>{title}</h3>{text}" if title else text)
    return "\n".join(parts)


def _list_postings(client: PoliteClient, company: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for page in range(MAX_PAGES):
        data = client.get_json(
            f"{BASE}/{company}/postings",
            params={"limit": PAGE_SIZE, "offset": page * PAGE_SIZE},
        )
        batch = data.get("content") or []
        out.extend(batch)
        total = int(data.get("totalFound") or 0)
        if len(batch) < PAGE_SIZE or len(out) >= total:
            break
    return out


def fetch(client: PoliteClient) -> list[RawJob]:
    jobs: list[RawJob] = []
    for identifier, display in COMPANIES:
        try:
            postings = _list_postings(client, identifier)
        except Exception as exc:  # noqa: BLE001 - one company must not kill the source
            log_event(logger, "source_failed", level=30, source=f"smartrecruiters:{identifier}",
                      error=str(exc)[:200])
            continue

        relevant = [p for p in postings if _is_relevant(p)][:MAX_DETAILS_PER_COMPANY]
        detail_urls = [
            f"{BASE}/{identifier}/postings/{item['id']}"
            for item in relevant
            if item.get("id")
        ]
        details = client.get_json_many(detail_urls, workers=DETAIL_WORKERS)
        kept = 0
        for item, detail in zip(
            [p for p in relevant if p.get("id")], details, strict=False
        ):
            if not isinstance(detail, dict):
                continue
            description = _sections_to_text(detail.get("jobAd") or {})
            if len(description) < 200:
                continue
            location = detail.get("location") or item.get("location") or {}
            url = detail.get("postingUrl") or detail.get("applyUrl") or ""
            if not url:
                continue
            jobs.append(
                RawJob(
                    source="smartrecruiters",
                    external_id=f"{identifier}:{item.get('id')}",
                    title=(detail.get("name") or item.get("name") or "").strip(),
                    company=(detail.get("company") or {}).get("name") or display,
                    description_raw=description,
                    url=url,
                    location=location.get("fullLocation")
                    or ", ".join(p for p in (location.get("city"), location.get("country")) if p),
                    posted_at=_parse_dt(detail.get("releasedDate") or item.get("releasedDate")),
                    remote_hint=location.get("remote"),
                    employment_type=(detail.get("typeOfEmployment") or {}).get("label"),
                    extra={"company": identifier, "function": detail.get("function")},
                )
            )
            kept += 1
        log_event(
            logger,
            "source_fetched",
            source=f"smartrecruiters:{identifier}",
            listed=len(postings),
            relevant=len(relevant),
            kept=kept,
        )
    return jobs
