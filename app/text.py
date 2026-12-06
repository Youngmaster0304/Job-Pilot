"""Text normalization, seniority inference, location/remote detection, skills."""

from __future__ import annotations

import hashlib
import re
from functools import lru_cache
from pathlib import Path

import yaml
from selectolax.parser import HTMLParser

from app.config import REPO_ROOT

_WS_RE = re.compile(r"[ \t\u00a0]+")
_NL_RE = re.compile(r"\n{3,}")

INDIA_MARKERS = (
    "india",
    "bengaluru",
    "bangalore",
    "hyderabad",
    "pune",
    "chennai",
    "mumbai",
    "delhi",
    "new delhi",
    "noida",
    "gurgaon",
    "gurugram",
    "kolkata",
    "ahmedabad",
    "jaipur",
    "indore",
    "kochi",
    "cochin",
    "coimbatore",
    "chandigarh",
    "trivandrum",
    "thiruvananthapuram",
    "mysore",
    "mysuru",
    "nagpur",
    "bhubaneswar",
    "vizag",
    "visakhapatnam",
)

INDIA_RE = re.compile(r"\b(" + "|".join(re.escape(m) for m in INDIA_MARKERS) + r")\b", re.I)

US_MARKERS = (
    "united states",
    ", ca",
    ", ny",
    ", wa",
    ", tx",
    ", ma",
    "san francisco",
    "new york",
    "seattle",
    "austin",
    "boston",
    "bay area",
    "palo alto",
    "mountain view",
    "indianapolis",
)

# Country inference beyond India/US. Only location strings are scanned: city
# names are ambiguous enough that we do not use the free-text description.
# US is checked first (above) so ", ca"/", wa" style suffixes win over cities
# that also exist in Canada (London, Waterloo, ...).
_OTHER_COUNTRIES: dict[str, tuple[str, ...]] = {
    "GB": ("united kingdom", "england", "scotland", "wales", "northern ireland",
           "london", "manchester", "edinburgh", "bristol", "leeds", "glasgow",
           "cambridge", "oxford", "sheffield", "birmingham"),
    "DE": ("germany", "deutschland", "berlin", "munich", "münchen", "hamburg",
           "frankfurt", "cologne", "köln", "stuttgart", "düsseldorf", "dresden",
           "leipzig", "karlsruhe"),
    "FR": ("france", "paris", "lyon", "marseille", "toulouse", "bordeaux", "nice"),
    "NL": ("netherlands", "holland", "amsterdam", "rotterdam", "utrecht",
           "eindhoven", "the hague", "delft"),
    "IE": ("ireland", "dublin", "cork", "galway", "limerick"),
    "CA": ("canada", "toronto", "vancouver", "montreal", "montréal", "ottawa",
           "calgary", "waterloo", "mississauga", "kitchener"),
    "AU": ("australia", "sydney", "melbourne", "brisbane", "perth", "adelaide",
           "canberra", "hobart"),
    "NZ": ("new zealand", "auckland", "wellington", "christchurch"),
    "SG": ("singapore",),
    "JP": ("japan", "tokyo", "osaka", "kyoto", "yokohama", "fukuoka"),
    "KR": ("south korea", "korea", "seoul", "busan", "incheon"),
    "HK": ("hong kong", "hongkong"),
    "TW": ("taiwan", "taipei", "hsinchu"),
    "CN": ("china", "shanghai", "beijing", "shenzhen", "hangzhou", "guangzhou"),
    "ES": ("spain", "madrid", "barcelona", "valencia", "seville", "bilbao"),
    "IT": ("italy", "milan", "milano", "rome", "roma", "turin", "torino", "bologna"),
    "PT": ("portugal", "lisbon", "lisboa", "porto"),
    "CH": ("switzerland", "zurich", "zürich", "geneva", "basel", "lausanne", "bern"),
    "AT": ("austria", "vienna", "wien", "graz", "linz"),
    "BE": ("belgium", "brussels", "bruxelles", "antwerp", "ghent", "leuven"),
    "SE": ("sweden", "stockholm", "gothenburg", "malmö", "malmo"),
    "NO": ("norway", "oslo", "bergen", "trondheim"),
    "DK": ("denmark", "copenhagen", "københavn", "aarhus"),
    "FI": ("finland", "helsinki", "espoo", "tampere"),
    "PL": ("poland", "warsaw", "warszawa", "krakow", "kraków", "wroclaw",
           "gdańsk", "gdansk", "poznan"),
    "CZ": ("czech", "czechia", "prague", "praha", "brno"),
    "HU": ("hungary", "budapest", "debrecen"),
    "RO": ("romania", "bucharest", "bucurești", "cluj"),
    "GR": ("greece", "athens", "athina", "thessaloniki"),
    "UA": ("ukraine", "kyiv", "kiev", "lviv", "kharkiv"),
    "TR": ("turkey", "türkiye", "istanbul", "ankara", "izmir"),
    "IL": ("israel", "tel aviv", "jerusalem", "haifa", "herzliya"),
    "AE": ("united arab emirates", "uae", "dubai", "abu dhabi", "sharjah"),
    "SA": ("saudi arabia", "riyadh", "jeddah", "dammam"),
    "EG": ("egypt", "cairo", "alexandria"),
    "NG": ("nigeria", "lagos", "abuja"),
    "KE": ("kenya", "nairobi"),
    "ZA": ("south africa", "cape town", "johannesburg", "durban", "pretoria"),
    "BR": ("brazil", "brasil", "são paulo", "sao paulo", "rio de janeiro",
           "belo horizonte", "brasilia"),
    "MX": ("mexico", "méxico", "mexico city", "guadalajara", "monterrey"),
    "AR": ("argentina", "buenos aires", "cordoba", "córdoba"),
    "CO": ("colombia", "bogota", "bogotá", "medellin", "medellín"),
    "CL": ("chile", "santiago"),
    "PE": ("peru", "lima"),
    "ID": ("indonesia", "jakarta", "bandung", "surabaya"),
    "MY": ("malaysia", "kuala lumpur", "penang", "johor"),
    "TH": ("thailand", "bangkok", "chiang mai"),
    "VN": ("vietnam", "ho chi minh", "hanoi", "da nang"),
    "PH": ("philippines", "manila", "cebu", "makati"),
}

