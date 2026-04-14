"""
agents/manager_agent.py

Hermes Manager Agent — the top-level orchestrator.

Responsibilities:
  1. Load debtor records from Airtable
  2. Load learning memory (from Learning Agent)
  3. For each debtor: run the Scheduler Agent
  4. If should_call=True: run the Caller Agent
  5. Periodically run the Learning Agent to update memory
  6. Log all decisions

This implements the Hermes "manager + sub-agent" pattern:
  manager calls tools (sub-agents) based on LLM reasoning,
  maintains a short context of recent decisions,
  and uses persistent memory to improve over time.
"""

from __future__ import annotations
import os
import json
import time
from datetime import datetime

from openai import OpenAI

from tools.airtable_tool import fetch_pending_debtors, update_call_status
from agents.scheduler_agent import decide as scheduler_decide
from agents.caller_agent import execute_call
from agents.learning_agent import run_learning_cycle, load_memory
from models.schemas import DebtorRecord, CallStatus
from utils.logger import get_logger

log = get_logger("manager_agent")

_client = OpenAI(
    api_key=os.getenv("OPENROUTER_API_KEY", ""),
    base_url="https://openrouter.ai/api/v1",
)
MODEL = os.getenv("OPENROUTER_MODEL", "mistralai/mistral-7b-instruct:free")

# Run the learning cycle every N main loops
LEARNING_CYCLE_INTERVAL = 10

MANAGER_SYSTEM_PROMPT = """You are the Manager Agent for a professional debt collection agency.

Your job is to review a list of debtors and the latest learning insights,
then decide the priority order in which to process them.

You receive:
- A list of debtor records (name, debt amount, due date, attempts)
- Learning insights from past calls (best hours, best days, recommendations)

Return a JSON array of record IDs in the order they should be processed.
Prioritise: higher debt amounts, sooner due dates, fewer failed attempts.
Example: ["recABC", "recXYZ", "recDEF"]

Only return the JSON array. No extra text."""


def _prioritise_debtors(debtors: list[DebtorRecord], memory: dict) -> list[DebtorRecord]:
    """
    Use the LLM to sort debtors by priority, informed by learning memory.
    Falls back to a simple heuristic sort if LLM fails.
    """
    if not debtors:
        return []

    debtor_summaries = [
        {
            "record_id": d.record_id,
            "name": d.name,
            "debt_amount": d.debt_amount,
            "due_date": d.due_date.isoformat() if d.due_date else None,
            "call_attempts": d.call_attempts,
            "last_outcome": d.call_outcome.value if d.call_outcome else None,
        }
        for d in debtors
    ]

    prompt = f"""
Debtors to process: {json.dumps(debtor_summaries, indent=2)}

Latest learning insights: {json.dumps(memory, indent=2) if memory else "No insights yet."}

Return the record IDs sorted by priority (highest priority first).
"""
    try:
        response = _client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": MANAGER_SYSTEM_PROMPT},
                {"role": "user", "content": prompt.strip()},
            ],
            max_tokens=150,
            temperature=0.1,
        )
        raw = response.choices[0].message.content.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1].strip()
            if raw.startswith("json"):
                raw = raw[4:].strip()
        ordered_ids: list[str] = json.loads(raw)

        id_to_debtor = {d.record_id: d for d in debtors}
        ordered = [id_to_debtor[rid] for rid in ordered_ids if rid in id_to_debtor]
        # Add any that the LLM missed
        seen = set(ordered_ids)
        for d in debtors:
            if d.record_id not in seen:
                ordered.append(d)
        log.info("manager_prioritised", count=len(ordered), order=[d.record_id for d in ordered[:5]])
        return ordered

    except Exception as exc:
        log.warning("manager_prioritise_llm_failed", error=str(exc))
        # Heuristic fallback: sort by (due_date ASC, debt_amount DESC)
        return sorted(
            debtors,
            key=lambda d: (
                d.due_date or datetime(2099, 1, 1),
                -d.debt_amount,
            ),
        )


def run_once(loop_count: int = 0) -> None:
    """
    One full orchestration cycle:
      1. Fetch pending debtors
      2. Prioritise them (with LLM + memory)
      3. For each: schedule decision → call if needed
      4. Every N cycles: run learning analysis
    """
    log.info("manager_cycle_start", loop=loop_count)

    # ── Load learning memory ──────────────────────────────────────────────────
    memory = load_memory()
    if memory:
        log.info("manager_loaded_memory", best_hours=memory.get("best_call_hours"))

    # ── Fetch debtors ─────────────────────────────────────────────────────────
    try:
        debtors = fetch_pending_debtors()
    except Exception as exc:
        log.error("manager_airtable_fetch_failed", error=str(exc))
        return

    if not debtors:
        log.info("manager_no_pending_debtors")
        return

    log.info("manager_debtors_fetched", count=len(debtors))

    # ── Prioritise ────────────────────────────────────────────────────────────
    ordered = _prioritise_debtors(debtors, memory)

    # ── Process each debtor ───────────────────────────────────────────────────
    calls_made = 0
    for debtor in ordered:
        log.info("manager_processing_debtor", record_id=debtor.record_id, name=debtor.name)

        # Scheduler decision
        try:
            decision = scheduler_decide(debtor)
        except Exception as exc:
            log.error("manager_scheduler_error", record_id=debtor.record_id, error=str(exc))
            continue

        if not decision.should_call:
            log.info(
                "manager_call_deferred",
                record_id=debtor.record_id,
                reason=decision.reason,
                next_at=str(decision.suggested_call_time),
            )
            # Update status to 'scheduled' so it's not re-fetched as 'pending'
            try:
                update_call_status(debtor.record_id, CallStatus.SCHEDULED, notes=decision.reason)
            except Exception:
                pass
            continue

        # Execute the call
        try:
            call_record = execute_call(debtor)
            calls_made += 1
            log.info(
                "manager_call_executed",
                record_id=debtor.record_id,
                outcome=call_record.outcome.value,
                conversation_id=call_record.elevenlabs_conversation_id,
            )
        except Exception as exc:
            log.error("manager_call_error", record_id=debtor.record_id, error=str(exc))

        # Small delay between calls to avoid hammering APIs
        time.sleep(2)

    log.info("manager_cycle_done", loop=loop_count, calls_made=calls_made)

    # ── Run learning cycle periodically ──────────────────────────────────────
    if loop_count > 0 and loop_count % LEARNING_CYCLE_INTERVAL == 0:
        log.info("manager_triggering_learning_cycle", loop=loop_count)
        try:
            insight = run_learning_cycle()
            if insight:
                log.info(
                    "manager_learning_done",
                    recommendations=insight.recommendations[:100],
                    best_hours=insight.best_call_hours,
                )
        except Exception as exc:
            log.error("manager_learning_error", error=str(exc))
