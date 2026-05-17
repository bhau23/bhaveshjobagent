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
    "tcs", "infosys", "wipro", "cognizant", "capgemini",
    "accenture", "hcl", "tech mahindra", "ltimindtree", "mphasis",
]

BLOCKED_TITLE_KEYWORDS: list[str] = [
    "senior", "staff", "principal", "lead", "manager", "architect",
    "director", "vp ", "vice president", "head of",
]

BLOCKED_EXPERIENCE_PHRASES: list[str] = [
    "5+ years", "5+ yrs", "6+ years", "7+ years", "8+ years",
    "10+ years", "5 years", "7 years", "10 years",
]

BLOCKED_ONSITE_LOCATIONS: list[str] = [
    "kota", "raipur",
]

# ── Pipeline Limits ────────────────────────────────────────────
MIN_JOBS_PER_DAY: int = 50
MAX_JOBS_AFTER_MATCH: int = 15
MATCH_SCORE_THRESHOLD: int = 70
WRITER_SCORE_THRESHOLD: int = 75
MATCHER_CONCURRENCY: int = 3
MAX_DESCRIPTION_CHARS: int = 2000
JOB_MAX_AGE_DAYS: int = 14
LLM_MAX_RETRIES: int = 3

# ── File Paths ─────────────────────────────────────────────────
RESUME_PROFILE_PATH: Path = CONFIG_DIR / "resume_profile.json"
TARGET_COMPANIES_PATH: Path = CONFIG_DIR / "target_companies.json"
FEEDBACK_PATH: Path = DATA_DIR / "feedback.json"
ATS_CACHE_PATH: Path = DATA_DIR / "ats_cache.json"
