"""Benchmark skill extraction + normalization on real descriptions."""

from __future__ import annotations

import time

from app.db import close_pool, fetch_all
from app.text import extract_skills


def main() -> None:
    rows = fetch_all("select description from jobs where status = 'open' limit 300")
    texts = [row["description"] for row in rows]
    started = time.perf_counter()
    total = 0
    for text in texts:
        total += len(extract_skills(text))
    elapsed = time.perf_counter() - started
    print(f"{len(texts)} descriptions in {elapsed:.2f}s "
          f"({len(texts)/elapsed:.0f}/s), avg skills={total/len(texts):.1f}")
    close_pool()


if __name__ == "__main__":
    main()
