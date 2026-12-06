"""Probe additional public job APIs for worldwide/India coverage."""

from __future__ import annotations

import httpx

client = httpx.Client(timeout=30, headers={"User-Agent": "JobPilot/0.1 (+https://github.com/Youngmaster0304/Job-Pilot)"})

tests = {
    "themuse": "https://www.themuse.com/api/public/jobs?page=1",
    "smartrecruiters_visa": "https://api.smartrecruiters.com/v1/companies/Visa/postings?limit=3",
    "smartrecruiters_bosch": "https://api.smartrecruiters.com/v1/companies/Bosch/postings?limit=3",
    "recruitee": "https://workspace.recruitee.com/api/offers/",
    "workable_widget": "https://apply.workable.com/api/v1/widget/accounts/plaid",
    "workable_jobs": "https://apply.workable.com/api/v1/widget/accounts/plaid?details=true",
    "jobicy_all": "https://jobicy.com/api/v2/remote-jobs?count=3&geo=anywhere",
    "himalayas_global": "https://himalayas.app/jobs/api?limit=3",
}

for name, url in tests.items():
    try:
        r = client.get(url)
        body = r.text[:180].replace("\n", " ")
        print(f"{name:26} {r.status_code} {len(r.content):>7}B {body}")
    except Exception as exc:
        print(f"{name:26} ERR {str(exc)[:120]}")
