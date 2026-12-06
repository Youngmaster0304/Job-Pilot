"""JD/resume matching: skill overlap, keyword coverage, weighted score."""

from __future__ import annotations

import re
from collections import Counter

from app.models import ResumeAnalysis
from app.text import extract_skills, infer_seniority

STOPWORDS = {
    "the", "and", "for", "with", "you", "your", "our", "are", "will", "have", "has", "this",
    "that", "from", "they", "their", "them", "who", "what", "when", "where", "why", "how",
    "all", "any", "can", "may", "must", "should", "would", "could", "not", "but", "its",
    "job", "role", "work", "working", "team", "teams", "company", "candidate", "candidates",
    "experience", "years", "year", "including", "using", "use", "used", "ability", "strong",
    "good", "great", "plus", "preferred", "required", "requirements", "responsibilities",
    "qualifications", "skills", "knowledge", "understanding", "familiarity", "across",
    "about", "into", "more", "most", "other", "such", "than", "then", "there", "these",
    "those", "well", "also", "new", "one", "two", "three", "day", "daily", "help", "make",
    "build", "building", "develop", "developing", "design", "designing", "create", "creating",
    "support", "supporting", "ensure", "ensuring", "provide", "providing", "manage", "managing",
    "collaborate", "collaborating", "write", "writing", "review", "reviews", "code", "coding",
    "product", "products", "customer", "customers", "business", "data", "software", "engineer",
    "engineering", "intern", "internship", "entry", "level", "remote", "india", "indian",
}

_TOKEN_RE = re.compile(r"[a-zA-Z][a-zA-Z0-9+#./-]{2,}")


def _terms(text: str) -> list[str]:
    cleaned = (t.lower().strip(".-/") for t in _TOKEN_RE.findall(text))
    return [t for t in cleaned if len(t) >= 3]


def _contains(haystack: str, needle: str) -> bool:
    if not needle:
        return False
    escaped = re.escape(needle)
    if needle[0].isalnum() and needle[-1].isalnum():
        return re.search(rf"\b{escaped}\b", haystack, re.I) is not None
    return needle.lower() in haystack.lower()


def jd_keywords(jd_text: str, resume_text: str, limit: int = 25) -> tuple[list[str], list[str]]:
    """Return (matched, missing) high-signal JD terms, frequency-ranked."""
    counts = Counter(t for t in _terms(jd_text) if t not in STOPWORDS and not t.isdigit())
    ranked = [term for term, _ in counts.most_common(60)]
    matched: list[str] = []
    missing: list[str] = []
    for term in ranked:
        if term in STOPWORDS:
            continue
        if _contains(resume_text, term):
            matched.append(term)
        else:
            missing.append(term)
        if len(matched) + len(missing) >= limit:
            break
    return matched, missing


def analyze(resume_text: str, jd_text: str) -> ResumeAnalysis:
    resume_skills = extract_skills(resume_text, limit=60)
    jd_skills = extract_skills(jd_text, limit=60)
    matched = [s for s in jd_skills if s in resume_skills]
    missing = [s for s in jd_skills if s not in resume_skills]

    skill_coverage = len(matched) / len(jd_skills) if jd_skills else 0.0
    keywords_matched, keywords_missing = jd_keywords(jd_text, resume_text)
    keyword_coverage = (
        len(keywords_matched) / (len(keywords_matched) + len(keywords_missing))
        if (keywords_matched or keywords_missing)
        else 0.0
    )
    score = round(100 * (0.7 * skill_coverage + 0.3 * keyword_coverage))

    advice: list[str] = []
    if missing:
        advice.append(
            "Do not add " + ", ".join(missing[:5]) + " unless you have real experience; "
            "if you do, add a project or coursework bullet that proves it."
        )
    if score < 60 and keywords_missing:
        advice.append(
            "Rewrite existing bullets to use the JD's exact wording for things you have "
            "already done, e.g. " + ", ".join(keywords_missing[:5]) + "."
        )
    if not re.search(r"(?im)^\s*(professional\s+)?summary\s*:?\s*$", resume_text[:1200]):
        advice.append("Add a 2-line summary naming the target role and your strongest matching stack.")
    if not jd_skills:
        advice.append("The JD has no recognisable technical skills; paste the requirements section verbatim.")
    if not advice:
        advice.append("Strong baseline: keep the same structure and mirror the JD's role title.")

    return ResumeAnalysis(
        score=score,
        skill_coverage=round(skill_coverage, 4),
        keyword_coverage=round(keyword_coverage, 4),
        jd_seniority=infer_seniority("", jd_text),  # type: ignore[arg-type]
        resume_skills=resume_skills,
        jd_skills=jd_skills,
        matched_skills=matched,
        missing_skills=missing,
        keywords_matched=keywords_matched,
        keywords_missing=keywords_missing,
        advice=advice,
    )
