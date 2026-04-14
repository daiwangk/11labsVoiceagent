"""
utils/logger.py
Structured logging using structlog. All agents import this.
"""

import logging
import os
import sys
import structlog
from datetime import datetime
from pathlib import Path

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
LOG_DIR = Path("logs")
LOG_DIR.mkdir(exist_ok=True)


def _add_timestamp(logger, method, event_dict):
    event_dict["timestamp"] = datetime.utcnow().isoformat() + "Z"
    return event_dict


structlog.configure(
    processors=[
        structlog.stdlib.add_log_level,
        _add_timestamp,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer(),
    ],
    context_class=dict,
    logger_factory=structlog.PrintLoggerFactory(
        file=open(LOG_DIR / "agent.log", "a", buffering=1)   # line-buffered
    ),
    cache_logger_on_first_use=True,
)

# Also log to stdout
logging.basicConfig(
    stream=sys.stdout,
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


def get_logger(name: str):
    """Return a bound structlog logger for a named component."""
    return structlog.get_logger(name)
