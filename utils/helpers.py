"""
General helper utilities.

Hashing, date normalization, file I/O, and other shared functions.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from loguru import logger

from config.settings import JOB_MAX_AGE_DAYS


def generate_job_id(company: str, title: str, location: str) -> str:
    """
    Generate a deterministic job ID from company + title + location.

    Args:
        company: Company name.
        title: Job title.
        location: Job location.

    Returns:
        SHA-256 hex digest (first 16 chars) as the job ID.
    """
    raw = f"{company.lower().strip()}|{title.lower().strip()}|{location.lower().strip()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def normalize_date(date_str: Optional[str]) -> str:
    """
    Attempt to parse various date formats into ISO 8601 (YYYY-MM-DD).

    Args:
        date_str: Raw date string from job APIs.

    Returns:
        ISO date string, or empty string if parsing fails.
    """
    if not date_str:
        return ""

    # Common formats to try
    formats = [
        "%Y-%m-%dT%H:%M:%S.%fZ",
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d",
        "%B %d, %Y",
        "%b %d, %Y",
        "%d %B %Y",
        "%d %b %Y",
        "%m/%d/%Y",
    ]

    for fmt in formats:
        try:
            dt = datetime.strptime(date_str.strip(), fmt)
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue

    # Try parsing epoch milliseconds (Greenhouse uses this)
    try:
        epoch_ms = int(date_str)
        dt = datetime.fromtimestamp(epoch_ms / 1000, tz=timezone.utc)
        return dt.strftime("%Y-%m-%d")
    except (ValueError, TypeError, OSError):
        pass

    logger.debug(f"Could not parse date: {date_str}")
    return ""


def is_job_too_old(date_str: str, max_age_days: int = JOB_MAX_AGE_DAYS) -> bool:
    """
    Check if a job posting is older than the max age threshold.

    Args:
        date_str: ISO date string (YYYY-MM-DD).
        max_age_days: Maximum age in days.

    Returns:
        True if the job is too old or date is unparseable.
    """
    if not date_str:
        return False  # Keep jobs with unknown dates

    try:
        posted = datetime.strptime(date_str, "%Y-%m-%d")
        cutoff = datetime.now() - timedelta(days=max_age_days)
        return posted < cutoff
    except ValueError:
        return False


def load_json_file(path: Path) -> Any:
    """
    Load and parse a JSON file.

    Args:
        path: Path to the JSON file.

    Returns:
        Parsed JSON data.
    """
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json_file(path: Path, data: Any, indent: int = 2) -> None:
    """
    Save data to a JSON file, creating parent directories if needed.

    Args:
        path: Target file path.
        data: Data to serialize.
        indent: JSON indentation level.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=indent, ensure_ascii=False, default=str)
    logger.debug(f"Saved JSON to {path}")


def truncate_text(text: str, max_chars: int = 2000) -> str:
    """
    Truncate text to max_chars, appending '...' if truncated.

    Args:
        text: Input text.
        max_chars: Maximum character count.

    Returns:
        Truncated text.
    """
    if len(text) <= max_chars:
        return text
    return text[:max_chars - 3] + "..."


def classify_remote_type(location: str, description: str = "") -> str:
    """
    Infer remote/hybrid/onsite from location and description text.

    Args:
        location: Job location string.
        description: Job description text.

    Returns:
        One of: 'remote', 'hybrid', 'onsite', 'unknown'.
    """
    combined = f"{location} {description}".lower()

    remote_signals = ["remote", "work from home", "wfh", "anywhere", "distributed"]
    hybrid_signals = ["hybrid", "flexible"]
    onsite_signals = ["on-site", "onsite", "in-office", "office-based"]

    for signal in remote_signals:
        if signal in combined:
            return "remote"

    for signal in hybrid_signals:
        if signal in combined:
            return "hybrid"

    for signal in onsite_signals:
        if signal in combined:
            return "onsite"

    return "unknown"


def today_str() -> str:
    """Return today's date as YYYY-MM-DD string."""
    return datetime.now().strftime("%Y-%m-%d")
