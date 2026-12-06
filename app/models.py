"""Pydantic domain models shared by ingestion, retrieval and the API."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl

Seniority = Literal["intern", "entry", "mid", "senior", "unknown"]
JobStatus = Literal["open", "closed"]


class Job(BaseModel):
    """Normalized job posting."""

    id: str
    source: str
    external_id: str
    title: str
    company: str
    location: str | None = None
    country: str | None = None
    remote: bool = False
    seniority: Seniority = "unknown"
    skills: list[str] = Field(default_factory=list)
    description: str
    url: str
    posted_at: datetime | None = None
    status: JobStatus = "open"
    content_hash: str


class JobHit(BaseModel):
    id: str
    title: str
    company: str
    location: str | None = None
    country: str | None = None
    remote: bool = False
    seniority: Seniority = "unknown"
    skills: list[str] = Field(default_factory=list)
    url: str
    posted_at: datetime | None = None
    snippet: str = ""
    score: float = 0.0
    # Debug ranks per retrieval branch (1-based), None when the branch missed it.
    rank_fts: int | None = None
    rank_dense: int | None = None


class SearchFilters(BaseModel):
    country: str | None = None
    remote: bool | None = None
    seniority: list[Seniority] | None = None
    location_contains: str | None = None
    posted_within_days: int | None = Field(default=None, ge=1, le=365)
    include_closed: bool = False


class SearchResponse(BaseModel):
    query: str
    k: int
    total: int
    took_ms: float
    results: list[JobHit]
    mode: Literal["hybrid", "fts", "dense"] = "hybrid"


class JobDetail(Job):
    description: str
    first_seen: datetime | None = None
    last_seen: datetime | None = None


class IngestStats(BaseModel):
    source: str
    fetched: int = 0
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    skipped: int = 0
    errors: int = 0
    notes: str = ""


class ParsedResume(BaseModel):
    contact: list[str] = Field(default_factory=list)
    title: str = ""
    sections: dict[str, list[str]] = Field(default_factory=dict)
    section_order: list[str] = Field(default_factory=list)
    raw_text: str = ""


class ResumeAnalysis(BaseModel):
    score: int = 0
    skill_coverage: float = 0.0
    keyword_coverage: float = 0.0
    jd_seniority: Seniority = "unknown"
    resume_skills: list[str] = Field(default_factory=list)
    jd_skills: list[str] = Field(default_factory=list)
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    keywords_matched: list[str] = Field(default_factory=list)
    keywords_missing: list[str] = Field(default_factory=list)
    advice: list[str] = Field(default_factory=list)


class BulletRewrite(BaseModel):
    section: str
    original: str
    revised: str
    reason: str = ""
    supported: bool = True


class TailorResponse(BaseModel):
    analysis_before: ResumeAnalysis
    analysis_after: ResumeAnalysis
    summary: str = ""
    rewrites: list[BulletRewrite] = Field(default_factory=list)
    unsupported_claims: list[str] = Field(default_factory=list)
    final_text: str = ""
    provider: str = ""
    model: str = ""


class ResumeAnalyzeRequest(BaseModel):
    resume_text: str = Field(min_length=50, max_length=80_000)
    jd_text: str = Field(min_length=30, max_length=40_000)
