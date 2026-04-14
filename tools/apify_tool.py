"""
tools/apify_tool.py
Fetch public holiday data via Apify's free Holiday Calendar scraper.
Results are cached in memory (keyed by country+year) to avoid repeated API calls.
"""

from __future__ import annotations
import os
from datetime import date, datetime
from functools import lru_cache
from typing import Optional

from apify_client import ApifyClient
from tenacity import retry, stop_after_attempt, wait_exponential

from utils.logger import get_logger

log = get_logger("apify_tool")

APIFY_API_TOKEN = os.getenv("APIFY_API_TOKEN", "")

# Apify actor that scrapes public holidays
# https://apify.com/automation-lab/public-holidays-scraper
HOLIDAYS_ACTOR_ID = "automation-lab/public-holidays-scraper"

# In-memory cache: (country_code, year) -> set[date]
_holiday_cache: dict[tuple[str, int], set[date]] = {}


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=15),
    reraise=True,
)
def _fetch_holidays_from_apify(country_code: str, year: int) -> set[date]:
    """Call Apify actor and return a set of holiday dates."""
    log.info("apify_fetch_holidays", country=country_code, year=year)
    client = ApifyClient(APIFY_API_TOKEN)
    run_input = {
        "mode": "holidays",
        "countryCodes": [country_code.upper()],
        "years": [year],
    }
    run = client.actor(HOLIDAYS_ACTOR_ID).call(run_input=run_input)
    items = list(client.dataset(run["defaultDatasetId"]).iterate_items())

    holidays: set[date] = set()
    for item in items:
        raw = item.get("date") or item.get("Date")
        if raw:
            try:
                holidays.add(datetime.strptime(raw[:10], "%Y-%m-%d").date())
            except ValueError:
                log.warning("apify_bad_date", raw=raw)

    log.info("apify_holidays_loaded", country=country_code, year=year, count=len(holidays))
    return holidays


def get_holidays(country_code: str, year: Optional[int] = None) -> set[date]:
    """
    Return the set of public holiday dates for a country in a given year.
    Results are cached for the process lifetime.
    """
    if year is None:
        year = datetime.utcnow().year
    key = (country_code.upper(), year)
    if key not in _holiday_cache:
        try:
            _holiday_cache[key] = _fetch_holidays_from_apify(country_code, year)
        except Exception as exc:
            log.error("apify_holiday_fetch_failed", country=country_code, year=year, error=str(exc))
            _holiday_cache[key] = set()   # graceful fallback: assume no holidays
    return _holiday_cache[key]


def is_holiday(check_date: date, country_code: str) -> bool:
    """Return True if check_date is a public holiday in the given country."""
    holidays = get_holidays(country_code, check_date.year)
    result = check_date in holidays
    log.debug("holiday_check", date=str(check_date), country=country_code, is_holiday=result)
    return result


def get_country_from_timezone(timezone_str: str) -> str:
    """
    Very rough mapping from common timezone strings to ISO country codes.
    Extend this dict for more granular coverage.
    """
    tz_to_country: dict[str, str] = {
        "Asia/Kolkata": "IN",
        "Asia/Mumbai": "IN",
        "Asia/Calcutta": "IN",
        "America/New_York": "US",
        "America/Chicago": "US",
        "America/Los_Angeles": "US",
        "America/Denver": "US",
        "Europe/London": "GB",
        "Europe/Berlin": "DE",
        "Europe/Paris": "FR",
        "Asia/Dubai": "AE",
        "Asia/Singapore": "SG",
        "Australia/Sydney": "AU",
        "UTC": "US",   # default fallback
    }
    country = tz_to_country.get(timezone_str, "US")
    log.debug("tz_to_country", timezone=timezone_str, country=country)
    return country
