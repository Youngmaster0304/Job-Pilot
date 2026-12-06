"""Parsers + normalization, using trimmed fixtures shaped like the real APIs."""

from __future__ import annotations

from app.ingestion import ashby, greenhouse, hn, lever
from app.ingestion.normalize import normalize, normalize_many
from tests.fixtures.sources import ASHBY_JOBS, GREENHOUSE_JOBS, HN_ITEM, HN_STORY, LEVER_POSTINGS


class FakeClient:
    def __init__(self, responses: dict[str, object]) -> None:
        self.responses = responses
        self.calls: list[str] = []

    def get_json(self, url: str, params: dict | None = None) -> object:
        self.calls.append(url)
        for suffix, payload in self.responses.items():
            if suffix in url:
                return payload
        raise AssertionError(f"unexpected url {url}")


def test_greenhouse_parse_unescapes_html_and_normalizes() -> None:
    client = FakeClient({"jobs": GREENHOUSE_JOBS})
    raws = greenhouse.fetch_board(client, "example", "Example Co")  # type: ignore[arg-type]
    assert len(raws) == 2
    assert "<p>" in raws[0].description_raw
    jobs, skipped = normalize_many(raws)
    assert skipped == 0
    intern = next(j for j in jobs if "Intern" in j.title)
    assert intern.id == "greenhouse:5100123"
    assert intern.company == "Example Co"
    assert intern.country == "IN"
    assert intern.seniority == "intern"
    assert "pytorch" in intern.skills
    assert intern.posted_at is not None and intern.posted_at.tzinfo is not None
    # Multi-word titles still yield a stable hash.
    assert len(intern.content_hash) == 64


def test_lever_parse_epoch_and_location() -> None:
    client = FakeClient({"/example": LEVER_POSTINGS})
    raws = lever.fetch_company(client, "example", "Example")  # type: ignore[arg-type]
    job = normalize(raws[0])
    assert job is not None
    assert job.source == "lever"
    assert job.remote is True
    assert job.country == "IN"
    assert job.seniority == "intern"
    assert job.posted_at is not None


def test_ashby_parse_remote_flag_and_country() -> None:
    client = FakeClient({"/example": ASHBY_JOBS})
    raws = ashby.fetch_board(client, "example", "Example")  # type: ignore[arg-type]
    job = normalize(raws[0])
    assert job is not None
    assert job.source == "ashby"
    assert job.seniority == "entry"
    assert job.country == "IN"
    assert job.remote is False


def test_hn_parses_pipe_format() -> None:
    client = FakeClient({"search_by_date": {"hits": [HN_STORY]}, "items/45000000": HN_ITEM})
    jobs, counts = hn.fetch(client)  # type: ignore[arg-type]
    assert len(jobs) == 1
    assert jobs[0].company == "Acme AI"
    assert "ML Engineer Intern" in jobs[0].title
    assert counts["parsed_high"] == 1
    normalized = normalize(jobs[0])
    assert normalized is not None
    assert normalized.country == "IN"
    assert normalized.seniority == "intern"


def test_normalize_drops_unusable_rows() -> None:
    from app.ingestion.base import RawJob

    base = dict(source="x", external_id="1", company="Co", url="https://x", description_raw="d" * 200)
    assert normalize(RawJob(title="", **base)) is None  # type: ignore[arg-type]
    assert normalize(RawJob(title="Role", **{**base, "description_raw": "short"})) is None  # type: ignore[arg-type]
    assert normalize(RawJob(title="Role", **{**base, "company": "unknown"})) is None  # type: ignore[arg-type]
    assert normalize(RawJob(title="Role", **{**base, "url": "ftp://x"})) is None  # type: ignore[arg-type]


def test_normalize_dedupes_by_id_last_wins() -> None:
    from app.ingestion.base import RawJob

    raw1 = RawJob(
        source="x", external_id="1", title="Intern", company="Co",
        description_raw="python " * 40, url="https://x/1",
    )
    raw2 = RawJob(
        source="x", external_id="1", title="Intern (Updated)", company="Co",
        description_raw="python " * 40, url="https://x/1",
    )
    jobs, _ = normalize_many([raw1, raw2])
    assert len(jobs) == 1
    assert jobs[0].title == "Intern (Updated)"
