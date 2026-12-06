from __future__ import annotations

import concurrent.futures as cf

import httpx

BASE = "https://api.smartrecruiters.com/v1/companies/{}/postings?limit=1"
CANDIDATES = [
    "Ubisoft", "Visa", "visa", "McDonalds", "Bosch", "Siemens", "PublicisGroupe",
    "Loreal", "Sanofi", "Atlassian", "Square", "Twilio", "Zalando", "DeliveryHero",
    "HelloFresh", "N26", "Revolut", "Spotify", "Uber", "Amazon", "Microsoft",
    "Google", "Apple", "Meta", "Netflix", "Adobe", "Salesforce", "SAP", "Oracle",
    "IBM", "Intel", "Nvidia", "Cisco", "Dell", "HP", "Accenture", "Deloitte",
    "KPMG", "PwC", "EY", "Capgemini", "Cognizant", "Infosys", "Wipro", "HCL",
    "TataConsultancyServices", "TechMahindra", "Mindtree", "LTIMindtree",
    "Booking", "Expedia", "eBay", "PayPal", "Intuit", "Workday", "ServiceNow",
    "VMware", "DellTechnologies", "SchneiderElectric", "ABB", "Philips",
    "JohnsonJohnson", "Pfizer", "Novartis", "AstraZeneca", "Unilever", "Nestle",
    "PepsiCo", "CocaCola", "Walmart", "Target", "Lowes", "Tesco", "IKEA",
    "GoldmanSachs", "JPMorgan", "MorganStanley", "Citi", "HSBC", "Barclays",
    "DeutscheBank", "UBS", "Nomura", "BlackRock", "Fidelity", "WellsFargo",
    "StandardChartered", "Swiggy", "Zomato", "Flipkart", "PhonePe", "Paytm",
    "Razorpay", "Meesho", "CRED", "Groww", "Zepto", "Nykaa", "Myntra",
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
with cf.ThreadPoolExecutor(max_workers=20) as pool:
    for company, status, total in pool.map(probe, CANDIDATES):
        if status == 200 and total > 0:
            hits.append((company, total))
hits.sort(key=lambda x: -x[1])
print("valid:", len(hits))
for company, total in hits:
    print(f"{company:32} {total}")
