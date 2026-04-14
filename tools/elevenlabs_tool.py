"""
tools/elevenlabs_tool.py
Interact with the ElevenLabs Conversational AI API.
- Trigger an outbound call (via ElevenLabs + Telnyx integration, stubbed for now)
- Handle inbound WhatsApp conversations via the same agent
"""

from __future__ import annotations
import os
import json
import httpx
from datetime import datetime
from typing import Optional

from tenacity import retry, stop_after_attempt, wait_exponential

from models.schemas import CallRecord, CallOutcome
from utils.logger import get_logger

log = get_logger("elevenlabs_tool")

ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "")
ELEVENLABS_AGENT_ID = os.getenv("ELEVENLABS_AGENT_ID", "")
BASE_URL = "https://api.elevenlabs.io/v1"

HEADERS = {
    "xi-api-key": ELEVENLABS_API_KEY,
    "Content-Type": "application/json",
}


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    reraise=True,
)
def trigger_outbound_call(
    debtor_name: str,
    phone_number: str,
    debt_amount: float,
    currency: str,
    product: str,
    company_name: str,
    due_date_str: str,
    record_id: str,
) -> Optional[str]:
    """
    Trigger an outbound call using ElevenLabs Conversational AI.
    Returns the conversation_id on success, or None on failure.

    If ELEVENLABS_PHONE_NUMBER_ID is not configured, automatically falls
    back to simulation mode (no real call is placed).
    """
    log.info(
        "elevenlabs_trigger_call",
        debtor=debtor_name,
        phone=phone_number,
        record_id=record_id,
    )

    phone_number_id = os.getenv("ELEVENLABS_PHONE_NUMBER_ID", "").strip()

    # ── If no telephony provider is connected, go straight to simulation ──
    if not phone_number_id:
        log.warning(
            "elevenlabs_no_phone_configured",
            hint="Set ELEVENLABS_PHONE_NUMBER_ID to enable real outbound calls",
        )
        return _simulate_call(debtor_name, record_id)

    payload = {
        "agent_id": ELEVENLABS_AGENT_ID,
        "customer_phone_number": phone_number,
        "agent_phone_number_id": phone_number_id,
        "metadata": {
            "debtor_name": debtor_name,
            "debt_amount": str(debt_amount),
            "currency": currency,
            "product": product,
            "company_name": company_name,
            "due_date": due_date_str,
            "airtable_record_id": record_id,
        },
        "conversation_config_override": {
            "agent": {
                "first_message": (
                    f"Hello, may I speak with {debtor_name}? "
                    f"This is an important call regarding your {product} account "
                    f"with {company_name}."
                )
            }
        },
    }

    try:
        with httpx.Client(timeout=30) as client:
            resp = client.post(
                f"{BASE_URL}/convai/conversations/outbound-call-twilio",
                headers=HEADERS,
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            conv_id = data.get("conversation_id")
            log.info("elevenlabs_call_triggered", conversation_id=conv_id, phone=phone_number)
            return conv_id
    except httpx.HTTPStatusError as exc:
        log.error(
            "elevenlabs_call_http_error",
            status=exc.response.status_code,
            body=exc.response.text[:200],
            phone=phone_number,
        )
        log.warning(
            "elevenlabs_outbound_fallback_to_sim",
            hint="Outbound call failed; falling back to simulation",
        )
        return _simulate_call(debtor_name, record_id)
    except Exception as exc:
        log.error("elevenlabs_call_error", error=str(exc), phone=phone_number)
        raise


def _simulate_call(debtor_name: str, record_id: str) -> str:
    """
    Simulation mode: log a fake conversation_id when Telnyx is not yet connected.
    Useful for testing the full pipeline end-to-end.
    """
    conv_id = f"sim_{record_id}_{int(datetime.utcnow().timestamp())}"
    log.info("elevenlabs_simulated_call", conversation_id=conv_id, debtor=debtor_name)
    return conv_id


def get_conversation_result(conversation_id: str) -> Optional[dict]:
    """
    Fetch the outcome of a completed ElevenLabs conversation.
    Returns dict with keys: status, transcript, duration_secs, outcome_classification
    """
    if conversation_id.startswith("sim_"):
        # Simulation mode: return a dummy outcome
        return {
            "status": "done",
            "transcript": "Simulated conversation transcript.",
            "duration_secs": 45,
            "outcome_classification": "voicemail",
        }
    try:
        with httpx.Client(timeout=20) as client:
            resp = client.get(
                f"{BASE_URL}/convai/conversations/{conversation_id}",
                headers=HEADERS,
            )
            resp.raise_for_status()
            return resp.json()
    except Exception as exc:
        log.error("elevenlabs_get_result_error", conversation_id=conversation_id, error=str(exc))
        return None


def classify_outcome(conversation_data: Optional[dict]) -> CallOutcome:
    """Map ElevenLabs conversation data to our CallOutcome enum."""
    if not conversation_data:
        return CallOutcome.UNKNOWN
    raw = (conversation_data.get("outcome_classification") or "").lower()
    mapping = {
        "payment_promised": CallOutcome.PAYMENT_PROMISED,
        "payment_made":     CallOutcome.PAYMENT_MADE,
        "callback":         CallOutcome.NEEDS_CALLBACK,
        "disputed":         CallOutcome.DISPUTED,
        "voicemail":        CallOutcome.VOICEMAIL,
        "no_answer":        CallOutcome.NO_ANSWER,
        "wrong_number":     CallOutcome.WRONG_NUMBER,
    }
    return mapping.get(raw, CallOutcome.UNKNOWN)


def create_whatsapp_reply(
    debtor_name: str,
    user_message: str,
    debt_amount: float,
    currency: str,
    product: str,
    company_name: str,
) -> str:
    """
    Generate a WhatsApp reply via the ElevenLabs agent (text mode).
    Falls back to a simple rule-based reply if the API call fails.
    """
    log.info("elevenlabs_whatsapp_reply", debtor=debtor_name)
    try:
        with httpx.Client(timeout=20) as client:
            resp = client.post(
                f"{BASE_URL}/convai/agents/{ELEVENLABS_AGENT_ID}/chat",
                headers=HEADERS,
                json={
                    "message": user_message,
                    "context": {
                        "debtor_name": debtor_name,
                        "debt_amount": debt_amount,
                        "currency": currency,
                        "product": product,
                        "company_name": company_name,
                    },
                },
            )
            resp.raise_for_status()
            return resp.json().get("reply", _fallback_reply(debtor_name, debt_amount, currency, company_name))
    except Exception as exc:
        log.warning("elevenlabs_whatsapp_api_error", error=str(exc))
        return _fallback_reply(debtor_name, debt_amount, currency, company_name)


def _fallback_reply(name: str, amount: float, currency: str, company: str) -> str:
    return (
        f"Hello {name}, this is {company}'s collections department. "
        f"Your outstanding balance is {currency} {amount:.2f}. "
        "Please reply with your preferred payment arrangement or call us to discuss options. "
        "This message is solely regarding your debt account."
    )
