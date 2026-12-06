from __future__ import annotations

import concurrent.futures as cf

import httpx

BASE = "https://api.smartrecruiters.com/v1/companies/{}/postings?limit=1"
CANDIDATES = [
    "Zomato", "Flipkart", "PhonePe", "Paytm", "Razorpay", "Meesho", "Zepto",
    "Nykaa", "Myntra", "BigBasket", "UrbanCompany", "Dream11", "Games24x7",
    "MakeMyTrip", "OYO", "Ola", "Unacademy", "Byjus", "Vedantu", "ShareChat",
    "Dailyhunt", "Jupiter", "Fi", "Cleartax", "Innovaccer", "HealthifyMe",
    "Cultfit", "Lenskart", "boAt", "MPL", "Smallcase", "Zerodha", "Upstox",
    "Navi", "Khatabook", "Spinny", "Cars24", "Acko", "Digit", "Policybazaar",
    "Magicbricks", "NoBroker", "Delhivery", "Shiprocket", "Moglix", "Udaan",
    "Ninjacart", "DeHaat", "Wysa", "Haptik", "Yellow.ai", "Observe.AI",
    "MadStreetDen", "Zeta", "Freshworks", "Chargebee", "Hasura", "Postman",
    "BrowserStack", "Turing", "Thoughtworks", "Sigmoid", "Glance", "Slice",
    "Groww", "CRED", "Sarvam", "PiedPiper", "Atlan", "Porter", "Navi",
    "Uber", "Amazon", "Walmart", "Target", "Lowe's", "Tesco", "IKEA",
    "SchneiderElectric", "ABB", "SiemensHealthineers", "GE", "Honeywell",
    "DHL", "FedEx", "Maersk", "BoschGlobal", "Loreal", "Nestle", "Danone",
    "PepsiCo", "Mondelez", "Mars", "Unilever", "Reckitt", "Colgate",
    "JPMorganChase", "Citi", "HSBC", "Barclays", "StandardChartered",
    "DeutscheBank", "UBS", "Nomura", "BlackRock", "FidelityInternational",
    "WellsFargo", "GoldmanSachs", "MorganStanley", "AmericanExpress",
    "Mastercard", "Visa", "PayPal", "Intuit", "Workday", "ServiceNow",
    "Atlassian", "Twilio", "Square", "Block", "Stripe", "Adyen", "Klarna",
    "Spotify", "Netflix", "Adobe", "Salesforce", "SAP", "Oracle", "IBM",
    "Microsoft", "Google", "Apple", "Meta", "Nvidia", "Intel", "AMD",
    "Qualcomm", "Cisco", "Dell", "HPE", "VMware", "Broadcom", "Arm",
]


def probe(company: str):
    try:
        r = httpx.get(BASE.format(company), timeout=15,
                      headers={"User-Agent": "JobPilot/0.1"})
        if r.status_code != 200:
            return company, r.status_code, 0
        return company, 200, int(r.json().get("totalFound") or 0)
    except Exception:
        return company, 0, 0


hits = []
with cf.ThreadPoolExecutor(max_workers=24) as pool:
    for company, status, total in pool.map(probe, CANDIDATES):
        if status == 200 and total > 0:
            hits.append((company, total))
hits.sort(key=lambda x: -x[1])
print("valid:", len(hits))
for company, total in hits:
    print(f"{company:32} {total}")
