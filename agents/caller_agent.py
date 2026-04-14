"""
agents/caller_agent.py

Hermes-style Caller Agent.
Responsibilities:
  1. Trigger the ElevenLabs outbound voice call for a debtor
  2. Wait for (or poll for) the conversation result
  3. Classify the outcome
  4. Update Airtable with the result
  5. Write the call record to the JSONL log (used by Learning Agent)
"""

from __future__ import annotations
import json
import time
from datetime import datetime
from pathlib import Path

from models.schemas import DebtorRecord, CallRecord, CallOutcome, CallStatus
from tools.elevenlabs_tool import trigger_outbound_call, get_conversation_result, classify_outcome
from tools.airtable_tool import update_call_status
from utils.logger import get_logger

log = get_logger("caller_agent")

CALL_LOG_PATH = Path("logs/call_outcomes.jsonl")
CALL_LOG_PATH.parent.mkdir(exist_ok=True)

# How long to wait before fetching the conversation result (seconds)
RESULT_POLL_DELAY = 90


def execute_call(debtor: DebtorRecord) -> CallRecord:
    """
    Trigger an ElevenLabs call for the debtor, wait for the result,
    log it, and update Airtable. Returns a CallRecord.
    """
    log.info("caller_execute_start", record_id=debtor.record_id, name=debtor.name, phone=debtor.phone)

    # ── 1. Mark as in-progress in Airtable ───────────────────────────────────
    update_call_status(debtor.record_id, CallStatus.IN_PROGRESS)

    # ── 2. Trigger the voice bot ──────────────────────────────────────────────
    due_str = debtor.due_date.strftime("%B %d, %Y") if debtor.due_date else "as soon as possible"

    conversation_id = trigger_outbound_call(
        debtor_name=debtor.name,
        phone_number=debtor.phone,
        debt_amount=debtor.debt_amount,
        currency=debtor.currency,
        product=debtor.product,
        company_name=debtor.company_name,
        due_date_str=due_str,
        record_id=debtor.record_id,
    )

    if not conversation_id:
        log.error("caller_no_conversation_id", record_id=debtor.record_id)
        update_call_status(debtor.record_id, CallStatus.FAILED, notes="ElevenLabs returned no conversation ID")
        return CallRecord(
            debtor_record_id=debtor.record_id,
            debtor_name=debtor.name,
            phone=debtor.phone,
            called_at=datetime.utcnow(),
            outcome=CallOutcome.UNKNOWN,
        )

    log.info("caller_conversation_started", conversation_id=conversation_id)

    # ── 3. Poll for result after delay ───────────────────────────────────────
    if not conversation_id.startswith("sim_"):
        log.info("caller_waiting_for_result", delay_secs=RESULT_POLL_DELAY)
        time.sleep(RESULT_POLL_DELAY)   # In production: use a webhook instead
    else:
        log.info("caller_simulated_skipping_wait")

    conv_data = get_conversation_result(conversation_id)
    outcome = classify_outcome(conv_data)
    duration = (conv_data or {}).get("duration_secs")
    transcript = (conv_data or {}).get("transcript", "")

    log.info(
        "caller_outcome_classified",
        record_id=debtor.record_id,
        outcome=outcome.value,
        duration=duration,
    )

    # ── 4. Update Airtable ────────────────────────────────────────────────────
    final_status = CallStatus.COMPLETED if outcome != CallOutcome.UNKNOWN else CallStatus.FAILED
    update_call_status(
        debtor.record_id,
        status=final_status,
        outcome=outcome,
        notes=f"Conversation ID: {conversation_id}. Outcome: {outcome.value}",
    )

    # ── 5. Build and log the call record ─────────────────────────────────────
    record = CallRecord(
        debtor_record_id=debtor.record_id,
        debtor_name=debtor.name,
        phone=debtor.phone,
        called_at=datetime.utcnow(),
        elevenlabs_conversation_id=conversation_id,
        duration_seconds=duration,
        outcome=outcome,
        transcript_summary=transcript[:300] if transcript else None,
        raw_transcript=transcript,
    )
    _append_call_log(record)
    return record


def _append_call_log(record: CallRecord) -> None:
    """Append a CallRecord to the JSONL log file for the Learning Agent."""
    try:
        with open(CALL_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(record.model_dump_json() + "\n")
        log.debug("call_log_written", record_id=record.debtor_record_id)
    except Exception as exc:
        log.error("call_log_write_error", error=str(exc))
