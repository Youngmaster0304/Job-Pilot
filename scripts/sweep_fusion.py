"""Sweep RRF weights on the golden set; prints nDCG@10/Recall@10/MRR."""

from __future__ import annotations

import json
import statistics

from app.config import get_settings
from app.db import close_pool
from app.models import SearchFilters
from app.retrieval.search import search
from eval.metrics import evaluate_run

records = [json.loads(line) for line in open("eval/golden_set.jsonl", encoding="utf-8") if line.strip()]
settings = get_settings()


def run(fts_w: float, dense_w: float, candidate_k: int) -> dict:
    settings.fusion_fts_weight = fts_w
    settings.fusion_dense_weight = dense_w
    metrics = []
    for record in records:
        filters = SearchFilters(**record["filters"]) if record.get("filters") else None
        response = search(record["query"], filters=filters, k=10, mode="hybrid", candidate_k=candidate_k)
        metrics.append(evaluate_run([h.id for h in response.results], record["judgments"], k=10, recall_ks=(10, 50)))
    return {key: round(statistics.fmean(m[key] for m in metrics), 4) for key in metrics[0]}


for candidate_k in (50, 100, 200):
    for fts_w, dense_w in ((1.0, 1.0), (0.5, 1.0), (0.25, 1.0), (0.1, 1.0), (0.0, 1.0)):
        r = run(fts_w, dense_w, candidate_k)
        print(f"candidate_k={candidate_k:3d} fts={fts_w:>4} dense={dense_w} -> "
              f"ndcg={r['ndcg@10']:.4f} recall={r['recall@10']:.4f} mrr={r['mrr']:.4f}")
close_pool()
