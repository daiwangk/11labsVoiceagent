"""
scripts/seed_airtable.py
Populates the Airtable Debtors table with realistic demo data.
Run once: python scripts/seed_airtable.py
"""

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv
load_dotenv()

from pyairtable import Api
from utils.logger import get_logger

log = get_logger("seed_airtable")

DEMO_DEBTORS = [
    {
        "Name":        "Priya Sharma",
        "Phone":       "+919876543210",
        "Email":       "priya.sharma@email.com",
        "Debt Number":  15000.00,
        "Currency":    "USD",
        "DueDate":     "2025-11-01",
        "Product":     "Personal Loan",
        "Company Name": "FinCorp India",
        "TimeZone":    "Asia/Kolkata",
        "CallStatus":  "pending",
        "CallAttempts": 0,
        "Notes":       "First contact",
    },
    {
        "Name":        "Rahul Verma",
        "Phone":       "+919988776655",
        "Email":       "rahul.v@webmail.in",
        "Debt Number":  4250.50,
        "Currency":    "USD",
        "DueDate":     "2025-10-15",
        "Product":     "Credit Card",
        "Company Name": "FinCorp India",
        "TimeZone":    "Asia/Kolkata",
        "CallStatus":  "pending",
        "CallAttempts": 1,
        "Notes":       "Previously did not answer",
    },
    {
        "Name":        "Anita Patel",
        "Phone":       "+919123456789",
        "Email":       "anita.patel@corp.com",
        "Debt Number":  88000.00,
        "Currency":    "USD",
        "DueDate":     "2025-09-30",
        "Product":     "Business Loan",
        "Company Name": "FinCorp India",
        "TimeZone":    "Asia/Kolkata",
        "CallStatus":  "pending",
        "CallAttempts": 0,
        "Notes":       "High priority — large balance",
    },
    {
        "Name":        "James Miller",
        "Phone":       "+12125550198",
        "Email":       "james.miller@mail.com",
        "Debt Number":  3200.00,
        "Currency":    "USD",
        "DueDate":     "2025-11-20",
        "Product":     "Auto Loan",
        "Company Name": "FinCorp USA",
        "TimeZone":    "America/New_York",
        "CallStatus":  "pending",
        "CallAttempts": 2,
        "Notes":       "Promised callback, never called back",
    },
    {
        "Name":        "Sara Al-Hassan",
        "Phone":       "+971501234567",
        "Email":       "sara.h@dubaibiz.ae",
        "Debt Number":  22000.00,
        "Currency":    "USD",
        "DueDate":     "2025-12-01",
        "Product":     "Mortgage",
        "Company Name": "FinCorp UAE",
        "TimeZone":    "Asia/Dubai",
        "CallStatus":  "pending",
        "CallAttempts": 0,
        "Notes":       "New account",
    },
]


def seed():
    api_key  = os.getenv("AIRTABLE_API_KEY", "")
    base_id  = os.getenv("AIRTABLE_BASE_ID", "")
    table_nm = os.getenv("AIRTABLE_TABLE_NAME", "Debtors")

    if not api_key or not base_id:
        log.error("seed_missing_env", hint="Set AIRTABLE_API_KEY and AIRTABLE_BASE_ID in .env")
        sys.exit(1)

    api   = Api(api_key)
    table = api.table(base_id, table_nm)

    log.info("seed_start", records=len(DEMO_DEBTORS))
    for debtor in DEMO_DEBTORS:
        try:
            result = table.create(debtor)
            log.info("seed_created", name=debtor["Name"], record_id=result["id"])
        except Exception as exc:
            log.error("seed_error", name=debtor["Name"], error=str(exc))

    log.info("seed_complete")


if __name__ == "__main__":
    seed()
