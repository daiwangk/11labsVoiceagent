"""
scripts/test_keys.py
Quick diagnostic to verify every API key is working.
Run: python scripts/test_keys.py
"""

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv
load_dotenv()

PASS = "[OK]"
FAIL = "[FAIL]"
WARN = "[WARN]"


def test_openrouter():
    print("\n--- 1. OpenRouter (LLM) ---")
    key = os.getenv("OPENROUTER_API_KEY", "")
    model = os.getenv("OPENROUTER_MODEL", "")
    if not key:
        print(f"  {FAIL} OPENROUTER_API_KEY is empty")
        return False
    print(f"  Key: {key[:12]}...{key[-4:]}")
    print(f"  Model: {model}")
    try:
        from openai import OpenAI
        client = OpenAI(api_key=key, base_url="https://openrouter.ai/api/v1")
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "Say 'hello' in one word."}],
            max_tokens=10,
        )
        reply = resp.choices[0].message.content.strip()
        print(f"  {PASS} OpenRouter working! Response: '{reply}'")
        return True
    except Exception as e:
        print(f"  {FAIL} OpenRouter error: {e}")
        return False


def test_airtable():
    print("\n--- 2. Airtable ---")
    key = os.getenv("AIRTABLE_API_KEY", "")
    base_id = os.getenv("AIRTABLE_BASE_ID", "")
    table_name = os.getenv("AIRTABLE_TABLE_NAME", "Debtors")
    if not key or not base_id:
        print(f"  {FAIL} AIRTABLE_API_KEY or AIRTABLE_BASE_ID is empty")
        return False
    print(f"  Key: {key[:12]}...{key[-4:]}")
    print(f"  Base ID: {base_id}")
    print(f"  Table: {table_name}")
    try:
        from pyairtable import Api
        api = Api(key)
        table = api.table(base_id, table_name)
        rows = table.all(max_records=1)
        print(f"  {PASS} Airtable connected! Found {len(rows)} record(s) (fetched max 1)")
        if rows:
            fields = rows[0].get("fields", {})
            print(f"      Sample record: {fields.get('Name', 'N/A')} - {fields.get('Phone', 'N/A')}")
        else:
            print(f"  {WARN} Table is empty. Run: python scripts/seed_airtable.py")
        return True
    except Exception as e:
        print(f"  {FAIL} Airtable error: {e}")
        return False


def test_elevenlabs():
    print("\n--- 3. ElevenLabs ---")
    key = os.getenv("ELEVENLABS_API_KEY", "")
    agent_id = os.getenv("ELEVENLABS_AGENT_ID", "")
    if not key:
        print(f"  {FAIL} ELEVENLABS_API_KEY is empty")
        return False
    if not agent_id or agent_id == "PASTE_YOUR_AGENT_ID_HERE":
        print(f"  {FAIL} ELEVENLABS_AGENT_ID is not set")
        return False
    print(f"  Key: {key[:12]}...{key[-4:]}")
    print(f"  Agent ID: {agent_id}")
    try:
        import httpx
        headers = {"xi-api-key": key, "Content-Type": "application/json"}
        # Test 1: Verify API key / User access (Optional)
        with httpx.Client(timeout=15) as client:
            resp = client.get("https://api.elevenlabs.io/v1/user", headers=headers)
            if resp.status_code == 200:
                user = resp.json()
                print(f"  {PASS} API key valid! User: {user.get('first_name', 'N/A')}")
            elif resp.status_code == 401 and "missing_permissions" in resp.text:
                print(f"  {PASS} API key is valid (but doesn't have 'user_read' permission)")
            else:
                resp.raise_for_status()

        # Test 2: Verify agent exists (Crucial)
        with httpx.Client(timeout=15) as client:
            resp = client.get(
                f"https://api.elevenlabs.io/v1/convai/agents/{agent_id}",
                headers=headers,
            )
            if resp.status_code == 200:
                agent_data = resp.json()
                print(f"  {PASS} Agent found! Name: {agent_data.get('name', 'N/A')}")
            else:
                print(f"  {FAIL} Agent not accessible (ID: {agent_id}). Status: {resp.status_code}")
                return False
        return True
    except Exception as e:
        print(f"  {FAIL} ElevenLabs error: {e}")
        return False


def test_apify():
    print("\n--- 4. Apify ---")
    token = os.getenv("APIFY_API_TOKEN", "")
    if not token:
        print(f"  {FAIL} APIFY_API_TOKEN is empty")
        return False
    print(f"  Token: {token[:12]}...{token[-4:]}")
    try:
        import httpx
        with httpx.Client(timeout=15) as client:
            resp = client.get(
                "https://api.apify.com/v2/users/me",
                params={"token": token},
            )
            resp.raise_for_status()
            user = resp.json().get("data", {})
            print(f"  {PASS} Apify connected! Username: {user.get('username', 'N/A')}")
        return True
    except Exception as e:
        print(f"  {FAIL} Apify error: {e}")
        return False


def test_whatsapp():
    print("\n--- 5. WhatsApp (Meta) ---")
    token = os.getenv("WHATSAPP_ACCESS_TOKEN", "")
    phone_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
    if not token or not phone_id:
        print(f"  {WARN} WhatsApp keys not configured (OPTIONAL)")
        print(f"      WHATSAPP_ACCESS_TOKEN: {'set' if token else 'empty'}")
        print(f"      WHATSAPP_PHONE_NUMBER_ID: {'set' if phone_id else 'empty'}")
        return None  # Optional
    print(f"  {PASS} WhatsApp keys are configured")
    return True


def main():
    print("=" * 55)
    print("  DEBT COLLECTION AGENT — API KEY DIAGNOSTIC")
    print("=" * 55)

    results = {}
    results["OpenRouter"] = test_openrouter()
    results["Airtable"] = test_airtable()
    results["ElevenLabs"] = test_elevenlabs()
    results["Apify"] = test_apify()
    results["WhatsApp"] = test_whatsapp()

    print("\n" + "=" * 55)
    print("  SUMMARY")
    print("=" * 55)
    all_ok = True
    for name, ok in results.items():
        if ok is None:
            print(f"  {WARN} {name}: SKIPPED (optional)")
        elif ok:
            print(f"  {PASS} {name}: WORKING")
        else:
            print(f"  {FAIL} {name}: FAILED")
            all_ok = False

    if all_ok:
        print(f"\n  {PASS} All required keys are valid! Run: python main.py")
    else:
        print(f"\n  {FAIL} Some keys failed. Fix them and re-run this script.")
    print()


if __name__ == "__main__":
    main()
