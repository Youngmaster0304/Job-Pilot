"""Print corpus coverage: totals, countries, India cities, seniority, sources."""

from __future__ import annotations

from app.db import close_pool, connection

with connection() as conn:
    total = conn.execute("select count(*) as n from jobs where status='open'").fetchone()["n"]
    embedded = conn.execute(
        "select count(embedding) as n from jobs where status='open'"
    ).fetchone()["n"]
    print(f"open jobs: {total}  embedded: {embedded}")

    print("\nby source")
    for r in conn.execute(
        "select source, count(*) as n from jobs where status='open' group by 1 order by 2 desc"
    ).fetchall():
        print(f"  {r['source']:<18} {r['n']}")

    print("\nby country (top 20)")
    for r in conn.execute(
        """
        select coalesce(country,'UNKNOWN') as c, count(*) as n
        from jobs where status='open' group by 1 order by 2 desc limit 20
        """
    ).fetchall():
        print(f"  {r['c']:<10} {r['n']}")

    print("\nIndia cities (top 25)")
    for r in conn.execute(
        """
        select trim(split_part(coalesce(location,''), ',', 1)) as city, count(*) as n
        from jobs
        where status='open' and country='IN' and coalesce(location,'') <> ''
        group by 1 order by 2 desc limit 25
        """
    ).fetchall():
        print(f"  {r['city'][:40]:<42} {r['n']}")

    print("\nseniority")
    for r in conn.execute(
        "select seniority, count(*) as n from jobs where status='open' group by 1 order by 2 desc"
    ).fetchall():
        print(f"  {r['seniority']:<10} {r['n']}")

    print("\nintern/entry by country (top 10)")
    for r in conn.execute(
        """
        select coalesce(country,'UNKNOWN') as c, count(*) as n
        from jobs
        where status='open' and seniority in ('intern','entry')
        group by 1 order by 2 desc limit 10
        """
    ).fetchall():
        print(f"  {r['c']:<10} {r['n']}")
close_pool()
