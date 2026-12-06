"""CLI: tailor a resume to a job description.

Examples:
  python -m app.resume.cli --resume me.pdf --job-id greenhouse:123 --out tailored.docx
  python -m app.resume.cli --resume me.docx --jd-file jd.txt --out tailored.docx
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.db import close_pool, connection
from app.logging import configure_logging, get_logger, log_event
from app.resume.analyze import analyze
from app.resume.docx_export import write_docx
from app.resume.extract import extract_resume_text, parse_resume
from app.resume.tailor import TailorUnavailable, rewrite_resume

logger = get_logger("jobpilot.resume")


def _load_jd(args: argparse.Namespace) -> str:
    if args.jd_text:
        return args.jd_text
    if args.jd_file:
        return Path(args.jd_file).read_text(encoding="utf-8", errors="replace")
    if args.job_id:
        with connection() as conn:
            row = conn.execute(
                "select title, company, description from jobs where id = %s", (args.job_id,)
            ).fetchone()
        if not row:
            raise SystemExit(f"job not found: {args.job_id}")
        return f"{row['title']} at {row['company']}\n\n{row['description']}"
    raise SystemExit("provide one of --job-id, --jd-file or --jd-text")


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    parser = argparse.ArgumentParser(description="Tailor a resume to a job description")
    parser.add_argument("--resume", required=True, help=".pdf, .docx, .txt or .md")
    parser.add_argument("--job-id", help="JobPilot job id, e.g. greenhouse:123")
    parser.add_argument("--jd-file", help="path to a job description text file")
    parser.add_argument("--jd-text", help="raw job description text")
    parser.add_argument("--out", help="output DOCX path")
    parser.add_argument("--text-out", help="output plain-text path")
    parser.add_argument("--json-out", help="write the full result as JSON")
    parser.add_argument("--no-llm", action="store_true", help="analysis only; no rewrite")
    args = parser.parse_args(argv)

    resume_text = extract_resume_text(args.resume)
    if len(resume_text) < 80:
        raise SystemExit("could not extract enough text; is the PDF scanned/image-only?")
    jd_text = _load_jd(args)
    parsed = parse_resume(resume_text)
    before = analyze(resume_text, jd_text)

    payload: dict = {
        "resume_sections": parsed.section_order,
        "resume_skills": before.resume_skills,
        "jd_skills": before.jd_skills,
        "matched_skills": before.matched_skills,
        "missing_skills": before.missing_skills,
        "score_before": before.score,
        "advice": before.advice,
    }

    if args.no_llm:
        print(json.dumps(payload, indent=2))
        close_pool()
        return 0

    try:
        tailored = rewrite_resume(resume_text, jd_text)
    except TailorUnavailable as exc:
        log_event(logger, "tailor_unavailable", level=30, error=str(exc))
        payload["error"] = f"LLM unavailable: {exc}"
        print(json.dumps(payload, indent=2))
        close_pool()
        return 3

    payload.update(
        {
            "score_after": tailored.analysis_after.score,
            "skill_coverage_before": before.skill_coverage,
            "skill_coverage_after": tailored.analysis_after.skill_coverage,
            "keyword_coverage_before": before.keyword_coverage,
            "keyword_coverage_after": tailored.analysis_after.keyword_coverage,
            "summary": tailored.summary,
            "rewrites": [rw.model_dump() for rw in tailored.rewrites],
            "unsupported_claims": tailored.unsupported_claims,
            "provider": tailored.provider,
            "model": tailored.model,
        }
    )

    if args.out:
        payload["docx"] = str(write_docx(parsed, tailored, args.out))
    if args.text_out:
        text_path = Path(args.text_out)
        text_path.write_text(tailored.final_text, encoding="utf-8")
        payload["text"] = str(text_path)
    if args.json_out:
        json_path = Path(args.json_out)
        json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print(json.dumps(payload, indent=2, ensure_ascii=False))
    close_pool()
    return 0


if __name__ == "__main__":
    sys.exit(main())
