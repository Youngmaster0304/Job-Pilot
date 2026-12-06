"""Smoke-test the real gateway chain with a JSON task (uses primary then fallbacks)."""

from __future__ import annotations

from app.db import close_pool
from app.llm.gateway import Gateway

gw = Gateway()
try:
    data, result = gw.chat_json(
        [
            {
                "role": "user",
                "content": (
                    'Return a JSON object with one realistic 3-8 word job search query '
                    'an Indian student would type for an ML internship. '
                    'Schema: {"query": str}'
                ),
            }
        ],
        temperature=0.4,
        max_tokens=600,
    )
    print("served_by=", result.provider, "model=", result.model, "json=", data)
finally:
    gw.close()
    close_pool()
