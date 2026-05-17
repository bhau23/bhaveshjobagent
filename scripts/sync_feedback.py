"""
Feedback Sync Script.

Reads the "Status" column from Google Sheets and updates data/feedback.json.
Run this periodically (e.g., daily before the main pipeline).

Usage:
    python scripts/sync_feedback.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from loguru import logger

from config.settings import (
    GOOGLE_SHEETS_CREDENTIALS_PATH,
    GOOGLE_SHEET_ID,
    DATA_DIR,
    FEEDBACK_PATH,
)
from models.schemas import FeedbackEntry, FeedbackStatus
from utils.helpers import load_json_file, save_json_file


def sync_feedback_from_sheets() -> None:
    """
    Read Status column from all daily tabs in Google Sheets.

    Looks for rows where the user has filled in the "Status" column
    (APPLIED, MAYBE, REJECTED) and adds them to feedback.json.
    """
    try:
        import gspread
        from google.oauth2.service_account import Credentials

        scopes = [
            "https://www.googleapis.com/auth/spreadsheets.readonly",
            "https://www.googleapis.com/auth/drive.readonly",
        ]

        creds = Credentials.from_service_account_file(
            GOOGLE_SHEETS_CREDENTIALS_PATH, scopes=scopes
        )
        client = gspread.authorize(creds)
        spreadsheet = client.open_by_key(GOOGLE_SHEET_ID)

    except Exception as e:
        logger.error(f"Cannot connect to Google Sheets: {e}")
        return

    # Load existing feedback
    existing: list[dict] = []
    if FEEDBACK_PATH.exists():
        existing = load_json_file(FEEDBACK_PATH)
    existing_ids = {e["job_id"] for e in existing}

    new_entries: list[dict] = []

    # Iterate all worksheets (daily tabs)
    for ws in spreadsheet.worksheets():
        try:
            records = ws.get_all_records()
        except Exception:
            continue

        for row in records:
            status = str(row.get("Status", "")).strip().upper()
            if status not in ("APPLIED", "MAYBE", "REJECTED"):
                continue

            # Generate job ID from row data
            company = str(row.get("Company", ""))
            title = str(row.get("Title", ""))
            location = str(row.get("Location", ""))

            from utils.helpers import generate_job_id
            job_id = generate_job_id(company, title, location)

            if job_id in existing_ids:
                continue

            entry = FeedbackEntry(
                job_id=job_id,
                user_marked=FeedbackStatus(status),
                notes=f"{company} — {title}",
            )
            new_entries.append(entry.model_dump())
            existing_ids.add(job_id)

    if new_entries:
        existing.extend(new_entries)
        save_json_file(FEEDBACK_PATH, existing)
        logger.info(
            f"✅ Synced {len(new_entries)} new feedback entries "
            f"(total: {len(existing)})"
        )
    else:
        logger.info("No new feedback to sync")


if __name__ == "__main__":
    logger.remove()
    logger.add(sys.stdout, level="INFO")
    logger.info("Syncing feedback from Google Sheets...")
    sync_feedback_from_sheets()
    logger.info("Done!")
