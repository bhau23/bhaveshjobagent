"""
AI Job Hunter Agent — Main Orchestrator.

Runs the full 6-agent pipeline:
  Scout → Parser → Matcher → Enricher → Writer → Notifier

Usage:
    python main.py
"""

from __future__ import annotations

import asyncio
import sys
import time
from datetime import datetime

# Fix Windows console encoding for Unicode characters
if sys.stdout.encoding != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
if sys.stderr.encoding != "utf-8":
    sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]

from loguru import logger

from config.settings import LOGS_DIR, DATA_DIR, MIN_JOBS_PER_DAY
from models.schemas import PipelineStats
from utils.helpers import today_str


# ── Logging Setup ──────────────────────────────────────────────

def _setup_logging() -> None:
    """Configure loguru with console and file sinks."""
    # Remove default handler
    logger.remove()

    # Console: colorful, INFO level
    logger.add(
        sys.stdout,
        format=(
            "<green>{time:HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{message}</cyan>"
        ),
        level="INFO",
        colorize=True,
    )

    # File: detailed, DEBUG level
    log_file = LOGS_DIR / f"daily_{today_str()}.log"
    logger.add(
        str(log_file),
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} | {message}",
        level="DEBUG",
        rotation="10 MB",
        retention="30 days",
    )

    logger.info(f"Logging to: {log_file}")


# ── Main Pipeline ──────────────────────────────────────────────

async def run_pipeline() -> None:
    """Execute the full 6-agent pipeline."""
    start_time = time.time()
    stats = PipelineStats()

    print("\n" + "═" * 70)
    print("  🎯 AI JOB HUNTER AGENT")
    print(f"  Date: {today_str()}")
    print(f"  Time: {datetime.now().strftime('%H:%M:%S')}")
    print("═" * 70 + "\n")

    try:
        # ── Agent 1: Scout ─────────────────────────────────────
        from agents.scout import run_scout

        raw_jobs = await run_scout()
        stats.total_raw = len(raw_jobs)

        if stats.total_raw == 0:
            logger.warning("No jobs discovered — check API keys and network")
            stats.errors.append("Zero jobs discovered from all sources")

        # ── Agent 2: Parser ────────────────────────────────────
        from agents.parser import run_parser

        parsed_jobs = run_parser(raw_jobs)
        stats.after_parse = len(parsed_jobs)

        if len(parsed_jobs) == 0:
            logger.warning("All jobs filtered out — relaxing filters may help")
            stats.errors.append("Zero jobs after filtering")

        # ── Agent 3: Matcher ───────────────────────────────────
        from agents.matcher import run_matcher

        scored_jobs = run_matcher(parsed_jobs)
        stats.after_match = len(scored_jobs)
        stats.strong_fits = sum(
            1 for s in scored_jobs if s.match.verdict.value == "STRONG_FIT"
        )
        stats.good_fits = sum(
            1 for s in scored_jobs if s.match.verdict.value == "GOOD_FIT"
        )

        # ── Agent 4: Enricher ──────────────────────────────────
        from agents.enricher import run_enricher

        enriched_jobs = run_enricher(scored_jobs)
        stats.after_enrich = len(enriched_jobs)

        # ── Agent 5: Writer ────────────────────────────────────
        from agents.writer import run_writer

        final_jobs = run_writer(enriched_jobs)
        stats.after_write = len(final_jobs)

        # ── Agent 6: Notifier ──────────────────────────────────
        from agents.notifier import run_notifier

        run_notifier(final_jobs, stats)

    except Exception as e:
        logger.exception(f"Pipeline crashed: {e}")
        stats.errors.append(f"Pipeline crash: {str(e)}")

        # Try to send error notification via Telegram
        try:
            from agents.notifier import _send_telegram
            _send_telegram([], stats)
        except Exception:
            pass

    # ── Final Report ───────────────────────────────────────────
    elapsed = time.time() - start_time

    print("\n" + "═" * 70)
    print("  📊 PIPELINE SUMMARY")
    print("═" * 70)
    print(f"  Total time:      {elapsed:.1f}s")
    print(f"  Raw discovered:  {stats.total_raw}")
    print(f"  After filtering: {stats.after_parse}")
    print(f"  After scoring:   {stats.after_match}")
    print(f"  Strong fits:     {stats.strong_fits}")
    print(f"  Good fits:       {stats.good_fits}")
    if stats.errors:
        print(f"  Errors:          {len(stats.errors)}")
        for err in stats.errors:
            print(f"    ⚠️  {err}")
    print("═" * 70 + "\n")


# ── Entry Point ────────────────────────────────────────────────

def main() -> None:
    """Application entry point."""
    _setup_logging()
    logger.info("Starting AI Job Hunter Agent pipeline")

    # Ensure data dir exists
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    # Run the async pipeline
    asyncio.run(run_pipeline())

    logger.info("Pipeline complete. Goodbye! 👋")


if __name__ == "__main__":
    main()
