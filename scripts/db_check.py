"""Smoke check: schema exists, pgvector enabled, row counts."""

from app.db import close_pool, fetch_one, init_schema


def main() -> None:
    init_schema()
    tables = fetch_one(
        "select count(*) as n from information_schema.tables where table_schema = 'public'"
    )
    vector = fetch_one("select extversion from pg_extension where extname = 'vector'")
    jobs = fetch_one("select count(*) as n from jobs")
    print(f"tables={tables['n']} pgvector={vector['extversion']} jobs={jobs['n']}")
    close_pool()


if __name__ == "__main__":
    main()
