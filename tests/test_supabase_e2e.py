"""End-to-end auth against a real Supabase stack (Option B).

Flow: GoTrue signup issues a real session token -> FastAPI verifies it via the
stack's JWKS endpoint (ES256) -> authenticated /me returns the same user id.

Auto-skips when the stack (default local Kong on :54321) is not reachable.
Set JOBPILOT_SUPABASE_URL to point at another project URL.
"""

from __future__ import annotations

import os
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient

STACK_URL = os.environ.get("JOBPILOT_SUPABASE_URL", "http://localhost:54321").rstrip(
    "/"
)


def _stack_up() -> bool:
    try:
        resp = httpx.get(f"{STACK_URL}/auth/v1/health", timeout=3)
        return resp.status_code == 200
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _stack_up(), reason="Supabase stack not reachable"
)


@pytest.fixture()
def jwks_client(monkeypatch):
    """Client in JWKS mode: no shared secret, keys fetched from the stack."""
    monkeypatch.delenv("SUPABASE_JWT_SECRET", raising=False)
    monkeypatch.setenv("SUPABASE_URL", STACK_URL)
    from app.config import get_settings

    get_settings.cache_clear()
    import app.api.auth as auth_mod

    auth_mod._jwk_client = None
    from app.api.main import app

    with TestClient(app) as c:
        yield c
    get_settings.cache_clear()


def test_real_gotoken_verifies_via_jwks(jwks_client: TestClient) -> None:
    # Prefer the typed settings: pydantic reads .env but does not export to
    # os.environ, so env-only lookup misses the configured key.
    from app.config import get_settings

    service_key = (
        get_settings().supabase_service_role_key
        or os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
    )
    if not service_key:
        pytest.skip("SUPABASE_SERVICE_ROLE_KEY not set")

    # 1. Real signup on the stack (auto-confirm enabled in local dev).
    email = f"e2e-{uuid.uuid4().hex}@jobpilot.test"
    signup = httpx.post(
        f"{STACK_URL}/auth/v1/signup",
        json={"email": email, "password": "E2e-Probe-Passw0rd!"},
        headers={"apikey": service_key},
        timeout=15,
    )
    assert signup.status_code == 200, f"signup status {signup.status_code}"
    session = signup.json()
    access_token = session.get("access_token")
    user_id = (session.get("user") or {}).get("id")
    assert access_token and user_id, "signup did not return a session"

    try:
        # 2. JWKS document is what the API will verify against.
        jwks = httpx.get(f"{STACK_URL}/auth/v1/.well-known/jwks.json", timeout=5)
        assert jwks.status_code == 200
        assert jwks.json().get("keys"), "empty JWKS"

        # 3. Real token opens protected routes; sub matches the GoTrue user.
        resp = jwks_client.get(
            "/me", headers={"Authorization": f"Bearer {access_token}"}
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["user_id"] == user_id

        # 4. Same token without Authorization still rejected.
        assert jwks_client.get("/me").status_code == 401
    finally:
        # Best-effort cleanup; admin API may reject this key format (logged
        # status only, response bodies may contain PII and are never printed).
        try:
            cleanup = httpx.delete(
                f"{STACK_URL}/auth/v1/admin/users/{user_id}",
                headers={"apikey": service_key, "Authorization": f"Bearer {service_key}"},
                timeout=10,
            )
            print(f"e2e cleanup auth user status={cleanup.status_code}")
        except httpx.HTTPError as exc:
            print(f"e2e cleanup skipped: {type(exc).__name__}")
