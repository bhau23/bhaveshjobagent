"""
Agent 6: Notifier — Google Sheets + Telegram reporting.

Appends daily results to Google Sheets and sends a Telegram summary.
Includes backup to local JSON if Sheets write fails.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Optional

import requests
from loguru import logger

from config.settings import (
    GOOGLE_SHEETS_CREDENTIALS_PATH,
    GOOGLE_SHEET_ID,
    TELEGRAM_BOT_TOKEN,
    TELEGRAM_CHAT_ID,
    DATA_DIR,
)
from models.schemas import FinalJob, PipelineStats
from utils.helpers import save_json_file, today_str


# ── Google Sheets ──────────────────────────────────────────────

def _write_to_sheets(final_jobs: list[FinalJob], stats: PipelineStats) -> bool:
    """
    Write daily results to Google Sheets.

    Creates a new tab named YYYY-MM-DD and writes all jobs with columns:
    Date, Source, Company, Title, Location, Score, Verdict, Match_Points,
    Concerns, Apply_URL, HR_Email, Email_Draft, Status.

    Args:
        final_jobs: List of final processed jobs.
        stats: Pipeline run statistics.

    Returns:
        True if successful, False otherwise.
    """
    try:
        import gspread
        from google.oauth2.service_account import Credentials

        scopes = [
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive",
        ]

        creds = Credentials.from_service_account_file(
            GOOGLE_SHEETS_CREDENTIALS_PATH, scopes=scopes
        )
        client = gspread.authorize(creds)
        spreadsheet = client.open_by_key(GOOGLE_SHEET_ID)

        # Create new daily tab
        tab_name = today_str()
        try:
            worksheet = spreadsheet.add_worksheet(
                title=tab_name, rows=str(len(final_jobs) + 5), cols="15"
            )
        except Exception:
            # Tab might already exist — use it
            try:
                worksheet = spreadsheet.worksheet(tab_name)
                worksheet.clear()
            except Exception:
                worksheet = spreadsheet.sheet1

        # Header row
        headers = [
            "Date", "Source", "Company", "Title", "Location", "Score",
            "Verdict", "Match Points", "Concerns", "Apply URL",
            "HR Email", "Email Subject", "Email Draft", "LinkedIn Msg", "Status",
        ]
        worksheet.append_row(headers)

        # Data rows
        for fj in final_jobs:
            job = fj.enriched.scored.job
            match = fj.enriched.scored.match

            match_points = "; ".join(match.key_match_points)
            concerns = "; ".join(match.concerns)
            hr_emails = ", ".join(fj.enriched.hr_emails)

            email_subject = ""
            email_body = ""
            linkedin_msg = ""

            if fj.email_draft:
                email_subject = fj.email_draft.subject
                email_body = fj.email_draft.body
                linkedin_msg = fj.email_draft.linkedin_message

            row = [
                today_str(),
                job.source.value,
                job.company,
                job.title,
                job.location,
                match.score,
                match.verdict.value,
                match_points,
                concerns,
                job.apply_url,
                hr_emails,
                email_subject,
                email_body,
                linkedin_msg,
                "",  # Status — user fills this
            ]
            worksheet.append_row(row)

        # Format header row (bold)
        worksheet.format("A1:O1", {"textFormat": {"bold": True}})

        logger.info(f"✅ Google Sheets: wrote {len(final_jobs)} jobs to tab '{tab_name}'")
        return True

    except ImportError:
        logger.error("gspread not installed — cannot write to Sheets")
        return False
    except FileNotFoundError:
        logger.error(
            f"Service account file not found: {GOOGLE_SHEETS_CREDENTIALS_PATH}"
        )
        return False
    except Exception as e:
        logger.error(f"Google Sheets write failed: {e}")
        return False


def _save_backup(final_jobs: list[FinalJob], stats: PipelineStats) -> None:
    """
    Save results to a local JSON backup file.

    Args:
        final_jobs: List of final processed jobs.
        stats: Pipeline run statistics.
    """
    backup_path = DATA_DIR / f"backup_{today_str()}.json"

    backup_data = {
        "date": today_str(),
        "stats": stats.model_dump(),
        "jobs": [],
    }

    for fj in final_jobs:
        job_data = {
            "id": fj.enriched.scored.job.id,
            "company": fj.enriched.scored.job.company,
            "title": fj.enriched.scored.job.title,
            "location": fj.enriched.scored.job.location,
            "score": fj.enriched.scored.match.score,
            "verdict": fj.enriched.scored.match.verdict.value,
            "match_points": fj.enriched.scored.match.key_match_points,
            "concerns": fj.enriched.scored.match.concerns,
            "apply_url": fj.enriched.scored.job.apply_url,
            "hr_emails": fj.enriched.hr_emails,
            "email_draft": fj.email_draft.model_dump() if fj.email_draft else None,
        }
        backup_data["jobs"].append(job_data)

    save_json_file(backup_path, backup_data)
    logger.info(f"💾 Backup saved to {backup_path}")


# ── Telegram ───────────────────────────────────────────────────

def _send_telegram(
    final_jobs: list[FinalJob],
    stats: PipelineStats,
    sheets_url: str = "",
) -> bool:
    """
    Send a summary message via Telegram bot.

    Args:
        final_jobs: List of final processed jobs.
        stats: Pipeline run statistics.
        sheets_url: URL to the Google Sheet (if available).

    Returns:
        True if message sent successfully, False otherwise.
    """
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        logger.warning("Telegram credentials not set — skipping notification")
        return False

    # Count verdicts
    strong = sum(
        1 for fj in final_jobs
        if fj.enriched.scored.match.verdict.value == "STRONG_FIT"
    )
    good = sum(
        1 for fj in final_jobs
        if fj.enriched.scored.match.verdict.value == "GOOD_FIT"
    )

    # Build top picks list
    top_picks = sorted(
        final_jobs,
        key=lambda fj: fj.enriched.scored.match.score,
        reverse=True,
    )[:5]

    picks_text = ""
    for i, fj in enumerate(top_picks, 1):
        job = fj.enriched.scored.job
        score = fj.enriched.scored.match.score
        picks_text += f"\n{i}. {job.company} — {job.title} ({score}/100)"

    # Build message
    message = (
        f"🎯 *Daily Jobs Report — {today_str()}*\n\n"
        f"Total scanned: {stats.total_raw}\n"
        f"After filtering: {stats.after_parse}\n"
        f"Scored: {stats.after_match}\n"
        f"Strong matches: {strong}\n"
        f"Good matches: {good}\n\n"
        f"*Top picks:*{picks_text}"
    )

    if sheets_url:
        message += f"\n\n📊 [Full sheet]({sheets_url})"

    # Low volume alert
    if stats.total_raw < 10:
        message = (
            f"⚠️ *Low job volume today* — only {stats.total_raw} jobs found.\n"
            f"Check logs for errors.\n\n" + message
        )

    # Error summary
    if stats.errors:
        error_text = "\n".join(f"• {e}" for e in stats.errors[:5])
        message += f"\n\n⚠️ Errors:\n{error_text}"

    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        payload = {
            "chat_id": TELEGRAM_CHAT_ID,
            "text": message,
            "parse_mode": "Markdown",
            "disable_web_page_preview": True,
        }
        resp = requests.post(url, json=payload, timeout=10)

        if resp.status_code == 200:
            logger.info("📱 Telegram notification sent successfully")
            return True
        else:
            logger.error(f"Telegram API returned {resp.status_code}: {resp.text}")
            return False

    except Exception as e:
        logger.error(f"Telegram send failed: {e}")
        return False


# ── Main Notifier Entry Point ──────────────────────────────────

def run_notifier(final_jobs: list[FinalJob], stats: PipelineStats) -> None:
    """
    Execute the Notifier agent — report results to Sheets + Telegram.

    Always saves a local backup. If Sheets write fails, the backup
    is the fallback. Telegram is best-effort.

    Args:
        final_jobs: Complete list of processed jobs.
        stats: Pipeline run statistics.
    """
    logger.info("=" * 60)
    logger.info("📢 AGENT 6: NOTIFIER — Reporting results")
    logger.info("=" * 60)

    # Always save backup first
    _save_backup(final_jobs, stats)

    # Write to Google Sheets
    sheets_success = False
    sheets_url = ""

    if GOOGLE_SHEET_ID and GOOGLE_SHEETS_CREDENTIALS_PATH:
        sheets_success = _write_to_sheets(final_jobs, stats)
        if sheets_success:
            sheets_url = f"https://docs.google.com/spreadsheets/d/{GOOGLE_SHEET_ID}"
    else:
        logger.warning("Google Sheets not configured — results saved to backup only")

    # Send Telegram notification
    _send_telegram(final_jobs, stats, sheets_url)

    # Final summary
    logger.info("=" * 60)
    logger.info("📢 Notifier complete")
    logger.info(f"  Sheets: {'✅' if sheets_success else '❌ (backup saved)'}")
    logger.info(f"  Telegram: {'configured' if TELEGRAM_BOT_TOKEN else 'not configured'}")
    logger.info(f"  Backup: {DATA_DIR / f'backup_{today_str()}.json'}")
    logger.info("=" * 60)
