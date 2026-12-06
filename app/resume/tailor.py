"""Grounded resume rewriting.

The model may rephrase and re-order facts, never add them. Every rewritten
bullet is checked against the source resume: new numbers, new skills, or a
large unsupported expansion are rejected and reported.
"""

from __future__ import annotations

import re

from app.llm.gateway import Gateway
from app.models import BulletRewrite, ParsedResume, TailorResponse
from app.resume.analyze import analyze
from app.resume.extract import is_bullet, parse_resume, strip_bullet
from app.text import extract_skills, normalize_ws

NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?%?")
MAX_RESUME_CHARS = 9000
MAX_JD_CHARS = 4500


class TailorUnavailable(RuntimeError):
    """Raised when no LLM provider can produce a rewrite."""


def _normalize_line(line: str) -> str:
    return re.sub(r"\s+", " ", strip_bullet(line)).strip().lower()


def check_grounding(revised: str, source_text: str, source_skills: set[str]) -> list[str]:
    """Return human-readable violations; empty means the rewrite is supported."""
    issues: list[str] = []
    source_numbers = set(NUMBER_RE.findall(source_text))
    new_numbers = [n for n in NUMBER_RE.findall(revised) if n not in source_numbers]
    if new_numbers:
        issues.append("new number(s) not in resume: " + ", ".join(sorted(set(new_numbers))[:5]))
    new_skills = [s for s in extract_skills(revised, limit=40) if s not in source_skills]
    if new_skills:
        issues.append("new skill(s) not in resume: " + ", ".join(new_skills[:5]))
    return issues


def _apply_rewrites(
    parsed: ParsedResume,
    summary: str,
    rewrites: list[BulletRewrite],
) -> str:
    by_line: dict[tuple[str, str], BulletRewrite] = {}
    for rw in rewrites:
        if rw.supported:
            by_line[(rw.section, _normalize_line(rw.original))] = rw

    blocks: list[str] = []
    if parsed.contact:
        blocks.append("\n".join(parsed.contact))

    order = list(parsed.section_order)
    if summary and "summary" not in order:
        order = ["summary", *order]
    if summary and "summary" in parsed.sections:
        # Keep the original position; content is replaced below.
        pass

    for section in order:
        lines = parsed.sections.get(section, [])
        if section == "summary" and summary:
            blocks.append("SUMMARY\n" + summary)
            continue
        rendered: list[str] = []
        for line in lines:
            key = (section, _normalize_line(line))
            replacement = by_line.get(key)
            if replacement and _normalize_line(replacement.revised) != key[1]:
                prefix = "- " if is_bullet(line) else ""
                rendered.append(prefix + replacement.revised)
            else:
                rendered.append(line)
        heading = section.upper()
        body = "\n".join(rendered).strip()
        if body:
            blocks.append(f"{heading}\n{body}")
        elif section == "summary":
            continue
    return "\n\n".join(blocks).strip()


def _rewrite_prompt(
    resume_text: str,
    jd_text: str,
    summary_hint: str,
    missing_skills: list[str],
    matched_skills: list[str],
) -> str:
    return (
        "You are an ATS resume editor for AI/ML/software internships and entry-level roles. "
        "Rewrite the candidate's resume to match the job description WITHOUT inventing anything.\n"
        "Hard rules:\n"
        "- Never add employers, dates, degrees, metrics, numbers, tools or skills absent from the resume.\n"
        "- You may rephrase, reorder, and use the JD's exact terminology only for work already shown.\n"
        "- Keep each bullet to 1-2 lines and start with a strong verb.\n"
        "- Preserve the candidate's real scope; do not inflate seniority.\n"
        "- `summary` is 2 sentences max and mentions only facts from the resume.\n"
        "- Only rewrite lines that literally exist in the resume; put the exact original text in `original`.\n"
        f"- Skills already evidenced: {', '.join(matched_skills[:20]) or 'none'}.\n"
        f"- JD skills missing from the resume (mention only as gaps, never insert): "
        f"{', '.join(missing_skills[:20]) or 'none'}.\n\n"
        f"Existing summary/objective: {summary_hint or '(none)'}\n\n"
        f"JOB DESCRIPTION:\n{jd_text[:MAX_JD_CHARS]}\n\n"
        f"RESUME:\n{resume_text[:MAX_RESUME_CHARS]}\n\n"
        'Return JSON: {"summary": str, "rewrites": [{"section": str, "original": str, '
        '"revised": str, "reason": str}]}. Use section names from the resume headings.'
    )


def rewrite_resume(
    resume_text: str,
    jd_text: str,
    gateway: Gateway | None = None,
) -> TailorResponse:
    parsed = parse_resume(resume_text)
    before = analyze(resume_text, jd_text)
    summary_hint = " ".join(parsed.sections.get("summary", []))[:800]

    owns_gateway = gateway is None
    gw = gateway or Gateway()
    try:
        data, result = gw.chat_json(
            [
                {
                    "role": "user",
                    "content": _rewrite_prompt(
                        resume_text,
                        jd_text,
                        summary_hint,
                        before.missing_skills,
                        before.matched_skills,
                    ),
                }
            ],
            temperature=0.2,
            max_tokens=2400,
        )
    except Exception as exc:  # noqa: BLE001 - surfaced as a typed error to the caller
        raise TailorUnavailable(str(exc)[:300]) from exc
    finally:
        if owns_gateway:
            gw.close()

    if not isinstance(data, dict):
        raise TailorUnavailable("model returned non-object JSON")

    resume_norm = normalize_ws(resume_text).lower()
    source_skills = set(before.resume_skills)
    unsupported: list[str] = []
    rewrites: list[BulletRewrite] = []

    summary = normalize_ws(str(data.get("summary") or ""))[:1200]
    if summary:
        issues = check_grounding(summary, resume_text, source_skills)
        if issues:
            unsupported.append("summary: " + "; ".join(issues))
            summary = ""

    for item in data.get("rewrites") or []:
        if not isinstance(item, dict):
            continue
        section = str(item.get("section") or "").strip().lower()
        original = normalize_ws(str(item.get("original") or ""))
        revised = normalize_ws(str(item.get("revised") or ""))
        if not (section and original and revised):
            continue
        if _normalize_line(original) not in resume_norm:
            continue  # model hallucinated a source line; cannot ground it
        issues = check_grounding(revised, resume_text, source_skills)
        if len(revised) > max(220, len(original) * 2.2):
            issues.append("expanded far beyond the source line")
        if issues:
            unsupported.append(f"{original[:50]}: " + "; ".join(issues))
            rewrites.append(
                BulletRewrite(
                    section=section,
                    original=original,
                    revised=original,
                    reason="rejected: unsupported claim",
                    supported=False,
                )
            )
            continue
        rewrites.append(
            BulletRewrite(
                section=section,
                original=original,
                revised=revised,
                reason=str(item.get("reason") or "")[:160],
                supported=True,
            )
        )

    final_text = _apply_rewrites(parsed, summary, rewrites)
    after = analyze(final_text, jd_text)
    return TailorResponse(
        analysis_before=before,
        analysis_after=after,
        summary=summary,
        rewrites=rewrites,
        unsupported_claims=unsupported,
        final_text=final_text,
        provider=result.provider,
        model=result.model,
    )
