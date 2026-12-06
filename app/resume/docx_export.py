"""Render a tailored resume to DOCX (clean single-column ATS-friendly layout)."""

from __future__ import annotations

from pathlib import Path

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor

from app.models import ParsedResume, TailorResponse
from app.resume.extract import is_bullet, strip_bullet
from app.resume.tailor import _normalize_line


def _set_margins(document: docx.Document) -> None:
    for section in document.sections:
        section.top_margin = Inches(0.6)
        section.bottom_margin = Inches(0.6)
        section.left_margin = Inches(0.7)
        section.right_margin = Inches(0.7)


def _add_heading(document: docx.Document, text: str) -> None:
    paragraph = document.add_paragraph()
    run = paragraph.add_run(text.upper())
    run.bold = True
    run.font.size = Pt(11)
    run.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
    paragraph.paragraph_format.space_before = Pt(8)
    paragraph.paragraph_format.space_after = Pt(3)


def _add_body(document: docx.Document, text: str, bullet: bool = False) -> None:
    paragraph = document.add_paragraph(style="List Bullet" if bullet else None)
    run = paragraph.add_run(text)
    run.font.name = "Calibri"
    run.font.size = Pt(10.5)
    paragraph.paragraph_format.space_after = Pt(1)


def write_docx(parsed: ParsedResume, tailored: TailorResponse, path: str | Path) -> Path:
    document = docx.Document()
    _set_margins(document)
    style = document.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)

    if parsed.contact:
        name = document.add_paragraph()
        name.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = name.add_run(parsed.contact[0])
        run.bold = True
        run.font.size = Pt(20)
        for line in parsed.contact[1:]:
            contact = document.add_paragraph()
            contact.alignment = WD_ALIGN_PARAGRAPH.CENTER
            c_run = contact.add_run(line)
            c_run.font.size = Pt(9.5)
            c_run.font.color.rgb = RGBColor(0x44, 0x44, 0x44)
            contact.paragraph_format.space_after = Pt(0)

    # Reuse the same rewrite map as the text version so DOCX and text agree.
    rewrites = {
        (rw.section, _normalize_line(rw.original)): rw
        for rw in tailored.rewrites
        if rw.supported
    }
    order = list(parsed.section_order)
    if tailored.summary and "summary" not in order:
        order = ["summary", *order]

    for section in order:
        if section == "summary" and tailored.summary:
            _add_heading(document, "Summary")
            _add_body(document, tailored.summary)
            continue
        lines = parsed.sections.get(section, [])
        if not lines:
            continue
        _add_heading(document, section)
        for line in lines:
            text = strip_bullet(line).strip()
            if not text:
                continue
            replacement = rewrites.get((section, _normalize_line(line)))
            if replacement:
                text = replacement.revised
            _add_body(document, text, bullet=is_bullet(line))

    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    document.save(str(output))
    return output
