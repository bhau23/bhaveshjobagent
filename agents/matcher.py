"""
Agent 3: Matcher — LLM-based job scoring with Gemini Flash.

Sends each parsed job to Gemini 2.0 Flash for scoring on a 0-100 rubric.
Runs with concurrency=3 to respect RPM limits.
Includes feedback loop from previous runs.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from loguru import logger

from config.settings import (
    MATCH_SCORE_THRESHOLD,
    MAX_JOBS_AFTER_MATCH,
    MATCHER_CONCURRENCY,
    RESUME_PROFILE_PATH,
    FEEDBACK_PATH,
)
from models.schemas import ParsedJob, MatchResult, ScoredJob, Verdict, FeedbackEntry
from utils.helpers import load_json_file
from utils.llm import call_gemini_flash, parse_json_response, RateLimiter


# ── Prompts ────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are evaluating job-candidate fit. Be strict and honest. Return ONLY valid JSON, no markdown."""

USER_PROMPT_TEMPLATE = """CANDIDATE RESUME:
{resume_text}

HARD CONSTRAINTS — if a job VIOLATES any of these, the score MUST be capped at 40
and the verdict MUST be "AVOID". State the violation in concerns.
1. Requires 5+ years experience (candidate has ~1.5 years total).
2. Location requires presence outside India (Stockholm, Berlin, Tokyo, US-only, etc.)
   unless the role is explicitly remote and open to candidates in India.
3. Title indicates senior leadership: Staff, Principal, Lead Engineer, Manager,
   VP, Director, Head of, Chief.
4. Role is customer success, sales engineering, solutions consulting, or
   "forward deployed" (these typically need years of client-facing experience).
5. Company is a major management consulting firm (BCG, McKinsey, Deloitte,
   Accenture, KPMG, EY) — they hire senior consultants, not 1.5-yr engineers.

{feedback_context}

JOB TO EVALUATE:
Company: {company}
Title: {title}
Location: {location} | Remote: {remote_type}
Description: {description}

SCORING RUBRIC (only if NO hard constraint violated, total 100):
1. Skills overlap with GenAI/LLM/RAG/Agentic/CV/Voice AI stack (40 pts)
2. Experience FIT (candidate has ~1.5 yrs full-time + internships):
   - Role asks 0-2 yrs        = 25
   - Role asks 1-3 yrs        = 22
   - Role asks 2-4 yrs        = 18
   - Role asks 3+ yrs but project work aligns = 10
   - Anything else            = 0
3. Location FIT (15 pts):
   - Remote-India OR India-remote-friendly = 15
   - Bangalore/Hyderabad/Gurgaon onsite    = 10
   - Other India city onsite               = 5
   - Non-India with no India remote option = 0
4. Salary signal (10 pts): explicit competitive India range or equity-heavy
   startup = 10, unclear = 6, services-company = 0.
5. Company quality (10 pts): AI-first startup or product company = 10,
   established product = 8, GCC of US tech = 8, consulting = 2, services = 0.

VERDICT — assign deterministically from total score (do NOT override):
- 85-100 = STRONG_FIT
- 70-84  = GOOD_FIT
- 55-69  = STRETCH
- 40-54  = WEAK_FIT
- 0-39   = AVOID

OUTPUT JSON exactly:
{{
  "score": int 0-100,
  "skills_match": int 0-40,
  "experience_fit": int 0-25,
  "location_fit": int 0-15,
  "salary_signal": int 0-10,
  "company_quality": int 0-10,
  "key_match_points": ["point1", "point2", "point3"],
  "concerns": ["concern1", "concern2"],
  "verdict": "STRONG_FIT" | "GOOD_FIT" | "STRETCH" | "WEAK_FIT" | "AVOID"
}}"""


# ── Feedback Loading ───────────────────────────────────────────

def _load_feedback_context() -> str:
    """
    Load user feedback from previous runs to calibrate scoring.

    Returns:
        Formatted feedback context string for the prompt, or empty string.
    """
    if not FEEDBACK_PATH.exists():
        return ""

    try:
        data = load_json_file(FEEDBACK_PATH)
        entries = [FeedbackEntry(**e) for e in data[-50:]]  # Last 50 entries

        applied = [e for e in entries if e.user_marked.value == "APPLIED"]
        rejected = [e for e in entries if e.user_marked.value == "REJECTED"]

        if not applied and not rejected:
            return ""

        parts = ["CALIBRATION FROM USER FEEDBACK:"]
        if applied:
            parts.append(
                f"User previously APPLIED to jobs like: "
                f"{', '.join(e.notes or e.job_id for e in applied[:10])}"
            )
        if rejected:
            parts.append(
                f"User REJECTED jobs like: "
                f"{', '.join(e.notes or e.job_id for e in rejected[:10])}"
            )
        parts.append("Calibrate your scoring accordingly.")
        return "\n".join(parts)

    except Exception as e:
        logger.warning(f"Could not load feedback: {e}")
        return ""


# ── Single Job Scoring ─────────────────────────────────────────

