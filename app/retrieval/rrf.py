"""Reciprocal Rank Fusion — pure functions, unit-tested."""

from __future__ import annotations

from collections.abc import Sequence


def rrf_fuse(
    ranked_lists: Sequence[Sequence[str]],
    k: int = 60,
    weights: Sequence[float] | None = None,
) -> dict[str, float]:
    """Fuse ranked id lists into id -> score.

    score(id) = sum over lists of weight / (k + rank), rank starting at 1.
    Extra lists (e.g. a third retriever later) can be appended without changes.
    Non-equal weights let a stronger retriever dominate; measured on the
    Phase 1 golden set, dense beats FTS by ~2x nDCG, so equal fusion hurt.
    """
    if k < 1:
        raise ValueError("k must be >= 1")
    if weights is None:
        weights = [1.0] * len(ranked_lists)
    if len(weights) != len(ranked_lists):
        raise ValueError("weights must match ranked_lists length")
    scores: dict[str, float] = {}
    for ids, weight in zip(ranked_lists, weights, strict=True):
        for rank, doc_id in enumerate(ids, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + weight / (k + rank)
    return scores


def rrf_rank(
    ranked_lists: Sequence[Sequence[str]],
    k: int = 60,
    weights: Sequence[float] | None = None,
) -> list[tuple[str, float]]:
    """Fused ranking. Deterministic tie-break: higher fused score, then id asc."""
    scores = rrf_fuse(ranked_lists, k=k, weights=weights)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))
