"""Probe ATS slugs for India-heavy employers across Greenhouse/Lever/Ashby."""

from __future__ import annotations

import concurrent.futures as cf

import httpx

GREENHOUSE = "https://boards-api.greenhouse.io/v1/boards/{token}/jobs"
LEVER = "https://api.lever.co/v0/postings/{token}?mode=json"
ASHBY = "https://api.ashbyhq.com/posting-api/job-board/{token}"

CANDIDATES = [
    # Indian product startups / scaleups
    "razorpay", "zepto", "swiggy", "zomato", "flipkart", "phonepe", "paytm", "nykaa",
    "dream11", "games24x7", "myntra", "olacabs", "olaelectric", "postman", "browserstack",
    "freshworks", "chargebee", "hasura", "atlan", "unacademy", "vedantu", "byjus",
    "physicswallah", "sharechat", "dailyhunt", "jupiter", "fi-money", "openfinancial",
    "cleartax", "innovaccer", "healthifyme", "cultfit", "lenskart", "boAt", "mpl",
    "smallcase", "zerodha", "upstox", "groww", "cred", "meesho", "zeta", "sarvam",
    "slice", "glance", "observeai", "sigmoid", "turing", "piedpiper", "navi",
    "khatabook", "okcredit", "urbancompany", "spinny", "cars24", "acko", "digit",
    "policybazaar", "paisabazaar", "magicbricks", "housing", "noBroker", "porter",
    "delhivery", "shiprocket", "moglix", "udaan", "ninjacart", "dehaat", "ninja",
    "wysa", "haptik", "yellow-ai", "observe-ai", "mad-street-den", "zeta-suite",
    # Global firms with large India engineering centres
    "google", "microsoft", "amazon", "adobe", "salesforce", "oracle", "sap",
    "servicenow", "atlassian", "twilio", "stripe", "uber", "airbnb", "booking",
    "expedia", "ebay", "paypal", "intuit", "workday", "snowflake", "databricks",
    "confluent", "hashicorp", "mongodb", "elastic", "canonical", "gitlab", "grafana",
    "postman-inc", "sumologic", "freshworks-inc", "zoho", "chargebee-inc",
    "thoughtworks", "publicis-sapient", "jio", "reliance", "tata", "infosys",
    "wipro", "hcl", "tech-mahindra", "cognizant", "accenture", "capgemini",
    "deloitte", "ey", "kpmg", "pwc", "ibm", "nvidia", "amd", "qualcomm", "intel",
    "arm", "synopsys", "cadence", "siemens", "bosch", "honeywell", "ge",
    "philips", "medtronic", "johnson-johnson", "pfizer", "novartis", "astrazeneca",
    "walmart", "target", "lowes", "tesco", "ikea", "unilever", "nestle", "pepsico",
    "coca-cola", "mcdonalds", "visa", "mastercard", "american-express", "goldman-sachs",
    "jpmorgan", "morgan-stanley", "citi", "hsbc", "barclays", "deutsche-bank",
    "ubs", "nomura", "blackrock", "fidelity", "wells-fargo", "standard-chartered",
]


def probe(token: str, kind: str, url: str) -> tuple[str, str, str, int, str]:
    try:
        r = httpx.get(
            url,
            timeout=20,
            headers={"User-Agent": "JobPilot/0.1 (+https://github.com/Youngmaster0304/Job-Pilot)"},
        )
        if r.status_code != 200:
            return kind, token, url, r.status_code, ""
        data = r.json()
        if kind == "greenhouse":
            n = len(data.get("jobs") or [])
        elif kind == "lever":
            n = len(data) if isinstance(data, list) else 0
        else:
            n = len(data.get("jobs") or [])
        return kind, token, url, r.status_code, str(n)
    except Exception as exc:
        return kind, token, url, 0, f"ERR {str(exc)[:40]}"


tasks = []
for token in CANDIDATES:
    tasks.append(("greenhouse", token, GREENHOUSE.format(token=token)))
    tasks.append(("lever", token, LEVER.format(token=token)))
    tasks.append(("ashby", token, ASHBY.format(token=token)))

found: list[tuple[str, str, int]] = []
with cf.ThreadPoolExecutor(max_workers=24) as pool:
    futures = [pool.submit(probe, token, kind, url) for kind, token, url in tasks]
    for fut in cf.as_completed(futures):
        kind, token, url, status, n = fut.result()
        if status == 200 and n.isdigit() and int(n) > 0:
            found.append((kind, token, int(n)))

found.sort(key=lambda x: -x[2])
print(f"valid boards: {len(found)}")
for kind, token, n in found:
    print(f"{kind:11} {token:34} {n}")
