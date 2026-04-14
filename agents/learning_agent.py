"""
agents/learning_agent.py

Hermes-style Learning Agent — the "closed learning loop".

Reads all past call records (from JSONL log), analyses patterns, and
produces LearningInsight objects that the Manager Agent uses to improve
future scheduling decisions.

This implements Hermes' built-in reflection/memory pattern:
  observe → reason → update_memory → influence_future_actions
"""

from __future__ import annotations
import os
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Optional

from openai import OpenAI

from models.schemas import CallRecord, CallOutcome, LearningInsight
from utils.logger import get_logger

log = get_logger("learning_agent")

_client = OpenAI(
    api_key=os.getenv("OPENROUTER_API_KEY", ""),
    base_url="https://openrouter.ai/api/v1",
)
MODEL = os.getenv("OPENROUTER_MODEL", "mistralai/mistral-7b-instruct:free")

CALL_LOG_PATH  = Path("logs/call_outcomes.jsonl")
INSIGHT_PATH   = Path("logs/learning_insights.jsonl")
MEMORY_PATH    = Path("logs/agent_memory.json")   # Hermes-style persistent memory

SYSTEM_PROMPT = """You are a Debt Collection Improvement Analyst.

You receive statistics from recent collection calls and must:
1. Identify the best times and days to call debtors
2. Identify patterns correlated with successful outcomes
3. Provide actionable recommendations

Respond ONLY with a JSON object matching this schema:
{
  "best_call_hours": [list of ints 0-23],
  "worst_call_hours": [list of ints 0-23],
  "best_days_of_week": [list of ints 0-6, where 0=Monday],
  "avg_attempts_to_success": float,
  "recommendations": "2-3 sentences of actionable advice"
}

No extra text. Only valid JSON."""


