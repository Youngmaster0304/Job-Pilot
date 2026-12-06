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
