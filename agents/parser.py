"""
Agent 2: Parser — Normalize, deduplicate, and apply cheap filters.

Takes raw jobs from Scout and produces a clean list of ParsedJob objects.
All filtering here is rule-based (no LLM cost).
"""

from __future__ import annotations

import re

from loguru import logger

from config.settings import (
    BLOCKED_COMPANIES,
    BLOCKED_TITLE_KEYWORDS,
    BLOCKED_EXPERIENCE_PHRASES,
    BLOCKED_ONSITE_LOCATIONS,
    BLOCKED_LOCATION_COUNTRIES,
    MAX_DESCRIPTION_CHARS,
)
from models.schemas import RawJob, ParsedJob, RemoteType
from utils.helpers import (
    generate_job_id,
    normalize_date,
    is_job_too_old,
    truncate_text,
    classify_remote_type,
)


# ── Normalization ──────────────────────────────────────────────

def _strip_html(text: str) -> str:
    """
    Remove HTML tags from text.

    Args:
        text: Raw text potentially containing HTML.

    Returns:
        Clean text with HTML tags stripped.
    """
    clean = re.sub(r"<[^>]+>", " ", text)
    clean = re.sub(r"\s+", " ", clean)
    return clean.strip()


def _extract_experience(description: str) -> str:
    """
    Extract experience requirement from job description.

    Looks for patterns like '2+ years', '1-3 years', etc.

    Args:
        description: Job description text.

    Returns:
        Extracted experience string, or empty string.
    """
    patterns = [
        r"(\d+\+?\s*(?:-\s*\d+\s*)?years?\s+(?:of\s+)?experience)",
        r"(\d+\+?\s*(?:-\s*\d+\s*)?yrs?\s+(?:of\s+)?(?:exp|experience))",
        r"(experience\s*:\s*\d+\+?\s*(?:-\s*\d+\s*)?years?)",
    ]
    desc_lower = description.lower()
    for pattern in patterns:
        match = re.search(pattern, desc_lower)
        if match:
            return match.group(1).strip()
    return ""


def _extract_salary(description: str) -> str:
    """
    Extract salary information from job description.

    Looks for patterns like '₹12-18 LPA', '$120K-$160K', etc.

    Args:
        description: Job description text.

    Returns:
        Extracted salary string, or empty string.
    """
    patterns = [
        r"(₹\s*[\d,.]+\s*(?:-\s*₹?\s*[\d,.]+)?\s*(?:LPA|lpa|CTC|ctc|per\s*annum))",
        r"(\$\s*[\d,.]+[kK]?\s*(?:-\s*\$?\s*[\d,.]+[kK]?)?\s*(?:per\s*year|/yr|annually)?)",
        r"([\d,.]+\s*(?:-\s*[\d,.]+)?\s*(?:LPA|lpa|CTC|ctc))",
        r"(INR\s*[\d,.]+\s*(?:-\s*[\d,.]+)?)",
    ]
    for pattern in patterns:
        match = re.search(pattern, description)
        if match:
            return match.group(1).strip()
    return ""


def _normalize_job(raw: RawJob) -> ParsedJob:
    """
    Convert a RawJob into a normalized ParsedJob.

    Args:
        raw: Raw job from Scout.

    Returns:
        Normalized ParsedJob with clean fields.
    """
    clean_desc = _strip_html(raw.description)
    truncated_desc = truncate_text(clean_desc, MAX_DESCRIPTION_CHARS)
    normalized_date = normalize_date(raw.posted_date)
    remote_type = classify_remote_type(raw.location, clean_desc)

    return ParsedJob(
        id=generate_job_id(raw.company, raw.title, raw.location),
        source=raw.source,
        company=raw.company.strip(),
        title=raw.title.strip(),
        location=raw.location.strip(),
        remote_type=RemoteType(remote_type),
        experience_required=_extract_experience(clean_desc),
        salary_range=_extract_salary(clean_desc),
        description=truncated_desc,
        apply_url=raw.apply_url,
        posted_date=normalized_date,
        raw=raw.raw,
    )


# ── Filters ────────────────────────────────────────────────────

def _is_blocked_company(company: str) -> bool:
    """Check if company is in the blocklist."""
    company_lower = company.lower().strip()
    return any(blocked in company_lower for blocked in BLOCKED_COMPANIES)


def _is_blocked_title(title: str) -> bool:
    """Check if title contains senior/staff/lead keywords."""
    title_lower = title.lower().strip()
    return any(keyword in title_lower for keyword in BLOCKED_TITLE_KEYWORDS)


def _is_blocked_experience(description: str) -> bool:
    """Check if description mentions 5+ years requirement."""
    desc_lower = description.lower()
    return any(phrase in desc_lower for phrase in BLOCKED_EXPERIENCE_PHRASES)


def _is_blocked_location(location: str, remote_type: str) -> bool:
    """Check if job is onsite-only in a blocked location."""
    if remote_type in ("remote", "hybrid"):
        return False
    loc_lower = location.lower()
    return any(blocked in loc_lower for blocked in BLOCKED_ONSITE_LOCATIONS)


def _is_blocked_geographic(location: str, description: str) -> bool:
    """
    Block roles requiring presence in countries other than India.

    Logic: India-first whitelist. If location/description mentions an
    Indian city (or India explicitly), allow. Otherwise check for
    foreign hubs and US/EU/UK-only remote markers.
    """
    loc = location.lower()
    desc = description.lower()
    combined = f"{loc} {desc}"

    # India whitelist: explicit India mention OR known Indian city.
    india_signals = [
        "india",
        "bangalore", "bengaluru", "hyderabad", "mumbai", "delhi",
        "gurgaon", "gurugram", "noida", "pune", "chennai", "kolkata",
        "ahmedabad", "jaipur", "trivandrum", "thiruvananthapuram",
        "kochi", "ernakulam", "indore", "coimbatore", "vishakhapatnam",
    ]
    if any(sig in combined for sig in india_signals):
        return False

    # Truly global remote — let the matcher decide rather than hard-block.
    if "anywhere" in loc or "worldwide" in loc or "global" in loc:
        return False

    # Otherwise check foreign hubs / region-locked remote.
    for blocked in BLOCKED_LOCATION_COUNTRIES:
        if blocked in combined:
            return True
    return False


