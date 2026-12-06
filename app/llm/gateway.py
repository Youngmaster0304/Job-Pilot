"""One OpenAI-compatible client with an ordered free-tier provider chain.

Rules (from the project brief):
- max_retries=0 per provider; on 429/5xx/timeout, fail over to the next.
- model names come from .env (free model lists change).
- every response is cached in Postgres keyed by hash(model + messages + params).
- a per-provider daily token budget is enforced; exhausted providers are skipped.
- the caller gets a typed result saying which provider served it.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from datetime import date
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.config import get_settings
from app.db import connection
from app.logging import get_logger, log_event

logger = get_logger("jobpilot.llm")


class AllProvidersFailed(RuntimeError):
    """Raised when every configured provider failed or was over budget."""


@dataclass(slots=True)
class Provider:
    name: str
    base_url: str
    api_key: str
    model: str


@dataclass(slots=True)
class LLMResult:
    text: str
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cached: bool = False
    latency_ms: float = 0.0
    attempts: int = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


def _providers(order: list[str] | None = None) -> list[Provider]:
    settings = get_settings()
    names = order or settings.provider_order
    out: list[Provider] = []
    for name in names:
        conf = settings.provider_conf(name)
        if conf:
            base_url, api_key, model = conf
            out.append(Provider(name=name, base_url=base_url.rstrip("/"), api_key=api_key, model=model))
    return out


def _cache_key(model: str, messages: list[dict], params: dict[str, Any]) -> str:
    payload = json.dumps(
        {"model": model, "messages": messages, "params": params}, sort_keys=True, ensure_ascii=False
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _budget_used(provider: str) -> int:
    with connection() as conn:
        row = conn.execute(
            "select tokens from provider_usage where usage_date = %s and provider = %s",
            (date.today(), provider),
        ).fetchone()
    return int(row["tokens"]) if row else 0


def _record_usage(provider: str, tokens: int, failed: bool = False) -> None:
    with connection() as conn:
        conn.execute(
            """
            insert into provider_usage (usage_date, provider, calls, tokens, failures)
            values (%s, %s, 1, %s, %s)
            on conflict (usage_date, provider) do update set
              calls = provider_usage.calls + 1,
              tokens = provider_usage.tokens + excluded.tokens,
              failures = provider_usage.failures + excluded.failures
            """,
            (date.today(), provider, tokens, 0 if not failed else 1),
        )
        conn.commit()


def _cache_get(key: str) -> LLMResult | None:
    with connection() as conn:
        row = conn.execute(
            "select response, provider, model, prompt_tokens, completion_tokens from llm_cache where key = %s",
            (key,),
        ).fetchone()
    if not row:
        return None
    payload = row["response"]
    text = payload.get("text", "") if isinstance(payload, dict) else str(payload)
    return LLMResult(
        text=text,
        provider=row["provider"] or "cache",
        model=row["model"] or "",
        prompt_tokens=row["prompt_tokens"],
        completion_tokens=row["completion_tokens"],
        cached=True,
    )


def _cache_put(key: str, result: LLMResult) -> None:
    with connection() as conn:
        conn.execute(
            """
            insert into llm_cache (key, response, provider, model, prompt_tokens, completion_tokens)
            values (%s, %s::jsonb, %s, %s, %s, %s)
            on conflict (key) do nothing
            """,
            (
                key,
                json.dumps({"text": result.text}),
                result.provider,
                result.model,
                result.prompt_tokens,
                result.completion_tokens,
            ),
        )
        conn.commit()


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _extract_json(text: str) -> Any:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned
        cleaned = cleaned.rsplit("```", 1)[0]
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    for opener, closer in (("{", "}"), ("[", "]")):
        start = cleaned.find(opener)
        end = cleaned.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(cleaned[start : end + 1])
            except json.JSONDecodeError:
                continue
    raise ValueError("no JSON object in model output")


class Gateway:
    def __init__(self, order: list[str] | None = None, timeout: float | None = None) -> None:
        settings = get_settings()
        self._order = order or settings.provider_order
        self._timeout = timeout or settings.llm_timeout_seconds
        self._max_tokens = settings.llm_max_output_tokens
        self._budget = settings.llm_daily_token_budget
        self._client = httpx.Client(timeout=self._timeout)

    def close(self) -> None:
        self._client.close()

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.2,
        max_tokens: int | None = None,
        json_mode: bool = False,
        bypass_cache: bool = False,
    ) -> LLMResult:
        providers = _providers(self._order)
        if not providers:
            raise AllProvidersFailed("no provider keys configured in .env")

        params = {
            "temperature": temperature,
            "max_tokens": max_tokens or self._max_tokens,
            "json_mode": json_mode,
        }
        # Cache key uses the first provider's model so a prompt is served from
        # cache regardless of which provider originally answered it.
        key = _cache_key(providers[0].model, messages, params)
        if not bypass_cache:
            cached = _cache_get(key)
            if cached is not None:
                log_event(logger, "llm_cache_hit", provider=cached.provider, model=cached.model)
                return cached

        attempts = 0
        last_error: Exception | None = None
        for provider in providers:
            if _budget_used(provider.name) >= self._budget:
                log_event(logger, "llm_budget_exhausted", provider=provider.name)
                continue
            attempts += 1
            started = time.perf_counter()
            try:
                result = self._call(provider, messages, params)
            except Exception as exc:
                last_error = exc
                log_event(
                    logger,
                    "llm_provider_failed",
                    level=30,
                    provider=provider.name,
                    model=provider.model,
                    error=str(exc)[:300],
                )
                _record_usage(provider.name, 0, failed=True)
                continue
            result.attempts = attempts
            result.latency_ms = round((time.perf_counter() - started) * 1000, 1)
            tokens = result.total_tokens or _estimate_tokens(result.text)
            _record_usage(provider.name, tokens)
            if not bypass_cache:
                _cache_put(key, result)
            log_event(
                logger,
                "llm_served",
                provider=result.provider,
                model=result.model,
                attempts=attempts,
                latency_ms=result.latency_ms,
                tokens=tokens,
            )
            return result

        raise AllProvidersFailed(f"all providers failed; last error: {last_error}")

    def _call(self, provider: Provider, messages: list[dict], params: dict[str, Any]) -> LLMResult:
        body: dict[str, Any] = {
            "model": provider.model,
            "messages": messages,
            "temperature": params["temperature"],
            "max_tokens": params["max_tokens"],
        }
        if params.get("json_mode"):
            body["response_format"] = {"type": "json_object"}
        response = self._client.post(
            f"{provider.base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {provider.api_key}",
                "Content-Type": "application/json",
                # OpenRouter attribution headers; ignored by others.
                "HTTP-Referer": "https://github.com/Youngmaster0304/Job-Pilot",
                "X-Title": "JobPilot",
            },
            json=body,
        )
        if response.status_code >= 400:
            raise httpx.HTTPStatusError(
                f"{response.status_code}: {response.text[:200]}",
                request=response.request,
                response=response,
            )
        data = response.json()
        choices = data.get("choices") or []
        if not choices:
            raise ValueError("no choices in response")
        text = (choices[0].get("message") or {}).get("content") or ""
        if not text:
            raise ValueError("empty completion")
        usage = data.get("usage") or {}
        return LLMResult(
            text=text,
            provider=provider.name,
            model=provider.model,
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
        )

    def chat_json(self, messages: list[dict[str, str]], **kwargs: Any) -> tuple[Any, LLMResult]:
        messages = [
            {"role": "system", "content": "Respond with a single valid JSON object. No prose, no markdown."},
            *messages,
        ]
        result = self.chat(messages, json_mode=True, **kwargs)
        try:
            return _extract_json(result.text), result
        except ValueError:
            # One cheap repair attempt without cache.
            repair = self.chat(
                [
                    *messages,
                    {"role": "assistant", "content": result.text},
                    {"role": "user", "content": "That was not valid JSON. Return only the JSON object."},
                ],
                json_mode=True,
                temperature=0.0,
                bypass_cache=True,
            )
            return _extract_json(repair.text), repair


T = TypeVar("T", bound=BaseModel)


def validate_model(data: Any, model: type[T]) -> T:
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        raise ValueError(f"schema validation failed: {exc}") from exc


def try_chat(messages: list[dict[str, str]], **kwargs: Any) -> LLMResult | None:
    """Non-raising wrapper: every LLM feature must have a fallback path."""
    try:
        return Gateway().chat(messages, **kwargs)
    except Exception as exc:
        log_event(logger, "llm_unavailable", level=30, error=str(exc)[:300])
        return None