_OTHER_COUNTRY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        code,
        re.compile(r"(?<![a-z])(" + "|".join(re.escape(m) for m in markers) + r")(?![a-z])"),
    )
    for code, markers in _OTHER_COUNTRIES.items()
]

_SENIORITY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("intern", re.compile(r"\b(intern|internship|trainee|co-?op)\b", re.I)),
    (
        "entry",
        re.compile(
            r"\b(new grad|new graduate|graduate|fresher|junior|jr\.?|entry[- ]level|"
            r"associate software|software engineer i\b|engineer i\b|sde[- ]?1\b|"
            r"0[-–]2 years?|0[-–]1 years?)\b",
            re.I,
        ),
    ),
    (
        "senior",
        re.compile(
            r"\b(senior|sr\.?|staff|principal|lead|head of|manager|architect|"
            r"engineer (iii|iv|v)\b|sde[- ]?[3-9]\b|distinguished)\b",
            re.I,
        ),
    ),
    ("mid", re.compile(r"\b(mid[- ]level|engineer ii\b|sde[- ]?2\b|2\+? years?)\b", re.I)),
]

_YEARS_RE = re.compile(r"(\d{1,2})\s*\+?\s*(?:to\s*\d{1,2}\s*)?years?", re.I)


def strip_html(html: str) -> str:
    if not html:
        return ""
    if "<" not in html:
        return normalize_ws(html)
    try:
        tree = HTMLParser(html)
        for node in tree.css("script,style"):
            node.decompose()
        text = tree.body.text(separator="\n") if tree.body else tree.text(separator="\n")
    except Exception:
        text = re.sub(r"<[^>]+>", " ", html)
    return normalize_ws(text)


def normalize_ws(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _WS_RE.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    text = _NL_RE.sub("\n\n", text)
    return text.strip()


def content_hash(title: str, company: str, description: str) -> str:
    key = f"{title.strip().lower()}|{company.strip().lower()}|{normalize_ws(description).lower()}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def infer_seniority(title: str, description: str = "") -> str:
    for label, pattern in _SENIORITY_PATTERNS:
        if pattern.search(title):
            return label
    # Fall back to explicit years-of-experience requirements in the description.
    match = _YEARS_RE.search(description[:4000])
    if match:
        years = int(match.group(1))
        if years <= 2:
            return "entry"
        if years >= 6:
            return "senior"
        return "mid"
    return "unknown"


def detect_remote(location: str | None, description: str = "", title: str = "") -> bool:
    hay = f"{location or ''} {title}".lower()
    if "remote" in hay or "work from home" in hay or "wfh" in hay:
        return True
    if re.search(r"\b(remote|fully remote|work from home)\b", description[:3000], re.I):
        return True
    return False


def detect_country(location: str | None, remote: bool, description: str = "") -> str | None:
    loc = (location or "").strip().lower()
    if INDIA_RE.search(loc):
        return "IN"
    if any(marker in loc for marker in US_MARKERS):
        return "US"
    if re.search(r"\b(usa|u\.s\.a?\.?|us)\b", loc):
        return "US"
    if loc:
        for code, pattern in _OTHER_COUNTRY_PATTERNS:
            if pattern.search(loc):
                return code
    else:
        # No location: only use description when it clearly names India.
        if INDIA_RE.search(description[:600]):
            return "IN"
    if remote:
        return "REMOTE"
    return None


@lru_cache(maxsize=1)
def _skill_index() -> tuple[dict[str, list[re.Pattern[str]]], dict[str, list[str]]]:
    path = REPO_ROOT / "config" / "skills.yaml"
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))["skills"]
    patterns: dict[str, list[re.Pattern[str]]] = {}
    markers: dict[str, list[str]] = {}
    for canonical_name, aliases in data.items():
        compiled = []
        plain = []
        for alias in aliases or []:
            lowered = alias.lower()
            plain.append(lowered)
            escaped = re.escape(lowered)
            # Word-ish boundaries that still work for c++, c, ci/cd, node.js.
            compiled.append(re.compile(rf"(?<![\w+]){escaped}(?![\w+])", re.I))
        patterns[canonical_name] = compiled
        markers[canonical_name] = plain
    return patterns, markers


def extract_skills(text: str, limit: int = 30) -> list[str]:
    """Return canonical skills found in text.

    Two-stage: cheap lowercase substring prefilter, then word-boundary regex.
    The naive version ran ~100 regexes over every full description and dominated
    ingestion time; the prefilter skips almost all of them.
    """
    if not text:
        return []
    patterns, markers = _skill_index()
    haystack = text.lower()
    found: list[str] = []
    for name, pats in patterns.items():
        if not any(marker in haystack for marker in markers[name]):
            continue
        if any(p.search(text) for p in pats):
            found.append(name)
    # Drop `c` if `cpp` matched (avoid noise from "c" in prose).
    if "cpp" in found and "c" in found:
        found.remove("c")
    return found[:limit]


def make_snippet(description: str, max_chars: int = 240) -> str:
    text = normalize_ws(description).replace("\n", " ")
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,.;:") + "…"


def truncate_words(text: str, max_words: int) -> str:
    words = text.split()
    if len(words) <= max_words:
        return text
    return " ".join(words[:max_words]) + "…"
