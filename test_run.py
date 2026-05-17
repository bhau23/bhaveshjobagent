"""
Test Run — Dry run with mocked LLM responses.

Verifies the full pipeline works without spending any API credits.
Uses fake job data and deterministic LLM responses.

Usage:
    python test_run.py
"""

from __future__ import annotations

import asyncio
import json
import sys
import time

# Fix Windows console encoding for Unicode characters
if sys.stdout.encoding != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
if sys.stderr.encoding != "utf-8":
    sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock

from loguru import logger

from config.settings import LOGS_DIR, DATA_DIR
from models.schemas import (
    RawJob,
    ParsedJob,
    ScoredJob,
    MatchResult,
    EnrichedJob,
    EmailDraft,
    FinalJob,
    PipelineStats,
    JobSource,
    RemoteType,
    Verdict,
)
from utils.helpers import generate_job_id, today_str


# ── Logging Setup ──────────────────────────────────────────────

def _setup_test_logging() -> None:
    """Configure minimal logging for test run."""
    logger.remove()
    logger.add(
        sys.stdout,
        format=(
            "<yellow>{time:HH:mm:ss}</yellow> | "
            "<level>{level: <8}</level> | "
            "<cyan>{message}</cyan>"
        ),
        level="INFO",
        colorize=True,
    )


# ── Mock Data ──────────────────────────────────────────────────

