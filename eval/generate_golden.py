"""Draft the golden retrieval set (query -> graded relevant job IDs).

Pipeline:
1. Sample job cards stratified by seniority/country.
2. Draft realistic Indian-student queries with the LLM gateway (short prompts,
   job cards only, never full descriptions).
3. Pool candidates from FTS top-20 + dense top-20 (pooling avoids method bias).
4. Grade pooled candidates 0/1/2 with a written rubric.
5. Write eval/golden_set.jsonl with needs_review=true + a human review table.

If no LLM provider is configured, a deterministic template + heuristic labeler
runs instead and is marked method="heuristic_fallback" so nobody mistakes it
for a reviewed set.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from app.config import REPO_ROOT
from app.db import close_pool, connection, fetch_all
from app.llm.gateway import AllProvidersFailed, Gateway
from app.logging import configure_logging, get_logger, log_event
from app.retrieval.search import dense_search, fts_search

logger = get_logger("jobpilot.eval.golden")

STYLES = ["skill_led", "role_led", "location_led", "career_switch", "vague"]

RUBRIC = """Grade each candidate for the query on this rubric:
2 = strong match: the role matches the query intent, seniority is intern/entry (or explicitly open to 0-2 yrs), location/remote satisfies the query, and at least 2 skills overlap.
1 = adjacent: partial skill overlap, or the right role with one constraint mismatch (e.g. mid-level, different city) that a student might still consider.
0 = not relevant: wrong role family, senior/staff level, or unrelated domain.
Judge titles and skills, not keyword stuffing. Reply with JSON only."""


def sample_cards(limit: int = 120, seed: int = 7) -> list[dict]:
    rows = fetch_all(
        """
        select id, title, company, location, country, remote, seniority, skills,
               left(description, 220) as snippet
        from jobs
        where status = 'open' and embedding is not null
        order by id
        """
    )
    rng = random.Random(seed)
    buckets: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        key = (row["seniority"], row["country"] or "UNK")
        buckets.setdefault(key, []).append(row)
    # Early-career first, then everything else.
    ordered = sorted(
        buckets.items(),
        key=lambda item: (item[0][0] not in ("intern", "entry"), -len(item[1])),
    )
    picked: list[dict] = []
    per_bucket = max(2, limit // max(1, len(ordered)))
    for _, items in ordered:
        rng.shuffle(items)
        picked.extend(items[:per_bucket])
    rng.shuffle(picked)
    return picked[:limit]


def card_line(card: dict) -> dict:
    return {
        "job_id": card["id"],
        "title": card["title"][:90],
        "company": card["company"][:50],
        "location": (card["location"] or "")[:50],
        "remote": card["remote"],
        "seniority": card["seniority"],
        "skills": (card["skills"] or [])[:8],
    }


def llm_draft_queries(cards: list[dict], batch: int = 10) -> list[dict]:
    gateway = Gateway()
    queries: list[dict] = []
    try:
        for start in range(0, len(cards), batch):
            chunk = [card_line(c) for c in cards[start : start + batch]]
            prompt = (
                "You are helping build a retrieval eval set for Indian students looking for "
                "AI/ML/software internships or entry-level roles. For each job card, write ONE "
                "realistic search query a student would type. Use these styles in rotation: "
                f"{', '.join(STYLES)}. Keep queries 3-10 words, natural, no quotes. "
                'Return JSON: {"queries":[{"query":str,"style":str,"target_job_id":str}]}. '
                f"Job cards: {json.dumps(chunk, ensure_ascii=False)}"
            )
            data, result = gateway.chat_json(
                [{"role": "user", "content": prompt}], temperature=0.6, max_tokens=900
            )
            for item in data.get("queries", []):
                query = str(item.get("query", "")).strip()
                target = str(item.get("target_job_id", "")).strip()
                valid_targets = {c["id"] for c in cards}
                if 2 <= len(query) <= 120 and target in valid_targets:
                    queries.append(
                        {
                            "query": query,
                            "style": item.get("style", "unknown"),
                            "seed_job_id": target,
                            "method": "llm",
                            "provider": result.provider,
                        }
                    )
            log_event(
                logger,
                "queries_drafted",
                batch=start // batch + 1,
                kept=len(queries),
                provider=result.provider,
            )
    finally:
        gateway.close()
    return queries


def heuristic_queries(cards: list[dict]) -> list[dict]:
    """Deterministic fallback when no provider key is configured."""
    templates = [
        ("{skill} internship remote", "skill_led"),
        ("{skill} intern {city}", "location_led"),
        ("entry level {role} jobs", "role_led"),
        ("fresher {skill} role india", "career_switch"),
        ("i know {skill} and want an internship", "vague"),
    ]
    out: list[dict] = []
    for idx, card in enumerate(cards):
        skills = card["skills"] or []
        skill = skills[0].replace("_", " ") if skills else "python"
        city = "bangalore"
        loc = (card["location"] or "").lower()
        for candidate_city in ("bangalore", "bengaluru", "hyderabad", "pune", "chennai", "mumbai", "delhi", "noida", "gurgaon"):
            if candidate_city in loc:
                city = "bangalore" if candidate_city == "bengaluru" else candidate_city
                break
        role_words = [w for w in re.findall(r"[a-z]+", card["title"].lower()) if w not in {"intern", "internship", "senior", "junior"}]
        role = " ".join(role_words[:2]) or "software engineer"
        template, style = templates[idx % len(templates)]
        query = template.format(skill=skill, city=city, role=role)
        out.append(
            {
                "query": query,
                "style": style,
                "seed_job_id": card["id"],
                "method": "heuristic_fallback",
                "provider": None,
            }
        )
    return out


def pool_candidates(query: str, limit: int = 20) -> list[dict]:
    seen: dict[str, dict] = {}
    for rows in (fts_search(query, k=limit), dense_search(query, k=limit)):
        for row in rows:
            seen.setdefault(row["id"], row)
    return list(seen.values())


def heuristic_grade(query: str, job: dict, seed_id: str) -> tuple[int, str]:
    if job["id"] == seed_id:
        return 2, "seed job for the query"
    q_tokens = set(re.findall(r"[a-z0-9]+", query.lower())) - {"intern", "internship", "job", "jobs", "role", "remote", "india", "and", "want", "know"}
    skills = {s.replace("_", " ").lower() for s in (job.get("skills") or [])}
    title = (job.get("title") or "").lower()
    overlap = len(q_tokens & ({s for s in skills} | set(re.findall(r"[a-z0-9]+", title))))
    seniority = job.get("seniority")
    if overlap >= 2 and seniority in ("intern", "entry", "unknown"):
        return 2, f"{overlap} query terms in title/skills, early-career"
    if overlap >= 1 and seniority in ("intern", "entry", "mid", "unknown"):
        return 1, f"{overlap} query term overlap; seniority={seniority}"
    return 0, f"no meaningful overlap; seniority={seniority}"


def llm_grade(query: str, candidates: list[dict], batch: int = 12) -> dict[str, tuple[int, str]]:
    gateway = Gateway()
    judgments: dict[str, tuple[int, str]] = {}
    try:
        for start in range(0, len(candidates), batch):
            chunk = [
                {
                    "job_id": c["id"],
                    "title": c["title"][:90],
                    "company": c["company"][:40],
                    "location": (c["location"] or "")[:40],
                    "remote": c["remote"],
                    "seniority": c["seniority"],
                    "skills": (c["skills"] or [])[:8],
                    "snippet": re.sub(r"\s+", " ", c.get("description_snip") or "")[:160],
                }
                for c in candidates[start : start + batch]
            ]
            prompt = (
                f"{RUBRIC}\n\nQuery: {query}\nCandidates: {json.dumps(chunk, ensure_ascii=False)}\n"
                'Return {"judgments":[{"job_id":str,"grade":0|1|2,"reason":str}]}.'
            )
            data, _ = gateway.chat_json(
                [{"role": "user", "content": prompt}], temperature=0.0, max_tokens=1200
            )
            for j in data.get("judgments", []):
                job_id = str(j.get("job_id"))
                try:
                    grade = int(j.get("grade"))
                except (TypeError, ValueError):
                    continue
                if grade in (0, 1, 2):
                    judgments[job_id] = (grade, str(j.get("reason", ""))[:120])
    finally:
        gateway.close()
    return judgments


def build(limit_jobs: int, max_queries: int, out_path: Path) -> int:
    configure_logging()
    cards = sample_cards(limit=limit_jobs)
    if not cards:
        logger.error("no embedded jobs in the database; run ingestion + embedding first")
        return 2

    method = "llm"
    try:
        drafts = llm_draft_queries(cards)
        if len(drafts) < 10:
            raise AllProvidersFailed("too few queries drafted")
    except Exception as exc:
        log_event(logger, "llm_draft_unavailable", level=30, error=str(exc)[:200])
        drafts = heuristic_queries(cards)
        method = "heuristic_fallback"

    # de-dupe queries
    uniq: list[dict] = []
    seen_q: set[str] = set()
    for draft in drafts:
        key = draft["query"].strip().lower()
        if key in seen_q:
            continue
        seen_q.add(key)
        uniq.append(draft)
    uniq = uniq[:max_queries]

    records: list[dict] = []
    try:
        for i, draft in enumerate(uniq, start=1):
            candidates = pool_candidates(draft["query"])
            if not candidates:
                continue
            if method == "llm":
                try:
                    judgments = llm_grade(draft["query"], candidates)
                except Exception as exc:
                    log_event(logger, "llm_grade_failed", level=30, query=draft["query"], error=str(exc)[:200])
                    judgments = {
                        c["id"]: heuristic_grade(draft["query"], c, draft["seed_job_id"])
                        for c in candidates
                    }
                    method_used = "llm_queries_heuristic_labels"
                else:
                    method_used = "llm"
            else:
                judgments = {
                    c["id"]: heuristic_grade(draft["query"], c, draft["seed_job_id"])
                    for c in candidates
                }
                method_used = method
            if not judgments:
                continue
            records.append(
                {
                    "query_id": f"q{i:03d}",
                    "query": draft["query"],
                    "style": draft["style"],
                    "label_method": method_used,
                    "seed_job_id": draft["seed_job_id"],
                    "judgments": {jid: grade for jid, (grade, _) in judgments.items()},
                    "label_reasons": {jid: reason for jid, (_, reason) in judgments.items()},
                    "needs_review": True,
                }
            )
            log_event(logger, "query_labelled", i=i, query=draft["query"], judged=len(judgments))
    finally:
        close_pool()

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        for record in records:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    write_review(records, out_path)
    log_event(logger, "golden_set_written", path=str(out_path), queries=len(records), method=method)
    return 0 if records else 1


def write_review(records: list[dict], out_path: Path) -> None:
    titles = {
        row["id"]: row
        for row in fetch_all(
            "select id, title, company, seniority, location from jobs where id = any(%s)",
            ([jid for r in records for jid in r["judgments"]],),
        )
    }
    lines = [
        "# Golden set review",
        "",
        f"Generated {datetime.now(timezone.utc).isoformat(timespec='seconds')} — "
        f"{len(records)} queries. **needs_review=true**: fix grades, then freeze as golden_set.v1.jsonl.",
        "",
        "Grades: 2 = strong, 1 = adjacent, 0 = not relevant.",
        "",
    ]
    for record in records:
        lines.append(f"## {record['query_id']} — {record['query']}")
        lines.append(
            f"style={record['style']} · labels={record['label_method']} · "
            f"seed={record['seed_job_id']}"
        )
        graded = sorted(record["judgments"].items(), key=lambda kv: -kv[1])
        lines.append("")
        lines.append("| grade | job | company | seniority | location | reason |")
        lines.append("|---|---|---|---|---|---|")
        for jid, grade in graded[:8]:
            job = titles.get(jid, {})
            reason = record["label_reasons"].get(jid, "").replace("|", "/")
            lines.append(
                f"| {grade} | {job.get('title', jid)[:60]} | {job.get('company', '')[:30]} | "
                f"{job.get('seniority', '')} | {(job.get('location') or '')[:24]} | {reason[:60]} |"
            )
        lines.append("")
    review_name = (
        "golden_review.md"
        if out_path.name == "golden_set.jsonl"
        else f"golden_review_{out_path.stem}.md"
    )
    out_path.with_name(review_name).write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Draft the golden retrieval set")
    parser.add_argument("--jobs", type=int, default=120, help="job cards to sample")
    parser.add_argument("--max-queries", type=int, default=60)
    parser.add_argument("--out", default=str(REPO_ROOT / "eval" / "golden_set.jsonl"))
    args = parser.parse_args(argv)
    return build(args.jobs, args.max_queries, Path(args.out))


if __name__ == "__main__":
    sys.exit(main())
