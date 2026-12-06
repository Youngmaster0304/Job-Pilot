"""RLS isolation tests: user A cannot read or write user B's rows.

Runs against the configured Postgres with a non-owner role (RLS only applies
to non-owners, matching how Supabase's `authenticated` role operates).
auth.uid() reads request.jwt.claim.sub, exactly like Supabase's function.
Skips cleanly when the database or schema is unavailable.
"""

from __future__ import annotations

import uuid
from contextlib import contextmanager

import pytest

ROLE = "jobpilot_rls_test"
USER_A = "00000000-0000-4000-8000-00000000000a"
USER_B = "00000000-0000-4000-8000-00000000000b"

OWNED_TABLES = [
    "profiles",
    "saved_jobs",
    "feedback_events",
    "threads",
    "alert_settings",
    "notification_preferences",
    "resume_versions",
    "applications",
]


def _db_ready() -> bool:
    try:
        from app.db import fetch_one

        fetch_one("select to_regprocedure('auth.uid()') as f")
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _db_ready(), reason="schema not applied")


def _clear_ab_rows(conn) -> None:
    """Remove any A/B rows left behind (e.g. by a crashed earlier run).

    Order matters: children first, then profiles (feedback_events.threads
    reference it without ON DELETE CASCADE).
    """
    for table in (
        "messages",
        "feedback_events",
        "threads",
        "profiles",
        "saved_jobs",
        "alert_settings",
        "notification_preferences",
        "resume_versions",
        "applications",
    ):
        if table == "messages":
            conn.execute(
                "delete from messages where thread_id in "
                "(select id from threads where user_id in (%s, %s))",
                (USER_A, USER_B),
            )
        else:
            conn.execute(
                f"delete from {table} where user_id in (%s, %s)", (USER_A, USER_B)
            )


@pytest.fixture()
def rls_env():
    """Create the non-owner role + grants, seed A/B rows, clean up after."""
    from app.db import connection

    with connection() as conn:
        try:
            conn.execute(
                f"""
                do $$
                begin
                  if not exists (select 1 from pg_roles where rolname = '{ROLE}') then
                    create role {ROLE};
                  end if;
                end $$;
                """
            )
            conn.execute(f"grant usage on schema public to {ROLE}")
            conn.execute(
                f"grant select, insert, update, delete on all tables in schema public to {ROLE}"
            )
            conn.execute(
                f"grant usage, select on all sequences in schema public to {ROLE}"
            )
        except Exception as exc:  # not superuser -> cannot test RLS roles
            pytest.skip(f"cannot create test role: {type(exc).__name__}")

        # A crashed earlier run can leave rows behind; clear them first so the
        # fixture is idempotent.
        _clear_ab_rows(conn)
        conn.commit()

        job_id = f"test:{uuid.uuid4()}"
        conn.execute(
            """
            insert into jobs (id, source, external_id, title, company,
                              description, url, content_hash)
            values (%s, 'test', %s, 'RLS Probe', 'Acme', 'd', 'http://x', 'h')
            """,
            (job_id, job_id),
        )
        for sub in (USER_A, USER_B):
            conn.execute(
                "insert into profiles (id, user_id) values (%s, %s)",
                (str(uuid.uuid4()), sub),
            )
            conn.execute(
                "insert into saved_jobs (user_id, job_id) values (%s, %s)",
                (sub, job_id),
            )
            conn.execute(
                "insert into alert_settings (user_id, enabled) values (%s, true)",
                (sub,),
            )
            conn.execute(
                "insert into notification_preferences (user_id, channel, enabled) "
                "values (%s, 'email', true)",
                (sub,),
            )
            conn.execute(
                "insert into resume_versions (user_id) values (%s)", (sub,)
            )
            conn.execute(
                "insert into applications (user_id, job_id, status) "
                "values (%s, %s, 'saved')",
                (sub, job_id),
            )
            tid = str(uuid.uuid4())
            conn.execute(
                "insert into threads (id, user_id) values (%s, %s)", (tid, sub)
            )
            conn.execute(
                "insert into messages (thread_id, role, content) "
                "values (%s, 'user', '{\"seed\": true}'::jsonb)",
                (tid,),
            )
            conn.execute(
                "insert into feedback_events (user_id, profile_id, job_id, type) "
                "select %s, id, %s, 'save' from profiles where user_id = %s",
                (sub, job_id, sub),
            )
        conn.commit()

    yield job_id

    with connection() as conn:
        conn.execute("delete from jobs where id = %s", (job_id,))
        _clear_ab_rows(conn)
        conn.commit()


