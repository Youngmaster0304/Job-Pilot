"""Find AI/ML-oriented intern or entry jobs (India or remote)."""

from __future__ import annotations

from app.db import close_pool, connection

with connection() as conn:
    rows = conn.execute(
        """
        select id, title, company, location, seniority, country
        from jobs
        where (lower(title) like '%machine learning%' or lower(title) like '% ai %'
               or lower(title) like 'ai %' or lower(title) like '%ml %'
               or lower(title) like '%data scien%' or lower(title) like '%deep learning%')
          and (seniority in ('intern','entry') or lower(title) like '%intern%'
               or lower(title) like '%junior%' or lower(title) like '%fresher%')
        order by (country = 'IN') desc, (country = 'REMOTE') desc, posted_at desc nulls last
        limit 15
        """
    ).fetchall()
for r in rows:
    print(f"{r['id']:<40} {r['seniority']:<7} {(r['country'] or '-'):<7} {r['title'][:50]:<52} {r['company'][:22]}")
close_pool()
