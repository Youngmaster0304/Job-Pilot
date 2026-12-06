"""How many golden-set judged job ids still exist after the corpus grew?"""

from __future__ import annotations

import json
from pathlib import Path

from app.db import close_pool, connection

rows = [
    json.loads(l)
    for l in Path("eval/golden_set.jsonl").read_text(encoding="utf-8").splitlines()
    if l.strip()
]
ids = {k for q in rows for k in q["judgments"]}
positive = {k for q in rows for k, v in q["judgments"].items() if v == 1}
with connection() as conn:
    found = {r["id"] for r in conn.execute("select id from jobs where id = any(%s)", (sorted(ids),)).fetchall()}
    found_pos = {r["id"] for r in conn.execute("select id from jobs where id = any(%s)", (sorted(positive),)).fetchall()}

print("judged ids:", len(ids), "present:", len(ids & found), "missing:", len(ids - found))
print("positive ids:", len(positive), "present:", len(positive & found), "missing:", len(positive - found_pos))
close_pool()
