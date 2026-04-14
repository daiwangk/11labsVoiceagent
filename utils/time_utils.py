"""
utils/time_utils.py
Timezone-aware helpers for scheduling decisions.
"""

from __future__ import annotations
import os
from datetime import datetime, time
import pytz
from utils.logger import get_logger

log = get_logger("time_utils")

CALL_HOUR_START = int(os.getenv("CALL_HOUR_START", "9"))
CALL_HOUR_END   = int(os.getenv("CALL_HOUR_END",   "20"))
DEFAULT_TZ      = os.getenv("DEFAULT_TIMEZONE", "UTC")


def is_within_call_hours(timezone_str: str = DEFAULT_TZ) -> bool:
    """Return True if current time in debtor's timezone is within allowed call hours."""
    try:
        tz = pytz.timezone(timezone_str)
    except pytz.UnknownTimeZoneError:
        log.warning("unknown_timezone", tz=timezone_str, fallback=DEFAULT_TZ)
        tz = pytz.timezone(DEFAULT_TZ)

    now_local = datetime.now(tz)
    hour = now_local.hour

    if now_local.weekday() >= 5:   # Saturday=5, Sunday=6
        log.info("call_blocked_weekend", day=now_local.strftime("%A"), tz=timezone_str)
        return False

    in_window = CALL_HOUR_START <= hour < CALL_HOUR_END
    log.debug(
        "call_hours_check",
        tz=timezone_str,
        local_time=now_local.strftime("%H:%M"),
        in_window=in_window,
    )
    return in_window


def next_valid_call_window(timezone_str: str = DEFAULT_TZ) -> datetime:
    """Return the next datetime (in UTC) when a call is allowed for this timezone."""
    try:
        tz = pytz.timezone(timezone_str)
    except pytz.UnknownTimeZoneError:
        tz = pytz.timezone(DEFAULT_TZ)

    now_local = datetime.now(tz)

    # Advance to next weekday if on weekend
    day = now_local.weekday()
    if day == 5:
        days_ahead = 2
    elif day == 6:
        days_ahead = 1
    else:
        days_ahead = 0

    candidate = now_local.replace(
        hour=CALL_HOUR_START, minute=0, second=0, microsecond=0
    )

    if days_ahead > 0:
        from datetime import timedelta
        candidate += timedelta(days=days_ahead)
    elif now_local.hour >= CALL_HOUR_END:
        from datetime import timedelta
        candidate += timedelta(days=1)
        # Skip weekend again if needed
        while candidate.weekday() >= 5:
            candidate += timedelta(days=1)

    return candidate.astimezone(pytz.UTC)


def format_local_time(dt: datetime, timezone_str: str) -> str:
    try:
        tz = pytz.timezone(timezone_str)
    except pytz.UnknownTimeZoneError:
        tz = pytz.UTC
    return dt.astimezone(tz).strftime("%Y-%m-%d %H:%M %Z")