def _apply_filters(job: ParsedJob) -> tuple[bool, str]:
    """
    Apply all cheap filter rules to a parsed job.

    Args:
        job: ParsedJob to evaluate.

    Returns:
        Tuple of (should_keep, reason_if_dropped).
    """
    if _is_blocked_company(job.company):
        return False, f"Blocked company: {job.company}"

    if _is_blocked_title(job.title):
        return False, f"Blocked title keyword: {job.title}"

    if _is_blocked_experience(job.description):
        return False, f"Experience too high: {job.title} at {job.company}"

    if _is_blocked_location(job.location, job.remote_type.value):
        return False, f"Blocked onsite location: {job.location}"

    if _is_blocked_geographic(job.location, job.description):
        return False, f"Geographic restriction: {job.location}"

    if is_job_too_old(job.posted_date):
        return False, f"Too old ({job.posted_date}): {job.title} at {job.company}"

    # Must have a title
    if not job.title.strip():
        return False, "Empty title"

    # Must be AI/ML relevant (cheap keyword check before LLM)
    if not _is_ai_relevant(job.title, job.description):
        return False, f"Not AI/ML relevant: {job.title}"

    return True, ""


# ── AI/ML Relevance Check ─────────────────────────────────────


_AI_TITLE_PATTERN = re.compile(
    r'\b(ai|ml|nlp|llm|genai|gen[\s-]?ai|generative|agentic|'
    r'machine learning|deep learning|computer vision|'
    r'data scien|natural language|neural|transformer|rag|'
    r'prompt engineer|applied scien|research scien|'
    r'voice ai|speech|multimodal|artificial intelligence)\b',
    re.IGNORECASE
)

_AI_DESCRIPTION_KEYWORDS: list[str] = [
    "machine learning", "deep learning", "neural network", "pytorch",
    "tensorflow", "llm", "large language model", "generative ai",
    "natural language processing", "computer vision", "nlp",
    "transformer", "bert", "gpt", "fine-tun", "rag ",
    "retrieval augmented", "langchain", "llamaindex", "vector database",
    "embedding", "hugging face", "diffusion", "gan ",
    "reinforcement learning", "agentic",
]


def _is_ai_relevant(title: str, description: str) -> bool:
    """
    Check if a job is AI/ML related based on title and description keywords.

    This is the critical cheap filter that prevents sending hundreds of
    irrelevant jobs (designers, salespeople, lawyers) to the LLM.

    Args:
        title: Job title.
        description: Job description text.

    Returns:
        True if the job appears to be AI/ML related.
    """
    if _AI_TITLE_PATTERN.search(title):
        return True

    # Check description (secondary signal — need at least 2 matches)
    desc_lower = description.lower()
    desc_matches = sum(1 for kw in _AI_DESCRIPTION_KEYWORDS if kw in desc_lower)
    return desc_matches >= 2


# ── Deduplication ──────────────────────────────────────────────

def _deduplicate(jobs: list[ParsedJob]) -> list[ParsedJob]:
    """
    Remove duplicate jobs by ID (company + title + location hash).

    Args:
        jobs: List of parsed jobs.

    Returns:
        Deduplicated list, preserving first occurrence.
    """
    seen: set[str] = set()
    unique: list[ParsedJob] = []

    for job in jobs:
        if job.id not in seen:
            seen.add(job.id)
            unique.append(job)

    removed = len(jobs) - len(unique)
    if removed > 0:
        logger.info(f"Deduplication removed {removed} duplicates")

    return unique


# ── Main Parser Entry Point ────────────────────────────────────

def run_parser(raw_jobs: list[RawJob]) -> list[ParsedJob]:
    """
    Execute the Parser agent — normalize, filter, and deduplicate raw jobs.

    Args:
        raw_jobs: List of raw jobs from Scout.

    Returns:
        Clean, filtered, deduplicated list of ParsedJob objects.
    """
    logger.info("=" * 60)
    logger.info("📋 AGENT 2: PARSER — Normalizing and filtering")
    logger.info("=" * 60)

    # Step 1: Normalize all jobs
    parsed: list[ParsedJob] = []
    for raw in raw_jobs:
        try:
            parsed.append(_normalize_job(raw))
        except Exception as e:
            logger.warning(f"Failed to parse job from {raw.company}: {e}")

    logger.info(f"Normalized {len(parsed)} jobs from {len(raw_jobs)} raw")

    # Step 2: Deduplicate
    parsed = _deduplicate(parsed)

    # Step 3: Apply filters
    kept: list[ParsedJob] = []
    dropped_reasons: dict[str, int] = {}

    for job in parsed:
        should_keep, reason = _apply_filters(job)
        if should_keep:
            kept.append(job)
        else:
            category = reason.split(":")[0] if ":" in reason else reason
            dropped_reasons[category] = dropped_reasons.get(category, 0) + 1
            logger.debug(f"Dropped: {reason}")

    # Log filter summary
    logger.info(f"Filter results: {len(kept)} kept, {len(parsed) - len(kept)} dropped")
    for reason, count in sorted(dropped_reasons.items(), key=lambda x: -x[1]):
        logger.info(f"  - {reason}: {count}")

    logger.info(f"📋 Parser complete: {len(kept)} jobs passed all filters")
    return kept
