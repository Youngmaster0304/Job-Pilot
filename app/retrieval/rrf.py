"""Reciprocal Rank Fusion — pure functions, unit-tested."""

from __future__ import annotations

from collections.abc import Sequence


def rrf_fuse(ranked_lists: Sequence[Sequence[str]], k: int = 60) -> dict[str, float]:
    """Fuse ranked id lists into id -> score.

    score(id) = sum over lists of 1 / (k + rank), rank starting at 1.
    Extra lists (e.g. a third retriever later) can be appended without changes.
    """
    if k < 1:
        raise ValueError("k must be >= 1")
    scores: dict[str, float] = {}
    for ids in ranked_lists:
        for rank, doc_id in enumerate(ids, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)
    return scores


def rrf_rank(ranked_lists: Sequence[Sequence[str]], k: int = 60) -> list[tuple[str, float]]:
    """Fused ranking. Deterministic tie-break: higher fused score, then id asc."""
    scores = rrf_fuse(ranked_lists, k=k)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))
