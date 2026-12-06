from app.db import close_pool, connection

with connection() as conn:
    rows = conn.execute(
        """
        select pid, state, wait_event_type, wait_event,
               now() - query_start as dur, left(query, 120) as q
        from pg_stat_activity
        where datname = current_database() and pid <> pg_backend_pid()
        order by query_start nulls last
        """
    ).fetchall()
for r in rows:
    print(f"{r['pid']:>7} {str(r['state']):<10} {str(r['wait_event_type']):<8} {str(r['wait_event']):<18} {r['dur']} {r['q']}")
close_pool()