@contextmanager
def as_user(sub: str):
    """Switch the session to the test role with a JWT claim for `sub`."""
    from app.db import connection

    with connection() as conn:
        conn.execute(
            "select set_config('request.jwt.claim.sub', %s, false)", (sub,)
        )
        conn.execute(f"set role {ROLE}")
        try:
            yield conn
        finally:
            # Rollback first: after a policy violation the transaction is
            # aborted and only ROLLBACK/RESET are allowed.
            conn.rollback()
            conn.execute("reset role")
            conn.execute(
                "select set_config('request.jwt.claim.sub', '', false)"
            )
            conn.commit()


def test_policies_exist_on_all_user_tables() -> None:
    from app.db import fetch_all

    pols = {
        r["policyname"]
        for r in fetch_all(
            "select policyname from pg_policies where schemaname = 'public'"
        )
    }
    for table in OWNED_TABLES:
        assert f"{table}_own" in pols, f"missing RLS policy on {table}"
    assert "messages_own" in pols


def test_user_a_sees_only_own_rows(rls_env: str) -> None:
    with as_user(USER_A) as conn:
        profiles = conn.execute("select user_id from profiles").fetchall()
        assert [str(r["user_id"]) for r in profiles] == [USER_A]

        saved = conn.execute("select user_id from saved_jobs").fetchall()
        assert {str(r["user_id"]) for r in saved} == {USER_A}

        alerts = conn.execute("select user_id from alert_settings").fetchall()
        assert {str(r["user_id"]) for r in alerts} == {USER_A}

        versions = conn.execute("select user_id from resume_versions").fetchall()
        assert {str(r["user_id"]) for r in versions} == {USER_A}

        # messages visible only through own threads
        msgs = conn.execute(
            """
            select t.user_id from messages m
            join threads t on t.id = m.thread_id
            """
        ).fetchall()
        assert {str(r["user_id"]) for r in msgs} == {USER_A}


def test_legacy_anonymous_rows_invisible(rls_env: str) -> None:
    """Rows with user_id NULL (anonymous history) are visible to no one."""
    from app.db import connection

    with connection() as conn:
        conn.execute(
            "insert into feedback_events (user_id, profile_id, job_id, type) "
            "select null, id, %s, 'save' from profiles where user_id = %s",
            (rls_env, USER_A),
        )
        conn.commit()

    with as_user(USER_A) as conn:
        rows = conn.execute(
            "select id from feedback_events where user_id is null"
        ).fetchall()
        assert rows == []


def test_cross_user_update_is_filtered(rls_env: str) -> None:
    with as_user(USER_A) as conn:
        n = conn.execute(
            "update alert_settings set enabled = false where user_id = %s",
            (USER_B,),
        ).rowcount
        assert n == 0

    from app.db import fetch_one

    row = fetch_one(
        "select enabled from alert_settings where user_id = %s", (USER_B,)
    )
    assert row is not None and row["enabled"] is True


def test_cross_user_delete_is_filtered(rls_env: str) -> None:
    with as_user(USER_A) as conn:
        n = conn.execute(
            "delete from saved_jobs where user_id = %s", (USER_B,)
        ).rowcount
        assert n == 0

    from app.db import fetch_one

    row = fetch_one(
        "select 1 from saved_jobs where user_id = %s", (USER_B,)
    )
    assert row is not None


def test_inserting_as_other_user_is_rejected(rls_env: str) -> None:
    with as_user(USER_A) as conn:
        with pytest.raises(Exception) as excinfo:
            conn.execute(
                "insert into saved_jobs (user_id, job_id) values (%s, %s)",
                (USER_B, rls_env),
            )
        assert "row-level security" in str(excinfo.value).lower()
        conn.rollback()


def test_message_into_foreign_thread_is_rejected(rls_env: str) -> None:
    # A cannot discover B's thread ids through RLS; inserting with a guessed
    # uuid must violate the WITH CHECK policy.
    foreign_thread = _foreign_thread_id()
    if foreign_thread is None:
        pytest.skip("no foreign thread to probe")

    with as_user(USER_A) as conn:
        with pytest.raises(Exception) as excinfo:
            conn.execute(
                "insert into messages (thread_id, role, content) "
                "values (%s, 'user', '{}'::jsonb)",
                (foreign_thread,),
            )
        assert "row-level security" in str(excinfo.value).lower()
        conn.rollback()


def _foreign_thread_id() -> str | None:
    from app.db import fetch_one

    row = fetch_one(
        "select id from threads where user_id = %s", (USER_B,)
    )
    return str(row["id"]) if row else None
