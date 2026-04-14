"""
whatsapp_server.py
FastAPI server that handles inbound WhatsApp messages from debtors.
Run separately: uvicorn whatsapp_server:app --port 8000

Meta webhook verification + inbound message handling.
Each message is routed to the ElevenLabs agent (text mode) for a reply.
"""

from __future__ import annotations
import os
from datetime import datetime

from fastapi import FastAPI, Request, HTTPException, Query
from fastapi.responses import PlainTextResponse
from dotenv import load_dotenv

load_dotenv()

from models.schemas import WhatsAppMessage
from tools.airtable_tool import fetch_debtor_by_phone
from tools.elevenlabs_tool import create_whatsapp_reply
from tools.whatsapp_tool import send_text_message, mark_as_read
from utils.logger import get_logger

log = get_logger("whatsapp_server")

app = FastAPI(title="Debt Collection WhatsApp Bot", docs_url=None, redoc_url=None)

VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "my_secure_verify_token")


# ── Meta webhook verification ─────────────────────────────────────────────────

@app.get("/webhook")
async def verify_webhook(
    hub_mode: str = Query(alias="hub.mode", default=""),
    hub_challenge: str = Query(alias="hub.challenge", default=""),
    hub_verify_token: str = Query(alias="hub.verify_token", default=""),
):
    """Meta calls this endpoint to verify the webhook URL."""
    if hub_mode == "subscribe" and hub_verify_token == VERIFY_TOKEN:
        log.info("webhook_verified")
        return PlainTextResponse(hub_challenge)
    log.warning("webhook_verification_failed", token=hub_verify_token)
    raise HTTPException(status_code=403, detail="Verification failed")


# ── Inbound message handler ───────────────────────────────────────────────────

@app.post("/webhook")
async def handle_inbound(request: Request):
    """
    Handle inbound WhatsApp messages from debtors.
    Meta sends a POST request with a JSON body.
    """
    try:
        body = await request.json()
        log.debug("webhook_raw_body", body=str(body)[:300])
    except Exception as exc:
        log.error("webhook_body_parse_error", error=str(exc))
        return {"status": "error"}

    # Traverse the Meta webhook payload structure
    try:
        entry = body.get("entry", [{}])[0]
        changes = entry.get("changes", [{}])[0]
        value = changes.get("value", {})
        messages = value.get("messages", [])
    except (IndexError, KeyError) as exc:
        log.warning("webhook_payload_malformed", error=str(exc))
        return {"status": "ok"}   # Always return 200 to Meta

    for msg in messages:
        if msg.get("type") != "text":
            continue   # Ignore non-text (images, stickers, etc.)

        from_number = msg.get("from", "")
        message_id  = msg.get("id", "")
        body_text   = msg.get("text", {}).get("body", "")
        timestamp   = datetime.fromtimestamp(int(msg.get("timestamp", 0)))

        log.info(
            "whatsapp_message_received",
            from_number=from_number,
            message_id=message_id,
            body_preview=body_text[:80],
        )

        # Mark as read immediately
        mark_as_read(message_id)

        # Look up debtor in Airtable
        debtor = fetch_debtor_by_phone(from_number)
        if not debtor:
            log.warning("whatsapp_unknown_sender", phone=from_number)
            send_text_message(
                from_number,
                "Hello, this is the collections department. "
                "We couldn't find your account with this number. "
                "Please call us directly for assistance.",
            )
            continue

        log.info("whatsapp_debtor_found", record_id=debtor.record_id, name=debtor.name)

        # Generate reply via ElevenLabs agent (text mode)
        reply = create_whatsapp_reply(
            debtor_name=debtor.name,
            user_message=body_text,
            debt_amount=debtor.debt_amount,
            currency=debtor.currency,
            product=debtor.product,
            company_name=debtor.company_name,
        )

        # Send reply
        sent = send_text_message(from_number, reply)
        log.info(
            "whatsapp_reply_sent",
            to=from_number,
            sent=sent,
            reply_preview=reply[:80],
        )

    return {"status": "ok"}


# ── Health check ──────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {"status": "ok", "service": "debt-collection-whatsapp-bot"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
