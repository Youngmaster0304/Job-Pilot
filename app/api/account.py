"""Account routes: profile, alerts, notification prefs, merge, delete.

Ownership is enforced in every WHERE clause (user_id = %s) in addition to the
JWT dependency; sql/002_auth.sql enables RLS as defense in depth. PII rule:
this module never logs email addresses or resume content.
"""

from __future__ import annotations

import logging
import uuid
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.api.auth import UserDep
from app.config import get_settings
from app.db import connection

log = logging.getLogger("jobpilot.account")

router = APIRouter(prefix="", tags=["account"])


# --- request models ---------------------------------------------------------


class MergeFeedback(BaseModel):
    job_id: str = Field(min_length=1, max_length=200)
    type: str = Field(default="save", max_length=32)
    reason: str | None = Field(default=None, max_length=500)


class MergeRequest(BaseModel):
    job_ids: list[str] = Field(default_factory=list, max_length=500)
    feedback: list[MergeFeedback] = Field(default_factory=list, max_length=500)


class AlertsPatch(BaseModel):
    enabled: bool | None = None
    frequency: Literal["daily", "weekly"] | None = None
    min_score: float | None = Field(default=None, ge=0.0, le=1.0)


class NotificationPatch(BaseModel):
    channel: Literal["email", "telegram", "push"]
    enabled: bool | None = None
    frequency: Literal["daily", "weekly"] | None = None


# --- helpers ----------------------------------------------------------------


def _ensure_profile(conn, user_id: str) -> dict:
    row = conn.execute(
        """
        insert into profiles (id, user_id)
        values (%s, %s)
        on conflict (user_id) do update set updated_at = now()
        returning *
        """,
        (str(uuid.uuid4()), user_id),
    ).fetchone()
    assert row is not None
    return row


# --- routes -----------------------------------------------------------------


@router.get("/me")
def get_me(user_id: UserDep) -> dict:
    with connection() as conn:
        _ensure_profile(conn, user_id)
        profile = conn.execute(
            "select * from profiles where user_id = %s", (user_id,)
        ).fetchone()
        alerts = conn.execute(
            "select enabled, frequency, min_score, last_sent_at, updated_at "
            "from alert_settings where user_id = %s",
            (user_id,),
        ).fetchone()
        notifications = conn.execute(
            "select channel, enabled, frequency "
            "from notification_preferences where user_id = %s order by channel",
            (user_id,),
        ).fetchall()
    return {
        "user_id": user_id,
        "profile": profile,
        "alerts": alerts
        or {"enabled": False, "frequency": "weekly", "min_score": 0.6},
        "notifications": notifications,
    }


@router.patch("/me/alerts")
def patch_alerts(body: AlertsPatch, user_id: UserDep) -> dict:
    fields = body.model_dump(exclude_unset=True)
    if not fields:
        raise HTTPException(status_code=422, detail="no fields to update")
    with connection() as conn:
        _ensure_profile(conn, user_id)
        row = conn.execute(
            """
            insert into alert_settings (user_id, enabled, frequency, min_score)
            values (%s,
                    coalesce(%s, false),
                    coalesce(%s, 'weekly'),
                    coalesce(%s, 0.6))
            on conflict (user_id) do update set
              enabled = coalesce(%s, alert_settings.enabled),
              frequency = coalesce(%s, alert_settings.frequency),
              min_score = coalesce(%s, alert_settings.min_score),
              updated_at = now()
            returning enabled, frequency, min_score, updated_at
            """,
            (
                user_id,
                fields.get("enabled"),
                fields.get("frequency"),
                fields.get("min_score"),
                fields.get("enabled"),
                fields.get("frequency"),
                fields.get("min_score"),
            ),
        ).fetchone()
    assert row is not None
    return row


@router.get("/me/notifications")
def get_notifications(user_id: UserDep) -> list[dict]:
    with connection() as conn:
        rows = conn.execute(
            "select channel, enabled, frequency "
            "from notification_preferences where user_id = %s order by channel",
            (user_id,),
        ).fetchall()
    return rows


