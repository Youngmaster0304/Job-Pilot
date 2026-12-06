"""Test fixtures shaped like the real public APIs (trimmed to parser essentials)."""

from __future__ import annotations

GREENHOUSE_JOBS = {
    "jobs": [
        {
            "id": 5100123,
            "title": "Machine Learning Intern",
            "updated_at": "2026-11-28T10:12:00-05:00",
            "first_published": "2026-11-20T09:00:00-05:00",
            "absolute_url": "https://boards.greenhouse.io/example/jobs/5100123",
            "location": {"name": "Bengaluru, India"},
            "content": "&lt;p&gt;Build &lt;b&gt;PyTorch&lt;/b&gt; models for a recommendation system.&lt;/p&gt;&lt;p&gt;You will write Python, SQL and Docker pipelines, evaluate models and ship features with the ML team.&lt;/p&gt;",
        },
        {
            "id": 5100124,
            "title": "Senior Staff Engineer, Infrastructure",
            "updated_at": "2026-11-29T10:12:00-05:00",
            "absolute_url": "https://boards.greenhouse.io/example/jobs/5100124",
            "location": {"name": "San Francisco, CA"},
            "content": "&lt;p&gt;Own distributed systems and Kubernetes infrastructure. Go and Terraform. 8+ years of production experience required.&lt;/p&gt;",
        },
    ]
}

LEVER_POSTINGS = [
    {
        "id": "abc-123",
        "text": "Data Science Intern",
        "categories": {"location": "Remote - India", "team": "Data", "commitment": "Internship"},
        "descriptionPlain": "Work on NLP and pandas pipelines with the data team. Python and SQL required; you will build evaluation scripts and report results weekly.",
        "hostedUrl": "https://jobs.lever.co/example/abc-123",
        "createdAt": 1730000000000,
    }
]

ASHBY_JOBS = {
    "jobs": [
        {
            "id": "ashby-1",
            "title": "AI Engineer (New Grad)",
            "location": "Hyderabad, India",
            "secondaryLocations": [],
            "department": "AI",
            "employmentType": "FullTime",
            "descriptionPlain": "Ship RAG systems with Python and vector databases. Work with senior engineers on retrieval quality, prompt design and evaluation.",
            "jobUrl": "https://jobs.ashbyhq.com/example/ashby-1",
            "publishedAt": "2026-11-25T12:00:00.000Z",
            "isRemote": False,
        }
    ]
}

HN_STORY = {"objectID": "45000000", "title": "Ask HN: Who is hiring? (December 2026)"}

HN_ITEM = {
    "children": [
        {
            "id": 45000001,
            "created_at": "2026-12-01T10:00:00Z",
            "text": (
                "Acme AI | ML Engineer Intern | Bangalore, India | Remote ok | "
                "<p>We build RAG systems with Python, PyTorch and pgvector. "
                "Great for final-year students.</p>"
            ),
        },
        {
            "id": 45000002,
            "created_at": "2026-12-01T11:00:00Z",
            "text": "<p>Just a reply with no hiring info but enough characters to pass the length filter.</p>",
        },
    ]
}
