"""Hacker News "Who is hiring" via the public Algolia API.

Discovery: latest story by author `whoishiring` whose title contains
"Who is hiring", then its comment tree. Parsing is heuristic; only comments with
a recognizable company+role survive, and confidence is recorded in the notes.
Respects the Algolia API and HN's public JSON access (no HTML scraping).
"""

from __future__ import annotations

import html as html_lib
import re
from datetime import datetime

from app.ingestion.base import PoliteClient, RawJob
from app.logging import get_logger, log_event

logger = get_logger("jobpilot.ingest.hn")
ALGOLIA = "https://hn.algolia.com/api/v1"

ROLE_RE = re.compile(
    r"\b(intern|internship|engineer|engineering|developer|scientist|researcher|analyst|"
    r"architect|designer|manager|sde|swe|mle|ml engineer|data engineer|data scientist|"
    r"founding|lead|head of|consultant|specialist)\b",
    re.I,
)
LOCATION_HINTS = (
    "remote",
    "india",
    "bangalore",
    "bengaluru",
    "hyderabad",
    "pune",
    "chennai",
    "mumbai",
    "delhi",
    "noida",
    "gurgaon",
    "gurugram",
    "usa",
    "us",
    "europe",
    "london",
    "berlin",
    "canada",
    "anywhere",
    "global",
)


def _find_story(client: PoliteClient) -> dict | None:
    params = {
        "tags": "story,author_whoishiring",
        "hitsPerPage": "10",
    }
    data = client.get_json(f"{ALGOLIA}/search_by_date", params=params)
    for hit in data.get("hits", []):
        title = (hit.get("title") or "").lower()
        if "who is hiring" in title:
            return hit
    return None


def _clean_comment(raw_html: str) -> str:
    if not raw_html:
        return ""
    # Algolia gives HTML fragments; paragraphs are <p>, entities encoded.
    text = raw_html.replace("<p>", "\n\n").replace("</p>", "\n\n")
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_lib.unescape(text)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    return "\n".join(line for line in lines if line)


def _parse_comment(text: str) -> tuple[str, str, str | None, str]:
    """Return (company, role, location, confidence)."""
    lines = [line for line in text.split("\n") if line]
    if not lines:
        return "", "", None, "none"

    # Format A: "Company | Role | Location | ..."
    for line in lines[:4]:
        if line.count("|") >= 2:
            parts = [p.strip(" -–—") for p in line.split("|")]
            parts = [p for p in parts if p]
            if len(parts) >= 2 and ROLE_RE.search(parts[1]):
                location = None
                for part in parts[2:5]:
                    low = part.lower()
                    if any(h in low for h in LOCATION_HINTS) or len(part) <= 40:
                        location = part
                        break
                return parts[0][:120], parts[1][:160], location, "high"

    # Format B: first line has role, company on the same line before role.
    first = lines[0]
    match = ROLE_RE.search(first)
    if match:
        company = re.split(r"\bis hiring\b|\bis looking\b|[|\-–—:]", first, maxsplit=1, flags=re.I)[0]
        company = company.strip(" -–—:|")[:120]
        role = first[match.start() : match.start() + 120].strip(" -–—:|")
        if company:
            return company, role, None, "medium"

    # Format C: "Company is hiring a Role" anywhere in the first 3 lines.
    joined = " ".join(lines[:3])
    m = re.search(r"([A-Z][\w&.\- ']{1,60}?)\s+is hiring\s+(?:a|an)?\s*([^.,;]{3,120})", joined)
    if m:
        return m.group(1).strip(), m.group(2).strip(), None, "medium"

    return "", "", None, "none"


def fetch(client: PoliteClient, limit_comments: int = 400) -> tuple[list[RawJob], dict[str, int]]:
    story = _find_story(client)
    if not story:
        log_event(logger, "story_not_found", level=30)
        return [], {"parsed_high": 0, "parsed_medium": 0, "skipped": 0}
    story_id = story["objectID"]
    data = client.get_json(f"{ALGOLIA}/items/{story_id}")
    counts = {"parsed_high": 0, "parsed_medium": 0, "skipped": 0}
    jobs: list[RawJob] = []
    for comment in (data.get("children") or [])[:limit_comments]:
        raw = comment.get("text") or ""
        if len(raw) < 60:
            counts["skipped"] += 1
            continue
        text = _clean_comment(raw)
        company, role, location, confidence = _parse_comment(text)
        if confidence == "none" or not company:
            counts["skipped"] += 1
            continue
        counts[f"parsed_{confidence}"] += 1
        posted = None
        if comment.get("created_at"):
            try:
                posted = datetime.fromisoformat(str(comment["created_at"]).replace("Z", "+00:00"))
            except ValueError:
                posted = None
        jobs.append(
            RawJob(
                source="hn",
                external_id=str(comment.get("id")),
                title=role,
                company=company,
                description_raw=text[:8000],
                url=f"https://news.ycombinator.com/item?id={comment.get('id')}",
                location=location,
                posted_at=posted,
                extra={"story_id": story_id, "confidence": confidence},
            )
        )
    log_event(logger, "hn_fetched", story_id=story_id, jobs=len(jobs), **counts)
    return jobs, counts
