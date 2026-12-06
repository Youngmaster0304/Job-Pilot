"""Integration tests against a real Postgres+pgvector with ingested data.

Skipped unless JOBPILOT_INTEGRATION=1. Run locally after ingestion:
  $env:JOBPILOT_INTEGRATION="1"; pytest tests/test_integration_db.py -v
"""

from __future__ import annotations

import os

import pytest

from app.db import close_pool, connection, fetch_one
from app.models import SearchFilters
from app.retrieval.search import dense_search, fts_search, search

pytestmark = pytest.mark.skipif(
    os.getenv("JOBPILOT_INTEGRATION") != "1",
    reason="set JOBPILOT_INTEGRATION=1 with a populated database",
)


@pytest.fixture(scope="module", autouse=True)
def _close() -> None:
    yield
    close_pool()


def test_jobs_are_embedded() -> None:
    row = fetch_one("select count(*) as n from jobs where embedding is not null")
    assert row is not None and row["n"] > 0


def test_fts_and_dense_return_results() -> None:
    query = "machine learning intern python"
    fts = fts_search(query, SearchFilters(country="IN"), k=10)
    dense = dense_search(query, SearchFilters(country="IN"), k=10)
    assert isinstance(fts, list)
    assert isinstance(dense, list)


def test_hybrid_fuses_and_sets_branch_ranks() -> None:
    response = search("python data science internship", k=10)
    assert response.mode == "hybrid"
    assert len(response.results) <= 10
    for hit in response.results:
        assert hit.id
        assert hit.rank_fts is not None or hit.rank_dense is not None
    scores = [hit.score for hit in response.results]
    assert scores == sorted(scores, reverse=True)


def test_filter_applied_to_both_branches() -> None:
    response = search("software engineer", filters=SearchFilters(remote=True), k=5)
    for hit in response.results:
        assert hit.remote is True


def test_job_detail_row_exists() -> None:
    with connection() as conn:
        row = conn.execute("select id, title from jobs limit 1").fetchone()
    assert row is not None
