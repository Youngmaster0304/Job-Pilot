"""Measure per-board Greenhouse payload size and latency (content=true)."""

from __future__ import annotations

import sys
import time

import httpx
import yaml

from app.config import REPO_ROOT


def main() -> None:
    boards = yaml.safe_load((REPO_ROOT / "config" / "boards.yaml").read_text(encoding="utf-8"))
    rows = []
    with httpx.Client(timeout=httpx.Timeout(30, connect=10), follow_redirects=True) as client:
        for board in boards["greenhouse"]:
            token = board["token"]
            started = time.perf_counter()
            try:
                r = client.get(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs", params={"content": "true"})
                secs = time.perf_counter() - started
                rows.append((secs, len(r.content) / 1e6, r.status_code, token))
                print(f"{secs:6.2f}s {len(r.content)/1e6:7.1f}MB {r.status_code} {token}")
            except Exception as exc:
                secs = time.perf_counter() - started
                rows.append((secs, 0.0, 0, token))
                print(f"{secs:6.2f}s FAIL {token} {str(exc)[:80]}")
    rows.sort(reverse=True)
    print("\nslowest:")
    for row in rows[:5]:
        print(row)
    print(f"total {sum(r[0] for r in rows):.1f}s, {sum(r[1] for r in rows):.0f}MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
