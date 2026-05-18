"""
Agent 5: Writer — Cold email and outreach content generation.

Uses Gemini 2.5 Pro to generate personalized cold emails,
talking points, and LinkedIn connection messages for top-scoring jobs.
"""

from __future__ import annotations

from loguru import logger

from config.settings import WRITER_SCORE_THRESHOLD
from models.schemas import EnrichedJob, EmailDraft, FinalJob
from utils.llm import call_gemini_pro, RateLimiter


# ── Prompts ────────────────────────────────────────────────────

EMAIL_SYSTEM_PROMPT = """You are writing a personalized cold email from Bhavesh Kanoje (AI Engineer, ~1.5 yrs exp, GenAI specialist) to a hiring manager. Make it specific, NOT generic. 120-150 words max. No corporate filler. Tone: confident but not arrogant.

ADDITIONAL HARD CONSTRAINTS — violating any breaks the email:
- NEVER use placeholders like "[Hiring Manager Name]" or "[Name]". If no name is given, open with "Hi there," or "Hi {company} team,".
- NEVER use these phrases: "I'm confident", "I'm excited to", "I would love to", "I am writing", "I hope this email finds you well", "I came across".
- Include exactly ONE concrete metric from the candidate's projects (97.47% accuracy, 92% accuracy, <10 s audio, 0.5B params, etc.).
- Include EITHER `github.com/bhau23` OR `bhaveshai.in` ONCE inline in the email body (not only in signature).
- Reference ONE specific company artifact: a stated mission, a product, a blog post, a model release, or a published team focus — never generic phrases like "your work in AI"."""

EMAIL_USER_PROMPT_TEMPLATE = """CANDIDATE PROFILE:
- Name: Bhavesh Kanoje
- Current: AI Engineer at eQOURSE
- Specialty: GenAI, LLMs, RAG, Agentic AI, Computer Vision
- Key projects to pick from based on JD relevance:
  1. Bhavesh AI — zero-shot voice cloning on Llama backbone (<10s audio, 0.5B params)
  2. Smart Parking — 97.47% real-time CV accuracy (YOLOv8, OpenCV)
  3. Anomaly Detection — GAN-based, 92% accuracy on CCTV surveillance
  4. Disaster Impact Analyzer — multimodal AI for govt response
- GitHub: github.com/bhau23
- Portfolio: bhaveshai.in
- Oracle Generative AI Professional certified

JOB:
Company: {company}
Title: {title}
Location: {location} | Remote: {remote_type}
Description: {description}
{hr_info}

OUTPUT FORMAT:
Subject: [Your email subject line]

[Email body — 120-150 words max]

---TALKING_POINTS---
1. [First talking point specific to this company for application form]
2. [Second talking point]
3. [Third talking point]

---LINKEDIN_MESSAGE---
[LinkedIn connection request message — under 200 characters]"""


# ── Parsing ────────────────────────────────────────────────────

def _parse_writer_output(text: str) -> EmailDraft:
    """
    Parse the structured output from the Writer LLM into an EmailDraft.

    Args:
        text: Raw LLM response with email, talking points, and LinkedIn message.

    Returns:
        Parsed EmailDraft object.
    """
    subject = ""
    body = ""
    talking_points: list[str] = []
    linkedin_message = ""

    # Split into sections
    sections = text.split("---TALKING_POINTS---")
    email_section = sections[0].strip() if sections else text.strip()

    # Extract subject and body
    lines = email_section.split("\n")
    body_lines: list[str] = []
    for i, line in enumerate(lines):
        if line.strip().lower().startswith("subject:"):
            subject = line.split(":", 1)[1].strip()
        else:
            body_lines.append(line)
    body = "\n".join(body_lines).strip()

    # Extract talking points
    if len(sections) > 1:
        remaining = sections[1]
        linkedin_parts = remaining.split("---LINKEDIN_MESSAGE---")
        tp_section = linkedin_parts[0].strip()

        for line in tp_section.split("\n"):
            line = line.strip()
            if line and (line[0].isdigit() or line.startswith("-")):
                # Remove numbering
                cleaned = line.lstrip("0123456789.-) ").strip()
                if cleaned:
                    talking_points.append(cleaned)

        # Extract LinkedIn message
        if len(linkedin_parts) > 1:
            linkedin_message = linkedin_parts[1].strip()
            # Enforce 200 char limit
            if len(linkedin_message) > 200:
                linkedin_message = linkedin_message[:197] + "..."

    return EmailDraft(
        subject=subject or f"AI Engineer excited about {text[:30]}",
        body=body,
        talking_points=talking_points[:3],
        linkedin_message=linkedin_message,
    )


# ── Single Job Email Generation ───────────────────────────────

def _generate_email(
    enriched: EnrichedJob,
    rate_limiter: RateLimiter,
) -> EmailDraft | None:
    """
    Generate a cold email for a single enriched job.

    Args:
        enriched: Job with enrichment data.
        rate_limiter: Rate limiter for API calls.

    Returns:
        EmailDraft if successful, None if generation fails.
    """
    rate_limiter.wait_if_needed()

    job = enriched.scored.job
    hr_info = ""
    if enriched.hiring_manager:
        hr_info = f"Hiring Manager: {enriched.hiring_manager}"
    if enriched.hr_emails:
        hr_info += f"\nHR Email(s): {', '.join(enriched.hr_emails)}"

    prompt = EMAIL_USER_PROMPT_TEMPLATE.format(
        company=job.company,
        title=job.title,
        location=job.location,
        remote_type=job.remote_type.value,
        description=job.description,
        hr_info=hr_info,
    )

    try:
        response = call_gemini_pro(EMAIL_SYSTEM_PROMPT, prompt)
        draft = _parse_writer_output(response)

        logger.info(
            f"  ✉ {job.company} — {job.title}: "
            f"Subject: \"{draft.subject[:50]}...\""
        )
        return draft

    except Exception as e:
        logger.error(f"  ✗ Email generation failed for {job.company}: {e}")
        return None


# ── Main Writer Entry Point ────────────────────────────────────

def run_writer(enriched_jobs: list[EnrichedJob]) -> list[FinalJob]:
    """
    Execute the Writer agent — generate cold emails for top-scoring jobs.

    Only generates emails for jobs with score >= WRITER_SCORE_THRESHOLD.

    Args:
        enriched_jobs: Enriched jobs from Enricher.

    Returns:
        List of FinalJob objects with optional email drafts.
    """
    logger.info("=" * 60)
    logger.info("✉️  AGENT 5: WRITER — Generating cold emails with Gemini Pro")
    logger.info("=" * 60)

    rate_limiter = RateLimiter(max_per_minute=10)
    final_jobs: list[FinalJob] = []
    emails_generated: int = 0

    for enriched in enriched_jobs:
        score = enriched.scored.match.score

        if score >= WRITER_SCORE_THRESHOLD:
            draft = _generate_email(enriched, rate_limiter)
            if draft:
                emails_generated += 1
            final_jobs.append(FinalJob(enriched=enriched, email_draft=draft))
        else:
            # Still include the job but without an email draft
            final_jobs.append(FinalJob(enriched=enriched, email_draft=None))
            logger.debug(
                f"  Skipped email for {enriched.scored.job.company} "
                f"(score {score} < {WRITER_SCORE_THRESHOLD})"
            )

    logger.info(
        f"✉️  Writer complete: {emails_generated} emails generated "
        f"for {len(final_jobs)} jobs"
    )
    return final_jobs
