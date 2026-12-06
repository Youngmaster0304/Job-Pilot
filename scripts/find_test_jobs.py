"""Find a handful of India/remote intern or entry AI/ML jobs for manual testing."""

from __future__ import annotations

from app.db import close_pool, connection

with connection() as conn:
    rows = conn.execute(
        """
        select id, title, company, location, seniority, country
        from jobs
        where (seniority in ('intern','entry') or lower(title) like '%intern%')
          and (country = 'IN' or country = 'REMOTE' or lower(location) like '%india%')
        order by (country = 'IN') desc, posted_at desc nulls last
        limit 12
        """
    ).fetchall()
for r in rows:
    print(f"{r['id']:<40} {r['seniority']:<7} {r['country'] or '-':<7} {r['title'][:52]:<54} {r['company'][:24]}")
close_pool()
