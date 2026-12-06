from app.db import close_pool, fetch_all


def main() -> None:
    rows = fetch_all(
        "select pid, state, wait_event_type, wait_event, left(query, 70) as q, "
        "round(extract(epoch from (now() - query_start))::numeric, 1) as dur_s "
        "from pg_stat_activity where datname = 'jobpilot' and state <> 'idle'"
    )
    for row in rows:
        print(row)
    close_pool()


if __name__ == "__main__":
    main()
