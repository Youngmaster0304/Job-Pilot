"""Shared ingestion primitives: RawJob, polite HTTP client, connector protocol."""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

import httpx

from app.config import get_settings
from app.logging import get_logger, log_event

logger = get_logger("jobpilot.ingest")


@dataclass(slots=True)
class RawJob:
    """Source-shaped posting before normalization."""

    source: str
    external_id: str
    title: str
    company: str
    description_raw: str
    url: str
    location: str | None = None
    posted_at: datetime | None = None
    remote_hint: bool | None = None
    employment_type: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class Connector(Protocol):
    name: str

    def fetch(self) -> list[RawJob]: ...


class PoliteClient:
    """httpx wrapper: timeout, retries with exponential backoff, fixed delay.

    Respects public JSON APIs: one descriptive UA, no aggressive concurrency.
    """

    def __init__(self, timeout: float = 20.0, max_retries: int = 3) -> None:
        settings = get_settings()
        self._delay = max(0.0, settings.ingest_request_delay_ms / 1000.0)
        self._max_retries = max_retries
        self._client = httpx.Client(
            timeout=timeout,
            follow_redirects=True,
            headers={
                "User-Agent": settings.ingest_user_agent,
                "Accept": "application/json",
            },
        )

    def __enter__(self) -> "PoliteClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            if self._delay:
                time.sleep(self._delay)
            try:
                response = self._client.get(url, params=params)
                if response.status_code == 200:
                    return response.json()
                if response.status_code in (400, 401, 403, 404):
                    # Not retryable: bad token / forbidden / gone.
                    raise httpx.HTTPStatusError(
                        f"{response.status_code} for {url}",
                        request=response.request,
                        response=response,
                    )
                last_error = httpx.HTTPStatusError(
                    f"{response.status_code} for {url}",
                    request=response.request,
                    response=response,
                )
            except httpx.HTTPStatusError:
                raise
            except (httpx.TimeoutException, httpx.TransportError, ValueError) as exc:
                last_error = exc
            backoff = (2**attempt) + random.uniform(0, 0.5)
            log_event(
                logger,
                "request_retry",
                url=url,
                attempt=attempt + 1,
                backoff_s=round(backoff, 2),
                error=str(last_error)[:200],
            )
            time.sleep(backoff)
        assert last_error is not None
        raise last_error

    def get_json_many(
        self,
        urls: list[str],
        workers: int = 6,
        skip_errors: bool = True,
    ) -> list[Any | None]:
        """Fetch several JSON documents with bounded concurrency.

        httpx.Client is thread-safe; the fixed worker cap keeps us polite.
        Failed URLs map to None when skip_errors is true, otherwise raise.
        """
        from concurrent.futures import ThreadPoolExecutor

        def one(url: str) -> Any | None:
            try:
                return self.get_json(url)
            except Exception:
                if skip_errors:
                    return None
                raise

        if not urls:
            return []
        with ThreadPoolExecutor(max_workers=workers) as pool:
            return list(pool.map(one, urls))

    def get_text(self, url: str) -> str:
        response = self._client.get(url)
        response.raise_for_status()
        return response.text
