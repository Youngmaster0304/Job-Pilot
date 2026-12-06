"""API tests: no live DB or model required (dependencies are monkeypatched)."""

from __future__ import annotations

from fastapi.testclient import TestClient

import app.api.main as api
from app.models import JobHit, SearchResponse

client = TestClient(api.app)


def test_health_ok() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_ready_reports_db_down(monkeypatch) -> None:
    monkeypatch.setattr(api, "ping", lambda: False)
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json()["db"] is False


def test_search_rejects_invalid_seniority() -> None:
    response = client.get("/search", params={"q": "ml intern", "seniority": "wizard"})
    assert response.status_code == 422


def test_search_returns_typed_payload(monkeypatch) -> None:
    hit = JobHit(
        id="greenhouse:1",
        title="ML Intern",
        company="Acme",
        location="Bengaluru",
        country="IN",
        remote=False,
        seniority="intern",
        skills=["python", "pytorch"],
        url="https://example.com/1",
        snippet="Build models",
        score=0.03,
        rank_fts=1,
        rank_dense=2,
    )

    def fake_search(q, filters=None, k=10, mode="hybrid", with_debug=True):  # noqa: ANN001
        assert filters is not None and filters.country == "IN"
        assert filters.location_contains == "Bengaluru"
        return SearchResponse(query=q, k=k, total=1, took_ms=1.2, results=[hit], mode="hybrid")

    monkeypatch.setattr(api, "search", fake_search)
    response = client.get(
        "/search", params={"q": "ml intern", "country": "in", "location": "Bengaluru"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["results"][0]["title"] == "ML Intern"
    assert body["results"][0]["skills"] == ["python", "pytorch"]
    assert response.headers["X-Response-Time-ms"]


def test_locations_returns_countries_and_cities(monkeypatch) -> None:
    class FakeCursor:
        def __init__(self, rows: list[dict]) -> None:
            self.rows = rows

        def fetchall(self) -> list[dict]:
            return self.rows

    class FakeConn:
        def __init__(self) -> None:
            self.calls = 0

        def execute(self, sql: str, params=None):  # noqa: ANN001
            self.calls += 1
            if "country, count(*) as jobs" in sql and "group by 1" in sql:
                return FakeCursor([{"country": "IN", "jobs": 900}, {"country": "US", "jobs": 200}])
            return FakeCursor([{"city": "Bengaluru", "country": "IN", "jobs": 120}])

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(api, "connection", lambda: FakeConn())
    response = client.get("/locations", params={"country": "in"})
    assert response.status_code == 200
    body = response.json()
    assert body["countries"][0] == {"country": "IN", "jobs": 900}
    assert body["cities"][0]["city"] == "Bengaluru"
