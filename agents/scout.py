"""
Agent 1: Scout — Job Discovery.

Discovers jobs from multiple sources in parallel:
- SerpAPI (Google Jobs)
- Greenhouse public boards
- Lever public boards
- Ashby public boards
- RemoteOK API

Each source is wrapped in try/except — if one fails, others continue.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, Optional

import aiohttp
import requests
from loguru import logger

from config.settings import (
    SERPAPI_KEY,
    TARGET_ROLES,
    TARGET_COMPANIES_PATH,
    ATS_CACHE_PATH,
    DATA_DIR,
)
from models.schemas import RawJob, JobSource, TargetCompany
from utils.helpers import load_json_file, save_json_file


# ── ATS Cache ──────────────────────────────────────────────────

def _load_ats_cache() -> dict[str, Optional[str]]:
    """Load cached ATS type for each company slug."""
    if ATS_CACHE_PATH.exists():
        return load_json_file(ATS_CACHE_PATH)
    return {}


def _save_ats_cache(cache: dict[str, Optional[str]]) -> None:
    """Persist ATS cache to disk."""
    save_json_file(ATS_CACHE_PATH, cache)


# ── SerpAPI ────────────────────────────────────────────────────

async def _search_serpapi(
    session: aiohttp.ClientSession,
    query: str,
    location: str = "India",
) -> list[RawJob]:
    """
    Search Google Jobs via SerpAPI for a given query.

    Args:
        session: aiohttp session for async requests.
        query: Job search query string.
        location: Geographic location filter.

    Returns:
        List of RawJob objects from SerpAPI results.
    """
    if not SERPAPI_KEY:
        logger.warning("SERPAPI_KEY not set — skipping SerpAPI")
        return []

    params = {
        "engine": "google_jobs",
        "q": query,
        "location": location,
        "api_key": SERPAPI_KEY,
        "num": 10,
    }

    try:
        async with session.get(
            "https://serpapi.com/search.json", params=params
        ) as resp:
            if resp.status != 200:
                logger.error(f"SerpAPI returned {resp.status} for query '{query}'")
                return []

            data = await resp.json()
            jobs_results = data.get("jobs_results", [])
            jobs: list[RawJob] = []

            for item in jobs_results:
                jobs.append(
                    RawJob(
                        source=JobSource.SERPAPI,
                        company=item.get("company_name", "Unknown"),
                        title=item.get("title", ""),
                        location=item.get("location", ""),
                        description=item.get("description", ""),
                        apply_url=item.get("apply_options", [{}])[0].get("link", "")
                        if item.get("apply_options")
                        else "",
                        posted_date=item.get("detected_extensions", {}).get(
                            "posted_at", ""
                        ),
                        raw=item,
                    )
                )

            logger.info(f"SerpAPI: {len(jobs)} jobs for '{query}'")
            return jobs

    except Exception as e:
        logger.error(f"SerpAPI error for '{query}': {e}")
        return []


async def _search_all_serpapi(session: aiohttp.ClientSession) -> list[RawJob]:
    """Run SerpAPI searches for all target role keywords."""
    tasks = []
    for role in TARGET_ROLES:
        tasks.append(_search_serpapi(session, f"{role} India"))
        tasks.append(_search_serpapi(session, f"{role} remote"))

    results = await asyncio.gather(*tasks, return_exceptions=True)
    all_jobs: list[RawJob] = []
    for result in results:
        if isinstance(result, list):
            all_jobs.extend(result)
        elif isinstance(result, Exception):
            logger.error(f"SerpAPI batch error: {result}")
    return all_jobs


# ── Greenhouse ─────────────────────────────────────────────────

async def _fetch_greenhouse(
    session: aiohttp.ClientSession, slug: str, company_name: str
) -> list[RawJob]:
    """
    Fetch jobs from a company's Greenhouse board.

    Args:
        session: aiohttp session.
        slug: Company's Greenhouse board slug.
        company_name: Display name of the company.

    Returns:
        List of RawJob objects from Greenhouse.
    """
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status != 200:
                return []

            data = await resp.json()
            jobs_list = data.get("jobs", [])
            jobs: list[RawJob] = []

            for item in jobs_list:
                location_name = ""
                if item.get("location"):
                    location_name = item["location"].get("name", "")

                jobs.append(
                    RawJob(
                        source=JobSource.GREENHOUSE,
                        company=company_name,
                        title=item.get("title", ""),
                        location=location_name,
                        description=item.get("content", ""),
                        apply_url=item.get("absolute_url", ""),
                        posted_date=item.get("updated_at", ""),
                        raw=item,
                    )
                )

            if jobs:
                logger.info(f"Greenhouse [{slug}]: {len(jobs)} jobs")
            return jobs

    except asyncio.TimeoutError:
        logger.debug(f"Greenhouse [{slug}]: timeout")
        return []
    except Exception as e:
        logger.debug(f"Greenhouse [{slug}]: {e}")
        return []


# ── Lever ──────────────────────────────────────────────────────

async def _fetch_lever(
    session: aiohttp.ClientSession, slug: str, company_name: str
) -> list[RawJob]:
    """
    Fetch jobs from a company's Lever board.

    Args:
        session: aiohttp session.
        slug: Company's Lever board slug.
        company_name: Display name of the company.

    Returns:
        List of RawJob objects from Lever.
    """
    url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status != 200:
                return []

            data = await resp.json()
            if not isinstance(data, list):
                return []

            jobs: list[RawJob] = []
            for item in data:
                categories = item.get("categories", {})
                location = categories.get("location", "")

                jobs.append(
                    RawJob(
                        source=JobSource.LEVER,
                        company=company_name,
                        title=item.get("text", ""),
                        location=location,
                        description=item.get("descriptionPlain", ""),
                        apply_url=item.get("hostedUrl", ""),
                        posted_date=str(item.get("createdAt", "")),
                        raw=item,
                    )
                )

            if jobs:
                logger.info(f"Lever [{slug}]: {len(jobs)} jobs")
            return jobs

    except asyncio.TimeoutError:
        logger.debug(f"Lever [{slug}]: timeout")
        return []
    except Exception as e:
        logger.debug(f"Lever [{slug}]: {e}")
        return []


# ── Ashby ──────────────────────────────────────────────────────

async def _fetch_ashby(
    session: aiohttp.ClientSession, slug: str, company_name: str
) -> list[RawJob]:
    """
    Fetch jobs from a company's Ashby board.

    Args:
        session: aiohttp session.
        slug: Company's Ashby board slug.
        company_name: Display name of the company.

    Returns:
        List of RawJob objects from Ashby.
    """
    url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}"
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status != 200:
                return []

            data = await resp.json()
            jobs_data = data.get("jobs", [])
            jobs: list[RawJob] = []

            for item in jobs_data:
                location = item.get("location", "")
                if isinstance(location, dict):
                    location = location.get("name", "")

                jobs.append(
                    RawJob(
                        source=JobSource.ASHBY,
                        company=company_name,
                        title=item.get("title", ""),
                        location=str(location),
                        description=item.get("descriptionPlain", ""),
                        apply_url=item.get("jobUrl", ""),
                        posted_date=item.get("publishedAt", ""),
                        raw=item,
                    )
                )

            if jobs:
                logger.info(f"Ashby [{slug}]: {len(jobs)} jobs")
            return jobs

    except asyncio.TimeoutError:
        logger.debug(f"Ashby [{slug}]: timeout")
        return []
    except Exception as e:
        logger.debug(f"Ashby [{slug}]: {e}")
        return []


# ── Company ATS Discovery ─────────────────────────────────────

async def _fetch_company_jobs(
    session: aiohttp.ClientSession,
    company: TargetCompany,
    ats_cache: dict[str, Optional[str]],
) -> list[RawJob]:
    """
    Fetch jobs from a company, trying known ATS first, then discovering.

    Tries Greenhouse → Lever → Ashby. Caches which ATS works.

    Args:
        session: aiohttp session.
        company: Target company details.
        ats_cache: Cache mapping slug → ATS type.

    Returns:
        List of RawJob objects found.
    """
    slug = company.slug
    name = company.name

    # Use cached ATS if known
    cached_ats = ats_cache.get(slug)
    if cached_ats == "greenhouse":
        return await _fetch_greenhouse(session, slug, name)
    elif cached_ats == "lever":
        return await _fetch_lever(session, slug, name)
    elif cached_ats == "ashby":
        return await _fetch_ashby(session, slug, name)
    elif cached_ats == "none":
        return []  # Previously found no ATS

    # Try all three ATS in order
    jobs = await _fetch_greenhouse(session, slug, name)
    if jobs:
        ats_cache[slug] = "greenhouse"
        return jobs

    jobs = await _fetch_lever(session, slug, name)
    if jobs:
        ats_cache[slug] = "lever"
        return jobs

    jobs = await _fetch_ashby(session, slug, name)
    if jobs:
        ats_cache[slug] = "ashby"
        return jobs

    ats_cache[slug] = "none"
    return []


# ── RemoteOK ──────────────────────────────────────────────────

async def _fetch_remoteok(session: aiohttp.ClientSession) -> list[RawJob]:
    """
    Fetch AI/ML/Python jobs from RemoteOK API.

    Returns:
        List of RawJob objects from RemoteOK.
    """
    url = "https://remoteok.com/api"
    headers = {"User-Agent": "BhaveshJobAgent/1.0"}
    params = {"tag": "ai,ml,python"}

    try:
        async with session.get(
            url, params=params, headers=headers,
            timeout=aiohttp.ClientTimeout(total=15),
        ) as resp:
            if resp.status != 200:
                logger.error(f"RemoteOK returned {resp.status}")
                return []

            data = await resp.json(content_type=None)
            # RemoteOK returns a list; first element is metadata
            if isinstance(data, list) and len(data) > 1:
                data = data[1:]  # Skip the legal/info object

            jobs: list[RawJob] = []
            for item in data:
                if not isinstance(item, dict):
                    continue

                tags = item.get("tags", [])
                if isinstance(tags, list):
                    tags_str = ", ".join(tags)
                else:
                    tags_str = str(tags)

                jobs.append(
                    RawJob(
                        source=JobSource.REMOTEOK,
                        company=item.get("company", "Unknown"),
                        title=item.get("position", ""),
                        location=item.get("location", "Remote"),
                        description=item.get("description", ""),
                        apply_url=item.get("url", ""),
                        posted_date=item.get("date", ""),
                        raw=item,
                    )
                )

            logger.info(f"RemoteOK: {len(jobs)} jobs")
            return jobs

    except Exception as e:
        logger.error(f"RemoteOK error: {e}")
        return []


# ── Main Scout Entry Point ─────────────────────────────────────

async def run_scout() -> list[RawJob]:
    """
    Execute the Scout agent — discover jobs from all sources in parallel.

    Returns:
        List of all discovered RawJob objects (not yet deduplicated).
    """
    logger.info("=" * 60)
    logger.info("🔍 AGENT 1: SCOUT — Starting job discovery")
    logger.info("=" * 60)

    # Load target companies
    companies: list[TargetCompany] = []
    if TARGET_COMPANIES_PATH.exists():
        data = load_json_file(TARGET_COMPANIES_PATH)
        for c in data.get("companies", []):
            companies.append(TargetCompany(**c))
    logger.info(f"Loaded {len(companies)} target companies")

    # Load ATS cache
    ats_cache = _load_ats_cache()

    all_jobs: list[RawJob] = []

    async with aiohttp.ClientSession() as session:
        # Run all sources in parallel
        tasks = []

        # SerpAPI searches
        tasks.append(_search_all_serpapi(session))

        # RemoteOK
        tasks.append(_fetch_remoteok(session))

        # Company ATS boards (batch with semaphore to avoid overwhelming)
        semaphore = asyncio.Semaphore(10)

        async def _limited_fetch(company: TargetCompany) -> list[RawJob]:
            async with semaphore:
                return await _fetch_company_jobs(session, company, ats_cache)

        for company in companies:
            tasks.append(_limited_fetch(company))

        # Gather all results
        results = await asyncio.gather(*tasks, return_exceptions=True)

        for result in results:
            if isinstance(result, list):
                all_jobs.extend(result)
            elif isinstance(result, Exception):
                logger.error(f"Scout source error: {result}")

    # Save updated ATS cache
    _save_ats_cache(ats_cache)

    logger.info(f"🔍 Scout complete: {len(all_jobs)} raw jobs discovered")
    return all_jobs
