"""
Pydantic models for all data flowing through the pipeline.

Every agent produces and consumes typed models — no raw dicts floating around.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# ── Enums ──────────────────────────────────────────────────────

class RemoteType(str, Enum):
    """Remote work classification."""
    REMOTE = "remote"
    HYBRID = "hybrid"
    ONSITE = "onsite"
    UNKNOWN = "unknown"


class JobSource(str, Enum):
    """Where the job was discovered."""
    GREENHOUSE = "greenhouse"
    LEVER = "lever"
    ASHBY = "ashby"
    SERPAPI = "serpapi"
    REMOTEOK = "remoteok"
    SCRAPEGRAPH = "scrapegraph"


class Verdict(str, Enum):
    """Matcher verdict categories."""
    STRONG_FIT = "STRONG_FIT"
    GOOD_FIT = "GOOD_FIT"
    STRETCH = "STRETCH"
    WEAK_FIT = "WEAK_FIT"
    AVOID = "AVOID"


class FeedbackStatus(str, Enum):
    """User feedback on a job."""
    APPLIED = "APPLIED"
    MAYBE = "MAYBE"
    REJECTED = "REJECTED"


# ── Job Models ─────────────────────────────────────────────────

class RawJob(BaseModel):
    """Raw job data straight from a source API, before normalization."""
    source: JobSource
    company: str
    title: str
    location: str = ""
    description: str = ""
    apply_url: str = ""
    posted_date: Optional[str] = None
    raw: dict = Field(default_factory=dict)


class ParsedJob(BaseModel):
    """Normalized, filtered job ready for LLM scoring."""
    id: str = Field(description="SHA-256 hash of company+title+location")
    source: JobSource
    company: str
    title: str
    location: str
    remote_type: RemoteType = RemoteType.UNKNOWN
    experience_required: str = ""
    salary_range: str = ""
    description: str = Field(max_length=2000)
    apply_url: str = ""
    posted_date: str = ""
    raw: dict = Field(default_factory=dict)


class MatchResult(BaseModel):
    """LLM scoring output for a single job."""
    score: int = Field(ge=0, le=100)
    skills_match: int = Field(ge=0, le=40)
    experience_fit: int = Field(ge=0, le=25)
    location_fit: int = Field(ge=0, le=15)
    salary_signal: int = Field(ge=0, le=10)
    company_quality: int = Field(ge=0, le=10)
    key_match_points: list[str] = Field(default_factory=list)
    concerns: list[str] = Field(default_factory=list)
    verdict: Verdict = Verdict.WEAK_FIT


class ScoredJob(BaseModel):
    """A parsed job with its match score attached."""
    job: ParsedJob
    match: MatchResult


class EnrichedJob(BaseModel):
    """Scored job with optional HR email enrichment."""
    scored: ScoredJob
    hr_emails: list[str] = Field(default_factory=list)
    hiring_manager: str = ""


class EmailDraft(BaseModel):
    """Generated cold email and outreach content."""
    subject: str
    body: str
    talking_points: list[str] = Field(default_factory=list)
    linkedin_message: str = ""


class FinalJob(BaseModel):
    """Complete job record ready for Sheets/Telegram."""
    enriched: EnrichedJob
    email_draft: Optional[EmailDraft] = None


# ── Feedback ───────────────────────────────────────────────────

class FeedbackEntry(BaseModel):
    """User feedback on a previously surfaced job."""
    job_id: str
    user_marked: FeedbackStatus
    notes: str = ""


# ── Target Company ─────────────────────────────────────────────

class TargetCompany(BaseModel):
    """A company to monitor for job openings."""
    name: str
    slug: str
    ats: Optional[str] = None  # greenhouse, lever, ashby, or None
    category: str = ""


# ── Pipeline State ─────────────────────────────────────────────

class PipelineStats(BaseModel):
    """Statistics for the daily pipeline run."""
    date: str = Field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d"))
    total_raw: int = 0
    after_parse: int = 0
    after_match: int = 0
    after_enrich: int = 0
    after_write: int = 0
    strong_fits: int = 0
    good_fits: int = 0
    errors: list[str] = Field(default_factory=list)
