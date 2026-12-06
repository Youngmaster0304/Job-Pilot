"""Retrieval eval: nDCG@10, Recall@10/50, MRR for FTS vs dense vs hybrid.

Usage:
  python -m eval.run_retrieval_eval --golden eval/golden_set.jsonl

Writes eval/results/retrieval_<timestamp>.{json,md} and prints the table.
No LLM calls: this runs on every PR cheaply.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from app.config import REPO_ROOT
from app.db import close_pool, connection
from app.logging import configure_logging, get_logger, log_event
from app.models import SearchFilters
from app.retrieval.search import Mode, search
from eval.metrics import evaluate_run

logger = get_logger("jobpilot.eval.retrieval")

MODES: tuple[Mode, ...] = ("fts", "dense", "hybrid")


def load_golden(path: Path) -> list[dict]:
    records: list[dict] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def run_mode(records: list[dict], mode: Mode, k: int, candidate_k: int) -> tuple[dict, list[dict]]:
    per_query: list[dict] = []
    latencies: list[float] = []
    for record in records:
        filters = SearchFilters(**record.get("filters", {})) if record.get("filters") else None
        started = time.perf_counter()
        response = search(
            record["query"], filters=filters, k=k, mode=mode, candidate_k=candidate_k, with_debug=False
        )
        latencies.append((time.perf_counter() - started) * 1000)
        ranked = [hit.id for hit in response.results]
        metrics = evaluate_run(ranked, record["judgments"], k=k, recall_ks=(10, 50))
        per_query.append(
            {
                "query_id": record["query_id"],
                "query": record["query"],
                "metrics": metrics,
                "top_ids": ranked[:10],
            }
        )
    aggregate = {
        key: round(statistics.fmean(row["metrics"][key] for row in per_query), 4)
        for key in per_query[0]["metrics"]
    } if per_query else {}
    aggregate["latency_p50_ms"] = round(statistics.median(latencies), 1) if latencies else 0.0
    if latencies:
        ordered = sorted(latencies)
        aggregate["latency_p95_ms"] = round(ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))], 1)
    return aggregate, per_query


def markdown_table(results: dict[str, dict], n_queries: int, golden: str) -> str:
    lines = [
        "# Retrieval eval",
        "",
        f"- golden set: `{golden}`",
        f"- queries: {n_queries}",
        f"- generated: {datetime.now(timezone.utc).isoformat(timespec='seconds')}",
        "",
        "| mode | nDCG@10 | Recall@10 | Recall@50 | MRR | p50 ms | p95 ms |",
        "|---|---|---|---|---|---|---|",
    ]
    for mode, agg in results.items():
        lines.append(
            f"| {mode} | {agg.get('ndcg@10', 0):.4f} | {agg.get('recall@10', 0):.4f} | "
            f"{agg.get('recall@50', 0):.4f} | {agg.get('mrr', 0):.4f} | "
            f"{agg.get('latency_p50_ms', 0):.1f} | {agg.get('latency_p95_ms', 0):.1f} |"
        )
    lines.append("")
    lines.append(
        "Judgments are pooled (union of FTS top-20 + dense top-20 per query). "
        "Unjudged documents count as grade 0 — standard pooled evaluation, but it "
        "slightly understates recall for lists longer than the pool."
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    parser = argparse.ArgumentParser(description="Run retrieval eval")
    parser.add_argument("--golden", default=str(REPO_ROOT / "eval" / "golden_set.jsonl"))
    parser.add_argument("--k", type=int, default=10)
    parser.add_argument("--candidate-k", type=int, default=100)
    parser.add_argument("--limit", type=int, default=None, help="evaluate first N queries only")
    parser.add_argument("--out-dir", default=str(REPO_ROOT / "eval" / "results"))
    args = parser.parse_args(argv)

    golden_path = Path(args.golden)
    if not golden_path.exists():
        print(f"golden set not found: {golden_path}", file=sys.stderr)
        return 2
    records = load_golden(golden_path)
    if args.limit:
        records = records[: args.limit]
    if not records:
        print("golden set is empty", file=sys.stderr)
        return 2

    results: dict[str, dict] = {}
    details: dict[str, list[dict]] = {}
    for mode in MODES:
        aggregate, per_query = run_mode(records, mode, args.k, args.candidate_k)
        results[mode] = aggregate
        details[mode] = per_query
        log_event(logger, "mode_evaluated", mode=mode, **aggregate)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "golden": str(golden_path),
        "n_queries": len(records),
        "k": args.k,
        "candidate_k": args.candidate_k,
        "results": results,
        "details": details,
        "generated_at": stamp,
    }
    json_path = out_dir / f"retrieval_{stamp}.json"
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    table = markdown_table(results, len(records), str(golden_path))
    md_path = out_dir / f"retrieval_{stamp}.md"
    md_path.write_text(table, encoding="utf-8")
    (out_dir / "latest.md").write_text(table, encoding="utf-8")
    (out_dir / "latest.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    try:
        with connection() as conn:
            conn.execute(
                "insert into eval_runs (kind, golden_set, metrics, details) values ('retrieval', %s, %s::jsonb, %s::jsonb)",
                (golden_path.name, json.dumps(results), json.dumps({"n_queries": len(records)})),
            )
            conn.commit()
    except Exception as exc:
        log_event(logger, "eval_run_not_recorded", level=30, error=str(exc)[:200])
    finally:
        close_pool()

    print(table)
    print(f"\nwrote {md_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
