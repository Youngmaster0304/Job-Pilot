import pytest

from app.retrieval.rrf import rrf_fuse, rrf_rank
from eval.metrics import dcg, mrr, ndcg_at_k, recall_at_k


def test_rrf_fuse_math() -> None:
    scores = rrf_fuse([["a", "b"], ["b", "c"]], k=60)
    assert scores["a"] == pytest.approx(1 / 61)
    assert scores["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert scores["c"] == pytest.approx(1 / 62)


def test_rrf_rank_orders_and_breaks_ties_by_id() -> None:
    ranked = rrf_rank([["b", "a"], ["a", "b"]], k=60)
    assert [doc for doc, _ in ranked] == ["a", "b"]
    assert ranked[0][1] == pytest.approx(ranked[1][1])


def test_rrf_rejects_bad_k() -> None:
    with pytest.raises(ValueError):
        rrf_fuse([["a"]], k=0)


def test_rrf_weights_shift_ranking() -> None:
    # Equal weights tie; down-weighting the FTS list lets dense-only doc win.
    assert rrf_rank([["a"], ["b"]], weights=[1.0, 1.0])[0][0] == "a"
    weighted = rrf_rank([["a"], ["b"]], weights=[0.25, 1.0])
    assert weighted[0][0] == "b"
    with pytest.raises(ValueError):
        rrf_rank([["a"]], weights=[1.0, 2.0])


def test_dcg_hand_computed() -> None:
    # grades [2, 0, 1] -> 3/log2(2) + 0 + 1/log2(4) = 3 + 0.5
    assert dcg([2, 0, 1], 3) == pytest.approx(3.5)


def test_ndcg_perfect_and_zero() -> None:
    judgments = {"a": 2, "b": 1}
    assert ndcg_at_k(["a", "b"], judgments, 10) == pytest.approx(1.0)
    assert ndcg_at_k(["x", "y"], judgments, 10) == 0.0


def test_ndcg_partial_ordering() -> None:
    judgments = {"a": 2, "b": 1}
    good = ndcg_at_k(["a", "b"], judgments, 10)
    worse = ndcg_at_k(["b", "a"], judgments, 10)
    assert 0 < worse < good <= 1


def test_recall_and_mrr() -> None:
    judgments = {"a": 1, "b": 2, "c": 0}
    assert recall_at_k(["x", "b"], judgments, 10) == pytest.approx(0.5)
    assert recall_at_k(["x", "y"], judgments, 10) == 0.0
    assert mrr(["x", "b"], judgments) == pytest.approx(0.5)
    assert mrr(["x", "y"], judgments) == 0.0


def test_location_filter_expands_city_aliases() -> None:
    from app.models import SearchFilters
    from app.retrieval.search import _filters_sql

    params: list[object] = []
    where = _filters_sql(SearchFilters(location_contains="Bangalore"), params)
    assert where.lower().count("location ilike") == 2
    assert params == ["%bangalore%", "%bengaluru%"]
