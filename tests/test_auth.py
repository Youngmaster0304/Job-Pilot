"""Phase A: auth guards, account routes, merge-anonymous, DELETE /me.

JWT tests use HS256 (SUPABASE_JWT_SECRET) so they run without network access
to a JWKS endpoint; verification code paths are shared with JWKS mode.
DB-backed tests skip cleanly when the schema is not applied.
"""

from __future__ import annotations

import time
import uuid

import jwt
import pytest
from fastapi.testclient import TestClient

SECRET = "jobpilot-test-secret-not-for-production"


# --- fixtures ---------------------------------------------------------------


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("SUPABASE_JWT_SECRET", SECRET)
    monkeypatch.delenv("SUPABASE_JWKS_URL", raising=False)
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    from app.config import get_settings

    get_settings.cache_clear()
    import app.api.auth as auth_mod

    auth_mod._jwk_client = None
    with TestClient(app_module_app()) as c:
        yield c
    get_settings.cache_clear()


def app_module_app():
    from app.api.main import app

    return app


def token_for(sub: str, *, secret: str = SECRET, exp_s: int = 3600) -> str:
    now = int(time.time())
    return jwt.encode(
        {"sub": sub, "aud": "authenticated", "iat": now, "exp": now + exp_s},
        secret,
        algorithm="HS256",
    )


def auth_headers(sub: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token_for(sub)}"}


def db_ready() -> bool:
    try:
        from app.db import fetch_one

        fetch_one("select to_regprocedure('auth.uid()') as f")
        return True
    except Exception:
        return False


requires_db = pytest.mark.skipif(not db_ready(), reason="schema not applied")


def make_job() -> str:
    """Insert a minimal job row; returns its id (cleaned up by callers)."""
    from app.db import execute

    job_id = f"test:{uuid.uuid4()}"
    execute(
        """
        insert into jobs (id, source, external_id, title, company, description,
                          url, content_hash)
        values (%s, 'test', %s, 'QA Engineer', 'Acme', 'desc', 'http://x', 'h')
        """,
        (job_id, job_id),
    )
    return job_id


# --- guard tests (no DB required) ------------------------------------------


def test_me_requires_token(client: TestClient) -> None:
    assert client.get("/me").status_code == 401


