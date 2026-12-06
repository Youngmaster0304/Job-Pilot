"""Supabase JWT verification -> user_id (FastAPI dependency).

Two verification modes, both driven by env (never hardcoded):
- JWKS (RS256): production. Keys fetched from SUPABASE_JWKS_URL, cached by PyJWT.
- Shared secret (HS256): SUPABASE_JWT_SECRET. Used for local tests and for
  Supabase projects where sharing the JWT secret is acceptable.

The service role key never appears here; it is server-side only and is read
solely by account deletion (app/api/account.py).
"""

from __future__ import annotations

from typing import Annotated

import jwt
from fastapi import Depends, Header, HTTPException
from jwt import PyJWKClient

from app.config import get_settings

# PyJWKClient caches the JWKS document internally (lifetime configurable).
_jwk_client: PyJWKClient | None = None


class AuthUnavailable(HTTPException):
    """Raised when auth is not configured (no secret and no JWKS URL)."""

    def __init__(self) -> None:
        super().__init__(
            status_code=503,
            detail="auth not configured: set SUPABASE_JWKS_URL or SUPABASE_JWT_SECRET",
        )


def _get_jwk_client() -> PyJWKClient:
    global _jwk_client
    settings = get_settings()
    url = settings.effective_jwks_url
    if not url:
        raise AuthUnavailable()
    if _jwk_client is None or _jwk_client.uri != url:
        _jwk_client = PyJWKClient(url, cache_keys=True, lifespan=3600)
    return _jwk_client


def decode_token(token: str) -> dict:
    """Verify signature + expiry and return the claims.

    Raises jwt.PyJWTError on any verification failure.
    """
    settings = get_settings()
    if settings.supabase_jwt_secret:
        return jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=["HS256"],
            audience="authenticated",
        )
    client = _get_jwk_client()
    signing_key = client.get_signing_key_from_jwt(token)
    return jwt.decode(
        token,
        signing_key.key,
        # Supabase local/newer cloud sign with ES256; older projects use RS256.
        algorithms=["ES256", "RS256"],
        audience="authenticated",
    )


async def require_user(authorization: Annotated[str | None, Header()] = None) -> str:
    """Return the authenticated user's id (JWT `sub`), or raise 401/503."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="missing bearer token")
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status_code=401, detail="missing bearer token")
    try:
        claims = decode_token(token)
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status_code=401, detail="token expired") from exc
    except AuthUnavailable:
        raise
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="invalid token") from exc
    sub = claims.get("sub")
    if not sub:
        raise HTTPException(status_code=401, detail="token has no sub claim")
    return str(sub)


UserDep = Annotated[str, Depends(require_user)]
