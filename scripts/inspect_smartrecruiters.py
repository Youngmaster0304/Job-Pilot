import json

import httpx

c = httpx.Client(timeout=30, headers={"User-Agent": "JobPilot/0.1"})
lst = c.get("https://api.smartrecruiters.com/v1/companies/Swiggy/postings?limit=2").json()
print("LIST KEYS", list(lst))
print(json.dumps(lst["content"][0], indent=1)[:1500])
pid = lst["content"][0]["id"]
d = c.get(f"https://api.smartrecruiters.com/v1/companies/Swiggy/postings/{pid}").json()
print("\nDETAIL KEYS", list(d))
print(json.dumps({k: d.get(k) for k in ("name", "company", "location", "releasedDate", "typeOfEmployment", "jobAd", "ref")}, indent=1)[:2000])
