"""Retrieval metrics: nDCG@k, Recall@k, MRR. Pure, unit-tested."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence


def dcg(grades: Sequence[int], k: int) -> float:
    total = 0.0
    for i, grade in enumerate(grades[:k], start=1):
        gain = (2**grade) - 1
        total += gain / math.log2(i + 1)
    return total


def ndcg_at_k(ranked_ids: Sequence[str], judgments: Mapping[str, int], k: int = 10) -> float:
    if not judgments:
        return 0.0
    actual = [int(judgments.get(doc_id, 0)) for doc_id in ranked_ids[:k]]
    ideal_grades = sorted((int(g) for g in judgments.values()), reverse=True)[:k]
    ideal = dcg(ideal_grades, k)
    if ideal == 0:
        return 0.0
    return dcg(actual, k) / ideal


def recall_at_k(ranked_ids: Sequence[str], judgments: Mapping[str, int], k: int) -> float:
    relevant = {doc_id for doc_id, grade in judgments.items() if int(grade) >= 1}
    if not relevant:
        return 0.0
    hit = len(relevant.intersection(ranked_ids[:k]))
    return hit / len(relevant)


def mrr(ranked_ids: Sequence[str], judgments: Mapping[str, int]) -> float:
    for rank, doc_id in enumerate(ranked_ids, start=1):
        if int(judgments.get(doc_id, 0)) >= 1:
            return 1.0 / rank
    return 0.0


def evaluate_run(
    ranked_ids: Sequence[str],
    judgments: Mapping[str, int],
    k: int = 10,
    recall_ks: Sequence[int] = (10, 50),
) -> dict[str, float]:
    out = {
        f"ndcg@{k}": round(ndcg_at_k(ranked_ids, judgments, k), 4),
        "mrr": round(mrr(ranked_ids, judgments), 4),
    }
    for rk in recall_ks:
        out[f"recall@{rk}"] = round(recall_at_k(ranked_ids, judgments, rk), 4)
    return out


def mean_metrics(rows: Sequence[Mapping[str, float]]) -> dict[str, float]:
    if not rows:
        return {}
    keys = rows[0].keys()
    return {k: round(sum(row[k] for row in rows) / len(rows), 4) for k in keys}