def _score_single_job(
    job: ParsedJob,
    resume_text: str,
    feedback_context: str,
    rate_limiter: RateLimiter,
) -> Optional[ScoredJob]:
    """
    Score a single job against the candidate profile using Gemini Flash.

    Args:
        job: Parsed job to score.
        resume_text: Full resume text for the prompt.
        feedback_context: User feedback context string.
        rate_limiter: Rate limiter instance.

    Returns:
        ScoredJob if successful, None if LLM call fails.
    """
    rate_limiter.wait_if_needed()

    prompt = USER_PROMPT_TEMPLATE.format(
        resume_text=resume_text,
        feedback_context=feedback_context,
        company=job.company,
        title=job.title,
        location=job.location,
        remote_type=job.remote_type.value,
        description=job.description,
    )

    try:
        response = call_gemini_flash(SYSTEM_PROMPT, prompt)
        result_dict = parse_json_response(response)
    except json.JSONDecodeError as e:
        logger.error(
            f"  ✗ JSON parse error for {job.company} — {job.title}: {e}\n"
            f"    Raw response ({len(response) if response else 0} chars): "
            f"{repr(response[:200]) if response else 'EMPTY'}"
        )
        return None
    except Exception as e:
        logger.error(f"  ✗ Gemini error for {job.company} — {job.title}: {e}")
        return None

    try:
        verdict_str = result_dict.get("verdict", "WEAK_FIT")
        try:
            verdict = Verdict(verdict_str)
        except ValueError:
            verdict = Verdict.WEAK_FIT

        match = MatchResult(
            score=min(100, max(0, result_dict.get("score", 0))),
            skills_match=min(40, max(0, result_dict.get("skills_match", 0))),
            experience_fit=min(25, max(0, result_dict.get("experience_fit", 0))),
            location_fit=min(15, max(0, result_dict.get("location_fit", 0))),
            salary_signal=min(10, max(0, result_dict.get("salary_signal", 0))),
            company_quality=min(10, max(0, result_dict.get("company_quality", 0))),
            key_match_points=result_dict.get("key_match_points", [])[:3],
            concerns=result_dict.get("concerns", [])[:2],
            verdict=verdict,
        )

        logger.info(
            f"  ✓ {job.company} — {job.title}: "
            f"{match.score}/100 ({match.verdict.value})"
        )
        return ScoredJob(job=job, match=match)

    except json.JSONDecodeError as e:
        logger.error(f"  ✗ JSON parse error for {job.company} — {job.title}: {e}")
        return None
    except Exception as e:
        logger.error(f"  ✗ Gemini error for {job.company} — {job.title}: {e}")
        return None


# ── Main Matcher Entry Point ───────────────────────────────────

def run_matcher(parsed_jobs: list[ParsedJob]) -> list[ScoredJob]:
    """
    Execute the Matcher agent — score all parsed jobs with Gemini Flash.

    Uses ThreadPoolExecutor with concurrency=3 to respect RPM limits.
    Keeps only jobs scoring >= threshold, caps at top 15.

    Args:
        parsed_jobs: List of parsed, filtered jobs from Parser.

    Returns:
        Top-scoring ScoredJob list, sorted by score descending.
    """
    logger.info("=" * 60)
    logger.info("🎯 AGENT 3: MATCHER — Scoring jobs with Gemini Flash")
    logger.info("=" * 60)
    logger.info(f"Scoring {len(parsed_jobs)} jobs (concurrency={MATCHER_CONCURRENCY})")

    # Load resume text
    if RESUME_PROFILE_PATH.exists():
        profile = load_json_file(RESUME_PROFILE_PATH)
        resume_text = profile.get("resume_text", "")
    else:
        logger.error("Resume profile not found!")
        resume_text = ""

    # Load feedback context
    feedback_context = _load_feedback_context()
    if feedback_context:
        logger.info("Loaded user feedback for calibration")

    # Rate limiter: 15 RPM for free tier
    rate_limiter = RateLimiter(max_per_minute=15)

    # Score jobs with thread pool (concurrent but rate-limited)
    scored: list[ScoredJob] = []

    with ThreadPoolExecutor(max_workers=MATCHER_CONCURRENCY) as executor:
        futures = [
            executor.submit(
                _score_single_job, job, resume_text, feedback_context, rate_limiter
            )
            for job in parsed_jobs
        ]

        for future in futures:
            try:
                result = future.result(timeout=120)
                if result is not None:
                    scored.append(result)
            except Exception as e:
                logger.error(f"Matcher thread error: {e}")

    # Filter by threshold
    above_threshold = [s for s in scored if s.match.score >= MATCH_SCORE_THRESHOLD]
    below_threshold = len(scored) - len(above_threshold)

    logger.info(
        f"Scoring complete: {len(above_threshold)} above threshold "
        f"({MATCH_SCORE_THRESHOLD}+), {below_threshold} below"
    )

    # Sort by score descending, cap at MAX_JOBS_AFTER_MATCH
    above_threshold.sort(key=lambda s: s.match.score, reverse=True)
    top_jobs = above_threshold[:MAX_JOBS_AFTER_MATCH]

    # Log verdict distribution
    verdicts = {}
    for s in top_jobs:
        v = s.match.verdict.value
        verdicts[v] = verdicts.get(v, 0) + 1
    logger.info(f"Verdict distribution: {verdicts}")

    logger.info(f"🎯 Matcher complete: {len(top_jobs)} top jobs selected")
    return top_jobs