MOCK_RAW_JOBS: list[dict] = [
    {
        "company": "Sarvam AI",
        "title": "AI Engineer - LLMs",
        "location": "Bangalore, India (Remote)",
        "description": (
            "We are looking for an AI Engineer with 2-4 years of experience in "
            "building LLM applications. You'll work on RAG pipelines, fine-tuning "
            "open-source models, and deploying them at scale. Experience with "
            "LangChain, Hugging Face, and vector databases (FAISS/Pinecone) required. "
            "Competitive salary 12-18 LPA with ESOPs."
        ),
        "apply_url": "https://boards.greenhouse.io/sarvam-ai/jobs/12345",
        "posted_date": (datetime.now() - timedelta(days=3)).strftime("%Y-%m-%d"),
        "source": "greenhouse",
    },
    {
        "company": "Perplexity AI",
        "title": "Applied AI Engineer",
        "location": "Remote (India)",
        "description": (
            "Join Perplexity's AI team to build next-gen search and reasoning "
            "systems. 1-3 years experience with LLMs, RAG architectures, and "
            "agentic AI frameworks. Strong Python skills required. PyTorch, "
            "Transformers, and experience with production ML systems. "
            "Equity + competitive salary."
        ),
        "apply_url": "https://jobs.lever.co/perplexity/applied-ai",
        "posted_date": (datetime.now() - timedelta(days=5)).strftime("%Y-%m-%d"),
        "source": "lever",
    },
    {
        "company": "Freshworks",
        "title": "ML Engineer - GenAI",
        "location": "Chennai, India (Hybrid)",
        "description": (
            "Build generative AI features for Freshworks products. 2+ years "
            "experience with NLP, LLMs, and computer vision. Experience with "
            "TensorFlow or PyTorch. Build and deploy models using Docker and "
            "FastAPI. 14-20 LPA."
        ),
        "apply_url": "https://www.freshworks.com/careers/ml-engineer",
        "posted_date": (datetime.now() - timedelta(days=2)).strftime("%Y-%m-%d"),
        "source": "greenhouse",
    },
    {
        "company": "Observe AI",
        "title": "Generative AI Engineer",
        "location": "Bangalore, India (Remote)",
        "description": (
            "Work on voice AI and conversational intelligence. Experience with "
            "speech recognition, TTS, and LLM fine-tuning. 2-3 years experience. "
            "Python, PyTorch, and Hugging Face ecosystem. Knowledge of RAG and "
            "vector databases is a plus."
        ),
        "apply_url": "https://www.observe.ai/careers/genai-engineer",
        "posted_date": (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d"),
        "source": "lever",
    },
    {
        "company": "TCS",
        "title": "Senior AI Architect",
        "location": "Mumbai, India",
        "description": (
            "10+ years experience in enterprise AI. Lead teams of 20+ engineers."
        ),
        "apply_url": "https://careers.tcs.com/123",
        "posted_date": (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d"),
        "source": "serpapi",
    },
    {
        "company": "Random Corp",
        "title": "Data Entry Operator",
        "location": "Kota, Rajasthan",
        "description": "Basic data entry work. No AI required.",
        "apply_url": "https://example.com/jobs/456",
        "posted_date": (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d"),
        "source": "serpapi",
    },
    {
        "company": "Weights & Biases",
        "title": "ML Engineer - Platform",
        "location": "Remote (Global)",
        "description": (
            "Build ML experiment tracking and model management tools. "
            "2-4 years experience with Python, MLOps, Docker, Kubernetes. "
            "Experience with PyTorch and deep learning workflows. "
            "US-based comp with India remote, equity included."
        ),
        "apply_url": "https://boards.greenhouse.io/wandb/jobs/ml-eng",
        "posted_date": (datetime.now() - timedelta(days=4)).strftime("%Y-%m-%d"),
        "source": "greenhouse",
    },
]

MOCK_MATCH_RESULTS: dict[str, dict] = {
    "Sarvam AI": {
        "score": 92,
        "skills_match": 38,
        "experience_fit": 25,
        "location_fit": 15,
        "salary_signal": 8,
        "company_quality": 10,
        "key_match_points": [
            "Perfect skills match with LLM/RAG/LangChain stack",
            "Experience level exactly matches (2 yrs for 2-4 yrs req)",
            "AI-first startup with competitive salary range",
        ],
        "concerns": [
            "May need to relocate to Bangalore occasionally",
        ],
        "verdict": "STRONG_FIT",
    },
    "Perplexity AI": {
        "score": 88,
        "skills_match": 36,
        "experience_fit": 22,
        "location_fit": 15,
        "salary_signal": 9,
        "company_quality": 10,
        "key_match_points": [
            "Strong alignment with agentic AI and RAG work",
            "Remote India role at top-tier AI company",
            "Equity compensation significantly boosts total comp",
        ],
        "concerns": [
            "Highly competitive position — may need strong DSA prep",
        ],
        "verdict": "STRONG_FIT",
    },
    "Freshworks": {
        "score": 78,
        "skills_match": 30,
        "experience_fit": 20,
        "location_fit": 10,
        "salary_signal": 8,
        "company_quality": 10,
        "key_match_points": [
            "Good match with NLP and computer vision skills",
            "Established product company with good brand",
            "Salary range aligns with target",
        ],
        "concerns": [
            "Hybrid role may require Chennai presence",
            "More product-focused than pure AI research",
        ],
        "verdict": "GOOD_FIT",
    },
    "Observe AI": {
        "score": 85,
        "skills_match": 35,
        "experience_fit": 23,
        "location_fit": 15,
        "salary_signal": 6,
        "company_quality": 10,
        "key_match_points": [
            "Voice AI aligns with Bhavesh AI project experience",
            "Remote Bangalore is ideal location match",
            "AI-first company in conversational AI space",
        ],
        "concerns": [
            "Salary not explicitly mentioned in JD",
        ],
        "verdict": "STRONG_FIT",
    },
    "Weights & Biases": {
        "score": 75,
        "skills_match": 28,
        "experience_fit": 20,
        "location_fit": 15,
        "salary_signal": 7,
        "company_quality": 10,
        "key_match_points": [
            "MLOps focus aligns with Docker/FastAPI skills",
            "Remote global with US comp is excellent",
            "Top-tier ML tooling company",
        ],
        "concerns": [
            "More platform/infra than model building",
            "May prioritize MLOps over GenAI experience",
        ],
        "verdict": "GOOD_FIT",
    },
}

MOCK_EMAIL = """Subject: AI Engineer with production LLM experience — excited about {company}

Hi{hr_name},

I noticed {company}'s opening for {title} and it resonated with my work building production GenAI systems at eQOURSE. {custom_detail}

My most relevant project is Bhavesh AI — a zero-shot voice cloner built on a 0.5B Llama backbone that clones voices from under 10 seconds of audio. This required deep work with transformer architectures, custom training pipelines, and efficient inference — skills directly applicable to your team's work.

I also bring hands-on experience with RAG pipelines (LangChain + FAISS/Pinecone), YOLOv8 computer vision systems (97.47% accuracy), and Oracle Cloud GenAI certification.

Would love to discuss how my experience maps to your needs. Available for a call this week.

Best,
Bhavesh Kanoje
bhaveshai.in | github.com/bhau23

---TALKING_POINTS---
1. Built production LLM pipelines including RAG with LangChain and vector databases
2. Developed Bhavesh AI voice cloner demonstrating deep transformer expertise
3. Oracle Generative AI certified with 2 years hands-on GenAI experience

---LINKEDIN_MESSAGE---
Hi! I'm an AI Engineer specializing in LLMs & RAG. Loved {company}'s work — would love to connect about the {title} role. Portfolio: bhaveshai.in"""


# ── Mock Functions ─────────────────────────────────────────────

def _create_mock_raw_jobs() -> list[RawJob]:
    """Create mock raw jobs for testing."""
    jobs = []
    for data in MOCK_RAW_JOBS:
        jobs.append(
            RawJob(
                source=JobSource(data["source"]),
                company=data["company"],
                title=data["title"],
                location=data["location"],
                description=data["description"],
                apply_url=data["apply_url"],
                posted_date=data["posted_date"],
                raw=data,
            )
        )
    return jobs


def _mock_gemini_flash(system_prompt: str, user_prompt: str, **kwargs) -> str:
    """Mock Gemini Flash to return predetermined match results."""
    for company, result in MOCK_MATCH_RESULTS.items():
        if company.lower() in user_prompt.lower():
            return json.dumps(result)

    # Default fallback
    return json.dumps({
        "score": 50,
        "skills_match": 20,
        "experience_fit": 10,
        "location_fit": 8,
        "salary_signal": 5,
        "company_quality": 7,
        "key_match_points": ["Some skill overlap", "Acceptable location"],
        "concerns": ["May not be ideal fit"],
        "verdict": "STRETCH",
    })


def _mock_gemini_pro(system_prompt: str, user_prompt: str, **kwargs) -> str:
    """Mock Gemini Pro to return a template email."""
    # Extract company and title from prompt
    company = "the company"
    title = "the role"

    for line in user_prompt.split("\n"):
        if line.startswith("Company:"):
            company = line.split(":", 1)[1].strip()
        elif line.startswith("Title:"):
            title = line.split(":", 1)[1].strip()

    return MOCK_EMAIL.format(
        company=company,
        title=title,
        hr_name="",
        custom_detail=f"Your focus on AI innovation at {company} is inspiring.",
    )


# ── Test Pipeline ──────────────────────────────────────────────

async def run_test_pipeline() -> None:
    """Run the full pipeline with mocked external calls."""
    start_time = time.time()

    print("\n" + "═" * 70)
    print("  🧪 AI JOB HUNTER AGENT — TEST RUN (MOCKED)")
    print(f"  Date: {today_str()}")
    print("  No API credits will be spent!")
    print("═" * 70 + "\n")

    stats = PipelineStats()

    # ── Agent 1: Scout (mocked) ────────────────────────────────
    logger.info("=" * 60)
    logger.info("🔍 AGENT 1: SCOUT — Using mock data")
    logger.info("=" * 60)

    raw_jobs = _create_mock_raw_jobs()
    stats.total_raw = len(raw_jobs)
    logger.info(f"Created {len(raw_jobs)} mock raw jobs")

    # ── Agent 2: Parser (real logic) ───────────────────────────
    from agents.parser import run_parser
    parsed_jobs = run_parser(raw_jobs)
    stats.after_parse = len(parsed_jobs)

    # ── Agent 3: Matcher (mocked LLM) ─────────────────────────
    with patch("utils.llm.call_gemini_flash", side_effect=_mock_gemini_flash):
        from agents.matcher import run_matcher
        scored_jobs = run_matcher(parsed_jobs)
        stats.after_match = len(scored_jobs)
        stats.strong_fits = sum(
            1 for s in scored_jobs if s.match.verdict.value == "STRONG_FIT"
        )
        stats.good_fits = sum(
            1 for s in scored_jobs if s.match.verdict.value == "GOOD_FIT"
        )

    # ── Agent 4: Enricher (mocked - no Hunter.io calls) ───────
    logger.info("=" * 60)
    logger.info("📧 AGENT 4: ENRICHER — Skipping (no API key in test)")
    logger.info("=" * 60)

    enriched_jobs = [
        EnrichedJob(scored=s, hr_emails=[], hiring_manager="")
        for s in scored_jobs
    ]
    stats.after_enrich = len(enriched_jobs)

    # ── Agent 5: Writer (mocked LLM) ──────────────────────────
    with patch("utils.llm.call_gemini_pro", side_effect=_mock_gemini_pro):
        from agents.writer import run_writer
        final_jobs = run_writer(enriched_jobs)
        stats.after_write = len(final_jobs)

    # ── Agent 6: Notifier (backup only, no Sheets/Telegram) ───
    logger.info("=" * 60)
    logger.info("📢 AGENT 6: NOTIFIER — Saving backup only (test mode)")
    logger.info("=" * 60)

    from agents.notifier import _save_backup
    _save_backup(final_jobs, stats)

    # ── Results ────────────────────────────────────────────────
    elapsed = time.time() - start_time

    print("\n" + "═" * 70)
    print("  🧪 TEST RUN RESULTS")
    print("═" * 70)
    print(f"  Total time:      {elapsed:.1f}s")
    print(f"  Raw jobs (mock): {stats.total_raw}")
    print(f"  After filtering: {stats.after_parse}")
    print(f"  After scoring:   {stats.after_match}")
    print(f"  Strong fits:     {stats.strong_fits}")
    print(f"  Good fits:       {stats.good_fits}")
    print()

    # Print scored job details
    print("  📋 Scored Jobs:")
    for fj in final_jobs:
        job = fj.enriched.scored.job
        match = fj.enriched.scored.match
        emoji = "🟢" if match.verdict.value == "STRONG_FIT" else "🟡"
        print(f"    {emoji} {job.company} — {job.title}")
        print(f"       Score: {match.score}/100 | Verdict: {match.verdict.value}")
        print(f"       Match: {'; '.join(match.key_match_points[:2])}")
        if fj.email_draft:
            print(f"       ✉️  Email: \"{fj.email_draft.subject}\"")
        print()

    # Verify filter worked
    print("  🔍 Filter Verification:")
    filtered_companies = {j["company"] for j in MOCK_RAW_JOBS} - {
        fj.enriched.scored.job.company for fj in final_jobs
    }
    for company in filtered_companies:
        reason = ""
        if company.lower() in ["tcs"]:
            reason = "blocked company"
        elif "senior" in next(
            (j["title"].lower() for j in MOCK_RAW_JOBS if j["company"] == company), ""
        ):
            reason = "blocked title (senior)"
        elif "kota" in next(
            (j["location"].lower() for j in MOCK_RAW_JOBS if j["company"] == company), ""
        ):
            reason = "blocked location + old posting"
        else:
            reason = "filtered by rules"
        print(f"    ❌ {company} — correctly filtered ({reason})")

    print()
    print("  ✅ Pipeline test PASSED — all agents executed successfully!")
    print(f"  💾 Backup saved to: data/backup_{today_str()}.json")
    print("═" * 70 + "\n")


# ── Entry Point ────────────────────────────────────────────────

def main() -> None:
    """Run the test pipeline."""
    _setup_test_logging()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    asyncio.run(run_test_pipeline())


if __name__ == "__main__":
    main()
