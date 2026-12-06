from __future__ import annotations

import json

import httpx

URLS = {
    "remotive": "https://remotive.com/api/remote-jobs?limit=1",
    "remoteok": "https://remoteok.com/api",
    "himalayas": "https://himalayas.app/jobs/api?limit=1",
    "arbeitnow": "https://www.arbeitnow.com/api/job-board-api",
    "jobicy": "https://jobicy.com/api/v2/remote-jobs?count=1",
}

client = httpx.Client(timeout=30, headers={"User-Agent": "JobPilot/0.1"})
for name, url in URLS.items():
    try:
        data = client.get(url).json()
        if isinstance(data, list):
            item = data[1] if name == "remoteok" and len(data) > 1 else data[0]
        else:
            key = next((k for k in ("jobs", "data", "results") if isinstance(data.get(k), list)), None)
            item = data[key][0] if key else data
        print(f"=== {name} type={type(data).__name__} keys={list(item)[:25]}")
        print(json.dumps(item, indent=1)[:1200])
    except Exception as exc:
        print(f"=== {name} FAIL {str(exc)[:150]}")
