"""Ping each configured provider once with a tiny prompt; report status only."""

from __future__ import annotations

import time

from app.db import close_pool
from app.llm.gateway import Gateway

for name in ("openrouter", "nvidia", "gemini", "groq"):
    started = time.perf_counter()
    gw = Gateway(order=[name], timeout=25)
    try:
        result = gw.chat(
            [{"role": "user", "content": "Reply with exactly: OK"}],
            max_tokens=300,
            temperature=0.0,
            bypass_cache=True,
        )
        print(f"{name}: OK in {result.latency_ms:.0f} ms -> {result.text.strip()[:40]!r}")
    except Exception as exc:
        print(f"{name}: FAIL after {(time.perf_counter() - started):.1f}s -> {str(exc)[:220]}")
    finally:
        gw.close()

close_pool()
