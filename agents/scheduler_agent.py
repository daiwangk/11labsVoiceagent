"""
agents/scheduler_agent.py

Hermes-style Scheduler Agent.
Decides whether and when to call a debtor by:
  1. Checking debtor's local time (is it within call hours?)
  2. Checking if today is a holiday via Apify
  3. Consulting the LLM (via OpenRouter) for final decision + reasoning
"""

from __future__ import annotations
import os
import json
from datetime import datetime

from openai import OpenAI   # OpenRouter uses the OpenAI-compatible SDK

from models.schemas import DebtorRecord, ScheduleDecision
from tools.apify_tool import is_holiday, get_country_from_timezone
from utils.time_utils import is_within_call_hours, next_valid_call_window, format_local_time
from utils.logger import get_logger

log = get_logger("scheduler_agent")

# ── OpenRouter client ─────────────────────────────────────────────────────────
_client = OpenAI(
    api_key=os.getenv("OPENROUTER_API_KEY", ""),
    base_url="https://openrouter.ai/api/v1",
)
MODEL = os.getenv("OPENROUTER_MODEL", "mistralai/mistral-7b-instruct:free")

# System prompt for the Scheduler Agent
SYSTEM_PROMPT = """You are a Debt Collection Scheduling Agent for a professional collections agency.

Your ONLY job is to decide whether to call a debtor RIGHT NOW or schedule for later.

You will receive:
- Debtor name, timezone, local time, day of week
- Whether today is a public holiday in their country
- Number of previous call attempts
- Debt due date and amount

You MUST return a JSON object with these exact keys:
{
  "should_call": true/false,
  "reason": "brief explanation",
  "suggested_call_time_utc": "ISO 8601 UTC datetime string, or null if calling now"
}

Rules:
- NEVER call on weekends or public holidays
- NEVER call before 9am or after 8pm in the debtor's local time
- If more than 5 attempts were made with no answer, defer by 3 days
- Prefer mid-morning (10-11am) or mid-afternoon (2-3pm) local time
- Be concise. Only output valid JSON. No extra text."""


def decide(debtor: DebtorRecord) -> ScheduleDecision:
    """
    Run the Scheduler Agent for a single debtor.
    Returns a ScheduleDecision indicating whether/when to call.
    """
    log.info("scheduler_decide_start", record_id=debtor.record_id, name=debtor.name)

    now_utc = datetime.utcnow()
    within_hours = is_within_call_hours(debtor.timezone)
    country = get_country_from_timezone(debtor.timezone)
    today_is_holiday = is_holiday(now_utc.date(), country)
    local_time_str = format_local_time(now_utc, debtor.timezone)

    prompt = f"""
Debtor: {debtor.name}
Timezone: {debtor.timezone}
Local time right now: {local_time_str}
Within allowed call hours (9am-8pm, Mon-Fri): {within_hours}
Today is a public holiday in {country}: {today_is_holiday}
Previous call attempts: {debtor.call_attempts}
Debt amount: {debtor.currency} {debtor.debt_amount:.2f}
Due date: {debtor.due_date.isoformat() if debtor.due_date else 'not set'}
Last call outcome: {debtor.call_outcome.value if debtor.call_outcome else 'none'}

Should we call this debtor right now, or schedule for later?
"""

    log.debug("scheduler_prompt", prompt=prompt.strip())

    try:
        response = _client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt.strip()},
            ],
            max_tokens=200,
            temperature=0.2,
        )
        raw = response.choices[0].message.content.strip()
        log.debug("scheduler_llm_response", raw=raw)

        # Strip markdown code fences if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        parsed = json.loads(raw.strip())

        suggested_time = None
        if parsed.get("suggested_call_time_utc"):
            try:
                suggested_time = datetime.fromisoformat(
                    parsed["suggested_call_time_utc"].replace("Z", "+00:00")
                )
            except ValueError:
                suggested_time = next_valid_call_window(debtor.timezone)

        decision = ScheduleDecision(
            debtor_record_id=debtor.record_id,
            should_call=bool(parsed.get("should_call", False)),
            reason=parsed.get("reason", ""),
            suggested_call_time=suggested_time,
        )
        log.info(
            "scheduler_decision",
            record_id=debtor.record_id,
            should_call=decision.should_call,
            reason=decision.reason,
        )
        return decision

    except json.JSONDecodeError as exc:
        log.error("scheduler_json_parse_error", error=str(exc), raw=raw if 'raw' in dir() else "")
        # Safe fallback: don't call if we can't parse the decision
        return ScheduleDecision(
            debtor_record_id=debtor.record_id,
            should_call=False,
            reason=f"LLM response parse error: {exc}",
            suggested_call_time=next_valid_call_window(debtor.timezone),
        )
    except Exception as exc:
        log.error("scheduler_llm_error", record_id=debtor.record_id, error=str(exc))
        return ScheduleDecision(
            debtor_record_id=debtor.record_id,
            should_call=within_hours and not today_is_holiday,
            reason=f"LLM unavailable; rule-based fallback. within_hours={within_hours}, holiday={today_is_holiday}",
        )
