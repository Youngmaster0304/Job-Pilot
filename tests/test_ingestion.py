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


class FakeSmartRecruiters:
    def __init__(self) -> None:
        self.list_calls: list[str] = []

    def get_json(self, url: str, params: dict | None = None) -> object:
        self.list_calls.append(url)
        return {
            "totalFound": 2,
            "content": [
                {
                    "id": "1",
                    "name": "Machine Learning Intern",
                    "releasedDate": "2026-01-02T03:04:05Z",
                    "location": {"city": "Bengaluru", "country": "in",
                                 "fullLocation": "Bengaluru, India", "remote": False},
                },
                {
                    "id": "2",
                    "name": "Regional Sales Manager",
                    "releasedDate": "2026-01-02T03:04:05Z",
                    "location": {"city": "Berlin", "country": "de",
                                 "fullLocation": "Berlin, Germany", "remote": False},
                },
            ],
        }

    def get_json_many(self, urls: list[str], workers: int = 6, skip_errors: bool = True) -> list[object]:
        return [
            {
                "id": "1",
                "name": "Machine Learning Intern",
                "company": {"name": "Swiggy"},
                "releasedDate": "2026-01-02T03:04:05Z",
                "location": {"fullLocation": "Bengaluru, India", "remote": False},
                "postingUrl": "https://jobs.example/1",
                "typeOfEmployment": {"label": "Internship"},
                "jobAd": {"sections": {"jobDescription": {"title": "Job Description",
                                                          "text": "<p>" + "python " * 60 + "</p>"}}},
            },
            None,
        ]


def test_smartrecruiters_filters_and_fetches_details() -> None:
    from app.ingestion import smartrecruiters

    client = FakeSmartRecruiters()
    raws = smartrecruiters.fetch(client)  # type: ignore[arg-type]
    # Only the ML intern passes the relevance filter (India + intern), and the
    # sales role is filtered before the detail call.
    assert len(raws) == len(smartrecruiters.COMPANIES)
    assert raws[0].source == "smartrecruiters"
    assert raws[0].location == "Bengaluru, India"
    assert "python" in raws[0].description_raw
    assert all("Machine%20Learning" not in u for u in client.list_calls)


def test_smartrecruiters_sections_join_and_relevance() -> None:
    from app.ingestion import smartrecruiters

    text = smartrecruiters._sections_to_text(
        {"sections": {"jobDescription": {"title": "Role", "text": "<p>Build</p>"},
                      "qualifications": {"title": "You", "text": "<li>Python</li>"}}}
    )
    assert "Role" in text and "Build" in text and "Python" in text
    assert smartrecruiters._is_relevant({"name": "Data Engineer", "location": {}})
    assert smartrecruiters._is_relevant({"name": "Chef", "location": {"fullLocation": "Pune, India"}})
    assert not smartrecruiters._is_relevant({"name": "Chef", "location": {"fullLocation": "Paris, France"}})

