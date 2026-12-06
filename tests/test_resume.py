from __future__ import annotations

from pathlib import Path

import docx

from app.llm.gateway import LLMResult
from app.models import BulletRewrite
from app.resume.analyze import analyze
from app.resume.docx_export import write_docx
from app.resume.extract import parse_resume
from app.resume.tailor import _apply_rewrites, check_grounding, rewrite_resume

RESUME = """Abhinav Sharma
Bengaluru, India | abhinav@example.com | github.com/abhinav

SUMMARY
Computer science student who builds Python backends and ML prototypes.

SKILLS
Python, PyTorch, SQL, Docker, Git

EXPERIENCE
Machine Learning Intern, Acme Labs (2025)
- Trained a PyTorch image classifier on 12,000 labelled images
- Built a FastAPI endpoint that served predictions to 3 internal teams

PROJECTS
RAG Notes Search
- Built a retrieval pipeline with Postgres full-text search and embeddings

EDUCATION
B.Tech Computer Science, VIT (2026)
"""

JD = """Machine Learning Intern
Requirements: Python, PyTorch, scikit-learn, SQL, Docker, LLM, RAG.
You will build retrieval pipelines, evaluate models, and ship APIs.
"""


def test_parse_resume_sections_and_contact() -> None:
    parsed = parse_resume(RESUME)
    assert parsed.contact[0] == "Abhinav Sharma"
    assert parsed.section_order == ["summary", "skills", "experience", "projects", "education"]
    assert any("12,000" in line for line in parsed.sections["experience"])
    assert parsed.sections["education"][0].startswith("B.Tech")


def test_analyze_reports_matched_and_missing_skills() -> None:
    result = analyze(RESUME, JD)
    assert {"python", "pytorch", "sql", "docker"}.issubset(set(result.matched_skills))
    assert {"scikit_learn", "llm"}.issubset(set(result.missing_skills))
    # "RAG" appears in the resume's project title, so it is matched, not missing.
    assert "rag" in result.keywords_matched
    assert "evaluate" in result.keywords_missing
    assert 0 <= result.score <= 100
    assert result.advice


def test_grounding_rejects_new_numbers_and_skills() -> None:
    skills = {"python", "pytorch", "sql"}
    assert check_grounding("Trained a PyTorch classifier on 12,000 images", RESUME, skills) == []
    assert check_grounding("Trained a model on 50,000 images", RESUME, skills)
    assert any("new skill" in issue for issue in check_grounding("Built a Kubernetes cluster", RESUME, skills))


def test_apply_rewrites_replaces_only_matching_lines() -> None:
    parsed = parse_resume(RESUME)
    rewrites = [
        BulletRewrite(
            section="experience",
            original="Trained a PyTorch image classifier on 12,000 labelled images",
            revised="Trained and evaluated a PyTorch image classifier on 12,000 labelled images",
            supported=True,
        )
    ]
    text = _apply_rewrites(parsed, "ML intern focused on PyTorch and retrieval.", rewrites)
    assert "Trained and evaluated a PyTorch" in text
    assert "VIT (2026)" in text
    assert "SUMMARY\nML intern focused" in text


class FakeGateway:
    def __init__(self, payload: dict) -> None:
        self.payload = payload
        self.closed = False

    def chat_json(self, messages, **kwargs):  # noqa: ANN001
        return self.payload, LLMResult(text="{}", provider="fake", model="fake-model")

    def close(self) -> None:
        self.closed = True


def test_rewrite_resume_drops_hallucinated_source_and_claims() -> None:
    payload = {
        "summary": "ML intern with PyTorch and retrieval experience.",
        "rewrites": [
            {
                "section": "experience",
                "original": "Trained a PyTorch image classifier on 12,000 labelled images",
                "revised": "Trained a PyTorch image classifier on 12,000 labelled images for production",
                "reason": "mirror JD",
            },
            {
                "section": "experience",
                "original": "Operated a 40-person team",
                "revised": "Led a 40-person team",
                "reason": "hallucinated source",
            },
            {
                "section": "skills",
                "original": "Python, PyTorch, SQL, Docker, Git",
                "revised": "Python, PyTorch, SQL, Docker, Git, Kubernetes",
                "reason": "adds a skill",
            },
        ],
    }
    result = rewrite_resume(RESUME, JD, gateway=FakeGateway(payload))
    assert result.summary.startswith("ML intern")
    assert len([r for r in result.rewrites if r.supported]) == 1
    assert result.unsupported_claims
    assert "Kubernetes" not in result.final_text


def test_write_docx_contains_tailored_text(tmp_path: Path) -> None:
    parsed = parse_resume(RESUME)
    from app.resume.tailor import rewrite_resume as _rewrite

    payload = {
        "summary": "ML intern with PyTorch and retrieval experience.",
        "rewrites": [],
    }
    tailored = _rewrite(RESUME, JD, gateway=FakeGateway(payload))
    out = write_docx(parsed, tailored, tmp_path / "tailored.docx")
    document = docx.Document(str(out))
    text = "\n".join(p.text for p in document.paragraphs)
    assert "Abhinav Sharma" in text
    assert "ML intern with PyTorch" in text
    assert "VIT (2026)" in text
