"""
main.py
Entry point for the Debt Collection Agent system.
Runs the Hermes Manager Agent in a polling loop.
"""

import os
import time
import signal
import sys
from dotenv import load_dotenv

load_dotenv()

from agents.manager_agent import run_once
from utils.logger import get_logger

log = get_logger("main")

POLL_INTERVAL = int(os.getenv("POLL_INTERVAL_SECONDS", "300"))

_running = True


def _handle_signal(sig, frame):
    global _running
    log.info("main_shutdown_signal_received", sig=sig)
    _running = False


signal.signal(signal.SIGINT,  _handle_signal)
signal.signal(signal.SIGTERM, _handle_signal)


def main():
    log.info(
        "debt_collection_agent_starting",
        poll_interval_secs=POLL_INTERVAL,
        model=os.getenv("OPENROUTER_MODEL"),
        airtable_base=os.getenv("AIRTABLE_BASE_ID"),
    )

    loop_count = 0
    while _running:
        try:
            run_once(loop_count=loop_count)
        except KeyboardInterrupt:
            break
        except Exception as exc:
            log.error("main_loop_error", loop=loop_count, error=str(exc))

        loop_count += 1
        if not _running:
            break

        log.info("main_sleeping", secs=POLL_INTERVAL, next_loop=loop_count)
        # Sleep in small chunks so SIGINT is handled promptly
        for _ in range(POLL_INTERVAL):
            if not _running:
                break
            time.sleep(1)

    log.info("main_shutdown_complete", total_loops=loop_count)


if __name__ == "__main__":
    main()
