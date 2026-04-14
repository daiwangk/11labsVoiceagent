"""Reset all in_progress records back to pending so the agent can re-process them."""
import os
from pyairtable import Api
from dotenv import load_dotenv
load_dotenv()

api = Api(os.getenv("AIRTABLE_API_KEY"))
table = api.table(os.getenv("AIRTABLE_BASE_ID"), "Debtors")

rows = table.all(formula="{CallStatus}='in_progress'")
print(f"Found {len(rows)} in_progress records to reset")
for r in rows:
    table.update(r["id"], {"CallStatus": "pending", "CallAttempts": 0})
    print(f"  Reset: {r['fields'].get('Name', r['id'])}")

# Also delete the 3 empty junk records
empty_rows = table.all()
for r in empty_rows:
    if not r["fields"].get("Name"):
        table.delete(r["id"])
        print(f"  Deleted empty record: {r['id']}")

print("Done!")
