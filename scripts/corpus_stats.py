"""Corpus statistics for the Phase 1 report (read-only)."""

from __future__ import annotations

import json

from app.db import close_pool, fetch_all, fetch_one


def main() -> None:
    totals = fetch_one(
        """
        select count(*) as jobs,
               count(embedding) as embedded,
               count(*) filter (where country = 'IN') as india,
               count(*) filter (where remote) as remote,
               count(*) filter (where seniority in ('intern','entry')) as early,
               count(*) filter (where seniority = 'intern') as interns,
               count(*) filter (where country = 'IN' and seniority in ('intern','entry')) as india_early,
               count(*) filter (where skills <> '{}') as with_skills,
               min(posted_at) as oldest,
               max(posted_at) as newest
        from jobs
        where status = 'open'
        """
    )
    by_source = fetch_all(
        "select source, count(*) as n, count(embedding) as embedded from jobs group by source order by n desc"
    )
    by_seniority = fetch_all(
        "select seniority, count(*) as n from jobs group by seniority order by n desc"
    )
    by_country = fetch_all(
        "select coalesce(country,'UNKNOWN') as country, count(*) as n from jobs group by country order by n desc limit 8"
    )
    top_skills = fetch_one(
        """
        select skill, count(*) as n
        from jobs, unnest(skills) as skill
        group by skill order by n desc limit 15
        """
    )
    skills_list = fetch_all(
        """
        select skill, count(*) as n
        from jobs, unnest(skills) as skill
        group by skill order by n desc limit 15
        """
    )
    out = {
        "totals": totals,
        "by_source": by_source,
        "by_seniority": by_seniority,
        "by_country": by_country,
        "top_skills": skills_list,
        "top_skill": top_skills,
    }
    print(json.dumps(out, indent=2, default=str))
    close_pool()


if __name__ == "__main__":
    main()
