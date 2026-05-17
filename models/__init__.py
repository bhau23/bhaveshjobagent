"""Models package."""

from models.schemas import (
    RawJob,
    ParsedJob,
    MatchResult,
    ScoredJob,
    EnrichedJob,
    EmailDraft,
    FinalJob,
    FeedbackEntry,
    TargetCompany,
    PipelineStats,
    RemoteType,
    JobSource,
    Verdict,
    FeedbackStatus,
)

__all__ = [
    "RawJob",
    "ParsedJob",
    "MatchResult",
    "ScoredJob",
    "EnrichedJob",
    "EmailDraft",
    "FinalJob",
    "FeedbackEntry",
    "TargetCompany",
    "PipelineStats",
    "RemoteType",
    "JobSource",
    "Verdict",
    "FeedbackStatus",
]
