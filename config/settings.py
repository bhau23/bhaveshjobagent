"""
Configuration settings loaded from .env file.

All hardcoded values live here — no magic numbers elsewhere.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# ── Paths ──────────────────────────────────────────────────────
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
CONFIG_DIR: Path = PROJECT_ROOT / "config"
DATA_DIR: Path = PROJECT_ROOT / "data"
LOGS_DIR: Path = PROJECT_ROOT / "logs"

# Ensure runtime dirs exist
DATA_DIR.mkdir(exist_ok=True)
LOGS_DIR.mkdir(exist_ok=True)

# ── Load .env ──────────────────────────────────────────────────
load_dotenv(PROJECT_ROOT / ".env")

# ── API Keys ───────────────────────────────────────────────────
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
GOOGLE_CLOUD_PROJECT: str = os.getenv("GOOGLE_CLOUD_PROJECT", "")
GOOGLE_CLOUD_LOCATION: str = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")
SERPAPI_KEY: str = os.getenv("SERPAPI_KEY", "")
HUNTER_API_KEY: str = os.getenv("HUNTER_API_KEY", "")
SCRAPEGRAPH_API_KEY: str = os.getenv("SCRAPEGRAPH_API_KEY", "")

# ── Google Sheets ──────────────────────────────────────────────
GOOGLE_SHEETS_CREDENTIALS_PATH: str = os.getenv(
    "GOOGLE_SHEETS_CREDENTIALS_PATH", str(CONFIG_DIR / "service_account.json")
)
GOOGLE_SHEET_ID: str = os.getenv("GOOGLE_SHEET_ID", "")

# ── Telegram ───────────────────────────────────────────────────
TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID: str = os.getenv("TELEGRAM_CHAT_ID", "")

# ── Target Roles ───────────────────────────────────────────────
TARGET_ROLES: list[str] = [
    "AI Engineer",
    "ML Engineer",
    "Generative AI Engineer",
    "LLM Engineer",
    "Applied AI Engineer",
    "Computer Vision Engineer",
    "Agentic AI Engineer",
    "GenAI Engineer",
    "Machine Learning Engineer",
]

# ── Blocklists ─────────────────────────────────────────────────
BLOCKED_COMPANIES: list[str] = [
    # Big Indian services / IT outsourcing
    "tcs", "infosys", "wipro", "cognizant", "capgemini",
    "accenture", "hcl", "tech mahindra", "ltimindtree", "mphasis",
    # Smaller services / staffing / body shops surfaced from real runs
    "appit", "apetan", "seceon", "begig",
    # Generic patterns — if the company name contains these words, skip
    "consulting", "staffing", "talent solutions",
    "infotech", "softech",
    "technologies private", "tech private",
]

BLOCKED_TITLE_KEYWORDS: list[str] = [
    "staff", "principal", "manager", "architect",
    "director", "head of", "chief",
    # Seniority titles — anchored to avoid false positives
    "senior ", "sr.",       # Trailing space prevents matching "seniority"
    "lead ",                # "Lead AI" matches; "leadership" doesn't
    "vp", "vice president",  # bare "vp" catches "VP," and "VP "
    # Soft signals that almost always mean 5+ years
    "experienced ",         # "Experienced AI Engineer" pattern
    " iv", " iii",          # Job levels like "Engineer IV", "Engineer III"
]

BLOCKED_EXPERIENCE_PHRASES: list[str] = [
    "5+ years", "5+ yrs", "6+ years", "7+ years", "8+ years",
    "10+ years", "5 years", "7 years", "10 years",
]

BLOCKED_ONSITE_LOCATIONS: list[str] = [
    "kota", "raipur",
]

# Geographic restrictions: countries/regions where candidate cannot relocate
# or roles that explicitly require non-India residency.
BLOCKED_LOCATION_COUNTRIES: list[str] = [
    # European hubs
    "stockholm", "sweden", "berlin", "munich", "germany",
    "london", "united kingdom", "england", "scotland",
    "paris", "france", "amsterdam", "netherlands", "dublin", "ireland",
    "barcelona", "madrid", "spain", "zurich", "switzerland",
    # UK / EU short codes
    "(uk)", "(u.k.)", "(u.k)", " uk ", " uk,", " uk.", " uk)", "u.k.",
    "(eu)", "eu-only", "europe only", "emea-based", "emea only",
    # US / Canada hubs (onsite)
    "san francisco", "new york", "seattle", "boston", "austin",
    "nyc", "bay area", "silicon valley", "toronto", "vancouver",
    # US short codes
    "(us)", "(u.s.)", " us ", " us,", " us.", " us)", "u.s.",
    "us-based", "us only", "us-only", "usa only", "us remote", "us-remote",
    "remote - us", "remote, us", "remote-us", "remote — us",
    "remote usa", "remote - usa",
    "must be based in the us", "must be located in the us",
    "must be a us citizen", "us citizens only",
    # APAC hubs (other than India)
    "tokyo", "japan", "singapore", "seoul", "south korea",
    "sydney", "melbourne", "australia",
    # Region-locked remote
    "north america only", "americas only", "remote - emea", "remote — emea",
    "remote - apac",
]

# ── Pipeline Limits ────────────────────────────────────────────
MIN_JOBS_PER_DAY: int = 50
MAX_JOBS_AFTER_MATCH: int = 10     # Second run: bumped from 5
MATCH_SCORE_THRESHOLD: int = 70
WRITER_SCORE_THRESHOLD: int = 80   # Keep strict
MATCHER_CONCURRENCY: int = 3       # Back to default for speed
MAX_DESCRIPTION_CHARS: int = 2000
JOB_MAX_AGE_DAYS: int = 14
LLM_MAX_RETRIES: int = 3

# ── File Paths ─────────────────────────────────────────────────
RESUME_PROFILE_PATH: Path = CONFIG_DIR / "resume_profile.json"
TARGET_COMPANIES_PATH: Path = CONFIG_DIR / "target_companies.json"
FEEDBACK_PATH: Path = DATA_DIR / "feedback.json"
ATS_CACHE_PATH: Path = DATA_DIR / "ats_cache.json"