def load_call_records() -> list[CallRecord]:
    """Load all historical call records from the JSONL log."""
    records: list[CallRecord] = []
    if not CALL_LOG_PATH.exists():
        log.info("learning_no_log_file")
        return records
    with open(CALL_LOG_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    records.append(CallRecord.model_validate_json(line))
                except Exception as exc:
                    log.warning("learning_parse_error", line=line[:80], error=str(exc))
    log.info("learning_loaded_records", count=len(records))
    return records


def _compute_stats(records: list[CallRecord]) -> dict:
    """Compute raw statistics from call records."""
    if not records:
        return {}

    hour_outcomes: defaultdict[int, list[CallOutcome]] = defaultdict(list)
    day_outcomes:  defaultdict[int, list[CallOutcome]] = defaultdict(list)
    outcome_counts = Counter()
    attempts_to_success: list[int] = []

    for r in records:
        h = r.called_at.hour
        d = r.called_at.weekday()
        hour_outcomes[h].append(r.outcome)
        day_outcomes[d].append(r.outcome)
        outcome_counts[r.outcome.value] += 1
        if r.outcome in (CallOutcome.PAYMENT_PROMISED, CallOutcome.PAYMENT_MADE):
            attempts_to_success.append(1)   # single record = 1 attempt at this point

    success_outcomes = {CallOutcome.PAYMENT_PROMISED, CallOutcome.PAYMENT_MADE}

    def success_rate(outcomes: list[CallOutcome]) -> float:
        if not outcomes:
            return 0.0
        return sum(1 for o in outcomes if o in success_outcomes) / len(outcomes)

    hour_rates = {h: success_rate(outs) for h, outs in hour_outcomes.items()}
    day_rates  = {d: success_rate(outs) for d, outs in day_outcomes.items()}

    best_hours  = sorted(hour_rates, key=lambda h: hour_rates[h], reverse=True)[:4]
    worst_hours = sorted(hour_rates, key=lambda h: hour_rates[h])[:4]
    best_days   = sorted(day_rates,  key=lambda d: day_rates[d], reverse=True)[:3]
    avg_attempts = (sum(attempts_to_success) / len(attempts_to_success)) if attempts_to_success else 0.0

    return {
        "best_hours": best_hours,
        "worst_hours": worst_hours,
        "best_days": best_days,
        "avg_attempts_to_success": round(avg_attempts, 2),
        "outcome_counts": dict(outcome_counts),
        "total_records": len(records),
        "hour_rates": {str(k): round(v, 3) for k, v in hour_rates.items()},
        "day_rates":  {str(k): round(v, 3) for k, v in day_rates.items()},
    }


def run_learning_cycle() -> Optional[LearningInsight]:
    """
    Main entry point for the Learning Agent.
    Analyses all call records and returns a LearningInsight.
    Also persists insight to disk (Hermes-style memory).
    """
    records = load_call_records()
    if len(records) < 3:
        log.info("learning_insufficient_data", count=len(records))
        return None

    stats = _compute_stats(records)
    log.info("learning_stats_computed", stats=stats)

    prompt = f"""
Here are the statistics from {stats['total_records']} debt collection calls:

Outcome counts: {json.dumps(stats['outcome_counts'])}
Success rate by hour: {json.dumps(stats['hour_rates'])}
Success rate by day (0=Mon): {json.dumps(stats['day_rates'])}
Best hours so far: {stats['best_hours']}
Best days so far: {stats['best_days']}
Avg attempts before success: {stats['avg_attempts_to_success']}

Please analyse this data and return your insights.
"""

    try:
        response = _client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt.strip()},
            ],
            max_tokens=300,
            temperature=0.1,
        )
        raw = response.choices[0].message.content.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        parsed = json.loads(raw.strip())

        # Determine top outcome
        outcome_counts = stats.get("outcome_counts", {})
        top_outcome_str = max(outcome_counts, key=outcome_counts.get) if outcome_counts else "unknown"
        try:
            top_outcome = CallOutcome(top_outcome_str)
        except ValueError:
            top_outcome = CallOutcome.UNKNOWN

        insight = LearningInsight(
            analysis_date=datetime.utcnow(),
            total_calls_analysed=stats["total_records"],
            best_call_hours=parsed.get("best_call_hours", stats["best_hours"]),
            worst_call_hours=parsed.get("worst_call_hours", stats["worst_hours"]),
            best_days_of_week=parsed.get("best_days_of_week", stats["best_days"]),
            avg_attempts_to_success=parsed.get("avg_attempts_to_success", stats["avg_attempts_to_success"]),
            top_outcome=top_outcome,
            recommendations=parsed.get("recommendations", "Insufficient data for recommendations."),
            raw_stats=stats,
        )

        _persist_insight(insight)
        log.info(
            "learning_insight_generated",
            best_hours=insight.best_call_hours,
            recommendations=insight.recommendations[:100],
        )
        return insight

    except Exception as exc:
        log.error("learning_llm_error", error=str(exc))
        return None


def _persist_insight(insight: LearningInsight) -> None:
    """Append insight to JSONL log and update the persistent memory file."""
    try:
        with open(INSIGHT_PATH, "a", encoding="utf-8") as f:
            f.write(insight.model_dump_json() + "\n")
    except Exception as exc:
        log.error("learning_insight_write_error", error=str(exc))

    # ── Hermes-style memory: write the latest insight as JSON for the manager ──
    try:
        memory = {
            "last_updated": insight.analysis_date.isoformat(),
            "best_call_hours": insight.best_call_hours,
            "worst_call_hours": insight.worst_call_hours,
            "best_days_of_week": insight.best_days_of_week,
            "avg_attempts_to_success": insight.avg_attempts_to_success,
            "recommendations": insight.recommendations,
        }
        MEMORY_PATH.write_text(json.dumps(memory, indent=2), encoding="utf-8")
        log.info("learning_memory_updated")
    except Exception as exc:
        log.error("learning_memory_write_error", error=str(exc))


def load_memory() -> dict:
    """Load the latest learning memory for the Manager Agent to use."""
    if not MEMORY_PATH.exists():
        return {}
    try:
        return json.loads(MEMORY_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        log.warning("learning_memory_load_error", error=str(exc))
        return {}
