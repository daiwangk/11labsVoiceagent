import os
from pyairtable import Api
from dotenv import load_dotenv
load_dotenv()

api = Api(os.getenv("AIRTABLE_API_KEY"))
table = api.table(os.getenv("AIRTABLE_BASE_ID"), "Debtors")
rows = table.all()
print(f"Total records: {len(rows)}")
for r in rows:
    f = r["fields"]
    print(f"  {r['id']}: Name={f.get('Name','?')} | CallStatus={f.get('CallStatus','?')} | Debt={f.get('Debt Number','?')}")