def test_me_rejects_garbage_token(client: TestClient) -> None:
    resp = client.get("/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert resp.status_code == 401


def test_me_rejects_wrong_secret(client: TestClient) -> None:
    resp = client.get(
        "/me", headers={"Authorization": f"Bearer {token_for('u1', secret='other')}"}
    )
    assert resp.status_code == 401


def test_me_rejects_expired_token(client: TestClient) -> None:
    resp = client.get("/me", headers=auth_headers_exp(-10))
    assert resp.status_code == 401
    assert "expired" in resp.json()["detail"]


def auth_headers_exp(exp_s: int) -> dict[str, str]:
    now = int(time.time())
    tok = jwt.encode(
        {"sub": "u1", "aud": "authenticated", "iat": now - 100, "exp": now + exp_s},
        SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {tok}"}


def test_resume_endpoints_require_auth(client: TestClient) -> None:
    body = {"resume_text": "x", "jd_text": "y"}
    assert client.post("/resume/analyze", json=body).status_code == 401
    assert client.post("/resume/tailor", json=body).status_code == 401


def test_search_stays_public(client: TestClient) -> None:
    resp = client.get("/search", params={"q": "python", "k": 1})
    assert resp.status_code == 200


def test_unconfigured_auth_returns_503(client: TestClient, monkeypatch) -> None:
    # Clear every auth config source: the repo .env sets SUPABASE_URL (which
    # would derive a JWKS URL -> 401 instead of 503), so disable the env file
    # too, not just the process env vars.
    from app.config import Settings, get_settings

    monkeypatch.setitem(Settings.model_config, "env_file", None)
    monkeypatch.delenv("SUPABASE_JWT_SECRET", raising=False)
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_JWKS_URL", raising=False)

    get_settings.cache_clear()
    try:
        resp = client.get("/me", headers=auth_headers("u1"))
        assert resp.status_code == 503
    finally:
        get_settings.cache_clear()


# --- account routes (DB required) ------------------------------------------


@requires_db
def test_me_creates_profile_and_defaults(client: TestClient) -> None:
    sub = str(uuid.uuid4())
    resp = client.get("/me", headers=auth_headers(sub))
    assert resp.status_code == 200
    data = resp.json()
    assert data["user_id"] == sub
    assert data["profile"]["user_id"] == sub
    assert data["alerts"] == {"enabled": False, "frequency": "weekly", "min_score": 0.6}
    assert data["notifications"] == []


@requires_db
def test_alerts_patch_persists(client: TestClient) -> None:
    sub = str(uuid.uuid4())
    resp = client.patch(
        "/me/alerts",
        headers=auth_headers(sub),
        json={"enabled": True, "frequency": "daily", "min_score": 0.75},
    )
    assert resp.status_code == 200
    assert resp.json() == {
        "enabled": True,
        "frequency": "daily",
        "min_score": 0.75,
        **{k: v for k, v in resp.json().items() if k in ("updated_at",)},
    }
    me = client.get("/me", headers=auth_headers(sub)).json()
    assert me["alerts"]["enabled"] is True
    assert me["alerts"]["min_score"] == 0.75


@requires_db
def test_alerts_patch_rejects_bad_values(client: TestClient) -> None:
    sub = str(uuid.uuid4())
    resp = client.patch(
        "/me/alerts", headers=auth_headers(sub), json={"frequency": "hourly"}
    )
    assert resp.status_code == 422
    resp = client.patch("/me/alerts", headers=auth_headers(sub), json={"min_score": 1.5})
    assert resp.status_code == 422


@requires_db
def test_merge_anonymous_moves_saves_and_feedback(client: TestClient) -> None:
    sub = str(uuid.uuid4())
    job_a, job_b = make_job(), make_job()
    try:
        resp = client.post(
            "/auth/merge-anonymous",
            headers=auth_headers(sub),
            json={
                "job_ids": [job_a, job_b, "test:does-not-exist"],
                "feedback": [
                    {"job_id": job_a, "type": "thumb_up", "reason": "good match"},
                    {"job_id": "test:missing", "type": "save"},
                ],
            },
        )
        assert resp.status_code == 200
        assert resp.json() == {"saved": 2, "feedback": 1}

        from app.db import fetch_all

        saved = fetch_all(
            "select job_id from saved_jobs where user_id = %s", (sub,)
        )
        assert {r["job_id"] for r in saved} == {job_a, job_b}

        # idempotent: merging again does not duplicate saves
        resp = client.post(
            "/auth/merge-anonymous",
            headers=auth_headers(sub),
            json={"job_ids": [job_a]},
        )
        assert resp.json()["saved"] == 0
    finally:
        from app.db import execute

        execute("delete from jobs where id = any(%s)", ([job_a, job_b],))


@requires_db
def test_delete_me_completeness(client: TestClient) -> None:
    from app.db import execute, fetch_all

    sub_a = str(uuid.uuid4())
    sub_b = str(uuid.uuid4())
    job = make_job()
    # One statement per execute: psycopg uses the extended protocol when
    # parameters are present, which forbids multi-statement strings.
    seed_statements = [
        "insert into profiles (id, user_id) values (%(pid)s, %(sub)s)",
        "insert into saved_jobs (user_id, job_id) values (%(sub)s, %(job)s)",
        "insert into feedback_events (user_id, profile_id, job_id, type) "
        "values (%(sub)s, %(pid)s, %(job)s, 'save')",
        "insert into threads (id, user_id, profile_id) values (%(tid)s, %(sub)s, %(pid)s)",
        "insert into messages (thread_id, role, content) "
        "values (%(tid)s, 'user', '{}'::jsonb)",
        "insert into alert_settings (user_id, enabled) values (%(sub)s, true)",
        "insert into notification_preferences (user_id, channel, enabled) "
        "values (%(sub)s, 'email', true)",
        "insert into resume_versions (user_id, job_id) values (%(sub)s, %(job)s)",
        "insert into applications (user_id, job_id, status) "
        "values (%(sub)s, %(job)s, 'applied')",
    ]
    for sub in (sub_a, sub_b):
        params = {
            "sub": sub,
            "pid": str(uuid.uuid4()),
            "tid": str(uuid.uuid4()),
            "job": job,
        }
        from app.db import connection

        with connection() as conn:
            for stmt in seed_statements:
                conn.execute(stmt, params)
            conn.commit()

    resp = client.request("DELETE", "/me", headers=auth_headers(sub_a))
    assert resp.status_code == 200
    deleted = resp.json()["deleted"]
    for table in (
        "profiles",
        "saved_jobs",
        "feedback_events",
        "threads",
        "alert_settings",
        "notification_preferences",
        "resume_versions",
        "applications",
    ):
        assert deleted[table] >= 1, f"{table} not deleted: {deleted}"

    for table in (
        "profiles",
        "saved_jobs",
        "feedback_events",
        "threads",
        "alert_settings",
        "notification_preferences",
        "resume_versions",
        "applications",
    ):
        rows = fetch_all(f"select 1 from {table} where user_id = %s", (sub_a,))
        assert rows == [], f"{table} still has rows for deleted user"
    assert fetch_all("select 1 from messages where thread_id in "
                     "(select id from threads where user_id = %s)", (sub_a,)) == []

    # user B untouched
    for table in ("profiles", "saved_jobs", "applications"):
        rows = fetch_all(f"select 1 from {table} where user_id = %s", (sub_b,))
        assert rows, f"{table} lost rows for user B"

    # idempotent: second delete is a no-op
    resp = client.request("DELETE", "/me", headers=auth_headers(sub_a))
    assert resp.status_code == 200

    execute("delete from jobs where id = %s", (job,))
    from app.db import connection

    with connection() as conn:
        conn.execute("delete from profiles where user_id = %s", (sub_b,))
        conn.execute("delete from applications where user_id = %s", (sub_b,))
        conn.execute("delete from saved_jobs where user_id = %s", (sub_b,))
        conn.execute("delete from feedback_events where user_id = %s", (sub_b,))
        conn.execute("delete from threads where user_id = %s", (sub_b,))
        conn.execute("delete from alert_settings where user_id = %s", (sub_b,))
        conn.execute("delete from notification_preferences where user_id = %s", (sub_b,))
        conn.commit()
