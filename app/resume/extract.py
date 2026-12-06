"""Resume file extraction and light section parsing."""

from __future__ import annotations

import re
from pathlib import Path

from app.models import ParsedResume

HEADINGS: dict[str, tuple[str, ...]] = {
    "summary": (
        "summary",
        "professional summary",
        "profile",
        "objective",
        "career objective",
        "about",
        "about me",
    ),
    "experience": (
        "experience",
        "work experience",
        "professional experience",
        "employment",
        "employment history",
        "internships",
        "internship experience",
    ),
    "education": ("education", "academic background", "academics"),
    "skills": ("skills", "technical skills", "core competencies", "technologies"),
    "projects": ("projects", "personal projects", "selected projects"),
    "certifications": (
        "certifications",
        "certificates",
        "licenses",
        "awards",
        "achievements",
        "publications",
    ),
}

_HEADING_LOOKUP = {name: key for key, names in HEADINGS.items() for name in names}
_BULLET_RE = re.compile(r"^\s*([-*•●▪◦]|\d+[.)])\s+")


def extract_resume_text(path: str | Path) -> str:
    """Extract plain text from .pdf, .docx, .txt or .md."""
    file_path = Path(path)
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(file_path))
        return "\n".join(page.extract_text() or "" for page in reader.pages).strip()
    if suffix == ".docx":
        import docx

        document = docx.Document(str(file_path))
        lines = [p.text for p in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                lines.append(" | ".join(cell.text for cell in row.cells))
        return "\n".join(lines).strip()
    if suffix in {".txt", ".md", ".rst"}:
        return file_path.read_text(encoding="utf-8", errors="replace").strip()
    raise ValueError(f"unsupported resume format: {suffix or '(none)'}; use pdf, docx, txt or md")


def _is_heading(line: str) -> str | None:
    cleaned = line.strip().strip(":").strip()
    if not cleaned or len(cleaned) > 48:
        return None
    lowered = re.sub(r"\s+", " ", cleaned.lower())
    if lowered in _HEADING_LOOKUP:
        return _HEADING_LOOKUP[lowered]
    # ALL-CAPS short line, e.g. "WORK EXPERIENCE" with extra decoration.
    if cleaned.isupper() and len(cleaned.split()) <= 5 and not any(ch.isdigit() for ch in cleaned):
        return _HEADING_LOOKUP.get(lowered)
    return None


def parse_resume(text: str) -> ParsedResume:
    """Split a resume into contact lines and named sections, preserving order.

    This is deliberately line-based: resumes are visually structured, not
    semantically marked up. Anything unrecognized stays in the current section.
    """
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    lines = [line.rstrip() for line in normalized.split("\n")]

    contact: list[str] = []
    sections: dict[str, list[str]] = {}
    order: list[str] = []
    current: str | None = None
    preamble: list[str] = []

    for line in lines:
        heading = _is_heading(line) if line.strip() else None
        if heading:
            current = heading
            sections.setdefault(heading, [])
            if heading not in order:
                order.append(heading)
            continue
        if current is None:
            preamble.append(line)
        else:
            sections[current].append(line)

    # Everything before the first heading is contact, minus blank noise.
    contact = [line.strip() for line in preamble if line.strip()][:8]
    # Drop trailing blank lines from each section.
    for key in sections:
        while sections[key] and not sections[key][-1].strip():
            sections[key].pop()
        while sections[key] and not sections[key][0].strip():
            sections[key].pop(0)

    if not sections:
        # No headings at all: keep the first lines as contact, rest as content.
        contact = [line.strip() for line in lines if line.strip()][:4]
        rest = lines[len(contact) :]
        sections = {"experience": [line for line in rest if line.strip()]}
        order = ["experience"]

    title = next((line for line in contact if line.strip()), "")
    return ParsedResume(
        contact=contact,
        title=title,
        sections=sections,
        section_order=order,
        raw_text=normalized,
    )


def is_bullet(line: str) -> bool:
    return bool(_BULLET_RE.match(line))


def strip_bullet(line: str) -> str:
    return _BULLET_RE.sub("", line, count=1).strip()
