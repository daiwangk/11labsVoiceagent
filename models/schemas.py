"""
models/schemas.py
Shared data models for the debt collection agent system.
"""

from __future__ import annotations
from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class CallStatus(str, Enum):
    PENDING = "pending"
    SCHEDULED = "scheduled"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"          # e.g. holiday / outside hours


class CallOutcome(str, Enum):
    PAYMENT_PROMISED = "payment_promised"
    PAYMENT_MADE = "payment_made"
    NEEDS_CALLBACK = "needs_callback"
    DISPUTED = "disputed"
    VOICEMAIL = "voicemail"
    NO_ANSWER = "no_answer"
    WRONG_NUMBER = "wrong_number"
    UNKNOWN = "unknown"


class DebtorRecord(BaseModel):
    """Mirrors the Airtable Debtors table schema."""
    record_id: str = Field(..., description="Airtable record ID")
    name: str
    phone: str                                   # E.164 format e.g. +91XXXXXXXXXX
    email: Optional[str] = None
    debt_amount: float                           # in USD or local currency
    currency: str = "USD"
    due_date: Optional[datetime] = None
    product: str                                 # e.g. "Personal Loan", "Credit Card"
    company_name: str                            # creditor company
    timezone: str = "UTC"                        # debtor's local timezone
    call_status: CallStatus = CallStatus.PENDING
    call_outcome: Optional[CallOutcome] = None
    last_called_at: Optional[datetime] = None
    call_attempts: int = 0
    notes: Optional[str] = None
    whatsapp_thread_id: Optional[str] = None


class ScheduleDecision(BaseModel):
    """Output of the Scheduler Agent."""
    debtor_record_id: str
    should_call: bool
    reason: str
    suggested_call_time: Optional[datetime] = None   # None = call now
    next_check_at: Optional[datetime] = None


class CallRecord(BaseModel):
    """Logged after each call attempt."""
    debtor_record_id: str
    debtor_name: str
    phone: str
    called_at: datetime
    elevenlabs_conversation_id: Optional[str] = None
    duration_seconds: Optional[int] = None
    outcome: CallOutcome = CallOutcome.UNKNOWN
    transcript_summary: Optional[str] = None
    agent_score: Optional[float] = None          # 0-1 quality score
    raw_transcript: Optional[str] = None


class LearningInsight(BaseModel):
    """Output of the Learning Agent after analysing call outcomes."""
    analysis_date: datetime
    total_calls_analysed: int
    best_call_hours: list[int]                   # e.g. [10, 11, 14, 15]
    worst_call_hours: list[int]
    best_days_of_week: list[int]                 # 0=Mon … 6=Sun
    avg_attempts_to_success: float
    top_outcome: CallOutcome
    recommendations: str                          # Free-text LLM summary
    raw_stats: dict = Field(default_factory=dict)


class WhatsAppMessage(BaseModel):
    """Inbound WhatsApp message from a debtor."""
    from_number: str
    message_id: str
    body: str
    timestamp: datetime
    debtor_record_id: Optional[str] = None       # looked up by phone
