"""
Agent 4: Enricher — Lightweight email and contact enrichment.

For each top-scoring job, tries to find HR/recruiter email via Hunter.io.
Falls back gracefully if API key is not set or quota exhausted.
"""

from __future__ import annotations


import requests
from loguru import logger

from config.settings import HUNTER_API_KEY, DATA_DIR
from models.schemas import ScoredJob, EnrichedJob


# ── Hunter.io ──────────────────────────────────────────────────

HUNTER_COUNTER_PATH = DATA_DIR / "hunter_counter.json"

def _load_hunter_count() -> int:
    if not HUNTER_COUNTER_PATH.exists():
        return 0
    try:
        from utils.helpers import load_json_file
        from datetime import datetime
        data = load_json_file(HUNTER_COUNTER_PATH)
        current_month = datetime.now().strftime("%Y-%m")
        if data.get("month") != current_month:
            return 0
        return data.get("count", 0)
    except Exception:
        return 0

def _save_hunter_count(count: int) -> None:
    from utils.helpers import save_json_file
    from datetime import datetime
    save_json_file(HUNTER_COUNTER_PATH, {
        "month": datetime.now().strftime("%Y-%m"),
        "count": count,
    })

_hunter_calls_today: int = _load_hunter_count()
HUNTER_MONTHLY_LIMIT: int = 25  # Free tier limit


def _search_hunter(domain: str) -> tuple[list[str], str]:
    """
    Search Hunter.io for HR/recruiter emails at a company domain.

    Args:
        domain: Company website domain (e.g., 'sarvam.ai').

    Returns:
        Tuple of (list of email addresses, hiring manager name).
    """
    global _hunter_calls_today

    if not HUNTER_API_KEY:
        return [], ""

    if _hunter_calls_today >= HUNTER_MONTHLY_LIMIT:
        logger.debug("Hunter.io monthly limit reached — skipping")
        return [], ""

    url = "https://api.hunter.io/v2/domain-search"
    # Note: free tier doesn't support `department` filter — would 400.
    params = {
        "domain": domain,
        "api_key": HUNTER_API_KEY,
        "limit": 5,
    }

    try:
        resp = requests.get(url, params=params, timeout=10)
        _hunter_calls_today += 1
        _save_hunter_count(_hunter_calls_today)

        if resp.status_code != 200:
            logger.debug(f"Hunter.io returned {resp.status_code} for {domain}")
            return [], ""

        data = resp.json()
        emails_data = data.get("data", {}).get("emails", [])

        emails: list[str] = []
        hiring_manager: str = ""

        # Prefer HR / executive department contacts when Hunter tags them.
        preferred_departments = {"hr", "human_resources", "executive"}
        prioritized = sorted(
            emails_data,
            key=lambda e: 0 if (e.get("department") or "").lower() in preferred_departments else 1,
        )

        for entry in prioritized[:2]:  # Max 2 emails
            email = entry.get("value", "")
            if email:
                emails.append(email)

            # Try to get a name for the first HR person
            if not hiring_manager:
                first = entry.get("first_name", "")
                last = entry.get("last_name", "")
                if first or last:
                    hiring_manager = f"{first} {last}".strip()

        if emails:
            logger.info(f"  Hunter.io: found {len(emails)} emails for {domain}")

        return emails, hiring_manager

    except Exception as e:
        logger.debug(f"Hunter.io error for {domain}: {e}")
        return [], ""


def _guess_domain(company_name: str) -> str:
    """
    Make a best-guess domain from company name.

    Args:
        company_name: Company name (e.g., 'Sarvam AI').

    Returns:
        Guessed domain (e.g., 'sarvam.ai' or 'sarvam-ai.com').
    """
    name = company_name.lower().strip()

    # Common patterns
    name = name.replace(" india", "").replace(" labs", "")

    # Remove common suffixes
    for suffix in [" inc", " ltd", " pvt", " technologies", " tech"]:
        name = name.replace(suffix, "")

    # Clean and format
    slug = name.strip().replace(" ", "").replace(".", "")

    # Try .ai first for AI companies, then .com
    return f"{slug}.com"


def _extract_domain_from_url(url: str) -> str:
    """
    Extract domain from an apply URL.

    Args:
        url: Full URL string.

    Returns:
        Domain string or empty string.
    """
    try:
        from urllib.parse import urlparse
        parsed = urlparse(url)
        domain = parsed.netloc
        # Remove www prefix
        if domain.startswith("www."):
            domain = domain[4:]
        # Remove port
        domain = domain.split(":")[0]
        return domain
    except Exception:
        return ""


# ── Main Enricher Entry Point ──────────────────────────────────

def run_enricher(scored_jobs: list[ScoredJob]) -> list[EnrichedJob]:
    """
    Execute the Enricher agent — find HR emails for top-scoring jobs.

    Uses Hunter.io sparingly (25/month free tier). Falls back gracefully.

    Args:
        scored_jobs: Top-scoring jobs from Matcher.

    Returns:
        List of EnrichedJob objects with optional HR email data.
    """
    logger.info("=" * 60)
    logger.info("📧 AGENT 4: ENRICHER — Finding HR contacts")
    logger.info("=" * 60)

    enriched: list[EnrichedJob] = []
    emails_found: int = 0

    for scored in scored_jobs:
        hr_emails: list[str] = []
        hiring_manager: str = ""

        # Try to get domain from apply URL first
        domain = _extract_domain_from_url(scored.job.apply_url)

        # Fall back to guessing from company name
        if not domain:
            domain = _guess_domain(scored.job.company)

        # Skip ATS domains (not the actual company)
        ats_domains = [
            "greenhouse.io", "lever.co", "ashbyhq.com",
            "workday.com", "icims.com", "smartrecruiters.com",
        ]
        is_ats_domain = any(ats in domain for ats in ats_domains)

        if domain and not is_ats_domain and HUNTER_API_KEY:
            hr_emails, hiring_manager = _search_hunter(domain)
            if hr_emails:
                emails_found += 1

        enriched.append(
            EnrichedJob(
                scored=scored,
                hr_emails=hr_emails,
                hiring_manager=hiring_manager,
            )
        )

    logger.info(
        f"📧 Enricher complete: found emails for {emails_found}/{len(scored_jobs)} jobs"
    )
    return enriched
