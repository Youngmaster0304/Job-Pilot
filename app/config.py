"""Typed application configuration loaded from environment / .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    app_env: str = "local"
    log_level: str = "INFO"

    database_url: str = "postgresql://jobpilot:jobpilot@localhost:5433/jobpilot"

    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dim: int = 384
    embedding_batch_size: int = 64
    embedding_threads: int = 4
    reranker_model: str = "BAAI/bge-reranker-base"

    # OpenRouter + NVIDIA are primary; Gemini + Groq are fallbacks.
    llm_provider_order: str = "openrouter,nvidia,gemini,groq"
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "qwen/qwen3.8-27b"
    gemini_api_key: str = ""
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    gemini_model: str = "gemini-3.1-flash-lite"
    nvidia_api_key: str = ""
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvidia_model: str = "minimaxai/minimax-m3.1-flash"
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "nvidia/nemotron-3.5-super-vl:free"

    judge_provider: str = "gemini"
    judge_model: str = "gemini-3.1-flash-lite"

    llm_timeout_seconds: float = 20.0
    llm_max_output_tokens: int = 700
    llm_daily_token_budget: int = 100_000

    greenhouse_boards_file: str = "config/boards.yaml"
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    adzuna_country: str = "in"
    adzuna_pages: int = 5
    adzuna_results_per_page: int = 50

    ingest_user_agent: str = "JobPilot/0.1"
    ingest_request_delay_ms: int = 250

    cors_origins: str = "http://localhost:3000"
    rate_limit_per_minute: int = 60

    # --- Supabase Auth (Phase A). All optional; auth endpoints return 503 when unset. ---
    supabase_url: str = ""                      # e.g. https://xyz.supabase.co
    supabase_jwks_url: str = ""                 # default: {supabase_url}/.well-known/jwks.json
    supabase_jwt_secret: str = ""               # HS256 fallback (local tests); prefer JWKS
    supabase_service_role_key: str = ""         # server-side only; account deletion only
    google_client_id: str = ""                  # OAuth: scopes openid/email/profile ONLY
    google_client_secret: str = ""

    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"
    posthog_key: str = ""
    posthog_host: str = "https://us.i.posthog.com"

    rrf_k: int = Field(default=60, ge=1)
    fusion_fts_weight: float = Field(default=0.25, ge=0.0, le=10.0)
    fusion_dense_weight: float = Field(default=1.0, ge=0.0, le=10.0)

    @property
    def provider_order(self) -> list[str]:
        return [p.strip() for p in self.llm_provider_order.split(",") if p.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def effective_jwks_url(self) -> str:
        if self.supabase_jwks_url:
            return self.supabase_jwks_url
        if self.supabase_url:
            # Supabase serves JWKS under the auth API path:
            # {project_url}/auth/v1/.well-known/jwks.json
            return self.supabase_url.rstrip("/") + "/auth/v1/.well-known/jwks.json"
        return ""

    def provider_conf(self, name: str) -> tuple[str, str, str] | None:
        """Return (base_url, api_key, model) for a provider, or None if unset."""
        conf = {
            "groq": (self.groq_base_url, self.groq_api_key, self.groq_model),
            "gemini": (self.gemini_base_url, self.gemini_api_key, self.gemini_model),
            "nvidia": (self.nvidia_base_url, self.nvidia_api_key, self.nvidia_model),
            "openrouter": (
                self.openrouter_base_url,
                self.openrouter_api_key,
                self.openrouter_model,
            ),
        }.get(name)
        if conf is None or not conf[1]:
            return None
        return conf


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
