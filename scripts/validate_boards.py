"""Probe candidate board tokens across Greenhouse / Lever / Ashby.

Writes config/boards.yaml with only boards that returned HTTP 200.
Usage: python scripts/validate_boards.py [--write]
Without --write it prints the table to stdout (dry run).
"""

from __future__ import annotations

import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import yaml

from app.config import REPO_ROOT

CANDIDATES: dict[str, list[str]] = {
    "greenhouse": [
        # AI labs / data infra
        "anthropic", "openai", "scaleai", "databricks", "cohere", "huggingface",
        "mistralai", "perplexityai", "weightsandbiases", "sambanovasystems",
        "togethercomputer", "modal", "pinecone", "weaviate", "qdrant",
        # large product / infra
        "stripe", "airbnb", "coinbase", "datadog", "doordash", "dropbox",
        "instacart", "lyft", "mongodb", "notion", "pinterest", "reddit",
        "robinhood", "samsara", "twilio", "wayfair", "zillow", "hubspot",
        "canva", "flexport", "brex", "gusto", "affirm", "chime", "rippling",
        "snyk", "cloudflare", "figma", "gitlab", "asana", "atlassian",
        "benchling", "checkr", "coursera", "duolingo", "etsy", "eventbrite",
        "faire", "glossier", "grammarly", "hashicorp", "hopin", "justworks",
        "kraken", "lattice", "medium", "mercury", "mixpanel", "nerdwallet",
        "nextdoor", "niantic", "opal", "oscar", "patreon", "peloton",
        "quora", "ramp", "replit", "retool", "ripple", "robin",
        "segment", "sendbird", "shield", "sigmoid", "sonder", "spotnana",
        "strava", "tandem", "teachable", "thumbtack", "tinder", "tripactions",
        "udemy", "upstart", "vanta", "vercel", "wework", "wish", "zapier",
        # India / India-heavy
        "cred", "meesho", "zomato", "swiggy", "flipkart", "phonepe",
        "razorpay", "zepto", "groww", "slice", "jupiter", "navi",
        "darwinbox", "freshworks", "zoho", "glance", "dream11",
        "policybazaar", "nykaa", "udaan", "sharechat", "unacademy",
        "vedantu", "byjus", "upgrad", "scaler", "postman", "browserstack",
        "chargebee", "hasura", "innovaccer", "lenskart", "mpl",
        "practo", "purplle", "rebel-foods", "rupee-redesign", "sarvam",
        "smallcase", "spinny", "turing", "urban-company", "yellow-ai",
        "zeta", "iit-bombay", "nference", "observeai", "arcesium",
        "porter", "navi", "atlan", "thoughtworks", "elastic", "canonical",
        "snowflake", "sumologic", "piedpiper", "paytm", "bosch", "siemens",
        "schneider-electric", "philips", "walmart", "target", "lowes",
    ],
    "lever": [
        "figma", "postman", "cred", "zomato", "meesho", "netflix", "spotify",
        "palantir", "plaid", "attentive", "benchling", "brex", "chime",
        "clickup", "deel", "docker", "faire", "gopuff", "grammarly",
        "kraken", "lattice", "mixpanel", "niantic", "notion", "openphone",
        "pave", "ramp", "replit", "retool", "rippling", "ro", "sardine",
        "sift", "sonder", "spotnana", "strava", "teachable", "thumbtack",
        "tripactions", "upstart", "vanta", "vercel", "wework", "zapier",
        "freshworks", "razorpay", "swiggy", "flipkart", "phonepe",
        "groww", "jupiter", "navi", "darwinbox", "hasura", "innovaccer",
        "lenskart", "practo", "smallcase", "spinny", "urban-company",
        "zeta", "arcesium", "nference", "paytm", "porter", "thoughtworks",
        "atlan", "zepto", "meesho", "cred", "slice", "browserstack",
        "postman", "chargebee", "yellow-ai", "innovaccer", "navi",
    ],
    "ashby": [
        "openai", "linear", "ramp", "vercel", "cursor", "notion", "clay",
        "sierra", "harvey", "glean", "together", "modal", "replit", "retool",
        "vanta", "warp", "raycast", "mercury", "deel", "rippling",
        "sarvam", "krutrim", "postman", "browserstack", "chargebee",
        "hasura", "innovaccer", "smallcase", "zeta", "nference",
        "thoughtworks", "atlan", "navi", "snowflake", "porter", "paytm",
        "elastic", "canonical", "sumologic", "piedpiper", "glance",
    ],
}

ENDPOINTS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{token}/jobs",
    "lever": "https://api.lever.co/v0/postings/{token}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{token}",
}


def count_jobs(source: str, payload: object) -> int:
    if source == "greenhouse" and isinstance(payload, dict):
        return len(payload.get("jobs") or [])
    if source == "lever" and isinstance(payload, list):
        return len(payload)
    if source == "ashby" and isinstance(payload, dict):
        return len(payload.get("jobs") or [])
    return 0


def probe(source: str, token: str, client: httpx.Client) -> dict | None:
    try:
        response = client.get(ENDPOINTS[source].format(token=token), timeout=15)
        if response.status_code != 200:
            return None
        n = count_jobs(source, response.json())
        if n == 0:
            return None
        return {"token": token, "name": token.replace("-", " ").title(), "jobs": n}
    except Exception:
        return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true", help="overwrite config/boards.yaml")
    parser.add_argument("--min-jobs", type=int, default=1)
    args = parser.parse_args()

    results: dict[str, list[dict]] = {"greenhouse": [], "lever": [], "ashby": []}
    tasks = [(src, tok) for src, toks in CANDIDATES.items() for tok in toks]
    t0 = time.time()
    with httpx.Client(
        headers={"User-Agent": "JobPilot/0.1 board-validator"},
        follow_redirects=True,
        timeout=15,
    ) as client:
        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = {
                pool.submit(probe, src, tok, client): (src, tok) for src, tok in tasks
            }
            for future in futures:
                src, tok = futures[future]
                hit = future.result()
                if hit and hit["jobs"] >= args.min_jobs:
                    results[src].append(hit)
                    print(f"OK   {src:10s} {tok:24s} jobs={hit['jobs']}")
    for src in results:
        results[src].sort(key=lambda r: -r["jobs"])
    elapsed = round(time.time() - t0, 1)
    print(
        f"\nprobed={len(tasks)} valid={sum(len(v) for v in results.values())} "
        f"greenhouse={len(results['greenhouse'])} lever={len(results['lever'])} "
        f"ashby={len(results['ashby'])} in {elapsed}s"
    )
    if args.write:
        path = REPO_ROOT / "config" / "boards.yaml"
        path.write_text(
            "# Generated by scripts/validate_boards.py. Only HTTP-200 boards with jobs.\n"
            + yaml.safe_dump(results, sort_keys=False, allow_unicode=True),
            encoding="utf-8",
        )
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
