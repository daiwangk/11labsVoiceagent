"""
tools/whatsapp_tool.py
Send WhatsApp messages via the Meta Cloud API (no Twilio required).
"""

from __future__ import annotations
import os
import httpx
from utils.logger import get_logger

log = get_logger("whatsapp_tool")

WA_ACCESS_TOKEN    = os.getenv("WHATSAPP_ACCESS_TOKEN", "")
WA_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
META_API_VERSION   = "v19.0"
META_API_URL       = f"https://graph.facebook.com/{META_API_VERSION}/{WA_PHONE_NUMBER_ID}/messages"


def send_text_message(to: str, body: str) -> bool:
    """
    Send a plain text WhatsApp message.
    `to` should be in E.164 format without the '+', e.g. '919876543210'.
    Returns True on success.
    """
    log.info("whatsapp_send", to=to, body_preview=body[:60])
    payload = {
        "messaging_product": "whatsapp",
        "to": to.lstrip("+"),
        "type": "text",
        "text": {"body": body},
    }
    headers = {
        "Authorization": f"Bearer {WA_ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }
    try:
        with httpx.Client(timeout=15) as client:
            resp = client.post(META_API_URL, headers=headers, json=payload)
            resp.raise_for_status()
            log.info("whatsapp_sent_ok", to=to, msg_id=resp.json().get("messages", [{}])[0].get("id"))
            return True
    except httpx.HTTPStatusError as exc:
        log.error("whatsapp_http_error", status=exc.response.status_code, body=exc.response.text[:200])
        return False
    except Exception as exc:
        log.error("whatsapp_send_error", to=to, error=str(exc))
        return False


def mark_as_read(message_id: str) -> None:
    """Mark an inbound WhatsApp message as read."""
    payload = {
        "messaging_product": "whatsapp",
        "status": "read",
        "message_id": message_id,
    }
    headers = {
        "Authorization": f"Bearer {WA_ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }
    try:
        with httpx.Client(timeout=10) as client:
            client.post(META_API_URL, headers=headers, json=payload)
    except Exception as exc:
        log.warning("whatsapp_mark_read_error", message_id=message_id, error=str(exc))
