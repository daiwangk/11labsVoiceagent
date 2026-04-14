"""
tools/airtable_tool.py
Read and write debtor records in Airtable.
"""

from __future__ import annotations
import os
from datetime import datetime
from typing import Optional

from pyairtable import Api
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from models.schemas import DebtorRecord, CallStatus, CallOutcome
from utils.logger import get_logger

log = get_logger("airtable_tool")

AIRTABLE_API_KEY    = os.getenv("AIRTABLE_API_KEY", "")
AIRTABLE_BASE_ID    = os.getenv("AIRTABLE_BASE_ID", "")
AIRTABLE_TABLE_NAME = os.getenv("AIRTABLE_TABLE_NAME", "Debtors")


def _get_table():
    api = Api(AIRTABLE_API_KEY)
    return api.table(AIRTABLE_BASE_ID, AIRTABLE_TABLE_NAME)


def _parse_record(r: dict) -> DebtorRecord:
    """Convert raw Airtable row dict to a DebtorRecord."""
    f = r.get("fields", {})
    return DebtorRecord(
        record_id=r["id"],
        name=f.get("Name", "Unknown"),
        phone=f.get("Phone", ""),
        email=f.get("Email"),
        debt_amount=float(f.get("Debt Number", 0)),
        currency=f.get("Currency", "USD"),
        due_date=datetime.fromisoformat(f["DueDate"]) if f.get("DueDate") else None,
        product=f.get("Product", ""),
        company_name=f.get("Company Name", ""),
        timezone=f.get("TimeZone", "UTC"),
        call_status=CallStatus(f.get("CallStatus", "pending")),
        call_outcome=CallOutcome(f["CallOutcome"]) if f.get("CallOutcome") else None,
        last_called_at=datetime.fromisoformat(f["LastCalledAt"]) if f.get("LastCalledAt") else None,
        call_attempts=int(f.get("CallAttempts", 0)),
        notes=f.get("Notes"),
        whatsapp_thread_id=f.get("WhatsAppThreadId"),
    )


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    retry=retry_if_exception_type(Exception),
    reraise=True,
)
def fetch_pending_debtors(max_records: int = 50) -> list[DebtorRecord]:
    """
    Return all debtors with status 'pending' or 'scheduled'
    (i.e. those that still need to be called).
    """
    log.info("airtable_fetch_pending_start", max_records=max_records)
    try:
        table = _get_table()
        rows = table.all(
            formula="OR({CallStatus}='pending',{CallStatus}='scheduled')",
            max_records=max_records,
        )
        records = [_parse_record(r) for r in rows]
        log.info("airtable_fetch_pending_done", count=len(records))
        return records
    except Exception as exc:
        log.error("airtable_fetch_error", error=str(exc))
        raise


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    reraise=True,
)
def update_call_status(
    record_id: str,
    status: CallStatus,
    outcome: Optional[CallOutcome] = None,
    notes: Optional[str] = None,
) -> None:
    """Update the call status (and optionally outcome) for a debtor record."""
    log.info("airtable_update_status", record_id=record_id, status=status)
    try:
        table = _get_table()
        fields: dict = {
            "CallStatus": status.value,
            "LastCalledAt": datetime.utcnow().isoformat(),
        }
        if outcome:
            fields["CallOutcome"] = outcome.value
        if notes:
            fields["Notes"] = notes

        # Increment attempts counter
        existing = table.get(record_id)
        attempts = int(existing.get("fields", {}).get("CallAttempts", 0)) + 1
        fields["CallAttempts"] = attempts

        table.update(record_id, fields)
        log.info("airtable_update_ok", record_id=record_id, attempts=attempts)
    except Exception as exc:
        log.error("airtable_update_error", record_id=record_id, error=str(exc))
        raise


def fetch_debtor_by_phone(phone: str) -> Optional[DebtorRecord]:
    """Look up a single debtor by phone number (for WhatsApp inbound)."""
    try:
        table = _get_table()
        # Normalise: strip spaces/dashes
        clean = phone.replace(" ", "").replace("-", "")
        rows = table.all(formula=f"FIND('{clean}', SUBSTITUTE({{Phone}}, '-', ''))")
        if rows:
            return _parse_record(rows[0])
        log.warning("airtable_debtor_not_found_by_phone", phone=phone)
        return None
    except Exception as exc:
        log.error("airtable_phone_lookup_error", phone=phone, error=str(exc))
        return None


def fetch_all_completed() -> list[DebtorRecord]:
    """Return all records with a completed status — used by the Learning Agent."""
    try:
        table = _get_table()
        rows = table.all(formula="OR({CallStatus}='completed',{CallStatus}='failed')")
        return [_parse_record(r) for r in rows]
    except Exception as exc:
        log.error("airtable_fetch_completed_error", error=str(exc))
        return []
