"""Backfill country/remote from stored location+description after detection fixes."""

from __future__ import annotations

from app.db import close_pool, connection
from app.text import detect_country, detect_remote


def main() -> None:
    with connection() as conn:
        rows = conn.execute(
            "select id, location, remote, country, description from jobs"
        ).fetchall()
        updates = []
        for row in rows:
            remote = detect_remote(row["location"] or "", row["description"] or "")
            country = detect_country(row["location"], remote, row["description"] or "")
            if remote != row["remote"] or country != row["country"]:
                updates.append((remote, country, row["id"]))
        with conn.cursor() as cur:
            cur.executemany(
                "update jobs set remote = %s, country = %s where id = %s", updates
            )
        print(f"updated {len(updates)} of {len(rows)} rows")
        for row in conn.execute(
            "select coalesce(country,'NULL') c, count(*) n from jobs group by 1 order by n desc"
        ).fetchall():
            print(row)
    close_pool()


if __name__ == "__main__":
    main()
