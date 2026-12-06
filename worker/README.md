# worker/

Phase 4 adds the scheduled freshness worker here:

- incremental fetch of every source
- dedupe by `content_hash` (unchanged rows only bump `last_seen`)
- re-embed only rows whose `embedding IS NULL`
- expire postings not seen in N runs (`status = 'closed'`)
- run as a separate container / GitHub Actions cron, not inside the API process

Phase 1 puts the reusable pieces in `app/ingestion/` and `app/embeddings.py`;
the worker will be a thin scheduler around those functions.