@router.patch("/me/notifications")
def patch_notifications(body: NotificationPatch, user_id: UserDep) -> dict:
    fields = body.model_dump(exclude_unset=True)
    enabled = fields.get("enabled")
    frequency = fields.get("frequency")
    with connection() as conn:
        _ensure_profile(conn, user_id)
        row = conn.execute(
            """
            insert into notification_preferences (user_id, channel, enabled, frequency)
            values (%s, %s, coalesce(%s, false), coalesce(%s, 'weekly'))
            on conflict (user_id, channel) do update set
              enabled = coalesce(%s, notification_preferences.enabled),
              frequency = coalesce(%s, notification_preferences.frequency)
            returning channel, enabled, frequency
            """,
            (user_id, body.channel, enabled, frequency, enabled, frequency),
        ).fetchone()
    assert row is not None
    return row


@router.post("/auth/merge-anonymous")
def merge_anonymous(body: MergeRequest, user_id: UserDep) -> dict:
    """Move anonymous/local saves and feedback into the signed-in account."""
    with connection() as conn:
        with conn.transaction():
            _ensure_profile(conn, user_id)
            profile = conn.execute(
                "select id from profiles where user_id = %s", (user_id,)
            ).fetchone()
            assert profile is not None
            profile_id = profile["id"]

            saved = 0
            if body.job_ids:
                existing = conn.execute(
                    "select id from jobs where id = any(%s)",
                    (list(dict.fromkeys(body.job_ids)),),
                ).fetchall()
                valid_ids = [r["id"] for r in existing]
                if valid_ids:
                    saved = conn.execute(
                        """
                        insert into saved_jobs (user_id, job_id)
                        select %s, unnest(%s::text[])
                        on conflict do nothing
                        """,
                        (user_id, valid_ids),
                    ).rowcount

            feedback = 0
            if body.feedback:
                valid = conn.execute(
                    "select id from jobs where id = any(%s)",
                    ([f.job_id for f in body.feedback],),
                ).fetchall()
                valid_set = {r["id"] for r in valid}
                for item in body.feedback:
                    if item.job_id not in valid_set:
                        continue
                    feedback += conn.execute(
                        """
                        insert into feedback_events (user_id, profile_id, job_id, type, reason)
                        values (%s, %s, %s, %s, %s)
                        """,
                        (user_id, profile_id, item.job_id, item.type, item.reason),
                    ).rowcount

    log.info("merge-anonymous user=%s saved=%d feedback=%d", user_id, saved, feedback)
    return {"saved": saved, "feedback": feedback}


@router.delete("/me")
def delete_me(user_id: UserDep) -> dict:
    """Delete everything the account owns. Idempotent."""
    deleted: dict[str, int] = {}
    with connection() as conn:
        with conn.transaction():
            # threads first; messages cascade via FK on delete cascade.
            deleted["threads"] = conn.execute(
                "delete from threads where user_id = %s", (user_id,)
            ).rowcount
            for table in (
                "profiles",
                "saved_jobs",
                "feedback_events",
                "alert_settings",
                "notification_preferences",
                "resume_versions",
                "applications",
            ):
                deleted[table] = conn.execute(
                    f"delete from {table} where user_id = %s", (user_id,)
                ).rowcount

    # Best effort: remove the Supabase auth user too. Service key stays
    # server-side; response bodies are never logged (may contain PII).
    settings = get_settings()
    auth_user_deleted = False
    if settings.supabase_url and settings.supabase_service_role_key:
        try:
            resp = httpx.delete(
                f"{settings.supabase_url.rstrip('/')}/auth/v1/admin/users/{user_id}",
                headers={
                    "apikey": settings.supabase_service_role_key,
                    "Authorization": f"Bearer {settings.supabase_service_role_key}",
                },
                timeout=10.0,
            )
            auth_user_deleted = resp.status_code in (200, 404)
            if not auth_user_deleted:
                log.warning(
                    "delete-me: auth user delete failed status=%d", resp.status_code
                )
        except httpx.HTTPError as exc:
            log.warning("delete-me: auth user delete error: %s", type(exc).__name__)

    log.info("delete-me user=%s auth_user_deleted=%s", user_id, auth_user_deleted)
    return {"deleted": deleted, "auth_user_deleted": auth_user_deleted}
