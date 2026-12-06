"""Print top-k results for a few representative queries (manual sanity check)."""

from __future__ import annotations

from app.db import close_pool
from app.models import SearchFilters
from app.retrieval.search import search

QUERIES = [
    ("python machine learning internship", SearchFilters(country="IN")),
    ("remote data science intern", SearchFilters(remote=True, seniority=["intern", "entry"])),
    ("pytorch nlp fresher bengaluru", SearchFilters(location_contains="Bengaluru")),
    ("llm rag engineer", None),
    ("sql data analyst entry level", SearchFilters(seniority=["entry"])),
]


def main() -> None:
    for query, filters in QUERIES:
        response = search(query, filters=filters, k=5)
        print(f"\n=== {query}  ({response.took_ms:.0f} ms)")
        for hit in response.results:
            print(
                f"  {hit.score:.4f} fts={hit.rank_fts} dense={hit.rank_dense} | "
                f"{hit.title[:60]} @ {hit.company[:25]} | {hit.location or '-'} | {hit.seniority}"
            )
    close_pool()


if __name__ == "__main__":
    main()
